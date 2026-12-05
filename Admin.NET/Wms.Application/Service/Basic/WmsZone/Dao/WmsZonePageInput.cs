namespace Wms.Application;

/// <summary>库区分页入参（Status 自带：框架 StatusEnum，勿放基类，见 WmsPageInput 注释）</summary>
public class WmsZonePageInput : WmsPageInput
{
    /// <summary>库区类型</summary>
    public WmsZoneTypeEnum? Type { get; set; }

    /// <summary>状态（启用/停用）</summary>
    public StatusEnum? Status { get; set; }
}
