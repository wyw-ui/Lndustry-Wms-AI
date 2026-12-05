namespace Wms.Application;

/// <summary>
/// 【上架计划】一次「策略推荐 + 承载切分」的完整产物。
/// 预览弹框同时需要「库位分布」和「每行推荐库位」，旧实现为此把推荐上下文加载了两遍；
/// 现在由 WmsPutawayAllocationService.BuildPlanAsync 一次算完、统一返回，保证两者口径与快照完全一致。
/// </summary>
public sealed class WmsPutawayPlanResult
{
    /// <summary>明细Id → 库位分布（哪几个库位、各放多少件/多少 kg）</summary>
    public Dictionary<long, List<WmsPutawayAllocationVo>> Allocations { get; } = new();

    /// <summary>明细Id → 已由策略基类剔除「装不下 1 件」库位的 topN 推荐项（前端弹框直接渲染）</summary>
    public Dictionary<long, List<WmsPutawayLocationCandidateVo>> CandidatesByDetail { get; } = new();

    /// <summary>命中策略信息（首行推荐结果，供弹框展示「当前策略」；无明细时为 null）</summary>
    public WmsAllocationResult<WmsLocation>? FirstRecommend { get; set; }

    /// <summary>本次请求共用的推荐上下文（策略、候选池、占用与承载快照）</summary>
    public WmsInboundStrategyContext? Context { get; set; }
}
