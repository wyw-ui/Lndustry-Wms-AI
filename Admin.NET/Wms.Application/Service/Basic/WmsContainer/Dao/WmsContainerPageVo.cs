namespace Wms.Application;

/// <summary>
/// WmsContainer 扩展 Vo —— 继承实体同构的 <see cref="WmsContainerVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
///       分页/详情走本 Vo（带仓库名），下拉引用 getList 同样返回本 Vo（多一个 warehouse 字段无影响）。
/// </summary>
public class WmsContainerPageVo : WmsContainerVo
{
    /// <summary>当前所在仓库（导航，仅用于列表带出仓库名，不落库；未指定仓库时为 null）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    /// <summary>
    /// 前一个所在库位名称（由 PreLocationId 关联库位表回填，仅展示用不落库）：
    /// 库位名称为空时回退显示库位编码；容器无移库轨迹（PreLocationId 为空）或库位已删除时为 null
    /// </summary>
    public string? PreLocationName { get; set; }
}
