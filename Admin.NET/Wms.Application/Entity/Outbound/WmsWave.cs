namespace Wms.Application;

/// <summary>
/// 出库波次主表：把多张已审核出库单合并为一个拣货批次。
/// 完整链路：审核入波 → 同步 wms_wave_order → 推荐库位创建出库设备任务 →
/// 设备任务全部完成 → 激活拣货任务 → 拣货 → 复核完成收口波次。
/// 同时支持人工建波与按 wms_wave_strategy_config 自动成波。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsWave", "WMS出库波次")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsWave : EntityBaseDel
{
    /// <summary>
    /// 波次号：按 WmsConst.EncodingBizCode.Wave 编码规则生成，全局唯一；
    /// 仅作为波次业务单号展示/查询，不等同于出库单号。
    /// </summary>
    [SugarColumn(ColumnDescription = "出库波次号，编码规则生成且唯一；用于波次查询与展示，不等同出库单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>
    /// 波次名称：人工建波时为人工可读标签（如「10-20 上午波次」）；
    /// 自动成波时取策略分组键（FIFO / 客户名称 / 分组切片键）。
    /// </summary>
    [SugarColumn(ColumnDescription = "波次名称；人工建波为自定义名称，自动成波为策略分组键", Length = 64)]
    [MaxLength(64)]
    public string Name { get; set; } = "";

    /// <summary>
    /// 所属仓库ID：一个波次只能包含同仓库出库订单；
    /// 自动成波也按仓库隔离，避免跨仓合波。
    /// </summary>
    [SugarColumn(ColumnDescription = "所属仓库ID；一个波次只能包含同仓库出库订单")]
    public long WarehouseId { get; set; }

    /// <summary>仓库导航属性，仅用于查询带出仓库名称，不落库。</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>
    /// 本波次包含的出库订单数：新建波次和自动追加订单时由统一入波入口累加；
    /// 订单解绑/波次作废时按实际业务处理；列表直接展示。
    /// </summary>
    [SugarColumn(ColumnDescription = "波次包含的出库订单数；新建波次和自动追加订单时累加")]
    public int OrderCount { get; set; }

    // ===== 自动成波快照字段（人工建波为空，自动建波时写入；
    //      只做追溯留痕，不参与运行时计算——运行时参数始终读 wms_wave_strategy_config） =====

    /// <summary>
    /// 自动成波策略码：命中 wms_wave_strategy_config 后写入的独立规则码（WAVE_FIFO / WAVE_CUSTOMER）。
    /// 用于追溯本波次当时按什么规则分组；人工建波为空。
    /// </summary>
    [SugarColumn(ColumnDescription = "自动成波策略码（WAVE_FIFO/WAVE_CUSTOMER）；人工建波为空，追溯用不参与运行计算", Length = 64, IsNullable = true)]
    [MaxLength(64)]
    public string? StrategyCode { get; set; }

    /// <summary>
    /// 自动成波策略名称快照：成波时从 wms_wave_strategy_config.strategy_name 写入；
    /// 用于列表/详情展示本波次当时使用的策略模板，人工建波为空。
    /// </summary>
    [SugarColumn(ColumnDescription = "自动成波策略名称快照，取配置模板名称；人工建波为空，追溯用", Length = 64, IsNullable = true)]
    [MaxLength(64)]
    public string? StrategyName { get; set; }

    /// <summary>
    /// 是否自动成波：false=人工「加入波次」，true=审核后/补偿任务按策略自动成波。
    /// 用于区分波次来源；默认 false 保证历史波次口径不变。
    /// </summary>
    [SugarColumn(ColumnDescription = "是否自动成波：0人工建波，1审核后或补偿任务自动成波；默认0", DefaultValue = "0")]
    public bool AutoFlag { get; set; }

    /// <summary>
    /// 成波时单波最大订单数快照：取自动成波那一刻 wms_wave_strategy_config.max_order_count。
    /// 用于追溯当时为什么把订单切成这一组；0=不限，历史波次/人工建波为空。
    /// </summary>
    [SugarColumn(ColumnDescription = "成波时单波最大订单数快照；取策略配置，0不限，追溯用不参与运行计算", IsNullable = true)]
    public int? MaxOrderCount { get; set; }

    /// <summary>
    /// 成波时单波最大数量快照：取自动成波那一刻 wms_wave_strategy_config.max_qty。
    /// 口径为订单明细 ExpectQty 应收数量合计；0=不限，历史波次/人工建波为空。
    /// </summary>
    [SugarColumn(ColumnDescription = "成波时单波最大数量快照，按应收数量合计口径；0不限，追溯用不参与运行计算", Length = 18, DecimalDigits = 4, IsNullable = true)]
    public decimal? MaxQty { get; set; }

    /// <summary>
    /// 波次状态：0已作废；1待拣货（可推荐库位/创建出库任务）；
    /// 2拣货中（设备任务执行或拣货执行中）；9已完成（拣货及复核结案）。
    /// </summary>
    [SugarColumn(ColumnDescription = "波次状态：0已作废，1待拣货，2拣货中，9已完成")]
    public WmsWaveStatusEnum Status { get; set; } = WmsWaveStatusEnum.Waiting;

    /// <summary>
    /// 出库设备任务创建时间：Issue 条件抢占波次「待拣货 → 拣货中」时写入；
    /// 为空表示尚未下发，不能重复创建设备任务。
    /// </summary>
    [SugarColumn(ColumnDescription = "出库设备任务创建时间；Issue下发时写入，为空表示未下发", IsNullable = true)]
    public DateTime? IssueTime { get; set; }

    /// <summary>
    /// 波次完成时间：全部拣货任务结案并完成复核收口时写入；
    /// 为空表示波次尚未结案。
    /// </summary>
    [SugarColumn(ColumnDescription = "波次完成时间；全部拣货复核完成后写入，为空表示未结案", IsNullable = true)]
    public DateTime? FinishTime { get; set; }

    /// <summary>
    /// 本波次创建的出库设备任务总数：按「库位 + 托盘」分组生成任务时写入分组数；
    /// 与 DoneTaskCount 比较判断本波次设备任务是否全部完成。
    /// </summary>
    [SugarColumn(ColumnDescription = "本波次出库设备任务总数，按库位+托盘分组统计；与已完成数比较判断是否全部完成", DefaultValue = "0")]
    public int TaskCount { get; set; }

    /// <summary>
    /// 已完成结算的出库设备任务数：每个设备任务完成结算时原子 +1（IsSettled CAS 防重复）；
    /// 无装载行的任务也计数，避免 DoneTaskCount 永远小于 TaskCount 导致波次卡死。
    /// </summary>
    [SugarColumn(ColumnDescription = "已完成结算的出库设备任务数；每个设备任务完成时原子加1，无装载行也计数", DefaultValue = "0")]
    public int DoneTaskCount { get; set; }

    /// <summary>
    /// 是否已激活本波次拣货任务：全部设备任务完成后条件抢占置 true，保证一波只激活一次；
    /// 激活时逐单把审核阶段创建的「待出库」拣货任务转为「待拣货」，订单转「拣货中」。
    /// </summary>
    [SugarColumn(ColumnDescription = "是否已激活拣货任务：0否，1是；全部设备任务完成后置1，保证只激活一次", DefaultValue = "0")]
    public bool PickTaskCreated { get; set; }

    /// <summary>
    /// 备注：人工补充说明、作废原因或其他需要留痕的信息。
    /// </summary>
    [SugarColumn(ColumnDescription = "备注，记录人工补充说明或作废原因等", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>波次下的出库订单导航属性，仅用于波次详情展示，不落库。</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsOutboundOrder> Orders { get; set; } = new();
}
