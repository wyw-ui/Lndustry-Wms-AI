namespace Wms.Application;

/// <summary>
/// WmsOutboundReserveDetail 扩展 Vo —— 继承实体同构的 <see cref="WmsOutboundReserveDetailVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsOutboundReserveDetailPageVo : WmsOutboundReserveDetailVo
{
    /// <summary>物料（导航）</summary>
    public WmsItemSkuPageVo? Sku { get; set; }
}
