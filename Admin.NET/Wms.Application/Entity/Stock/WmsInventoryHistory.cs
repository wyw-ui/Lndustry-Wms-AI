namespace Wms.Application;

/// <summary>
/// 库存流水（出入库记录）
/// 设计要点：
///   1. 只增不改不删 —— 每一次库存变动都追加一条，形成可审计的库存台账
///   2. 方向 Direction 的判定口径：可用库存增加=入库，可用库存减少=出库（冻结使可用减少→出库，解冻→入库）
///   3. ChangeQty 为本次总数变化量；ChangeFrozenQty 为冻结数变化量（两者通常只有一个非 0）
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsInventoryHistory", "WMS库存流水")]
[SugarIndex("index_{table}_BT", nameof(BizNo), OrderByType.Asc)]
public class WmsInventoryHistory : EntityBase
{
    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>库位Id</summary>
    [SugarColumn(ColumnDescription = "库位Id")]
    public long LocationId { get; set; }

    /// <summary>库位编码（冗余）</summary>
    [SugarColumn(ColumnDescription = "库位编码", Length = 64)]
    [MaxLength(64)]
    public string LocationCode { get; set; } = "";

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料Id")]
    public long SkuId { get; set; }

    /// <summary>物料（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>批次号</summary>
    [SugarColumn(ColumnDescription = "批次号T", Length = 64)]
    [MaxLength(64)]
    public string BatchNo { get; set; } = "";

    /// <summary>容器编码</summary>
    [SugarColumn(ColumnDescription = "容器编码", Length = 64)]
    [MaxLength(64)]
    public string ContainerCode { get; set; } = "";

    /// <summary>操作类型（采购入库/销售出库/移库/盘盈…）</summary>
    [SugarColumn(ColumnDescription = "操作类型：1采购入库 2退货入库 3生产入库 4其他入库 5销售出库 6领料出库 7调拨出库 8其他出库 9移库 10盘盈 11盘亏 12损益调整 13冻结 14解冻")]
    public WmsStockOperTypeEnum OperType { get; set; }

    /// <summary>方向（可用库存增加=入库，减少=出库）</summary>
    [SugarColumn(ColumnDescription = "方向：1入库 2出库")]
    public WmsDirectionEnum Direction { get; set; }

    /// <summary>库存总数变化量</summary>
    [SugarColumn(ColumnDescription = "变化数量", Length = 18, DecimalDigits = 4)]
    public decimal ChangeQty { get; set; }

    /// <summary>冻结数变化量</summary>
    [SugarColumn(ColumnDescription = "冻结变化", Length = 18, DecimalDigits = 4)]
    public decimal ChangeFrozenQty { get; set; }

    /// <summary>变动前总数</summary>
    [SugarColumn(ColumnDescription = "变动前总数", Length = 18, DecimalDigits = 4)]
    public decimal BeforeQty { get; set; }

    /// <summary>变动后总数</summary>
    [SugarColumn(ColumnDescription = "变动后总数", Length = 18, DecimalDigits = 4)]
    public decimal AfterQty { get; set; }

    /// <summary>变动后冻结数</summary>
    [SugarColumn(ColumnDescription = "变动后冻结数", Length = 18, DecimalDigits = 4)]
    public decimal AfterFrozenQty { get; set; }

    /// <summary>来源单据类型（入库单/出库订单/操作单/盘点单…中文说明）</summary>
    [SugarColumn(ColumnDescription = "来源单据类型", Length = 32)]
    [MaxLength(32)]
    public string BizType { get; set; } = "";

    /// <summary>来源单据Id</summary>
    [SugarColumn(ColumnDescription = "来源单据Id", IsNullable = true)]
    public long? BizId { get; set; }

    /// <summary>来源单号</summary>
    [SugarColumn(ColumnDescription = "来源单号", Length = 32)]
    [MaxLength(32)]
    public string BizNo { get; set; } = "";

    /// <summary>备注（移库时记录目标库位，便于追溯）</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
