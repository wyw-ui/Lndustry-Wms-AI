namespace Wms.Application;

/// <summary>
/// WmsAisle 扩展 Vo —— 继承实体同构的 <see cref="WmsAisleVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsAislePageVo : WmsAisleVo
{
    /// <summary>所属仓库（导航，仅用于列表带出仓库名，不落库）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    /// <summary>绑定的堆垛机编码（列表展示，来自 wms_device；未绑定为空）</summary>
    public string? StackerCode { get; set; }

    /// <summary>绑定的堆垛机名称（列表展示，来自 wms_device；未绑定为空）</summary>
    public string? StackerName { get; set; }
}
