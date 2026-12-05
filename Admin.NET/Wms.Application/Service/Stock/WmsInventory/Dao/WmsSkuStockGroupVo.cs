namespace Wms.Application;

/// <summary>
/// 出库选料分组库存 Vo：数据源为「托盘/库位装载明细 wms_container_content」，
/// 按「容器所属仓库 + 物料规格」聚合，一个 SKU 一行，多批次/多托盘/多库位合并。
/// 【口径】库存数量 = SUM(quantity)（实物在库总数）；
///   锁定量 = 台账 wms_inventory 的 SUM(locked_qty + frozen_qty)（出库审核锁定 + 冻结，权威占用量）；
///   可用数量 = 库存数量 - 锁定量，为 0 的规格前端置灰不可选。已清空(Cleared)行不计入库存数量。
/// 【为什么不用装载锁】装载 locked_quantity 只是物理行的在途分配占位，与台账锁定是同一笔占用，
///   两边都减会把在途出库算两次。
/// 【用途】仅供出库预约 / 出库订单「从库存选物料」弹窗；具体出哪一批 / 哪个库位由出库策略推荐。
/// </summary>
public class WmsSkuStockGroupVo
{
    /// <summary>物料规格Id（SKU，分组键；前端按它去重与置灰）</summary>
    public long SkuId { get; set; }

    /// <summary>规格号码（物料编码，全局唯一）</summary>
    public string SkuCode { get; set; } = "";

    /// <summary>物料名称</summary>
    public string SkuName { get; set; } = "";

    /// <summary>规格型号</summary>
    public string Spec { get; set; } = "";

    /// <summary>分组统计库存数量 = SUM(装载数量 quantity)，实物在库总数</summary>
    public decimal Qty { get; set; }

    /// <summary>台账锁定量 + 冻结量（出库审核锁定 / 质检冻结，不展示，仅用于算可用量）</summary>
    public decimal LockedQty { get; set; }

    /// <summary>分组统计可用数量 = 库存数量 - 锁定 - 冻结（计算列，不落库）</summary>
    public decimal AvailableQty => Qty - LockedQty;
}
