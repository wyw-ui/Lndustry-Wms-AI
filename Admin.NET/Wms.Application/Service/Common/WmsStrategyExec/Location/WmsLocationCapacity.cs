namespace Wms.Application;

/// <summary>
/// 【库位可承载快照】一次请求内某个库位「还能放多少」的快照。
/// 三个量统一约定：≥ 0 = 有上限；-1 = 未配上限（不限）。
/// 推荐与分配共用同一份快照，避免出现「推荐列表里有这个库位、库位分布却分不进去」：
///   ① WmsInboundStrategyExecutor 在查询阶段按 <see cref="IsFull"/> 排除已满库位；
///   ② WmsPutawayAllocationService 按 <see cref="MaxPlaceableQty"/> 切分数量并即时扣减。
/// </summary>
public sealed class WmsLocationCapacity
{
    /// <summary>库位最大承重（kg，-1 = 未配上限）</summary>
    public decimal MaxWeight { get; set; } = -1;

    /// <summary>剩余可承载重量（kg，取库位承重与托盘载重中更严者，-1 = 不限）</summary>
    public decimal RemainWeight { get; set; } = -1;

    /// <summary>容器剩余可放件数（-1 = 不限）</summary>
    public decimal RemainQty { get; set; } = -1;

    /// <summary>该库位是否已有托盘/容器（空库位策略区分「无托盘空位」与「有托盘无货」）</summary>
    public bool HasPallet { get; set; }

    /// <summary>该库位托盘中物料重量和（kg）= Σ(装载行数量 × 物料单件重量)</summary>
    public decimal UsedWeight { get; set; }

    /// <summary>
    /// 【已满唯一口径】满足任一条件即视为已满（查询阶段据此排除，推荐列表与库位分布同口径）：
    ///   ① 库位配了最大承重（MaxWeight ≥ 0）且托盘中物料重量和已达标；
    ///   ② 剩余可承载重量为 0 —— 库位承重或托盘额定载重已用尽，
    ///      覆盖「库位未配 MaxWeight（-1）但托盘已满载」的情形（托盘载重经 RemainWeight 生效）；
    ///   ③ 容器剩余可放件数为 0 —— 容器 MaxUnitQty 已装满。
    /// 两个「剩余」维度为 -1 表示未配上限，永不算满。
    /// </summary>
    public bool IsFull => (MaxWeight >= 0 && UsedWeight >= MaxWeight) || RemainWeight == 0 || RemainQty == 0;

    /// <summary>
    /// 按物料单件重量算「当前最多还能放几件」：
    /// 承重可放件数 = ⌊剩余承载 / 单件重量⌋，件数上限 = 容器剩余可放件数，取更小者。
    /// 单件重量未维护（0）或对应维度未配上限（-1）时该维度视为不限。
    /// </summary>
    public decimal MaxPlaceableQty(decimal unitWeight)
    {
        var byWeight = unitWeight > 0 && RemainWeight >= 0
            ? Math.Floor(RemainWeight / unitWeight)
            : decimal.MaxValue;
        var byQty = RemainQty < 0 ? decimal.MaxValue : RemainQty;
        return Math.Min(byWeight, byQty);
    }

    /// <summary>分配 qty 件后即时扣减剩余承载与剩余件数（多行共享快照，保证合计不超）</summary>
    public void Consume(decimal qty, decimal unitWeight)
    {
        if (RemainWeight >= 0) RemainWeight -= qty * unitWeight;
        if (RemainQty >= 0) RemainQty -= qty;
    }

    /// <summary>复制一份可独立扣减的快照：推荐过滤用原快照，数量切分用副本，两者互不干扰</summary>
    public WmsLocationCapacity Clone() => (WmsLocationCapacity)MemberwiseClone();
}

/// <summary>
/// 【库位快照 · 一次批量取回】入库上下文构建需要的三份只读数据：
///   ① 承载快照（查询阶段排除已满、分配阶段按可放件数切分）；
///   ② 库位占用快照（库位Id → 物料Id → 在库数量，合并/属性匹配策略用）；
///   ③ 物料档案（规格/单位/重量，同批物料一次查齐，避免逐行穿透）。
/// 三者由同一次装载行查询派生，保证「已用重量」与「占用数量」永远同源。
/// </summary>
public sealed record WmsLocationSnapshot(
    Dictionary<long, WmsLocationCapacity> Capacities,
    Dictionary<long, Dictionary<long, decimal>> LocationSkuQtys,
    Dictionary<long, WmsItemSku> SkuArchive);

