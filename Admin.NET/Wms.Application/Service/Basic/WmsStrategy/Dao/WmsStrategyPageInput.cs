namespace Wms.Application;

/// <summary>策略管理分页入参</summary>
public class WmsStrategyPageInput : WmsPageInput
{
    /// <summary>策略类型（1上架/2拣货/3复核/4波次/5分配/9兜底）</summary>
    public WmsStrategyTypeEnum? StrategyType { get; set; }

    /// <summary>启用状态（0停用/1启用）</summary>
    public WmsStrategyStatusEnum? Status { get; set; }
}
