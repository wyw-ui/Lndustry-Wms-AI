namespace Wms.Application;

/// <summary>
/// 波次-订单关联表（wms_wave_order：波次下出库单的分播墙格口与作业状态跟踪）
///
/// 【与 DDL 的对应】实体严格对齐库内 wms_wave_order 实际结构（以建表 DDL 为准）：
///   表无 is_delete 软删列 → 继承 EntityBase（非 EntityBaseDel），删除走物理删除（服务基类 WmsHardCrudService）；
///   三个索引与库内同名（uk_wave_order / idx_order / idx_wave_status），CodeFirst 校验到已存在则不重建。
///
/// 【outbound_order_id 类型契约（2026-11 由 VARCHAR(64) 改为 BIGINT）】
///   本列存出库单主键 Id，实体声明为 long 与 WmsOutboundOrder.Id 类型一致（CodeFirst 启动时自动 MODIFY 列类型，
///   库内原为数值字符串可无损转换）；仍【不建】出库单导航，服务层在 VO 里手工回填 OutboundOrderNo（见 WmsWaveOrderService）。
///   WaveId 与 WmsWave.Id 同为 long，可以正常建 ManyToOne 导航带出波次信息。
///
/// 【与既有波次逻辑的关系】主关系仍以 wms_outbound_order.wave_id 为准；WmsWaveService 在新建波次、
///   自动波次追加订单时，会于同一事务同步写入本表（格口按波次内最大号续号，状态初始「已到货」）。
///   本服务自身仍只维护本表，不反向回写 wave_id，避免两套入口互相覆盖。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsWaveOrder", "波次-订单关联表")]
// 三个索引与库内实际索引同名（唯一键 + 出库单维 + 波次状态维）
[SugarIndex("uk_wave_order", nameof(WaveId), OrderByType.Asc, nameof(OutboundOrderId), OrderByType.Asc, IsUnique = true)]
[SugarIndex("idx_order", nameof(OutboundOrderId), OrderByType.Asc)]
[SugarIndex("idx_wave_status", nameof(WaveId), OrderByType.Asc, nameof(Status), OrderByType.Asc)]
public class WmsWaveOrder : EntityBase
{
    /// <summary>波次Id（必填，关联 wms_wave.id）</summary>
    [SugarColumn(ColumnDescription = "波次ID")]
    public long WaveId { get; set; }

    /// <summary>所属波次（导航，仅用于列表带出波次单号/名称，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WaveId))]
    public virtual WmsWave Wave { get; set; }

    /// <summary>出库单Id（与 wms_outbound_order.id 同为 long，入库前由服务层做存在性校验）</summary>
    [SugarColumn(ColumnDescription = "出库单ID")]
    public long OutboundOrderId { get; set; }

    /// <summary>分播墙格口号（可空，分拣作业时分配）</summary>
    [SugarColumn(ColumnDescription = "在分播墙上的格口号", IsNullable = true)]
    public int? SortPosition { get; set; }

    /// <summary>状态：1已到货 2已拣选 3已分类 4已打包 5已取消（见 WmsWaveOrderStatusEnum）</summary>
    [SugarColumn(ColumnDescription = "状态: 1已到货、2已拣选、3已分类、4已打包、5已取消")]
    public WmsWaveOrderStatusEnum Status { get; set; } = WmsWaveOrderStatusEnum.Arrived;
}
