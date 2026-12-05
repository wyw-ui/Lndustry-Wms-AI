namespace Wms.Application;

/// <summary>
/// 上架任务（原型：入库管理 → 上架任务）
/// 业务位置：入库链路的最后一步，把暂存位的货移到存储位，完成后库存正式入账。
/// 流程：质检合格后生成 →(下发) 上架中 →(上架确认) 已完成 → 库存增加、入库单置为已完成
/// 原型备注「上架任务前方排队 5 个则可撤销」→ 见 WmsConst.PutawayQueueLimit
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsPutawayTask", "WMS上架任务")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsPutawayTask : EntityBaseDel
{
    /// <summary>上架任务单号</summary>
    [SugarColumn(ColumnDescription = "上架任务单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>入库单Id</summary>
    [SugarColumn(ColumnDescription = "入库单Id")]
    public long InboundOrderId { get; set; }

    /// <summary>入库单号（冗余）</summary>
    [SugarColumn(ColumnDescription = "入库单号", Length = 32)]
    [MaxLength(32)]
    public string InboundOrderNo { get; set; } = "";

    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>仓库（导航，列表「仓库」列展示名称用；口径与 WmsWave 等单据一致）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse? Warehouse { get; set; }

    /// <summary>任务执行人用户Id</summary>
    [SugarColumn(ColumnDescription = "执行人Id", IsNullable = true)]
    public long? OperatorUserId { get; set; }

    /// <summary>任务执行人姓名</summary>
    [SugarColumn(ColumnDescription = "执行人姓名T", Length = 32)]
    [MaxLength(32)]
    public string OperatorUserName { get; set; } = "";

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1待下发 2上架中 9已完成 0已终止")]
    public WmsPutawayStatusEnum Status { get; set; } = WmsPutawayStatusEnum.Waiting;

    /// <summary>任务完成时间</summary>
    [SugarColumn(ColumnDescription = "完成时间", IsNullable = true)]
    public DateTime? FinishTime { get; set; }

    /// <summary>终止原因</summary>
    [SugarColumn(ColumnDescription = "终止原因", Length = 256)]
    [MaxLength(256)]
    public string CancelReason { get; set; } = "";

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>明细（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsPutawayTaskDetail> Details { get; set; } = new();
}

/// <summary>上架任务明细</summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsPutawayTaskDetail", "WMS上架任务明细")]
public class WmsPutawayTaskDetail : EntityBase
{
    /// <summary>上架任务Id</summary>
    [SugarColumn(ColumnDescription = "上架任务Id")]
    public long TaskId { get; set; }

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

    /// <summary>上架数量</summary>
    [SugarColumn(ColumnDescription = "上架数量", Length = 18, DecimalDigits = 4)]
    public decimal Qty { get; set; }

    /// <summary>源库位（收货暂存位）</summary>
    [SugarColumn(ColumnDescription = "源库位Id")]
    public long FromLocationId { get; set; }

    /// <summary>目标库位（存储位，上架前由上架策略推荐，可人工改）</summary>
    [SugarColumn(ColumnDescription = "目标库位Id", IsNullable = true)]
    public long? ToLocationId { get; set; }

    /// <summary>目标库位编码（冗余，便于任务列表直接显示）</summary>
    [SugarColumn(ColumnDescription = "目标库位编码", Length = 64)]
    [MaxLength(64)]
    public string ToLocationCode { get; set; } = "";

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
