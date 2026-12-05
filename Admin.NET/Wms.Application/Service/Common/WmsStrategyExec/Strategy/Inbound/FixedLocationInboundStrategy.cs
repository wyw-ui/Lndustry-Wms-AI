namespace Wms.Application;

/// <summary>
/// 【固定库位 · FIXED_LOCATION】按「排 → 列 → 层 → 编码」确定性落位，
/// 同一物料每次都命中同一个库位，便于固定货位管理与人工记忆。
/// 【说明】当前库内没有「SKU↔库位」绑定表，用基础序模拟固定库位；
///   将来加绑定表时只改本类的 OrderByRule（先取绑定库位），上层与策略表都不用动。
/// </summary>
public sealed class FixedLocationInboundStrategy : InboundStrategyBase
{
    public override string Rule => WmsAllocationRule.FixedLocation;

    /// <summary>① 不叠加规则键，恒等序直接交基类基础序（排→列→层→编码→Id）兜底，固定即坐标确定性</summary>
    protected override IOrderedEnumerable<WmsLocation> OrderByRule(
        IEnumerable<WmsLocation> pool, WmsInboundStrategyContext context)
        => NoRuleOrder(pool);
}
