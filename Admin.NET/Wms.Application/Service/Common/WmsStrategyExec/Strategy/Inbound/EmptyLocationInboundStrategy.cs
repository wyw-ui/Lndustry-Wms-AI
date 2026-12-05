namespace Wms.Application;

/// <summary>
/// 【空库位优先 · EMPTY_LOCATION（系统默认入库规则）】
/// ① 无托盘的真空位 → ② 有托盘但没装货 → ③ 已有货的未满库位。
/// 已满库位（承重/件数任一维度无余量）已在查询阶段排除，本策略只按空位档位排序，不做任何筛选；
/// 优先把货放到全新空位，避免同库位混放多品；空位用尽再复用未满托盘。
/// 数据来源：库位托盘快照 WmsLocationSlot（一次上下文级预取，策略内零查询）。
/// </summary>
public sealed class EmptyLocationInboundStrategy : InboundStrategyBase
{
    public override string Rule => WmsAllocationRule.EmptyLocation;

    /// <summary>① 空位档位升序（真空位→有托无货→已有货）→ ② 剩余可放件数降序（不限视为最大）→ ③ 基类基础序兜底</summary>
    protected override IOrderedEnumerable<WmsLocation> OrderByRule(
        IEnumerable<WmsLocation> pool, WmsInboundStrategyContext context)
        => pool.OrderBy(l => EmptyRank(context.SlotOf(l)))
            .ThenByDescending(l => RemainQtyOf(context, l));

    /// <summary>空位档位：0 无托盘空位 / 1 有托盘无货 / 2 已有货的未满库位</summary>
    private static int EmptyRank(WmsLocationSlot slot)
        => slot.IsEmpty ? 0 : slot.HasStock ? 2 : 1;
}
