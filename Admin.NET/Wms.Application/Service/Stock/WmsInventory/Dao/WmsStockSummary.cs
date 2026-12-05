namespace Wms.Application;

/// <summary>库存汇总结果</summary>
public class WmsStockSummary
{
    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }
    /// <summary>库存行数</summary>
    public int ItemCount { get; set; }
    /// <summary>库存总数（实物 = SUM(Qty)，Qty 已是实物在库总数）</summary>
    public decimal TotalQty { get; set; }
    /// <summary>出库锁定量（出库单审核通过即锁定，作废/完成释放）</summary>
    public decimal LockedQty { get; set; }
    /// <summary>冻结数量</summary>
    public decimal FrozenQty { get; set; }
    /// <summary>可用数量 = 实物 − 锁定 − 冻结</summary>
    public decimal AvailableQty => TotalQty - LockedQty - FrozenQty;
}
