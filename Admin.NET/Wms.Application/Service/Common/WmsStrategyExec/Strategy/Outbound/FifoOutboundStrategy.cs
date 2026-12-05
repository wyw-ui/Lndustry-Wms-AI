namespace Wms.Application;

/// <summary>
/// 【先进先出 · FIFO】先入库的托盘先出。
/// ① 装载时间升序（空时间视为最早）→ ② Id 兜底（基类）。
/// </summary>
public sealed class FifoOutboundStrategy : OutboundStrategyBase
{
    public override string Rule => WmsAllocationRule.Fifo;

    /// <summary>① 装载时间升序（空时间视为最早）→ ② Id 兜底（基类）</summary>
    protected override IOrderedEnumerable<WmsContainerContent> OrderByRule(
        IEnumerable<WmsContainerContent> rows, WmsOutboundStrategyContext context)
        => rows.OrderBy(WmsAllocationSortHelper.InTime);
}