/// <summary>
/// 【库位承载装载器】批量预取「库位承重 / 已有装载重量 / 容器剩余件数 / 托盘额定载重」，
/// 组装成 WmsLocationCapacity 字典；同时把「装载行快照 + 物料档案」一次取回，供入库上下文共用。
/// 查询统一是「Id 集合 IN 一次批量 + 内存聚合」，不按库位逐条查。
/// </summary>
public class WmsLocationCapacityLoader : ITransient
{
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    private readonly SqlSugarRepository<WmsContainer> _containerRep;
    private readonly SqlSugarRepository<WmsItemSku> _skuRep;

    public WmsLocationCapacityLoader(
        SqlSugarRepository<WmsLocation> locationRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        SqlSugarRepository<WmsContainer> containerRep,
        SqlSugarRepository<WmsItemSku> skuRep)
    {
        _locationRep = locationRep;
        _contentRep = contentRep;
        _containerRep = containerRep;
        _skuRep = skuRep;
    }

    /// <summary>
    /// 【入库上下文入口】用已加载的候选库位池构建整池快照：
    /// 承重直接复用池内 MaxWeight（不再重复查库位表），装载行与物料档案各只查一次，
    /// 一次产出「承载快照 + 库位占用快照 + 物料档案」，消灭原先重复的两条装载行查询与一条物料查询。
    /// </summary>
    public async Task<WmsLocationSnapshot> LoadSnapshotAsync(IReadOnlyList<WmsLocation> pool)
    {
        if (pool == null) throw Oops.Oh("候选库位集合不能为空");

        // 同一库位重复出现时取第一条（池来自库位表，Id 天然唯一，这里只做防御）
        var maxWeights = pool.GroupBy(l => l.Id)
            .ToDictionary(g => g.Key, g => g.First().MaxWeight ?? -1);
        return await LoadCoreAsync(maxWeights);
    }

    /// <summary>
    /// 【手动选位入口】只有库位Id、没有实体时走这里：按 Id 批量取承重后构建承载快照。
    /// 与入库上下文入口共用同一套计算，保证手动校验与策略分配的承载口径一致。
    /// </summary>
    /// <param name="locationIds">待校验的库位Id集合（去重后查询）</param>
    public async Task<Dictionary<long, WmsLocationCapacity>> LoadAsync(List<long> locationIds)
    {
        var ids = ValidateLocationIds(locationIds);
        if (ids.Count == 0) return new Dictionary<long, WmsLocationCapacity>();
        return (await LoadCoreAsync(await LoadLocationMaxWeightsAsync(ids))).Capacities;
    }

    /// <summary>
    /// 构建步骤（每步一个职责单一的小方法）：
    ///   ① 为每个库位建一份空快照并写入承重上限（-1 = 不限）；
    ///   ② 装载行与物料档案各一次批量取回（已用重量、库位占用、规格匹配共源）；
    ///   ③ 容器一次批量取回（剩余件数与托盘载重共用）；
    ///   ④ 依次扣减已用重量、写入容器剩余件数、与托盘剩余载重取更严者；
    ///   ⑤ 汇总成快照返回。
    /// </summary>
    private async Task<WmsLocationSnapshot> LoadCoreAsync(Dictionary<long, decimal> maxWeights)
    {
        var ids = maxWeights.Keys.ToList();
        var capacities = ids.ToDictionary(id => id, _ => new WmsLocationCapacity());
        if (ids.Count == 0)
            return new WmsLocationSnapshot(capacities, new Dictionary<long, Dictionary<long, decimal>>(),
                new Dictionary<long, WmsItemSku>());

        // ① 库位最大承重：null（未配置）记 -1 = 不限，同时初始化剩余承重
        ApplyLocationMaxWeight(capacities, maxWeights);

        // ② 装载行 + 物料档案：同时供「已用重量」「库位占用」「规格匹配」使用
        var contents = await LoadContentRowsAsync(ids);
        var skuArchive = await LoadSkuArchiveAsync(contents);

        // ③ 容器行：剩余可放件数与托盘额定载重共用同一次查询
        var containers = await LoadContainersAsync(ids);

        // ④ 承载计算（顺序与旧实现一致，保证同一份数据算出的数值不变）
        var usedWeights = SumUsedWeight(contents, skuArchive);
        ApplyUsedWeight(capacities, usedWeights);
        ApplyContainerQty(capacities, containers);
        ApplyPalletLoad(capacities, containers, usedWeights,
            await WmsPalletLoadHelper.StandardLoadWeightAsync(_containerRep));

        // ⑤ 汇总：承载快照 + 占用快照 + 物料档案
        return new WmsLocationSnapshot(capacities, BuildLocationSkuQtys(contents), skuArchive);
    }

