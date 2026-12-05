namespace Wms.Application;

/// <summary>
/// 出库订单（原型：出库管理 → 出库订单）
/// 业务位置：出库链路的执行单据，由出库预约审核通过后生成，也可手工新增。
/// 流程：待审核 →(审核) 已审核 →(加入波次) 已加波次 →(波次下发拣货) 拣货中
///                  →(拣货完成) 待复核 →(确认出库) 已出库；任一环节可「作废」
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsOutboundOrder", "WMS出库订单")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsOutboundOrder : EntityBaseDel
{
    /// <summary>出库订单</summary>
    [SugarColumn(ColumnDescription = "出库订单", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>来源预约单Id（手工新增时为空）</summary>
    [SugarColumn(ColumnDescription = "来源预约单Id", IsNullable = true)]
    public long? ReserveId { get; set; }

    /// <summary>来源预约单号</summary>
    [SugarColumn(ColumnDescription = "来源预约单号", Length = 32)]
    [MaxLength(32)]
    public string ReserveNo { get; set; } = "";

    /// <summary>出库类型</summary>
    [SugarColumn(ColumnDescription = "出库类型：1销售出库 2退货出库 3调拨出库 4领料出库 5其他出库")]
    public WmsOutboundTypeEnum Type { get; set; } = WmsOutboundTypeEnum.Sale;

    /// <summary>收货方Id（销售=客户、调拨=目标仓库…）</summary>
    [SugarColumn(ColumnDescription = "收货方Id", IsNullable = true)]
    public long? MerchantId { get; set; }

    /// <summary>收货方名称</summary>
    [SugarColumn(ColumnDescription = "收货方名称T", Length = 128)]
    [MaxLength(128)]
    public string MerchantName { get; set; } = "";

    /// <summary>收货地址</summary>
    [SugarColumn(ColumnDescription = "收货地址", Length = 256)]
    [MaxLength(256)]
    public string Address { get; set; } = "";

    /// <summary>出库仓库Id</summary>
    [SugarColumn(ColumnDescription = "出库仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>出库仓库（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>所属波次Id（加入波次后回填）</summary>
    [SugarColumn(ColumnDescription = "所属波次Id", IsNullable = true)]
    public long? WaveId { get; set; }

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1待审核 2已审核 3已加波次 4拣货中 5待复核 6出库任务已创建 9已出库 0已作废")]
    public WmsOutboundOrderStatusEnum Status { get; set; } = WmsOutboundOrderStatusEnum.Pending;

    /// <summary>优先级</summary>
    [SugarColumn(ColumnDescription = "优先级：1高 2中 3低")]
    public WmsPriorityEnum Priority { get; set; } = WmsPriorityEnum.Medium;

    /// <summary>计划出库时间</summary>
    [SugarColumn(ColumnDescription = "计划出库时间", IsNullable = true)]
    public DateTime? PlanTime { get; set; }

    /// <summary>实际出库时间</summary>
    [SugarColumn(ColumnDescription = "实际出库时间", IsNullable = true)]
    public DateTime? ShipTime { get; set; }

    /// <summary>作废原因</summary>
    [SugarColumn(ColumnDescription = "作废原因", Length = 256)]
    [MaxLength(256)]
    public string CancelReason { get; set; } = "";

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>明细（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsOutboundOrderDetail> Details { get; set; } = new();
}

/// <summary>出库订单明细</summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsOutboundOrderDetail", "WMS出库订单明细")]
public class WmsOutboundOrderDetail : EntityBase
{
    /// <summary>出库订单Id</summary>
    [SugarColumn(ColumnDescription = "出库订单Id")]
    public long OrderId { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料Id")]
    public long SkuId { get; set; }

    /// <summary>物料（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>应收数量（预约数量）</summary>
    [SugarColumn(ColumnDescription = "应收数量", Length = 18, DecimalDigits = 4)]
    public decimal ExpectQty { get; set; }

    /// <summary>已拣数量（拣货任务提交后累加）</summary>
    [SugarColumn(ColumnDescription = "已拣数量", Length = 18, DecimalDigits = 4)]
    public decimal PickedQty { get; set; }

    /// <summary>已复核数量（复核包装录入后累加）</summary>
    [SugarColumn(ColumnDescription = "已复核数量", Length = 18, DecimalDigits = 4)]
    public decimal RecheckQty { get; set; }

    /// <summary>批次号</summary>
    [SugarColumn(ColumnDescription = "批次号T", Length = 64)]
    [MaxLength(64)]
    public string BatchNo { get; set; } = "";

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
