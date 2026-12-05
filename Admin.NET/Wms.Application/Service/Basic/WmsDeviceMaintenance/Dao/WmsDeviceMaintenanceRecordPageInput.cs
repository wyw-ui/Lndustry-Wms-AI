namespace Wms.Application;

/// <summary>设备维护记录分页入参</summary>
public class WmsDeviceMaintenanceRecordPageInput : WmsPageInput
{
    /// <summary>设备Id（按设备筛选）</summary>
    public long? DeviceId { get; set; }

    /// <summary>维护类型（1保养 2维修 3点检 4校准）</summary>
    public WmsDeviceMaintenanceTypeEnum? MaintenanceType { get; set; }

    /// <summary>状态（1待处理 2处理中 3完成 4取消）</summary>
    public WmsDeviceMaintenanceStatusEnum? Status { get; set; }
}
