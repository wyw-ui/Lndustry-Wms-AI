namespace Wms.Application;

/// <summary>
/// 入库单（原型：入库管理 → 入库单）
/// 业务位置：入库链路的执行单据，由「入库预约单」审核通过后生成，也可手工新增。
/// 流程：待收货 →(开始收货/分配收货员)  收货中 →(完成收货) 待质检 →(质检通过) 待上架 →(上架完成) 已完成
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsInboundOrder", "WMS入库单")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsInboundOrder : EntityBaseDel
{
    /// <summary>入库单号</summary>
    [SugarColumn(ColumnDescription = "入库单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>来源预约单Id（手工新增时为空）</summary>
    [SugarColumn(ColumnDescription = "来源预约单Id", IsNullable = true)]
    public long? ReserveId { get; set; }

    /// <summary>来源预约单号（冗余，便于列表直接展示）</summary>
    [SugarColumn(ColumnDescription = "来源预约单号", Length = 32)]
    [MaxLength(32)]
    public string ReserveNo { get; set; } = "";

    /// <summary>入库类型</summary>
    [SugarColumn(ColumnDescription = "入库类型：1采购入库 2退货入库 3调拨入库 4归还入库 5生产入库 6其他入库")]
    public WmsInboundTypeEnum Type { get; set; } = WmsInboundTypeEnum.Purchase;

    /// <summary>来源方名称</summary>
    [SugarColumn(ColumnDescription = "来源方名称T", Length = 128)]
    [MaxLength(128)]
    public string MerchantName { get; set; } = "";

    /// <summary>收货仓库Id</summary>
    [SugarColumn(ColumnDescription = "收货仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>收货仓库（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>收货员用户Id（原型：分配收货员）</summary>
    [SugarColumn(ColumnDescription = "收货员Id", IsNullable = true)]
    public long? ReceiverUserId { get; set; }

    /// <summary>收货员姓名</summary>
    [SugarColumn(ColumnDescription = "收货员姓名T", Length = 32)]
    [MaxLength(32)]
    public string ReceiverUserName { get; set; } = "";

    /// <summary>是否需要质检（关闭则收货后直接进入上架环节）</summary>
    [SugarColumn(ColumnDescription = "是否需要质检")]
    public bool NeedQc { get; set; } = true;

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1待收货 2收货中 3待质检 4待上架 9已完成 0已取消")]
    public WmsInboundOrderStatusEnum Status { get; set; } = WmsInboundOrderStatusEnum.WaitingReceive;

    /// <summary>开始收货时间</summary>
    [SugarColumn(ColumnDescription = "开始收货时间T", IsNullable = true)]
    public DateTime? ReceiveTime { get; set; }

    /// <summary>完成时间</summary>
    [SugarColumn(ColumnDescription = "完成时间", IsNullable = true)]
    public DateTime? FinishTime { get; set; }

    /// <summary>取消原因</summary>
    [SugarColumn(ColumnDescription = "取消原因", Length = 256)]
    [MaxLength(256)]
    public string CancelReason { get; set; } = "";

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>明细（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsInboundOrderDetail> Details { get; set; } = new();
}

/// <summary>入库单明细</summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsInboundOrderDetail", "WMS入库单明细")]
public class WmsInboundOrderDetail : EntityBase
{
    /// <summary>入库单Id</summary>
    [SugarColumn(ColumnDescription = "入库单Id")]
    public long OrderId { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料Id")]
    public long SkuId { get; set; }

    /// <summary>物料（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>应收数量（来自预约单预期数量）</summary>
    [SugarColumn(ColumnDescription = "应收数量", Length = 18, DecimalDigits = 4)]
    public decimal ExpectQty { get; set; }

    /// <summary>实收数量（收货作业逐条录入）</summary>
    [SugarColumn(ColumnDescription = "实收数量", Length = 18, DecimalDigits = 4)]
    public decimal RecvQty { get; set; }

    /// <summary>批次号</summary>
    [SugarColumn(ColumnDescription = "批次号T", Length = 64)]
    [MaxLength(64)]
    public string BatchNo { get; set; } = "";

    /// <summary>生产日期</summary>
    [SugarColumn(ColumnDescription = "生产日期", IsNullable = true)]
    public DateTime? ProductionDate { get; set; }

    /// <summary>有效期至</summary>
    [SugarColumn(ColumnDescription = "有效期至", IsNullable = true)]
    public DateTime? ExpireDate { get; set; }

    /// <summary>容器编码（组托后填写，空表示散件暂存）</summary>
    [SugarColumn(ColumnDescription = "容器编码", Length = 64)]
    [MaxLength(64)]
    public string ContainerCode { get; set; } = "";

    /// <summary>收货暂存库位Id（货先落到暂存位，上架时再移到存储位）</summary>
    [SugarColumn(ColumnDescription = "收货暂存库位Id", IsNullable = true)]
    public long? SourceLocationId { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
