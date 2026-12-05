namespace Wms.Application;

/// <summary>
/// 库位预占用（DDL 契约表：wms_location_reservation，无独立页面，仅供业务服务调用）
/// 用途：入库目标位 / 出库源位 / 移库 / 盘点冻结时登记一条预占，防止同一库位被并发任务争用；
///       设备任务结束时（完成/删除/作废）删除对应预占，超时行可由定时任务置「已过期」清理。
/// 【与 DDL 的对应】以库内实际结构为准：
///   1. 表内无 is_delete / delete_time → 继承 EntityBaseId；服务层显式实现增删改查（物理删除），
///      不套用 WmsCrudService/WmsHardCrudService（两者强制要求 EntityBase，CodeFirst 会给表补列）；
///   2. 审计列名是 created_by / created_time / updated_time（不是框架默认的 create_user_id / create_time /
///      update_time），因此属性沿用框架名 CreateUserId / CreateTime / UpdateTime，再用 ColumnName 映射到
///      实际列——既对齐库结构，又能复用框架审计 AOP 自动赋值；
///   3. reserve_type 为 varchar 契约值（见 WmsLocationReserveType 常量，不建整数枚举）；
///      status 为 tinyint，用 ColumnDataType 固定列类型，避免 CodeFirst 把 tinyint 改成 int。
/// 【唯一键】uk_loc_task(location_id, task_id)：同一任务对同一库位只能有一条预占，写入需幂等。
/// </summary>
[Tenant(WmsConst.DbConfigId)]
[SugarTable("WmsLocationReservation", "WMS库位预占用表")]
// 三个索引与库内实际索引同名，CodeFirst 启动时校验到已存在则不会重建
[SugarIndex("uk_loc_task", nameof(LocationId), OrderByType.Asc, nameof(TaskId), OrderByType.Asc, IsUnique = true)]
[SugarIndex("idx_task", nameof(TaskId), OrderByType.Asc)]
[SugarIndex("idx_status_expire", nameof(Status), OrderByType.Asc, nameof(ExpireTime), OrderByType.Asc)]
public class WmsLocationReservation : EntityBaseId
{
    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库ID")]
    public long WarehouseId { get; set; }

    /// <summary>库位Id</summary>
    [SugarColumn(ColumnDescription = "库位ID")]
    public long LocationId { get; set; }

    /// <summary>占用任务Id（wms_task.id）</summary>
    [SugarColumn(ColumnDescription = "占用任务ID")]
    public long TaskId { get; set; }

    /// <summary>任务号（冗余，便于排查）</summary>
    [SugarColumn(ColumnDescription = "任务号(冗余,便于排查)", Length = 64, IsNullable = true)]
    [MaxLength(64)]
    public string? TaskNo { get; set; }

    /// <summary>占用类型：Inbound 入库目标位 / Outbound 出库源位 / Move 移库 / Count 盘点冻结</summary>
    [SugarColumn(ColumnDescription = "占用类型:Inbound(入库目标位)/Outbound(出库源位)/Move(移库)/Count(盘点冻结)", Length = 16)]
    [MaxLength(16)]
    public string ReserveType { get; set; } = "";

    /// <summary>预占数量（出库=预占件数，入库=占用容量）</summary>
    [SugarColumn(ColumnDescription = "预占数量(出库=预占件数,入库=占用容量)", Length = 18, DecimalDigits = 4)]
    public decimal ReservedQty { get; set; }

    /// <summary>状态：0预占 1已消耗(任务完成) 2已释放(取消) 3已过期</summary>
    [SugarColumn(ColumnDescription = "状态:0预占 1已消耗(任务完成) 2已释放(取消) 3已过期", ColumnDataType = "tinyint")]
    public WmsLocationReserveStatusEnum Status { get; set; } = WmsLocationReserveStatusEnum.Reserved;

    /// <summary>预占过期时间，为空表示不自动过期</summary>
    [SugarColumn(ColumnDescription = "预占过期时间,超时由定时任务释放", IsNullable = true)]
    public DateTime? ExpireTime { get; set; }

    /// <summary>实际释放时间</summary>
    [SugarColumn(ColumnDescription = "实际释放时间", IsNullable = true)]
    public DateTime? ReleasedTime { get; set; }

    /// <summary>创建人Id（DDL 列名 created_by；沿用框架属性名以复用审计 AOP 自动赋值）</summary>
    [SugarColumn(ColumnName = "created_by", ColumnDescription = "创建人ID", IsNullable = true, IsOnlyIgnoreUpdate = true)]
    public long? CreateUserId { get; set; }

    /// <summary>创建时间（DDL 列名 created_time）</summary>
    [SugarColumn(ColumnName = "created_time", ColumnDescription = "创建时间", IsOnlyIgnoreUpdate = true)]
    public DateTime CreateTime { get; set; }

    /// <summary>更新时间（DDL 列名 updated_time；库内另有 ON UPDATE，普通 UPDATE 由数据库兜底刷新）</summary>
    [SugarColumn(ColumnName = "updated_time", ColumnDescription = "更新时间")]
    public DateTime UpdateTime { get; set; } = DateTime.Now;

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 255, IsNullable = true)]
    [MaxLength(255)]
    public string? Remark { get; set; }
}
