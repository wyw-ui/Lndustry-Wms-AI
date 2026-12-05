namespace Wms.Application;

/// <summary>
/// 客户（收货方）聚合：同客户出库单相邻成波，便于同客户集中拣货复核。
/// ① 客户名升序（空值最后）→ ② 计划出库时间 → ③ Id → ④ 基类容量切分。
/// </summary>
public sealed class CustomerWaveStrategy : WmsWaveStrategyBase
{
    public override string Rule => WmsWaveRule.Customer;

    protected override IEnumerable<WmsWaveGroup> BuildGroups(WmsWaveStrategyContext context)
    {
        return context.Candidates
            .GroupBy(o => string.IsNullOrWhiteSpace(o.MerchantName) ? "\uffff" : o.MerchantName)
            .OrderBy(g => g.Key)
            .Select(g => new WmsWaveGroup
            {
                GroupKey = g.Key == "\uffff" ? "未维护客户" : g.Key,
                OrderIds = g.OrderBy(o => o.PlanTime ?? o.CreateTime).ThenBy(o => o.Id).Select(o => o.Id).ToList()
            });
    }
}
