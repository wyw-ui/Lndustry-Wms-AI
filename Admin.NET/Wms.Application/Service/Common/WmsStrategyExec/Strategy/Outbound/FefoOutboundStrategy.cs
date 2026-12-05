namespace Wms.Application;

/// <summary>
/// 【先到期先出 · FEFO】适合食品、医药等有保质期行业：效期近的先出，减少报废。
/// ① 批次到期日升序（无到期日/无批次排最后）→ ② 装载时间升序 → ③ Id 兜底（基类）。
/// </summary>
public sealed class FefoOutboundStrategy : OutboundStrategyBase
{
    public override string Rule => WmsAllocationRule.Fefo;

    /// <summary>① 失效日期升序（无日期排最后）→ ② 装载时间升序 → ③ Id 兜底（基类）</summary>
    protected override IOrderedEnumerable<WmsContainerContent> OrderByRule(
        IEnumerable<WmsContainerContent> rows, WmsOutboundStrategyContext context)
        => rows.OrderBy(r => r.Batch?.ExpiryDate ?? DateTime.MaxValue)
            .ThenBy(WmsAllocationSortHelper.InTime);
}
