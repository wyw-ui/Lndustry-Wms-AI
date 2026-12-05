namespace Wms.Application;

/// <summary>
/// 统一任务明细（wms_task_detail：拣货行 / 上架行 / 移库行共用）
/// 拣货侧使用 order_detail_id / batch_no / container_code / location_code / actual_qty，
/// 上架侧使用 qty（= quantity）/ to_location_*；用不到的列存默认值（'' / 0）。
/// 【契约点】id 为 auto_increment → override Id 标 IsIdentity=true，否则 CodeFirst 会改掉列上的 AUTO_INCREMENT；
///   create_time NOT NULL 同主表处理；location_id 列库内注释为「所属仓库ID」，按库内实际结构照抄。
/// </summary>
[Tenant(WmsConst.DbConfigId)]
[SugarTable("WmsTaskDetail", "WMS统一任务明细")]
[SugarIndex("idx_task_id", nameof(TaskId), OrderByType.Asc)]
public class WmsTaskDetail : EntityBase
{
    /// <summary>主键ID（库内 auto_increment）</summary>
    [SugarColumn(ColumnName = "Id", ColumnDescription = "主键ID", IsPrimaryKey = true, IsIdentity = true)]
    public override long Id { get; set; }

    /// <summary>创建时间（库内 NOT NULL DEFAULT CURRENT_TIMESTAMP，覆盖基类可空声明）</summary>
    [SugarColumn(ColumnDescription = "创建时间", IsNullable = false, IsOnlyIgnoreUpdate = true)]
    public override DateTime CreateTime { get; set; }

    /// <summary>关联 wms_task 的主键ID</summary>
    [SugarColumn(ColumnDescription = "关联 wms_task 的主键ID")]
    public long TaskId { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料ID")]
    public long SkuId { get; set; }

    /// <summary>物料（导航，列表带出编码/名称，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>来源单据Id（与主表 OrderId 呼应，明细粒度上再记一次便于跨任务聚合）</summary>
    [SugarColumn(ColumnDescription = "来源订单id", IsNullable = true)]
    public long? DetailOrderId { get; set; }

    /// <summary>来源订单明细Id（拣货=出库订单明细Id，拣货提交时回写该行已拣数量；
    /// 上架=旧上架明细Id（镜像回写/库位设备任务幂等对账键，见 WmsTaskService.SyncPutawayAllocatedAsync）；移库恒 0）</summary>
    [SugarColumn(ColumnDescription = "来源订单明细Id")]
    public long OrderDetailId { get; set; }

    /// <summary>批次号（拣货侧带出库存批次；无批次管理的物料为空串）</summary>
    [SugarColumn(ColumnDescription = "批次号", Length = 64)]
    [MaxLength(64)]
    public string BatchNo { get; set; } = "";

    /// <summary>容器编码（托盘/料箱码，现场按容器找货）</summary>
    [SugarColumn(ColumnDescription = "容器编码", Length = 64, IsNullable = true)]
    [MaxLength(64)]
    public string ContainerCode { get; set; } = "";

    /// <summary>所属仓库（明细行粒度的仓库，一般与主表一致）</summary>
    [SugarColumn(ColumnDescription = "所属仓库", IsNullable = true)]
    public long? WarehouseId { get; set; }

    /// <summary>作业库位Id（拣货=拣货位；上架/移库=搬出位）</summary>
    [SugarColumn(ColumnDescription = "所属仓库ID", IsNullable = true)]
    public long? LocationId { get; set; }

    /// <summary>作业库位编码（冗余，列表直接显示）</summary>
    [SugarColumn(ColumnDescription = "库位编码", Length = 64)]
    [MaxLength(64)]
    public string LocationCode { get; set; } = "";

    /// <summary>目标库位Id（上架/移库=搬入位；拣货恒 0）</summary>
    [SugarColumn(ColumnDescription = "目标库位Id")]
    public long ToLocationId { get; set; }

    /// <summary>目标库位编码（冗余）</summary>
    [SugarColumn(ColumnDescription = "目标库位编码", Length = 64)]
    [MaxLength(64)]
    public string ToLocationCode { get; set; } = "";

    /// <summary>规格描述（物料规格冗余，打印/展示免联表）</summary>
    [SugarColumn(ColumnDescription = "规格描述", IsNullable = true, Length = 255)]
    [MaxLength(255)]
    public string? SpecDesc { get; set; }

    /// <summary>明细数量（应拣/应上架/应搬运量）</summary>
    [SugarColumn(ColumnDescription = "明细数量", Length = 18, DecimalDigits = 4)]
    public decimal Quantity { get; set; }

    /// <summary>实际数量（实际完成量；进行中与 Quantity 相等，完成后按实写）</summary>
    [SugarColumn(ColumnDescription = "实际数量")]
    public decimal ActualQty { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", IsNullable = true, Length = 255)]
    [MaxLength(255)]
    public string? Remark { get; set; }
}
