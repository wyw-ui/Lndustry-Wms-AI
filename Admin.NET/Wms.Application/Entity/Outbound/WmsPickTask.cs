namespace Wms.Application;

/// <summary>
/// 拣货任务（原型：出库管理 → 拣货任务）
/// 业务位置：出库订单审核通过时创建，一张出库订单对应一张拣货任务，一张拣货任务对应一张复核包装单。
/// 流程：审核通过(待出库) → 出库设备任务全部完成(待拣货) → 逐行拣货(明细逐行完成) → 拣货任务完成
///       → 人工确认生成复核包装单。
/// 明细按「出库订单明细」建行，设备出库完成后回填实际库位/容器/批次；不按波次聚合、不按物料合并，
/// 保证订单维度与拣货完成状态可逐行追溯。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsPickTask", "WMS拣货任务")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsPickTask : EntityBaseDel
{
    /// <summary>拣货任务单号</summary>
    [SugarColumn(ColumnDescription = "拣货任务单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>关联出库订单Id（一订单一拣货任务；库位看板快捷出库无审核单时为 0）</summary>
    [SugarColumn(ColumnDescription = "关联出库订单Id")]
    public long OutboundOrderId { get; set; }

    /// <summary>关联出库订单号（冗余，拣货任务列表直接展示）</summary>
    [SugarColumn(ColumnDescription = "关联出库订单号", Length = 32)]
    [MaxLength(32)]
    public string OutboundOrderNo { get; set; } = "";

    /// <summary>来源波次Id（库位看板快捷出库无波次时为 0）</summary>
    [SugarColumn(ColumnDescription = "波次Id")]
    public long WaveId { get; set; }

    /// <summary>
    /// 来源出库设备任务Id（波次出库 / 库位看板快捷出库共用）。
    /// 快捷出库没有波次锚点，用它做「一个出库任务只生成一张拣货任务」的幂等键与追溯。
    /// </summary>
    [SugarColumn(ColumnDescription = "来源出库设备任务Id", DefaultValue = "0")]
    public long SourceTaskId { get; set; }

    /// <summary>波次号（冗余；快捷出库时记快捷出库单号）</summary>
    [SugarColumn(ColumnDescription = "波次", Length = 32)]
    [MaxLength(32)]
    public string WaveNo { get; set; } = "";

    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>仓库（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>拣货员用户Id</summary>
    [SugarColumn(ColumnDescription = "拣货员Id", IsNullable = true)]
    public long? PickerUserId { get; set; }

    /// <summary>拣货员姓名</summary>
    [SugarColumn(ColumnDescription = "拣货员姓名T", Length = 32)]
    [MaxLength(32)]
    public string PickerUserName { get; set; } = "";

    /// <summary>状态（审核建单时为「待出库」，设备出库完成后转「待拣货」）</summary>
    [SugarColumn(ColumnDescription = "状态：1待拣货 2拣货中 3有异常 4短拣完成 5待出库 9已完成 0已作废")]
    public WmsPickStatusEnum Status { get; set; } = WmsPickStatusEnum.WaitingOutbound;

    /// <summary>异常说明（提交拣货时填写）</summary>
    [SugarColumn(ColumnDescription = "异常说明", Length = 256)]
    [MaxLength(256)]
    public string AbnormalReason { get; set; } = "";

    /// <summary>完成时间</summary>
    [SugarColumn(ColumnDescription = "完成时间", IsNullable = true)]
    public DateTime? FinishTime { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>明细（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsPickTaskDetail> Details { get; set; } = new();
}

/// <summary>拣货任务明细（PDA 上一行就是一个拣货动作；保留所属订单明细，便于拣完回写已拣数量）</summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsPickTaskDetail", "WMS拣货任务明细")]
public class WmsPickTaskDetail : EntityBase
{
    /// <summary>拣货任务Id</summary>
    [SugarColumn(ColumnDescription = "拣货任务Id")]
    public long TaskId { get; set; }

    /// <summary>所属出库订单Id（冗余，拣货页直接显示订单号）</summary>
    [SugarColumn(ColumnDescription = "出库订单Id")]
    public long OutboundOrderId { get; set; }

    /// <summary>所属出库订单明细Id（拣货提交时回写该行的已拣数量）</summary>
    [SugarColumn(ColumnDescription = "出库订单明细Id")]
    public long OrderDetailId { get; set; }

    /// <summary>出库订单号（冗余）</summary>
    [SugarColumn(ColumnDescription = "出库订单", Length = 32)]
    [MaxLength(32)]
    public string OutboundOrderNo { get; set; } = "";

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

    /// <summary>拣货库位Id（推荐策略：先拣近效期/先入先出）</summary>
    [SugarColumn(ColumnDescription = "拣货库位Id")]
    public long LocationId { get; set; }

    /// <summary>拣货库位编码（冗余）</summary>
    [SugarColumn(ColumnDescription = "拣货库位编码", Length = 64)]
    [MaxLength(64)]
    public string LocationCode { get; set; } = "";

    /// <summary>容器编码（从库存行带出，便于现场按托盘/料箱找货）</summary>
    [SugarColumn(ColumnDescription = "容器编码", Length = 64)]
    [MaxLength(64)]
    public string ContainerCode { get; set; } = "";

    /// <summary>应拣数量</summary>
    [SugarColumn(ColumnDescription = "应拣数量", Length = 18, DecimalDigits = 4)]
    public decimal ExpectQty { get; set; }

    /// <summary>实拣数量</summary>
    [SugarColumn(ColumnDescription = "实拣数量", Length = 18, DecimalDigits = 4)]
    public decimal ActualQty { get; set; }

    /// <summary>拣货明细状态：逐行拣满置「已完成」，全部明细完成才能结案（1待拣货 9已完成）</summary>
    [SugarColumn(ColumnDescription = "拣货明细状态：1待拣货 9已完成")]
    public WmsPickDetailStatusEnum Status { get; set; } = WmsPickDetailStatusEnum.Waiting;

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
