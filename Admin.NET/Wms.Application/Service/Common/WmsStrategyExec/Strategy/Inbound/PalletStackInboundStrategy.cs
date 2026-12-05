namespace Wms.Application;

/// <summary>
/// 【托盘/散堆 · PALLET_STACK】整托上架优先托盘位 PALLET → 箱位 BOX → 地堆 FLOOR → 其它，
/// 避免整托货被拆到地堆；同类型内再走基类基础序（可用状态 → 排/列/层 → 编码 → Id）。
/// </summary>
public sealed class PalletStackInboundStrategy : InboundStrategyBase
{
    public override string Rule => WmsAllocationRule.PalletStack;

    /// <summary>① 库位类型档位（PALLET → BOX → FLOOR → 其它）→ ② 同类型走基类基础序兜底</summary>
    protected override IOrderedEnumerable<WmsLocation> OrderByRule(
        IEnumerable<WmsLocation> pool, WmsInboundStrategyContext context)
        => pool.OrderBy(l => l.LocationType switch
        {
            WmsLocationType.Pallet => 0,
            WmsLocationType.Box => 1,
            WmsLocationType.Floor => 2,
            _ => 3
        });
}
