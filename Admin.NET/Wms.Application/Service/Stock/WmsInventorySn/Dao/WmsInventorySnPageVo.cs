namespace Wms.Application;

/// <summary>
/// WmsInventorySnPageVo —— WmsInventorySnVo 的扩展（实体没有的【关联对象】字段用继承添加）
/// 列表一次带出仓库名与物料编码/名称/规格，避免前端逐行二次查询。
/// </summary>
public class WmsInventorySnPageVo : WmsInventorySnVo
{
    /// <summary>所属仓库（导航，带出仓库名）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    /// <summary>物料（导航，带出编码/名称/规格）</summary>
    public WmsItemSkuPageVo? Sku { get; set; }
}
