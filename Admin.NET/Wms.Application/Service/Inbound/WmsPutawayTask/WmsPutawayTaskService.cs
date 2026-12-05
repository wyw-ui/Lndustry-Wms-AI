namespace Wms.Application;

/// <summary>
/// 上架任务服务（原型：入库管理 → 上架任务）
///
/// 【单据流转】
///   待下发 ──上架(策略分配库位 + 生成库位设备任务)──▶ 上架中
///        ──任务中心下发并执行完全部设备任务──▶ 已完成（入库单闭环）
///   点「上架」即按策略把数量分配到库位、拆分明细并生成「待处理」设备任务；任务保持「上架中」，
///   等设备任务执行完成由 WmsTaskService 回写「已完成」，不再有单独的「上架确认」步骤。
///
/// 【策略分配】库位分布算法在 WmsPutawayAllocationService：
///   先按承载快照剔除「连 1 件都放不下」的库位，再按「物料规格重量 × 数量」沿策略排序从前往后选库位，
///   先装满当前库位，装不下才把剩余件数分布到后续库位（未配上限的空位正常参与推荐）；
///   弹框预览一次算完「库位分布 + 每行推荐库位」，可切换策略重新推荐或手动改库位/数量，
///   确认时由本服务拆分明细并下发设备任务。
///
/// 【原型备注「上架任务前方排队 5 个则可撤销」的落地】
///   撤销时检查当前仓库「待下发 + 上架中」的任务数，超过 WmsConst.PutawayQueueLimit 就不允许撤销，
///   避免任务积压被随意打乱导致现场作业混乱。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsPutawayTaskService : WmsCrudService<WmsPutawayTask, WmsPutawayTaskPageInput, WmsPutawayTaskPageVo>
{
    private readonly SqlSugarRepository<WmsPutawayTaskDetail> _detailRep;
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    private readonly WmsPutawayAllocationService _allocation;
    private readonly WmsTaskService _taskCenter;

    public WmsPutawayTaskService(SqlSugarRepository<WmsPutawayTask> rep,
        SqlSugarRepository<WmsPutawayTaskDetail> detailRep,
        SqlSugarRepository<WmsLocation> locationRep,
        WmsPutawayAllocationService allocation,
        WmsTaskService taskCenter) : base(rep)
    {
        _detailRep = detailRep;
        _locationRep = locationRep;
        _allocation = allocation;
        _taskCenter = taskCenter;
    }

    /// <summary>
    /// 分页：额外加载仓库导航（列表「仓库」列用 warehouse.name 展示，不冗余 WarehouseName 字段）。
    /// 基类 GetPage 不带导航，只用前端本地仓库列表兜底，下拉接口异常时该列就会空白，故在此补齐。
    /// </summary>
    public override async Task<SqlSugarPagedList<WmsPutawayTaskPageVo>> GetPage([FromQuery] WmsPutawayTaskPageInput input)
    {
        return (await ApplyFilter(Rep.AsQueryable().Includes(u => u.Warehouse), input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsPutawayTask, WmsPutawayTaskPageVo>();
    }

    /// <summary>查询条件：单号 / 入库单号 / 状态 / 仓库</summary>
    protected override ISugarQueryable<WmsPutawayTask> ApplyFilter(ISugarQueryable<WmsPutawayTask> query, WmsPutawayTaskPageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.OrderNo.Contains(input.Keyword) || u.InboundOrderNo.Contains(input.Keyword))
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>
    /// 详情：加载上架明细（物料 + 已分配的目标库位 + 该库位的上架数量）。
    /// 【改造口径】不再隐式做策略推荐：库位分配统一在「上架策略」弹框里切换/预览/确认并落库，详情只读展示落库结果。
    /// </summary>
    public override async Task<WmsPutawayTaskPageVo> GetDetail([FromQuery] long id)
    {
        var task = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("上架任务不存在");
        task.Details = await _detailRep.AsQueryable().Where(d => d.TaskId == id)
            .Includes(d => d.Sku).ToListAsync();
        var vo = task.Adapt<WmsPutawayTaskPageVo>();
        var statusMap = await _taskCenter.GetPutawayDeviceTaskStatusesAsync(id);
        foreach (var detail in vo.Details)
            detail.DeviceTaskStatus = statusMap.TryGetValue(detail.Id, out var status) ? status : null;
        return vo;
    }

    /// <summary>
    /// 【上架策略预览】弹框数据源（只读，不落库）：任务明细（物料/规格/数量/批次/源库位）+
    ///   命中策略信息 + 按策略与容器承载算出的「库位分布」。
    /// 前端切换策略带 strategyCode 重新调用即可看到推荐库位变化；确认时把最终分布随 issue 提交，
    /// 后端二次校验后按分布拆分明细，保证「预览看到的」=「实际分配的」。
    /// 【为什么统一到一次计划】原实现循环内逐行调推荐，N 行明细 ≈ 3N 条 SQL；
    ///   现在由 WmsPutawayAllocationService.BuildPlanAsync 一次加载统一上下文并注入承载快照，
    ///   逐行只做纯内存策略排序，同时产出「库位分布 + 推荐库位 + 命中策略」，消除逐行 N+1 与两次上下文。
    /// </summary>
    /// <param name="id">上架任务Id</param>
    /// <param name="strategyCode">上架策略编码（留空 = 该仓库优先级最高的上架策略）</param>
    /// <param name="topN">候选库位数（弹框备选，默认 3）</param>
    /// <param name="onlyNoPallet">开关：只查询无托盘库位并据此推荐（默认 false，保持原口径）</param>
    [ApiDescriptionSettings(Name = "PreviewIssue"), HttpGet]
    [DisplayName("上架任务下发预览")]
    public async Task<WmsPutawayIssuePreviewVo> PreviewIssue(
        [FromQuery] long id, [FromQuery] string? strategyCode = null,
        [FromQuery] int topN = 3, [FromQuery] bool onlyNoPallet = false)
    {
        // ① 入参校验
        ValidatePreviewInput(id, topN);

        // ② 加载任务 + 明细 + 库位编码（各一次查询，明细带物料档案）
        var putTask = await LoadPreviewTaskAsync(id);
        // 加载上架明细
        var details = await LoadPreviewDetailsAsync(id);
        //批量取源库位
        var locationMap = await LoadPreviewLocationsAsync(details);

        // ③ 一次算出上架计划：库位分布 + 每行推荐库位 + 命中策略信息，共用同一份快照。
        //    预览容错：暂无库位或装不下时仍返回已算出的分布，弹框可继续切换策略。
        var previewPlan = await _allocation.BuildPlanAsync(
            putTask.WarehouseId, strategyCode, ToAllocationItems(details),
            candidateTopN: topN, allowEmpty: true, onlyNoPallet: onlyNoPallet);

        // ④ 逐行组装预览行
        var rows = BuildPreviewRows(details, locationMap, previewPlan);

        // ⑤ 组装返回体
        return BuildPreviewVo(putTask, previewPlan, rows);
    }

    #region 预览组装（一步一方法，按序编号）

    /// <summary>① 入参校验：任务Id 为正、推荐库位条数为正</summary>
    private static void ValidatePreviewInput(long id, int topN)
    {
        if (id <= 0) throw Oops.Oh("上架任务Id不能为空");
        if (topN <= 0) throw Oops.Oh("推荐库位条数必须大于 0");
    }

    /// <summary>② 加载任务并校验状态：只有「待下发」可以预览下发内容</summary>
    private async Task<WmsPutawayTask> LoadPreviewTaskAsync(long id)
    {
        var task = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("上架任务不存在");
        if (task.Status != WmsPutawayStatusEnum.Waiting)
            throw Oops.Oh("只有待下发的上架任务可以预览下发内容");
        return task;
    }

    /// <summary>② 加载上架明细（带物料档案，供展示字段与分配需求复用）</summary>
    private async Task<List<WmsPutawayTaskDetail>> LoadPreviewDetailsAsync(long id)
        => await _detailRep.AsQueryable().Where(d => d.TaskId == id).Includes(d => d.Sku).ToListAsync();

    /// <summary>② 批量取源库位 / 已指定目标库位的编码，避免逐行查库</summary>
    private async Task<Dictionary<long, WmsLocation>> LoadPreviewLocationsAsync(List<WmsPutawayTaskDetail> details)
    {
        var ids = details.Select(d => d.FromLocationId)
            .Concat(details.Where(d => d.ToLocationId != null)
                .Select(d => d.ToLocationId!.Value))
            .Where(i => i > 0)
            .Distinct()
            .ToList();
        return ids.Count == 0
            ? new Dictionary<long, WmsLocation>()
            : (await _locationRep.AsQueryable().Where(l => ids.Contains(l.Id)).ToListAsync()).ToDictionary(l => l.Id);
    }

    /// <summary>④ 逐行组装预览行：推荐库位 + 库位分布 + 物料/库位展示字段</summary>
    private static List<WmsPutawayIssuePreviewRowVo> BuildPreviewRows(
        List<WmsPutawayTaskDetail> details,
        Dictionary<long, WmsLocation> locationMap,
        WmsPutawayPlanResult previewPlan)
    {
        var rows = new List<WmsPutawayIssuePreviewRowVo>();
        foreach (var d in details)
        {
            // 推荐项已在计划层由 WmsPutawayRecommendBuilder 组装好（含空位/承载/距离信息）
            var candidates = previewPlan.CandidatesByDetail.GetValueOrDefault(d.Id) ?? new();
            var plan = previewPlan.Allocations.GetValueOrDefault(d.Id) ?? new();
            var first = plan.FirstOrDefault();

            rows.Add(new WmsPutawayIssuePreviewRowVo
            {
                DetailId = d.Id,
                SkuId = d.SkuId,
                SkuCode = d.Sku?.Code ?? "",
                SkuName = d.Sku?.Name ?? "",
                Spec = d.Sku?.Spec ?? "",
                Unit = d.Sku?.Unit ?? "",
                BatchNo = d.BatchNo,
                ContainerCode = d.ContainerCode,
                Qty = d.Qty,
                UnitWeight = d.Sku?.Weight ?? 0,
                TotalWeight = d.Qty * (d.Sku?.Weight ?? 0),
                FromLocationId = d.FromLocationId,
                FromLocationCode = locationMap.TryGetValue(d.FromLocationId, out var from) ? from.Code : "",
                // 已分配保留原值；未分配展示策略分布的第一个库位（仅预览，确认分配时才落库）
                ToLocationId = d.ToLocationId ?? first?.LocationId,
                ToLocationCode = !string.IsNullOrEmpty(d.ToLocationCode)
                    ? d.ToLocationCode
                    : (first?.LocationCode ?? ""),
                Candidates = candidates,
                Allocations = plan
            });
        }
        return rows;
    }

    /// <summary>⑤ 组装预览返回体：单据信息 + 命中策略 + 各行预览数据</summary>
    private static WmsPutawayIssuePreviewVo BuildPreviewVo(
        WmsPutawayTask task, WmsPutawayPlanResult previewPlan, List<WmsPutawayIssuePreviewRowVo> rows) => new()
    {
        TaskId = task.Id,
        OrderNo = task.OrderNo,
        InboundOrderNo = task.InboundOrderNo,
        WarehouseId = task.WarehouseId,
        StrategyCode = previewPlan.FirstRecommend?.StrategyCode ?? "",
        StrategyName = previewPlan.FirstRecommend?.StrategyName ?? "",
        AllocationRule = previewPlan.FirstRecommend?.AllocationRule
            ?? WmsAllocationRule.DefaultOf(WmsStrategyTypeEnum.Inbound),
        Details = rows
    };

    #endregion 预览组装

    /// <summary>
    /// 【上架】待下发 → 上架中：按策略分配库位、拆分明细，并立即按目标库位创建待执行设备任务。
    ///
    /// 【一步下发】弹框确认的库位分布（后端二次校验仓库归属/数量守恒/承重）或策略默认推荐结果，
    ///   直接落成「一行一个库位 + 一份数量」的上架明细（同时写 ToLocationId/Code），
    ///   再按库位分组生成 wms_task「待处理」设备任务，交任务中心下发、设备执行。
    /// 【状态】本服务只下发不结案：上架任务保持「上架中」；设备任务全部完成（Finish → 回调执行完）
    ///   由 WmsTaskService 回写「已完成」并闭环入库单，不再需要「上架确认」。
    /// 【幂等】只处理「目标库位编码为空」的明细，重复点「上架」由状态条件更新拦截；
    ///   状态流转、明细拆分、设备任务生成放同一事务，失败不留半成品。
    /// </summary>
    [ApiDescriptionSettings(Name = "Issue"), HttpPost]
    [DisplayName("上架（分配库位并创建设备任务）")]
    public async Task<bool> Issue(WmsPutawayIssueInput input)
        => await IssueCoreAsync(input);

    /// <summary>
    /// 自动下发入口（备用）：复用人工上架的同一核心逻辑，保证库位分配/明细拆分/设备任务生成一致。
    /// 【NonAction】不作为 API 暴露；strategyCode 为空时走仓库默认上架策略。
    /// </summary>
    [NonAction]
    public async Task<bool> IssueAutoAsync(long taskId, string? strategyCode = null)
        => await IssueCoreAsync(new WmsPutawayIssueInput { Id = taskId, StrategyCode = strategyCode ?? "" });

    /// <summary>上架核心：① 加载任务/明细 → ② 分配库位 → ③ 事务内抢占拆分并建设备任务</summary>
    [NonAction]
    private async Task<bool> IssueCoreAsync(WmsPutawayIssueInput input)
    {
        var task = await LoadIssueTaskAsync(input.Id);
        var pending = await LoadPendingDetailsAsync(input.Id);
        var items = ToAllocationItems(pending);
        var allocations = await ResolveAllocationsAsync(task, input, items);

        await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            ApplyOperator(task, input);
            await ClaimTaskForIssueAsync(task, input.Id);
            var split = await SplitAndPersistDetailsAsync(pending, allocations);
            await SyncAndCreateDeviceTasksAsync(task, split, input.OnlyNoPallet);
        });
        return true;
    }

    /// <summary>② 加载待分配明细：目标库位编码为空的行，带物料导航供设备任务写规格</summary>
    private async Task<List<WmsPutawayTaskDetail>> LoadPendingDetailsAsync(long id)
    {
        var pending = await _detailRep.AsQueryable()
            .Where(d => d.TaskId == id && d.ToLocationCode == "")
            .Includes(d => d.Sku)
            .ToListAsync();
        if (pending.Count == 0) throw Oops.Oh("该任务没有待分配库位的上架明细");
        return pending;
    }

    /// <summary>① 加载上架任务并校验为待下发状态</summary>
    private async Task<WmsPutawayTask> LoadIssueTaskAsync(long id)
    {
        var task = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("上架任务不存在");
        if (task.Status != WmsPutawayStatusEnum.Waiting)
            throw Oops.Oh("只有待下发的上架任务可以上架");
        return task;
    }

    /// <summary>③ 按手动/策略解析库位分配（传入已加载的分配需求）</summary>
    private async Task<Dictionary<long, List<WmsPutawayAllocationVo>>> ResolveAllocationsAsync(
        WmsPutawayTask task, WmsPutawayIssueInput input, List<WmsPutawayAllocationItem> items)
    {
        // 手动选位优先，否则按策略计算（只读）
        var strategyCode = string.IsNullOrWhiteSpace(input.StrategyCode) ? null : input.StrategyCode;
        return input.Allocations.Count > 0
            ? await _allocation.ValidateManualAsync(
                task.WarehouseId, items, input.Allocations, input.OnlyNoPallet)
            : await _allocation.CalculateAsync(
                task.WarehouseId, strategyCode, items, onlyNoPallet: input.OnlyNoPallet);
    }

    /// <summary>③-1 执行人覆盖：前端传入则以它覆盖，未传沿用原值（同步内存供设备任务带出）</summary>
    private static void ApplyOperator(WmsPutawayTask task, WmsPutawayIssueInput input)
    {
        if (input.OperatorUserId is not > 0) return;
        task.OperatorUserId = input.OperatorUserId;
        task.OperatorUserName = input.OperatorUserName ?? "";
    }

    /// <summary>③-2 条件抢占：待下发 → 上架中，连同执行人落库；并发重复点在此被拦</summary>
    private async Task ClaimTaskForIssueAsync(WmsPutawayTask task, long id)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsPutawayTask
            {
                Status = WmsPutawayStatusEnum.Doing,
                OperatorUserId = task.OperatorUserId,
                OperatorUserName = task.OperatorUserName
            })
            .Where(u => u.Id == id && u.Status == WmsPutawayStatusEnum.Waiting)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("只有待下发的上架任务可以上架");
        // 同步内存状态：SyncPutawayTaskAsync 按它判定执行中/已撤销，仍 Waiting 会错置镜像为失败
        task.Status = WmsPutawayStatusEnum.Doing;
    }

    /// <summary>④-3 按库位分布拆分明细：原行复用首段、其余段新增行，落库并返回全部拆分行</summary>
    private async Task<List<WmsPutawayTaskDetail>> SplitAndPersistDetailsAsync(List<WmsPutawayTaskDetail> pending,
        Dictionary<long, List<WmsPutawayAllocationVo>> allocations)
    {
        var (updated, inserted) = SplitDetails(pending, allocations);
        await _detailRep.Context.Updateable(updated).ExecuteCommandAsync();
        if (inserted.Count > 0)
        {
            await _detailRep.Context.Insertable(inserted).ExecuteCommandAsync();
            // 设备任务明细以「上架明细Id」为对账键，雪花 Id 必须先回填
            if (inserted.Any(d => d.Id <= 0)) throw Oops.Oh("上架明细主键生成失败，请重试");
        }
        return updated.Concat(inserted).ToList();
    }

    /// <summary>③-3 纯内存拆分：原行复用第一段，其余段新增行（一行一个库位，数量=分配量）</summary>
    private static (List<WmsPutawayTaskDetail> Updated, List<WmsPutawayTaskDetail> Inserted) SplitDetails(
        List<WmsPutawayTaskDetail> pending, Dictionary<long, List<WmsPutawayAllocationVo>> allocations)
    {
        var updated = new List<WmsPutawayTaskDetail>();
        var inserted = new List<WmsPutawayTaskDetail>();
        foreach (var d in pending)
        {
            var plan = allocations.GetValueOrDefault(d.Id);
            if (plan == null || plan.Count == 0)
                throw Oops.Oh("存在没有库位分配结果的上架明细，请调整上架策略或手动选择库位");

            d.Qty = plan[0].Qty;
            d.ToLocationId = plan[0].LocationId;
            d.ToLocationCode = plan[0].LocationCode;
            // 用户指定托盘优先；未指定时沿用原明细（质检/看板链路已有托盘）
            d.ContainerCode = string.IsNullOrWhiteSpace(plan[0].ContainerCode)
                ? d.ContainerCode
                : plan[0].ContainerCode.Trim();
            d.Remark = $"库位分配 → {plan[0].LocationCode}";
            updated.Add(d);

            foreach (var r in plan.Skip(1))
                inserted.Add(new WmsPutawayTaskDetail
                {
                    TaskId = d.TaskId,
                    SkuId = d.SkuId,
                    Sku = d.Sku,
                    BatchNo = d.BatchNo,
                    ContainerCode = string.IsNullOrWhiteSpace(r.ContainerCode)
                        ? d.ContainerCode
                        : r.ContainerCode.Trim(),
                    Qty = r.Qty,
                    FromLocationId = d.FromLocationId,
                    ToLocationId = r.LocationId,
                    ToLocationCode = r.LocationCode,
                    Remark = $"库位分配 → {r.LocationCode}"
                });
        }
        return (updated, inserted);
    }

    /// <summary>④ 镜像同步（须在建设备任务前）+ 按库位生成待处理设备任务</summary>
    private async Task SyncAndCreateDeviceTasksAsync(
        WmsPutawayTask task, List<WmsPutawayTaskDetail> split, bool onlyNoPallet)
    {
        // 兼容旧链路：补目标库位坐标、置「执行中」（不结案）；须在新建设备任务前，
        // 否则状态回写会把刚生成的「待处理」设备任务一起改成执行中
        await _taskCenter.SyncPutawayAllocatedAsync(task, split);
        await _taskCenter.SyncPutawayTaskAsync(task);
        // 按目标库位生成「待处理」设备任务（一库位一张，实际量 0，等设备执行）；无托盘模式不建容器
        await _taskCenter.CreatePutawayDeviceTaskAsync(task, split, onlyNoPallet);
    }

    /// <summary>
    /// 撤销任务：仅「待下发 / 上架中」可撤销；且当前仓库排队任务数超过上限时禁止撤销
    /// </summary>
    [ApiDescriptionSettings(Name = "Cancel"), HttpPost]
    [DisplayName("撤销上架任务")]
    public async Task<bool> Cancel(CancelInput input)
    {
        var task = await Rep.GetByIdAsync(input.Id) ?? throw Oops.Oh("上架任务不存在");
        if (task.Status is not (WmsPutawayStatusEnum.Waiting or WmsPutawayStatusEnum.Doing))
            throw Oops.Oh("当前状态不允许撤销");

        // 在途护栏：设备任务已下发/已完成时货已在途或已落位，撤销会让账实脱钩，必须拦下
        await _taskCenter.EnsurePutawayNotExecutingAsync(task.Id);

        // 原型规则：前方排队超过 5 个不允许撤销
        var queued = await Rep.AsQueryable()
            .Where(u => u.WarehouseId == task.WarehouseId
                && (u.Status == WmsPutawayStatusEnum.Waiting || u.Status == WmsPutawayStatusEnum.Doing))
            .CountAsync();
        if (queued > WmsConst.PutawayQueueLimit)
            throw Oops.Oh($"当前有 {queued} 个上架任务排队中（上限 {WmsConst.PutawayQueueLimit}），不允许撤销");

        await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            // ① 条件更新（带原状态白名单）：并发下若 Issue 已把任务推进到 Doing/完成，后到者受影响 0 行直接回滚，
            //    杜绝把已进入执行/完成的任务反向改成已终止
            var affected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsPutawayTask { Status = WmsPutawayStatusEnum.Terminated, CancelReason = input.Reason })
                .Where(u => u.Id == task.Id
                    && (u.Status == WmsPutawayStatusEnum.Waiting || u.Status == WmsPutawayStatusEnum.Doing))
                .ExecuteCommandAsync();
            if (affected == 0) throw Oops.Oh("任务状态已变化，请刷新重试");

            // ② 双写同步：统一任务中心镜像行置「操作失败待处理」并记录原因，不留僵尸待处理任务
            task.Status = WmsPutawayStatusEnum.Terminated;
            task.CancelReason = input.Reason;
            await _taskCenter.SyncPutawayTaskAsync(task);
        });
        return true;
    }

    #region 内部实现

    /// <summary>
    /// 把上架明细转换成分配需求（一行 = 一个「物料规格 + 数量」）。
    /// 分配算法已抽到 WmsPutawayAllocationService，本服务只负责单据流转与明细拆分。
    /// </summary>
    private static List<WmsPutawayAllocationItem> ToAllocationItems(List<WmsPutawayTaskDetail> details) =>
        details.Select(d => new WmsPutawayAllocationItem
        {
            DetailId = d.Id,
            SkuId = d.SkuId,
            SkuName = d.Sku?.Name ?? $"Id={d.SkuId}",
            Spec = d.Sku?.Spec ?? "",
            Qty = d.Qty
        }).ToList();

    #endregion 内部实现
}
