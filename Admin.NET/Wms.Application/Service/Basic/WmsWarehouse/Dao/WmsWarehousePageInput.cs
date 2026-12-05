namespace Wms.Application;

/// <summary>仓库分页入参（Status 自带：框架 StatusEnum，勿放基类，见 WmsPageInput 注释）</summary>
public class WmsWarehousePageInput : WmsPageInput
{
    /// <summary>仓库类型</summary>
    public WmsWarehouseTypeEnum? Type { get; set; }

    /// <summary>状态（启用/停用）</summary>
    public StatusEnum? Status { get; set; }
}
