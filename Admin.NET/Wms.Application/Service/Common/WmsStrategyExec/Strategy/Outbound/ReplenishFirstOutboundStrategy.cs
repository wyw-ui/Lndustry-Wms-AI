namespace Wms.Application;

/// <summary>
/// 【补货/清空优先 · REPLENISH_FIRST】适合货位紧张、需快速清空零散库存的仓库：
/// 先把尾货清空腾出货位/托盘。
/// ① 剩余可用量升序 → ② 装载时间升序（FIFO）→ ③ Id 兜底（基类）。
/// </summary>
public sealed class ReplenishFirstOutboundStrategy : OutboundStrategyBase
{
    public override string Rule => WmsAllocationRule.ReplenishFirst;

    /// <summary>① 剩余可用量升序 → ② 装载时间升序 → ③ Id 兜底（基类）</summary>
    protected override IOrderedEnumerable<WmsContainerContent> OrderByRule(
        IEnumerable<WmsContainerContent> rows, WmsOutboundStrategyContext context)
        => rows.OrderBy(r => r.Quantity - r.LockedQuantity)
            .ThenBy(WmsAllocationSortHelper.InTime);
}
