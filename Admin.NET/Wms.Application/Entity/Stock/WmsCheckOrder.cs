namespace Wms.Application;

/// <summary>
/// 盘点单（原型：库存管理 → 盘点管理 → 盘点任务 / 盘点执行 / 差异处理）
/// 流程：新增盘点（生成盘点明细=账面数） → 录入实盘数 → 差异处理（盘盈/盘亏入账） → 已完成
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsCheckOrder", "WMS盘点单")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsCheckOrder : EntityBaseDel
{
    /// <summary>盘点单号</summary>
    [SugarColumn(ColumnDescription = "盘点单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>盘点名称</summary>
    [SugarColumn(ColumnDescription = "盘点名称", Length = 64)]
    [MaxLength(64)]
    public string Name { get; set; } = "";

    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>仓库（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>盘点范围</summary>
    [SugarColumn(ColumnDescription = "盘点范围：1全仓盘点 2指定库区 3指定库位")]
    public WmsCheckScopeEnum Scope { get; set; } = WmsCheckScopeEnum.Whole;

    /// <summary>指定库区Id（Scope=Zone 时使用）</summary>
    [SugarColumn(ColumnDescription = "指定库区Id", IsNullable = true)]
    public long? ZoneId { get; set; }

    // 【盘点单不再挂单个库位】原 location_id 列已删除：盘点范围是「库位集合」，
    // 由明细 wms_check_order_detail.location_id 承载（全仓=仓库下全部库位、库区=库区下库位、库位=手工多选）。
    // CodeFirst 只增不删，不会自动删列，上线需手动执行：
    //   ALTER TABLE wms_check_order DROP COLUMN location_id;

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1待盘点 2盘点中 3待差异处理 9已完成 0已取消")]
    public WmsCheckStatusEnum Status { get; set; } = WmsCheckStatusEnum.Waiting;

    /// <summary>盘点明细条数（冗余统计）</summary>
    [SugarColumn(ColumnDescription = "明细条数")]
    public int ItemCount { get; set; }

    /// <summary>已录入条数（冗余统计，前端显示进度）</summary>
    [SugarColumn(ColumnDescription = "已录入条数3")]
    public int InputCount { get; set; }

    /// <summary>完成时间</summary>
    [SugarColumn(ColumnDescription = "完成时间", IsNullable = true)]
    public DateTime? FinishTime { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>明细（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsCheckOrderDetail> Details { get; set; } = new();
}

/// <summary>盘点单明细</summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsCheckOrderDetail", "WMS盘点单明细")]
public class WmsCheckOrderDetail : EntityBase
{
    /// <summary>盘点单Id</summary>
    [SugarColumn(ColumnDescription = "盘点单Id")]
    public long CheckOrderId { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料Id")]
    public long SkuId { get; set; }

    /// <summary>物料（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>库位Id</summary>
    [SugarColumn(ColumnDescription = "库位Id")]
    public long LocationId { get; set; }

    /// <summary>库位编码（冗余）</summary>
    [SugarColumn(ColumnDescription = "库位编码", Length = 64)]
    [MaxLength(64)]
    public string LocationCode { get; set; } = "";

    /// <summary>批次号</summary>
    [SugarColumn(ColumnDescription = "批次号T", Length = 64)]
    [MaxLength(64)]
    public string BatchNo { get; set; } = "";

    /// <summary>容器编码</summary>
    [SugarColumn(ColumnDescription = "容器编码", Length = 64)]
    [MaxLength(64)]
    public string ContainerCode { get; set; } = "";

    /// <summary>账面数量（生成盘点明细时快照）</summary>
    [SugarColumn(ColumnDescription = "账面数量", Length = 18, DecimalDigits = 4)]
    public decimal BookQty { get; set; }

    /// <summary>实盘数量（盘点执行时录入；为空表示尚未盘点）</summary>
    [SugarColumn(ColumnDescription = "实盘数量", Length = 18, DecimalDigits = 4, IsNullable = true)]
    public decimal? RealQty { get; set; }

    /// <summary>差异数量 = 实盘 - 账面（计算列，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    public decimal DiffQty => (RealQty ?? 0) - BookQty;

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
