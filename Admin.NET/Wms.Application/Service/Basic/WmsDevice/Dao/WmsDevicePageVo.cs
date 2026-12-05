namespace Wms.Application;

/// <summary>
/// WmsDevicePageVo —— WmsDeviceVo 的扩展（实体没有的【关联对象】字段用继承添加）
/// 说明：列表页一次带出所属仓库名，避免前端逐行二次查询。
/// </summary>
public class WmsDevicePageVo : WmsDeviceVo
{
    /// <summary>所属仓库（导航，带出名称）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }
}
