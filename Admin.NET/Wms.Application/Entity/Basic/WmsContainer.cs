﻿﻿﻿﻿﻿﻿﻿﻿﻿namespace Wms.Application;

/// <summary>
/// 容器（原型：系统设置 → 容器管理）
/// 说明：托盘/料箱等载具；库存行用 ContainerCode 记录「货在哪个容器里」，支撑并托、拆托、组托作业。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsContainer", "WMS容器表")]
[SugarIndex("index_{table}_C", nameof(Code), OrderByType.Asc, IsUnique = true)]
// 看板按「托盘当前所在库位 IN (...)」查台账托盘，无索引时全表扫；补单列索引直供该路径
[SugarIndex("idx_container_loc", nameof(CurrentLocationId), OrderByType.Asc)]
public class WmsContainer : EntityBase
{
    /// <summary>容器编码（唯一，贴码后由 PDA 扫描识别）</summary>
    [SugarColumn(ColumnDescription = "容器编码", Length = 64)]
    [Required, MaxLength(64)]
    public string Code { get; set; } = "";

    /// <summary>容器名称（便于人工识别，如 1号托盘）</summary>
    [SugarColumn(ColumnDescription = "容器名称", Length = 64)]
    [MaxLength(64)]
    public string Name { get; set; } = "";

    /// <summary>容器类型 1托盘2料箱3周转箱4铁笼（映射库内既有 container_type 列，原重复列 type 已删除）</summary>
    [SugarColumn(ColumnDescription = "容器类型 1托盘2料箱3周转箱4铁笼")]
    public WmsContainerTypeEnum ContainerType { get; set; } = WmsContainerTypeEnum.Pallet;

    /// <summary>额定载重(kg)</summary>
    [SugarColumn(ColumnDescription = "额定载重", Length = 18, DecimalDigits = 4)]
    public decimal LoadWeight { get; set; }

    /// <summary>当前所在仓库Id（空容器调拨用）</summary>
    [SugarColumn(ColumnDescription = "当前所在仓库Id", IsNullable = true)]
    public long? WarehouseId { get; set; }

    /// <summary>当前所在仓库（导航，列表带出仓库名，不落库；未指定仓库时为 null）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>当前所在库位编码</summary>
    [SugarColumn(ColumnDescription = "当前所在库位T", Length = 64)]
    [MaxLength(64)]
    public string LocationCode { get; set; } = "";

    /// <summary>状态（空闲/使用中/维修中/已报废）</summary>
    [SugarColumn(ColumnDescription = "状态：1空闲 2使用中 3维修中 4已报废")]
    public WmsContainerStatusEnum Status { get; set; } = WmsContainerStatusEnum.Idle;

    // ============================================================================
    // 【2026-10 DDL 扩展字段】以下 7 列为库内新加列（wms_container 表结构变更），
    // 按「以库内实际结构为准」补进实体；库内这些列的 COLUMN_COMMENT 均为空。
    // 【列注释同步规则】ColumnDescription 非空 → 以它为列注释；为空 → 回退读取编译产物 XML <summary>。
    // 故这 7 列的 ColumnDescription 与 XML <summary> 必须同时留空（否则启动时会把 XML 文本写进库注释），
    // 中文说明只写在 // 行注释里。
    // 另：原与 container_type 重复的 type 遗留列已删除，容器类型统一用 ContainerType → container_type。
    // ============================================================================

    // 父容器Id（组托/嵌套容器场景，空容器表示无上级）
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "父容器Id", IsNullable = true)]
    public long? ParentContainerId { get; set; }

    // 当前所在库位Id（与 location_code 冗余：编码给人看、Id 给关联查询用）
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "当前所在库位Id", IsNullable = true)]
    public long? CurrentLocationId { get; set; }

    // 上一个所在库位Id（移库轨迹，便于追溯容器从哪来）
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "上一个所在库位Id", IsNullable = true)]
    public long? PreLocationId { get; set; }

    // 当前装载数量（容器内容物合计，与 wms_container_content 明细呼应）
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "当前装载数量", IsNullable = true, Length = 12, DecimalDigits = 4)]
    public decimal? CurrentUnitQty { get; set; }

    // 最大装载数量（件；0/null=不设上限）——库位看板「快捷入库」按此校验入库数量上限
    /// <summary>最大装载数量（件，0=不设上限）</summary>
    [SugarColumn(ColumnDescription = "最大装载数量（件，0=不设上限）", IsNullable = true, Length = 12, DecimalDigits = 4)]
    public decimal? MaxUnitQty { get; set; }

    // 容器长（与宽高一起用于库位容量校验/上架算法）
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "容器长", IsNullable = true, Length = 12, DecimalDigits = 4)]
    public decimal? ContainerLong { get; set; }

    // 容器宽
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "容器宽", IsNullable = true, Length = 12, DecimalDigits = 4)]
    public decimal? ContainerWide { get; set; }

    // 容器高
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "容器高", IsNullable = true, Length = 12, DecimalDigits = 4)]
    public decimal? ContainerHeight { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
