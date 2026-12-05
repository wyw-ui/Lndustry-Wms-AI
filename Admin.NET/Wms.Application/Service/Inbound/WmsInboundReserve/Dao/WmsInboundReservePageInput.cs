namespace Wms.Application;

/// <summary>入库预约分页入参</summary>
public class WmsInboundReservePageInput : WmsPageInput
{
    /// <summary>入库类型</summary>
    public WmsInboundTypeEnum? Type { get; set; }
    /// <summary>来源方Id</summary>
    public long? MerchantId { get; set; }
    /// <summary>单据状态</summary>
    public WmsInboundReserveStatusEnum? Status { get; set; }
}
