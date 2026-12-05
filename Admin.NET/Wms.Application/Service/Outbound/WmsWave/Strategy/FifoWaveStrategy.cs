namespace Wms.Application;

/// <summary>先进先出：全部候选出库单按计划出库时间升序成波。① 计划时间 → ② 创建时间 → ③ Id → ④ 基类容量切分。</summary>
public sealed class FifoWaveStrategy : WmsWaveStrategyBase
{
    public override string Rule => WmsWaveRule.Fifo;

    protected override IEnumerable<WmsWaveGroup> BuildGroups(WmsWaveStrategyContext context)
    {
        yield return new WmsWaveGroup
        {
            GroupKey = "FIFO",
            OrderIds = context.Candidates
                .OrderBy(o => o.PlanTime ?? o.CreateTime)
                .ThenBy(o => o.CreateTime)
                .ThenBy(o => o.Id)
                .Select(o => o.Id)
                .ToList()
        };
    }
}
