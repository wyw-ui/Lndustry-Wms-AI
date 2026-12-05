namespace Wms.Application;

/// <summary>
/// WmsItemCategory 扩展 Vo —— 继承实体同构的 <see cref="WmsItemCategoryVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsItemCategoryPageVo : WmsItemCategoryVo
{
    /// <summary>子级（导航，前端树形展示用，不落库）</summary>
    public List<WmsItemCategoryPageVo> Children { get; set; } = new();

    /// <summary>是否已有下级（前端控制「三级以下不可再建子级」，依赖 Children，随关联对象一起放扩展类）</summary>
    public bool HasChildren => Children.Count > 0;

    /// <summary>直接挂在本分类下的物料数量（前端控制「分类下有商品则不能再添加子分类」，GetTree 时统计）</summary>
    public int SkuCount { get; set; }
}
