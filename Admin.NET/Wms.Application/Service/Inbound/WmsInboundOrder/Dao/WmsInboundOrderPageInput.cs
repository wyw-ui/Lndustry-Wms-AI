namespace Wms.Application;

/// <summary>入库单分页入参</summary>
public class WmsInboundOrderPageInput : WmsPageInput
{
    /// <summary>入库类型</summary>
    public WmsInboundTypeEnum? Type { get; set; }
    /// <summary>单据状态</summary>
    public WmsInboundOrderStatusEnum? Status { get; set; }
}
