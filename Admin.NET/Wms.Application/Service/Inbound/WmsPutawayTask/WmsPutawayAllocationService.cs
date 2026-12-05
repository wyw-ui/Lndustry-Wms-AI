namespace Wms.Application;

/// <summary>
/// 上架库位分配服务：按「物料规格重量 × 数量」结合上架策略与库位/托盘承载，把每条上架明细的数量分解到多个库位。
///
/// 【分配规程】
///   ① 策略：WmsStrategyDispatcher 按默认/指定策略给出可选库位顺序（切换策略只换顺序，范围由查询阶段决定）；
///   ② 承载（通用规则，与所选策略无关）：剩余承重 = 库位 MaxWeight / 托盘 LoadWeight 取更严者 − 现有装载重量，
///      另以容器剩余件数 MaxUnitQty − CurrentUnitQty 作为附加件数上限；由 WmsLocationCapacityLoader 整池批量预取；
///   ③ 过滤（查询阶段统一完成）：由 WmsPutawayLocationQueryService 排除缓存位、状态不可用位与已满库位，
///      策略层不再筛选；查询结果传入门面组装上下文，「推荐」与「分布」共用同一份可扣减副本；
///   ④ 顺序：严格按策略排序从前往后选库位，先尽量装满当前库位（可放件数见 WmsLocationCapacity.MaxPlaceableQty），
///      装不下的部分才继续分到下一个库位（= 下一个托盘）；单件重量超过任何托盘承载时放不下一件，落库时拦截；
///   ⑤ 守恒：同一任务共享一份承载快照副本并即时扣减，保证多行合计不超重、不超件数，且各行数量合计等于需求量。
///
/// 【一次算完】BuildPlanAsync 同时产出「库位分布 + 每行推荐库位 + 命中策略信息」，
/// 预览弹框不再重复加载推荐上下文；CalculateAsync 是它的薄封装，供落库时只取分布。
/// ValidateManualAsync 校验手动改过的库位/数量，与策略分布走完全相同的承载口径。
/// </summary>
public class WmsPutawayAllocationService : ITransient
{
    /// <summary>候选库位上限：超重时允许拆到足够多的库位（策略排序仍由 Dispatcher 决定）</summary>
    private const int CandidateLimit = 50;

    private readonly WmsStrategyDispatcher _dispatcher;
    private readonly WmsLocationCapacityLoader _capacityLoader;
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    private readonly SqlSugarRepository<WmsItemSku> _skuRep;
    private readonly SqlSugarRepository<WmsContainer> _containerRep;

    public WmsPutawayAllocationService(
        WmsStrategyDispatcher dispatcher,
        WmsLocationCapacityLoader capacityLoader,
        SqlSugarRepository<WmsLocation> locationRep,
        SqlSugarRepository<WmsItemSku> skuRep,
        SqlSugarRepository<WmsContainer> containerRep)
    {
        _dispatcher = dispatcher;
        _capacityLoader = capacityLoader;
        _locationRep = locationRep;
        _skuRep = skuRep;
        _containerRep = containerRep;
    }

    /// <summary>
    /// 【落库 / 兼容入口】只要库位分布时走这里：内部复用 BuildPlanAsync 的同一条计算链路。
    /// allowEmpty=false 时无库位或装不下会拦截；预览请用 BuildPlanAsync + allowEmpty=true。
    /// </summary>
    /// <param name="warehouseId">仓库Id（策略与库位按仓库隔离）</param>
    /// <param name="strategyCode">上架策略编码（留空 = 仓库默认策略）</param>
    /// <param name="items">待分配的上架需求（一行一个物料规格 + 数量）</param>
    /// <param name="allowEmpty">预览传 true：无库位/装不下时返回已有分布；落库传 false：严格拦截</param>
    public async Task<Dictionary<long, List<WmsPutawayAllocationVo>>> CalculateAsync(
        long warehouseId, string? strategyCode, IEnumerable<WmsPutawayAllocationItem> items,
        bool allowEmpty = false, bool onlyNoPallet = false)
        => (await BuildPlanAsync(warehouseId, strategyCode, items,
            candidateTopN: 0, allowEmpty: allowEmpty, onlyNoPallet: onlyNoPallet)).Allocations;

