namespace Wms.Application;

/// <summary>设备管理分页入参</summary>
public class WmsDevicePageInput : WmsPageInput
{
    /// <summary>设备类型（1堆垛机/2穿梭车/3输送线/4升降机/5扫码设备）</summary>
    public WmsDeviceTypeEnum? DeviceType { get; set; }

    /// <summary>状态（0停用/1正常/2故障/3维护中）</summary>
    public WmsDeviceStatusEnum? Status { get; set; }
}
