namespace Wms.Application;

/// <summary>巷道分页入参（Status 自带：WmsAisleStatusEnum，勿放基类，见 WmsPageInput 注释）</summary>
public class WmsAislePageInput : WmsPageInput
{
    /// <summary>状态（1启用 0停用）</summary>
    public WmsAisleStatusEnum? Status { get; set; }
}
