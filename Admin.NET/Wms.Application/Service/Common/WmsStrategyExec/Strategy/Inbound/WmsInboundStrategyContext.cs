namespace Wms.Application;

/// <summary>
/// 【入库策略上下文（统一策略上下文 · 入库派生）】请求级与策略级合一：
/// ① 统一查询条件得到的候选库位池；② 占用/承载/托盘三类快照；③ 当前行的物料规格与数量。
/// 逐明细行用 ForItem 做一次轻量 with 派生（纯内存、零 SQL、不重建库位池与快照），
/// 策略只读本上下文，实现全部在 Strategy/Inbound/ 目录，与出库上下文物理隔离。
/// </summary>
public sealed record WmsInboundStrategyContext : WmsStrategyContext
{
    /// <summary>① 候选库位池：统一查询阶段已排除「非本仓库 / 状态不可用 / CACHE 缓存位 / 已满」后的可选库位全集</summary>
    public List<WmsLocation> LocationPool { get; init; } = new();

    /// <summary>② 库位占用快照（两级：库位Id → 物料Id → 在库数量），随池一次预取</summary>
    public IReadOnlyDictionary<long, Dictionary<long, decimal>> LocationSkuQtys { get; init; }
        = new Dictionary<long, Dictionary<long, decimal>>();

    /// <summary>
    /// ② 库位承载快照：由统一查询入口一次预取，用于查询阶段排除已满库位，
    /// 并供库位分布按「可放件数」切分数量（逐行取可扣减副本，多行合计不超重）。
    /// </summary>
    public IReadOnlyDictionary<long, WmsLocationCapacity> LocationCapacities { get; init; }
        = new Dictionary<long, WmsLocationCapacity>();

    /// <summary>② 库位托盘快照（WmsLocationSlotBuilder 一次构建，策略排序与推荐 Vo 共用）</summary>
    public IReadOnlyDictionary<long, WmsLocationSlot> Slots { get; init; }
        = new Dictionary<long, WmsLocationSlot>();

    /// <summary>③ 按当前 SkuId 换算的库位占用（ForItem 时一次构建，逐行复用）</summary>
    public IReadOnlyDictionary<long, WmsLocationLoad> Loads { get; init; }
        = new Dictionary<long, WmsLocationLoad>();

    /// <summary>物料档案缓存（skuId → 实体，null 表示不存在）：同物料只查一次、查不到不重复穿透</summary>
    internal Dictionary<long, WmsItemSku?> SkuCache { get; } = new();

    /// <summary>
    /// 【③ 规格物料数量匹配入口】为一条上架明细派生上下文：只替换物料/数量/档案与逐行占用，
    /// 库位池、三类快照、策略信息全部复用（record with 复制引用，不查库、不重建整池）。
    /// </summary>
    public WmsInboundStrategyContext ForItem(long skuId, decimal qty, WmsItemSku? sku)
        => this with { SkuId = skuId, Qty = qty, Sku = sku, Loads = BuildLoads(skuId) };

    /// <summary>取库位托盘快照（未预取按库位坐标生成空位兜底）</summary>
    public WmsLocationSlot SlotOf(WmsLocation location)
        => Slots.TryGetValue(location.Id, out var slot) ? slot : WmsLocationSlot.Of(location);

    /// <summary>取库位占用（无记录视为空库位）</summary>
    public WmsLocationLoad LoadOf(WmsLocation location)
        => Loads.TryGetValue(location.Id, out var load) ? load : WmsLocationLoad.Empty;

    /// <summary>② 派生入参校验：候选库位池与快照不能为空引用</summary>
    protected override void ValidateCore()
    {
        if (LocationPool == null) throw Oops.Oh("入库候选库位池不能为空");
        if (Slots == null) throw Oops.Oh("库位托盘快照不能为空");
        if (LocationCapacities == null) throw Oops.Oh("库位承载快照不能为空");
    }