    /// <summary>
    /// 【上架计划 · 主编排】对准策略四步主链路，一次算出「库位分布 + 每行推荐库位 + 命中策略信息」。
    /// 【执行步骤】① 入参校验与明细归一化 → ② 批量取物料单件重量 →
    ///   ③ 查询符合条件的库位（查询服务产出可选库位池 + 占用/承载/托盘快照）→ 用结果组装上下文 →
    ///   ④ 取承载快照的可扣减副本（供库位分布逐行即时扣减）→
    ///   ⑤ 逐行执行策略排序、构建前端推荐 Vo、按可放件数切分库位分布。
    /// 【性能】一次上下文、每行一次排序；承载查询固定 4 条批量 SQL，与明细行数无关。
    /// </summary>
    /// <param name="warehouseId">仓库Id</param>
    /// <param name="strategyCode">上架策略编码（留空 = 仓库默认策略）</param>
    /// <param name="items">待分配的上架需求</param>
    /// <param name="candidateTopN">每行保留的推荐库位数（弹框传 3；只要分布传 0）</param>
    /// <param name="allowEmpty">预览传 true：无库位/装不下时返回已有分布；落库传 false：严格拦截</param>
    /// <param name="onlyNoPallet">只取无托盘库位（开关打开时由查询阶段收窄候选池）</param>
    public async Task<WmsPutawayPlanResult> BuildPlanAsync(
        long warehouseId, string? strategyCode, IEnumerable<WmsPutawayAllocationItem> items,
        int candidateTopN = 3, bool allowEmpty = false, bool onlyNoPallet = false)
    {
        var plan = new WmsPutawayPlanResult();

        // ① 入参校验 + 归一化待分配明细
        var list = ValidatePlanInput(warehouseId, items, candidateTopN);
        if (list.Count == 0) return plan;

        // ② 物料单件重量（一次批量）
        var unitWeights = await LoadUnitWeightsAsync(list.Select(i => i.SkuId).Distinct().ToList());

        // ③ 查询 + 传入：先查符合条件的库位（查询阶段统一过滤），再用查询结果组装上下文（排序逻辑不变）
        var query = await _dispatcher.QueryPutawayLocationsAsync(warehouseId, strategyCode, onlyNoPallet);
        var context = _dispatcher.BuildInboundContext(query);
        if (context.LocationPool.Count == 0)
        {
            if (allowEmpty) return plan;
            throw Oops.Oh("该仓库没有可用的上架库位，请先配置库位或调整上架策略");
        }

        // ④ 复用统一上下文的承载快照：取可扣减副本，供库位分布逐行即时扣减
        var mutable = context.LocationCapacities.ToDictionary(kv => kv.Key, kv => kv.Value.Clone());
        plan.Context = context;

        // ⑤ 逐行策略排序 + 前端推荐 Vo + 库位分布
        await BuildDetailPlansAsync(list, context, mutable, unitWeights, plan, candidateTopN, allowEmpty);
        return plan;
    }

    /// <summary>
    /// ⑤ 逐行执行：① 调统一推荐入口（内部完成策略排序 + 规格数量匹配）→ ② 记录命中策略
    /// → ③ 构建前端推荐 Vo（④ 步唯一入口）→ ④ 按可放件数切分并即时扣减承载。
    /// 每行只排序一次，推荐列表与库位分布同批产出、共用同一份快照口径。
    /// </summary>
    private async Task BuildDetailPlansAsync(
        List<WmsPutawayAllocationItem> items, WmsInboundStrategyContext context,
        Dictionary<long, WmsLocationCapacity> mutable, Dictionary<long, decimal> unitWeights,
        WmsPutawayPlanResult plan, int candidateTopN, bool allowEmpty)
    {
        foreach (var item in items)
        {
            // ① 统一推荐入口（② 策略排序 + ③ 规格数量匹配 + 取前 N）
            var recommend = await _dispatcher.RecommendLocationsAsync(
                context, CandidateLimit, item.SkuId, item.Qty);

            // ② 命中策略信息（首行即可，同批明细策略相同）
            plan.FirstRecommend ??= recommend;

            // ③ 处理给前端推荐
            if (candidateTopN > 0)
                plan.CandidatesByDetail[item.DetailId] = WmsPutawayRecommendBuilder.Build(
                    recommend.Items.Take(candidateTopN), context);

            // ④ 库位分布：按可放件数从前往后切分，装不下才拆到下一个库位
            plan.Allocations[item.DetailId] = SplitByWeight(
                item, unitWeights.GetValueOrDefault(item.SkuId), recommend.Items, mutable, allowEmpty);
        }
    }

