namespace Wms.Application;

/// <summary>
/// 出库预约单（原型：出库管理 → 出库预约）
/// 业务位置：出库链路第一张单据，来自销售订单/生产领料需求。
/// 流程：新增预约 → 审核 → 转出库订单
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsOutboundReserve", "WMS出库预约单")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsOutboundReserve : EntityBaseDel
{
    /// <summary>出库预约单号</summary>
    [SugarColumn(ColumnDescription = "预约单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>出库类型</summary>
    [SugarColumn(ColumnDescription = "出库类型：1销售出库 2退货出库 3调拨出库 4领料出库 5其他出库")]
    public WmsOutboundTypeEnum Type { get; set; } = WmsOutboundTypeEnum.Sale;

    /// <summary>收货方Id（销售=客户、调拨=目标仓库…）</summary>
    [SugarColumn(ColumnDescription = "收货方Id", IsNullable = true)]
    public long? MerchantId { get; set; }

    /// <summary>收货方（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(MerchantId))]
    public virtual WmsMerchant Merchant { get; set; }

    /// <summary>收货方名称（冗余）</summary>
    [SugarColumn(ColumnDescription = "收货方名称T", Length = 128)]
    [MaxLength(128)]
    public string MerchantName { get; set; } = "";

    /// <summary>关联单据号（销售订单号等）</summary>
    [SugarColumn(ColumnDescription = "关联单据号T", Length = 64)]
    [MaxLength(64)]
    public string SourceOrderNo { get; set; } = "";

    /// <summary>收货地址</summary>
    [SugarColumn(ColumnDescription = "收货地址", Length = 256)]
    [MaxLength(256)]
    public string Address { get; set; } = "";

    /// <summary>计划出库时间</summary>
    [SugarColumn(ColumnDescription = "计划出库时间", IsNullable = true)]
    public DateTime? PlanTime { get; set; }

    /// <summary>出库仓库Id</summary>
    [SugarColumn(ColumnDescription = "出库仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>出库仓库（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>优先级</summary>
    [SugarColumn(ColumnDescription = "优先级：1高 2中 3低")]
    public WmsPriorityEnum Priority { get; set; } = WmsPriorityEnum.Medium;

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1待审核 2已通过 3已驳回 4已转订单 5已取消")]
    public WmsOutboundReserveStatusEnum Status { get; set; } = WmsOutboundReserveStatusEnum.Pending;

    /// <summary>驳回/取消原因</summary>
    [SugarColumn(ColumnDescription = "驳回或取消原因T", Length = 256)]
    [MaxLength(256)]
    public string CancelReason { get; set; } = "";

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>明细（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsOutboundReserveDetail> Details { get; set; } = new();
}

/// <summary>出库预约单明细</summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsOutboundReserveDetail", "WMS出库预约单明细")]
public class WmsOutboundReserveDetail : EntityBase
{
    /// <summary>预约单Id</summary>
    [SugarColumn(ColumnDescription = "预约单Id")]
    public long ReserveId { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料Id")]
    public long SkuId { get; set; }

    /// <summary>物料（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>预期出库数量</summary>
    [SugarColumn(ColumnDescription = "预期数量", Length = 18, DecimalDigits = 4)]
    public decimal ExpectQty { get; set; }

    /// <summary>批次号（无批次业务统一存空串）</summary>
    [SugarColumn(ColumnDescription = "批次号T", Length = 64)]
    [MaxLength(64)]
    public string BatchNo { get; set; } = "";

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
