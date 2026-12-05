namespace Wms.Application;

/// <summary>
/// 立库WCS设备档案表（wms_device：堆垛机/穿梭车/输送线等设备台账）
///
/// 说明：设备类型/状态在库内为 tinyint(1)（注意带显示宽度 1，与其它表的裸 tinyint 不同），
/// 实体属性必须用 [SugarColumn(ColumnDataType = "tinyint(1)")] 逐字对齐，否则 CodeFirst 会触发列变更。
/// 库内唯一键名为 wcs_device_pk(device_code)（WCS 遗留命名），此处按原名声明保持一致。
/// 表无 is_delete 列 → 继承 EntityBase + WmsHardCrudService 物理删除。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsDevice", "立库WCS设备档案表")]
[SugarIndex("wcs_device_pk", nameof(DeviceCode), OrderByType.Asc, IsUnique = true)]
public class WmsDevice : EntityBase
{
    /// <summary>设备编码（唯一，贴码/对接 WCS 的标识）。留空时由 WmsDeviceService.Add 按设备名称自动生成。
    /// 不标 [Required]：框架模型校验会挡在动作方法之外，留空生成必须放行，由服务端兜底。</summary>
    [SugarColumn(ColumnDescription = "设备编码", Length = 64)]
    [MaxLength(64)]
    public string DeviceCode { get; set; } = "";

    /// <summary>设备名称</summary>
    [SugarColumn(ColumnDescription = "设备名称", Length = 128)]
    [Required, MaxLength(128)]
    public string DeviceName { get; set; } = "";

    /// <summary>设备类型（1-堆垛机 2-穿梭车 3-输送线 4-升降机 5-扫码设备；库内 tinyint(1)）</summary>
    [SugarColumn(ColumnDescription = "设备类型 1-堆垛机 2-穿梭车 3-输送线 4-升降机 5-扫码设备", ColumnDataType = "tinyint(1)")]
    public WmsDeviceTypeEnum DeviceType { get; set; } = WmsDeviceTypeEnum.Stacker;

    /// <summary>所属仓库Id（设备与巷道的绑定统一由 wms_aisle.stacker_device_id 维护，设备表不再保存巷道）</summary>
    [SugarColumn(ColumnDescription = "所属仓库")]
    public long WarehouseId { get; set; }

    /// <summary>所属仓库（导航，仅用于列表带出仓库名，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>状态（0-停用 1-正常 2-故障 3-维护中；库内 tinyint(1)）</summary>
    [SugarColumn(ColumnDescription = "状态 0-停用 1-正常 2-故障 3-维护中", ColumnDataType = "tinyint(1)")]
    public WmsDeviceStatusEnum Status { get; set; } = WmsDeviceStatusEnum.Normal;

    /// <summary>维保周期（天）：上次维保时间 + 本周期 = 维保到期日</summary>
    [SugarColumn(ColumnDescription = "维保周期(天)", IsNullable = true)]
    public int? MaintainCycle { get; set; }

    /// <summary>上次维保时间（新增维护记录时同步为记录的报修时间）</summary>
    [SugarColumn(ColumnDescription = "上次维保时间", IsNullable = true)]
    public DateTime? LastMaintainTime { get; set; }

    /// <summary>提醒天数（列名沿用 next_maintain_time）：维保到期日 ≤ 今天 + 提醒天数 时标记设备待维护</summary>
    [SugarColumn(ColumnDescription = "提醒天数", IsNullable = true)]
    public int? NextMaintainTime { get; set; }

    /// <summary>设备通讯IP</summary>
    [SugarColumn(ColumnDescription = "设备通讯IP", Length = 32, IsNullable = true)]
    [MaxLength(32)]
    public string? DeviceIp { get; set; }

    /// <summary>通讯端口</summary>
    [SugarColumn(ColumnDescription = "通讯端口", IsNullable = true)]
    public int? Port { get; set; }

    /// <summary>通讯协议（OPC UA/TCP/Modbus，自由文本）</summary>
    [SugarColumn(ColumnDescription = "通讯协议 OPC UA/TCP/Modbus", Length = 32, IsNullable = true)]
    [MaxLength(32)]
    public string? ProtocolType { get; set; }

    /// <summary>前X坐标（库内注释如此，用于匹配算法计算距离最近设备）</summary>
    [SugarColumn(ColumnDescription = "前X坐标，用于匹配算法计算距离最近设备", IsNullable = true)]
    public int? CurrentX { get; set; }

    /// <summary>当前Y坐标</summary>
    [SugarColumn(ColumnDescription = "当前Y坐标", IsNullable = true)]
    public int? CurrentY { get; set; }

    /// <summary>当前Z坐标</summary>
    [SugarColumn(ColumnDescription = "当前Z坐标", IsNullable = true)]
    public int? CurrentZ { get; set; }

    /// <summary>设备优先级（库内注释：设备自身优先级，避让算法中高优先级设备可要求低优先级让路；默认 1）</summary>
    [SugarColumn(ColumnDescription = "设备自身优先级，避让算法中高优先级设备可要求低优先级让路", IsNullable = true)]
    public int? Priority { get; set; } = 1;
}