    /// <summary>① 入参校验：Id 集合非空，去重后返回（空集合允许，表示无候选库位）</summary>
    private static List<long> ValidateLocationIds(List<long> locationIds)
        => (locationIds ?? throw Oops.Oh("候选库位Id集合不能为空")).Distinct().ToList();

    /// <summary>①' 手动入口的库位承重：一次 IN 查询，null 记 -1 = 不限</summary>
    private async Task<Dictionary<long, decimal>> LoadLocationMaxWeightsAsync(List<long> ids)
    {
        var rows = await _locationRep.AsQueryable()
            .Where(l => ids.Contains(l.Id))
            .Select(l => new { l.Id, l.MaxWeight })
            .ToListAsync();
        return rows.ToDictionary(row => row.Id, row => row.MaxWeight ?? -1);
    }

    /// <summary>① 写入库位最大承重并把剩余承重初始化成同一数值</summary>
    private static void ApplyLocationMaxWeight(
        Dictionary<long, WmsLocationCapacity> capacities, Dictionary<long, decimal> maxWeights)
    {
        foreach (var (locationId, maxWeight) in maxWeights)
        {
            if (!capacities.TryGetValue(locationId, out var capacity)) continue;
            capacity.MaxWeight = maxWeight;
            capacity.RemainWeight = maxWeight;
        }
    }

    /// <summary>② 装载行投影（一次查询同时供已用重量、库位占用与规格匹配使用）</summary>
    private sealed record ContentRow(long LocationId, long SkuId, decimal Quantity);

    /// <summary>② 一次加载候选库位的装载行：只取三列、内存聚合，已清空行不计入</summary>
    private async Task<List<ContentRow>> LoadContentRowsAsync(List<long> ids)
    {
        var rows = await _contentRep.AsQueryable()
            .Where(c => c.LocationId != null && ids.Contains(c.LocationId.Value)
                && c.Status != WmsContainerContentStatusEnum.Cleared)
            .Select(c => new { c.LocationId, c.SkuId, c.Quantity })
            .ToListAsync();
        return rows.Select(r => new ContentRow(r.LocationId!.Value, r.SkuId, r.Quantity)).ToList();
    }

    /// <summary>② 在库物料档案一次批量预取（规格/单位/重量），避免逐明细行按 skuId 单查</summary>
    private async Task<Dictionary<long, WmsItemSku>> LoadSkuArchiveAsync(List<ContentRow> contents)
    {
        var skuIds = contents.Select(c => c.SkuId).Distinct().ToList();
        if (skuIds.Count == 0) return new Dictionary<long, WmsItemSku>();
        var rows = await _skuRep.AsQueryable().Where(s => skuIds.Contains(s.Id)).ToListAsync();
        return rows.ToDictionary(s => s.Id);
    }

    /// <summary>② 库位已用重量：装载行数量 × 物料单件重量（物料未维护重量按 0 计）</summary>
    private static Dictionary<long, decimal> SumUsedWeight(
        List<ContentRow> contents, Dictionary<long, WmsItemSku> skuArchive)
        => contents.GroupBy(c => c.LocationId).ToDictionary(
            g => g.Key,
            g => g.Sum(c => c.Quantity * (skuArchive.TryGetValue(c.SkuId, out var sku) ? sku.Weight : 0)));

