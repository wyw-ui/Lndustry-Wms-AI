namespace Wms.Application;

/// <summary>
/// 容器装载明细（托盘/料箱内容物，原先只有 current_unit_qty 计数）
///
/// 说明：记录「哪个容器里装了哪个物料、多少量」，是并托/拆托/组托作业的数据基础；
/// 库内 uk_container_sku_batch 使用了 ifnull(batch_id,0) 表达式索引，
/// SqlSugar 的 SugarIndex 不支持表达式索引，故不声明（CodeFirst 对已有索引只增不删不改），
/// 唯一性由服务层 Add 校验兜底。
/// 表无 is_delete 列 → 继承 EntityBase + WmsHardCrudService 物理删除。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsContainerContent", "容器装载明细（托盘/料箱内容物，原先只有 current_unit_qty 计数）")]
// 看板/盘点按「容器 Id IN (...)」取装载明细，补单列索引（普通列可声明，区别于上面的表达式唯一索引）
[SugarIndex("idx_content_container", nameof(ContainerId), OrderByType.Asc)]
public class WmsContainerContent : EntityBase
{
    /// <summary>容器Id（装载行挂在哪个托盘/料箱上）</summary>
    [SugarColumn(ColumnDescription = "容器ID")]
    public long ContainerId { get; set; }

    /// <summary>容器（导航，仅用于列表带出容器编码，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(ContainerId))]
    public virtual WmsContainer Container { get; set; }

    /// <summary>当前所在库位Id（容器装载时所在库位冗余，空表示不在库位上）</summary>
    [SugarColumn(ColumnDescription = "当前所在库位ID", IsNullable = true)]
    public long? LocationId { get; set; }

    /// <summary>所在库位（导航，仅用于列表带出库位编码，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(LocationId))]
    public virtual WmsLocation Location { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "SKU ID")]
    public long SkuId { get; set; }

    /// <summary>物料（导航，仅用于列表带出物料名称，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>批次Id（空表示批次混装未区分）</summary>
    [SugarColumn(ColumnDescription = "批次ID", IsNullable = true)]
    public long? BatchId { get; set; }

    /// <summary>批次（导航，仅用于列表带出批次号，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(BatchId))]
    public virtual WmsBatch Batch { get; set; }

    /// <summary>装载数量</summary>
    [SugarColumn(ColumnDescription = "装载数量", Length = 18, DecimalDigits = 4)]
    public decimal Quantity { get; set; }

    /// <summary>锁定数量（被出库预占等冻结的部分，可用 = Quantity - LockedQuantity）</summary>
    [SugarColumn(ColumnDescription = "锁定数量", Length = 18, DecimalDigits = 4)]
    public decimal LockedQuantity { get; set; }

    /// <summary>质量状态（1-合格 2-待检 3-不合格 4-冻结）</summary>
    [SugarColumn(ColumnDescription = "1-合格 2-待检 3-不合格 4-冻结", ColumnDataType = "tinyint")]
    public WmsContainerQualityEnum QualityStatus { get; set; } = WmsContainerQualityEnum.Qualified;

    /// <summary>来源单号（收货/移入等来源单据，便于追溯这货从哪来）</summary>
    [SugarColumn(ColumnDescription = "来源单号", Length = 64, IsNullable = true)]
    [MaxLength(64)]
    public string? SourceOrderNo { get; set; }

    /// <summary>状态（1-在库 2-锁定 3-已清空）</summary>
    [SugarColumn(ColumnDescription = "1-在库 2-锁定 3-已清空", ColumnDataType = "tinyint")]
    public WmsContainerContentStatusEnum Status { get; set; } = WmsContainerContentStatusEnum.InStock;

    /// <summary>库存单位快照（取物料单位，物料改单位后历史装载行不受影响）</summary>
    [SugarColumn(ColumnDescription = "库存单位快照", Length = 255, IsNullable = true)]
    public string? Unit { get; set; }
}
