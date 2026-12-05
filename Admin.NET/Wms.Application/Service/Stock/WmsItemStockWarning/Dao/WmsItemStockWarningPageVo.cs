namespace Wms.Application;

/// <summary>
/// WmsItemStockWarning 扩展 Vo —— 继承实体同构的 <see cref="WmsItemStockWarningVo"/>，只补充【关联对象 / 实时库存】字段
/// 说明：Vo 与实体表字段一一对应；导航与运行期计算的库存/预警字段不是表字段，按约定放到本扩展 Vo。
/// </summary>
public class WmsItemStockWarningPageVo : WmsItemStockWarningVo
{
    /// <summary>物料（导航，带出编码/名称/规格）</summary>
    public WmsItemSkuVo? Sku { get; set; }

    /// <summary>所属仓库（导航，带出仓库名）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    /// <summary>该仓库该物料各批次合计库存总数（运行期计算，不落库）</summary>
    public decimal StockQty { get; set; }

    /// <summary>该仓库该物料各批次合计可用库存（qty − frozen_qty，运行期计算）</summary>
    public decimal AvailableQty { get; set; }

    /// <summary>预警级别（运行期计算：停用配置返回正常）</summary>
    public WmsStockWarningLevelEnum WarningLevel { get; set; } = WmsStockWarningLevelEnum.None;
}
