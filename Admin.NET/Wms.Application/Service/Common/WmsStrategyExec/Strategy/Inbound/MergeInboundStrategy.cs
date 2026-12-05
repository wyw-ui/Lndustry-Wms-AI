namespace Wms.Application;

/// <summary>
/// 【合并/混放 · MERGE】优先把货并到「已有同物料」的托盘（同品聚拢，出库时少走位）：
/// ① 已有同 SKU 优先；② 同品数量多的更优先集中；
/// ③ 其次已有货的库位，最后才是空位 → ④ 基础序兜底（只排序，不做承载筛选）。
/// </summary>
public sealed class MergeInboundStrategy : InboundStrategyBase
{
    public override string Rule => WmsAllocationRule.Merge;

    /// <summary>① 同品标记 → ② 同品数量 → ③ 已有货优先（空位排后），基础序由基类兜底</summary>
    protected override IOrderedEnumerable<WmsLocation> OrderByRule(
        IEnumerable<WmsLocation> pool, WmsInboundStrategyContext context)
        => pool.OrderByDescending(l => context.LoadOf(l).SameSkuQty > 0 ? 1 : 0)
            .ThenByDescending(l => context.LoadOf(l).SameSkuQty)
            .ThenByDescending(l => context.SlotOf(l).HasStock ? 1 : 0);
}
