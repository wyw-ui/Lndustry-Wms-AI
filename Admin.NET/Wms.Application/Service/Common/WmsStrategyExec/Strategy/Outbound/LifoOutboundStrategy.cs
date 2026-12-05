namespace Wms.Application;

/// <summary>
/// 【后进先出 · LIFO】最新入库的托盘先出，适合堆叠存放场景。
/// ① 装载时间降序 → ② Id 降序（同时间后建先出）→ ③ Id 兜底（基类，Id 唯一时不生效）。
/// </summary>
public sealed class LifoOutboundStrategy : OutboundStrategyBase
{
    public override string Rule => WmsAllocationRule.Lifo;

    /// <summary>① 装载时间降序（最新入库先出）→ ② Id 降序：同装载时间时后建的装载行先出。
    /// Id 唯一，故基类 Sort 的 Id 升序兜底在此不生效，仅在装载时间也相同时才有意义。</summary>
    protected override IOrderedEnumerable<WmsContainerContent> OrderByRule(
        IEnumerable<WmsContainerContent> rows, WmsOutboundStrategyContext context)
        => rows.OrderByDescending(WmsAllocationSortHelper.InTime)
            .ThenByDescending(r => r.Id);
}
