namespace Wms.Application;

/// <summary>库存概况</summary>
public class WmsStockStat
{
    /// <summary>在库物料种类数</summary>
    public int SkuCount { get; set; }
    /// <summary>有货库位数</summary>
    public int LocationCount { get; set; }
    /// <summary>库位总数（用于计算库位利用率 = 有货库位 / 总库位）</summary>
    public int LocationTotal { get; set; }
    /// <summary>库存总数（实物 = SUM(Qty)，Qty 已是实物在库总数）</summary>
    public decimal TotalQty { get; set; }
    /// <summary>出库锁定量（出库单审核通过即锁定，作废/完成释放）</summary>
    public decimal LockedQty { get; set; }
    /// <summary>冻结数量</summary>
    public decimal FrozenQty { get; set; }
    /// <summary>可用数量 = 实物 − 锁定 − 冻结</summary>
    public decimal AvailableQty => TotalQty - LockedQty - FrozenQty;
}
