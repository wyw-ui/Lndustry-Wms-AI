namespace Wms.Application;

/// <summary>
/// 【整托优先 · PALLET_FIRST（系统默认出库规则）】
/// ① 单个托盘可用量已够本明细需求的行优先（一次任务出完）；
/// ② 多个够用托盘按先进先出；③ 没有整托满足时按可用量降序，为「最少组合」提供主序。
/// 【分工】所有出库规则共用的「整托满足组优先 + 不足组最少组合」由
///   WmsOutboundStrategyExecutor.ApplyLeastTasks 统一叠加，本类只负责规则自身口径。
/// </summary>
public sealed class PalletFirstOutboundStrategy : OutboundStrategyBase
{
    public override string Rule => WmsAllocationRule.PalletFirst;

    /// <summary>① 整托满足（本行可用量≥需求）→ ② 装载时间升序 → ③ 可用量降序 → ④ Id 兜底（基类）</summary>
    protected override IOrderedEnumerable<WmsContainerContent> OrderByRule(
        IEnumerable<WmsContainerContent> rows, WmsOutboundStrategyContext context)
        => rows.OrderBy(r => r.Quantity - r.LockedQuantity >= context.NeedQty ? 0 : 1)
            .ThenBy(WmsAllocationSortHelper.InTime)
            .ThenByDescending(r => r.Quantity - r.LockedQuantity);
}
