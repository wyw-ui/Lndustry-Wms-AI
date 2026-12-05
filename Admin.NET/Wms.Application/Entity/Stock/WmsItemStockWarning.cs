namespace Wms.Application;

/// <summary>
/// 分仓物料库存预警配置（wms_item_stock_warning）
///
/// 【定位】按「仓库 + 物料」维护最低/最高库存阈值（uk_sku_warehouse 唯一），
///   库存台账据此判断该物料在该仓库是否低库存/超储并给出提示；阈值只是配置数据，不参与库存数量计算。
/// 【比较口径】对象是「该仓库该物料各批次合计的可用库存」（qty − frozen_qty）：
///   冻结/待处理货实际出不了库，用总数会漏报；判断逻辑统一在 WmsItemStockWarningService，改口径只改一处。
/// 【边界】未配置或已停用的物料不做预警；台账只显示有货行，零库存的低库存提示在配置页可见。
/// 表无 is_delete 列 → 继承 EntityBase + WmsHardCrudService（物理删除）。
/// </summary>
[Tenant(WmsConst.DbConfigId)]
[SugarTable("WmsItemStockWarning", "分仓物料库存预警表")]
// 唯一键与 DDL 对齐：同一物料同一仓库只允许一条配置（uk_sku_warehouse(sku_id, warehouse_id)）
[SugarIndex("uk_sku_warehouse", nameof(SkuId), OrderByType.Asc, nameof(WarehouseId), OrderByType.Asc, IsUnique = true)]
// 按仓库查配置（页面筛选/台账按仓库汇总）走单列索引，避免只能全表扫
[SugarIndex("idx_stock_warning_wh", nameof(WarehouseId), OrderByType.Asc)]
public class WmsItemStockWarning : EntityBase
{
    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料Id")]
    public long SkuId { get; set; }

    /// <summary>物料（导航，列表带出编码/名称/规格，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>所属仓库（导航，列表带出仓库名，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>该仓库最低库存预警值（可用库存低于该值即提示低库存；0 表示不设下限；页面按整数录入）</summary>
    [SugarColumn(ColumnDescription = "该仓库最低库存预警值", Length = 18, DecimalDigits = 4)]
    public decimal MinStock { get; set; }

    /// <summary>该仓库最高库存预警值（可空；可用库存高于该值即提示超储；页面按整数录入）</summary>
    [SugarColumn(ColumnDescription = "该仓库最高库存预警值", Length = 18, DecimalDigits = 4, IsNullable = true)]
    public decimal? MaxStock { get; set; }

    /// <summary>状态（1启用 2停用；停用后不参与台账预警）</summary>
    [SugarColumn(ColumnDescription = "状态：1启用 2停用", ColumnDataType = "tinyint(1)")]
    public StatusEnum Status { get; set; } = StatusEnum.Enable;
}