    /// <summary>① 计划入参校验：仓库Id 非负、明细集合非空且数量非负、候选条数非负</summary>
    private static List<WmsPutawayAllocationItem> ValidatePlanInput(
        long warehouseId, IEnumerable<WmsPutawayAllocationItem> items, int candidateTopN)
    {
        if (warehouseId < 0) throw Oops.Oh("仓库Id不能为负数");
        if (candidateTopN < 0) throw Oops.Oh("推荐库位条数不能为负数");
        if (items == null) throw Oops.Oh("待分配的上架明细不能为空");
        var list = items.ToList();
        if (list.Any(i => i.Qty < 0)) throw Oops.Oh("上架明细数量不能为负数");
        return list;
    }

    /// <summary>
    /// 校验并规范化手动选位，返回与策略分布同构的 VO。
    /// 【执行顺序】① 入参校验 → ② 批量预取校验数据 + 命中策略 → ③ 逐明细校验并组装分布。
    /// 校验项：数量合计 = 需求量、库位属于本仓库、不重复、库位硬性资格（状态 / 非缓存位 / 禁止库区）、
    /// 不超剩余承重/件数、库位未满载（与自动推荐的「已满」口径同源）。
    /// </summary>
    public async Task<Dictionary<long, List<WmsPutawayAllocationVo>>> ValidateManualAsync(
        long warehouseId, List<WmsPutawayAllocationItem> items, List<WmsPutawayManualAllocation> manual,
        bool onlyNoPallet = false)
    {
        // ① 入参校验
        ValidateManualInput(warehouseId, items, manual);
        var itemMap = items.ToDictionary(i => i.DetailId);
        var manualMap = manual.Where(m => m.Lines.Count > 0).ToDictionary(m => m.DetailId, m => m.Lines);

        // ② 批量预取校验数据（库位、承载、单件重量，各一次查询）+ 命中策略（库位资格口径与自动推荐同源）
        var data = await LoadManualValidationDataAsync(items, manualMap);
        var strategy = await _dispatcher.ResolveAsync(warehouseId, WmsStrategyTypeEnum.Inbound);

        // ②-1 托盘回填：选到有托盘库位时以库位当前托盘为准，避免设备任务再自动建一张托盘
        NormalizeManualContainerCodes(manualMap, data);

        // ②-2 预占护栏：手动选位与自动分配共用「有效预占」口径，被其它未完成任务占用的库位直接拒绝
        await EnsureManualLocationsNotReservedAsync(manualMap, warehouseId);

        // ②-3 无托盘开关护栏：开关打开时手动改过的库位也不得带托盘，避免绕过查询阶段的收窄条件
        if (onlyNoPallet)
            EnsureManualLocationsHaveNoPallet(manualMap, data.Capacities);

        // ③ 逐明细校验并组装分布
        var result = new Dictionary<long, List<WmsPutawayAllocationVo>>();
        foreach (var (detailId, lines) in manualMap)
        {
            // 预览返回全部明细；已分配过的行不属于本次待分配集合，直接跳过
            if (!itemMap.TryGetValue(detailId, out var item)) continue;
            result[detailId] = BuildManualPlan(warehouseId, item, lines, data, strategy);
        }
        return result;
    }

