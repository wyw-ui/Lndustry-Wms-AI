namespace Wms.Application;

/// <summary>往来单位分页入参（Status 自带：框架 StatusEnum，勿放基类，见 WmsPageInput 注释）</summary>
public class WmsMerchantPageInput : WmsPageInput
{
    /// <summary>单位类型（供应商/客户/两者都是）</summary>
    public WmsMerchantTypeEnum? Type { get; set; }

    /// <summary>状态（启用/停用）</summary>
    public StatusEnum? Status { get; set; }
}
