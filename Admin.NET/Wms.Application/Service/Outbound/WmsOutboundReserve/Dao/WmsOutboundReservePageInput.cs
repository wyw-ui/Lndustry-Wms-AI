namespace Wms.Application;

/// <summary>出库预约分页入参</summary>
public class WmsOutboundReservePageInput : WmsPageInput
{
    /// <summary>出库类型</summary>
    public WmsOutboundTypeEnum? Type { get; set; }
    /// <summary>收货方Id</summary>
    public long? MerchantId { get; set; }
    /// <summary>单据状态</summary>
    public WmsOutboundReserveStatusEnum? Status { get; set; }
}
