namespace Wms.Application;

/// <summary>
/// 物理巷道（原型：系统设置 → 仓储信息 → 巷道管理）
/// 说明：仓库 → 巷道 → 库位 三级建模；巷道是一排货架形成的物理通道，
///       库位通过 aisle_id 挂在巷道下（库区 zone_id 为可选的逻辑分组，二者并存）。
/// 【与 DDL 的对应】实体严格对齐库内 wms_aisle 实际结构（以 SHOW CREATE 为准）：
///   本表无 is_delete 软删列 → 继承 EntityBase（非 EntityBaseDel），删除走物理删除
///   （服务基类为 WmsHardCrudService）；status 为 tinyint(1启用 0停用)，
///   用 ColumnDataType="tinyint" 固定列类型，避免 CodeFirst 把 tinyint 改成 int。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsAisle", "WMS物理巷道表")]
// 三个索引与库内实际索引同名，CodeFirst 启动时校验到已存在则不会重建
[SugarIndex("uk_aisle_wh_code", nameof(WarehouseId), OrderByType.Asc, nameof(Code), OrderByType.Asc, IsUnique = true)]
[SugarIndex("uk_aisle_id_wh", nameof(Id), OrderByType.Asc, nameof(WarehouseId), OrderByType.Asc, IsUnique = true)]
[SugarIndex("idx_aisle_wh_status", nameof(WarehouseId), OrderByType.Asc, nameof(Status), OrderByType.Asc)]
public class WmsAisle : EntityBase
{
    /// <summary>所属仓库Id</summary>
    [SugarColumn(ColumnDescription = "所属仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>所属仓库（导航，仅用于列表带出仓库名，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>巷道编码（仓库内唯一，如 A01）。留空时由 WmsAisleService.Add 按巷道名称自动生成。
    /// 不标 [Required]：框架模型校验会挡在动作方法之外，留空生成必须放行，由服务端兜底。</summary>
    [SugarColumn(ColumnDescription = "巷道编码，仓库内唯一", Length = 32)]
    [MaxLength(32)]
    public string Code { get; set; } = "";

    /// <summary>巷道名称</summary>
    [SugarColumn(ColumnDescription = "巷道名称", Length = 128)]
    [Required, MaxLength(128)]
    public string Name { get; set; } = "";

    /// <summary>仓库平面图 X 坐标（排/行号，可选）</summary>
    [SugarColumn(ColumnDescription = "仓库平面图X坐标，排/行号", IsNullable = true)]
    public int? RowNo { get; set; }

    /// <summary>仓库平面图 Y 坐标（列号，可选）</summary>
    [SugarColumn(ColumnDescription = "仓库平面图Y坐标，列号", IsNullable = true)]
    public int? ColNo { get; set; }

    /// <summary>
    /// 绑定的堆垛机设备Id（可选，关联 wms_device.id，设备类型应为堆垛机）。
    /// 3D 看板按本字段判断是否画堆垛机（未绑定的巷道仍返回库位）；同一台堆垛机可通过两侧巷道服务左右两排货架。
    /// </summary>
    [SugarColumn(ColumnDescription = "绑定的堆垛机设备Id", IsNullable = true)]
    public long? StackerDeviceId { get; set; }

    /// <summary>
    /// 关联排号（可选）：指向同仓库另一条巷道的 row_no。
    /// 用于把「隔壁巷道」关联到同一台堆垛机：有本字段的巷道，其堆垛机可左右操作，
    /// 并能通过关联排号找到对面巷道的库位。3D 看板按该字段配对左右货架。
    /// </summary>
    [SugarColumn(ColumnDescription = "关联排号，指向同仓库另一条巷道的排号", IsNullable = true)]
    public int? RelatedRowNo { get; set; }

    /// <summary>巷道长度（米，可选）</summary>
    [SugarColumn(ColumnDescription = "巷道长度，可选", Length = 12, DecimalDigits = 3, IsNullable = true)]
    public decimal? Length { get; set; }

    /// <summary>巷道宽度（米，可选）</summary>
    [SugarColumn(ColumnDescription = "巷道宽度，可选", Length = 12, DecimalDigits = 3, IsNullable = true)]
    public decimal? Width { get; set; }

    /// <summary>状态：1启用 0停用（tinyint 契约值，见 WmsAisleStatusEnum 说明）</summary>
    [SugarColumn(ColumnDescription = "状态：1启用，0停用", ColumnDataType = "tinyint")]
    public WmsAisleStatusEnum Status { get; set; } = WmsAisleStatusEnum.Enable;

    /// <summary>备注（可空）</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 500, IsNullable = true)]
    [MaxLength(500)]
    public string? Remark { get; set; }
}
