namespace Wms.Application;

/// <summary>
/// 盘点服务（原型：库存管理 → 盘点管理）
///
/// 【单据流转】
///   新增盘点(待盘点) ──开始盘点──▶ 盘点中 ──录入实盘数──▶ 待差异处理 ──差异入账──▶ 已完成
///   任意未结束状态 ──完成──▶ 已完成（已录入的实盘行照常入账并同步托盘装载明细，未录入的行保持不动；
///   一行实盘都没录时直接结束，不调整库存）
///
/// 【盘点范围】全仓 / 指定库区 / 指定库位（多选），再叠加物料规格过滤；
/// 新增时按范围把当前库存快照成盘点明细，保证「账面数」是盘点开始那一刻的准确值，
/// 后续收发货不影响本次盘点基准。单据头不再存 location_id，范围由明细的库位集合承载。
/// 【托盘规则】只有「有托盘」的库位才盘点（0 库存空托盘也可建单）；无托盘库位不参与盘点
///   （不查装载明细、不建明细，全选无托盘时直接提示先入库托盘），有托盘但无装载行的库位补
///   「空托盘」占位明细（SkuId=0），不参与录实盘与进度统计。
/// 【实盘录入】一张盘点单可包含多个托盘（库位），一个托盘可放多种物料：录入时按库位分组，
///   可直接改已有物料的实盘数，也可用「添加物料」在该托盘上新增物料行（盘盈，账面取托盘当前装载量）。
///
/// 【看板快捷盘点】BoardCheck 一次调用完成建单→录实盘→差异入账，入账逻辑复用 Finish，
/// 与盘点管理页完全同源。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsCheckOrderService : WmsCrudService<WmsCheckOrder, WmsCheckOrderPageInput, WmsCheckOrderPageVo>
{
    private readonly SqlSugarRepository<WmsCheckOrderDetail> _detailRep;
    private readonly SqlSugarRepository<WmsInventory> _invRep;
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    // 盘点差异入账后同步托盘装载明细（wms_container_content：新增/改数/置已清空）
    private readonly SqlSugarRepository<WmsContainer> _containerRep;
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    private readonly SqlSugarRepository<WmsBatch> _batchRep;
    private readonly WmsStockService _stock;
    private readonly WmsEncodingRuleService _encodingRuleService;

    public WmsCheckOrderService(SqlSugarRepository<WmsCheckOrder> rep,
        SqlSugarRepository<WmsCheckOrderDetail> detailRep,
        SqlSugarRepository<WmsInventory> invRep,
        SqlSugarRepository<WmsLocation> locationRep,
        SqlSugarRepository<WmsContainer> containerRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        SqlSugarRepository<WmsBatch> batchRep,
        WmsStockService stock,
        WmsEncodingRuleService encodingRuleService) : base(rep)
    {
        _detailRep = detailRep;
        _invRep = invRep;
        _locationRep = locationRep;
        _containerRep = containerRep;
        _contentRep = contentRep;
        _batchRep = batchRep;
        _stock = stock;
        _encodingRuleService = encodingRuleService;
    }

    /// <summary>查询条件：单号 / 名称 / 状态 / 仓库 / 盘点范围</summary>
    protected override ISugarQueryable<WmsCheckOrder> ApplyFilter(ISugarQueryable<WmsCheckOrder> query, WmsCheckOrderPageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.OrderNo.Contains(input.Keyword) || u.Name.Contains(input.Keyword))
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.Scope != null, u => u.Scope == input.Scope)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>详情：额外加载盘点明细</summary>
    public override async Task<WmsCheckOrderPageVo> GetDetail([FromQuery] long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("盘点单不存在");
        order.Details = await _detailRep.AsQueryable().Where(d => d.CheckOrderId == id).Includes(d => d.Sku).ToListAsync();
        return order.Adapt<WmsCheckOrderPageVo>();
    }

    /// <summary>
    /// 新增盘点单：按「盘点范围 + 物料规格」把当前库存快照成盘点明细（账面数 = 快照值）。
    /// 流程拆成四步小方法：范围解析 → 互斥校验 → 装载行快照 → 建单落明细，便于复用与单测。
    /// 【并行互斥】同仓库存在「待盘点/盘点中/待差异处理」且范围与本次重叠的盘点单时拒绝新建——
    /// 两张重叠的盘点单并行入账，会把彼此的差异互相覆盖（后入账的把先入账的当「期间变动」整单作废）。
    /// </summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增盘点单")]
    public async Task<long> Add(WmsCheckOrderAddInput input)
    {
        // ① 范围 → 目标库位集合（全仓=仓库下全部库位 / 库区=库区下库位 / 库位=手工多选，含仓库归属校验）
        var locIds = await ResolveScopeLocationIdsAsync(input);
        // 盘点以托盘为单位：无托盘库位没有可盘点对象，不查询、不建明细，也不占用并行互斥范围
        var scopeLocIds = await FilterPalletLocationIdsAsync(locIds);
        if (scopeLocIds.Count == 0)
            throw Oops.Oh(input.Scope == WmsCheckScopeEnum.Location
                ? "选中库位均无托盘，请先入库托盘后再盘点"
                : "所选范围内没有有托盘的库位，请先入库托盘后再盘点");
        locIds = scopeLocIds;
        // ② 并行盘点互斥（按目标库位集合求交集判断重叠）
        await EnsureNoConflictAsync(input.WarehouseId, input.Scope, locIds);
        // ③ 按「库位范围 + 物料规格」快照当前装载行（新库存模型：库位级账面 = 托盘装载明细）
        var contents = await LoadScopeContentsAsync(locIds, input.SkuIds);
        // ④ 建单 + 落明细：不校验「范围内必须有库存」——
        //    有托盘的库位即使 0 库存也允许建单；有托盘但无装载行的库位补「空托盘」占位明细，只展示不参与盘点
        var order = await CreateOrderAsync(input, contents.Count);
        var details = BuildDetails(order.Id, contents);
        details.AddRange(await BuildLocationRowsAsync(order.Id, locIds, contents));
        if (details.Count > 0)
            await _detailRep.Context.Insertable(details).ExecuteCommandAsync();
        return order.Id;
    }

    /// <summary>基类「裸实体新增」不适用：盘点单必须按范围+规格生成明细，禁用旧 /add 入口</summary>
    [NonAction]
    public override Task<long> Add(WmsCheckOrder entity) =>
        throw Oops.Oh("请使用新增盘点单接口（按盘点范围 + 物料规格生成明细）");

    /// <summary>
    /// 库位看板快捷盘点：一次调用完成「建单 → 开始 → 录实盘 → 差异入账」，生成一张已完成的盘点单据。
    /// 看板提交该库位本次盘点的全部物料行（账面一致的行实盘=账面，盘盈行账面=0），
    /// 库存与托盘装载明细的调整完全复用 <see cref="Finish"/> 的差异入账逻辑，与盘点管理页口径一致。
    /// </summary>
    [ApiDescriptionSettings(Name = "BoardCheck"), HttpPost]
    [DisplayName("库位看板盘点")]
    public async Task<WmsCheckOrderVo> BoardCheck(CheckOrderBoardInput input)
    {
        if (input.LocationId <= 0) throw Oops.Oh("请选择库位");
        if (input.Rows == null || input.Rows.Count == 0) throw Oops.Oh("请录入盘点数量");
        if (input.Rows.Any(r => r.SkuId <= 0)) throw Oops.Oh("盘点行缺少物料");
        if (input.Rows.Any(r => r.RealQty < 0)) throw Oops.Oh("实盘数量不能为负数");

        var loc = await _locationRep.GetByIdAsync(input.LocationId) ?? throw Oops.Oh("库位不存在");
        var locIds = new List<long> { loc.Id };
        var skuIds = input.Rows.Select(r => r.SkuId).Distinct().ToList();

        // ① 互斥校验 + 建单（范围 = 该库位，规格 = 本次提交的物料），与手动新建同一套规则
        await EnsureNoConflictAsync(loc.WarehouseId, WmsCheckScopeEnum.Location, locIds);
        var order = await CreateOrderAsync(new WmsCheckOrderAddInput
        {
            Name = string.IsNullOrWhiteSpace(input.Name) ? $"库位盘点-{loc.Code}" : input.Name!,
            WarehouseId = loc.WarehouseId,
            Scope = WmsCheckScopeEnum.Location,
            LocationIds = locIds,
            SkuIds = skuIds,
            Remark = "库位看板盘点"
        }, input.Rows.Count);

        // ② 明细 = 看板提交的每一行：账面取该库位当前装载行汇总（取不到即盘盈，BookQty=0）。
        //    容器编码优先取装载行上的实际托盘码，保证入账时能按同一把 key 定位到装载明细。
        var contents = await LoadScopeContentsAsync(locIds, skuIds);
        var bookMap = contents
            .GroupBy(c => (c.SkuId, BatchNo: c.Batch?.BatchNo ?? ""))
            .ToDictionary(g => g.Key, g => (Qty: g.Sum(x => x.Quantity), ContainerCode: g.First().Container?.Code ?? ""));

        // 无货可盘拦截（与原看板盘点同口径）：所有行账面为 0 且库位上没有托盘 → 没有装载明细可同步
        if (input.Rows.All(r => !bookMap.ContainsKey((r.SkuId, r.BatchNo ?? "")))
            && !await _containerRep.IsAnyAsync(c => c.CurrentLocationId == loc.Id))
            throw Oops.Oh("该库位上没有此物料的装载明细，且库位无托盘容器，无法盘点");

        var details = input.Rows.Select(r =>
        {
            bookMap.TryGetValue((r.SkuId, r.BatchNo ?? ""), out var book);
            return new WmsCheckOrderDetail
            {
                CheckOrderId = order.Id,
                SkuId = r.SkuId,
                LocationId = loc.Id,
                LocationCode = loc.Code,
                BatchNo = r.BatchNo ?? "",
                ContainerCode = string.IsNullOrWhiteSpace(book.ContainerCode) ? r.ContainerCode ?? "" : book.ContainerCode,
                BookQty = book.Qty,
                RealQty = null // 实盘数统一走录入口径（③），保证单据状态流转一致
            };
        }).ToList();
        await _detailRep.Context.Insertable(details).ExecuteCommandAsync();

        // ③ 开始 → 录实盘（快照里有、看板未提交的行按账面录 = 账实相符）→ 差异入账 → 已完成
        await Start(order.Id);
        var saved = await _detailRep.AsQueryable().Where(d => d.CheckOrderId == order.Id).ToListAsync();
        var realMap = input.Rows.GroupBy(r => (r.SkuId, BatchNo: r.BatchNo ?? ""))
            .ToDictionary(g => g.Key, g => g.Last().RealQty);
        await InputRealQty(new CheckInputInput
        {
            Id = order.Id,
            Details = saved.Select(d => new CheckDetailInput
            {
                DetailId = d.Id,
                RealQty = realMap.TryGetValue((d.SkuId, d.BatchNo ?? ""), out var qty) ? qty : d.BookQty
            }).ToList()
        });
        await Finish(order.Id);

        // 回读最新单据（状态/完成时间已由 Finish 更新）
        var fresh = await Rep.GetByIdAsync(order.Id) ?? order;
        return fresh.Adapt<WmsCheckOrderVo>();
    }

    /// <summary>开始盘点：待盘点 → 盘点中</summary>
    [ApiDescriptionSettings(Name = "Start"), HttpPost]
    [DisplayName("开始盘点")]
    public async Task<bool> Start([FromQuery] long id)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsCheckOrder { Status = WmsCheckStatusEnum.Counting })
            .Where(u => u.Id == id && u.Status == WmsCheckStatusEnum.Waiting)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("只有待盘点状态的单据可以开始盘点");
        return true;
    }

    /// <summary>
    /// 录入实盘数：支持分批录入与「盘盈添加物料」（一个托盘可放多个物料）。
    ///   · DetailId &gt; 0：更新建单快照行的实盘数；
    ///   · DetailId = 0：在指定库位的托盘上新增物料行——账面取该托盘当前装载量（通常为 0），
    ///     新增后该库位的「空托盘/无托盘」占位行自动清理，进度按可盘行重算。
    /// 每次更新后自动统计进度；全部可盘行录完则流转到「待差异处理」。
    /// </summary>
    [ApiDescriptionSettings(Name = "InputRealQty"), HttpPost]
    [DisplayName("录入实盘数")]
    public async Task<bool> InputRealQty(CheckInputInput input)
    {
        var order = await Rep.GetByIdAsync(input.Id) ?? throw Oops.Oh("盘点单不存在");
        if (order.Status is not (WmsCheckStatusEnum.Counting or WmsCheckStatusEnum.Diff))
            throw Oops.Oh("当前状态不允许录入实盘数");
        if (input.Details == null || input.Details.Count == 0) throw Oops.Oh("请填写实盘数量");

        var details = await _detailRep.AsQueryable().Where(d => d.CheckOrderId == order.Id).ToListAsync();
        var map = details.ToDictionary(d => d.Id);
        // 新增物料行（盘盈）与其库位：库位补入可盘行后，原来的占位行就没意义了
        var added = new List<WmsCheckOrderDetail>();
        var addedLocationIds = new List<long>();

        foreach (var item in input.Details)
        {
            // ---------- 已有快照行：只改实盘数 ----------
            if (item.DetailId > 0)
            {
                if (!map.TryGetValue(item.DetailId, out var detail)) throw Oops.Oh($"盘点明细行 {item.DetailId} 不存在");
                // 占位行（无托盘 / 空托盘库位）只展示，不允许直接录实盘
                if (detail.SkuId <= 0) throw Oops.Oh($"库位 {detail.LocationCode} 无托盘或空托盘，请用「添加物料」录入盘盈");
                if (item.RealQty < 0) throw Oops.Oh("实盘数量不能为负数");
                detail.RealQty = item.RealQty;
                continue;
            }

            // ---------- 新增物料行：一个托盘可对应多个物料 ----------
            if (item.SkuId <= 0) throw Oops.Oh("新增物料行缺少物料");
            if (item.LocationId <= 0) throw Oops.Oh("新增物料行缺少库位");
            if (item.RealQty <= 0) throw Oops.Oh("新增物料的实盘数量必须大于 0");

            var loc = await _locationRep.GetByIdAsync(item.LocationId) ?? throw Oops.Oh("库位不存在");
            if (loc.WarehouseId != order.WarehouseId) throw Oops.Oh($"库位 {loc.Code} 不属于盘点单所在仓库");

            // 一托多料的前提：该库位必须有托盘（容器表 current_location_id 命中）
            var container = !string.IsNullOrWhiteSpace(item.ContainerCode)
                ? await _containerRep.GetFirstAsync(c => c.Code == item.ContainerCode)
                : await _containerRep.GetFirstAsync(c => c.CurrentLocationId == loc.Id);
            if (container == null) throw Oops.Oh($"库位 {loc.Code} 没有托盘，不能添加物料");

            var batchNo = item.BatchNo ?? "";
            // 同库位+物料+批次只能有一行盘点明细，否则入账时同一维度会被算两次
            if (details.Any(d => d.LocationId == loc.Id && d.SkuId == item.SkuId && (d.BatchNo ?? "") == batchNo)
                || added.Any(d => d.LocationId == loc.Id && d.SkuId == item.SkuId && (d.BatchNo ?? "") == batchNo))
                throw Oops.Oh($"库位 {loc.Code} 已存在该物料/批次的盘点行，请直接修改实盘数量");

            // 新增行没有建单快照：账面取该托盘同一「物料+批次」的当前装载量（通常为 0），差额才是本次盘盈
            var batchId = await GetBatchIdAsync(order.WarehouseId, item.SkuId, batchNo);
            var contentQuery = _contentRep.AsQueryable()
                .Where(c => c.ContainerId == container.Id && c.SkuId == item.SkuId);
            contentQuery = batchId == null
                ? contentQuery.Where(c => c.BatchId == null)
                : contentQuery.Where(c => c.BatchId == batchId);
            var content = await contentQuery.FirstAsync();
            var bookQty = content?.Quantity ?? 0;
            var lockedQty = content?.LockedQuantity ?? 0;
            if (item.RealQty < lockedQty)
                throw Oops.Oh($"实盘数 {item.RealQty} 不能小于该物料的冻结数 {lockedQty}");

            added.Add(new WmsCheckOrderDetail
            {
                CheckOrderId = order.Id,
                SkuId = item.SkuId,
                LocationId = loc.Id,
                LocationCode = loc.Code,
                BatchNo = batchNo,
                ContainerCode = container.Code,
                BookQty = bookQty,
                RealQty = item.RealQty,
                Remark = "盘盈新增"
            });
            addedLocationIds.Add(loc.Id);
        }

        if (added.Count > 0)
        {
            await _detailRep.Context.Insertable(added).ExecuteCommandAsync();
            // 库位已有可盘物料行 → 物理删除该库位的占位行（SkuId=0），避免详情里「空托盘」与物料行并存
            await _detailRep.AsDeleteable()
                .Where(d => d.CheckOrderId == order.Id && d.SkuId <= 0 && addedLocationIds.Contains(d.LocationId))
                .ExecuteCommandAsync();
            // 同步从内存列表剔除已删除的占位行，避免随后的批量更新把删掉的行又写回（或更新不到）
            details.RemoveAll(d => d.SkuId <= 0 && addedLocationIds.Contains(d.LocationId));
        }
        if (details.Count > 0)
            await _detailRep.Context.Updateable(details).ExecuteCommandAsync();

        // 进度统计：只算可盘行（SkuId>0），占位行不参与；新增行会同步抬高「可盘行数」ItemCount
        var countable = await _detailRep.AsQueryable()
            .Where(d => d.CheckOrderId == order.Id && d.SkuId > 0).CountAsync();
        var inputCount = await _detailRep.AsQueryable()
            .Where(d => d.CheckOrderId == order.Id && d.SkuId > 0 && d.RealQty != null).CountAsync();

        await Rep.AsUpdateable()
            .SetColumns(u => new WmsCheckOrder
            {
                ItemCount = countable,
                InputCount = inputCount,
                Status = countable > 0 && inputCount >= countable ? WmsCheckStatusEnum.Diff : WmsCheckStatusEnum.Counting
            })
            .Where(u => u.Id == order.Id)
            .ExecuteCommandAsync();
        return true;
    }

    /// <summary>
    /// 差异入账：全部录完后把差异写回库存（盘盈入库 / 盘亏出库），单据完成。
    /// 入账实现与「完成」共用 <see cref="ApplyCountedAndFinishAsync"/>：
    ///   走 WmsStockService.AdjustAsync 留流水，同时把实盘数同步到托盘装载明细 wms_container_content
    ///   （新增 / 改数 / 置已清空），保证「托盘上到底装了多少」与库存账一致。
    /// </summary>
    [ApiDescriptionSettings(Name = "Finish"), HttpPost]
    [DisplayName("差异入账")]
    public async Task<bool> Finish([FromQuery] long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("盘点单不存在");
        if (order.Status != WmsCheckStatusEnum.Diff) throw Oops.Oh("请先完成全部实盘数录入");
        return await ApplyCountedAndFinishAsync(order, WmsCheckStatusEnum.Diff);
    }

    /// <summary>
    /// 完成盘点：不要求全部录完，可随时结束。
    /// 已录入实盘数的行按「实盘 - 当前装载量」写回库存流水并同步托盘装载明细（与差异入账同一套逻辑）；
    /// 未录入的行保持原样，不清空托盘也不改库存；一行都没录时直接置已完成（不盘也能结束）。
    /// 结单时统一调用「刷新统计总库存」刷新库存台账（与台账页刷新按钮同一口径）。
    /// </summary>
    [ApiDescriptionSettings(Name = "Complete"), HttpPost]
    [DisplayName("完成盘点")]
    public async Task<bool> Complete([FromQuery] long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("盘点单不存在");
        if (order.Status is not (WmsCheckStatusEnum.Waiting or WmsCheckStatusEnum.Counting or WmsCheckStatusEnum.Diff))
            throw Oops.Oh("当前状态不允许完成盘点");
        return await ApplyCountedAndFinishAsync(order, null, writeRefreshHistory: true);
    }

    /// <summary>
    /// 盘点收口（差异入账 / 完成共用）：
    ///   ① 已录入实盘数的明细 → 同步托盘装载明细，并按与当前装载量的差异写库存流水；
    ///   ② 单据条件更新为「已完成」并记录完成时间，防并发重复入账；
    ///   ③ 没有任何实盘录入时只结束单据，不产生明细调整；
    ///   ④ 收口时按装载明细刷新库存台账（wms_inventory 汇总账），确保台账数量与托盘实物一致。
    /// </summary>
    /// <param name="order">盘点单</param>
    /// <param name="requiredStatus">要求的当前状态（差异入账=待差异处理）；null 表示待盘点/盘点中/待差异处理都可收口</param>
    /// <param name="writeRefreshHistory">
    /// 刷新汇总账时是否写「库存刷新统计」流水：完成=写（与台账页刷新按钮一致）；差异入账=不写
    /// （账变已由逐行差异流水覆盖，避免多出一条无库位的汇总流水）。
    /// </param>
    private async Task<bool> ApplyCountedAndFinishAsync(WmsCheckOrder order, WmsCheckStatusEnum? requiredStatus, bool writeRefreshHistory = false)
    {
        // Includes(Sku)：同步装载明细时要拿物料单位做快照
        var details = await _detailRep.AsQueryable().Where(d => d.CheckOrderId == order.Id && d.SkuId > 0 && d.RealQty != null)
            .Includes(d => d.Sku).ToListAsync();

        // 一行实盘都没录：直接结束，不动明细；随后按装载明细刷新一次台账
        if (details.Count == 0)
        {
            var closed = await Rep.AsUpdateable()
                .SetColumns(u => new WmsCheckOrder { Status = WmsCheckStatusEnum.Finished, FinishTime = DateTime.Now })
                .Where(u => u.Id == order.Id && u.Status != WmsCheckStatusEnum.Finished && u.Status != WmsCheckStatusEnum.Canceled)
                .ExecuteCommandAsync();
            if (closed == 0) throw Oops.Oh("盘点单状态已变化，请刷新重试");
            if (writeRefreshHistory)
                await _stock.RefreshTotalFromContentAsync(order.WarehouseId);
            return true;
        }

        // 当前账面按托盘装载明细实时取（盘点的账面基准=装载行数量；库存行只是全仓规格汇总，不参与单行比对）
        // 用 TryAdd 而非 ToDictionary：万一存在重复维度的历史脏数据，只会导致该行漏判，不会让整单入账直接崩掉
        var locIds = details.Select(d => d.LocationId).Distinct().ToList();
        var skuIds = details.Select(d => d.SkuId).Distinct().ToList();
        var contentRows = await _contentRep.AsQueryable()
            .Includes(c => c.Container)
            .Includes(c => c.Batch)
            .Where(c => c.LocationId.HasValue && locIds.Contains(c.LocationId.Value) && skuIds.Contains(c.SkuId))
            .ToListAsync();
        var contentMap = new Dictionary<(long LocationId, long SkuId, string BatchNo, string ContainerCode), (decimal Qty, decimal LockedQty)>();
        foreach (var c in contentRows)
            contentMap.TryAdd((c.LocationId ?? 0, c.SkuId, c.Batch?.BatchNo ?? "", c.Container?.Code ?? ""),
                (c.Quantity, c.LockedQuantity));

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            foreach (var d in details)
            {
                var key = (d.LocationId, d.SkuId, d.BatchNo ?? "", d.ContainerCode ?? "");
                contentMap.TryGetValue(key, out var cur); // 取不到说明盘点后装载行已不存在，按 0 处理
                var currentQty = cur.Qty;
                var frozen = cur.LockedQty; // 冻结校验改按装载行锁定量（库存行不再按库位分账）

                // ① 盘点期间账面发生变动 → 快照 BookQty 已失真。
                //    此时若按实盘数直接覆盖，会把期间的收发记录一并抹掉（例：建单账面100，期间出库30，
                //    账面变70，再用过期的实盘数100覆盖，等于凭空多出30），必须拒绝入账并提示重新盘点。
                if (currentQty != d.BookQty)
                    throw Oops.Oh($"库位 {d.LocationCode} 的账面数在盘点期间由 {d.BookQty} 变为 {currentQty}，盘点快照已失效，请重新盘点后再入账");

                // ② 实盘数不能小于冻结数——否则冻结货被盘没了，可用库存会变成负数
                if (d.RealQty < frozen)
                    throw Oops.Oh($"库位 {d.LocationCode} 的实盘数 {d.RealQty} 小于冻结数 {frozen}，请先处理冻结货物");

                // ③ 托盘装载明细同步（wms_container_content）：新增 / 改数 / 实盘 0 置已清空。
                //    账实一致的行也要同步——装载行可能压根没有（盘盈补行）或数量与实盘不符，
                //    此前只有库存账被盘点管过，托盘内容一直没人对齐。
                await SyncContainerContentAsync(order.WarehouseId, d.LocationId, d.SkuId,
                    d.BatchNo, d.ContainerCode, d.RealQty.Value, d.Sku?.Unit);

                // ④ 账实一致的行不用动，避免产生无意义流水（此处用实时账面，与 ① 校验后等价）
                if (d.RealQty == currentQty) continue;

                // 差异入账：单行差异 delta → 全仓该「物料+批次」总量加减（库存行维度=仓库+物料+批次，
                // 库位/容器只留在流水备注里）；目标值基于实时账面累加，同规格多明细行依次入账不互相覆盖；
                // 台账缺行（此前从未统计过该规格）按实盘建账。
                var delta = d.RealQty.Value - currentQty;
                var invRow = await _invRep.GetFirstAsync(u =>
                    u.WarehouseId == order.WarehouseId && u.SkuId == d.SkuId && u.BatchNo == (d.BatchNo ?? ""));
                var target = (invRow?.Qty ?? 0) + delta;
                await _stock.AdjustAsync(new WmsStockChangeInput
                {
                    WarehouseId = order.WarehouseId,
                    LocationId = d.LocationId,
                    SkuId = d.SkuId,
                    BatchNo = d.BatchNo,
                    ContainerCode = d.ContainerCode,
                    BizType = "盘点单",
                    BizId = order.Id,
                    BizNo = order.OrderNo,
                    Remark = $"盘点差异入账（账面 {d.BookQty} / 实盘 {d.RealQty}）"
                }, target, createIfMissing: invRow == null);
            }

            // ⑤ 补建可能缺失的统计行；账面随后由 ⑥ 按装载明细统一刷新对齐
            foreach (var g in details.GroupBy(d => new { d.SkuId, BatchNo = d.BatchNo ?? "" }))
            {
                var batchId = await GetBatchIdAsync(order.WarehouseId, g.Key.SkuId, g.Key.BatchNo);
                await _stock.EnsureInventoryRowFromContentAsync(order.WarehouseId, g.Key.SkuId, batchId, g.Key.BatchNo);
            }

            // 条件收口：按调用方要求的状态更新（差异入账=仅待差异处理；完成=未结束即可），
            // 并发第二次入账 / 完成时后到者受影响 0 行 → 整体回滚，
            // 杜绝基于过期快照重复 Adjust 产生双份盘盈/盘亏流水
            var closeUpdate = Rep.AsUpdateable()
                .SetColumns(u => new WmsCheckOrder { Status = WmsCheckStatusEnum.Finished, FinishTime = DateTime.Now })
                .Where(u => u.Id == order.Id);
            int affected;
            if (requiredStatus is null)
            {
                affected = await closeUpdate
                    .Where(u => u.Status != WmsCheckStatusEnum.Finished && u.Status != WmsCheckStatusEnum.Canceled)
                    .ExecuteCommandAsync();
            }
            else
            {
                var status = requiredStatus.Value;
                affected = await closeUpdate.Where(u => u.Status == status).ExecuteCommandAsync();
            }
            if (affected == 0) throw Oops.Oh("盘点单状态已变化，请刷新重试");

            // ⑥ 收口后按装载明细刷新统计总库存（与台账页「刷新统计总库存」同一门面，沿用本方法事务）。
            //    差异入账：静默对齐（账变已由逐行 AdjustAsync 写进流水，不再额外产生无库位的汇总流水）；
            //    完成：写刷新流水，与台账页刷新按钮口径一致。
            await _stock.RefreshTotalFromContentAsync(order.WarehouseId, manageTran: false, writeHistory: writeRefreshHistory);

            db.Ado.CommitTran();
            return true;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    /// <summary>取消盘点单：仅「待盘点」可取消</summary>
    [ApiDescriptionSettings(Name = "Cancel"), HttpPost]
    [DisplayName("取消盘点单")]
    public async Task<bool> Cancel(CancelInput input)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsCheckOrder { Status = WmsCheckStatusEnum.Canceled })
            .Where(u => u.Id == input.Id && u.Status == WmsCheckStatusEnum.Waiting)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("只有待盘点状态的单据可以取消");
        return true;
    }

    /// <summary>删除盘点单：仅「待盘点 / 已取消」可删；盘点单软删，明细物理清理避免孤儿数据</summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除盘点单")]
    public override async Task<bool> Delete([FromQuery] long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("盘点单不存在");
        if (order.Status != WmsCheckStatusEnum.Waiting && order.Status != WmsCheckStatusEnum.Canceled)
            throw Oops.Oh("只有待盘点或已取消的盘点单可以删除");

        var deleted = await base.Delete(id);
        if (deleted)
        {
            // 明细表无软删列，随盘点单一并删除，避免残留无法访问的孤儿明细
            await _detailRep.AsDeleteable().Where(d => d.CheckOrderId == id).ExecuteCommandAsync();
        }
        return deleted;
    }

    #region 内部实现

    /// <summary>
    /// 盘点差异入账后同步托盘装载明细（wms_container_content）——让「托盘上装了多少」跟着实盘数走：
    ///   实盘 > 0：有装载行 → 改数量并置「在库」（改数）；无装载行 → 新增一行（盘盈补装载行，新增）；
    ///   实盘 = 0：有装载行 → 数量清零、状态置「已清空」（删除语义：物理删行会丢审计痕迹，
    ///             置 Cleared 后查询口径与看板/出库上限校验都自动排除它）；无装载行 → 跳过。
    /// 托盘定位：优先盘点明细上的容器编码，取不到再退化为「当前停在该盘点库位上的托盘」；
    ///          都没有（散货/无托盘）直接返回——没有托盘就没有装载明细可同步。
    /// 最后按装载明细重算容器装载合计（current_unit_qty，入库上限校验与看板装载进度都读它）。
    /// </summary>
    private async Task SyncContainerContentAsync(long warehouseId, long locationId, long skuId,
        string batchNo, string containerCode, decimal realQty, string? unit)
    {
        var con = !string.IsNullOrWhiteSpace(containerCode)
            ? await _containerRep.GetFirstAsync(c => c.Code == containerCode)
            : null;
        con ??= await _containerRep.GetFirstAsync(c => c.CurrentLocationId == locationId);
        if (con == null) return;

        // 装载行按「容器 + 物料 + 批次」定位：优先批次Id精确匹配，批次主数据缺失时退化为该物料唯一行
        var batchId = await GetBatchIdAsync(warehouseId, skuId, batchNo);
        var rows = await _contentRep.AsQueryable()
            .Where(c => c.ContainerId == con.Id && c.SkuId == skuId).ToListAsync();
        var hit = rows.FirstOrDefault(c => c.BatchId == batchId)
                  ?? (rows.Count == 1 ? rows[0] : null);

        if (realQty > 0)
        {
            if (hit == null)
            {
                // 盘盈新增装载行：托盘上有货但装载明细缺行（此前盘点从不维护这张表）
                await _contentRep.InsertAsync(new WmsContainerContent
                {
                    ContainerId = con.Id,
                    LocationId = con.CurrentLocationId ?? locationId,
                    SkuId = skuId,
                    BatchId = batchId,
                    Quantity = realQty,
                    Unit = unit,
                    Status = WmsContainerContentStatusEnum.InStock
                });
            }
            else if (hit.Quantity != realQty || hit.Status != WmsContainerContentStatusEnum.InStock)
            {
                await _contentRep.AsUpdateable()
                    .SetColumns(c => new WmsContainerContent
                    {
                        Quantity = realQty,
                        LocationId = con.CurrentLocationId ?? locationId,
                        Status = WmsContainerContentStatusEnum.InStock
                    })
                    .Where(c => c.Id == hit.Id)
                    .ExecuteCommandAsync();
            }
        }
        else if (hit != null)
        {
            // 盘点为 0 → 装载明细置「已清空」：数量与锁定一并归零，避免出现可用量为负的僵尸行
            await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent
                {
                    Quantity = 0,
                    LockedQuantity = 0,
                    Status = WmsContainerContentStatusEnum.Cleared
                })
                .Where(c => c.Id == hit.Id)
                .ExecuteCommandAsync();
        }

        // 装载合计以装载明细为准重算
        var total = await _contentRep.AsQueryable().Where(c => c.ContainerId == con.Id).SumAsync(c => c.Quantity);
        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer { CurrentUnitQty = total })
            .Where(c => c.Id == con.Id)
            .ExecuteCommandAsync();
    }

    /// <summary>批次号 → 批次Id（无批次号/无主数据返回 null，装载明细允许 BatchId 为空）</summary>
    private async Task<long?> GetBatchIdAsync(long warehouseId, long skuId, string? batchNo)
    {
        if (string.IsNullOrWhiteSpace(batchNo)) return null;
        var query = _batchRep.AsQueryable().Where(b => b.SkuId == skuId && b.BatchNo == batchNo);
        if (warehouseId > 0) query = query.Where(b => b.WarehouseId == warehouseId);
        var batch = await query.FirstAsync();
        return batch?.Id;
    }

    /// <summary>
    /// ① 范围解析：把盘点范围翻译成「目标库位Id集合」，并做仓库归属校验——
    /// 全仓 = 仓库下全部库位；库区 = 库区下库位（必须属于所选仓库）；库位 = 手工多选（逐个校验属于所选仓库）。
    /// 后续快照与互斥校验都只认这个集合，三种范围在下游走同一条逻辑。
    /// </summary>
    private async Task<List<long>> ResolveScopeLocationIdsAsync(WmsCheckOrderAddInput input)
    {
        if (input.WarehouseId <= 0) throw Oops.Oh("请选择仓库");

        if (input.Scope == WmsCheckScopeEnum.Zone)
        {
            if (input.ZoneId is not > 0) throw Oops.Oh("请选择库区");
            var zoneLocs = await _locationRep.AsQueryable()
                .Where(l => l.ZoneId == input.ZoneId && l.WarehouseId == input.WarehouseId)
                .Select(l => l.Id).ToListAsync();
            if (zoneLocs.Count == 0) throw Oops.Oh("该库区下没有库位");
            return zoneLocs;
        }

        if (input.Scope == WmsCheckScopeEnum.Location)
        {
            var ids = (input.LocationIds ?? new List<long>()).Distinct().ToList();
            if (ids.Count == 0) throw Oops.Oh("请选择库位");
            // 防止提交别的仓库的库位：只保留属于所选仓库的，数量对不上即拒绝
            var owned = await _locationRep.AsQueryable()
                .Where(l => ids.Contains(l.Id) && l.WarehouseId == input.WarehouseId)
                .Select(l => l.Id).ToListAsync();
            if (owned.Count != ids.Count) throw Oops.Oh("存在不属于所选仓库的库位，请重新选择");
            return owned;
        }

        var all = await _locationRep.AsQueryable()
            .Where(l => l.WarehouseId == input.WarehouseId).Select(l => l.Id).ToListAsync();
        if (all.Count == 0) throw Oops.Oh("该仓库下没有库位");
        return all;
    }

    /// <summary>
    /// 只保留「有托盘」的库位（容器表 current_location_id 命中该库位，空托盘也算）。
    /// 盘点以托盘为单位：无托盘库位没有可盘点对象，既不查询装载明细，也不补占位明细。
    /// </summary>
    private async Task<List<long>> FilterPalletLocationIdsAsync(List<long> locIds)
    {
        if (locIds.Count == 0) return locIds;
        var palletLocIds = await _containerRep.AsQueryable()
            .Where(c => c.CurrentLocationId != null && locIds.Contains(c.CurrentLocationId.Value))
            .Select(c => c.CurrentLocationId).ToListAsync();
        var withPallet = palletLocIds.Where(x => x.HasValue).Select(x => x.Value).ToHashSet();
        return locIds.Where(withPallet.Contains).ToList();
    }

    /// <summary>② 并行盘点互斥：同仓库进行中的盘点单只要范围与本次重叠就拒绝新建</summary>
    private async Task EnsureNoConflictAsync(long warehouseId, WmsCheckScopeEnum scope, List<long> locIds)
    {
        var actives = await Rep.GetListAsync(u => u.WarehouseId == warehouseId
            && (u.Status == WmsCheckStatusEnum.Waiting || u.Status == WmsCheckStatusEnum.Counting || u.Status == WmsCheckStatusEnum.Diff));
        foreach (var a in actives)
        {
            if (await ScopeOverlapsAsync(a, scope, locIds))
                throw Oops.Oh($"存在进行中的盘点单 {a.OrderNo}（{a.Scope.GetDescription()}），盘点范围与本次重叠，请先完成或取消该单再新建");
        }
    }

    /// <summary>
    /// 判断进行中的盘点单与本次范围是否重叠（单据头已不存 location_id，按「目标库位集合求交集」）：
    /// 任一全仓 → 同仓库内必重叠（actives 已按仓库过滤）；否则两张单的库位集合有交集即重叠。
    /// </summary>
    private async Task<bool> ScopeOverlapsAsync(WmsCheckOrder active, WmsCheckScopeEnum newScope, List<long> newLocIds)
    {
        if (active.Scope == WmsCheckScopeEnum.Whole || newScope == WmsCheckScopeEnum.Whole) return true;
        var activeLocIds = await GetScopeLocationIdsAsync(active);
        return activeLocIds.Intersect(newLocIds).Any();
    }

    /// <summary>还原进行中的盘点单的目标库位集合：全仓 = 仓库全部库位；库区 = 库区下库位；库位 = 明细上的库位</summary>
    private async Task<List<long>> GetScopeLocationIdsAsync(WmsCheckOrder order)
    {
        if (order.Scope == WmsCheckScopeEnum.Zone && order.ZoneId is > 0)
            return await _locationRep.AsQueryable().Where(l => l.ZoneId == order.ZoneId).Select(l => l.Id).ToListAsync();
        if (order.Scope == WmsCheckScopeEnum.Location)
            return await _detailRep.AsQueryable().Where(d => d.CheckOrderId == order.Id).Select(d => d.LocationId).Distinct().ToListAsync();
        return await _locationRep.AsQueryable().Where(l => l.WarehouseId == order.WarehouseId).Select(l => l.Id).ToListAsync();
    }

    /// <summary>
    /// ③ 装载行快照：按「库位范围 + 物料规格」取当前在库装载明细
    /// （新库存模型：库位级账面 = 托盘装载明细，库存行只是全仓规格汇总、无法按库位圈范围）。
    /// </summary>
    private async Task<List<WmsContainerContent>> LoadScopeContentsAsync(List<long> locIds, List<long>? skuIds)
    {
        var query = _contentRep.AsQueryable()
            .Includes(c => c.Container)
            .Includes(c => c.Location)
            .Includes(c => c.Batch)
            .Where(c => c.LocationId != null && c.Quantity > 0
                     && c.Status != WmsContainerContentStatusEnum.Cleared
                     && locIds.Contains(c.LocationId.Value));
        if (skuIds?.Count > 0)
        {
            var skus = skuIds.Distinct().ToList();
            query = query.Where(c => skus.Contains(c.SkuId));
        }
        return await query.ToListAsync();
    }

    /// <summary>盘点单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GenerateCheckOrderNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.CheckOrder,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(o => o.OrderNo == code));

    /// <summary>④ 建单头：单号按编码规则自动生成，状态置「待盘点」，明细条数 = 快照行数</summary>
    private async Task<WmsCheckOrder> CreateOrderAsync(WmsCheckOrderAddInput input, int itemCount)
    {
        var order = new WmsCheckOrder
        {
            OrderNo = await GenerateCheckOrderNoAsync(),
            Name = input.Name ?? "",
            WarehouseId = input.WarehouseId,
            Scope = input.Scope,
            ZoneId = input.Scope == WmsCheckScopeEnum.Zone ? input.ZoneId : null,
            Status = WmsCheckStatusEnum.Waiting,
            ItemCount = itemCount,
            InputCount = 0,
            Remark = input.Remark ?? ""
        };
        await Rep.InsertAsync(order);
        return order;
    }

    /// <summary>装载行 → 盘点明细快照（账面数 = 装载行数量，实盘数置空表示尚未盘点）</summary>
    private static List<WmsCheckOrderDetail> BuildDetails(long orderId, List<WmsContainerContent> contents) =>
        contents.Select(c => new WmsCheckOrderDetail
        {
            CheckOrderId = orderId,
            SkuId = c.SkuId,
            LocationId = c.LocationId ?? 0,
            LocationCode = c.Location?.Code ?? "",
            BatchNo = c.Batch?.BatchNo ?? "",
            ContainerCode = c.Container?.Code ?? "",
            BookQty = c.Quantity, // 账面 = 装载行数量（盘点的账实基准就是托盘上装了多少）
            RealQty = null        // 未盘点
        }).ToList();

    /// <summary>
    /// 范围内「有托盘但没有装载行」的库位 → 占位明细（SkuId=0，只展示、不参与盘点）：
    ///   标记「空托盘（0 库存，不录实盘）」，让单据能看到该托盘，录实盘只认 SkuId&gt;0 的物料行。
    /// 无托盘库位已在范围解析后过滤掉（全仓/库区），这里仅作历史单据/异常数据的兜底。
    /// </summary>
    private async Task<List<WmsCheckOrderDetail>> BuildLocationRowsAsync(long orderId, List<long> locIds, List<WmsContainerContent> contents)
    {
        var stockedIds = contents.Select(c => c.LocationId ?? 0).ToHashSet();
        var emptyIds = locIds.Where(id => !stockedIds.Contains(id)).ToList();
        if (emptyIds.Count == 0) return new();

        var locs = await _locationRep.AsQueryable()
            .Where(l => emptyIds.Contains(l.Id))
            .Select(l => new { l.Id, l.Code }).ToListAsync();
        var pallets = await _containerRep.AsQueryable()
            .Where(c => c.CurrentLocationId != null && emptyIds.Contains(c.CurrentLocationId.Value))
            .Select(c => new { c.CurrentLocationId, c.Code }).ToListAsync();
        var palletMap = new Dictionary<long, string>();
        foreach (var p in pallets) palletMap.TryAdd(p.CurrentLocationId!.Value, p.Code);

        return locs.Select(l =>
        {
            var hasPallet = palletMap.TryGetValue(l.Id, out var code);
            return new WmsCheckOrderDetail
            {
                CheckOrderId = orderId,
                SkuId = 0,
                LocationId = l.Id,
                LocationCode = l.Code,
                BatchNo = "",
                ContainerCode = hasPallet ? code! : "",
                BookQty = 0,
                RealQty = null,
                Remark = hasPallet ? "空托盘（0 库存，不录实盘）" : "无托盘（跳过盘点）"
            };
        }).ToList();
    }

    #endregion 内部实现
}