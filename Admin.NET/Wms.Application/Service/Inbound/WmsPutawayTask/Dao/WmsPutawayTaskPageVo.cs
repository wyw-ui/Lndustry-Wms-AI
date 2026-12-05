namespace Wms.Application;

/// <summary>
/// WmsPutawayTask 扩展 Vo —— 继承实体同构的 <see cref="WmsPutawayTaskVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsPutawayTaskPageVo : WmsPutawayTaskVo
{
    /// <summary>仓库（导航，列表「仓库」列用 warehouse.name 展示）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    /// <summary>明细（导航；每行带关联设备任务状态）</summary>
    public List<WmsPutawayTaskDetailPageVo> Details { get; set; } = new();
}
