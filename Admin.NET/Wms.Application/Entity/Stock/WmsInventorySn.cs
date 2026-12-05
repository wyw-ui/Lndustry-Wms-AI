namespace Wms.Application;

/// <summary>
/// 库存序列号台账（SN 管理）
///
/// 【定位】物料开启 is_sn_manage 后，收货时按「实收件数」逐件登记序列号，形成单件级追溯档案；
///   序列号是库存的补充台账，不参与库存数量计算 —— 数量仍由 WmsInventory / 装载明细统计，
///   SN 只回答「这一件货在哪里、什么时候进来的、什么时候出去的」。
/// 【唯一性】同一仓库 + 同一物料下序列号唯一（uk_inv_sn_wh_sku_code），
///   同一物理 SN 不允许重复入库；跨仓库暂不限制，便于不同仓各自维护。
/// 【出库核销】P0 采用手工核销（库存 SN 页选中在库 SN → 标记已出库），
///   只改 SN 状态与出库单号/时间，不重复扣库存（库存扣减仍由出库/复核链路负责）。
/// 表无 is_delete 列 → 继承 EntityBase（与库存台账一致，不做软删）。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsInventorySn", "WMS库存序列号台账")]
[SugarIndex("uk_inv_sn_wh_sku_code", nameof(WarehouseId), OrderByType.Asc, nameof(SkuId), OrderByType.Asc, nameof(SnCode), OrderByType.Asc, IsUnique = true)]
[SugarIndex("idx_inv_sn_sku", nameof(SkuId), OrderByType.Asc)]
public class WmsInventorySn : EntityBase
{
    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>所属仓库（导航，列表带出仓库名，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料Id")]
    public long SkuId { get; set; }

    /// <summary>物料（导航，列表带出编码/名称/规格，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>批次号（非批次物料为空串，与库存批次口径一致）</summary>
    [SugarColumn(ColumnDescription = "批次号", Length = 64)]
    [MaxLength(64)]
    public string BatchNo { get; set; } = "";

    /// <summary>序列号（单件唯一识别码，扫码/手工录入）</summary>
    [SugarColumn(ColumnDescription = "序列号", Length = 128)]
    [Required, MaxLength(128)]
    public string SnCode { get; set; } = "";

    /// <summary>状态（1在库 2已出库）</summary>
    [SugarColumn(ColumnDescription = "状态：1在库 2已出库")]
    public WmsInventorySnStatusEnum Status { get; set; } = WmsInventorySnStatusEnum.InStock;

    /// <summary>入库单Id</summary>
    [SugarColumn(ColumnDescription = "入库单Id", IsNullable = true)]
    public long? InboundOrderId { get; set; }

    /// <summary>入库单号</summary>
    [SugarColumn(ColumnDescription = "入库单号", Length = 32)]
    [MaxLength(32)]
    public string InboundOrderNo { get; set; } = "";

    /// <summary>入库时间（登记时间）</summary>
    [SugarColumn(ColumnDescription = "入库时间", IsNullable = true)]
    public DateTime? InboundTime { get; set; }

    /// <summary>出库单号（手工核销时录入，可空）</summary>
    [SugarColumn(ColumnDescription = "出库单号", Length = 32)]
    [MaxLength(32)]
    public string OutboundOrderNo { get; set; } = "";

    /// <summary>出库时间（核销时间）</summary>
    [SugarColumn(ColumnDescription = "出库时间", IsNullable = true)]
    public DateTime? OutboundTime { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
