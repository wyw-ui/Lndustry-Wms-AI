namespace Wms.Application;

/// <summary>
/// 库存（库存总台账）
/// 设计要点：
///   1. 库存唯一维度 = 仓库 + 物料（规格） + 批次（见下方唯一索引），一行就是「这个仓库里某物料某批次还剩多少」——
///      库存表只关心规格和数量，不再记录库位（location_id/location_code）与容器（container_code），相关库列已下线；
///   2. 【账面口径】Qty = SUM(wms_container_content.Quantity)，即实物在库总数，不扣减锁定；
///      刷新统计只重算 Qty（按仓库+物料+批次覆盖），装载明细是唯一实物来源。
///   3. LockedQty 是出库锁定量（权威字段）：出库单审核通过即增加、作废/取消即释放、出库完成随实物结算扣减，
///      由库存门面 LockAsync / ReleaseLockedAsync 直接维护，刷新统计不覆盖。
///   4. FrozenQty 单独处理：冻结/解冻只改该字段，不参与统计、也不被刷新覆盖；
///   5. 可用数量不落库，统一按 Qty - LockedQty - FrozenQty 计算（口径见 WmsConst.StockAvailableFormula）。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsInventory", "WMS库存表")]
// 唯一索引按 仓库+物料+批次（库内 index_wms_inventory_U 已同步为该三列）；
// 原 location_id/container_code 列及其索引列已从库内删除，实体声明同步移除（CodeFirst 只增不删，不会动库内已有索引）。
// 按物料反查（关键字命中物料）走单列索引 idx_inv_sku（CodeFirst 只增不删，对已有数据无影响）。
[SugarIndex("index_{table}_U",
    nameof(WarehouseId), OrderByType.Asc,
    nameof(SkuId), OrderByType.Asc,
    nameof(BatchNo), OrderByType.Asc,
    IsUnique = true)]
[SugarIndex("idx_inv_sku", nameof(SkuId), OrderByType.Asc)]
public class WmsInventory : EntityBase
{
    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>所属仓库（导航，仅用于台账带出归属仓库名，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "物料Id")]
    public long SkuId { get; set; }

    /// <summary>物料（导航，台账带出编码/名称/单位）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>批次号（无批次业务统一存空串，保证唯一索引可用）</summary>
    [SugarColumn(ColumnDescription = "批次号", Length = 64)]
    [MaxLength(64)]
    public string BatchNo { get; set; } = "";

    /// <summary>实物在库总数（= SUM(装载数量)，不含锁定扣减；锁定单独记 LockedQty）</summary>
    [SugarColumn(ColumnDescription = "库存总数", Length = 18, DecimalDigits = 4)]
    public decimal Qty { get; set; }

    /// <summary>
    /// 出库锁定量：出库单审核通过即锁定、作废/取消即释放、出库完成随实物结算扣减。
    /// 由库存门面 LockAsync / ReleaseLockedAsync 直接维护，刷新统计不覆盖（与 Qty 的派生来源不同）。
    /// </summary>
    [SugarColumn(ColumnDescription = "锁定数量", Length = 18, DecimalDigits = 4)]
    public decimal LockedQty { get; set; }

    /// <summary>冻结数量（质检不合格/待处理时占用，不参与拣货）</summary>
    [SugarColumn(ColumnDescription = "冻结数量", Length = 18, DecimalDigits = 4)]
    public decimal FrozenQty { get; set; }

    /// <summary>最近入库时间</summary>
    [SugarColumn(ColumnDescription = "最近入库时间", IsNullable = true)]
    public DateTime? LastInTime { get; set; }

    /// <summary>最近出库时间</summary>
    [SugarColumn(ColumnDescription = "最近出库时间", IsNullable = true)]
    public DateTime? LastOutTime { get; set; }

    /// <summary>实物总数（Qty 已是实物口径，保留此属性兼容既有前端展示；计算列，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    public decimal OnHandQty => Qty;

    /// <summary>可用数量 = 实物总数 - 锁定 - 冻结（计算列，不落库；前后端都用这个口径）</summary>
    [SugarColumn(IsIgnore = true)]
    public decimal AvailableQty => Qty - LockedQty - FrozenQty;
}