    /// <summary>① 手动选位入参校验：仓库、明细非空，且每条明细都有分配结果</summary>
    private static void ValidateManualInput(
        long warehouseId, List<WmsPutawayAllocationItem> items, List<WmsPutawayManualAllocation> manual)
    {
        if (warehouseId <= 0) throw Oops.Oh("仓库Id不能为空");
        if (items == null || items.Count == 0) throw Oops.Oh("没有待分配的上架明细");
        if (manual == null || manual.All(m => m.Lines.Count == 0)) throw Oops.Oh("请确认库位分配结果");
        var covered = manual.Where(m => m.Lines.Count > 0).Select(m => m.DetailId).ToHashSet();
        if (items.Any(i => !covered.Contains(i.DetailId)))
            throw Oops.Oh("每条上架明细都要有库位分配结果");
    }

    /// <summary>② 校验数据快照：一次批量预取，逐明细复用</summary>
    private sealed record ManualValidationData(
        Dictionary<long, WmsLocation> Locations,
        Dictionary<long, WmsLocationCapacity> Capacities,
        Dictionary<long, decimal> UnitWeights,
        Dictionary<long, string> PalletCodes);

    /// <summary>② 批量预取：目标库位、承载快照、物料单件重量</summary>
    private async Task<ManualValidationData> LoadManualValidationDataAsync(
        List<WmsPutawayAllocationItem> items, Dictionary<long, List<WmsPutawayManualLine>> manualMap)
    {
        var locationIds = manualMap.Values.SelectMany(l => l).Select(l => l.LocationId).Distinct().ToList();
        var locations = (await _locationRep.AsQueryable().Where(l => locationIds.Contains(l.Id)).ToListAsync())
            .ToDictionary(l => l.Id);
        var capacities = await _capacityLoader.LoadAsync(locationIds);
        var unitWeights = await LoadUnitWeightsAsync(items.Select(i => i.SkuId).Distinct().ToList());
        var palletCodes = (await _containerRep.AsQueryable()
                .Where(c => c.CurrentLocationId != null && locationIds.Contains(c.CurrentLocationId!.Value))
                .Select(c => new { c.CurrentLocationId, c.Code })
                .ToListAsync())
            .GroupBy(c => c.CurrentLocationId!.Value)
            .ToDictionary(g => g.Key, g => g.First().Code ?? "");
        return new ManualValidationData(locations, capacities, unitWeights, palletCodes);
    }

    /// <summary>
    /// ②-1 有托盘库位的托盘编码归一：① 库位当前无托盘则沿用提交值 →
    /// ② 当前有托盘且未传编码则自动回填 → ③ 传了但不一致则拒绝，确保设备任务用库位上的真实托盘。
    /// </summary>
    private static void NormalizeManualContainerCodes(
        Dictionary<long, List<WmsPutawayManualLine>> manualMap, ManualValidationData data)
    {
        foreach (var line in manualMap.Values.SelectMany(lines => lines))
        {
            var current = data.PalletCodes.GetValueOrDefault(line.LocationId) ?? "";
            if (string.IsNullOrWhiteSpace(current)) continue;
            var submitted = (line.ContainerCode ?? "").Trim();
            if (string.IsNullOrWhiteSpace(submitted))
            {
                line.ContainerCode = current;
                continue;
            }
            if (!string.Equals(submitted, current.Trim(), StringComparison.OrdinalIgnoreCase))
            {
                var locationCode = data.Locations.TryGetValue(line.LocationId, out var loc)
                    ? loc.Code
                    : line.LocationId.ToString();
                throw Oops.Oh($"库位 {locationCode} 上已有托盘【{current}】，不能改用托盘【{submitted}】");
            }
            line.ContainerCode = current;
        }
    }

    /// <summary>
    /// ②-2 手动选位预占护栏：与自动分配共用「有效预占」口径，选中的库位若正被其它未完成任务占用直接拒绝，
    /// 避免绕过 WmsPutawayLocationQueryService 的排除逻辑造成同一库位双占。
    /// </summary>
    private async Task EnsureManualLocationsNotReservedAsync(
        Dictionary<long, List<WmsPutawayManualLine>> manualMap, long warehouseId)
    {
        var locationIds = manualMap.Values.SelectMany(l => l).Select(l => l.LocationId).Distinct().ToList();
        if (locationIds.Count == 0) return;
        var reservedIds = await _dispatcher.GetActiveReservedLocationIdsAsync(warehouseId,
            WmsLocationReserveType.Inbound, WmsLocationReserveType.Move, WmsLocationReserveType.Count);
        if (reservedIds.Count == 0) return;
        var hit = locationIds.FirstOrDefault(reservedIds.Contains);
        if (hit > 0)
        {
            var code = (await _locationRep.AsQueryable().Where(l => l.Id == hit)
                .Select(l => l.Code).FirstAsync()) ?? hit.ToString();
            throw Oops.Oh($"库位 {code} 正被其它未完成任务占用，不能手动选择上架");
        }
    }

