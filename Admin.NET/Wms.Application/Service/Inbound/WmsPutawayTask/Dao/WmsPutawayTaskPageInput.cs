namespace Wms.Application;

/// <summary>上架任务分页入参</summary>
public class WmsPutawayTaskPageInput : WmsPageInput
{
    /// <summary>任务状态</summary>
    public WmsPutawayStatusEnum? Status { get; set; }
}
