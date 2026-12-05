namespace Wms.Application;

/// <summary>复核单分页入参</summary>
public class WmsRecheckOrderPageInput : WmsPageInput
{
    /// <summary>复核状态</summary>
    public WmsRecheckStatusEnum? Status { get; set; }
}