    /// <summary>
    /// ②-3 无托盘一致性校验：开关打开时，手动选中的库位必须没有容器占用。
    /// 【口径】与查询阶段一致，以 WmsLocationCapacity.HasPallet 为准；缺失快照按无托盘处理。
    /// </summary>
    private static void EnsureManualLocationsHaveNoPallet(
        Dictionary<long, List<WmsPutawayManualLine>> manualMap,
        IReadOnlyDictionary<long, WmsLocationCapacity> capacities)
    {
        var hit = manualMap.Values.SelectMany(l => l)
            .Select(l => l.LocationId)
            .Distinct()
            .FirstOrDefault(id => capacities.TryGetValue(id, out var capacity) && capacity.HasPallet);
        if (hit <= 0) return;
        throw Oops.Oh($"库位 {hit} 已有托盘，不能按「仅无托盘库位」上架");
    }

    /// <summary>③ 单条明细的分布校验与组装：③-1 行级校验 → ③-2 逐库位资格/承载校验并组装</summary>
    private static List<WmsPutawayAllocationVo> BuildManualPlan(
        long warehouseId, WmsPutawayAllocationItem item,
        List<WmsPutawayManualLine> lines, ManualValidationData data, WmsStrategy? strategy)
    {
        // ③-1 数量守恒、库位有效、不重复
        ValidateManualLines(item, lines);

        // ③-2 逐库位校验资格与承载，组装分布（共用 VO 组装口径）
        var unitWeight = data.UnitWeights.GetValueOrDefault(item.SkuId);
        var plan = new List<WmsPutawayAllocationVo>();
        foreach (var line in lines)
            plan.Add(BuildManualPlanLine(warehouseId, line, unitWeight, data, strategy));
        return plan;
    }

    /// <summary>③-2 单库位：存在/归属/资格校验 → 承载校验 → VO 组装并扣减快照</summary>
    private static WmsPutawayAllocationVo BuildManualPlanLine(long warehouseId, WmsPutawayManualLine line,
        decimal unitWeight, ManualValidationData data, WmsStrategy? strategy)
    {
        if (!data.Locations.TryGetValue(line.LocationId, out var loc))
            throw Oops.Oh($"目标库位不存在（Id={line.LocationId}）");
        if (loc.WarehouseId != warehouseId) throw Oops.Oh($"目标库位 {loc.Code} 不属于该仓库");

        // 库位资格（状态/缓存位/类型/禁止库区）：与自动推荐同一份口径
        var violation = WmsStrategyLocationFilter.DescribeViolation(loc, strategy);
        if (violation != null) throw Oops.Oh($"库位 {loc.Code} {violation}");

        var capacity = data.Capacities.GetValueOrDefault(loc.Id) ?? new WmsLocationCapacity();
        ValidateLineCapacity(loc.Code, line.Qty, unitWeight, capacity);

        var vo = BuildAllocationVo(loc, line.Qty, unitWeight, capacity, line.ContainerCode);
        capacity.Consume(line.Qty, unitWeight); // 多行共享快照，合计不超重
        return vo;
    }

    /// <summary>承载校验：已满 / 剩余重量 / 剩余件数（与自动推荐「已满」口径同源）</summary>
    private static void ValidateLineCapacity(string locationCode, decimal qty, decimal unitWeight, WmsLocationCapacity capacity)
    {
        if (capacity.IsFull) throw Oops.Oh($"库位 {locationCode} 承重或可放件数已满，不能再上架");
        var weight = qty * unitWeight;
        if (unitWeight > 0 && capacity.RemainWeight >= 0 && weight > capacity.RemainWeight + 0.0001m)
            throw Oops.Oh($"库位 {locationCode} / 托盘剩余承载仅 {capacity.RemainWeight}kg，放不下 {weight}kg");
        if (capacity.RemainQty >= 0 && qty > capacity.RemainQty)
            throw Oops.Oh($"库位 {locationCode} 剩余可放 {capacity.RemainQty} 件，放不下 {qty} 件");
    }

