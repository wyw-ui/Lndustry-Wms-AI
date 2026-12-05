namespace Wms.Application;

/// <summary>
/// 设备任务下发编排：为任务中心「下发弹框」提供预检、托盘校验、前置托盘任务创建与确认下发。
/// 【职责】只做编排与展示数据聚合；纯托盘任务、整托移库、任务状态流转均复用既有服务，不重复实现。
/// 【口径】默认入库托盘取任务明细 ContainerCode；用户可修改/选择，最终以提交值写回明细并下发。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsTaskDispatchService : IDynamicApiController, ITransient
{
    private readonly SqlSugarRepository<WmsTask> _taskRep;
    private readonly SqlSugarRepository<WmsTaskDetail> _detailRep;
    private readonly SqlSugarRepository<WmsPutawayTaskDetail> _putawayDetailRep;
    private readonly SqlSugarRepository<WmsContainer> _containerRep;
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    private readonly WmsTaskService _taskService;
    private readonly WmsLocationService _locationService;

    public WmsTaskDispatchService(
        SqlSugarRepository<WmsTask> taskRep,
        SqlSugarRepository<WmsTaskDetail> detailRep,
        SqlSugarRepository<WmsPutawayTaskDetail> putawayDetailRep,
        SqlSugarRepository<WmsContainer> containerRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        SqlSugarRepository<WmsLocation> locationRep,
        WmsTaskService taskService,
        WmsLocationService locationService)
    {
        _taskRep = taskRep;
        _detailRep = detailRep;
        _putawayDetailRep = putawayDetailRep;
        _containerRep = containerRep;
        _contentRep = contentRep;
        _locationRep = locationRep;
        _taskService = taskService;
        _locationService = locationService;
    }

    /// <summary>下发预检：① 任务/明细 → ② 出库托盘或入库目标库位托盘 → ③ 双深前位判断 → ④ 返回弹框展示数据</summary>
    [ApiDescriptionSettings(Name = "StartPreflight"), HttpGet]
    [DisplayName("设备任务下发预检")]
    public async Task<WmsTaskStartPreflightVo> StartPreflight([FromQuery] long id)
    {
        var detailTask = await _taskService.GetDetail(id);
        var vo = new WmsTaskStartPreflightVo
        {
            TaskId = detailTask.Id,
            TaskNo = detailTask.TaskNo,
            WarehouseId = detailTask.WarehouseId,
            OrderType = detailTask.OrderType,
            OptType = detailTask.OptType,
            Status = detailTask.Status,
            CanStart = detailTask.WaitForTaskId is not > 0,
            Reason = detailTask.WaitForTaskId is > 0 ? "前置托盘出库/移库任务尚未完成" : "",
            DefaultContainerCode = detailTask.Details.FirstOrDefault(d => !string.IsNullOrWhiteSpace(d.ContainerCode))
                ?.ContainerCode ?? ""
        };
        vo.Materials = detailTask.Details.Select(ToMaterialVo).ToList();

        // 目标库位为弹框通用展示项：入库取目标位，移库取移入位，出库取零点缓存库位
        var targetLocation = await FillTargetLocationAsync(detailTask, vo);
        if (detailTask.OptType == WmsTaskOptTypeEnum.Inbound)
            await FillInboundAsync(detailTask, vo, targetLocation);
        else
            await FillOutboundAsync(detailTask, vo);
        return vo;
    }

    /// <summary>确认下发：① 等待关系拦截 → ② 入库托盘强校验并回写明细 → ③ 复用 WmsTaskService.Start 状态流转</summary>
    [ApiDescriptionSettings(Name = "Start"), HttpPost]
    [DisplayName("设备任务弹框下发")]
    public async Task<bool> Start(WmsTaskStartInput input)
    {
        var task = await _taskRep.GetByIdAsync(input.Id) ?? throw Oops.Oh("任务不存在");
        if (task.WaitForTaskId is > 0)
            throw Oops.Oh("前置托盘出库/移库任务尚未完成，暂不能下发");

        return await WmsDbScope.RunAsync(_taskRep.Context, async () =>
        {
            // ① 入库：前端可默认带入明细托盘；提交值仍强校验后写回任务明细
            if (task.OptType == WmsTaskOptTypeEnum.Inbound)
            {
                var code = input.ContainerCode?.Trim() ?? "";
                if (string.IsNullOrWhiteSpace(code))
                    throw Oops.Oh("请输入或选择本次入库托盘编码");
                await ValidateContainerAsync(code, task);
                await UpdateDetailContainerCodeAsync(task.Id, code);
            }

            // ② 状态流转仍走原入口，保留并发条件更新与上架库位空位校验
            return await _taskService.Start(task.Id);
        });
    }

    /// <summary>
    /// 创建前置托盘任务：① 双深深位前位有托盘 → 整托移库；② 其它入库有托盘 → 纯托盘出库；
    /// ③ 新任务创建后立即 Start 进入执行中 → ④ 原入库任务登记等待关系。
    /// </summary>
    [ApiDescriptionSettings(Name = "ClearPalletForInbound"), HttpPost]
    [DisplayName("创建入库前置托盘任务")]
    public async Task<WmsTaskClearPalletResultVo> ClearPalletForInbound(WmsTaskStartInput input)
    {
        var task = await _taskRep.GetByIdAsync(input.Id) ?? throw Oops.Oh("任务不存在");
        if (task.OptType != WmsTaskOptTypeEnum.Inbound) throw Oops.Oh("只有入库任务需要处理前置托盘");
        if (task.TargetLocationId is not > 0) throw Oops.Oh("入库任务未指定目标库位");

        var clearResult = await CreateClearTaskAsync(task, input.MoveTargetLocationId);
        var clearTask = await FindTaskByNoAsync(clearResult.TaskNo);
        await _taskService.Start(clearTask.Id);
        await _taskService.MarkWaitForClearTaskAsync(task.Id, clearTask.Id);
        return new WmsTaskClearPalletResultVo
        {
            ClearTaskId = clearTask.Id,
            TaskNo = clearResult.TaskNo,
            Message = clearResult.Message
        };
    }

    /// <summary>通用目标库位展示：① 真实目标库位 → ② 出库零点库位 → ③ 回填编码/名称/深位信息</summary>
    private async Task<WmsLocation?> FillTargetLocationAsync(WmsTaskVo task, WmsTaskStartPreflightVo vo)
    {
        var targetId = task.TargetLocationId ?? 0;
        if (targetId is > 0)
        {
            var target = await _locationRep.GetByIdAsync(targetId);
            if (target != null)
            {
                vo.TargetLocationCode = target.Code;
                vo.TargetLocationName = target.Name;
                vo.TargetDepthNo = target.DepthNo;
                vo.IsDoubleDepth = target.DepthType == "1";
                return target;
            }
        }

        // 出库任务的目标侧是设备零点：任务头无真实库位 Id，但任务详情已按统一口径补出零点文案。
        if (task.OptType == WmsTaskOptTypeEnum.Outbound)
        {
            vo.TargetLocationCode = task.TargetLocationCode;
            vo.TargetLocationName = task.TargetLocationName;
        }

        return null;
    }

    /// <summary>入库预检：目标库位当前托盘 / 双深前位托盘 / 推荐移库目标，深位优先</summary>
    private async Task FillInboundAsync(WmsTaskVo task, WmsTaskStartPreflightVo vo, WmsLocation? target)
    {
        var targetId = task.TargetLocationId ?? 0;
        if (target == null && targetId > 0)
            target = await _locationRep.GetByIdAsync(targetId);

        // ① 目标库位已有托盘：先走纯托盘出库
        var targetPallet = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == targetId);
        if (targetPallet != null)
        {
            vo.NeedClearPallet = true;
            vo.CanStart = false;
            vo.Reason = $"目标库位【{target?.Code}】已有托盘【{targetPallet.Code}】，请先创建托盘出库任务";
            await FillPalletAsync(vo, targetPallet);
            return;
        }

        // ② 双深深位：对应浅位有托盘则必须整托移库后才能入库
        var (DoubleDepthHasPallet, code) = await _locationService.HasDoubleDepthFrontPalletAsync(target.Id);
        if (target != null && DoubleDepthHasPallet)
        {
            var front = await _locationService.GetDoubleDepthFrontAsync(target);
            var frontPallet = front == null
                ? null
                : await _containerRep.GetFirstAsync(c => c.CurrentLocationId == front.Id);
            if (front != null && frontPallet != null)
            {
                vo.NeedClearPallet = true;
                vo.NeedMovePallet = true;
                vo.CanStart = false;
                vo.Reason = $"双深深位【{target.Code}】的前位【{front.Code}】有托盘【{frontPallet.Code}】，请先整托移库";
                await FillPalletAsync(vo, frontPallet);
                vo.MoveTargets = await GetRecommendedMoveTargetsAsync(front.Id, targetId);
            }
        }

        // ③ 默认托盘信息：任务明细配置的托盘，可修改/选择
        if (!string.IsNullOrWhiteSpace(vo.DefaultContainerCode))
        {
            var defaultPallet = await _containerRep.GetFirstAsync(c => c.Code == vo.DefaultContainerCode);
            if (defaultPallet != null && vo.Pallet == null)
                await FillPalletAsync(vo, defaultPallet);
        }
    }

    /// <summary>出库预检：托盘编码优先取任务明细，明细为空时回退源库位当前托盘</summary>
    private async Task FillOutboundAsync(WmsTaskVo task, WmsTaskStartPreflightVo vo)
    {
        var code = vo.DefaultContainerCode;
        WmsContainer? pallet = null;
        if (!string.IsNullOrWhiteSpace(code))
            pallet = await _containerRep.GetFirstAsync(c => c.Code == code);
        if (pallet == null && task.SourceLocationId is > 0)
            pallet = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == task.SourceLocationId);
        if (pallet != null) await FillPalletAsync(vo, pallet);
    }

    /// <summary>托盘主数据 + 未清空装载明细一次聚合，供弹框展示</summary>
    private async Task FillPalletAsync(WmsTaskStartPreflightVo vo, WmsContainer container)
    {
        vo.Pallet = new WmsTaskPalletVo
        {
            Id = container.Id,
            Code = container.Code,
            LocationCode = container.LocationCode,
            InLocation = container.CurrentLocationId is > 0 || !string.IsNullOrWhiteSpace(container.LocationCode),
            Status = container.Status,
            ContainerType = container.ContainerType,
            CurrentUnitQty = container.CurrentUnitQty,
            MaxUnitQty = container.MaxUnitQty
        };
        vo.PalletMaterials = await LoadPalletMaterialsAsync(container.Id);
    }

    /// <summary>托盘物料：只取未清空行；锁定量单独展示，可用量按 Quantity - LockedQuantity</summary>
    private async Task<List<WmsTaskMaterialVo>> LoadPalletMaterialsAsync(long containerId)
    {
        var rows = await _contentRep.AsQueryable()
            .Includes(c => c.Sku).Includes(c => c.Batch)
            .Where(c => c.ContainerId == containerId && c.Status != WmsContainerContentStatusEnum.Cleared)
            .OrderBy(c => c.SkuId, OrderByType.Asc)
            .OrderBy(c => c.BatchId, OrderByType.Asc)
            .ToListAsync();
        return rows.Select(c => new WmsTaskMaterialVo
        {
            SkuId = c.SkuId,
            SkuCode = c.Sku?.Code ?? "",
            SkuName = c.Sku?.Name ?? "",
            SpecDesc = c.Sku?.Spec ?? "",
            BatchNo = c.Batch?.BatchNo ?? "",
            Qty = c.Quantity,
            LockedQty = c.LockedQuantity,
            AvailableQty = c.Quantity - c.LockedQuantity
        }).ToList();
    }

    /// <summary>任务明细转弹框物料行</summary>
    private static WmsTaskMaterialVo ToMaterialVo(WmsTaskDetailVo d) => new()
    {
        SkuId = d.SkuId,
        SkuCode = d.SkuCode,
        SkuName = d.SkuName,
        SpecDesc = d.SpecDesc ?? "",
        BatchNo = d.BatchNo,
        Qty = d.Quantity,
        LockedQty = 0,
        AvailableQty = d.Quantity
    };

    /// <summary>手动托盘强校验：存在 / 仓库 / 托盘类型 / 空闲状态 / 未占用（或就是当前目标位托盘）</summary>
    private async Task ValidateContainerAsync(string code, WmsTask task)
    {
        var container = await _containerRep.GetFirstAsync(c => c.Code == code)
                        ?? throw Oops.Oh($"托盘【{code}】不存在");
        if (container.WarehouseId.HasValue && container.WarehouseId != task.WarehouseId)
            throw Oops.Oh($"托盘【{code}】不属于当前仓库");
        if (container.ContainerType != WmsContainerTypeEnum.Pallet)
            throw Oops.Oh($"【{code}】不是托盘，不能用于上架");
        if (container.Status != WmsContainerStatusEnum.Idle)
            throw Oops.Oh($"托盘【{code}】不是空闲状态，不能用于上架");
        var isTargetPallet = task.TargetLocationId is > 0 && container.CurrentLocationId == task.TargetLocationId;
        if (!isTargetPallet &&
            (container.CurrentLocationId is > 0 || !string.IsNullOrWhiteSpace(container.LocationCode)))
            throw Oops.Oh($"托盘【{code}】已在库位【{container.LocationCode}】，不能重复入库");
    }

    /// <summary>把最终托盘编码写回统一任务明细 + 来源上架明细，保证下发、设备协议、完成结算使用同一口径</summary>
    private async Task UpdateDetailContainerCodeAsync(long taskId, string containerCode)
    {
        // ① 统一任务明细：完成结算 FindTaskContainerAsync 的主口径
        await _detailRep.AsUpdateable()
            .SetColumns(d => new WmsTaskDetail { ContainerCode = containerCode })
            .Where(d => d.TaskId == taskId)
            .ExecuteCommandAsync();

        // ② 来源上架明细：按 OrderDetailId 反写，便于旧表展示与结算兜底反查
        var sourceIds = await _detailRep.AsQueryable()
            .Where(d => d.TaskId == taskId && d.OrderDetailId > 0)
            .Select(d => d.OrderDetailId)
            .ToListAsync();
        if (sourceIds.Count == 0) return;
        await _putawayDetailRep.AsUpdateable()
            .SetColumns(d => new WmsPutawayTaskDetail { ContainerCode = containerCode })
            .Where(d => sourceIds.Contains(d.Id))
            .ExecuteCommandAsync();
    }

    /// <summary>移库目标推荐：复用 GetMoveTargets 的整托过滤口径，排除当前任务库位，避免清出的托盘又被移回</summary>
    private async Task<List<WmsTaskMoveTargetVo>> GetRecommendedMoveTargetsAsync(long sourceLocationId,
        long excludeLocationId = 0)
    {
        var targets =
            await _locationService.GetMoveTargets(new LocationMoveTargetInput { LocationId = sourceLocationId });
        return targets
            .Where(t => t.Id != excludeLocationId)
            .Select(t => new WmsTaskMoveTargetVo
            {
                LocationId = t.Id,
                Code = t.Code,
                Name = t.Name,
                DepthNo = t.DepthNo
            }).ToList();
    }

    /// <summary>按场景创建前置任务：双深前位整托移库优先；其它目标库位托盘走纯托盘出库</summary>
    private async Task<WmsLocationOpResultVo> CreateClearTaskAsync(WmsTask task, long? moveTargetId)
    {
        var targetId = task.TargetLocationId!.Value;
        var target = await _locationRep.GetByIdAsync(targetId) ?? throw Oops.Oh("入库目标库位不存在");
        var (DoubleDepthHasPallet, code) = await _locationService.HasDoubleDepthFrontPalletAsync(targetId);
        if (DoubleDepthHasPallet)
        {
            var front = await _locationService.GetDoubleDepthFrontAsync(target);
            if (front != null)
            {
                if (moveTargetId == targetId) throw Oops.Oh("移库目标不能是当前入库库位，否则前位托盘仍会挡住入库");
                var toId = moveTargetId ??
                           (await GetRecommendedMoveTargetsAsync(front.Id, targetId)).FirstOrDefault()?.LocationId ?? 0;
                if (toId <= 0) throw Oops.Oh("没有可用的无托盘库位用于移出前位托盘");
                return await _locationService.Move(new LocationMoveInput
                {
                    LocationId = front.Id,
                    TargetLocationId = toId,
                    Remark = $"入库前置清库位移库（原任务 {task.TaskNo}）"
                });
            }
        }

        var pallet = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == targetId)
                     ?? throw Oops.Oh("目标库位没有需要出库的托盘");
        return await _locationService.DeviceInOut(new LocationDeviceInOutInput
        {
            LocationId = targetId,
            Direction = "Out",
            ContainerCode = pallet.Code
        });
    }

    /// <summary>按任务号找任务：部分托盘任务结果不带 TaskId，统一按任务号回查</summary>
    private async Task<WmsTask> FindTaskByNoAsync(string taskNo) =>
        await _taskRep.GetFirstAsync(t => t.TaskNo == taskNo)
        ?? throw Oops.Oh($"前置任务【{taskNo}】创建失败");
}