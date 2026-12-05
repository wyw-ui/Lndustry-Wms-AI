﻿namespace Wms.Application;

/// <summary>
/// 库位/货位（原型：系统设置 → 仓储信息 → 库位管理，支持批量配置）
/// 说明：库存的最小落位单元；库位必属一个物理巷道（aisle_id NOT NULL），
///       库区（zone_id）为可选的逻辑分组（NULL 表示未划分库区）。
///       编码规则形如 A01-01-02（库位编码规则可后续接「编码规则」模块）。
/// 【与 DDL 的对应】实体严格对齐库内 wms_location 实际结构（以 SHOW CREATE 为准）：
///   本表无 is_delete 软删列 → 继承 EntityBase（非 EntityBaseDel），删除走物理删除
///   （服务基类为 WmsHardCrudService）；location_type / status 为 varchar 契约字符串
///   （见 WmsLocationType / WmsLocationStatus 常量说明，不建整数枚举）。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsLocation", "WMS库位表")]
// 三个唯一索引与库内实际索引同名，CodeFirst 启动时校验到已存在则不会重建
[SugarIndex("uk_location_wh_code", nameof(WarehouseId), OrderByType.Asc, nameof(Code), OrderByType.Asc, IsUnique = true)]
[SugarIndex("uk_location_id_wh", nameof(Id), OrderByType.Asc, nameof(WarehouseId), OrderByType.Asc, IsUnique = true)]
public class WmsLocation : EntityBase
{
    /// <summary>所属仓库Id</summary>
    [SugarColumn(ColumnDescription = "所属仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>所属仓库（导航，列表带出仓库名，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>所属物理巷道Id</summary>
    [SugarColumn(ColumnDescription = "所属物理巷道Id")]
    public long AisleId { get; set; }

    /// <summary>所属巷道（导航，列表带出巷道编码/名称，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(AisleId))]
    public virtual WmsAisle Aisle { get; set; }

    /// <summary>所属库区Id（可空，NULL 表示未划分库区）</summary>
    [SugarColumn(ColumnDescription = "所属库区Id，NULL表示未划分库区", IsNullable = true)]
    public long? ZoneId { get; set; }

    /// <summary>所属库区（导航，列表带出库区名，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(ZoneId))]
    public virtual WmsZone Zone { get; set; }

    /// <summary>库位编码（仓库内唯一，如 A01-01-02）</summary>
    [SugarColumn(ColumnDescription = "库位编码，仓库内唯一", Length = 64)]
    [Required, MaxLength(64)]
    public string Code { get; set; } = "";

    /// <summary>库位名称（可空；批量生成时按「巷道号 列N 层N」规则自动带出，如 A01 列1 层2）</summary>
    [SugarColumn(ColumnDescription = "库位名称", Length = 64, IsNullable = true)]
    [MaxLength(64)]
    public string? Name { get; set; }

    /// <summary>库位类型：PALLET托盘位/BOX箱位/FLOOR地堆/PICK拣选位/CACHE缓存库位（默认 PALLET）</summary>
    [SugarColumn(ColumnDescription = "库位类型：PALLET托盘位/BOX箱位/FLOOR地堆/PICK拣选位/CACHE缓存库位", Length = 32)]
    [Required, MaxLength(32)]
    public string LocationType { get; set; } = WmsLocationType.Pallet;

    /// <summary>巷道内排号（行号，可选）</summary>
    [SugarColumn(ColumnDescription = "巷道内排号，行号", IsNullable = true)]
    public int? RowNo { get; set; }

    /// <summary>巷道内列号（可选）</summary>
    [SugarColumn(ColumnDescription = "巷道内列号", IsNullable = true)]
    public int? ColNo { get; set; }

    /// <summary>层号（可选）</summary>
    [SugarColumn(ColumnDescription = "层号", IsNullable = true)]
    public int? LayerNo { get; set; }

    /// <summary>前后位（同巷道同行列层的深位排序）：1=前位, 2=后位（单深库位恒为 1）</summary>
    [SugarColumn(ColumnDescription = "前后位：1=前位,2=后位", ColumnDataType = "tinyint", IsNullable = true)]
    public int? DepthNo { get; set; } = 1;

    /// <summary>是否双深位：1=双深, 2=单深（默认单深；双深巷道同一行列层生成前后两个库位）</summary>
    // 注意：ColumnDataType 直接给出完整 enum 类型，不能再配 Length（否则 SqlSugar 会拼成 enum('1','2')(1) 报 SQL 错）
    [SugarColumn(ColumnDescription = "是否双深位：1=双深,2=单深", ColumnDataType = "enum('1','2')", IsNullable = true)]
    public string? DepthType { get; set; } = "2";

    /// <summary>最大承重（kg，可选）</summary>
    [SugarColumn(ColumnDescription = "最大承重，可选", Length = 12, DecimalDigits = 3, IsNullable = true)]
    public decimal? MaxWeight { get; set; }

    /// <summary>最大容积（m³，可选）</summary>
    [SugarColumn(ColumnDescription = "最大容积，可选", Length = 12, DecimalDigits = 3, IsNullable = true)]
    public decimal? MaxVolume { get; set; }

    /// <summary>库位状态：AVAILABLE可用/DISABLED禁用/LOCKED锁定（默认 AVAILABLE；占用与否由库存表体现）</summary>
    [SugarColumn(ColumnDescription = "库位状态：AVAILABLE可用/DISABLED禁用/LOCKED锁定", Length = 16)]
    [Required, MaxLength(16)]
    public string Status { get; set; } = WmsLocationStatus.Available;

    /// <summary>备注（可空）</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 500, IsNullable = true)]
    [MaxLength(500)]
    public string? Remark { get; set; }
}
