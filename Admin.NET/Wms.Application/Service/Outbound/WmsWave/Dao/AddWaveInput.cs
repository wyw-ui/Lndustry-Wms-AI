namespace Wms.Application;

/// <summary>新建波次入参</summary>
public class AddWaveInput
{
    /// <summary>波次名称</summary>
    public string Name { get; set; } = "";
    /// <summary>要合并的出库订单Id集合</summary>
    public List<long> OrderIds { get; set; }

    // ===== 自动成波快照（人工建波不传，保持默认） =====

    /// <summary>是否按配置自动成波</summary>
    public bool AutoFlag { get; set; }
    /// <summary>自动成波策略码</summary>
    public string? StrategyCode { get; set; }
    /// <summary>自动成波策略名称</summary>
    public string? StrategyName { get; set; }
    /// <summary>成波时最大单数快照</summary>
    public int? MaxOrderCount { get; set; }
    /// <summary>成波时最大数量快照</summary>
    public decimal? MaxQty { get; set; }
}