    /// <summary>③ 按当前物料把两级占用快照换算成库位占用（一次 O(库位数) 构建，逐策略调用只做字典查找）</summary>
    private Dictionary<long, WmsLocationLoad> BuildLoads(long skuId)
    {
        var loads = new Dictionary<long, WmsLocationLoad>(LocationSkuQtys.Count);
        foreach (var (locationId, skuQtys) in LocationSkuQtys)
        {
            var total = 0m;
            foreach (var qty in skuQtys.Values) total += qty;
            loads[locationId] = new WmsLocationLoad
            {
                TotalQty = total,
                SameSkuQty = skuId > 0 && skuQtys.TryGetValue(skuId, out var same) ? same : 0
            };
        }
        return loads;
    }
}

/// <summary>
/// 【库位托盘快照】一次请求内按库位聚合好的「这个位现在是什么状态」，纯内存、零逐行查询。
/// ① 装载信息：HasPallet / TotalQty / RemainQty / RemainWeight / Specs；
/// ② 位置信息：AisleId / RowNo / ColNo / LayerNo / AisleWeight（就近策略用）。
/// </summary>
public sealed class WmsLocationSlot
{
    /// <summary>库位Id</summary>
    public long LocationId { get; init; }

    /// <summary>该库位是否已有托盘/容器（区分「无托盘空位」与「有托盘但没货」）</summary>
    public bool HasPallet { get; init; }

    /// <summary>该库位现有在库货物总量</summary>
    public decimal TotalQty { get; init; }

    /// <summary>容器剩余可放件数（-1 = 未配上限，不限）</summary>
    public decimal RemainQty { get; init; } = -1;

    /// <summary>剩余可承载重量（kg，-1 = 未配上限，不限）</summary>
    public decimal RemainWeight { get; init; } = -1;

    /// <summary>该库位已有物料的规格集合（属性匹配策略判断同规格托盘）</summary>
    public HashSet<string> Specs { get; init; } = new(StringComparer.OrdinalIgnoreCase);

    /// <summary>所属物理巷道Id</summary>
    public long AisleId { get; init; }

    /// <summary>巷道内排号（未维护记 0）</summary>
    public int RowNo { get; init; }

    /// <summary>巷道内列号（未维护记 0）</summary>
    public int ColNo { get; init; }

    /// <summary>层号（未维护记 0）</summary>
    public int LayerNo { get; init; }

    /// <summary>
    /// 巷道行走代价（越小越近）：当前没有「巷道到入库口距离」配置，
    /// 用库位自身坐标近似 = 排×1000 + 列×10 + 前后位；接入巷道平面图坐标后只需改本方法。
    /// </summary>
    public decimal AisleWeight { get; init; }

    /// <summary>是否已有在库货物</summary>
    public bool HasStock => TotalQty > 0;

    /// <summary>是否为「无托盘 + 无货」的真空位（空库位策略第一档）</summary>
    public bool IsEmpty => !HasPallet && !HasStock;

    /// <summary>按库位坐标算行走代价（就近策略口径，集中在此避免各策略各算一套）</summary>
    public static decimal AisleWeightOf(WmsLocation location)
        => (location.RowNo ?? 0) * 1000m + (location.ColNo ?? 0) * 10m + (location.DepthNo ?? 1);

    /// <summary>上下文未预取到该库位快照时的兜底：只带位置信息，装载信息按空位处理</summary>
    public static WmsLocationSlot Of(WmsLocation location) => new()
    {
        LocationId = location.Id,
        AisleId = location.AisleId,
        RowNo = location.RowNo ?? 0,
        ColNo = location.ColNo ?? 0,
        LayerNo = location.LayerNo ?? 0,
        AisleWeight = AisleWeightOf(location)
    };
}

/// <summary>库位占用快照（用于「合并/混放」等按当前物料判断同品的策略）</summary>
public class WmsLocationLoad
{
    /// <summary>空库位常量（无任何在库装载行）</summary>
    public static readonly WmsLocationLoad Empty = new();

    /// <summary>该库位现有货物总量</summary>
    public decimal TotalQty { get; init; }

    /// <summary>该库位中与本次物料相同的数量</summary>
    public decimal SameSkuQty { get; init; }

    /// <summary>是否已有货</summary>
    public bool HasStock => TotalQty > 0;
}
