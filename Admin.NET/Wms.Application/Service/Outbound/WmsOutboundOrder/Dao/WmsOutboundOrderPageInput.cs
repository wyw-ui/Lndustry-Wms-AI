namespace Wms.Application;

/// <summary>出库订单分页入参</summary>
public class WmsOutboundOrderPageInput : WmsPageInput
{
    /// <summary>出库类型</summary>
    public WmsOutboundTypeEnum? Type { get; set; }
    /// <summary>所属波次Id</summary>
    public long? WaveId { get; set; }
    /// <summary>单据状态</summary>
    public WmsOutboundOrderStatusEnum? Status { get; set; }
}
