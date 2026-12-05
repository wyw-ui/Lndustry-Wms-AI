namespace Wms.Application;

/// <summary>
/// 【出库策略上下文（统一策略上下文 · 出库派生）】只装「候选托盘装载行 + 需求量」，
/// 与入库上下文（库位池/承载托盘快照）物理隔离，出库策略看不到任何上架概念。
/// ① 策略信息（Strategy / Rule）与物料/数量沿用统一基类 WmsStrategyContext；
/// ② 本派生只增 Rows 候选装载行；③ ValidateCore 校验 Rows 非空引用。
/// </summary>
public sealed record WmsOutboundStrategyContext : WmsStrategyContext
{
    /// <summary>候选装载行（调用方已按仓库/SKU 收窄，可用量 > 0）</summary>
    public List<WmsContainerContent> Rows { get; init; } = new();

    /// <summary>本明细待出库数量（整托优先 / 最少组合择优用；仅排序不分配时为 0）</summary>
    public decimal NeedQty => Qty;

    /// <summary>② 派生入参校验：候选装载行不能为空引用</summary>
    protected override void ValidateCore()
    {
        if (Rows == null) throw Oops.Oh("出库候选装载行不能为空");
    }
}
