namespace Wms.Application;

/// <summary>
/// 库存预警快照（按「仓库 + 物料」汇总）：台账页与预警配置页共用，
/// 避免两个页面各写一套「查配置 + 汇总库存 + 比较阈值」而导致口径不一致。
/// </summary>
public class WmsStockWarningSnapshot
{
    /// <summary>是否配置了预警（未配置时 MinStock/MaxStock 为空，页面显示「未配置」）</summary>
    public bool HasConfig { get; set; }

    /// <summary>配置是否启用（停用时不参与预警）</summary>
    public bool Enabled { get; set; }

    /// <summary>最低库存预警值</summary>
    public decimal? MinStock { get; set; }

    /// <summary>最高库存预警值</summary>
    public decimal? MaxStock { get; set; }

    /// <summary>该仓库该物料各批次合计库存总数</summary>
    public decimal StockQty { get; set; }

    /// <summary>该仓库该物料各批次合计可用库存（总数 − 冻结数）</summary>
    public decimal AvailableQty { get; set; }

    /// <summary>预警级别（未配置/停用时为正常）</summary>
    public WmsStockWarningLevelEnum WarningLevel { get; set; } = WmsStockWarningLevelEnum.None;

    /// <summary>未配置预警时的默认快照（库存合计仍会回填，供页面展示）</summary>
    public static WmsStockWarningSnapshot Empty() => new();
}
