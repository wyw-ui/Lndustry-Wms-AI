namespace Wms.Application;

/// <summary>
/// 【波次拣选 · WAVE_BATCH】适合一个波次含多张订单、按库位顺序集中拣货：同库位聚在一起一次走到，减少往返。
/// ① 库位编码聚簇（无库位排最后）→ ② 装载时间升序（同库位内 FIFO）→ ③ Id 兜底（基类）。
/// </summary>
public sealed class WaveBatchOutboundStrategy : OutboundStrategyBase
{
    public override string Rule => WmsAllocationRule.WaveBatch;

    /// <summary>① 库位编码聚簇（无库位排最后）→ ② 装载时间升序 → ③ Id 兜底（基类）</summary>
    protected override IOrderedEnumerable<WmsContainerContent> OrderByRule(
        IEnumerable<WmsContainerContent> rows, WmsOutboundStrategyContext context)
        => rows.OrderBy(r => string.IsNullOrWhiteSpace(r.Location?.Code) ? WmsAllocationSortHelper.EmptyLastKey : r.Location!.Code, StringComparer.Ordinal)
            .ThenBy(WmsAllocationSortHelper.InTime);
}
