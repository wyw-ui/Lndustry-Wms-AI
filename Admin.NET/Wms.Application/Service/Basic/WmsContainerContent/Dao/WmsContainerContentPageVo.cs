namespace Wms.Application;

/// <summary>
/// WmsContainerContentPageVo —— WmsContainerContentVo 的扩展（本模块唯一约定：
/// 实体没有的字段【关联对象】用继承添加，基类字段全部复用、不重复声明）
/// 说明：列表页一次带出容器编码/物料/批次/库位，避免前端逐行二次查询。
/// </summary>
public class WmsContainerContentPageVo : WmsContainerContentVo
{
    /// <summary>归属仓库Id（装载表不存仓库，取自容器绑定仓）</summary>
    public long? WarehouseId { get; set; }

    /// <summary>归属仓库名称（列表显示用）</summary>
    public string? WarehouseName { get; set; }

    /// <summary>容器（导航，带出编码）</summary>
    public WmsContainerVo? Container { get; set; }

    /// <summary>所在库位（导航，带出编码）</summary>
    public WmsLocationVo? Location { get; set; }

    /// <summary>物料（导航，带出名称）</summary>
    public WmsItemSkuVo? Sku { get; set; }

    /// <summary>批次（导航，带出批次号）</summary>
    public WmsBatchVo? Batch { get; set; }
}
