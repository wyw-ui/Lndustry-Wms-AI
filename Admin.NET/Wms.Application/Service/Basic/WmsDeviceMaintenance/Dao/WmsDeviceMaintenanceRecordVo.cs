namespace Wms.Application;

/// <summary>
/// 设备维护记录返回视图对象（接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsDeviceMaintenanceRecordVo
{
    /// <summary>主键Id</summary>
    public long Id { get; set; }

    /// <summary>维护单号</summary>
    public string RecordNo { get; set; } = "";

    /// <summary>设备Id</summary>
    public long DeviceId { get; set; }

    /// <summary>维护类型（1保养 2维修 3点检 4校准）</summary>
    public WmsDeviceMaintenanceTypeEnum MaintenanceType { get; set; }

    /// <summary>标题/故障简述</summary>
    public string Title { get; set; } = "";

    /// <summary>详细描述</summary>
    public string? Description { get; set; }

    /// <summary>状态（1待处理 2处理中 3完成 4取消）</summary>
    public WmsDeviceMaintenanceStatusEnum Status { get; set; }

    /// <summary>报修/发起时间</summary>
    public DateTime ReportTime { get; set; }

    /// <summary>开始处理时间</summary>
    public DateTime? StartTime { get; set; }

    /// <summary>处理完成时间</summary>
    public DateTime? EndTime { get; set; }

    /// <summary>处理人Id</summary>
    public long? AssigneeId { get; set; }

    /// <summary>处理措施</summary>
    public string? Solution { get; set; }

    /// <summary>工时（分钟）</summary>
    public int LaborMinutes { get; set; }

    /// <summary>总成本</summary>
    public decimal TotalCost { get; set; }

    /// <summary>备件明细（json 字符串）</summary>
    public string? PartsJson { get; set; }

    /// <summary>附件（json 字符串）</summary>
    public string? AttachmentsJson { get; set; }

    // ===== 审计字段（与 EntityBase 对齐） =====

    /// <summary>创建时间</summary>
    public DateTime CreateTime { get; set; }

    /// <summary>更新时间</summary>
    public DateTime? UpdateTime { get; set; }

    /// <summary>创建者Id</summary>
    public long? CreateUserId { get; set; }

    /// <summary>创建者姓名</summary>
    public string? CreateUserName { get; set; }

    /// <summary>修改者Id</summary>
    public long? UpdateUserId { get; set; }

    /// <summary>修改者姓名</summary>
    public string? UpdateUserName { get; set; }
}

/// <summary>
/// 设备维护记录分页返回对象：在 Vo 上补充设备导航，列表页一次带出设备编码/名称，避免逐行二次查询。
/// </summary>
public class WmsDeviceMaintenanceRecordPageVo : WmsDeviceMaintenanceRecordVo
{
    /// <summary>设备（导航）</summary>
    public WmsDeviceVo? Device { get; set; }
}