    /// <summary>库位分配 Vo 组装（手动落库与策略切分共用的唯一口径；containerCode 为空时沿用明细原托盘）</summary>
    private static WmsPutawayAllocationVo BuildAllocationVo(WmsLocation loc, decimal qty,
        decimal unitWeight, WmsLocationCapacity capacity, string containerCode = "") => new()
    {
        LocationId = loc.Id,
        LocationCode = loc.Code,
        LocationName = loc.Name ?? "",
        ContainerCode = containerCode ?? "",
        Qty = qty,
        Weight = qty * unitWeight,
        UnitWeight = unitWeight,
        RemainWeight = capacity.RemainWeight,
        RemainCapacity = capacity.RemainQty
    };

    /// <summary>③-1 行级校验：库位已选、数量为正、合计守恒、库位不重复</summary>
    private static void ValidateManualLines(WmsPutawayAllocationItem item, List<WmsPutawayManualLine> lines)
    {
        if (lines.Any(l => l.LocationId <= 0)) throw Oops.Oh($"物料【{item.SkuName}】存在未选择的目标库位");
        if (lines.Any(l => l.Qty <= 0)) throw Oops.Oh($"物料【{item.SkuName}】的分配数量必须大于 0");
        if (lines.Sum(l => l.Qty) != item.Qty)
            throw Oops.Oh($"物料【{item.SkuName}】分配数量合计必须等于上架数量 {item.Qty}");
        if (lines.GroupBy(l => l.LocationId).Any(g => g.Count() > 1))
            throw Oops.Oh($"物料【{item.SkuName}】不能重复选择同一个库位");
    }

    /// <summary>
    /// 按策略顺序从前往后选库位：先尽量装满当前库位，装不下的部分才继续分到下一个（= 下一个托盘）。
    /// 可放件数统一由 WmsLocationCapacity.MaxPlaceableQty 给出（承重与容器件数取更小者），
    /// 与查询阶段承载快照同一口径；分配后 Consume 即时扣减，多行合计不超重。
    /// </summary>
    private static List<WmsPutawayAllocationVo> SplitByWeight(
        WmsPutawayAllocationItem item, decimal unitWeight, List<WmsLocation> candidates,
        Dictionary<long, WmsLocationCapacity> capacities, bool allowEmpty)
    {
        var plan = new List<WmsPutawayAllocationVo>();
        var rest = item.Qty;
        foreach (var loc in candidates)
        {
            if (rest <= 0) break;
            if (!capacities.TryGetValue(loc.Id, out var capacity)) continue;

            var take = Math.Min(rest, capacity.MaxPlaceableQty(unitWeight));
            if (take <= 0) continue; // 多行扣减后已装不下任何一件，继续看下一个
            plan.Add(BuildAllocationVo(loc, take, unitWeight, capacity));
            capacity.Consume(take, unitWeight);
            rest -= take;
        }
        if (rest > 0 && !allowEmpty)
            throw Oops.Oh($"物料【{item.SkuName}】规格【{item.Spec}】共 {item.Qty} 件 / {item.Qty * unitWeight}kg 装不下：按当前策略的候选库位，库位/托盘承载与剩余件数不足，还差 {rest} 件，请调整策略、补充可用库位或核对托盘额定载重");
        return plan;
    }

    /// <summary>批量取物料单件重量（kg）：一次 IN 查询，未维护重量的物料按 0 处理（该维度视为不限）</summary>
    private async Task<Dictionary<long, decimal>> LoadUnitWeightsAsync(List<long> skuIds) =>
        skuIds.Count == 0
            ? new Dictionary<long, decimal>()
            : (await _skuRep.AsQueryable().Where(s => skuIds.Contains(s.Id))
                .Select(s => new { s.Id, s.Weight }).ToListAsync())
                .ToDictionary(s => s.Id, s => s.Weight);
}
