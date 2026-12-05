namespace Wms.Application;

/// <summary>
/// WmsPutawayTaskDetail 扩展 Vo —— 继承实体同构的 <see cref="WmsPutawayTaskDetailVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsPutawayTaskDetailPageVo : WmsPutawayTaskDetailVo
{
    /// <summary>物料（导航）</summary>
    public WmsItemSkuPageVo? Sku { get; set; }

    /// <summary>关联设备任务状态；无设备任务时为空，前端显示“未下发”</summary>
    public WmsTaskStatusEnum? DeviceTaskStatus { get; set; }
}
