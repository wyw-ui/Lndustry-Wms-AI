using System.Text.Json;

namespace Wms.Application;

/// <summary>
/// 统一任务服务（wms_task：拣货/上架/移库任务合并后的新任务中心）
///
/// 【双写过渡策略 · 重要】
///   旧表 wms_pick_task / wms_putaway_task 的存量数据与已有页面不动（以库内实际结构为准、不动历史数据），
///   三个创建点（波次下发出库任务、质检合格生成上架、免检收货生成上架）在落任务数据时同步一行
///   wms_task + 明细——新旧两套并行，新任务中心页/设备调度读 wms_task，旧流程页继续读旧表，互不影响。
///   出库链路（先出库后拣货）分两条，不混用创建编排：
///   ① 波次/出库单：按「库位+托盘」下发多个 wms_task「出库设备任务」，硬件完成时逐个结算，
///      全部任务完成后才聚合生成一张 wms_pick_task「拣货业务任务」；
///   ② 库位看板快捷出库：单库位单托盘单任务 + 建快捷单 + 发起锁量时补记台账锁定 + 单任务单张拣货任务。
///   两条链路只复用「锁量/释放/结算/设备协议」这类原子能力；拣货任务不进任务中心，
///   不再双写 wms_task 镜像行——否则「完成一条设备任务」会冒出第二条待执行任务并二次结算重复扣量。
///   全量迁移完成后，只需把旧表写入删掉，双写助手即成为唯一写入路径。
///
/// 【双向同步 · 防僵尸任务】
///   镜像行通过 RelatedTaskId 记住旧任务Id（上架明细另用 OrderDetailId 记旧明细Id），
///   旧流程的状态变化（下发/异常/恢复/撤销）由调用方事务内回写统一任务
///   （SyncPickTaskAsync / SyncPutawayTaskAsync / SyncPutawayAllocatedAsync）——
///   否则旧表已完成而统一任务永远「待处理」，任务中心与工作台统计全被僵尸任务撑爆。
/// 【上架反向收口】点「上架」即按库位下发待执行设备任务，上架任务保持「上架中」；
///   任务中心执行完成后由 FinishPutawayOnDeviceDoneAsync 回写 wms_putaway_task / wms_inbound_order 完成。
/// 【入库统一结算】任意入库任务的完成都经 SettleInboundTaskAsync 走库存门面：
///   快捷入库 InAsync 改账写流水、上架链路落位留痕，并按明细增量容器装载明细（库位级实物）。
/// 【完成统一刷新】设备任务执行完成（Done）一律经 SyncContainerByTaskAsync 收口，结算后按任务仓库
///   调用 WmsStockService.RefreshTotalFromContentAsync 刷新统计总库存；盘点单 / 库位盘点两条独立完成路径同样调用该门面。
///
/// 【状态机】0待定 → 1待处理 →(下发) 2执行中 →(完成) 3设备操作已完成 →(业务回调) 4回调执行完；
///   失败分支：5设备操作执行失败 / 6操作失败待处理 →(重新执行) 7重新执行 → 回到 2。
///   本服务提供 Start/Finish/Fail/Retry 四个流转入口，均校验前置状态防越步。
///
/// 【删除语义】wms_task 无 is_delete 列 → 继承 WmsHardCrudService（物理删除）；
///   仅「待处理/待定」的任务允许删，进行中的任务必须先作废防止现场作业悬空。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsTaskService : WmsHardCrudService<WmsTask, WmsTaskPageInput, WmsTaskVo>
{
    /// <summary>「上架」生成的「库位设备任务」标记：用于把新任务与旧链路镜像行区分开（镜像行 Remark 为空）。
    /// 常量值一经产生数据不得修改，否则已下发的设备任务会被误判成镜像行。</summary>
    private const string PutawayDeviceTaskRemark = "上架确认库位设备任务";

    /// <summary>是否“关联上架任务的入库设备任务”：普通上架、看板入库、历史镜像共用此基础锚点</summary>
    private static bool IsPutawayRelatedInboundTask(WmsTask task) =>
        task.OptType == WmsTaskOptTypeEnum.Inbound
        && task.OrderType == WmsTaskOrderTypeEnum.InboundTask
        && task.RelatedTaskId is > 0;

    /// <summary>是否「上架」生成的库位设备任务（看板快捷入库、历史镜像行不在此列）</summary>
    private static bool IsPutawayDeviceTask(WmsTask task) =>
        IsPutawayRelatedInboundTask(task)
        && task.Remark != null
        && task.Remark.Contains(PutawayDeviceTaskRemark);

    /// <summary>
    /// 「库位看板快捷入库」设备任务标记：与上架任务关联（完成时回写上架任务/入库单），
    /// 但入库单由看板直接建单、没有收货入账环节——结算时必须走 InAsync 增加总账，
    /// 不能按上架链路的「收货已入账、只落位留痕」处理。
    /// </summary>
    internal const string BoardInboundDeviceRemark = "库位看板快捷入库任务";

    /// <summary>是否库位看板快捷入库任务（关联上架任务，但总账未在收货时入过）</summary>
    private static bool IsBoardInboundDeviceTask(WmsTask task) =>
        IsPutawayRelatedInboundTask(task)
        && task.Remark != null
        && task.Remark.Contains(BoardInboundDeviceRemark);

    /// <summary>有效作业量：优先硬件回写的实际量，未回写（0/空）时退化为应作量；统一口径避免各处重复判断</summary>
    private static decimal EffectiveQty(WmsTaskDetail d) => d.ActualQty > 0 ? d.ActualQty : d.Quantity;

    private readonly SqlSugarRepository<WmsTaskDetail> _detailRep;

    private readonly SqlSugarRepository<WmsPickTaskDetail> _pickDetailRep;

    // 出库任务完成钩子：按设备明细补建拣货任务、波次/订单流转（先出库后拣货新链路）
    private readonly SqlSugarRepository<WmsPickTask> _pickTaskRep;
    private readonly SqlSugarRepository<WmsWave> _waveRep;
    private readonly SqlSugarRepository<WmsOutboundOrder> _outboundOrderRep;

    private readonly SqlSugarRepository<WmsLocation> _locationRep;

    // 仓库主数据：列表/详情按 WarehouseId 批量带出归属仓库名
    private readonly SqlSugarRepository<WmsWarehouse> _warehouseRep;

    // 托盘台账/装载明细：任务完成时按需求同步托盘库位信息（见 SyncContainerByTaskAsync）
    private readonly SqlSugarRepository<WmsContainer> _containerRep;

    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;

    // 移库任务完成收口时逐行写 delta=0 移库流水（任务制：完成任务才改数据）
    private readonly WmsStockService _stock;

    // 移库任务完成时回写来源移库单状态（待执行 → 已完成）
    private readonly SqlSugarRepository<WmsMovementOrder> _movementOrderRep;

    private readonly WmsEncodingRuleService _encodingRuleService;

    // 库位设备任务全部完成后回写上架任务「已完成」并闭环入库单（见 FinishPutawayOnDeviceDoneAsync）
    private readonly SqlSugarRepository<WmsPutawayTask> _putawayTaskRep;

    // 下发弹框选定的托盘需要同步回上架明细，完成结算时可反查该编码定位托盘
    private readonly SqlSugarRepository<WmsPutawayTaskDetail> _putawayDetailRep;

    private readonly SqlSugarRepository<WmsInboundOrder> _inboundOrderRep;

    // 上架入库收口时把批次号解析成批次Id，与装载明细/统计行口径一致
    private readonly SqlSugarRepository<WmsBatch> _batchRep;

    // 上架闭环后按入库单明细回写批次首次入库日期（批次读写统一走 WmsBatchService 门面）
    private readonly SqlSugarRepository<WmsInboundOrderDetail> _inboundDetailRep;

    private readonly WmsBatchService _batchService;

    // 出库设备任务执行完成后，按实际拣出批次回写出库订单明细的批次号（预约批次只作参考）
    private readonly SqlSugarRepository<WmsOutboundOrderDetail> _outboundDetailRep;

    // 库位预占用：建设备任务时登记、任务结束（完成/删除/作废）时删除（见 ReserveByTaskAsync / DeleteByTaskAsync）
    private readonly WmsLocationReservationService _reservation;

    public WmsTaskService(SqlSugarRepository<WmsTask> rep,
        SqlSugarRepository<WmsTaskDetail> detailRep,
        SqlSugarRepository<WmsPickTaskDetail> pickDetailRep,
        SqlSugarRepository<WmsPickTask> pickTaskRep,
        SqlSugarRepository<WmsWave> waveRep,
        SqlSugarRepository<WmsOutboundOrder> outboundOrderRep,
        SqlSugarRepository<WmsLocation> locationRep,
        SqlSugarRepository<WmsWarehouse> warehouseRep,
        SqlSugarRepository<WmsContainer> containerRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        WmsStockService stock,
        SqlSugarRepository<WmsMovementOrder> movementOrderRep,
        WmsEncodingRuleService encodingRuleService,
        SqlSugarRepository<WmsPutawayTask> putawayTaskRep,
        SqlSugarRepository<WmsPutawayTaskDetail> putawayDetailRep,
        SqlSugarRepository<WmsInboundOrder> inboundOrderRep,
        SqlSugarRepository<WmsBatch> batchRep,
        SqlSugarRepository<WmsInboundOrderDetail> inboundDetailRep,
        WmsBatchService batchService,
        SqlSugarRepository<WmsOutboundOrderDetail> outboundDetailRep,
        WmsLocationReservationService reservation) : base(rep)
    {
        _detailRep = detailRep;
        _pickDetailRep = pickDetailRep;
        _pickTaskRep = pickTaskRep;
        _waveRep = waveRep;
        _outboundOrderRep = outboundOrderRep;
        _locationRep = locationRep;
        _warehouseRep = warehouseRep;
        _containerRep = containerRep;
        _contentRep = contentRep;
        _stock = stock;
        _movementOrderRep = movementOrderRep;
        _encodingRuleService = encodingRuleService;
        _putawayTaskRep = putawayTaskRep;
        _putawayDetailRep = putawayDetailRep;
        _inboundOrderRep = inboundOrderRep;
        _batchRep = batchRep;
        _inboundDetailRep = inboundDetailRep;
        _batchService = batchService;
        _outboundDetailRep = outboundDetailRep;
        _reservation = reservation;
    }

    #region 查询

    /// <summary>
    /// 分页查询：① 过滤 → ② 同波次/同订单聚拢（WaveId=0 的非波次任务再按 OrderId 聚拢）
    /// → ③ 组内按 SortOrder 升序 → ④ 创建时间/Id 兜底 → ⑤ 分页。
    /// 再按本页任务的源/目标库位Id 批量补出库位名称与编码（一次 IN 查询，避免每行回表）。
    /// 这里不复用基类 GetPage，因为基类固定创建时间倒序，无法满足任务中心的分组排序。
    /// </summary>
    public override async Task<SqlSugarPagedList<WmsTaskVo>> GetPage([FromQuery] WmsTaskPageInput input)
    {
        var page = (await ApplyFilter(Rep.AsQueryable(), input)
                .OrderBy(u => u.CreateTime, OrderByType.Desc)
                .OrderBy(u => u.WaveId, OrderByType.Asc)
                .OrderBy(u => u.OrderId ?? 0, OrderByType.Asc)
                .OrderBy(u => u.SortOrder, OrderByType.Asc) 
                .OrderBy(u => u.Status, OrderByType.Asc)
                .OrderBy(u => u.Id, OrderByType.Asc)
                .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsTask, WmsTaskVo>();
        await FillLocationNamesAsync(page.Items);
        return page;
    }

    /// <summary>
    /// 批量带出归属仓库名 + 源/目标库位的名称与编码：
    ///   仓库与库位均按本页 Id 一次 IN 查询（先分页再补名称，查询量恒定且不影响总数）；
    ///   入库源位 / 出库目标位是设备零点（无库位主数据）→ 按 WmsConst.ZeroPointLocation 补「零点库位」；
    ///   库位主数据已被清理时保持空串，由前端显示「—」。
    /// </summary>
    private async Task FillLocationNamesAsync(IEnumerable<WmsTaskVo> vos)
    {
        var list = vos.ToList();
        FillZeroPointLocations(list);
        await FillWarehouseNamesAsync(list);
        await FillLocationCodesAsync(list);
    }

    /// <summary>零点侧没有库位主数据：按操作方向先补「零点库位」，避免后续按 Id 查询漏掉该侧</summary>
    private static void FillZeroPointLocations(List<WmsTaskVo> list)
    {
        foreach (var vo in list)
        {
            if (vo.OptType == WmsTaskOptTypeEnum.Inbound && vo.SourceLocationId is not > 0)
                FillZeroPointLocation(vo, isSource: true);
            if (vo.OptType == WmsTaskOptTypeEnum.Outbound && vo.TargetLocationId is not > 0)
                FillZeroPointLocation(vo, isSource: false);
        }
    }

    /// <summary>按本页 WarehouseId 一次 IN 查询带出归属仓库名（先分页再补，查询次数不随行数增长）</summary>
    private async Task FillWarehouseNamesAsync(List<WmsTaskVo> list)
    {
        var whIds = list.Select(v => v.WarehouseId).Where(id => id > 0).Distinct().ToList();
        if (whIds.Count == 0) return;

        var whNames = (await _warehouseRep.AsQueryable()
                .Where(w => whIds.Contains(w.Id))
                .Select(w => new { w.Id, w.Name })
                .ToListAsync())
            .ToDictionary(w => w.Id, w => w.Name ?? "");

        foreach (var vo in list)
            vo.WarehouseName = whNames.GetValueOrDefault(vo.WarehouseId) ?? "";
    }

    /// <summary>按本页源/目标库位Id 一次 IN 查询补出编码与名称；主数据已清理时保持空串由前端显示「—」</summary>
    private async Task FillLocationCodesAsync(List<WmsTaskVo> list)
    {
        var ids = list.SelectMany(v => new long?[] { v.SourceLocationId, v.TargetLocationId })
            .Where(id => id is > 0).Select(id => id!.Value).Distinct().ToList();
        if (ids.Count == 0) return;

        var locs = (await _locationRep.AsQueryable()
            .Where(l => ids.Contains(l.Id))
            .Select(l => new { l.Id, l.Code, l.Name })
            .ToListAsync()).ToDictionary(l => l.Id);

        foreach (var vo in list)
        {
            if (vo.SourceLocationId is > 0 && locs.TryGetValue(vo.SourceLocationId.Value, out var from))
            {
                vo.SourceLocationCode = from.Code;
                vo.SourceLocationName = from.Name ?? "";
            }

            if (vo.TargetLocationId is > 0 && locs.TryGetValue(vo.TargetLocationId.Value, out var to))
            {
                vo.TargetLocationCode = to.Code;
                vo.TargetLocationName = to.Name ?? "";
            }
        }
    }

    /// <summary>零点侧没有库位主数据，按操作方向把「零点库位」补到对应一侧（列表/详情同口径）</summary>
    private static void FillZeroPointLocation(WmsTaskVo vo, bool isSource)
    {
        if (isSource)
        {
            vo.SourceLocationCode = WmsConst.ZeroPointLocation.Code;
            vo.SourceLocationName = WmsConst.ZeroPointLocation.Name;
        }
        else
        {
            vo.TargetLocationCode = WmsConst.ZeroPointLocation.Code;
            vo.TargetLocationName = WmsConst.ZeroPointLocation.Name;
        }
    }

    /// <summary>分页过滤：按类型/操作/状态/仓库/波次/单据/单号组合过滤；排序由 GetPage 按波次/订单分组 + SortOrder 升序处理</summary>
    protected override ISugarQueryable<WmsTask> ApplyFilter(ISugarQueryable<WmsTask> query, WmsTaskPageInput input)
    {
        query = query.WhereIF(input.OrderType.HasValue, u => u.OrderType == input.OrderType)
            .WhereIF(input.OptType.HasValue, u => u.OptType == input.OptType)
            .WhereIF(input.Status.HasValue, u => u.Status == input.Status)
            .WhereIF(input.WarehouseId.HasValue, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.WaveId.HasValue, u => u.WaveId == input.WaveId)
            // 兼容历史波次任务（旧口径把波次Id冗余写进 OrderId）与新口径（波次链 OrderId=0，锚点只认 WaveId）
            .WhereIF(input.OrderId.HasValue, u => u.OrderId == input.OrderId || u.WaveId == input.OrderId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.TaskNo), u => u.TaskNo!.Contains(input.TaskNo));

        // 关键字兜底：搜任务单号 / 执行人姓名（基类 Keyword）
        query = query.WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
            u => u.TaskNo!.Contains(input.Keyword!) || u.ExecutorUserName!.Contains(input.Keyword!));
        return query;
    }

    /// <summary>详情：头 + 明细（带出物料编码/名称，前端任务详情抽屉直接渲染）</summary>
    public override async Task<WmsTaskVo> GetDetail([FromQuery] long id)
    {
        var entity = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("任务不存在");

        var vo = entity.Adapt<WmsTaskVo>();
        await FillLocationNamesAsync(new[] { vo }); // 详情与列表同口径，一并带出库位名称

        var details = (await _detailRep.AsQueryable()
                .Where(d => d.TaskId == id)
                .Includes(d => d.Sku)
                .OrderBy(d => d.Id)
                .ToListAsync())
            .Select(MapTaskDetail)
            .ToList();

        // 历史任务明细可能只落了库位 Id（早期移库/托盘任务写入时未冗余编码），详情里按 Id 补全，
        // 避免任务中心展开行只显示一串 Id。新任务在创建时已同步写入编码，这里通常不会命中。
        await FillMissingDetailLocationCodesAsync(details);

        vo.Details = details;
        return vo;
    }

    /// <summary>任务明细实体 → 详情行（物料编码/名称从 Sku 导航带出）</summary>
    private static WmsTaskDetailVo MapTaskDetail(WmsTaskDetail d) => new()
    {
        Id = d.Id,
        TaskId = d.TaskId,
        SkuId = d.SkuId,
        SkuCode = d.Sku?.Code ?? "",
        SkuName = d.Sku?.Name ?? "",
        SpecDesc = d.SpecDesc,
        BatchNo = d.BatchNo,
        ContainerCode = d.ContainerCode,
        LocationId = d.LocationId,
        LocationCode = d.LocationCode,
        ToLocationId = d.ToLocationId,
        ToLocationCode = d.ToLocationCode,
        OrderDetailId = d.OrderDetailId,
        Quantity = d.Quantity,
        ActualQty = d.ActualQty,
        Remark = d.Remark
    };

    /// <summary>历史明细缺库位编码时按库位 Id 一次 IN 查询补全（源位/目标位各自补齐）</summary>
    private async Task FillMissingDetailLocationCodesAsync(List<WmsTaskDetailVo> details)
    {
        var missing = details.Where(d => (d.LocationId > 0 && string.IsNullOrEmpty(d.LocationCode))
                                         || (d.ToLocationId > 0 && string.IsNullOrEmpty(d.ToLocationCode))).ToList();
        if (missing.Count == 0) return;

        var locIds = missing.SelectMany(d => new[] { d.LocationId ?? 0, d.ToLocationId })
            .Where(x => x > 0).Distinct().ToList();
        var locCodes = (await _locationRep.AsQueryable().Where(l => locIds.Contains(l.Id)).ToListAsync())
            .ToDictionary(l => l.Id, l => l.Code);

        foreach (var d in missing)
        {
            if (d.LocationId is > 0 && string.IsNullOrEmpty(d.LocationCode)
                                    && locCodes.TryGetValue(d.LocationId.Value, out var fromCode))
                d.LocationCode = fromCode;
            if (d.ToLocationId > 0 && string.IsNullOrEmpty(d.ToLocationCode)
                                   && locCodes.TryGetValue(d.ToLocationId, out var toCode))
                d.ToLocationCode = toCode;
        }
    }

    /// <summary>删除（物理）：仅「待定/待处理」可删——进行中的任务直接删会让现场作业悬空，必须先走作废。
    /// 头 + 明细放同一事务，避免留下没有明细的孤儿头。</summary>
    public override async Task<bool> Delete([FromQuery] long id)
    {
        var task = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("任务不存在");
        if (task.Status != WmsTaskStatusEnum.Undefined && task.Status != WmsTaskStatusEnum.Waiting)
            throw Oops.Oh($"任务当前状态为「{task.Status.GetDescription()}」，只有待定/待处理的任务可以删除");

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            // 待执行出库任务被删除时，先归还它锁定的装载量（明细还在，才能定位到装载行）
            if (task.OptType == WmsTaskOptTypeEnum.Outbound) await ReleaseOutboundLockAsync(id);

            await _detailRep.AsDeleteable().Where(d => d.TaskId == id).ExecuteCommandAsync();
            // 任务不再执行 → 一并删除它的库位预占，避免库位被已删任务长期占用
            await _reservation.DeleteByTaskAsync(id);
            var ok = await base.Delete(id);

            db.Ado.CommitTran();
            return ok;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    #endregion 查询

    /// <summary>
    /// 构建设备任务的协议数据（JSON格式）
    /// 用于下发给设备执行的坐标和任务信息
    /// 【可见性】刻意 internal：纯内部协议组装助手，绝不暴露成 HTTP 接口
    /// （public 方法会被 Furion 动态 API 扫描成 /api/wmsTask/buildDeviceTaskData 端点）。
    /// </summary>
    /// <param name="deviceTask">设备任务</param>
    /// <returns>协议数据 JSON 字符串</returns>
    internal static string BuildDeviceTaskData(WmsTask deviceTask)
    {
        // SortedDictionary 对应 Java 的 TreeMap（按键自然排序）
        var protocolData = new SortedDictionary<string, object>
        {
            ["id"] = deviceTask.Id,
            ["trow_num"] = deviceTask.TargetRowNo,
            ["tcol_num"] = deviceTask.TargetColNo,
            ["tlayer_num"] = deviceTask.TargetLayerNo,
            ["srow_num"] = deviceTask.SourceRowNo,
            ["scol_num"] = deviceTask.SourceColNo,
            ["slayer_num"] = deviceTask.SourceLayerNo
        };
        return JsonSerializer.Serialize(protocolData);
    }

    #region 状态流转（设备/现场作业统一入口）

    /// <summary>下发任务：待定/待处理/重新执行 → 执行中（现场开始作业或设备开始调度）。
    /// 上架库位设备任务额外校验目标库位无托盘在库（一个库位只允许一个托盘，占位需先出库到缓存位）。
    /// 条件更新收口：并发下状态已被他人流转时受影响 0 行 → 明确报错而不是静默覆盖。</summary>
    [ApiDescriptionSettings(Name = "Start"), HttpPost]
    [DisplayName("下发任务")]
    public async Task<bool> Start([FromQuery] long id)
    {
        var task = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("任务不存在");
        if (task.Status != WmsTaskStatusEnum.Waiting && task.Status != WmsTaskStatusEnum.Undefined &&
            task.Status != WmsTaskStatusEnum.Retry)
            throw Oops.Oh($"只有待定/待处理/重新执行的任务可以下发（当前：{task.Status.GetDescription()}）");
        if (task.WaitForTaskId is > 0)
            throw Oops.Oh("当前库位托盘尚未处理完成，请等待前置出库/移库任务完成后再下发");

        // 入库前拦截：目标库位已有托盘时，现场先把托盘出库到缓存位，空位才能下发入库任务
        if (IsPutawayDeviceTask(task))
        {
            await ValidatePutawayLocationEmptyAsync(task);
        }

        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask { Status = WmsTaskStatusEnum.Running })
            .Where(u => u.Id == id
                        && (u.Status == WmsTaskStatusEnum.Waiting || u.Status == WmsTaskStatusEnum.Undefined ||
                            u.Status == WmsTaskStatusEnum.Retry))
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("任务状态已被其他操作变更，请刷新重试");
        return true;
    }

    /// <summary>标记入库任务正在等待前置托盘出库/移库任务；由下发编排服务在事务内调用。</summary>
    internal async Task MarkWaitForClearTaskAsync(long taskId, long clearTaskId)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask { WaitForTaskId = clearTaskId })
            .Where(u => u.Id == taskId)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("原任务状态已变化，无法建立前置任务等待关系");
    }

    /// <summary>完成任务：执行中/设备操作已完成 → 回调执行完（写完成时间，明细实际量按传入回写，未传保持应作量）。
    /// 条件更新收口：并发重复「完成」时后到者受影响 0 行 → 报错（避免重复把任务置完成）。</summary>
    [ApiDescriptionSettings(Name = "Finish"), HttpPost]
    [DisplayName("完成任务")]
    public async Task<bool> Finish([FromQuery] long id)
    {
        var task = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("任务不存在");
        if (task.Status != WmsTaskStatusEnum.Running && task.Status != WmsTaskStatusEnum.DeviceDone)
            throw Oops.Oh($"只有执行中/设备已完成的任务可以完成（当前：{task.Status.GetDescription()}）");

        // 【原子性 · 关键】实际量兜底 + 状态置完成 + 台账同步必须同一事务：同步失败整体回滚，
        // 任务保持「执行中」可重试，杜绝「任务已 Done 但托盘/库存没同步」的半成品状态，
        // 也杜绝回写了虚高 ActualQty 后同步失败、重试按假数入账的账实错乱。
        // （曾出现：移库同步抛错 → 任务卡完成态、货没搬、只留了一半流水）。
        await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            // ① 未显式回写实际量的明细，实际量兜底为应作量（等价「全部干完」）；须在台账同步前完成
            await _detailRep.AsUpdateable()
                .SetColumns(d => new WmsTaskDetail { ActualQty = d.Quantity })
                .Where(d => d.TaskId == id && d.ActualQty == 0)
                .ExecuteCommandAsync();

            // ② 原子条件收口：仅执行中/设备已完成可置 Done，并发重复 Finish 后到者受影响 0 行直接回滚
            var affected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsTask { Status = WmsTaskStatusEnum.Done, FinishTime = DateTime.Now })
                .Where(u => u.Id == id &&
                            (u.Status == WmsTaskStatusEnum.Running || u.Status == WmsTaskStatusEnum.DeviceDone))
                .ExecuteCommandAsync();
            if (affected == 0) throw Oops.Oh("任务状态已被其他操作变更，请刷新重试");

            // ③ 任务完成 → 按语义同步托盘台账（入库绑定 / 出库解绑 / 移库跟随，幂等）；
            //    事务内读得到刚置的 Done 状态，SyncContainerByTaskAsync 的「只对已完成任务生效」检查照常放行
            await SyncContainerByTaskAsync(id);
        });
        return true;
    }

    /// <summary>任务失败：执行中/设备已完成 → 操作失败待处理（必填失败原因，进异常队列）。
    /// 条件更新收口，同上。</summary>
    [ApiDescriptionSettings(Name = "Fail"), HttpPost]
    [DisplayName("任务失败")]
    public async Task<bool> Fail([FromQuery] long id, [FromQuery] string reason)
    {
        if (string.IsNullOrWhiteSpace(reason)) throw Oops.Oh("任务失败必须填写失败原因");
        var task = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("任务不存在");
        if (task.Status != WmsTaskStatusEnum.Running && task.Status != WmsTaskStatusEnum.DeviceDone)
            throw Oops.Oh($"只有执行中/设备已完成的任务可以标记失败（当前：{task.Status.GetDescription()}）");

        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask { Status = WmsTaskStatusEnum.Failed, AbnormalReason = reason })
            .Where(u => u.Id == id &&
                        (u.Status == WmsTaskStatusEnum.Running || u.Status == WmsTaskStatusEnum.DeviceDone))
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("任务状态已被其他操作变更，请刷新重试");
        // 失败态不再执行 → 删除库位预占（重新执行时由 Retry 复核并重新登记），避免库位被漏占。
        // 但「设备已完成 → 标失败」说明货可能已经落到目标库位，预占保留到重试/超时，防止库位被再次分配。
        if (task.Status != WmsTaskStatusEnum.DeviceDone) await _reservation.DeleteByTaskAsync(id);
        return true;
    }

    /// <summary>重新执行：操作失败待处理/设备操作执行失败 → 重新执行（保留原失败原因供复盘，下发后进入执行中）。
    /// 条件更新收口，同上。</summary>
    [ApiDescriptionSettings(Name = "Retry"), HttpPost]
    [DisplayName("重新执行")]
    public async Task<bool> Retry([FromQuery] long id)
    {
        var task = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("任务不存在");
        if (task.Status != WmsTaskStatusEnum.Failed && task.Status != WmsTaskStatusEnum.DeviceFailed)
            throw Oops.Oh($"只有失败状态的任务可以重新执行（当前：{task.Status.GetDescription()}）");

        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask { Status = WmsTaskStatusEnum.Retry })
            .Where(u => u.Id == id &&
                        (u.Status == WmsTaskStatusEnum.Failed || u.Status == WmsTaskStatusEnum.DeviceFailed))
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("任务状态已被其他操作变更，请刷新重试");

        // 失败时预占已删除，重新执行要重新占位：先复核库位是否已被其它在途任务抢走，再登记预占
        task.Status = WmsTaskStatusEnum.Retry;
        await _reservation.EnsureRetryLocationsFreeAsync(task);
        await _reservation.ReserveByTaskAsync(task);
        return true;
    }

    /// <summary>
    /// 【设备回执 · 补齐状态机缺口】设备回报成功 → DeviceDone(3)，失败 → DeviceFailed(5)。
    /// 原本这两个枚举值只有读取点、没有任何写入点，导致 Finish 只能从 Running 直接跳 Done，
    /// 无法区分「设备已搬完但业务未收口」与「现场人工结案」。这里只改状态、不落账，
    /// 台账仍由 Finish 统一收口；条件更新防重复回报。
    /// </summary>
    [ApiDescriptionSettings(Name = "DeviceCallback"), HttpPost]
    [DisplayName("设备任务回报")]
    public async Task<bool> DeviceCallback([FromQuery] long id, [FromQuery] bool success,
        [FromQuery] string? reason = null)
    {
        var task = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("任务不存在");
        if (task.Status != WmsTaskStatusEnum.Running)
            throw Oops.Oh($"只有执行中的任务可以接收设备回报（当前：{task.Status.GetDescription()}）");
        if (!success && string.IsNullOrWhiteSpace(reason)) throw Oops.Oh("设备回报失败必须填写原因");

        var affected = success
            ? await Rep.AsUpdateable()
                .SetColumns(u => new WmsTask { Status = WmsTaskStatusEnum.DeviceDone })
                .Where(u => u.Id == id && u.Status == WmsTaskStatusEnum.Running)
                .ExecuteCommandAsync()
            : await Rep.AsUpdateable()
                .SetColumns(u => new WmsTask { Status = WmsTaskStatusEnum.DeviceFailed, AbnormalReason = reason! })
                .Where(u => u.Id == id && u.Status == WmsTaskStatusEnum.Running)
                .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("任务状态已被其他操作变更，请刷新重试");
        // 设备回报失败 → 任务不会自己走完，删除库位预占（重新执行时由 Retry 复核并重新登记）
        if (!success) await _reservation.DeleteByTaskAsync(id);
        return true;
    }

    #endregion 状态流转

    #region 双写助手（internal：仅供三个创建点所在服务调用，不出 HTTP 接口）

    /// <summary>
    /// 统一任务号取号：查重后跳过已落库（含软删）RW 单号，避免唯一索引撞号。
    /// </summary>
    private Task<string> GenerateTaskNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.TaskNo,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(t => t.TaskNo == code));

    /// <summary>
    /// 查询上架任务关联设备任务的“上架明细Id → 设备任务状态”映射，供 wmsPutawayTask/detail 直接回填明细行。
    /// 【关联口径】wms_task.RelatedTaskId = 上架任务Id；wms_task_detail.OrderDetailId = 上架明细Id。
    /// 【兼容】历史看板入库未写 OrderDetailId，查询阶段 LEFT JOIN 上架明细按物料/批次/目标库位兜底映射（不改库）。
    /// 【覆盖】真实设备任务优先于历史镜像；同一明细多条真实任务时按状态优先级聚合，避免完成态掩盖异常/在途。
    /// </summary>
    internal async Task<Dictionary<long, WmsTaskStatusEnum>> GetPutawayDeviceTaskStatusesAsync(long putawayTaskId)
    {
        // ① 查询阶段完成三表关联：任务明细 → 上架任务 → 上架明细（历史看板入库按业务键兜底）
        var rows = await _detailRep.AsQueryable()
            .LeftJoin<WmsPutawayTaskDetail>((d, p) => d.OrderDetailId == 0
                                                      && p.TaskId == putawayTaskId
                                                      && p.SkuId == d.SkuId
                                                      && p.BatchNo == d.BatchNo
                                                      && p.ToLocationId == d.ToLocationId)
            .InnerJoin<WmsTask>((d, p, t) => t.Id == d.TaskId)
            .Where((d, p, t) => t.RelatedTaskId == putawayTaskId
                                && t.OrderType == WmsTaskOrderTypeEnum.InboundTask)
            .Select((d, p, t) => new
            {
                // 新数据用库内 OrderDetailId；历史看板入库用 JOIN 命中的上架明细 Id
                OrderDetailId = p.Id > 0 ? p.Id : d.OrderDetailId,
                t.Status,
                t.Remark
            })
            .ToListAsync();
        if (rows.Count == 0) return new();

        // ② 按明细分组：真实任务覆盖镜像行；多任务时取最需要关注的状态
        var result = new Dictionary<long, WmsTaskStatusEnum>();
        foreach (var group in rows.GroupBy(r => r.OrderDetailId))
        {
            var real = group.Where(r => !IsPutawayMirrorRemark(r.Remark)).ToList();
            var source = real.Count > 0 ? real : group.ToList();
            result[group.Key] = source.OrderByDescending(r => PutawayTaskStatusPriority(r.Status)).First().Status;
        }
        return result;
    }

    /// <summary>镜像行没有上架/看板设备任务备注；真实设备任务带专用备注，用于状态覆盖顺序</summary>
    private static bool IsPutawayMirrorRemark(string? remark)
        => string.IsNullOrWhiteSpace(remark)
           || (!remark.Contains(PutawayDeviceTaskRemark)
               && !remark.Contains(BoardInboundDeviceRemark));

    /// <summary>上架明细状态聚合优先级：异常/重做/在途优先于完成，避免部分完成被单条 Done 掩盖</summary>
    private static int PutawayTaskStatusPriority(WmsTaskStatusEnum status) => status switch
    {
        WmsTaskStatusEnum.DeviceFailed or WmsTaskStatusEnum.Failed => 100,
        WmsTaskStatusEnum.Retry => 90,
        WmsTaskStatusEnum.Running => 80,
        WmsTaskStatusEnum.Waiting => 70,
        WmsTaskStatusEnum.DeviceDone => 60,
        WmsTaskStatusEnum.Undefined => 50,
        _ => 0 // Done
    };

    /// <summary>批量统一任务号取号：与单个入口同查重口径，供一次建多任务场景使用。</summary>
    private Task<List<string>> GenerateTaskNosAsync(int count)
        => _encodingRuleService.GenerateManyUniqueAsync(WmsConst.EncodingBizCode.TaskNo, count,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(t => t.TaskNo == code));

    /// <summary>拣货单号取号：wms_pick_task.order_no 为唯一索引，软删行同样占号，查重需 ClearFilter。</summary>
    private Task<string> GeneratePickTaskNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.PickTask,
            code => _pickTaskRep.AsQueryable().ClearFilter().AnyAsync(t => t.OrderNo == code));

    /// <summary>
    /// 点「上架」后按「目标库位」创建待执行的入库设备任务（wms_task + wms_task_detail）。
    ///
    /// 【为什么按库位拆任务】设备协议一次只认一对源/目标坐标，一个库位一张任务；
    ///   上架策略把一条明细按承重拆到多个库位后，明细与任务一一对应，任务中心「详细」
    ///   能直接看到「哪个库位放哪个物料多少」。
    /// 【状态】点「上架」只代表库位已下发，货还没被设备搬到位：任务落「待处理」(1)、实际量 0，
    ///   由任务中心 下发(2) → 设备回报(3) → 完成(4) 走完，才回写上架任务/入库单完成。
    /// 【托盘】普通上架一个库位任务配一个托盘编码：收货不录容器码时按 P{任务单号} 自动建托盘主数据（未入库），
    ///   完成任务时绑定库位、补写装载明细并记库存流水；「仅无托盘库位」上架不建容器，任务明细托盘编码为空，
    ///   完成时只记总账/落位流水，不写容器装载明细。
    /// 【幂等】按「上架明细Id = 任务明细 OrderDetailId」对账：已建过设备任务的明细不再重复建；
    ///   历史镜像行已覆盖的明细同样跳过，避免同一行被两条设备任务重复作业。
    /// </summary>
    /// <param name="task">上架任务</param>
    /// <param name="details">本次上架分配出的上架明细（一行一个目标库位）</param>
    /// <param name="onlyNoPallet">本次是否按「仅无托盘库位」上架：true 时不建托盘、任务明细托盘编码留空</param>
    /// <returns>新建的库位设备任务数</returns>
    internal async Task<int> CreatePutawayDeviceTaskAsync(
        WmsPutawayTask task, List<WmsPutawayTaskDetail> details, bool onlyNoPallet = false)
    {
        if (details.Count == 0) return 0;

        // 新建托盘继承仓库标准额定载重：与上架分配层 WmsPutawayAllocationService「空库位默认承载」同口径，
        // 保证推荐时按载重拆出的多个托盘，落托盘后仍具有同样的承载上限。
        var standardPalletLoad = await WmsPalletLoadHelper.StandardLoadWeightAsync(_containerRep);

        // ① 幂等对账：该上架任务已关联的入库设备任务（含历史镜像行）覆盖了哪些上架明细
        var detailIds = details.Select(d => d.Id).ToList();
        var relatedTaskIds = await Rep.AsQueryable()
            .Where(u => u.RelatedTaskId == task.Id && u.OrderType == WmsTaskOrderTypeEnum.InboundTask)
            .Select(u => u.Id).ToListAsync();
        var covered = relatedTaskIds.Count == 0
            ? new List<long>()
            : await _detailRep.AsQueryable()
                .Where(d => relatedTaskIds.Contains(d.TaskId) && detailIds.Contains(d.OrderDetailId))
                .Select(d => d.OrderDetailId).ToListAsync();
        var todo = details.Where(d => !covered.Contains(d.Id) && d.ToLocationId != null).ToList();
        if (todo.Count == 0) return 0;

        // ② 目标库位坐标一次查出（任务头的设备寻址坐标/前后位）
        var toIds = todo.Select(d => d.ToLocationId!.Value).Distinct().ToList();
        var locs = (await _locationRep.AsQueryable().Where(l => toIds.Contains(l.Id)).ToListAsync())
            .ToDictionary(l => l.Id);

        // 【批量取号】按库位分组数一次生成全部任务号，避免每组各做一次 CAS 取号往返（编号口径不变）
        var groups = todo.GroupBy(d => d.ToLocationId!.Value).ToList();
        var taskNos = await GenerateTaskNosAsync(groups.Count);

        var created = 0;
        for (var gi = 0; gi < groups.Count; gi++)
        {
            var group = groups[gi];
            locs.TryGetValue(group.Key, out var to);
            await CreatePutawayDeviceTaskForLocationAsync(
                task, group.ToList(), to, taskNos[gi], standardPalletLoad, onlyNoPallet);
            created++;
        }

        return created;
    }

    /// <summary>
    /// 按单个目标库位创建一张入库设备任务：① 确定托盘（无托盘模式留空）→ ② 落任务头 → ③ 回填设备协议 → ④ 落明细。
    /// </summary>
    private async Task CreatePutawayDeviceTaskForLocationAsync(WmsPutawayTask task,
        List<WmsPutawayTaskDetail> rows, WmsLocation? to, string taskNo, decimal standardPalletLoad,
        bool onlyNoPallet)
    {
        // 仅无托盘库位：不建 WmsContainer，设备任务明细托盘编码留空；
        // 其它入库链路仍按原口径：优先明细容器码（质检链路），否则按任务号自动建托盘。
        var containerCode = await EnsurePutawayContainerAsync(
            task, taskNo, rows, standardPalletLoad, onlyNoPallet);

        var unified = BuildPutawayDeviceTaskHeader(task, to, taskNo, rows);
        await Rep.InsertAsync(unified);
        await UpdateDeviceTaskDataAsync(unified);
        await InsertPutawayTaskDetailsAsync(task, unified.Id, rows, containerCode);

        // 入库在途：占用目标库位，设备任务结束（完成/删除/作废）时释放
        await _reservation.ReserveByTaskAsync(unified);
    }

    /// <summary>构建入库设备任务头：目标库位坐标 + 零点源位，状态待处理、实际量等设备执行</summary>
    private static WmsTask BuildPutawayDeviceTaskHeader(WmsPutawayTask putawayTask, WmsLocation? to,
        string taskNo, List<WmsPutawayTaskDetail> rows) => new()
    {
        TaskNo = taskNo,
        OrderType = WmsTaskOrderTypeEnum.InboundTask,
        OptType = WmsTaskOptTypeEnum.Inbound,
        OrderId = putawayTask.InboundOrderId,
        LinkType = WmsTaskLinkTypeEnum.Inbound,
        WarehouseId = putawayTask.WarehouseId,
        SourceWarehouseId = putawayTask.WarehouseId,
        TargetWarehouseId = putawayTask.WarehouseId,
        RelatedTaskId = putawayTask.Id,
        ExecutorUserId = putawayTask.OperatorUserId,
        ExecutorUserName = putawayTask.OperatorUserName,
        Quantity = rows.Sum(d => d.Qty),
        TargetLocationId = to?.Id,
        TargetRowNo = to?.RowNo ?? 0,
        TargetColNo = to?.ColNo ?? 0,
        TargetLayerNo = to?.LayerNo ?? 0,
        DepthNo = to?.DepthNo,
        // 源位取零点（收货入库不指定暂存位）
        SourceRowNo = WmsConst.ZeroPointCoord.Row,
        SourceColNo = WmsConst.ZeroPointCoord.Col,
        SourceLayerNo = WmsConst.ZeroPointCoord.Layer,
        Status = WmsTaskStatusEnum.Waiting,
        Remark = $"{PutawayDeviceTaskRemark}：{putawayTask.OrderNo} / 库位 {to?.Code ?? to?.Id.ToString()}"
    };

    /// <summary>
    /// 确定库位设备任务的托盘；
    /// ② 明细已带容器码则校验主数据存在；
    /// </summary>
    private async Task<string> EnsurePutawayContainerAsync(WmsPutawayTask task, string taskNo,
        List<WmsPutawayTaskDetail> rows, decimal standardPalletLoad, bool onlyNoPallet)
    {
        // ① 无托盘库位：不生成容器主数据，任务明细托盘编码留空
        if (onlyNoPallet) return "";
        // ② 已有容器码（质检/有托盘库位）
        var containerCode = rows.FirstOrDefault(d => !string.IsNullOrWhiteSpace(d.ContainerCode))?.ContainerCode;
        if (!string.IsNullOrWhiteSpace(containerCode))
        {
            if (!await _containerRep.IsAnyAsync(c => c.Code == containerCode))
            {
                throw Oops.Oh($"入库托盘【{containerCode}】不存在，请先维护容器主数据");
            }
            return containerCode!;
        }
        return containerCode;
    }

    /// <summary>入库设备任务明细：与「已拆分的库位分布」一一对应，实际量等设备执行后回填</summary>
    private async Task InsertPutawayTaskDetailsAsync(WmsPutawayTask task, long deviceTaskId,
        List<WmsPutawayTaskDetail> rows, string containerCode)
    {
        await _detailRep.Context.Insertable(rows.Select(d => new WmsTaskDetail
        {
            TaskId = deviceTaskId,
            SkuId = d.SkuId,
            DetailOrderId = task.InboundOrderId,
            OrderDetailId = d.Id,
            BatchNo = d.BatchNo,
            ContainerCode = containerCode,
            WarehouseId = task.WarehouseId,
            LocationId = d.FromLocationId,
            // 源位取零点：无暂存位时补「零点库位」编码，有真实暂存位则留空由详情按 Id 带出
            LocationCode = d.FromLocationId > 0 ? "" : WmsConst.ZeroPointLocation.Code,
            ToLocationId = d.ToLocationId ?? 0,
            ToLocationCode = d.ToLocationCode,
            SpecDesc = d.Sku?.Spec,
            Quantity = d.Qty,
            ActualQty = 0,
            Remark = d.Remark
        }).ToList()).ExecuteCommandAsync();
    }

    /// <summary>任务插入后回填设备协议数据（雪花 Id 已回填，协议里的 id 才是真实主键）</summary>
    private async Task UpdateDeviceTaskDataAsync(WmsTask task)
        => await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask { TaskData = BuildDeviceTaskData(task) })
            .Where(u => u.Id == task.Id)
            .ExecuteCommandAsync();

    /// <summary>
    /// 移库任务建任务（order_type=7，源/目标库位从入参带出）：一次移库一个任务，明细一行一个「物料+批次」（整托传全部行）。
    /// finished=true = 调用方已搬完货（移库单留痕），任务直接落 Done；false（默认）= 落「待处理」，
    ///   由任务中心 Start/Finish 流转，**完成时 SyncContainerByTaskAsync 才搬数据**（看板移库任务制）。
    /// 【设备协议】建任务即解析源/目标库位坐标并落 task_data（设备调度直接读，无需再组装）。
    /// </summary>
    internal Task<string> CreateMoveTaskAsync(long warehouseId, long fromLocationId, long toLocationId,
        List<WmsTaskDetail> rows, long movementOrderId, bool finished = false)
    {
        if (rows.Count == 0) throw Oops.Oh("移库任务至少需要一行明细");

        // 【事务】统一走 WmsDbScope：库位看板前置移库已在外层事务内时沿用该事务，
        //   保证「前置移库任务 + 原出入库任务」同生共死，不再留下只创建移库的半成品。
        return WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            // ① 源/目标库位一次预取，供任务头坐标与明细编码复用
            var locations = await _locationRep.AsQueryable()
                .Where(l => l.Id == fromLocationId || l.Id == toLocationId).ToListAsync();
            var from = locations.FirstOrDefault(l => l.Id == fromLocationId);
            var to = locations.FirstOrDefault(l => l.Id == toLocationId);

            // ② 任务头 + 唯一任务号（uk_task_no），软删行占用的号由取号助手跳过
            var unified = BuildMoveTaskHeader(warehouseId, fromLocationId, toLocationId, rows,
                movementOrderId, from, to, finished);
            unified.TaskNo = await GenerateTaskNoAsync();

            // ③ 任务头/协议/明细/预占同事务落库；创建即完成时一并搬货
            await Rep.InsertAsync(unified);
            await UpdateDeviceTaskDataAsync(unified);
            await InsertMoveTaskDetailsAsync(unified.Id, rows, warehouseId, fromLocationId, toLocationId, from, to);

            // 移库在途：占用源库位 + 目标库位；创建即完成的任务由 ReserveByTaskAsync 自动跳过
            await _reservation.ReserveByTaskAsync(unified);

            // 「创建即执行」的移库任务直接落 Done → 顺带把源库位已搬空的托盘跟到目标位。
            // 【原子性】搬行/流水/托盘跟随任一步失败 → 任务与明细一起回滚，不留半成品
            if (finished) await SyncContainerByTaskAsync(unified.Id);

            return unified.TaskNo;
        });
    }

    /// <summary>构建移库任务头：源/目标库位坐标 + 前后位取源库位（现场从源位取货）</summary>
    private static WmsTask BuildMoveTaskHeader(long warehouseId, long fromLocationId, long toLocationId,
        List<WmsTaskDetail> rows, long movementOrderId, WmsLocation? from, WmsLocation? to, bool finished) => new()
    {
        TaskNo = "", // 由 CreateMoveTaskAsync 按编码规则生成后回填
        OrderType = WmsTaskOrderTypeEnum.MoveTask,
        OptType = WmsTaskOptTypeEnum.Move,
        OrderId = movementOrderId,
        LinkType = WmsTaskLinkTypeEnum.Movement, // 移库链固定锚点，完成时按移库单收口
        WarehouseId = warehouseId,
        SourceWarehouseId = warehouseId,
        TargetWarehouseId = warehouseId,
        SourceLocationId = fromLocationId,
        TargetLocationId = toLocationId,
        SourceRowNo = from?.RowNo ?? 0,
        SourceColNo = from?.ColNo ?? 0,
        SourceLayerNo = from?.LayerNo ?? 0,
        TargetRowNo = to?.RowNo ?? 0,
        TargetColNo = to?.ColNo ?? 0,
        TargetLayerNo = to?.LayerNo ?? 0,
        // 前后位：移库取「作业库位」= 源库位（现场从源位取货，单深恒 1=前位）
        DepthNo = from?.DepthNo,
        Quantity = rows.Sum(r => r.Quantity),
        Status = finished ? WmsTaskStatusEnum.Done : WmsTaskStatusEnum.Waiting,
        FinishTime = finished ? DateTime.Now : null
    };

    /// <summary>移库任务明细：一行一个「物料+批次」，源/目标库位编码一并冗余落库</summary>
    private async Task InsertMoveTaskDetailsAsync(long taskId, List<WmsTaskDetail> rows,
        long warehouseId, long fromLocationId, long toLocationId, WmsLocation? from, WmsLocation? to)
    {
        foreach (var row in rows)
        {
            await _detailRep.InsertAsync(new WmsTaskDetail
            {
                TaskId = taskId,
                SkuId = row.SkuId,
                DetailOrderId = row.DetailOrderId,
                BatchNo = row.BatchNo,
                ContainerCode = row.ContainerCode,
                WarehouseId = warehouseId,
                LocationId = fromLocationId,
                LocationCode = from?.Code ?? "",
                ToLocationId = toLocationId,
                ToLocationCode = to?.Code ?? "",
                Quantity = row.Quantity,
                ActualQty = row.Quantity
            });
        }
    }

    /// <summary>单行入口（移库单留痕等场景）：内部同「一次移库一个任务」的多明细入口</summary>
    internal Task<string> CreateMoveTaskAsync(long warehouseId, long fromLocationId, long toLocationId,
        long skuId, decimal qty, string batchNo, string containerCode, long movementOrderId, bool finished = false)
        => CreateMoveTaskAsync(warehouseId, fromLocationId, toLocationId,
            new List<WmsTaskDetail>
                { new() { SkuId = skuId, Quantity = qty, BatchNo = batchNo, ContainerCode = containerCode } },
            movementOrderId, finished);

    /// <summary>
    /// 出/入库设备任务（库位看板快捷操作的统一入口）：order_type=5入库任务 / 6出库任务。
    /// 入库任务货要「进」该库位（库位记目标位），出库任务货从该库位「出」（库位记源位）。
    /// 【多规格】明细列表一行一个物料，任务头 Quantity = 各行合计；单行操作也按列表传（1 行）。
    /// finished=true 表示库存已由调用方同步入/扣账（任务只留痕）→ 直接落「回调执行完」；
    ///   仅建设备任务不动物货（托盘直接出入库）时传 false → 落「待处理」等设备执行。
    /// 【关联任务】relatedTaskId 仅库位看板快捷入库传入（关联上架任务，设备完成后闭环单据）；
    ///   orderDetailIds 同批次传入上架明细Id，写入设备明细 OrderDetailId，详情按真实Id定位，不再靠业务键猜测；
    ///   其余调用方不传，保持原有「无关联」语义不变。
    /// 【设备协议】与移库任务同协议：建任务即解析库位坐标并落 task_data（见 BuildDeviceTaskData）。
    /// </summary>
    internal async Task<WmsTask> CreateInOutTaskAsync(long warehouseId, long locationId,
        List<LocationInOutDetailInput> details, string containerCode, bool isInbound, long? orderId, bool finished,
        long? relatedTaskId = null, string? remark = null, List<long>? orderDetailIds = null)
    {
        // ① 入参校验 + 库位加载
        if (details == null || details.Count == 0) throw Oops.Oh("任务明细不能为空");
        var loc = await _locationRep.GetByIdAsync(locationId);

        // ② 构建任务头（方向/坐标/状态），落库并回填设备协议
        var unified = await BuildInOutTaskHeaderAsync(warehouseId, locationId, details, isInbound, orderId, finished,
            loc, relatedTaskId, remark);

        // ③ 多规格明细逐行落库（托盘纯设备任务传 1 行 SkuId=0/Qty=0 占位，只承载容器编码）
        await InsertInOutTaskDetailsAsync(unified.Id, warehouseId, locationId, containerCode, isInbound, orderId, loc,
            details, orderDetailIds);

        // ④ 出入库在途：入库占目标位、出库占源位；创建即完成的任务由 ReserveByTaskAsync 自动跳过
        await _reservation.ReserveByTaskAsync(unified);

        // ⑤ 「创建即执行」的任务直接落 Done → 顺带同步托盘（入库绑定 / 出库解绑，幂等）
        if (finished) await SyncContainerByTaskAsync(unified.Id);
        return unified;
    }

    /// <summary>① 构建出入库任务头：入库源=零点/目标=库位，出库反之；finished 直接落 Done</summary>
    private async Task<WmsTask> BuildInOutTaskHeaderAsync(long warehouseId, long locationId,
        List<LocationInOutDetailInput> details, bool isInbound, long? orderId, bool finished, WmsLocation? loc,
        long? relatedTaskId, string? remark)
    {
        var unified = new WmsTask
        {
            TaskNo = await GenerateTaskNoAsync(),
            OrderType = isInbound ? WmsTaskOrderTypeEnum.InboundTask : WmsTaskOrderTypeEnum.OutboundTask,
            OptType = isInbound ? WmsTaskOptTypeEnum.Inbound : WmsTaskOptTypeEnum.Outbound,
            OrderId = orderId,
            // 链路判别：有单据=看板快捷入库/出库单；无单据=纯托盘设备任务，不参与结算补扣
            LinkType = orderId is > 0
                ? (isInbound ? WmsTaskLinkTypeEnum.Inbound : WmsTaskLinkTypeEnum.BoardQuick)
                : WmsTaskLinkTypeEnum.None,
            // 仅库位看板快捷入库传值：设备完成后按它回写上架任务/入库单；其余链路保持为空
            RelatedTaskId = relatedTaskId,
            WarehouseId = warehouseId,
            SourceWarehouseId = warehouseId,
            TargetWarehouseId = warehouseId,
            // 入库：货流向该库位 → 记目标位；出库：货离开该库位 → 记源位
            SourceLocationId = isInbound ? null : locationId,
            TargetLocationId = isInbound ? locationId : null,
            // 前后位：出入库只有一个作业库位（入库=目标位、出库=源位），直接取它的深位
            DepthNo = loc?.DepthNo,
            // 坐标方向（零点取 WmsConst.ZeroPointCoord）：入库 → 源=零点、目标=库位；出库 → 源=库位、目标=零点
            SourceRowNo = isInbound ? WmsConst.ZeroPointCoord.Row : (loc?.RowNo ?? 0),
            SourceColNo = isInbound ? WmsConst.ZeroPointCoord.Col : (loc?.ColNo ?? 0),
            SourceLayerNo = isInbound ? WmsConst.ZeroPointCoord.Layer : (loc?.LayerNo ?? 0),
            TargetRowNo = isInbound ? (loc?.RowNo ?? 0) : WmsConst.ZeroPointCoord.Row,
            TargetColNo = isInbound ? (loc?.ColNo ?? 0) : WmsConst.ZeroPointCoord.Col,
            TargetLayerNo = isInbound ? (loc?.LayerNo ?? 0) : WmsConst.ZeroPointCoord.Layer,
            Quantity = details.Sum(d => d.Qty),
            Status = finished ? WmsTaskStatusEnum.Done : WmsTaskStatusEnum.Waiting,
            FinishTime = finished ? DateTime.Now : null,
            Remark = remark ?? ""
        };
        await Rep.InsertAsync(unified);

        // 设备协议数据落库（含任务Id，雪花 Id 插入后已回填），统一走助手方法
        await UpdateDeviceTaskDataAsync(unified);
        return unified;
    }

    /// <summary>② 明细逐行落库：零点侧补「零点库位」编码；看板入库按行写 OrderDetailId</summary>
    private async Task InsertInOutTaskDetailsAsync(long taskId, long warehouseId, long locationId,
        string containerCode, bool isInbound, long? orderId, WmsLocation? loc, List<LocationInOutDetailInput> details,
        List<long>? orderDetailIds = null)
    {
        for (var i = 0; i < details.Count; i++)
        {
            var d = details[i];
            await _detailRep.InsertAsync(new WmsTaskDetail
            {
                TaskId = taskId,
                SkuId = d.SkuId,
                DetailOrderId = orderId,
                // 看板快捷入库传上架明细Id；纯设备任务/出库任务保持 0，不影响原口径
                OrderDetailId = orderDetailIds != null && i < orderDetailIds.Count ? orderDetailIds[i] : 0,
                BatchNo = d.BatchNo ?? "",
                ContainerCode = containerCode ?? "",
                WarehouseId = warehouseId,
                LocationId = isInbound ? null : locationId,
                LocationCode = isInbound ? WmsConst.ZeroPointLocation.Code : loc?.Code ?? "",
                ToLocationId = isInbound ? locationId : 0, // 出库无目标位（货出仓），基类非空约束用 0 占位
                ToLocationCode = isInbound ? loc?.Code ?? "" : WmsConst.ZeroPointLocation.Code,
                Quantity = d.Qty,
                ActualQty = d.Qty
            });
        }
    }

    /// <summary>
    /// 【库位看板·二次确认执行完成】把「待处理」的出入库任务收口为「回调执行完」——
    /// 任务状态统一由本服务维护，业务侧（库位服务）只调方法不直接改任务表。
    /// 状态收口后顺带按任务语义同步托盘台账（见 SyncContainerByTaskAsync）。
    /// </summary>
    internal async Task FinishTaskAsync(long taskId)
    {
        // 【幂等 + 事务边界】唯一调用方 WmsLocationService.ConfirmInOut 已开启事务，这里不再嵌套
        // BeginTran/CommitTran（同一连接二次开事务会让外层 Rollback 失效）。
        // 条件更新：只有「尚未完成」的任务才收口；已完成的任务直接返回，绝不二次同步台账
        //（旧实现无 WHERE，重复调用会再跑一遍扣账/解绑）。
        var affected = await Rep.AsUpdateable()
            .SetColumns(t => new WmsTask { Status = WmsTaskStatusEnum.Done, FinishTime = DateTime.Now })
            .Where(t => t.Id == taskId && t.Status != WmsTaskStatusEnum.Done)
            .ExecuteCommandAsync();
        if (affected == 0) return;

        await SyncContainerByTaskAsync(taskId);
    }

    /// <summary>
    /// 【任务完成 → 托盘库位同步】出入库/移库任务收口时按任务语义更新托盘台账（wms_container）：
    ///   入库 → 托盘落到目标库位：current_location_id = 目标库位Id、位置编码/归属同步（不修改 pre_location_id）；
    ///   出库 → 托盘解绑：pre_location_id = 要出库的库位（任务源库位）、current_location_id 置空、
    ///          位置编码清空、状态回「空闲」；
    ///   移库 → 源库位上「已被搬空」的托盘跟随到目标：pre = 源、current = 目标（拆货留下则托盘不动）。
    ///
    /// 【幂等 · 关键】同一任务可能被多条链路收口（看板二次确认、任务中心完成、旧任务镜像回写、
    ///   创建即完成），因此每种方向都先判「已是目标状态」再写：已绑定目标位 / 已解绑 / 目标位已有托盘
    ///   → 直接返回，重复调用不产生副作用。
    /// 【定位】优先取任务明细上记录的容器编码；出库/移库再退化为「源库位上的托盘」。
    /// 【只对已完成任务生效】未到 Done 的任务不动台账（失败/进行中任务不改位置）。
    /// 【改账必留痕】入库分支还会在 SettleInboundTaskAsync 里经 WmsStockService 更新库存台账并写流水。
    /// </summary>
    internal async Task SyncContainerByTaskAsync(long taskId)
    {
        var task = await Rep.GetByIdAsync(taskId);
        if (task == null || task.Status != WmsTaskStatusEnum.Done) return;

        switch (task.OptType)
        {
            case WmsTaskOptTypeEnum.Inbound:
                await SyncContainerOnInboundAsync(task); // 托盘落到目标库位 + 已有装载行归位（幂等）
                await SettleInboundTaskAsync(task); // 统一结算：库存台账/流水 + 容器装载明细
                await FinishPutawayOnDeviceDoneAsync(task); // 该上架任务全部设备任务完成 → 任务/入库单闭环
                break;
            case WmsTaskOptTypeEnum.Outbound:
                await SyncContainerOnOutboundAsync(task); // 托盘解绑（所有出库任务共用，幂等）

                // 镜像行是拣货任务的状态投影，不是真实出库设备任务：不结算实物、不生成拣货任务，
                // 否则镜像行完成时会二次扣装载数量
                if (task.RelatedTaskId != null) break;

                await SettleOutboundTaskAsync(task); // 扣装载数量 + 释放台账锁定
                await CreatePickTaskOnDeviceDoneAsync(task); // 只生成拣货业务任务
                break;
            case WmsTaskOptTypeEnum.Move:
                await SyncContainerOnMoveTaskAsync(task);
                // 移库单审核后生成的设备任务完成 → 回写单据「待执行 → 已完成」
                await FinishMovementOrderAsync(task);
                break;
        }

        // 【任务完成统一收口】出入库 / 移库设备任务执行完成后，按任务仓库刷新一次统计总库存，
        //   与台账页「刷新统计总库存」走同一个库存门面，保证台账 Qty 与装载明细汇总对齐。
        // 【事务】此处位于各完成入口（Finish / ConfirmInOut / QuickAction / 波次结案）的既有事务内，
        //   manageTran:false 沿用外层事务，避免二次 BeginTran 让外层 Rollback 失效。
        // 【幂等】无变化的库存行不写、不记流水；同一仓库多任务完成也只是各自重算一次。
        if (task.WarehouseId > 0) await _stock.RefreshTotalFromContentAsync(task.WarehouseId, manageTran: false);

        // 【任务结束即释放库位】预占只用于任务在途争用判定，完成收口成功后立即删除；
        // 放在结算之后：结算抛错整体回滚时，任务仍在途，预占随之保留供重试。
        await _reservation.DeleteByTaskAsync(task.Id);

        // 【前置托盘任务完成】解除等待该任务的所有入库任务，用户可再次点击下发原任务
        await ClearWaitingRelationsAsync(task.Id);
    }

    /// <summary>前置托盘出库/移库任务完成后清空等待关系（幂等；不影响任务自身状态）。</summary>
    private async Task ClearWaitingRelationsAsync(long finishedTaskId)
    {
        await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask { WaitForTaskId = null })
            .Where(u => u.WaitForTaskId == finishedTaskId)
            .ExecuteCommandAsync();
    }

    /// <summary>入库完成：托盘绑定到任务目标库位（入库不修改 pre_location_id，上一库位仅在出库时写入），装载明细的位置冗余一并归位</summary>
    private async Task SyncContainerOnInboundAsync(WmsTask task)
    {
        if (task.TargetLocationId is not > 0) return;
        var toId = task.TargetLocationId!.Value;
        var to = await _locationRep.GetByIdAsync(toId);
        if (to == null) return;

        var con = await FindTaskContainerAsync(task);
        if (con == null) return; // 无托盘可动（散货/纯账面任务）

        // 装载明细的位置冗余先归位，且必须放在「容器已在目标位」幂等 return 之前：
        // 容器已在目标位时，content.LocationId 可能还停在旧库位/缓存位。
        // 3D 快照按 ContainerId 读装载量（能画出货箱），右侧看板按库位读（显示空托盘），
        // 两边会不一致，也造成「入库完成只剩托盘」的观感。
        await _contentRep.AsUpdateable()
            .SetColumns(c => new WmsContainerContent { LocationId = toId })
            .Where(c => c.ContainerId == con.Id && c.LocationId != toId)
            .ExecuteCommandAsync();

        if (con.CurrentLocationId == toId) return; // 已绑定目标位（幂等）

        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer
            {
                // 入库不修 pre_location_id（保持出库时记录的上一库位）
                CurrentLocationId = toId,
                LocationCode = to.Code,
                WarehouseId = to.WarehouseId // 绑定库位同时归属该库位所属仓库
            })
            .Where(c => c.Id == con.Id)
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 【上架设备任务 · 目标库位托盘校验】一个库位只允许一个托盘：
    ///   目标库位已有托盘（且不是本任务自带的托盘）→ 拦截，提示先出库托盘到缓存位，空位才允许入库；
    ///   下发（Start）时前置拦截、完成（Finish）时兜底复核，防止作业期间库位被别的托盘占用。
    /// 【放行条件】本任务明细里的容器码对应的托盘允许通过：Finish 时 SyncContainerOnInboundAsync
    ///   已把它绑到目标位，不能把自己刚绑定的托盘误判成占位冲突。
    /// </summary>
    private async Task<WmsLocation> ValidatePutawayLocationEmptyAsync(WmsTask task)
    {
        if (task.TargetLocationId is not > 0) throw Oops.Oh("入库任务未指定目标库位，无法执行");
        var toId = task.TargetLocationId.Value;
        var loc = await _locationRep.GetByIdAsync(toId) ?? throw Oops.Oh("入库目标库位不存在");

        // 容器以 CurrentLocationId 判定「在库」
        var pallet = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == toId);
        if (pallet == null) return loc;

        var codes = await _detailRep.AsQueryable()
            .Where(d => d.TaskId == task.Id && d.ContainerCode != "")
            .Select(d => d.ContainerCode).ToListAsync();
        if (codes.Any(c => string.Equals(c, pallet.Code, StringComparison.OrdinalIgnoreCase))) return loc;

        throw Oops.Oh($"目标库位【{loc.Code}】已有托盘【{pallet.Code}】在库，请先出库托盘到缓存位，空位后才能执行入库任务");
    }

    #region 入库完成结算（库存台账 + 流水 + 装载明细统一收口）

    /// <summary>
    /// 【入库任务完成 · 统一结算】任意入库动作在任务收口时都更新库存台账并写流水：
    ///   ① 上架链路（RelatedTaskId>0 且为上架下发任务）：总账在提交收货时已 InAsync 入过，完成时只按目标库位
    ///      留一条 delta=0 的入库流水（LocateInboundAsync），绝不重复加 Qty；
    ///   ② 库位看板快捷入库：收货没有前置入账，完成时逐明细 InAsync（改 Qty + 写流水）；
    ///   ③ 两类都按明细增量容器装载明细并补缺统计行；纯托盘设备任务（无物料行）整段跳过。
    /// 【入口唯一】库位看板二次确认、任务中心完成、创建即完成都经 SyncContainerByTaskAsync 走到这里，
    ///   业务侧不再各自 InAsync，杜绝「任务完成却没入账」和「二次确认 + 任务完成重复入账」。
    /// 【幂等】IsSettled 条件抢占，同一任务只结算一次；与 Finish 同事务，失败整体回滚。
    /// </summary>
    private async Task SettleInboundTaskAsync(WmsTask task)
    {
        var details = await _detailRep.AsQueryable()
            .Where(d => d.TaskId == task.Id && d.SkuId > 0)
            .ToListAsync();
        if (details.Count == 0) return; // 纯托盘设备任务：没有物料，不发生库存变动

        if (!await ClaimInboundSettledAsync(task)) return;

        var isPutaway = IsPutawayDeviceTask(task);
        // 上架链路：提交收货时已入账；库位看板快捷入库虽然也关联上架任务，但看板建单没有收货入账，
        // 仍按「任务完成才加总账」处理，避免库存凭空少一截。
        var bookOnReceipt = task.RelatedTaskId is > 0 && !IsBoardInboundDeviceTask(task);
        var loc = await ResolveInboundLocationAsync(task, isPutaway);

        // 顺序口径：上架链路先落实物（可补缺统计行）再落位留痕；快捷入库先 InAsync 建账再写装载明细，
        // 否则「按装载量补缺统计行」会与 InAsync 的加账叠加成双倍库存。
        if (bookOnReceipt)
        {
            await SettleInboundContentAsync(task, details, loc, isPutaway);
            await SettleInboundStockAsync(task, details, loc, true);
        }
        else
        {
            await SettleInboundStockAsync(task, details, loc, false);
            await SettleInboundContentAsync(task, details, loc, false);
        }
    }

    /// <summary>IsSettled 条件抢占：并发/多入口下同一任务只允许结算一次（与外层事务同生共死）</summary>
    private async Task<bool> ClaimInboundSettledAsync(WmsTask task)
    {
        if (task.IsSettled) return false;
        return await Rep.AsUpdateable()
            .SetColumns(t => new WmsTask { IsSettled = true })
            .Where(t => t.Id == task.Id && !t.IsSettled)
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>目标库位：上架设备任务顺带兜底复核「该位无占位托盘」，快捷入库只取库位主数据</summary>
    private async Task<WmsLocation?> ResolveInboundLocationAsync(WmsTask task, bool isPutaway)
    {
        if (task.TargetLocationId is not > 0)
        {
            if (isPutaway) throw Oops.Oh("入库任务未指定目标库位，无法执行");
            return null;
        }

        return isPutaway
            ? await ValidatePutawayLocationEmptyAsync(task)
            : await _locationRep.GetByIdAsync(task.TargetLocationId.Value);
    }

    /// <summary>
    /// 【台账 + 流水】逐明细走库存门面，业务侧不直接碰 wms_inventory / wms_inventory_history：
    ///   bookOnReceipt=true → LocateInboundAsync（delta=0 流水 + 刷新最近入库时间，Qty 不变）；
    ///   false → InAsync（Qty 增加 + 流水）。
    /// </summary>
    private async Task SettleInboundStockAsync(WmsTask task, List<WmsTaskDetail> details,
        WmsLocation? loc, bool bookOnReceipt)
    {
        var bizNo = await GetInboundBizNoAsync(task);
        foreach (var d in details)
        {
            var qty = EffectiveQty(d);
            if (qty <= 0) continue;

            var change = new WmsStockChangeInput
            {
                WarehouseId = loc?.WarehouseId ?? d.WarehouseId ?? task.WarehouseId,
                LocationId = loc?.Id ?? d.ToLocationId,
                SkuId = d.SkuId,
                BatchNo = d.BatchNo ?? "",
                ContainerCode = d.ContainerCode ?? "",
                Qty = qty,
                OperType = WmsStockOperTypeEnum.OtherIn,
                BizType = bookOnReceipt ? "上架入库" : "入库单",
                BizId = task.OrderId,
                BizNo = bizNo,
                Remark = bookOnReceipt
                    ? $"上架任务 {task.TaskNo} 完成落位（总库存已在收货时入账）"
                    : $"入库任务 {task.TaskNo} 完成结算"
            };

            if (bookOnReceipt) await _stock.LocateInboundAsync(change);
            else await _stock.InAsync(change);
        }
    }

    /// <summary>来源单号：关联入库单时取单号，无单任务退回任务号，流水始终可反查</summary>
    private async Task<string> GetInboundBizNoAsync(WmsTask task)
        => task.OrderId is > 0
            ? (await _inboundOrderRep.GetByIdAsync(task.OrderId.Value))?.OrderNo ?? task.TaskNo
            : task.TaskNo;

    /// <summary>
    /// 【库位级实物】按任务明细把货增量写到目标库位的容器装载明细：无行补建、同托盘+物料+批次合并增量，
    /// 末尾重算容器合计并补缺统计行。散件（无托盘）快捷入库与「仅无托盘库位」上架只记总账/落位流水，不写装载明细。
    /// </summary>
    /// <summary>入库装载行结算上下文：批次Id 与容器装载行均一次预取，避免明细逐行查库（N+1）</summary>
    private sealed class InboundContentContext
    {
        public Dictionary<(long Wh, long Sku, string BatchNo), long?> BatchIds { get; set; } = new();

        public List<WmsContainerContent> Contents { get; set; } = new();

        // 已补缺统计行的维度，避免同 Sku+批次 的多条明细重复走全量汇总门面
        public HashSet<(long Wh, long Sku, string BatchNo)> Ensured { get; } = new();
    }

    private async Task SettleInboundContentAsync(WmsTask task, List<WmsTaskDetail> details,
        WmsLocation? loc, bool isPutaway)
    {
        var con = await FindTaskContainerAsync(task);
        if (con == null)
        {
            // 有物料就必须有托盘：下发弹框已强制选/填托盘，主数据缺失不能静默跳过，
            // 否则任务完成后只绑库位不绑物料，账实脱节。仅纯托盘/无物料任务允许直接返回。
            if (details.Any(d => !string.IsNullOrWhiteSpace(d.ContainerCode)))
                throw Oops.Oh($"入库任务 {task.TaskNo} 未找到托盘，请检查容器主数据");
            return;
        }

        // 托盘落位由 SyncContainerOnInboundAsync 完成（幂等），这里只补「使用中」状态
        if (isPutaway)
            await _containerRep.AsUpdateable()
                .SetColumns(c => new WmsContainer { Status = WmsContainerStatusEnum.Using })
                .Where(c => c.Id == con.Id)
                .ExecuteCommandAsync();

        // ① 批量预取：批次Id（按明细 Sku+批次去重）与该托盘全部装载行，一次查完
        var ctx = await BuildInboundContentContextAsync(task, details, loc, con);

        // ② 逐行结算：口径与原来完全一致，只是查询改走内存上下文，写入仍逐条（保证唯一行兜底与流水语义）
        foreach (var d in details)
        {
            var qty = EffectiveQty(d);
            if (qty <= 0) continue;
            await UpsertInboundContentAsync(con, loc, task, d, qty, ctx);
        }

        await RefreshContainerQtyOnTaskAsync(con.Id);
    }

    /// <summary>预取本次入库涉及的批次Id 与托盘装载行，封装成结算上下文</summary>
    private async Task<InboundContentContext> BuildInboundContentContextAsync(
        WmsTask task, List<WmsTaskDetail> details, WmsLocation? loc, WmsContainer con)
    {
        var ctx = new InboundContentContext();
        var dims = details
            .Where(d => (loc?.Id ?? d.ToLocationId) > 0)
            .Select(d => (Wh: loc?.WarehouseId ?? d.WarehouseId ?? task.WarehouseId, d.SkuId, BatchNo: d.BatchNo ?? ""))
            .Distinct()
            .ToList();

        // 批次Id：按 (仓库,物料,批次号) 一次查出（空批次号无需查，直接 null，与原 GetBatchIdAsync 一致）
        var batchKeys = dims.Where(d => !string.IsNullOrWhiteSpace(d.BatchNo))
            .Select(d => (d.Wh, d.SkuId, d.BatchNo)).Distinct().ToList();
        var batchNos = batchKeys.Select(d => d.BatchNo).Distinct().ToList();
        var skuIds = batchKeys.Select(d => d.SkuId).Distinct().ToList();
        var batchRows = batchNos.Count > 0 && skuIds.Count > 0
            ? await _batchRep.AsQueryable()
                .Where(b => skuIds.Contains(b.SkuId) && batchNos.Contains(b.BatchNo))
                .ToListAsync()
            : new List<WmsBatch>();
        foreach (var dim in dims)
        {
            long? batchId = null;
            if (!string.IsNullOrWhiteSpace(dim.BatchNo))
                batchId = batchRows.FirstOrDefault(b =>
                    b.WarehouseId == dim.Wh && b.SkuId == dim.SkuId && b.BatchNo == dim.BatchNo)?.Id;
            ctx.BatchIds[(dim.Wh, dim.SkuId, dim.BatchNo)] = batchId;
        }

        ctx.Contents = await _contentRep.AsQueryable()
            .Where(c => c.ContainerId == con.Id).ToListAsync();
        return ctx;
    }

    /// <summary>单条明细的装载行增量（批次精确匹配、唯一行兜底），批量预取上下文消除逐行查询</summary>
    private async Task UpsertInboundContentAsync(WmsContainer con, WmsLocation? loc, WmsTask task,
        WmsTaskDetail d, decimal qty, InboundContentContext ctx)
    {
        var locationId = loc?.Id ?? d.ToLocationId;
        if (locationId <= 0) return; // 无目标库位：只记总账，不写库位级实物

        var warehouseId = loc?.WarehouseId ?? d.WarehouseId ?? task.WarehouseId;
        var batchNo = d.BatchNo ?? "";
        var batchId = ctx.BatchIds.GetValueOrDefault((warehouseId, d.SkuId, batchNo));

        var rows = ctx.Contents.Where(c => c.SkuId == d.SkuId).ToList();
        var content = rows.FirstOrDefault(c => c.BatchId == batchId) ?? (rows.Count == 1 ? rows[0] : null);

        if (content == null)
        {
            var created = new WmsContainerContent
            {
                ContainerId = con.Id,
                LocationId = locationId,
                SkuId = d.SkuId,
                BatchId = batchId,
                Quantity = qty,
                Status = WmsContainerContentStatusEnum.InStock,
                SourceOrderNo = task.TaskNo
            };
            await _contentRep.InsertAsync(created);
            ctx.Contents.Add(created); // 后续同 Sku+批次 明细命中本次新建行，与原逐条重查口径一致
        }
        else
            await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent
                {
                    Quantity = c.Quantity + qty,
                    LocationId = locationId,
                    Status = WmsContainerContentStatusEnum.InStock,
                    SourceOrderNo = task.TaskNo
                })
                .Where(c => c.Id == content.Id)
                .ExecuteCommandAsync();

        // 同一 (仓库,物料,批次) 只补缺一次，避免多条明细重复触发全量汇总
        var key = (warehouseId, d.SkuId, batchNo);
        if (ctx.Ensured.Add(key))
            await _stock.EnsureInventoryRowFromContentAsync(warehouseId, d.SkuId, batchId, batchNo);
    }

    #endregion 入库完成结算

    /// <summary>批次号 → 批次Id（无批次号或主数据缺失为 null，与装载明细/统计行口径一致）</summary>
    private async Task<long?> GetBatchIdAsync(long warehouseId, long skuId, string? batchNo)
    {
        if (string.IsNullOrWhiteSpace(batchNo)) return null;
        var batch = await _batchRep.GetFirstAsync(b =>
            b.WarehouseId == warehouseId && b.SkuId == skuId && b.BatchNo == batchNo);
        return batch?.Id;
    }

    /// <summary>出库完成：托盘解绑（上一库位 = 要出库的库位[任务源库位]、当前库位置空、位置编码清空、状态回空闲）</summary>
    private async Task SyncContainerOnOutboundAsync(WmsTask task)
    {
        if (task.SourceLocationId is not > 0) return;
        var fromId = task.SourceLocationId!.Value;

        // 【多任务口径】同库位多托盘时一个任务只对应一个托盘：优先按明细容器码定位，
        // 取不到才退化到「仍停在源库位上的那个」，避免解绑到同库位的另一个托盘。
        var con = await FindTaskContainerAsync(task)
                  ?? await _containerRep.GetFirstAsync(c => c.CurrentLocationId == fromId);
        if (con == null) return; // 该位无托盘（散货出库）
        if (con.CurrentLocationId == null) return; // 已解绑（幂等）

        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer
            {
                PreLocationId = fromId, // 上一库位 = 要出库的库位（任务源库位）
                CurrentLocationId = null, // 出库后不再绑定任何库位
                LocationCode = "",
                Status = WmsContainerStatusEnum.Idle
            })
            .Where(c => c.Id == con.Id)
            .ExecuteCommandAsync();
    }

    #region 出库设备任务（多任务创建 + 锁定/结算 + 按链路生成拣货任务；看板快捷出库只复用锁量/结算/协议原子能力）

    // 【三种出库链路的锚点约定】任务头靠 LinkType 判别链路，判错会重复锁定/释放，改动前先看这张表：
    //   波次出库 LinkType=Wave，WaveId>0、OrderId=0         审核锁台账，建任务只锁装载行，结算扣实物并释放锁定
    //   订单直发 LinkType=DirectOrder，WaveId=0、OrderId=订单Id  审核锁台账，建任务只锁装载行，结算扣实物并释放锁定
    //   看板快捷 LinkType=BoardQuick，WaveId=0、OrderId=快捷单Id  无审核，建任务时补记台账锁定，结算扣实物并释放锁定
    // 判别统一走 IsQuickOutboundTask / CreatePickTaskOnDeviceDoneAsync，不要在业务里另写组合条件。

    /// <summary>
    /// 【波次链】策略分配出的货源按「库位+托盘」分组，一组一个出库设备任务：
    ///   ① 头表：源=该组库位坐标、目标=零点，先落 Id 再补设备协议 task_data，等硬件 Start→Finish；
    ///      设备协议只认一对源/目标坐标，跨库位或跨托盘的明细不能塞进同一任务，否则硬件无从寻址；
    ///   ② 明细：按「物料+批次」合并同规格货（一次取货减少设备动作），ActualQty=0 由硬件完成时回写；
    ///   ③ 建任务即按明细预占装载行 locked_quantity（LockOutboundContentAsync），与建任务同事务。
    /// 【锚点】LinkType=Wave、WaveId=波次Id、OrderId=0：波次内多订单的归属在拣货明细，任务头不重复记波次Id。
    /// 供 WmsWaveService.Issue 调用（同事务），任务与波次抢占一起生效，防重复下发。
    /// </summary>
    internal async Task CreateWaveOutboundDeviceAsync(WmsWave wave, List<WmsPickTaskDetail> source)
    {
        await CreateOutboundDeviceTasksAsync(new OutboundDeviceContext
        {
            LinkType = WmsTaskLinkTypeEnum.Wave,
            WaveId = wave.Id,
            WaveNo = wave.OrderNo,
            OrderId = 0, // 波次锚点只由 WaveId 承载，任务头不冗余写波次Id
            WarehouseId = wave.WarehouseId,
            RemarkPrefix = "波次出库任务",
            TaskCountWaveId = wave.Id // 波次头表记设备任务总数，供「全部完成」判定
        }, source);
    }

    /// <summary>
    /// 【订单直发】出库订单列表「出库任务」入口：不建波次，任务头以 LinkType=DirectOrder + OrderId 锚定订单。
    /// 【锚点】WaveId=0、OrderId=订单Id；结算只扣实物，完成按 OrderId 聚合并激活拣货任务。
    /// 供 WmsWaveService.IssueByOrder 调用（同事务）。
    /// </summary>
    internal async Task CreateDirectOutboundDeviceAsync(long orderId, long warehouseId, string orderNo,
        List<WmsPickTaskDetail> source)
    {
        await CreateOutboundDeviceTasksAsync(new OutboundDeviceContext
        {
            LinkType = WmsTaskLinkTypeEnum.DirectOrder,
            WaveId = 0,
            WaveNo = "",
            OrderId = orderId,
            WarehouseId = warehouseId,
            RemarkPrefix = $"订单 {orderNo} 直发出库任务",
            TaskCountWaveId = 0 // 无波次记录，不写 TaskCount
        }, source);
    }

    /// <summary>出库设备任务建模上下文：波次链与订单直发链的唯一差异点，建模主体共用一套代码</summary>
    private sealed class OutboundDeviceContext
    {
        /// <summary>来源链路：Wave 或 DirectOrder，决定锚点口径与结算判别</summary>
        public WmsTaskLinkTypeEnum LinkType { get; init; }

        public long WaveId { get; init; }
        public string WaveNo { get; init; } = "";

        /// <summary>业务单据Id：直发链=订单Id；波次链恒 0（锚点用 WaveId）</summary>
        public long OrderId { get; init; }

        public long WarehouseId { get; init; }
        public string RemarkPrefix { get; init; } = "";

        /// <summary>&gt;0 时把设备任务数写到该波次头表；订单直发为 0</summary>
        public long TaskCountWaveId { get; init; }
    }

    /// <summary>
    /// 【统一建模】波次下发与订单直发共用：按「库位+托盘」分组 → 写任务头/明细 → 预占装载行。
    /// 差异只在 ctx（波次锚点 or 订单直发锚点），避免两处重复建模导致口径漂移。
    /// </summary>
    private async Task CreateOutboundDeviceTasksAsync(OutboundDeviceContext ctx, List<WmsPickTaskDetail> source)
    {
        if (source.Count == 0) throw Oops.Oh("没有可下发的出库货源明细");

        // ① 分组（库位+托盘）+ 波次任务总数回写（全部完成判定用）
        var groups = source.GroupBy(d => new { d.LocationId, ContainerCode = d.ContainerCode ?? "" }).ToList();
        await WriteWaveTaskCountAsync(ctx, groups.Count);

        // ② 预取：库位坐标字典 + 批量任务号（一次 IN 查询 / 一次 CAS 取号，避免逐组往返）
        var locs = await LoadLocationDictAsync(groups.Select(g => g.Key.LocationId).ToList());
        var taskNos = await GenerateTaskNosAsync(groups.Count);

        // ③ 逐组建模落库（任务头 + 协议回填 + 明细 + 预占锁量）
        for (var gi = 0; gi < groups.Count; gi++)
        {
            locs.TryGetValue(groups[gi].Key.LocationId, out var srcLoc);
            // 同库位同托盘内合并相同规格（物料+批次）的多订单货源：一次取货、一次执行
            var rows = MergeSameSpecDetails(groups[gi].ToList());
            await CreateOneOutboundDeviceTaskAsync(ctx, taskNos[gi], groups[gi].Key.LocationId,
                groups[gi].Key.ContainerCode, srcLoc, rows);
        }
    }

    /// <summary>① 波次链回写设备任务总数；订单直发无波次头表，跳过（完成判定按 LinkType+OrderId）</summary>
    private async Task WriteWaveTaskCountAsync(OutboundDeviceContext ctx, int count)
    {
        if (ctx.TaskCountWaveId <= 0) return;
        await _waveRep.AsUpdateable()
            .SetColumns(w => new WmsWave { TaskCount = count })
            .Where(w => w.Id == ctx.TaskCountWaveId)
            .ExecuteCommandAsync();
    }

    /// <summary>② 库位坐标一次 IN 查询成字典（空集合返回空字典，避免无意义查询）</summary>
    private async Task<Dictionary<long, WmsLocation>> LoadLocationDictAsync(List<long> locationIds)
    {
        var ids = locationIds.Where(id => id > 0).Distinct().ToList();
        if (ids.Count == 0) return new Dictionary<long, WmsLocation>();
        return (await _locationRep.AsQueryable().Where(l => ids.Contains(l.Id)).ToListAsync())
            .ToDictionary(l => l.Id);
    }

    /// <summary>③ 建单张出库设备任务：头表落库 → 协议回填 → 明细批量写 → 发起即锁量</summary>
    private async Task CreateOneOutboundDeviceTaskAsync(OutboundDeviceContext ctx, string taskNo,
        long locationId, string containerCode, WmsLocation? srcLoc, List<WmsPickTaskDetail> rows)
    {
        var unified = new WmsTask
        {
            TaskNo = taskNo,
            OrderType = WmsTaskOrderTypeEnum.OutboundTask,
            OptType = WmsTaskOptTypeEnum.Outbound,
            OrderId = ctx.OrderId,
            WaveId = ctx.WaveId, // 波次锚点（订单直发恒 0）
            WaveNo = ctx.WaveNo,
            LinkType = ctx.LinkType, // 链路判别锚点：Wave / DirectOrder
            WarehouseId = ctx.WarehouseId,
            Quantity = rows.Sum(d => d.ExpectQty),
            Status = WmsTaskStatusEnum.Waiting, // 待执行：等硬件下发
            Remark = $"{ctx.RemarkPrefix}，库位 {locationId} 托盘 {containerCode}",
            SourceLocationId = srcLoc?.Id,
            SourceRowNo = srcLoc?.RowNo ?? 0,
            SourceColNo = srcLoc?.ColNo ?? 0,
            SourceLayerNo = srcLoc?.LayerNo ?? 0,
            TargetRowNo = WmsConst.ZeroPointCoord.Row,
            TargetColNo = WmsConst.ZeroPointCoord.Col,
            TargetLayerNo = WmsConst.ZeroPointCoord.Layer,
            DepthNo = srcLoc?.DepthNo
        };
        await Rep.InsertAsync(unified);

        // 设备协议只认 Id + 源/目标坐标：先落头表拿到 Id，再补 task_data（统一走助手）
        await UpdateDeviceTaskDataAsync(unified);

        await _detailRep.Context.Insertable(BuildOutboundTaskDetails(unified.Id, ctx.WarehouseId, rows))
            .ExecuteCommandAsync();

        // 【发起即锁量】与任务创建同事务：预占该组分配到的装载行，锁不上整体回滚（不留无锁任务）
        await LockOutboundContentAsync(unified.Id);

        // 出库在途：占用源库位，设备任务结束（完成/删除/作废）时释放
        await _reservation.ReserveByTaskAsync(unified);
    }

    /// <summary>明细映射：分配行 → 出库设备任务明细（目标为设备零点，用 0 占位不伪造库位Id；实际量由硬件回写）</summary>
    private static List<WmsTaskDetail> BuildOutboundTaskDetails(long taskId, long warehouseId,
        List<WmsPickTaskDetail> rows) =>
        rows.Select(d => new WmsTaskDetail
        {
            TaskId = taskId,
            SkuId = d.SkuId,
            DetailOrderId = d.OutboundOrderId,
            OrderDetailId = d.OrderDetailId,
            BatchNo = d.BatchNo,
            ContainerCode = d.ContainerCode,
            WarehouseId = warehouseId,
            LocationId = d.LocationId,
            LocationCode = d.LocationCode,
            ToLocationId = 0,
            ToLocationCode = WmsConst.ZeroPointLocation.Code,
            Quantity = d.ExpectQty,
            ActualQty = 0,
            Remark = d.Remark
        }).ToList();

    /// <summary>
    /// 【波次同规格合并】同一设备任务（库位+托盘）内按「物料 + 批次」合并分配行、数量累加：
    /// 多订单的相同规格货一次取货即可，设备动作次数不随订单数增长。
    /// 【订单维度】合并行保留首个订单/订单明细Id，备注记录合并行数供追溯；
    ///   拣货明细在审核时已按出库订单明细逐行建好，设备侧合并不影响「一订单一拣货任务」与逐行拣货状态。
    /// </summary>
    private static List<WmsPickTaskDetail> MergeSameSpecDetails(List<WmsPickTaskDetail> rows)
        => rows.GroupBy(d => new { d.SkuId, BatchNo = d.BatchNo ?? "" })
            .Select(g =>
            {
                var first = g.First();
                return new WmsPickTaskDetail
                {
                    OutboundOrderId = first.OutboundOrderId,
                    OrderDetailId = first.OrderDetailId,
                    OutboundOrderNo = first.OutboundOrderNo,
                    SkuId = first.SkuId,
                    BatchNo = first.BatchNo,
                    ContainerCode = first.ContainerCode,
                    LocationId = first.LocationId,
                    LocationCode = first.LocationCode,
                    ExpectQty = g.Sum(d => d.ExpectQty),
                    Remark = g.Count() > 1
                        ? $"同规格合并 {g.Count()} 行（订单明细Id {first.OrderDetailId} 起）"
                        : first.Remark
                };
            }).ToList();

    #region 出库锁定与结算（所有出库设备任务共用）

    /// <summary>
    /// 【出库装载行聚合】锁定/释放/结算共用：按任务明细定位装载行，同一装载行只聚合一次。
    /// 为什么必须聚合：策略分配保留订单维度，同库位同托盘同物料的多张订单明细会命中同一装载行；
    ///   逐行处理会出现「第一行按整行锁量结算、第二行按明细数量再扣一次」的重复扣量。
    /// Sample 保留代表明细（写账面流水/报错文案用），Missing 记未命中明细行数（锁量时据此拦下）。
    /// </summary>
    private async Task<(List<(WmsContainerContent Row, decimal Qty, WmsTaskDetail Sample)> Groups, int Missing)>
        ResolveOutboundContentGroupsAsync(long taskId)
    {
        var details = await _detailRep.AsQueryable()
            .Where(d => d.TaskId == taskId && d.SkuId > 0 && d.Quantity > 0)
            .ToListAsync();

        var map = new Dictionary<long, (WmsContainerContent Row, decimal Qty, WmsTaskDetail Sample)>();
        var missing = 0;
        foreach (var d in details)
        {
            // 复用与结算相同的「库位+物料+批次+容器」定位口径，保证锁的和扣的是同一行
            var row = await FindOutboundContentRowAsync(d.LocationId ?? 0, d.SkuId, d.ContainerCode, d.BatchNo);
            if (row == null)
            {
                missing++;
                continue;
            }

            var qty = EffectiveQty(d);
            map[row.Id] = map.TryGetValue(row.Id, out var g)
                ? (g.Row, g.Qty + qty, g.Sample)
                : (row, qty, d);
        }

        return (map.Values.ToList(), missing);
    }

    /// <summary>
    /// 【发起出库 · 锁定装载行】建出库设备任务后按明细预占实物（locked_quantity += 应出量，同装载行合并）。
    /// 装载锁是物理行的分配占位，可用量按 Quantity - LockedQuantity 判断，防止同一托盘货被多任务重复分配。
    /// 台账锁定只认审核：波次/直发审核时已 LockAsync，这里只锁装载行；
    ///   看板快捷出库无审核环节，锁装载行后补记台账锁定。
    /// 条件更新防超锁，与建任务同事务，锁不上整体回滚。
    /// </summary>
    internal async Task LockOutboundContentAsync(long taskId)
    {
        var (groups, missing) = await ResolveOutboundContentGroupsAsync(taskId);
        if (missing > 0) throw Oops.Oh("存在找不到可用装载明细的出库任务行，无法发起出库");
        if (groups.Count == 0) return; // 纯托盘设备任务（SkuId=0 占位行）无需锁量

        await LockContentRowsAsync(groups);

        // 快捷出库无审核环节：锁装载行后补记台账锁定，保证可用量与审核单同口径
        var task = await Rep.GetByIdAsync(taskId);
        if (task != null && IsQuickOutboundTask(task)) await LockQuickLedgerAsync(task, groups);
    }

    /// <summary>逐行锁装载数量：SQL 条件 Quantity - LockedQuantity >= qty 防超锁</summary>
    private async Task LockContentRowsAsync(List<(WmsContainerContent Row, decimal Qty, WmsTaskDetail Sample)> groups)
    {
        foreach (var g in groups)
        {
            var affected = await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent { LockedQuantity = c.LockedQuantity + g.Qty })
                .Where(c => c.Id == g.Row.Id && c.Quantity - c.LockedQuantity >= g.Qty)
                .ExecuteCommandAsync();
            if (affected == 0)
                throw Oops.Oh($"装载行【{g.Row.Id}】可出数量不足（需 {g.Qty}，已被其它在途任务锁定），无法发起出库");
        }
    }

    /// <summary>
    /// 【作废/删除出库任务 · 释放锁量】把任务在装载行上预占的 locked_quantity 还回去。
    /// 不足时按 SQL 端 CASE 减到 0 为止，不会越过 0 抹掉共享同一装载行的其他任务预占。
    /// 台账锁定：波次/直发归出库单（作废单据时释放），快捷出库归任务（这里按明细释放）。
    /// 供 MirrorVoidPickTaskAsync（波次作废）、VoidDirectOutboundTasksAsync（直发/看板作废）、Delete 复用。
    /// </summary>
    internal async Task ReleaseOutboundLockAsync(long taskId)
    {
        var task = await Rep.GetByIdAsync(taskId);
        var (groups, _) = await ResolveOutboundContentGroupsAsync(taskId);
        await ReleaseContentLocksAsync(groups);

        if (task != null && IsQuickOutboundTask(task)) await ReleaseQuickLedgerAsync(task, groups);
    }

    /// <summary>逐行归还装载锁量，按行余量封顶，不产生负锁</summary>
    private async Task ReleaseContentLocksAsync(List<(WmsContainerContent Row, decimal Qty, WmsTaskDetail Sample)> groups)
    {
        foreach (var g in groups)
        {
            await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent
                {
                    // 余量 ≥ 归还量 → 减归还量；不足 → 减到 0（翻译为 CASE WHEN 单条原子更新）
                    LockedQuantity = c.LockedQuantity >= g.Qty ? c.LockedQuantity - g.Qty : 0
                })
                .Where(c => c.Id == g.Row.Id && c.LockedQuantity > 0)
                .ExecuteCommandAsync();
        }
    }

    /// <summary>快捷出库作废：按任务明细释放建任务时补记的台账锁定</summary>
    private async Task ReleaseQuickLedgerAsync(WmsTask task,
        List<(WmsContainerContent Row, decimal Qty, WmsTaskDetail Sample)> groups)
    {
        foreach (var g in groups)
        {
            await _stock.ReleaseLockedAsync(new WmsStockChangeInput
            {
                WarehouseId = g.Sample.WarehouseId ?? task.WarehouseId,
                SkuId = g.Row.SkuId,
                BatchNo = g.Sample.BatchNo ?? "",
                Qty = g.Qty,
                OperType = WmsStockOperTypeEnum.Unlock,
                BizType = "库位看板快捷出库作废",
                BizId = task.OrderId,
                BizNo = task.TaskNo,
                Remark = $"快捷出库作废释放锁定（任务 {task.TaskNo}）"
            });
        }
    }

    /// <summary>
    /// 【完成出库 · 统一结算】任务 Done 后一次结清实物与锁定：
    ///   ① 装载明细：按「装载行」聚合本任务明细量，Quantity -= 聚合量、LockedQuantity -= 聚合量
    ///      （单任务独占该行时锁量归零；多任务共享该行时只归还自己的锁），归零置「已清空」并重算容器合计；
    ///   ② 台账锁定：按本任务实出量释放 LockedQty（ReleaseLedgerLocksOnSettleAsync），
    ///      Qty 由完成收口的「刷新统计」按装载明细收敛，不手工扣减，避免重复；
    ///   ③ IsSettled 条件抢占保证同一任务只结算一次（与 Finish 同事务，失败整体回滚）。
    /// 【托盘解绑】由同链路 SyncContainerOnOutboundAsync 处理；【拣货任务】由 CreatePickTaskOnDeviceDoneAsync 激活。
    /// </summary>
    private async Task SettleOutboundTaskAsync(WmsTask task)
    {
        // ① 前置拦截：仅真实出库任务（非镜像）需结算
        if (!ShouldSettleOutbound(task)) return;

        // ② 作废护栏 + 幂等抢占 + 波次任务计数，须在装载行结算之前完成：
        //   纯托盘任务 / 缺装载行时 groups.Count=0，若提前返回会导致波次 DoneTaskCount 少计、拣货任务不激活。
        if (!await CanSettleOutboundAsync(task)) return;

        // ③ 装载行聚合结算（无物料可结算时跳过，完成计数已在上一步落地）
        var (groups, _) = await ResolveOutboundContentGroupsAsync(task.Id);
        if (groups.Count > 0) await SettleEachGroupAsync(groups);

        // ④ 释放台账锁定：审核/快捷发起时锁过的 LockedQty 随本次实出量归还
        await ReleaseLedgerLocksOnSettleAsync(task);
    }

    /// <summary>① 前置拦截：仅真实出库任务（非镜像行）需结算</summary>
    private bool ShouldSettleOutbound(WmsTask task)
        => task.OptType == WmsTaskOptTypeEnum.Outbound
           // 镜像行是拣货任务的状态投影，没有自己的锁量；结算它会二次扣同一装载行
           && task.RelatedTaskId == null;

    /// <summary>
    /// 快捷出库任务判别：来源链路为看板快捷出库（无审核环节，台账锁定在发起锁量时补记）。
    /// 发起锁定、作废释放两处共用同一口径，避免判断漂移。
    /// </summary>
    private static bool IsQuickOutboundTask(WmsTask task)
        => task.OptType == WmsTaskOptTypeEnum.Outbound
           && task.LinkType == WmsTaskLinkTypeEnum.BoardQuick;

    /// <summary>② 结算前置：波次作废护栏 → IsSettled 幂等抢占 → 波次设备任务计数；不通过返回 false</summary>
    private async Task<bool> CanSettleOutboundAsync(WmsTask task)
    {
        var isWaveChain = task.WaveId > 0;

        // 波次作废护栏：已作废波次的在途任务被人工重新执行时不再落账
        if (isWaveChain)
        {
            var wave = await _waveRep.GetByIdAsync(task.WaveId);
            if (wave == null || wave.Status != WmsWaveStatusEnum.Picking) return false;
        }

        // 幂等抢占：条件更新保证同一任务只结算一次（与 Finish 同事务，失败整体回滚标记不残留）
        if (task.IsSettled) return false;
        var claimed = await Rep.AsUpdateable()
            .SetColumns(t => new WmsTask { IsSettled = true })
            .Where(t => t.Id == task.Id && !t.IsSettled)
            .ExecuteCommandAsync();
        if (claimed == 0) return false;

        // 波次链：原子递增已完成设备任务数（用波次行 UPDATE 串行化并发收口，不依赖读未提交的 Done 状态）
        if (isWaveChain)
            await _waveRep.AsUpdateable()
                .SetColumns(w => new WmsWave { DoneTaskCount = w.DoneTaskCount + 1 })
                .Where(w => w.Id == task.WaveId)
                .ExecuteCommandAsync();

        return true;
    }

    /// <summary>③ 逐装载行结算实物：扣数量/还锁量 → 归零置已清空 → 重算容器</summary>
    private async Task SettleEachGroupAsync(
        List<(WmsContainerContent Row, decimal Qty, WmsTaskDetail Sample)> groups)
    {
        foreach (var g in groups)
        {
            // 本任务在该装载行上的锁量 = 明细聚合量；按它归还，单任务时正好归零
            await SettleOneGroupAsync(g.Row, g.Qty);
        }
    }

    /// <summary>单装载行结算实物：原子扣数量并归还本行锁量 → 归零置「已清空」→ 重算容器装载合计</summary>
    private async Task SettleOneGroupAsync(WmsContainerContent row, decimal settleQty)
    {
        // ① 扣数量、按本任务锁量归还（原子条件防负数，失败让事务回滚）
        var affected = await _contentRep.AsUpdateable()
            .SetColumns(c => new WmsContainerContent
            {
                Quantity = c.Quantity - settleQty,
                LockedQuantity = c.LockedQuantity - settleQty
            })
            .Where(c => c.Id == row.Id && c.Quantity >= settleQty && c.LockedQuantity >= settleQty)
            .ExecuteCommandAsync();
        if (affected == 0)
        {
            // 无锁量的装载行（纯托盘占位/锁已释放）只扣数量，锁量保持 0
            affected = await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent { Quantity = c.Quantity - settleQty })
                .Where(c => c.Id == row.Id && c.LockedQuantity == 0 && c.Quantity >= settleQty)
                .ExecuteCommandAsync();
        }

        if (affected == 0)
            throw Oops.Oh($"装载行【{row.Id}】在库数量不足（需扣 {settleQty}），无法完成出库结算");

        // ② 数量归零置「已清空」，并重算容器装载合计
        await _contentRep.AsUpdateable()
            .SetColumns(c => new WmsContainerContent { Status = WmsContainerContentStatusEnum.Cleared })
            .Where(c => c.Id == row.Id && c.Quantity <= 0)
            .ExecuteCommandAsync();
        await RefreshContainerQtyOnTaskAsync(row.ContainerId);

        // ② 实物 Qty 不在这里手工扣：装载 Quantity 已减，完成收口按装载明细重算一次自然收敛（见 SyncContainerByTaskAsync）
    }

    /// <summary>
    /// 【出库完成 · 释放台账锁定】审核（或快捷出库发起）时锁过的 wms_inventory.LockedQty，
    /// 随本次实出量等量释放；按任务明细「物料+批次」聚合，与锁定维度一致。
    /// </summary>
    private async Task ReleaseLedgerLocksOnSettleAsync(WmsTask task)
    {
        var details = await _detailRep.AsQueryable()
            .Where(d => d.TaskId == task.Id && d.SkuId > 0 && d.Quantity > 0)
            .ToListAsync();
        foreach (var g in details.GroupBy(d => new { d.SkuId, BatchNo = d.BatchNo ?? "" }))
        {
            await _stock.ReleaseLockedAsync(new WmsStockChangeInput
            {
                WarehouseId = task.WarehouseId,
                SkuId = g.Key.SkuId,
                BatchNo = g.Key.BatchNo,
                Qty = g.Sum(EffectiveQty),
                OperType = WmsStockOperTypeEnum.Unlock,
                BizType = "出库任务完成",
                BizId = task.OrderId,
                BizNo = task.TaskNo,
                Remark = $"出库完成释放锁定（任务 {task.TaskNo}）"
            });
        }
    }

    /// <summary>
    /// 快捷出库补记台账锁定：无审核环节，按装载行聚合量 LockAsync，可用量随之减少；
    /// 作废/删除任务时由 ReleaseQuickLedgerAsync 释放，设备完成时随结算释放。
    /// </summary>
    private async Task LockQuickLedgerAsync(WmsTask task,
        List<(WmsContainerContent Row, decimal Qty, WmsTaskDetail Sample)> groups)
    {
        foreach (var g in groups)
        {
            await _stock.LockAsync(new WmsStockChangeInput
            {
                WarehouseId = g.Sample.WarehouseId ?? task.WarehouseId,
                LocationId = g.Sample.LocationId ?? task.SourceLocationId ?? 0,
                SkuId = g.Row.SkuId,
                BatchNo = g.Sample.BatchNo ?? "",
                ContainerCode = g.Sample.ContainerCode ?? "",
                Qty = g.Qty,
                OperType = WmsStockOperTypeEnum.Lock,
                BizType = "库位看板快捷出库",
                BizId = task.OrderId,
                BizNo = task.TaskNo,
                Remark = $"出库任务 {task.TaskNo} 发起锁定（完成/作废时释放）"
            });
        }
    }

    #endregion 出库锁定与结算

    /// <summary>
    /// 【出库完成 · 激活拣货任务】设备出库完成 = 把审核时建的「待出库」任务激活为「待拣货」：
    ///   ① 波次：全部设备任务完成后，按订单逐个激活（一订单一任务）并回填真实货源；
    ///   ② 订单直发（不建波次）：按 LinkType=DirectOrder + OrderId 判定全部完成，激活该订单的拣货任务、订单转「拣货中」；
    ///   ③ 库位看板快捷出库：看板发起时已建「待出库」拣货任务，完成时原地激活（历史在途无预建任务的按 SourceTaskId 补建）；
    ///   ④ 只写 wms_pick_task（拣货业务任务），绝不写 wms_task：设备任务完成 = 收口结算，
    ///      不能在任务中心再插一条「待执行设备任务」；拣货作业在「拣货任务」页继续下一步。
    /// 【复用边界】各链路只共用「任务明细 → 拣货明细」映射；触发时机、幂等键、单据流转各自独立。
    /// 由 SyncContainerByTaskAsync 统一收口调用（入口已限定 Status=Done），与结算同一事务。
    /// </summary>
    private async Task CreatePickTaskOnDeviceDoneAsync(WmsTask task)
    {
        if (task.OptType != WmsTaskOptTypeEnum.Outbound) return;
        // 【双保险】镜像行是旧拣货任务的状态投影，SyncContainerByTaskAsync 已在调用本方法前拦截
        if (task.RelatedTaskId != null) return;

        // 按来源链路分流：波次计数激活 / 订单聚合激活 / 快捷单激活；None 为纯托盘任务，无拣货任务可生成
        if (task.LinkType == WmsTaskLinkTypeEnum.Wave) await ActivateWavePickTasksAsync(task);
        else if (task.LinkType == WmsTaskLinkTypeEnum.DirectOrder) await ActivateDirectOrderPickTaskAsync(task);
        else if (task.LinkType == WmsTaskLinkTypeEnum.BoardQuick) await CreateQuickOutboundPickTaskAsync(task);
    }

    /// <summary>
    /// 【订单直发 · 拣货任务激活】不建波次时按「LinkType=DirectOrder + OrderId」聚合：该订单全部设备任务 Done 后，
    /// 把审核时建的「待出库」拣货任务激活为「待拣货」、回填设备实际货源，订单「出库任务已创建」→「拣货中」。
    /// 【幂等】拣货任务用条件更新抢占（只 WaitingOutbound 可激活），并发最后一个任务重复收口不会二次激活；
    ///   订单状态同样条件更新，与设备任务结算同事务，失败整体回滚。
    /// </summary>
    private async Task ActivateDirectOrderPickTaskAsync(WmsTask task)
    {
        var orderId = task.OrderId!.Value;

        // 全部完成判定：按直发锚点查是否还有未完成的非镜像出库设备任务（无波次头表计数可用）
        if (await Rep.IsAnyAsync(u => u.LinkType == WmsTaskLinkTypeEnum.DirectOrder && u.OrderId == orderId
                && u.OptType == WmsTaskOptTypeEnum.Outbound
                && u.RelatedTaskId == null
                && u.Status != WmsTaskStatusEnum.Done)) return;

        var taskIds = await Rep.AsQueryable()
            .Where(u => u.LinkType == WmsTaskLinkTypeEnum.DirectOrder && u.OrderId == orderId
                                                                      && u.OptType == WmsTaskOptTypeEnum.Outbound &&
                                                                      u.RelatedTaskId == null)
            .Select(u => u.Id).ToListAsync();
        var deviceDetails = await _detailRep.AsQueryable()
            .Where(d => taskIds.Contains(d.TaskId) && d.SkuId > 0 && d.Quantity > 0)
            .ToListAsync();
        if (deviceDetails.Count == 0) return; // 先确认有货可拣再激活，避免空货源流转订单

        await SyncOutboundOrderBatchNoAsync(orderId, deviceDetails); // 设备实际出库批次 → 回写订单明细

        var pickTask = await _pickTaskRep.AsQueryable().FirstAsync(t => t.OutboundOrderId == orderId);
        if (pickTask == null) return;

        var claimed = await _pickTaskRep.AsUpdateable()
            .SetColumns(t => new WmsPickTask { Status = WmsPickStatusEnum.Waiting })
            .Where(t => t.Id == pickTask.Id && t.Status == WmsPickStatusEnum.WaitingOutbound)
            .ExecuteCommandAsync();
        if (claimed == 0) return;

        await RefreshPickDetailSourcesAsync(pickTask.Id, deviceDetails);

        await _outboundOrderRep.AsUpdateable()
            .SetColumns(o => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.Picking })
            .Where(o => o.Id == orderId && o.Status == WmsOutboundOrderStatusEnum.TaskCreated)
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 【出库任务执行完 · 批次回写】出库单明细的批次号只是预约参考，分配货源时不按批次匹配；
    /// 该订单全部出库设备任务完成后，按设备明细（实际从哪个托盘/批次拣出）重算并回写订单明细批次号。
    /// 同一明细拆到多个批次时按实际出库量取主批次（量最大），逐批次明细仍完整保留在设备/拣货明细上；
    /// 无批次管理的装载行不覆盖预约批次。与拣货任务激活同一次收口、同一事务，全量重算保证幂等。
    /// </summary>
    private async Task SyncOutboundOrderBatchNoAsync(long orderId, List<WmsTaskDetail> deviceDetails)
    {
        // 设备明细的 DetailOrderId 在同规格合并后可能只带首个订单Id：用「本单明细Id集合」兜底，
        // 既不会漏掉被合并的行，也不会误改其它订单的明细。
        var detailIds = await _outboundDetailRep.AsQueryable()
            .Where(d => d.OrderId == orderId).Select(d => d.Id).ToListAsync();
        if (detailIds.Count == 0) return;

        var own = deviceDetails.Where(d => detailIds.Contains(d.OrderDetailId)).ToList();
        foreach (var g in own.GroupBy(d => d.OrderDetailId))
        {
            // 实际量优先取硬件回写的 ActualQty，未回写时退化为应出量；按批次聚合后取量最大的批次号
            var batchNo = g.GroupBy(d => d.BatchNo ?? "")
                .Select(x => new
                {
                    BatchNo = x.Key,
                    Qty = x.Sum(EffectiveQty)
                })
                .OrderByDescending(x => x.Qty)
                .First().BatchNo;
            if (string.IsNullOrWhiteSpace(batchNo)) continue;

            await _outboundDetailRep.AsUpdateable()
                .SetColumns(d => new WmsOutboundOrderDetail { BatchNo = batchNo })
                .Where(d => d.Id == g.Key && d.OrderId == orderId)
                .ExecuteCommandAsync();
        }
    }

    /// <summary>
    /// 【波次/出库单】设备全部出库完成 → 按订单激活审核时已建的拣货任务（一订单一任务，1:1）。
    /// 【全部完成判定】波次头表原子计数（历史波次退化为任务状态查询），最后一个完成的任务收口。
    /// 【幂等】PickTaskCreated 条件抢占，一波次只激活一次；与 Finish 同事务，失败整体回滚。
    /// 【不新建】审核已建好任务与逐行明细，这里只把「待出库 → 待拣货」并回填设备实际库位/容器/批次。
    /// 【责任拆分】判定/取数/逐单激活/回填各自独立方法，主方法只做编排。
    /// </summary>
    private async Task ActivateWavePickTasksAsync(WmsTask task)
    {
        var wave = await _waveRep.GetByIdAsync(task.WaveId);
        if (wave == null || wave.Status != WmsWaveStatusEnum.Picking || wave.PickTaskCreated) return;
        if (!await IsWaveOutboundAllDoneAsync(wave)) return;

        var taskIds = await LoadWaveOutboundTaskIdsAsync(wave.Id);
        var deviceDetails = await _detailRep.AsQueryable()
            .Where(d => taskIds.Contains(d.TaskId) && d.SkuId > 0 && d.Quantity > 0)
            .ToListAsync();
        if (deviceDetails.Count == 0) return; // 先确认有货可拣，再抢占，避免标记已置却没激活任务

        var claimed = await _waveRep.AsUpdateable()
            .SetColumns(w => new WmsWave { PickTaskCreated = true })
            .Where(w => w.Id == wave.Id && w.Status == WmsWaveStatusEnum.Picking && !w.PickTaskCreated)
            .ExecuteCommandAsync();
        if (claimed == 0) return;

        // 订单维度以「波次下的出库订单」为准，不依赖设备明细上的订单Id：
        // 同规格合并/历史数据里设备明细可能只带首个订单Id，按它取会漏掉其余订单的拣货任务。
        var orderIds = await _outboundOrderRep.AsQueryable()
            .Where(o => o.WaveId == wave.Id).Select(o => o.Id).ToListAsync();
        foreach (var orderId in orderIds)
        {
            await ActivateOrderPickTaskAsync(orderId, wave, deviceDetails, taskIds.Count);
            await SyncOutboundOrderBatchNoAsync(orderId, deviceDetails); // 设备实际出库批次 → 回写订单明细
        }

        // 全部设备任务完成、拣货任务已激活才流转订单「已加波次/任务已创建」→「拣货中」
        await _outboundOrderRep.AsUpdateable()
            .SetColumns(o => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.Picking })
            .Where(o => o.WaveId == wave.Id
                        && (o.Status == WmsOutboundOrderStatusEnum.InWave ||
                            o.Status == WmsOutboundOrderStatusEnum.TaskCreated))
            .ExecuteCommandAsync();
    }

    /// <summary>波次出库设备任务是否全部完成（新波次用原子计数，历史波次退化为状态查询）</summary>
    private async Task<bool> IsWaveOutboundAllDoneAsync(WmsWave wave)
        => wave.TaskCount > 0
            ? wave.DoneTaskCount >= wave.TaskCount
            : !await Rep.IsAnyAsync(u => u.WaveId == wave.Id
                                         && u.OptType == WmsTaskOptTypeEnum.Outbound
                                         && u.RelatedTaskId == null
                                         && u.Status != WmsTaskStatusEnum.Done);

    /// <summary>取波次下全部非镜像出库设备任务Id（聚合设备明细用）</summary>
    private async Task<List<long>> LoadWaveOutboundTaskIdsAsync(long waveId)
        => await Rep.AsQueryable()
            .Where(u => u.WaveId == waveId && u.OptType == WmsTaskOptTypeEnum.Outbound && u.RelatedTaskId == null)
            .Select(u => u.Id).ToListAsync();

    /// <summary>
    /// 激活单张订单的拣货任务：补波次/拣货员、状态转「待拣货」，再按设备明细回填逐行货源。
    /// 【兼容历史在途数据】审核改造前下发的波次没有拣货任务，按该订单设备明细补建一张。
    /// </summary>
    private async Task ActivateOrderPickTaskAsync(long orderId, WmsWave wave, List<WmsTaskDetail> deviceDetails,
        int deviceTaskCount)
    {
        var own = deviceDetails.Where(d => (d.DetailOrderId ?? 0) == orderId).ToList();
        // 同规格合并后设备明细只带首个订单Id：退化为按物料从波次全部货源回填（组内库位/托盘一致）
        if (own.Count == 0) own = deviceDetails;
        if (own.Count == 0) return;

        var pickTask = await _pickTaskRep.AsQueryable().FirstAsync(t => t.OutboundOrderId == orderId);
        if (pickTask == null)
        {
            await CreateLegacyWavePickTaskAsync(orderId, wave, own, deviceTaskCount);
            return;
        }

        if (pickTask.Status != WmsPickStatusEnum.WaitingOutbound) return; // 已激活/已结案

        pickTask.WaveId = wave.Id;
        pickTask.WaveNo = wave.OrderNo;
        pickTask.Status = WmsPickStatusEnum.Waiting;
        await _pickTaskRep.UpdateAsync(pickTask);

        await RefreshPickDetailSourcesAsync(pickTask.Id, own);
    }

    /// <summary>按设备明细回填拣货明细的真实库位/容器/批次（优先订单明细Id、退化为物料匹配；应拣量不变）</summary>
    private async Task RefreshPickDetailSourcesAsync(long pickTaskId, List<WmsTaskDetail> own)
    {
        var rows = await _pickDetailRep.AsQueryable().Where(d => d.TaskId == pickTaskId).ToListAsync();
        foreach (var row in rows)
        {
            var src = own.FirstOrDefault(d => d.OrderDetailId == row.OrderDetailId)
                      ?? own.FirstOrDefault(d => d.SkuId == row.SkuId);
            if (src == null) continue;
            await _pickDetailRep.AsUpdateable()
                .SetColumns(d => new WmsPickTaskDetail
                {
                    LocationId = src.LocationId ?? 0,
                    LocationCode = src.LocationCode ?? "",
                    ContainerCode = src.ContainerCode ?? "",
                    BatchNo = src.BatchNo ?? ""
                })
                .Where(d => d.Id == row.Id)
                .ExecuteCommandAsync();
        }
    }

    /// <summary>兼容历史在途波次：审核时未建拣货任务，按该订单设备明细补建一张待拣货任务</summary>
    private async Task CreateLegacyWavePickTaskAsync(long orderId, WmsWave wave, List<WmsTaskDetail> own,
        int deviceTaskCount)
    {
        var order = await _outboundOrderRep.GetByIdAsync(orderId);
        var pickTask = new WmsPickTask
        {
            OrderNo = await GeneratePickTaskNoAsync(),
            OutboundOrderId = orderId,
            OutboundOrderNo = order?.OrderNo ?? "",
            WaveId = wave.Id,
            WaveNo = wave.OrderNo,
            WarehouseId = wave.WarehouseId,
            Status = WmsPickStatusEnum.Waiting,
            Remark = $"波次 {wave.OrderNo} 全部出库设备任务完成后补建（{deviceTaskCount} 个任务）"
        };
        await _pickTaskRep.InsertAsync(pickTask);

        var rows = await BuildPickDetailsAsync(own, pickTask.Id);
        await _pickDetailRep.Context.Insertable(rows).ExecuteCommandAsync();
    }

    /// <summary>
    /// 【库位看板快捷出库】无波次锚点的拣货任务处理，分两种数据：
    ///   ① 新链路：看板发起出库时已建「待出库」拣货任务 → 设备出库完成时原地激活为「待拣货」，
    ///      并把出库单「出库任务已创建」推进到「拣货中」（与订单直发链路激活口径一致）；
    ///   ② 历史在途：改造前发起的快捷出库单没有预建拣货任务 → 保持原行为，按 SourceTaskId 幂等补建一张待拣货任务。
    /// 只写 wms_pick_task，不写 wms_task，避免任务中心多出一条待执行任务。
    /// </summary>
    private async Task CreateQuickOutboundPickTaskAsync(WmsTask task)
    {
        // 托盘纯设备任务没有关联单据、也没有物料可拣
        if (task.OrderId is not > 0) return;

        // ① 新链路：看板发起时已建的「待出库」拣货任务，设备完成后激活
        var existing = await _pickTaskRep.AsQueryable()
            .FirstAsync(t => t.OutboundOrderId == task.OrderId.Value);
        if (existing != null)
        {
            if (existing.Status != WmsPickStatusEnum.WaitingOutbound) return;

            var deviceDetails = await _detailRep.AsQueryable()
                .Where(d => d.TaskId == task.Id && d.SkuId > 0 && d.Quantity > 0)
                .ToListAsync();
            if (deviceDetails.Count == 0) return;

            // 条件抢占：并发最后一个设备任务重复收口时只激活一次
            var claimed = await _pickTaskRep.AsUpdateable()
                .SetColumns(t => new WmsPickTask { Status = WmsPickStatusEnum.Waiting })
                .Where(t => t.Id == existing.Id && t.Status == WmsPickStatusEnum.WaitingOutbound)
                .ExecuteCommandAsync();
            if (claimed == 0) return;

            await RefreshPickDetailSourcesAsync(existing.Id, deviceDetails);
            await _outboundOrderRep.AsUpdateable()
                .SetColumns(o => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.Picking })
                .Where(o => o.Id == task.OrderId.Value && o.Status == WmsOutboundOrderStatusEnum.TaskCreated)
                .ExecuteCommandAsync();
            return;
        }

        // ② 历史在途：没有预建拣货任务，按设备明细补建一张「待拣货」任务（保持原有行为）
        if (await _pickTaskRep.IsAnyAsync(t => t.SourceTaskId == task.Id)) return;

        var details = await _detailRep.AsQueryable()
            .Where(d => d.TaskId == task.Id && d.SkuId > 0 && d.Quantity > 0)
            .ToListAsync();
        if (details.Count == 0) return;

        var bizNo = (await _outboundOrderRep.GetByIdAsync(task.OrderId.Value))?.OrderNo ?? "";
        var pickTask = new WmsPickTask
        {
            OrderNo = await GeneratePickTaskNoAsync(),
            WaveId = 0,
            WaveNo = bizNo, // 快捷出库没有波次，这里记快捷出库单号便于溯源
            SourceTaskId = task.Id,
            WarehouseId = task.WarehouseId,
            PickerUserId = task.ExecutorUserId,
            PickerUserName = task.ExecutorUserName,
            Status = WmsPickStatusEnum.Waiting,
            Remark = $"库位看板快捷出库任务 {task.TaskNo}"
        };
        await _pickTaskRep.InsertAsync(pickTask);

        var pickDetails = await BuildPickDetailsAsync(details, pickTask.Id);
        await _pickDetailRep.Context.Insertable(pickDetails).ExecuteCommandAsync();
    }

    /// <summary>
    /// 【两条链路唯一共用点】任务明细 → 拣货明细：订单号批量查一次避免 N+1，
    /// 保留订单维度（每行仍带 OrderDetailId / OutboundOrderId），不做同物料合并。
    /// </summary>
    private async Task<List<WmsPickTaskDetail>> BuildPickDetailsAsync(List<WmsTaskDetail> details, long pickTaskId)
    {
        var orderIds = details.Select(d => d.DetailOrderId ?? 0).Where(id => id > 0).Distinct().ToList();
        var orderNos = (await _outboundOrderRep.AsQueryable()
                .Where(o => orderIds.Contains(o.Id)).ToListAsync())
            .ToDictionary(o => o.Id, o => o.OrderNo);

        return details.Select(d => new WmsPickTaskDetail
        {
            TaskId = pickTaskId,
            OutboundOrderId = d.DetailOrderId ?? 0,
            OutboundOrderNo = orderNos.GetValueOrDefault(d.DetailOrderId ?? 0, ""),
            OrderDetailId = d.OrderDetailId,
            SkuId = d.SkuId,
            BatchNo = d.BatchNo ?? "",
            LocationId = d.LocationId ?? 0,
            LocationCode = d.LocationCode ?? "",
            ContainerCode = d.ContainerCode ?? "",
            ExpectQty = d.Quantity,
            ActualQty = 0,
            Status = WmsPickDetailStatusEnum.Waiting
        }).ToList();
    }

    /// <summary>
    /// 波次出库任务「在途或已完成」检查：任务已下发执行（执行中/设备已完成/回调执行完）说明
    /// 托盘装载（实物）已扣、货正被设备搬走——此时作废波次/订单会让实物账与单据脱钩，必须拦下；
    /// 待执行/失败态不拦（待执行随波次作废由 MirrorVoidPickTaskAsync 一并终止，失败态本就不会再执行）。
    /// 供 WmsWaveService.Void、WmsOutboundOrderService.Void 调用。
    /// </summary>
    internal async Task EnsureWaveOutboundNotExecutingAsync(long waveId)
    {
        var inFlight = await Rep.IsAnyAsync(u => u.WaveId == waveId
                                                 && u.OptType == WmsTaskOptTypeEnum.Outbound
                                                 && (u.Status == WmsTaskStatusEnum.Running
                                                     || u.Status == WmsTaskStatusEnum.DeviceDone
                                                     || u.Status == WmsTaskStatusEnum.Done));
        if (inFlight) throw Oops.Oh("出库任务已开始执行或已完成（托盘库存已扣），不能再作废");
    }

    /// <summary>
    /// 订单直发出库任务「在途或已完成」检查（作废护栏）：与波次护栏同口径，锚点换成 LinkType+OrderId。
    /// 任务已下发执行/已完成说明托盘装载实物已扣，此时作废订单会让账实脱钩，必须拦下；
    /// 待执行/失败态不拦（随订单作废由 VoidDirectOutboundTasksAsync 终止）。
    /// 【看板快捷出库】同样无波次，一并按 LinkType=BoardQuick+OrderId 纳入护栏。
    /// 供 WmsOutboundOrderService.Void 调用。
    /// </summary>
    internal async Task EnsureDirectOutboundNotExecutingAsync(long orderId)
    {
        var inFlight = await Rep.IsAnyAsync(u => (u.LinkType == WmsTaskLinkTypeEnum.DirectOrder
                                                  || u.LinkType == WmsTaskLinkTypeEnum.BoardQuick)
                                                 && u.OrderId == orderId
                                                 && u.OptType == WmsTaskOptTypeEnum.Outbound
                                                 && (u.Status == WmsTaskStatusEnum.Running
                                                     || u.Status == WmsTaskStatusEnum.DeviceDone
                                                     || u.Status == WmsTaskStatusEnum.Done));
        if (inFlight) throw Oops.Oh("订单直发出库任务已开始执行或已完成（托盘库存已扣），不能再作废");
    }

    /// <summary>
    /// 上架/入库设备任务「在途或已完成」检查（撤销上架 / 取消入库单前的护栏）：
    ///   关联设备任务已下发执行（执行中/设备已完成）说明货正被设备搬、可能已离开原库位；
    ///   已完成说明货已落位并入账——此时撤销上架/取消单据会让实物账与单据脱钩，必须拦下。
    /// 只有「待定/待处理/失败/重新执行」这类还没动的任务才允许随撤销一起终止。
    /// 【调用方】WmsPutawayTaskService.Cancel 传 putawayTaskId（只拦本上架任务）；
    ///           WmsInboundOrderService.Cancel 传 inboundOrderId（拦整单，避免部分已落位仍整单回滚）。
    /// </summary>
    internal async Task EnsurePutawayNotExecutingAsync(long? putawayTaskId = null, long? inboundOrderId = null)
    {
        var putawayId = putawayTaskId ?? 0;
        var orderId = inboundOrderId ?? 0;
        if (putawayId <= 0 && orderId <= 0) return;

        var inFlight = await Rep.AsQueryable()
            .Where(u => u.OrderType == WmsTaskOrderTypeEnum.InboundTask)
            .Where(u => u.Status == WmsTaskStatusEnum.Running
                        || u.Status == WmsTaskStatusEnum.DeviceDone
                        || u.Status == WmsTaskStatusEnum.Done)
            .WhereIF(putawayId > 0, u => u.RelatedTaskId == putawayId)
            .WhereIF(orderId > 0, u => u.OrderId == orderId)
            .AnyAsync();
        if (inFlight) throw Oops.Oh("上架任务已开始执行或已完成（货物已落位），不能再撤销/取消");
    }

    /// <summary>
    /// 订单直发作废收口：终止该订单待执行的出库设备任务并归还装载锁量（与 MirrorVoidPickTaskAsync 同口径），
    /// 不留永远执行中的僵尸任务，也不留锁泄漏。供 WmsOutboundOrderService.Void 调用（同事务）。
    /// 【看板快捷出库】同样按 LinkType+OrderId 识别，与直发任务一起终止。
    /// </summary>
    internal async Task VoidDirectOutboundTasksAsync(long orderId, string reason)
    {
        var ids = await Rep.AsQueryable()
            .Where(u => (u.LinkType == WmsTaskLinkTypeEnum.DirectOrder
                         || u.LinkType == WmsTaskLinkTypeEnum.BoardQuick)
                        && u.OrderId == orderId
                        && u.OptType == WmsTaskOptTypeEnum.Outbound
                        && (u.Status == WmsTaskStatusEnum.Waiting
                            || u.Status == WmsTaskStatusEnum.Running
                            || u.Status == WmsTaskStatusEnum.Retry))
            .Select(u => u.Id).ToListAsync();
        foreach (var id in ids) await ReleaseOutboundLockAsync(id);
        // 任务作废不再执行 → 删除库位预占，库位立即可以被其他任务重新占用
        foreach (var id in ids) await _reservation.DeleteByTaskAsync(id);

        await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask { Status = WmsTaskStatusEnum.Failed, AbnormalReason = reason })
            .Where(u => (u.LinkType == WmsTaskLinkTypeEnum.DirectOrder
                         || u.LinkType == WmsTaskLinkTypeEnum.BoardQuick)
                        && u.OrderId == orderId
                        && (u.Status == WmsTaskStatusEnum.Waiting
                            || u.Status == WmsTaskStatusEnum.Running
                            || u.Status == WmsTaskStatusEnum.Retry))
            .ExecuteCommandAsync();
    }

    /// <summary>按「库位+物料(+批次/容器)」圈装载行：锁定与结算共用同一口径，保证锁的和扣的是同一行</summary>
    private async Task<WmsContainerContent?> FindOutboundContentRowAsync(long locationId, long skuId,
        string? containerCode, string? batchNo)
    {
        var rows = await _contentRep.AsQueryable()
            .Includes(c => c.Container).Includes(c => c.Batch)
            .Where(c => c.SkuId == skuId && c.LocationId == locationId
                                         && c.Quantity > 0 && c.Status != WmsContainerContentStatusEnum.Cleared)
            .ToListAsync();
        if (!string.IsNullOrWhiteSpace(containerCode))
            rows = rows.Where(c => c.Container?.Code == containerCode).ToList();
        rows = string.IsNullOrWhiteSpace(batchNo)
            ? rows.Where(c => c.BatchId == null).ToList()
            : rows.Where(c => (c.Batch?.BatchNo ?? "") == batchNo).ToList();
        return rows.Count > 0 ? rows[0] : null;
    }

    /// <summary>容器装载合计以装载明细为准重算（入库上限校验口径）</summary>
    private async Task RefreshContainerQtyOnTaskAsync(long containerId)
    {
        var total = await _contentRep.AsQueryable().Where(c => c.ContainerId == containerId).SumAsync(c => c.Quantity);
        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer { CurrentUnitQty = total })
            .Where(c => c.Id == containerId)
            .ExecuteCommandAsync();
    }

    #endregion 出库设备任务

    /// <summary>
    /// 移库完成（任务收口）：移库的对象是「托盘」，不是库存 ——
    ///   ① 托盘跟随：源库位该托盘（任务明细的容器编码）改到目标库位（pre_location_id=源库位）；
    ///   ② 托盘上有装载内容时，才把该托盘的装载行搬到目标库位，并逐行留 delta=0 移库流水
    ///      （库存总量不变，只同步实物位置；统计行以装载明细为准先对齐再落流水）；
    ///   ③ 空托盘（无装载内容）→ 只执行 ①，完全不碰库存（不刷新统计、不写流水）。
    /// 明细为空（旧任务/库位看板整托）→ 退化到「源库位上的托盘」。
    /// </summary>
    /// <summary>移库收口上下文：一次预取的库位/托盘/装载行，供各步骤复用，避免重复查库</summary>
    private sealed class MoveTaskContext
    {
        public WmsTask Task { get; init; } = null!;
        public WmsLocation From { get; init; } = null!;
        public WmsLocation To { get; init; } = null!;
        public List<WmsContainer> Containers { get; init; } = new();
        public Dictionary<long, List<WmsContainerContent>> RowsByContainer { get; init; } = new();

        public List<WmsTaskDetail> SkuDetails { get; init; } = new();

        // 补缺统计行按 Sku+批次去重（原每个托盘重复补同一维度）
        public HashSet<(long SkuId, long? BatchId)> EnsuredDims { get; } = new();
    }

    private async Task SyncContainerOnMoveTaskAsync(WmsTask task)
    {
        // ① 前置校验 + 库位/托盘/装载行一次预取（无效场景返回 null 直接跳过）
        var ctx = await BuildMoveContextAsync(task);
        if (ctx == null) return;

        // ② 逐托盘搬移：装载行跟随 + delta=0 流水 → 搬空则托盘跟随
        foreach (var con in ctx.Containers)
            await MoveOneContainerAsync(ctx, con);
    }

    /// <summary>① 构建移库上下文：校验有效性、定位待搬托盘、批量预取装载行；任一前置条件不满足返回 null</summary>
    private async Task<MoveTaskContext?> BuildMoveContextAsync(WmsTask task)
    {
        if (task.SourceLocationId is not > 0 || task.TargetLocationId is not > 0) return null;
        var fromId = task.SourceLocationId.Value;
        var toId = task.TargetLocationId.Value;
        if (fromId == toId) return null;

        // 目标位已有托盘 → 要么已被前一次调用搬过去（幂等跳过），要么现场撞托，两种都不该再覆盖
        if (await _containerRep.IsAnyAsync(c => c.CurrentLocationId == toId)) return null;

        var from = await _locationRep.GetByIdAsync(fromId);
        var to = await _locationRep.GetByIdAsync(toId);
        if (from == null || to == null) return null;

        var details = await _detailRep.AsQueryable().Where(d => d.TaskId == task.Id).ToListAsync();
        var containers = await FindMoveContainersAsync(fromId, details);
        if (containers.Count == 0) return null;

        return new MoveTaskContext
        {
            Task = task,
            From = from,
            To = to,
            Containers = containers,
            RowsByContainer = await LoadMoveRowsByContainerAsync(containers, fromId),
            // 只有物料行才动库存：SkuId=0 是空托盘占位行（只承载托盘编码）
            SkuDetails = details.Where(d => d.SkuId > 0).ToList()
        };
    }

    /// <summary>② 定位待搬托盘：明细容器编码优先，旧任务无编码时退化为源库位上的托盘</summary>
    private async Task<List<WmsContainer>> FindMoveContainersAsync(long fromId, List<WmsTaskDetail> details)
    {
        var pinnedCodes = details.Select(d => d.ContainerCode)
            .Where(c => !string.IsNullOrWhiteSpace(c)).Distinct().ToList();
        if (pinnedCodes.Count == 0)
            pinnedCodes = await _containerRep.AsQueryable()
                .Where(c => c.CurrentLocationId == fromId).Select(c => c.Code).ToListAsync();
        if (pinnedCodes.Count == 0) return new List<WmsContainer>();

        return await _containerRep.AsQueryable()
            .Where(c => c.CurrentLocationId == fromId && pinnedCodes.Contains(c.Code))
            .ToListAsync();
    }

    /// <summary>③ 批量预取装载行并按容器分组：避免每个容器各查一次（多托盘移库 N+1）</summary>
    private async Task<Dictionary<long, List<WmsContainerContent>>> LoadMoveRowsByContainerAsync(
        List<WmsContainer> containers, long fromId)
    {
        var containerIds = containers.Select(c => c.Id).ToList();
        var allMoveRows = await _contentRep.AsQueryable()
            .Where(c => containerIds.Contains(c.ContainerId) && c.LocationId == fromId
                                                             && c.Quantity > 0 &&
                                                             c.Status != WmsContainerContentStatusEnum.Cleared)
            .Includes(c => c.Batch)
            .ToListAsync();
        return allMoveRows.GroupBy(c => c.ContainerId).ToDictionary(g => g.Key, g => g.ToList());
    }

    /// <summary>④ 单托盘搬移编排：先搬有货装载行，再按源位余量决定是否让托盘跟随</summary>
    private async Task MoveOneContainerAsync(MoveTaskContext ctx, WmsContainer con)
    {
        ctx.RowsByContainer.TryGetValue(con.Id, out var rows);
        // 按明细的 Sku+批次过滤（明细未指定批次则该 Sku 全搬）
        var moveRows = ctx.SkuDetails.Count == 0
            ? rows ?? new List<WmsContainerContent>()
            : (rows ?? new List<WmsContainerContent>()).Where(c => ctx.SkuDetails.Any(d => d.SkuId == c.SkuId
                && (string.IsNullOrWhiteSpace(d.BatchNo) || d.BatchNo == (c.Batch?.BatchNo ?? "")))).ToList();

        // 库存仅在托有货时同步：搬空/空托盘跳过补缺与流水
        if (moveRows.Count > 0) await MoveContainerRowsAsync(ctx, con, moveRows);

        // 源位该托盘仍有余货（拆货部分搬）→ 托盘不动；否则跟随到目标位
        await FollowContainerIfEmptyAsync(ctx, con);
    }

    /// <summary>⑤ 逐装载行搬移：补缺统计行（按维度去重）+ 改库位 + delta=0 移库流水（移库不改总量）</summary>
    private async Task MoveContainerRowsAsync(MoveTaskContext ctx, WmsContainer con, List<WmsContainerContent> moveRows)
    {
        foreach (var g in moveRows.GroupBy(c => new { c.SkuId, c.BatchId }))
        {
            if (!ctx.EnsuredDims.Add((g.Key.SkuId, g.Key.BatchId))) continue;
            // 不覆盖账面，避免冲掉在途出库预留
            await _stock.EnsureInventoryRowFromContentAsync(ctx.From.WarehouseId, g.Key.SkuId, g.Key.BatchId,
                g.First().Batch?.BatchNo ?? "");
        }

        foreach (var row in moveRows)
        {
            await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent { LocationId = ctx.To.Id })
                .Where(c => c.Id == row.Id)
                .ExecuteCommandAsync();
            await _stock.MoveAsync(BuildMoveStockInput(ctx, con, row));
        }
    }

    /// <summary>组装一行 delta=0 移库流水（BizId 溯源到移库单，供反查来源单据）</summary>
    private static WmsStockMoveInput
        BuildMoveStockInput(MoveTaskContext ctx, WmsContainer con, WmsContainerContent row) => new()
    {
        WarehouseId = ctx.From.WarehouseId,
        FromLocationId = ctx.From.Id,
        FromLocationCode = ctx.From.Code,
        ToLocationId = ctx.To.Id,
        ToLocationCode = ctx.To.Code,
        SkuId = row.SkuId,
        BatchNo = row.Batch?.BatchNo ?? "",
        ContainerCode = con.Code,
        Qty = row.Quantity,
        BizType = "任务完成移库",
        BizId = ctx.Task.OrderId,
        BizNo = ctx.Task.TaskNo
    };

    /// <summary>⑥ 托盘跟随：源位仍有余货则不动；搬空/空托盘则 pre=源位、current=目标位（归属同步目标库位仓库）</summary>
    private async Task FollowContainerIfEmptyAsync(MoveTaskContext ctx, WmsContainer con)
    {
        var hasRest = await _contentRep.AsQueryable()
            .AnyAsync(c => c.ContainerId == con.Id && c.LocationId == ctx.From.Id
                                                   && c.Quantity > 0 &&
                                                   c.Status != WmsContainerContentStatusEnum.Cleared);
        if (hasRest) return;

        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer
            {
                PreLocationId = ctx.From.Id,
                CurrentLocationId = ctx.To.Id,
                LocationCode = ctx.To.Code,
                WarehouseId = ctx.To.WarehouseId
            })
            .Where(c => c.Id == con.Id)
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 移库任务完成 → 回写来源移库单：待执行 → 已完成。
    /// 同单若还有未完成的移库任务（历史多任务单）先不置完成，等最后一个任务收口；
    /// 条件更新（只动「待执行」）保证重复回调/并发完成不会把已取消的单据改回完成。
    /// </summary>
    private async Task FinishMovementOrderAsync(WmsTask task)
    {
        if (task.OrderType != WmsTaskOrderTypeEnum.MoveTask || task.OrderId is not > 0) return;

        var hasPending = await Rep.AsQueryable().AnyAsync(t => t.OrderId == task.OrderId
                                                               && t.OrderType == WmsTaskOrderTypeEnum.MoveTask
                                                               && t.Id != task.Id
                                                               && t.Status != WmsTaskStatusEnum.Done
                                                               && t.Status != WmsTaskStatusEnum.Failed);
        if (hasPending) return;

        await _movementOrderRep.AsUpdateable()
            .SetColumns(o => new WmsMovementOrder { Status = WmsMovementStatusEnum.Finished })
            .Where(o => o.Id == task.OrderId && o.Status == WmsMovementStatusEnum.Waiting)
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 按任务明细找托盘：① 统一任务明细 ContainerCode → ② 上架明细 OrderDetailId 反查兜底。
    /// 下发弹框选择的托盘会同时写两处，任一处存在即可在完成时定位托盘并绑定物料装载行。
    /// </summary>
    private async Task<WmsContainer?> FindTaskContainerAsync(WmsTask task)
    {
        var codes = await _detailRep.AsQueryable()
            .Where(d => d.TaskId == task.Id && d.ContainerCode != "")
            .Select(d => d.ContainerCode)
            .ToListAsync();

        // ② 旧上架明细兜底：统一任务明细缺失托盘编码时，从 OrderDetailId 指回的上架明细取
        if (task.RelatedTaskId is > 0)
        {
            var detailIds = await _detailRep.AsQueryable()
                .Where(d => d.TaskId == task.Id && d.OrderDetailId > 0)
                .Select(d => d.OrderDetailId)
                .ToListAsync();
            if (detailIds.Count > 0)
            {
                var sourceCodes = await _putawayDetailRep.AsQueryable()
                    .Where(d => detailIds.Contains(d.Id) && d.ContainerCode != "")
                    .Select(d => d.ContainerCode)
                    .ToListAsync();
                codes.AddRange(sourceCodes);
            }
        }

        var code = codes.FirstOrDefault(c => !string.IsNullOrWhiteSpace(c));
        return string.IsNullOrWhiteSpace(code) ? null : await _containerRep.GetFirstAsync(c => c.Code == code);
    }

    /// <summary>
    /// 波次作废时同步收口统一任务中心的拣货任务：
    ///   旧表任务已由调用方置为「已作废」，这里把 wms_task 上对应的待处理/执行中/重新执行任务置为
    ///   「操作失败待处理」并记录原因（统一任务无「已作废」状态，DDL 契约 0~7），
    ///   保证任务中心不留永远执行中的僵尸任务。
    /// </summary>
    internal async Task MirrorVoidPickTaskAsync(long waveId, string reason)
    {
        // 作废前先归还这些出库任务锁定的装载量：任务不再执行，锁不能留在 wms_container_content 上
        var outboundTaskIds = await Rep.AsQueryable()
            .Where(u => u.WaveId == waveId && u.OptType == WmsTaskOptTypeEnum.Outbound
                                           && (u.Status == WmsTaskStatusEnum.Waiting ||
                                               u.Status == WmsTaskStatusEnum.Running ||
                                               u.Status == WmsTaskStatusEnum.Retry))
            .Select(u => u.Id).ToListAsync();
        foreach (var id in outboundTaskIds) await ReleaseOutboundLockAsync(id);
        // 波次作废后这些任务不再执行 → 同步删除它们的库位预占
        foreach (var id in outboundTaskIds) await _reservation.DeleteByTaskAsync(id);

        await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask { Status = WmsTaskStatusEnum.Failed, AbnormalReason = reason })
            .Where(u => u.WaveId == waveId
                        && (u.Status == WmsTaskStatusEnum.Waiting || u.Status == WmsTaskStatusEnum.Running ||
                            u.Status == WmsTaskStatusEnum.Retry))
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 旧拣货任务状态回写统一任务（头表，按 RelatedTaskId 定位镜像行，无镜像自动跳过）：
    ///   提交拣货结案（完成/短拣）、上报异常、恢复拣货时调用，保证任务中心与现场同步、工作台统计不虚增。
    ///   新链路生成的拣货任务不建镜像行，这里会自然跳过，不会把已结算的出库设备任务再结算一遍。
    /// 【明细实拣量】头表状态同步的同时，按「旧明细.OrderDetailId = 统一明细.OrderDetailId」回写实拣数量——
    ///   镜像创建时实拣量还是 0，若只同步头表，任务中心展开行会永远显示实拣 0（短拣差异也看不出来）。
    /// </summary>
    internal async Task SyncPickTaskAsync(WmsPickTask task)
    {
        var unified = await Rep.GetFirstAsync(u =>
            u.RelatedTaskId == task.Id && u.OrderType == WmsTaskOrderTypeEnum.OutboundTask);
        if (unified != null)
        {
            var oldDetails = await _pickDetailRep.AsQueryable().Where(d => d.TaskId == task.Id).ToListAsync();
            foreach (var d in oldDetails)
            {
                await _detailRep.AsUpdateable()
                    .SetColumns(t => new WmsTaskDetail { ActualQty = d.ActualQty })
                    .Where(t => t.TaskId == unified.Id && t.OrderDetailId == d.OrderDetailId)
                    .ExecuteCommandAsync();
            }
        }

        await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask
            {
                Status = MapStatus(task.Status),
                AbnormalReason = task.AbnormalReason ?? "",
                FinishTime = task.FinishTime
            })
            .Where(u => u.RelatedTaskId == task.Id && u.OrderType == WmsTaskOrderTypeEnum.OutboundTask)
            .ExecuteCommandAsync();

        // 出库任务真正结案（完成/短拣 → 回调执行完）时同步托盘解绑；
        // 异常上报/恢复拣货不是完成态，SyncContainerByTaskAsync 内部按 Status==Done 自行拦截
        if (unified != null && MapStatus(task.Status) == WmsTaskStatusEnum.Done)
            await SyncContainerByTaskAsync(unified.Id);
    }

    /// <summary>
    /// 旧上架任务状态回写统一任务（头表，按 RelatedTaskId 定位镜像行，无镜像自动跳过）：
    ///   点「上架」（上架中→执行中）与撤销（已终止→操作失败待处理+原因）时调用；
    ///   上架后由 SyncPutawayAllocatedAsync 补目标库位坐标（不结案），
    ///   设备任务完成由 FinishPutawayOnDeviceDoneAsync 反向回写上架任务「已完成」。
    /// 【已完成/在途任务不回写】执行中、设备已完成、已完成的任务绝不能被后续「撤销」改成失败：
    ///   入口已用 EnsurePutawayNotExecutingAsync 拦截，这里再用状态白名单兜底，防并发把在途任务改坏。
    /// 【撤销即清预占】被终止的设备任务不再执行，同步删除它们的库位预占，库位立即可以被其他任务占用。
    /// </summary>
    internal async Task SyncPutawayTaskAsync(WmsPutawayTask task)
    {
        // 下发中：只把镜像行/待处理任务推进到执行中，不动其它状态
        if (task.Status == WmsPutawayStatusEnum.Doing)
        {
            await Rep.AsUpdateable()
                .SetColumns(u => new WmsTask { Status = WmsTaskStatusEnum.Running, AbnormalReason = "" })
                .Where(u => u.RelatedTaskId == task.Id
                            && u.OrderType == WmsTaskOrderTypeEnum.InboundTask
                            && u.Status != WmsTaskStatusEnum.Done)
                .ExecuteCommandAsync();
            return;
        }

        // 撤销：先按「还没开始执行」的状态白名单终止，再按最终失败态清预占
        //（先改状态后清预占，避免并发下把刚进入执行中的任务预占误删）
        await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask
            {
                Status = WmsTaskStatusEnum.Failed,
                AbnormalReason = $"上架任务已撤销：{task.CancelReason}"
            })
            .Where(u => u.RelatedTaskId == task.Id
                        && u.OrderType == WmsTaskOrderTypeEnum.InboundTask
                        && (u.Status == WmsTaskStatusEnum.Undefined
                            || u.Status == WmsTaskStatusEnum.Waiting
                            || u.Status == WmsTaskStatusEnum.Retry
                            || u.Status == WmsTaskStatusEnum.Failed
                            || u.Status == WmsTaskStatusEnum.DeviceFailed))
            .ExecuteCommandAsync();

        var failedIds = await Rep.AsQueryable()
            .Where(u => u.RelatedTaskId == task.Id
                        && u.OrderType == WmsTaskOrderTypeEnum.InboundTask
                        && u.Status == WmsTaskStatusEnum.Failed)
            .Select(u => u.Id).ToListAsync();
        foreach (var id in failedIds) await _reservation.DeleteByTaskAsync(id);
    }

    /// <summary>
    /// 点「上架」分配库位后回写旧链路镜像行的目标库位/设备坐标（按 RelatedTaskId 定位，无镜像自动跳过）：
    ///   只补设备寻址信息（明细目标库位 Id/编码、头表坐标与 task_data），**不结案**：
    ///   镜像行与新建的库位设备任务一样保持「执行中/待处理」，等任务中心执行完成才收口。
    ///   明细实际量由 Finish 按应作量兜底，下发阶段不写（货还没被设备搬到位）。
    /// 【区分】带 PutawayDeviceTaskRemark 的是「上架」新建的库位设备任务，不能当镜像行回写。
    /// </summary>
    /// <param name="task">上架任务</param>
    /// <param name="details">上架任务明细</param>
    internal async Task SyncPutawayAllocatedAsync(WmsPutawayTask task, List<WmsPutawayTaskDetail> details)
    {
        var related = await Rep.AsQueryable()
            .Where(u => u.RelatedTaskId == task.Id && u.OrderType == WmsTaskOrderTypeEnum.InboundTask)
            .ToListAsync();
        var unified = related.FirstOrDefault(u => u.Remark == null || !u.Remark.Contains(PutawayDeviceTaskRemark));
        if (unified == null) return; // 新链路没有镜像行，或只有本次新建的库位设备任务

        var doneDetails = details.Where(d => d.ToLocationId != null).ToList();
        if (doneDetails.Count == 0) return;

        var toIds = doneDetails.Select(d => d.ToLocationId!.Value).Distinct().ToList();
        var toLocs = (await _locationRep.AsQueryable().Where(l => toIds.Contains(l.Id)).ToListAsync())
            .ToDictionary(l => l.Id);

        // ① 明细回写：按「统一明细.OrderDetailId = 旧上架明细Id」对账键补目标库位
        foreach (var d in doneDetails)
        {
            if (!toLocs.TryGetValue(d.ToLocationId!.Value, out var to)) continue;
            await _detailRep.AsUpdateable()
                .SetColumns(t => new WmsTaskDetail { ToLocationId = to.Id, ToLocationCode = to.Code })
                .Where(t => t.TaskId == unified.Id && t.OrderDetailId == d.Id)
                .ExecuteCommandAsync();
        }

        // ② 头表只补坐标与设备协议，状态/完成时间不动（由 Finish 统一收口）
        var firstDone = doneDetails.FirstOrDefault(d => toLocs.ContainsKey(d.ToLocationId!.Value));
        if (firstDone == null) return;
        var firstTo = toLocs[firstDone.ToLocationId!.Value];
        unified.TargetLocationId = firstTo.Id;
        unified.TargetRowNo = firstTo.RowNo ?? 0;
        unified.TargetColNo = firstTo.ColNo ?? 0;
        unified.TargetLayerNo = firstTo.LayerNo ?? 0;
        unified.DepthNo = firstTo.DepthNo;
        await Rep.AsUpdateable()
            .SetColumns(u => new WmsTask
            {
                TargetLocationId = unified.TargetLocationId,
                TargetRowNo = unified.TargetRowNo,
                TargetColNo = unified.TargetColNo,
                TargetLayerNo = unified.TargetLayerNo,
                DepthNo = unified.DepthNo,
                TaskData = BuildDeviceTaskData(unified)
            })
            .Where(u => u.Id == unified.Id)
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 【入库设备任务完成 → 上架任务/入库单闭环】
    /// 点「上架」只下发「库位 + 数量」，上架任务保持「上架中」；当该任务关联的所有入库设备任务
    /// （含历史镜像行）都到「回调执行完」(4)，才把上架任务置「已完成」，并在该入库单下
    /// 所有上架任务都完成后把入库单置「已完成」，并回写该单各批次「首次入库日期」。
    /// 【调用点】由 SyncContainerByTaskAsync 的入库分支统一触发，与 Finish 的状态更新在同一事务内；
    ///   库位看板快捷入库也关联上架任务（RelatedTaskId），同样在这里闭环单据。
    /// </summary>
    /// <param name="deviceTask">本次完成（状态已为 Done）的入库设备任务</param>
    private async Task FinishPutawayOnDeviceDoneAsync(WmsTask deviceTask)
    {
        if (!IsPutawayRelatedInboundTask(deviceTask)) return; // 未关联上架任务的纯设备任务

        var putawayId = deviceTask.RelatedTaskId.Value;
        var putaway = await _putawayTaskRep.GetByIdAsync(putawayId);
        if (putaway == null || putaway.Status == WmsPutawayStatusEnum.Finished) return;

        // 还有库位设备任务没执行完 → 上架任务保持「上架中」
        if (await Rep.IsAnyAsync(u => u.RelatedTaskId == putawayId
                                      && u.OrderType == WmsTaskOrderTypeEnum.InboundTask
                                      && u.Status != WmsTaskStatusEnum.Done)) return;

        // 条件抢占：并发完成最后一个设备任务时，只有一次把「上架中」→「已完成」
        var affected = await _putawayTaskRep.AsUpdateable()
            .SetColumns(t => new WmsPutawayTask { Status = WmsPutawayStatusEnum.Finished, FinishTime = DateTime.Now })
            .Where(t => t.Id == putawayId && t.Status == WmsPutawayStatusEnum.Doing)
            .ExecuteCommandAsync();
        if (affected == 0) return;

        // 入库单闭环：该入库单下所有上架任务都完成，才置「已完成」
        if (await _putawayTaskRep.IsAnyAsync(u => u.InboundOrderId == putaway.InboundOrderId
                                                  && u.Id != putawayId && u.Status != WmsPutawayStatusEnum.Finished))
            return;

        await _inboundOrderRep.AsUpdateable()
            .SetColumns(o => new WmsInboundOrder
                { Status = WmsInboundOrderStatusEnum.Finished, FinishTime = DateTime.Now })
            .Where(o => o.Id == putaway.InboundOrderId)
            .ExecuteCommandAsync();

        await MarkInboundBatchDateAsync(putaway.InboundOrderId); // 上架完成 → 批次首次入库日期收口
    }

    /// <summary>
    /// 上架闭环后回写批次首次入库日期：按入库单明细（实收 > 0）逐行把对应批次的 InboundDate 置为当天。
    /// 批次读写统一走 WmsBatchService.MarkInboundDateAsync（仅空值写入，幂等，不覆盖已有首次日期）；
    /// 与 FinishPutawayOnDeviceDoneAsync 同一调用链、同一事务，单据完成与批次日期一起收口。
    /// </summary>
    private async Task MarkInboundBatchDateAsync(long inboundOrderId)
    {
        var order = await _inboundOrderRep.GetByIdAsync(inboundOrderId);
        if (order == null) return;

        var details = await _inboundDetailRep.AsQueryable()
            .Where(d => d.OrderId == inboundOrderId && d.RecvQty > 0)
            .ToListAsync();
        var today = DateTime.Today;
        foreach (var d in details)
            await _batchService.MarkInboundDateAsync(order.WarehouseId, d.SkuId, d.BatchNo, today);
    }

    /// <summary>
    /// 旧任务状态 → 统一任务状态映射：
    ///   拣货(1待拣货 2拣货中 3有异常 4短拣完成 5待出库 9已完成 0已作废) / 上架(1待下发 2上架中 9已完成 0已终止)
    ///   → 统一语义「1待处理 / 2执行中 / 4回调执行完 / 6操作失败待处理」。
    ///   取值口径以两旧枚举的数字值为准（枚举值一经发布不得修改，见 WmsEnum 头注释）。
    /// </summary>
    private static WmsTaskStatusEnum MapStatus(WmsPickStatusEnum old) => old switch
    {
        WmsPickStatusEnum.Waiting => WmsTaskStatusEnum.Waiting,
        WmsPickStatusEnum.WaitingOutbound => WmsTaskStatusEnum.Waiting, // 待出库：等硬件出库完成才转待拣货
        WmsPickStatusEnum.Picking => WmsTaskStatusEnum.Running,
        WmsPickStatusEnum.Finished => WmsTaskStatusEnum.Done,
        WmsPickStatusEnum.ShortPick => WmsTaskStatusEnum.Done, // 短拣也算作业完成，差异在订单明细已拣量
        WmsPickStatusEnum.Voided => WmsTaskStatusEnum.Failed, // 波次作废关闭的任务走 MirrorVoidPickTaskAsync 落原因
        _ => WmsTaskStatusEnum.Failed, // 有异常
    };



    #endregion 双写助手
}