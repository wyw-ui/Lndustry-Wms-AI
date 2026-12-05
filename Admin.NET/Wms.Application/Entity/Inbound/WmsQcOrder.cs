namespace Wms.Application;

/// <summary>
/// 质检单（原型：入库管理 → 质检管理）
/// 业务位置：收货完成后、上架之前。
/// 流程：完成收货后自动生成 →(分配质检员/开始质检) 质检中 →(提交质检结果) 已合格 / 已不合格
/// 合格数量将生成上架任务；不合格数量按「不合格处理方式」冻结或报废。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsQcOrder", "WMS质检单")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsQcOrder : EntityBaseDel
{
    /// <summary>质检单号</summary>
    [SugarColumn(ColumnDescription = "质检单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>入库单Id</summary>
    [SugarColumn(ColumnDescription = "入库单Id")]
    public long InboundOrderId { get; set; }

    /// <summary>入库单号（冗余）</summary>
    [SugarColumn(ColumnDescription = "入库单号", Length = 32)]
    [MaxLength(32)]
    public string InboundOrderNo { get; set; } = "";

    /// <summary>收货仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>质检员用户Id（原型：分配）</summary>
    [SugarColumn(ColumnDescription = "质检员Id", IsNullable = true)]
    public long? InspectorUserId { get; set; }

    /// <summary>质检员姓名</summary>
    [SugarColumn(ColumnDescription = "质检员姓名T", Length = 32)]
    [MaxLength(32)]
    public string InspectorUserName { get; set; } = "";

    /// <summary>质检结果（明细全部提交后汇总得出）</summary>
    [SugarColumn(ColumnDescription = "质检结果：1合格 2不合格 3部分合格", IsNullable = true)]
    public WmsQcResultEnum? Result { get; set; }

    /// <summary>不合格处理方式</summary>
    [SugarColumn(ColumnDescription = "不合格处理方式：1冻结待处理 2报废 3退回供应商 4让步接收", IsNullable = true)]
    public WmsDefectHandleEnum? DefectHandle { get; set; }

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1待质检 2质检中 3已合格 4已不合格 0已取消")]
    public WmsQcStatusEnum Status { get; set; } = WmsQcStatusEnum.Waiting;

    /// <summary>质检时间</summary>
    [SugarColumn(ColumnDescription = "质检时间", IsNullable = true)]
    public DateTime? QcTime { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>明细（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsQcOrderDetail> Details { get; set; } = new();
}

/// <summary>质检单明细</summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsQcOrderDetail", "WMS质检单明细")]
public class WmsQcOrderDetail : EntityBase
{
    /// <summary>质检单Id</summary>
    [SugarColumn(ColumnDescription = "质检单Id")]
    public long QcOrderId { get; set; }

    /// <summary>入库单明细Id（回溯到具体收货行）</summary>
    [SugarColumn(ColumnDescription = "入库单明细Id")]
    public long InboundOrderDetailId { get; set; }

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

    /// <summary>送检数量（=  实收数量）</summary>
    [SugarColumn(ColumnDescription = "送检数量", Length = 18, DecimalDigits = 4)]
    public decimal SendQty { get; set; }

    /// <summary>合格数量</summary>
    [SugarColumn(ColumnDescription = "合格数量", Length = 18, DecimalDigits = 4)]
    public decimal PassQty { get; set; }

    /// <summary>不合格数量</summary>
    [SugarColumn(ColumnDescription = "不合格数量T", Length = 18, DecimalDigits = 4)]
    public decimal FailQty { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
