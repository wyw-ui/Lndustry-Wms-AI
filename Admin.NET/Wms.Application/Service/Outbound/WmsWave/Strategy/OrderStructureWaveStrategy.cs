namespace Wms.Application;

/// <summary>
/// 订单结构分层策略：
/// ① 单品单件/单品多件/多品分别成波；
/// ② structureMode 非 ALL 时只处理指定结构订单；
/// ③ 组内按计划出库时间升序，最后交给基类按订单数/数量切波。
/// </summary>
public sealed class OrderStructureWaveStrategy : WmsWaveStrategyBase
{
    public override string Rule => WmsWaveRule.OrderStructure;

    protected override IEnumerable<WmsWaveGroup> BuildGroups(WmsWaveStrategyContext context)
    {
        // ① 结构模式过滤：非 ALL 时只保留一种订单结构
        var candidates = FilterByMode(context.Candidates, context.RuleParams.StructureMode);
        if (candidates.Count == 0) yield break;

        // ② 按结构类型分组，组内稳定排序
        foreach (var group in candidates.GroupBy(WaveOrderFeatureHelper.GetStructureType).OrderBy(g => g.Key))
        {
            yield return new WmsWaveGroup
            {
                GroupKey = $"STRUCT:{group.Key}",
                OrderIds = WaveOrderFeatureHelper.OrderByStable(group).Select(o => o.Id).ToList()
            };
        }
    }

    /// <summary>非 ALL 模式只返回指定结构；空值由参数解析阶段统一规范为 ALL。</summary>
    private static List<WmsOutboundOrder> FilterByMode(List<WmsOutboundOrder> orders, string mode)
    {
        var normalized = WmsWaveStructureMode.Normalize(mode);
        return normalized == WmsWaveStructureMode.All
            ? orders
            : orders.Where(o => WaveOrderFeatureHelper.GetStructureType(o) == normalized).ToList();
    }
}
