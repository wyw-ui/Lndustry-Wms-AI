namespace Wms.Application;

/// <summary>
/// 【④ 处理给前端推荐 · 唯一入口】把策略排序后的有序库位 + 统一入库上下文的托盘快照，
/// 组装成前端弹框直接可用的推荐项。上架预览与入库单免检推荐两条链路都走这里。
/// ① 入参校验 → ② 逐库位映射（空位/承载/距离信息随快照带出，零查询）→ ③ 返回列表。
/// 策略层只产出有序库位，前端 Vo 的字段拼装集中在这里，避免预览服务里散落实体映射。
/// </summary>
public static class WmsPutawayRecommendBuilder
{
    /// <summary>构建推荐库位列表（可选库位已在查询阶段过滤、策略层只完成规则排序）</summary>
    public static List<WmsPutawayLocationCandidateVo> Build(
        IEnumerable<WmsLocation> locations, WmsInboundStrategyContext context)
    {
        // ① 入参校验
        if (locations == null) throw Oops.Oh("推荐库位集合不能为空");
        if (context == null) throw Oops.Oh("推荐上下文不能为空");

        // ② 逐库位映射
        var list = new List<WmsPutawayLocationCandidateVo>();
        foreach (var location in locations) list.Add(BuildOne(location, context));

        // ③ 返回
        return list;
    }

    /// <summary>② 单个库位：基础信息取实体，托盘/承载/距离取上下文快照（未预取按空位兜底）</summary>
    private static WmsPutawayLocationCandidateVo BuildOne(WmsLocation location, WmsInboundStrategyContext context)
    {
        var slot = context.Slots.TryGetValue(location.Id, out var cached)
            ? cached
            : WmsLocationSlot.Of(location);
        return new WmsPutawayLocationCandidateVo
        {
            LocationId = location.Id,
            LocationCode = location.Code,
            Status = location.Status,
            LocationType = location.LocationType,
            HasPallet = slot.HasPallet,
            IsEmpty = slot.IsEmpty,
            RemainQty = slot.RemainQty,
            RemainWeight = slot.RemainWeight,
            AisleWeight = slot.AisleWeight
        };
    }
}
