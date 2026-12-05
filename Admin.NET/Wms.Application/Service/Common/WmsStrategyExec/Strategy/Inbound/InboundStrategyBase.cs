namespace Wms.Application;

/// <summary>
/// 【入库策略基类 · 模板方法】统一「入参校验 → 规则排序 → 基础序兜底」，
/// 子类（Strategy/Inbound/ 下一类一文件）只实现本策略规则特有的优先键。
/// 【职责边界】候选池的可用性过滤（缓存位 / 状态不可用 / 已满）全部由执行器在查询阶段完成；
///   策略只读「可选库位」，按规则决定推荐先后，不增减库位、不做承载筛选、不查库。
/// 【执行顺序】① 入参校验 → ② 子类规则主序 → ③ 基础序兜底（排 → 列 → 层 → 编码 → Id，结果可复现）。
/// </summary>
public abstract class InboundStrategyBase : IWmsInboundStrategy
{
    /// <summary>规则码（对应 wms_strategy.allocation_rule）</summary>
    public abstract string Rule { get; }

    /// <summary>模板方法：对可选库位只排序，返回上层可直接构建前端推荐 Vo 的有序库位</summary>
    public List<WmsLocation> Sort(WmsInboundStrategyContext context)
    {
        // ① 入参校验（统一上下文口径）
        if (context == null) throw Oops.Oh("入库策略上下文不能为空");
        context.Validate();
        if (context.LocationPool.Count == 0) return new List<WmsLocation>();

        // ② 子类规则主序
        var ordered = OrderByRule(context.LocationPool, context);

        // ③ 基础序兜底
        return ordered
            .ThenBy(WmsAllocationSortHelper.StatusRank)
            .ThenBy(WmsAllocationSortHelper.RowKey)
            .ThenBy(WmsAllocationSortHelper.ColKey)
            .ThenBy(WmsAllocationSortHelper.LayerKey)
            .ThenBy(WmsAllocationSortHelper.CodeKey, StringComparer.Ordinal)
            .ThenBy(l => l.Id)
            .ToList();
    }

    /// <summary>② 子类实现：返回按本规则排好主序的候选（可继续 ThenBy 追加规则键）</summary>
    protected abstract IOrderedEnumerable<WmsLocation> OrderByRule(
        IEnumerable<WmsLocation> pool, WmsInboundStrategyContext context);

    /// <summary>恒等主序：规则本身没有额外优先键（如固定库位）时使用，直接走基础序</summary>
    protected static IOrderedEnumerable<WmsLocation> NoRuleOrder(IEnumerable<WmsLocation> pool)
        => pool.OrderBy(_ => 0);

    /// <summary>剩余承重排序键：-1（未配上限/不限）视为最大值，剩余承载越大越优先</summary>
    protected static decimal RemainWeightOf(WmsInboundStrategyContext context, WmsLocation location)
    {
        var remain = context.SlotOf(location).RemainWeight;
        return remain < 0 ? decimal.MaxValue : remain;
    }

    /// <summary>剩余可放件数排序键：-1（未配上限/不限）视为最大值，口径与剩余承重一致</summary>
    protected static decimal RemainQtyOf(WmsInboundStrategyContext context, WmsLocation location)
    {
        var remain = context.SlotOf(location).RemainQty;
        return remain < 0 ? decimal.MaxValue : remain;
    }
}
