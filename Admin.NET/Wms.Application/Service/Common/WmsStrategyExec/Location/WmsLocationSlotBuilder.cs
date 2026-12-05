namespace Wms.Application;

/// <summary>
/// 【库位托盘快照构建器】把上下文已预取的「库位池 + 占用快照 + 承载快照 + 物料档案缓存」
/// 组装成 WmsLocationSlot 字典，供入库策略排序、上层构建前端推荐 Vo 共用。
/// 【性能】全程纯内存 O(库位数)，不产生任何 SQL；一次上下文构建一次，逐明细行复用。
/// </summary>
public static class WmsLocationSlotBuilder
{
    /// <summary>① 入参校验 → ② 逐库位聚合快照 → ③ 返回「库位Id → 快照」字典</summary>
    public static Dictionary<long, WmsLocationSlot> Build(WmsInboundStrategyContext context)
    {
        // ① 入参校验
        if (context == null) throw Oops.Oh("推荐上下文不能为空");

        // ② 逐库位聚合（数据全部来自上下文快照，不查库）
        var slots = new Dictionary<long, WmsLocationSlot>(context.LocationPool.Count);
        foreach (var location in context.LocationPool)
            slots[location.Id] = BuildSlot(context, location);

        // ③ 返回字典
        return slots;
    }

    /// <summary>② 单个库位：装载/承载/位置三组字段一次填齐，未预取到的维度按「空位且不限」处理</summary>
    private static WmsLocationSlot BuildSlot(WmsInboundStrategyContext context, WmsLocation location)
    {
        context.LocationSkuQtys.TryGetValue(location.Id, out var skuQtys);
        skuQtys ??= new Dictionary<long, decimal>();
        context.LocationCapacities.TryGetValue(location.Id, out var capacity);

        return new WmsLocationSlot
        {
            LocationId = location.Id,
            HasPallet = capacity?.HasPallet ?? false,
            TotalQty = skuQtys.Values.Sum(),
            RemainQty = capacity?.RemainQty ?? -1,
            RemainWeight = capacity?.RemainWeight ?? -1,
            Specs = BuildSpecs(context, skuQtys.Keys),
            AisleId = location.AisleId,
            RowNo = location.RowNo ?? 0,
            ColNo = location.ColNo ?? 0,
            LayerNo = location.LayerNo ?? 0,
            AisleWeight = WmsLocationSlot.AisleWeightOf(location)
        };
    }

    /// <summary>② 该库位已有物料的规格集合（属性匹配策略判断「同规格托盘」用）</summary>
    private static HashSet<string> BuildSpecs(WmsInboundStrategyContext context, IEnumerable<long> skuIds)
    {
        var specs = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var skuId in skuIds)
        {
            if (context.SkuCache.TryGetValue(skuId, out var sku)
                && sku != null && !string.IsNullOrWhiteSpace(sku.Spec))
                specs.Add(sku.Spec);
        }
        return specs;
    }
}
