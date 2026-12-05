namespace Wms.Application;

/// <summary>
/// WmsMovementOrderDetail 扩展 Vo —— 继承实体同构的 <see cref="WmsMovementOrderDetailVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsMovementOrderDetailPageVo : WmsMovementOrderDetailVo
{
    /// <summary>物料（导航）</summary>
    public WmsItemSkuPageVo? Sku { get; set; }

    /// <summary>源库位（导航，详情展示库位名称；GetDetail 按 LocationId 批量回填，列表接口不加载为 null）</summary>
    public WmsLocationVo? Location { get; set; }

    /// <summary>目标库位（导航，详情展示目标库位名称；GetDetail 按 TargetLocationId 批量回填）</summary>
    public WmsLocationVo? TargetLocation { get; set; }
}
