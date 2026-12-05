namespace Wms.Application;

/// <summary>
/// 设备维护记录（wms_device_maintenance_record：保养/维修/点检/校准的全过程记录）
/// 说明：表无 is_delete 列 → 继承 EntityBase + WmsHardCrudService 物理删除；
/// 库内唯一键 uk_record_no(record_no)，新增留空时按编码规则 DEVICE_MAINTENANCE 自动取号。
/// </summary>
[Tenant(WmsConst.DbConfigId)]
[SugarTable("WmsDeviceMaintenanceRecord", "设备维护记录")]
// 库内索引：uk_record_no(record_no) 唯一 + idx_device_time(device_id, report_time) + idx_status_time(status, report_time)
[SugarIndex("uk_record_no", nameof(RecordNo), OrderByType.Asc, IsUnique = true)]
[SugarIndex("idx_device_time", nameof(DeviceId), OrderByType.Asc, nameof(ReportTime), OrderByType.Asc)]
[SugarIndex("idx_status_time", nameof(Status), OrderByType.Asc, nameof(ReportTime), OrderByType.Asc)]
public class WmsDeviceMaintenanceRecord : EntityBase
{
    /// <summary>维护单号（唯一，留空由服务端按编码规则生成）</summary>
    [SugarColumn(ColumnDescription = "维护单号", Length = 32)]
    [MaxLength(32)]
    public string RecordNo { get; set; } = "";

    /// <summary>设备Id（关联 wms_device.id）</summary>
    [SugarColumn(ColumnDescription = "设备ID")]
    public long DeviceId { get; set; }

    /// <summary>设备（导航，列表一次带出设备名称/编码）</summary>
    [Navigate(NavigateType.ManyToOne, nameof(DeviceId))]
    public virtual WmsDevice Device { get; set; }

    /// <summary>维护类型（1保养 2维修 3点检 4校准；库内 tinyint）</summary>
    [SugarColumn(ColumnDescription = "维护类型：1保养 2维修 3点检 4校准", ColumnDataType = "tinyint")]
    public WmsDeviceMaintenanceTypeEnum MaintenanceType { get; set; } = WmsDeviceMaintenanceTypeEnum.Maintain;

    /// <summary>标题/故障简述</summary>
    [SugarColumn(ColumnDescription = "标题/故障简述", Length = 200)]
    [MaxLength(200)]
    public string Title { get; set; } = "";

    /// <summary>详细描述</summary>
    [SugarColumn(ColumnDescription = "详细描述", ColumnDataType = "text", IsNullable = true)]
    public string? Description { get; set; }

    /// <summary>状态（1待处理 2处理中 3完成 4取消；库内 tinyint）</summary>
    [SugarColumn(ColumnDescription = "状态：1待处理 2处理中 3完成 4取消", ColumnDataType = "tinyint")]
    public WmsDeviceMaintenanceStatusEnum Status { get; set; } = WmsDeviceMaintenanceStatusEnum.Pending;

    /// <summary>报修/发起时间</summary>
    [SugarColumn(ColumnDescription = "报修/发起时间")]
    public DateTime ReportTime { get; set; } = DateTime.Now;

    /// <summary>开始处理时间</summary>
    [SugarColumn(ColumnDescription = "开始处理", IsNullable = true)]
    public DateTime? StartTime { get; set; }

    /// <summary>处理完成时间</summary>
    [SugarColumn(ColumnDescription = "处理完成", IsNullable = true)]
    public DateTime? EndTime { get; set; }

    /// <summary>处理人Id</summary>
    [SugarColumn(ColumnDescription = "处理人", IsNullable = true)]
    public long? AssigneeId { get; set; }

    /// <summary>处理措施</summary>
    [SugarColumn(ColumnDescription = "处理措施", ColumnDataType = "text", IsNullable = true)]
    public string? Solution { get; set; }

    /// <summary>工时（分钟）</summary>
    [SugarColumn(ColumnDescription = "工时(分钟)")]
    public int LaborMinutes { get; set; }

    /// <summary>总成本</summary>
    [SugarColumn(ColumnDescription = "总成本", ColumnDataType = "decimal(12,2)")]
    public decimal TotalCost { get; set; }

    /// <summary>备件明细（json：[{"code":"P001","name":"轴承","qty":2,"price":35}]）</summary>
    [SugarColumn(ColumnDescription = "备件", ColumnDataType = "json", IsNullable = true)]
    public string? PartsJson { get; set; }

    /// <summary>附件（json：[{"type":1,"name":"报修照片","url":"..."}]）</summary>
    [SugarColumn(ColumnDescription = "附件", ColumnDataType = "json", IsNullable = true)]
    public string? AttachmentsJson { get; set; }
}
