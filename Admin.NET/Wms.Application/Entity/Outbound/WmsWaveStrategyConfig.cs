namespace Wms.Application;

/// <summary>
/// 出库波次策略配置（wms_wave_strategy_config）。
///
/// 【定位】参考「波次模板」方法：每个规则码一条模板，仓库级配置优先于全局模板(warehouse_id=0)。
///   配置决定「已审核出库单按什么规则自动成波」，成波后复用人工波次的出库任务下发链路。
///
/// 【字段口径】只保留代码真正读取的字段，避免假开关：
///   ① StrategyCode → 自动成波规则；② MaxOrderCount/MaxQty → 策略分组容量切分；
///   ③ Priority/Status → 模板解析顺序。
/// </summary>
[Tenant(WmsConst.DbConfigId)]
[SugarTable("wms_wave_strategy_config", "WMS出库波次策略配置")]
[SugarIndex("index_{table}_WC", nameof(WarehouseId), OrderByType.Asc, nameof(StrategyCode), OrderByType.Asc)]
public class WmsWaveStrategyConfig : EntityBaseDel
{
    /// <summary>
    /// 适用仓库Id：0=全局模板（对所有仓库生效）；&gt;0=仅该仓库生效。
    /// 读取时仓库级同规则码配置优先于全局模板。
    /// </summary>
    [SugarColumn(ColumnDescription = "适用仓库ID，0=全局模板")]
    public long WarehouseId { get; set; }

    /// <summary>
    /// 波次策略码：决定「候选订单如何分组」，取 WmsWaveRule 白名单（WAVE_FIFO / WAVE_CUSTOMER）。
    /// 与 wms_strategy 的库位/货源排序策略是两套体系，互不混用。
    /// </summary>
    [SugarColumn(ColumnDescription = "波次策略码（WAVE_FIFO/WAVE_CUSTOMER）", Length = 64)]
    [Required, MaxLength(64)]
    public string StrategyCode { get; set; } = WmsWaveRule.Default;

    /// <summary>策略名称快照：自动成波时写入波次头，便于追溯当时用的模板。</summary>
    [SugarColumn(ColumnDescription = "策略名称（成波时写入波次快照）", Length = 64)]
    [Required, MaxLength(64)]
    public string StrategyName { get; set; } = "";

    /// <summary>
    /// 模板优先级：同一仓库多个启用模板时，数字越小越优先命中；
    /// 常用组合：具体规则（客户聚合）用小值，兜底规则（FIFO）用大值。
    /// </summary>
    [SugarColumn(ColumnDescription = "优先级，越小越优先命中")]
    public int Priority { get; set; } = 100;

    /// <summary>单波最大订单数：策略分组时按此值把同组订单切分成多个波次；0=不限。</summary>
    [SugarColumn(ColumnDescription = "单波最大订单数，0=不限", DefaultValue = "0")]
    public int MaxOrderCount { get; set; }

    /// <summary>单波最大数量（应收数量合计）：与最大订单数任一超限即切分；0=不限。</summary>
    [SugarColumn(ColumnDescription = "单波最大数量，0=不限", Length = 18, DecimalDigits = 4, DefaultValue = "0")]
    public decimal MaxQty { get; set; }

    /// <summary>启用状态：0=停用（不参与策略解析），1=启用；库内 tinyint。</summary>
    [SugarColumn(ColumnDescription = "启用状态 0停用 1启用", ColumnDataType = "tinyint", DefaultValue = "1")]
    public WmsStrategyStatusEnum Status { get; set; } = WmsStrategyStatusEnum.Enable;

    /// <summary>展示排序：仅控制配置页面列表顺序，不影响策略命中。</summary>
    [SugarColumn(ColumnDescription = "展示排序", DefaultValue = "0")]
    public int SortOrder { get; set; }

    /// <summary>
    /// 规则扩展参数JSON：excludeSkuIds/excludeCategoryIds对所有策略生效，
    /// structureMode仅订单结构策略读取；空值表示使用默认参数。
    /// </summary>
    [SugarColumn(ColumnDescription = "规则扩展参数JSON（排除SKU/分类、订单结构模式）", Length = 2048, IsNullable = true)]
    [MaxLength(2048)]
    public string? RuleParamsJson { get; set; }

    /// <summary>模板说明：记录分组维度、容量口径等人工可读备注。</summary>
    [SugarColumn(ColumnDescription = "模板说明", Length = 512, IsNullable = true)]
    [MaxLength(512)]
    public string? Remark { get; set; }
}
