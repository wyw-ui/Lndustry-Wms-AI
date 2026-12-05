namespace Wms.Application;

/// <summary>
/// 波次订单特征计算helper：① 只做内存计算；② 为订单结构/SKU重合策略提供统一口径；
/// ③ 物料规格口径固定为 SkuId，Spec文本仅展示，不作为业务分组键。
/// </summary>
public static class WaveOrderFeatureHelper
{
    /// <summary>① 取订单物料规格集合：SkuId去重，&lt;=0 的脏数据忽略。</summary>
    public static HashSet<long> GetSkuIds(WmsOutboundOrder order)
        => (order?.Details ?? new())
            .Where(d => d.SkuId > 0)
            .Select(d => d.SkuId)
            .ToHashSet();

    /// <summary>② 汇总订单应收数量：容量切分和结构分层统一使用 ExpectQty。</summary>
    public static decimal GetTotalQty(WmsOutboundOrder order)
        => (order?.Details ?? new()).Sum(d => d.ExpectQty);

    /// <summary>
    /// ③ 判定订单结构：单品单件/单品多件/多品/无明细。
    /// 同一SKU多行明细先按SkuId去重，再按 ExpectQty 合计判断件数。
    /// </summary>
    public static string GetStructureType(WmsOutboundOrder order)
    {
        var skuIds = GetSkuIds(order);
        if (skuIds.Count == 0) return "NONE";
        if (skuIds.Count > 1) return WmsWaveStructureMode.MultiSku;

        return GetTotalQty(order) <= 1m
            ? WmsWaveStructureMode.SingleOne
            : WmsWaveStructureMode.SingleMulti;
    }

    /// <summary>
    /// ④ 取代表SKU：按应收数量汇总取最大SKU，数量相同取较小SkuId，保证分组键稳定。
    /// 用于新波次命名（SKU:{SkuId}），不改变“有任意相同SkuId即同波”的聚合口径。
    /// </summary>
    public static long GetDominantSkuId(IEnumerable<WmsOutboundOrder> orders)
        => (orders ?? Enumerable.Empty<WmsOutboundOrder>())
            .SelectMany(o => o.Details ?? new())
            .Where(d => d.SkuId > 0)
            .GroupBy(d => d.SkuId)
            .Select(g => new { SkuId = g.Key, Qty = g.Sum(d => d.ExpectQty) })
            .OrderByDescending(x => x.Qty)
            .ThenBy(x => x.SkuId)
            .Select(x => x.SkuId)
            .FirstOrDefault();

    /// <summary>⑤ 统一排序：计划出库时间 → 创建时间 → Id，保证分组结果稳定。</summary>
    public static IOrderedEnumerable<WmsOutboundOrder> OrderByStable(IEnumerable<WmsOutboundOrder> orders)
        => orders.OrderBy(o => o.PlanTime ?? o.CreateTime)
            .ThenBy(o => o.CreateTime)
            .ThenBy(o => o.Id);
}
