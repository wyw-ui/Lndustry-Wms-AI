namespace Wms.Application;

/// <summary>拣货任务分页入参</summary>
public class WmsPickTaskPageInput : WmsPageInput
{
    /// <summary>任务状态</summary>
    public WmsPickStatusEnum? Status { get; set; }

    /// <summary>来源波次Id</summary>
    public long WaveId { get; set; }
}
