namespace Wms.Application;

/// <summary>
/// 库存操作单（原型：库存管理 → 库存操作：移库调拨 / 冻结 / 解冻 / 损益调整）
///
/// 【移库 · 2026-11 调整】移库单只做「托盘移动」，不改库存：
///   1）前端只选「源库位 → 目标库位」，不再选物料/批次/容器/数量；
///   2）创建时后端按源库位上的托盘装载明细（wms_container_content）生成明细快照；
///      空托盘生成 1 行 SkuId=0/Qty=0 占位明细，只记容器编码（空托盘也必须能移）；
///   3）创建后状态 = 待审核（WaitingAudit），不动库存、不建任务；
///   4）审核通过 → 生成移库设备任务（wms_task，状态待处理=待执行），单据置待执行（Waiting）；
///   5）设备任务完成 → 托盘跟随到目标库位；托盘上有装载内容时才同步装载行位置 + 写流水，
///      并回写单据为已完成（Finished）。
///
/// 冻结/解冻/损益调整仍为「创建即执行」（台账快捷入口），不走审核流程。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsMovementOrder", "WMS库存操作单")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsMovementOrder : EntityBaseDel
{
    /// <summary>操作单号</summary>
    [SugarColumn(ColumnDescription = "操作单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>操作类型（移库/调拨/冻结/解冻/损益调整）</summary>
    [SugarColumn(ColumnDescription = "操作类型：1移库 2调拨 3冻结 4解冻 5损益调整")]
    public WmsMovementTypeEnum Type { get; set; } = WmsMovementTypeEnum.Move;

    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>仓库（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1待执行 2待审核 9已完成 0已取消")]
    public WmsMovementStatusEnum Status { get; set; } = WmsMovementStatusEnum.Finished;

    /// <summary>操作说明</summary>
    [SugarColumn(ColumnDescription = "操作说明", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>明细（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsMovementOrderDetail> Details { get; set; } = new();
}

/// <summary>库存操作单明细</summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsMovementOrderDetail", "WMS库存操作单明细")]
public class WmsMovementOrderDetail : EntityBase
{
    /// <summary>操作单Id</summary>
    [SugarColumn(ColumnDescription = "操作单Id")]
    public long OrderId { get; set; }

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

    /// <summary>库位Id（移库=源库位；冻结/损益=所在库位）</summary>
    [SugarColumn(ColumnDescription = "库位Id")]
    public long LocationId { get; set; }

    /// <summary>源库位（导航，详情展示「库位名称」用；出库移库单服务 GetDetail 批量回填，本表其他调用方不加载时为 null 不影响）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(LocationId))]
    public virtual WmsLocation Location { get; set; }

    /// <summary>目标库位（导航，详情展示「目标库位名称」用，同上批量回填）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(TargetLocationId))]
    public virtual WmsLocation TargetLocation { get; set; }

    /// <summary>目标库位Id（仅移库/调拨使用）</summary>
    [SugarColumn(ColumnDescription = "目标库位Id", IsNullable = true)]
    public long? TargetLocationId { get; set; }

    /// <summary>数量（移库/调拨=移动数量；冻结/解冻=冻结数量；损益=调整后实盘数量与账面的差额）</summary>
    [SugarColumn(ColumnDescription = "数量", Length = 18, DecimalDigits = 4)]
    public decimal Qty { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";
}
