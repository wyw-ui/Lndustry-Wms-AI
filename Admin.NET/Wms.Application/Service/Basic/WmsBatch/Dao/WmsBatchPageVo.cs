namespace Wms.Application;

/// <summary>
/// WmsBatchPageVo —— WmsBatchVo 的扩展（实体没有的【关联对象】字段用继承添加）
/// 说明：列表页一次带出仓库名/物料名。
/// </summary>
public class WmsBatchPageVo : WmsBatchVo
{
    /// <summary>所属仓库（导航，带出名称）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    /// <summary>物料（导航，带出名称）</summary>
    public WmsItemSkuVo? Sku { get; set; }
}
