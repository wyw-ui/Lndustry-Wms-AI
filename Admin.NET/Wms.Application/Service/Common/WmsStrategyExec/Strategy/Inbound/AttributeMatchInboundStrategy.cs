namespace Wms.Application;

/// <summary>
/// 【属性匹配 · ATTRIBUTE_MATCH】优先「同规格托盘」，再按物料属性匹配库位类型与承重：
/// ① 该库位已有物料规格与待上架物料一致（同规格托盘）优先；
/// ② 库位类型与物料单位/包装匹配（托/箱 → PALLET/BOX，其余 → FLOOR）；
/// ③ 承重满足（库位 MaxWeight 覆盖本次总重）优先；
/// ④ 基础序兜底。
/// 【说明】当前物料档案只有 Weight/Spec/Unit，温层/危险品等属性未建模；
///   新增属性后只需在本类加一个匹配键，上层与策略表都不用动。
/// </summary>
public sealed class AttributeMatchInboundStrategy : InboundStrategyBase
{
    public override string Rule => WmsAllocationRule.AttributeMatch;

    /// <summary>① 同规格托盘优先 → ② 单位/类型匹配 → ③ 承重满足 → ④ 基类基础序兜底</summary>
    protected override IOrderedEnumerable<WmsLocation> OrderByRule(
        IEnumerable<WmsLocation> pool, WmsInboundStrategyContext context)
        => pool.OrderBy(l => SpecRank(context, l))
            .ThenBy(l => TypeRank(l.LocationType, context.Sku?.Unit ?? ""))
            .ThenBy(l => FitsWeight(context, l) ? 0 : 1);

    /// <summary>① 同规格托盘优先；物料未维护规格时不做区分，统一走后续键（规格取基类 SkuSpec 口径）</summary>
    private static int SpecRank(WmsInboundStrategyContext context, WmsLocation location)
    {
        var spec = context.SkuSpec;
        if (string.IsNullOrWhiteSpace(spec)) return 1;
        return context.SlotOf(location).Specs.Contains(spec) ? 0 : 1;
    }

    /// <summary>② 单位匹配度：托盘/箱单位优先 PALLET/BOX，其余优先 FLOOR（散堆）</summary>
    private static int TypeRank(string locationType, string unit)
    {
        var palletUnit = unit.Contains("托") || unit.Contains("箱");
        return palletUnit
            ? locationType switch { WmsLocationType.Pallet => 0, WmsLocationType.Box => 1, _ => 2 }
            : locationType switch { WmsLocationType.Floor => 0, WmsLocationType.Pallet => 1, _ => 2 };
    }

    /// <summary>③ 库位是否满足承重：未配 MaxWeight 视为不限；未维护单件重量视为满足</summary>
    private static bool FitsWeight(WmsInboundStrategyContext context, WmsLocation location)
    {
        var qty = context.Qty <= 0 ? 1 : context.Qty;
        var totalWeight = context.UnitWeight * qty;
        return location.MaxWeight == null || totalWeight <= 0 || totalWeight <= location.MaxWeight.Value;
    }
}
