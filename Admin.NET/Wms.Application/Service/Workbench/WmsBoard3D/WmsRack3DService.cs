namespace Wms.Application;

/// <summary>
/// 立体库 3D 页面「库位看板」操作服务（路由前缀 /api/wmsRack3D，需登录）。
///
/// 【为什么单独建一个 service】
///   3D 页面需要「点库位 → 查详情 → 建任务 → 完成任务」这一整条链路的接口，
///   但业务规则（双深阻挡、托盘归属、移库目标校验、盘点差异入账）已经完整落在
///   WmsLocationService 的库位看板 region 里。这里只做「3D 页面入参 → 看板入参」的编排，
///   所有写操作（含盘点）直接委托既有方法，避免复制一套规则后两边口径漂移，
///   也避免 3D 盘点只改装载明细、漏写库存台账与流水。
///
/// 【匿名只读与登录写操作的边界】
///   · 3D 建模快照仍走 WmsBoard3DService.GetState（匿名、脱敏、只读）；
///   · 本服务的详情/建任务/完成任务一律要求登录，外部演示链接只能看、不能写。
///
/// 【任务状态闭环】
///   建任务后任务为「待处理」；3D 页面播完设备动作调 CompleteTask：
///   待处理/待定/重新执行 → Start；执行中 → DeviceCallback(true)；设备已完成 → Finish。
///   Finish 才真正结算托盘台账/库存流水，与任务中心「修改完成」是同一入口。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsRack3DService : IDynamicApiController, ITransient
{
    private readonly WmsLocationService _location;
    private readonly WmsTaskService _task;
    private readonly SqlSugarRepository<WmsTask> _taskRep;
    private readonly SqlSugarRepository<WmsContainer> _containerRep;
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;

    public WmsRack3DService(
        WmsLocationService location,
        WmsTaskService task,
        SqlSugarRepository<WmsTask> taskRep,
        SqlSugarRepository<WmsContainer> containerRep,
        SqlSugarRepository<WmsContainerContent> contentRep)
    {
        _location = location;
        _task = task;
        _taskRep = taskRep;
        _containerRep = containerRep;
        _contentRep = contentRep;
    }

    /// <summary>
    /// 库位详情：库位信息 + 托盘 + 物料行 + 该库位进行中任务。
    /// 直接复用库位看板的 GetBoard（含 OPC 托盘核对与双深/占用口径），3D 页面不再单独拼装。
    /// </summary>
    [HttpGet]
    [DisplayName("立体库库位详情")]
    public async Task<WmsLocationBoardVo> GetLocation([FromQuery] long locationId)
    {
        if (locationId <= 0) throw Oops.Oh("请选择库位");
        var rows = await _location.GetBoard(new WmsLocationBoardInput { LocationId = locationId });
        return rows.FirstOrDefault() ?? throw Oops.Oh($"库位不存在（Id={locationId}）");
    }

    /// <summary>移库目标库位：与后台库位看板共用 FilterMoveTargetsAsync（同仓库/可用/无托盘/深位前位无托盘）</summary>
    [HttpGet]
    [DisplayName("立体库移库目标库位")]
    public Task<List<LocationMoveTargetVo>> GetMoveTargets([FromQuery] long locationId)
    {
        if (locationId <= 0) throw Oops.Oh("请选择库位");
        return _location.GetMoveTargets(new LocationMoveTargetInput { LocationId = locationId });
    }

    /// <summary>
    /// 容器查询（登录只读）：真实入库时按用户填写的托盘编码取容器类型/尺寸/装载分档，
    /// 供 3D 动画判断是空托盘还是托盘+货箱。快照里的托盘编码是掩码，不能用来做这件事。
    /// </summary>
    [HttpGet]
    [DisplayName("立体库容器查询")]
    public async Task<WmsRack3DContainerVo> GetContainer([FromQuery] string code)
    {
        var value = (code ?? "").Trim();
        if (value.Length == 0) throw Oops.Oh("请输入托盘/容器编码");
        var container = await _containerRep.GetFirstAsync(c => c.Code == value)
            ?? throw Oops.Oh($"未找到容器：{value}");

        // 口径对齐：与库位看板 items / 3D 快照一样排除「已清空」行，只统计数量大于 0 的装载行。
        // 三处口径必须一致，否则会出现「入库动画有货箱、完成后快照只剩托盘」。
        var rows = await _contentRep.AsQueryable()
            .Where(c => c.ContainerId == container.Id && c.Quantity > 0
                        && c.Status != WmsContainerContentStatusEnum.Cleared)
            .Select(c => new
            {
                c.SkuId,
                SkuCode = c.Sku.Code,
                SkuName = c.Sku.Name,
                SkuUnit = c.Sku.Unit,
                c.Unit,
                BatchNo = c.Batch.BatchNo,
                c.Quantity
            }).ToListAsync();

        var items = rows.Select(r => new WmsRack3DContainerItemVo
        {
            SkuId = r.SkuId,
            SkuCode = r.SkuCode ?? "",
            SkuName = r.SkuName ?? "",
            Unit = r.Unit ?? r.SkuUnit ?? "",
            BatchNo = r.BatchNo ?? "",
            Qty = r.Quantity,
            ContainerCode = container.Code
        }).ToList();

        var total = items.Sum(i => i.Qty);
        var level = total switch { <= 0 => 0, < 10 => 1, < 50 => 2, _ => 3 };
        return new WmsRack3DContainerVo
        {
            Code = container.Code,
            ContainerType = (int)container.ContainerType,
            ContainerLong = container.ContainerLong,
            ContainerWide = container.ContainerWide,
            ContainerHeight = container.ContainerHeight,
            LoadLevel = level,
            HasCargo = level > 0,
            Items = items
        };
    }

    /// <summary>
    /// 创建库位看板任务：入库/出库/移库。
    /// 盘点不建任务，走 CheckQuantity（直接委托库位看板 Check，由它写库存流水）。
    /// 返回统一 WmsLocationOpResultVo（任务号/单号/提示），3D 页面据此展示右侧任务卡并开始设备动画。
    /// </summary>
    // 显式指定路由名：框架默认会把 Create/Get/Update 等标准动词前缀从 Action 名里剥掉
    // （CreateTask 会被映射成 /task，和「GET 详情 /location」同一套规则），
    // 这里固定成 createTask，前端 API 路径才与其它页面保持一致、不随框架约定漂移。
    [ApiDescriptionSettings(Name = "CreateTask")]
    [HttpPost]
    [DisplayName("立体库创建库位任务")]
    public async Task<WmsLocationOpResultVo> CreateTask(WmsRack3DOperationInput input)
    {
        if (input.LocationId <= 0) throw Oops.Oh("请选择库位");
        var opt = (input.OptType ?? "").Trim().ToLowerInvariant();
        switch (opt)
        {
            // 托盘直接出入库：只建设备任务，不建单、不动物料账，与库位看板「托盘出入库」完全一致
            case "in":
            case "out":
                return await _location.DeviceInOut(new LocationDeviceInOutInput
                {
                    LocationId = input.LocationId,
                    Direction = opt == "in" ? "In" : "Out",
                    ContainerCode = input.ContainerCode
                });

            // 移库：整托移动（SkuId=0），目标校验/双深阻挡由看板 Move 统一处理
            case "move":
                if (input.TargetLocationId <= 0) throw Oops.Oh("请选择移库目标库位");
                return await _location.Move(new LocationMoveInput
                {
                    LocationId = input.LocationId,
                    TargetLocationId = input.TargetLocationId,
                    SkuId = 0,
                    BatchNo = null,
                    Remark = input.Remark ?? "立体库3D页面移库"
                });

            // 盘点走 CheckQuantity（不经任务中心），其余类型一律拦截
            default:
                throw Oops.Oh($"不支持的操作类型（{input.OptType}）");
        }
    }

    /// <summary>
    /// 立体库盘点：把 3D 页面入参映射为库位看板盘点入参，统一委托 WmsLocationService.Check。
    /// 【流水口径】看板按盘盈/盘亏差异走 WmsStockService.InAsync/OutAsync 写库存流水，
    ///   再同步装载明细、补建缺失统计行并按装载汇总刷新总库存，全过程在同一事务内完成。
    /// 【演示模式】前端演示开关打开时不调用本接口（纯前端模拟），只有「真实」模式盘点才写库留痕。
    /// 【幂等/事务】沿用 Check 的既有口径，本方法只做参数校验与编排，不直接碰库存表。
    /// </summary>
    [ApiDescriptionSettings(Name = "CheckQuantity")]
    [HttpPost]
    [DisplayName("立体库盘点")]
    public async Task<WmsLocationOpResultVo> CheckQuantity(WmsRack3DOperationInput input)
    {
        if (input.LocationId <= 0) throw Oops.Oh("请选择库位");
        if (input.SkuId <= 0) throw Oops.Oh("请选择物料");
        if (input.Qty < 0) throw Oops.Oh("实盘数量不能为负数");

        return await _location.Check(new LocationCheckInput
        {
            LocationId = input.LocationId,
            SkuId = input.SkuId,
            RealQty = input.Qty,
            BatchNo = input.BatchNo,
            Remark = input.Remark ?? "立体库3D页面盘点"
        });
    }

    /// <summary>
    /// 修改完成：把 3D 页面播完设备动作的任务收口到数据库。
    /// 按当前状态自动补齐缺失的前置状态（Start / DeviceCallback），最后 Finish 结算托盘与库存。
    /// 幂等：已完成的任务直接返回提示，不重复结算。
    /// </summary>
    [HttpPost]
    [DisplayName("立体库任务修改完成")]
    public async Task<WmsLocationOpResultVo> CompleteTask([FromQuery] long taskId)
    {
        if (taskId <= 0) throw Oops.Oh("请选择任务");
        var task = await _taskRep.GetByIdAsync(taskId) ?? throw Oops.Oh($"任务不存在（Id={taskId}）");
        var steps = new List<string>();

        // ① 未下发 → 下发（待定/待处理/重新执行）
        if (task.Status is WmsTaskStatusEnum.Undefined or WmsTaskStatusEnum.Waiting or WmsTaskStatusEnum.Retry)
        {
            await _task.Start(taskId);
            steps.Add("已下发");
            task = await _taskRep.GetByIdAsync(taskId) ?? task;
        }

        // ② 执行中 → 设备回报完成（3D 动画播完即视为设备动作完成；真实设备回报会自行推进）
        if (task.Status == WmsTaskStatusEnum.Running)
        {
            await _task.DeviceCallback(taskId, true);
            steps.Add("设备动作已完成");
            task = await _taskRep.GetByIdAsync(taskId) ?? task;
        }

        // ③ 设备已完成 → 业务收口（托盘台账/库存流水/任务状态）
        if (task.Status == WmsTaskStatusEnum.DeviceDone)
        {
            await _task.Finish(taskId);
            steps.Add("任务已完成并写库");
        }
        else if (task.Status != WmsTaskStatusEnum.Done)
        {
            throw Oops.Oh($"任务当前状态无法完成（{task.Status}）");
        }

        return new WmsLocationOpResultVo
        {
            TaskId = task.Id,
            TaskNo = task.TaskNo,
            Message = steps.Count == 0
                ? $"任务 {task.TaskNo} 已是完成状态，无需重复收口"
                : $"任务 {task.TaskNo}：{string.Join("，", steps)}"
        };
    }
}
