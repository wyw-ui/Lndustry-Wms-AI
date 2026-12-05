namespace Wms.Application;

/// <summary>质检单分页入参</summary>
public class WmsQcOrderPageInput : WmsPageInput
{
    /// <summary>单据状态</summary>
    public WmsQcStatusEnum? Status { get; set; }
}
