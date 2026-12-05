namespace Wms.Application;

/// <summary>
/// SKU重合聚合策略：
/// ① 物料规格口径为 SkuId；
/// ② 候选订单之间只要有任意相同 SkuId，即聚合到同一分组；
/// ③ 分组优先匹配已有未下发自动波次（与波次已有 SkuId 有交集），命中则设置 TargetWaveId；
/// ④ 未命中现有波次的分组按代表SKU命名，便于后续订单继续追加。
/// ⑤ 策略只做内存计算，不查库、不落库。
/// </summary>
public sealed class SkuOverlapWaveStrategy : WmsWaveStrategyBase
{
    public override string Rule => WmsWaveRule.SkuOverlap;

    protected override IEnumerable<WmsWaveGroup> BuildGroups(WmsWaveStrategyContext context)
    {
        // ① 候选订单按 SkuId 交集合并成组
        var groups = BuildCandidateGroups(context.Candidates);

        // ② 每组尝试命中现有自动波次；命中后交给执行层按 TargetWaveId 追加
        foreach (var group in groups)
        {
            var groupSkuIds = CollectSkuIds(context.Candidates, group.OrderIds);
            group.TargetWaveId = FindBestOpenWave(groupSkuIds, context.OpenWaveSkuIndexes);
            yield return group;
        }
    }

    /// <summary>
    /// 构建候选分组：① 按稳定顺序取种子单 → ② 合并所有与当前SKU集合有交集的订单 → ③ 生成稳定分组键。
    /// 使用闭包合并，可处理 A(SKU1)、B(SKU1+SKU2)、C(SKU2) 的链式重合场景。
    /// </summary>
    private static List<WmsWaveGroup> BuildCandidateGroups(List<WmsOutboundOrder> candidates)
    {
        var remaining = WaveOrderFeatureHelper.OrderByStable(candidates).ToList();
        var groups = new List<WmsWaveGroup>();

        while (remaining.Count > 0)
        {
            var seed = remaining[0];
            remaining.RemoveAt(0);

            var picked = new List<WmsOutboundOrder> { seed };
            var skuSet = WaveOrderFeatureHelper.GetSkuIds(seed);

            // ② 反复扫描直到没有新订单可合并（SKU集合会随合并扩大）
            bool merged;
            do
            {
                merged = false;
                foreach (var order in remaining.ToList())
                {
                    if (!skuSet.Overlaps(WaveOrderFeatureHelper.GetSkuIds(order))) continue;
                    picked.Add(order);
                    skuSet.UnionWith(WaveOrderFeatureHelper.GetSkuIds(order));
                    remaining.Remove(order);
                    merged = true;
                }
            } while (merged);

            // ③ 分组键取代表SKU，仅用于命名；同波判断仍以任意SKU交集为准
            var anchorSkuId = WaveOrderFeatureHelper.GetDominantSkuId(picked);
            groups.Add(new WmsWaveGroup
            {
                GroupKey = anchorSkuId > 0 ? $"SKU:{anchorSkuId}" : "SKU:NONE",
                OrderIds = WaveOrderFeatureHelper.OrderByStable(picked).Select(o => o.Id).ToList()
            });
        }

        return groups;
    }

    /// <summary>汇总一组订单的 SkuId 集合，用于匹配现有波次。</summary>
    private static HashSet<long> CollectSkuIds(List<WmsOutboundOrder> candidates, List<long> orderIds)
    {
        var idSet = orderIds.ToHashSet();
        var result = new HashSet<long>();
        foreach (var order in candidates.Where(o => idSet.Contains(o.Id)))
            result.UnionWith(WaveOrderFeatureHelper.GetSkuIds(order));
        return result;
    }

    /// <summary>
    /// 选择最匹配的现有波次：① 先按交集SKU数量降序；② 相同则按波次Id升序，保证稳定。
    /// 无交集返回0，表示需要新建波次。
    /// </summary>
    private static long FindBestOpenWave(HashSet<long> skuIds, List<WmsWaveSkuIndex> openWaves)
    {
        if (skuIds.Count == 0 || openWaves.Count == 0) return 0;

        return openWaves
            .Select(w => new { Wave = w, OverlapCount = w.SkuIds.Count(skuIds.Contains) })
            .Where(x => x.OverlapCount > 0)
            .OrderByDescending(x => x.OverlapCount)
            .ThenBy(x => x.Wave.WaveId)
            .Select(x => x.Wave.WaveId)
            .FirstOrDefault();
    }
}
