namespace Wms.Application;

/// <summary>
/// 【就近/邻近 · NEAREST】
/// ① 巷道行走代价 AisleWeight 升序（越近越优先）→ ② 低层优先（人工/AGV 取放快）
/// → ③ 剩余承载大的优先（一次放得下更多，少拆托）→ ④ 基础序兜底。
/// AisleWeight 口径集中在 WmsLocationSlot.AisleWeightOf，接入巷道平面图坐标时只改那一处。
/// </summary>
public sealed class NearestInboundStrategy : InboundStrategyBase
{
    public override string Rule => WmsAllocationRule.Nearest;

    /// <summary>① 巷道行走代价升序 → ② 层号升序 → ③ 剩余承重降序（不限视为最大）→ ④ 基类基础序兜底</summary>
    protected override IOrderedEnumerable<WmsLocation> OrderByRule(
        IEnumerable<WmsLocation> pool, WmsInboundStrategyContext context)
        => pool.OrderBy(l => context.SlotOf(l).AisleWeight)
            .ThenBy(l => context.SlotOf(l).LayerNo)
            .ThenByDescending(l => RemainWeightOf(context, l));
}