    /// <summary>② 库位占用快照：库位Id → 物料Id → 在库数量（合并/属性匹配策略判断同品同规格）</summary>
    private static Dictionary<long, Dictionary<long, decimal>> BuildLocationSkuQtys(List<ContentRow> contents)
        => contents.GroupBy(c => c.LocationId).ToDictionary(
            g => g.Key,
            g => g.GroupBy(c => c.SkuId).ToDictionary(s => s.Key, s => s.Sum(c => c.Quantity)));

    /// <summary>③' 从剩余承重中扣掉已有装载重量（未配上限 -1 保持不限）</summary>
    private static void ApplyUsedWeight(
        Dictionary<long, WmsLocationCapacity> capacities, Dictionary<long, decimal> usedWeights)
    {
        foreach (var (locationId, used) in usedWeights)
        {
            if (!capacities.TryGetValue(locationId, out var capacity)) continue;
            capacity.UsedWeight = used;
            if (capacity.RemainWeight >= 0) capacity.RemainWeight = Math.Max(0, capacity.RemainWeight - used);
        }
    }

    /// <summary>容器行投影（一次查询同时供 ④ 剩余件数与 ⑤ 托盘载重使用，避免重复查表）</summary>
    private sealed record ContainerRow(long LocationId, decimal? MaxUnitQty, decimal? CurrentUnitQty, decimal LoadWeight);

    /// <summary>④/⑤ 数据准备：按候选库位Id批量取容器三个字段</summary>
    private async Task<List<ContainerRow>> LoadContainersAsync(List<long> ids)
    {
        var rows = await _containerRep.AsQueryable()
            .Where(c => c.CurrentLocationId != null && ids.Contains(c.CurrentLocationId.Value))
            .Select(c => new { c.CurrentLocationId, c.MaxUnitQty, c.CurrentUnitQty, c.LoadWeight })
            .ToListAsync();
        return rows.Select(r => new ContainerRow(
            r.CurrentLocationId!.Value, r.MaxUnitQty, r.CurrentUnitQty, r.LoadWeight)).ToList();
    }

    /// <summary>④ 标记已有托盘 + 容器剩余可放件数：MaxUnitQty 合计 > 0 才设上限，未维护保持 -1（不限）</summary>
    private static void ApplyContainerQty(
        Dictionary<long, WmsLocationCapacity> capacities, List<ContainerRow> containers)
    {
        foreach (var group in containers.GroupBy(c => c.LocationId))
        {
            if (!capacities.TryGetValue(group.Key, out var capacity)) continue;
            capacity.HasPallet = true;
            var max = group.Sum(c => c.MaxUnitQty ?? 0);
            if (max > 0)
                capacity.RemainQty = Math.Max(0, max - group.Sum(c => c.CurrentUnitQty ?? 0));
        }
    }

    /// <summary>
    /// ⑤ 托盘额定载重：取「库位剩余承重」与「托盘剩余载重」中更严者。
    /// 空库位（上架时才会自动建托盘）用仓库标准托盘载重，口径与 CreatePutawayDeviceTaskAsync 新建托盘一致；
    /// 历史同库位多托盘取最严的一份；LoadWeight ≤ 0 视为未维护、不限制。
    /// </summary>
    private static void ApplyPalletLoad(
        Dictionary<long, WmsLocationCapacity> capacities, List<ContainerRow> containers,
        Dictionary<long, decimal> usedWeights, decimal standard)
    {
        var palletLoad = capacities.Keys.ToDictionary(id => id, _ => standard);
        foreach (var group in containers.GroupBy(c => c.LocationId))
        {
            if (!palletLoad.ContainsKey(group.Key)) continue;
            var configured = group.Where(c => c.LoadWeight > 0).Select(c => c.LoadWeight).ToList();
            if (configured.Count > 0) palletLoad[group.Key] = configured.Min();
        }

        foreach (var (id, capacity) in capacities)
        {
            if (palletLoad[id] <= 0) continue;
            var remain = Math.Max(0, palletLoad[id] - usedWeights.GetValueOrDefault(id));
            if (capacity.RemainWeight < 0 || remain < capacity.RemainWeight) capacity.RemainWeight = remain;
        }
    }
}
