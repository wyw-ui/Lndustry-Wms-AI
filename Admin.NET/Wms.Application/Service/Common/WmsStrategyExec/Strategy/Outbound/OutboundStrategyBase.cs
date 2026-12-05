namespace Wms.Application;

/// <summary>
/// 【出库策略基类 · 模板方法】统一「入参校验 → 规则排序 → Id 兜底」，
/// 子类（Strategy/Outbound/ 下一类一文件）只实现本策略规则特有的优先键。
/// 与入库基类物理隔离：出库只排「候选托盘装载行」，不感知库位承重与上架分配。
/// </summary>
public abstract class OutboundStrategyBase : IWmsOutboundStrategy
{
    /// <summary>规则码（对应 wms_strategy.allocation_rule）</summary>
    public abstract string Rule { get; }

    /// <summary>模板方法：只决定先后，不增减行、不改数量</summary>
    public List<WmsContainerContent> Sort(WmsOutboundStrategyContext context)
    {
        // ① 入参校验（统一上下文口径）
        if (context == null) throw Oops.Oh("出库策略上下文不能为空");
        context.Validate();
        if (context.Rows.Count == 0) return new List<WmsContainerContent>();

        // ② 子类规则序
        var ordered = OrderByRule(context.Rows, context);

        // ③ Id 兜底，保证结果确定、可复现
        return ordered.ThenBy(r => r.Id).ToList();
    }

    /// <summary>② 子类实现：返回按本规则排好主序的装载行（可继续 ThenBy 追加规则键）</summary>
    protected abstract IOrderedEnumerable<WmsContainerContent> OrderByRule(
        IEnumerable<WmsContainerContent> rows, WmsOutboundStrategyContext context);
}
