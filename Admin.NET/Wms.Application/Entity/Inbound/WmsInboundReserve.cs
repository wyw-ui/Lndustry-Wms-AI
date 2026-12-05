namespace Wms.Application;

/// <summary>
/// 入库预约单（原型：入库管理 → 入库预约）
/// 业务位置：入库链路的第一张单据。
/// 流程：新增预约 → 审核 → 开始入库（自动生成入库单） → 预约单置为「已转入库单」
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsInboundReserve", "WMS入库预约单")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsInboundReserve : EntityBaseDel
{
    /// <summary>入库预约单号（RKYY202610200001）</summary>
    [SugarColumn(ColumnDescription = "预约单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>入库类型（采购/退货/调拨/归还/生产/其他）</summary>
    [SugarColumn(ColumnDescription = "入库类型：1采购入库 2退货入库 3调拨入库 4归还入库 5生产入库 6其他入库")]
    public WmsInboundTypeEnum Type { get; set; } = WmsInboundTypeEnum.Purchase;

    /// <summary>来源方Id（采购=供应商、退货=客户、调拨=源仓库…统一落到往来单位）</summary>
    [SugarColumn(ColumnDescription = "来源方Id", IsNullable = true)]
    public long? MerchantId { get; set; }

    /// <summary>来源方（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(MerchantId))]
    public virtual WmsMerchant Merchant { get; set; }

    /// <summary>来源方名称（冗余保存，避免往来单位改名后历史单据显示变化）</summary>
    [SugarColumn(ColumnDescription = "来源方名称T", Length = 128)]
    [MaxLength(128)]
    public string MerchantName { get; set; } = "";

    /// <summary>关联单据号（采购订单号/退货单号等，来自上游 ERP/MES）</summary>
    [SugarColumn(ColumnDescription = "关联单据号T", Length = 64)]
    [MaxLength(64)]
    public string SourceOrderNo { get; set; } = "";

    /// <summary>预计到货时间</summary>
    [SugarColumn(ColumnDescription = "预计到货时间", IsNullable = true)]
    public DateTime? ExpectTime { get; set; }

    /// <summary>收货仓库Id</summary>
    [SugarColumn(ColumnDescription = "收货仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>收货仓库（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>优先级（高/中/低）</summary>
    [SugarColumn(ColumnDescription = "优先级：1高 2中 3低")]
    public WmsPriorityEnum Priority { get; set; } = WmsPriorityEnum.Medium;

    /// <summary>是否需要质检（转入库单时随单传递，控制收货后走质检还是直接上架；默认需要质检）</summary>
    [SugarColumn(ColumnDescription = "是否需要质检")]
    public bool NeedQc { get; set; } = true;

    /// <summary>状态（待审核→已通过→已转入库单 / 已驳回 / 已取消）</summary>
    [SugarColumn(ColumnDescription = "状态：1待审核 2已通过 3已驳回 4已转入库单 5已取消")]
    public WmsInboundReserveStatusEnum Status { get; set; } = WmsInboundReserveStatusEnum.Pending;

    /// <summary>驳回/取消原因</summary>
    [SugarColumn(ColumnDescription = "驳回或取消原因T", Length = 256)]
    [MaxLength(256)]
    public string CancelReason { get; set; } = "";

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>明细（导航，1:N）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsInboundReserveDetail> Details { get; set; } = new();
}

/// <summary>入库预约单明细</summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsInboundReserveDetail", "WMS入库预约单明细")]
public class WmsInboundReserveDetail : EntityBase
{
    /// <summary>预约单Id</summary>
    [SugarColumn(ColumnDescription = "预约单Id")]
    public long ReserveId { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料Id")]
    public long SkuId { get; set; }

    /// <summary>物料（导航，列表带出编码/名称/单位）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>预期数量</summary>
    [SugarColumn(ColumnDescription = "预期数量", Length = 18, DecimalDigits = 4)]
    public decimal ExpectQty { get; set; }

    // 预约阶段不录批次：批次由「开始入库」转入库单时统一生成并关联批次主数据
    // （原 BatchNo 字段已删除，对应表列 batch_no 一并移除）

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
