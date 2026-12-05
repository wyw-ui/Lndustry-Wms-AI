namespace Wms.Application;

/// <summary>品牌分页入参</summary>
/// <summary>品牌分页入参（Status 自带：框架 StatusEnum，勿放基类，见 WmsPageInput 注释）</summary>
public class WmsBrandPageInput : WmsPageInput
{
    /// <summary>状态（启用/停用）</summary>
    public StatusEnum? Status { get; set; }
}
