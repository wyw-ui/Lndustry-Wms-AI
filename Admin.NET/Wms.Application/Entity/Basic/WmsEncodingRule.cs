namespace Wms.Application;

/// <summary>
/// WMS编码规则表（wms_encoding_rule：按业务对象配置的通用编码生成规则）
///
/// 【编码怎么组成】segment_config（json 列，非空）存一个分段数组，生成时逐段渲染再用
///   section_symbol 拼接，示例：
///   [{"type":"FIXED","value":"RK"},{"type":"DATE","format":"yyyyMMdd"},{"type":"SEQ"}]
///   → RK-20261023-0001（分隔符取 section_symbol，本例为 "-"）
///   段类型：FIXED 固定文本 / DATE 日期（format 为 .NET 日期格式串）/ SEQ 流水（位数取 seq_length，左补 0）。
///   生成方法见 WmsEncodingRuleService.GenerateAsync（通用入口，其他服务注入即可调用）。
///
/// 【软删除】同 wms_strategy：表有 is_delete 无 delete_time，不能用 EntityBaseDel；
///   实体自行映射 IsDelete，服务层实现「查询排除 / 软删 / Add 清死行」，
///   库内 uk_object_active(biz_code, is_delete) 即为此设计（同业务对象可留一条死行）。
/// 【分段数量】分段配置固定 2~3 段（保存前校验，见 WmsEncodingRuleService.ValidateSegmentConfig）。
/// 【审计列】create_time/update_time 库内 NOT NULL → override 标 IsNullable=false 并给 UpdateTime 初始化器兜底。
/// （原 version 乐观锁列及字段已按需求移除）
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsEncodingRule", "WMS编码规则表")]
// 库内普通索引 idx_scene(scene_type, warehouse_type, status)（全为已映射列，按原名声明）；
// uk_object_active(biz_code, is_delete) 也按原名声明（is_delete 已映射，可声明）。
[SugarIndex("idx_scene", nameof(SceneType), OrderByType.Asc, nameof(WarehouseType), OrderByType.Asc, nameof(Status), OrderByType.Asc)]
[SugarIndex("uk_object_active", nameof(BizCode), OrderByType.Asc, nameof(IsDelete), OrderByType.Asc, IsUnique = true)]
public class WmsEncodingRule : EntityBase
{
    // ===== 主键与审计列覆盖（对齐库内契约，见类注释） =====

    /// <summary>主键（库内注释为「主键」，覆盖基类注释逐字对齐）</summary>
    [SugarColumn(ColumnName = "Id", ColumnDescription = "主键", IsPrimaryKey = true, IsIdentity = false)]
    public override long Id { get; set; }

    /// <summary>创建时间（库内 NOT NULL DEFAULT CURRENT_TIMESTAMP）</summary>
    [SugarColumn(ColumnDescription = "创建时间", IsNullable = false, IsOnlyIgnoreUpdate = true)]
    public override DateTime CreateTime { get; set; }

    /// <summary>更新时间（库内注释「更新时间」、列可空 DEFAULT NULL——以库内实际结构为准；初始化器兜底插入值，框架插入时不回填该字段）</summary>
    [SugarColumn(ColumnDescription = "更新时间", IsNullable = true)]
    public override DateTime? UpdateTime { get; set; } = DateTime.Now;

    // ===== 业务字段 =====

    /// <summary>业务对象唯一标识（如 INBOUND_ORDER、LOCATION，一个业务对象只允许一条启用规则）</summary>
    [SugarColumn(ColumnDescription = "业务对象唯一标识，如 INBOUND_ORDER、LOCATION", Length = 100)]
    [Required, MaxLength(100)]
    public string BizCode { get; set; } = "";

    /// <summary>规则名称（如 入库单号规则-常规）</summary>
    [SugarColumn(ColumnDescription = "规则名称", Length = 100)]
    [Required, MaxLength(100)]
    public string RuleName { get; set; } = "";

    /// <summary>场景（1库位 2入库单 3出库单 4波次 9其他；库内 tinyint 默认 9）</summary>
    [SugarColumn(ColumnDescription = "场景：1库位 2入库单 3出库单 4波次 9其他", ColumnDataType = "tinyint")]
    public WmsEncodingRuleSceneEnum SceneType { get; set; } = WmsEncodingRuleSceneEnum.Other;

    /// <summary>库位模板归属（1仓库模板 2库区模板；仅 scene_type=1 时有效）</summary>
    [SugarColumn(ColumnDescription = "库位模板：1仓库模板 2库区模板；scene_type=1时有效", ColumnDataType = "tinyint", IsNullable = true)]
    public WmsEncodingWarehouseTypeEnum? WarehouseType { get; set; }

    /// <summary>段间统一分隔符（默认 "-"，可置空串表示不加分隔）</summary>
    [SugarColumn(ColumnDescription = "段间统一分隔符", Length = 5)]
    [MaxLength(5)]
    public string SectionSymbol { get; set; } = "-";

    /// <summary>
    /// 分段配置数组（库内 json 且非空；示例见类注释。
    /// 默认 "[]" 保证插入值恒为合法 JSON——json 列写入非 JSON 文本会被 MySQL 直接拒绝）
    /// </summary>
    [SugarColumn(ColumnDescription = "分段配置数组，见示例", ColumnDataType = "json", IsNullable = false)]
    public string SegmentConfig { get; set; } = "[]";

    /// <summary>状态（1启用 0停用；库内 tinyint 默认 1）</summary>
    [SugarColumn(ColumnDescription = "状态：1启用 0停用", ColumnDataType = "tinyint")]
    public WmsEncodingRuleStatusEnum Status { get; set; } = WmsEncodingRuleStatusEnum.Enable;

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 255, IsNullable = true)]
    [MaxLength(255)]
    public string? Remark { get; set; }

    /// <summary>逻辑删除（表有 is_delete 无 delete_time，手工软删，见类注释；库内 tinyint 默认 0）</summary>
    [SugarColumn(ColumnDescription = "逻辑删除", ColumnDataType = "tinyint")]
    public bool IsDelete { get; set; }

    /// <summary>流水当前值（已发出的最后一个号；0 表示尚未生成过）</summary>
    [SugarColumn(ColumnDescription = "流水当前值")]
    public long SeqCurrentValue { get; set; }

    /// <summary>流水步长（默认 1，可配 5、10 等跳号）</summary>
    [SugarColumn(ColumnDescription = "流水步长")]
    public int SeqStep { get; set; } = 1;

    /// <summary>流水初始值（重置后/首次生成从该值开始，默认 1）</summary>
    [SugarColumn(ColumnDescription = "流水初始值")]
    public long SeqInitValue { get; set; } = 1;

    /// <summary>流水位数（不足左补 0，超出位数按实际位数输出）</summary>
    [SugarColumn(ColumnDescription = "流水位数，不足左补0")]
    public int SeqLength { get; set; } = 4;

    /// <summary>流水重置周期（0不重置 1按日 2按月 3按年；库内 tinyint 默认 0）</summary>
    [SugarColumn(ColumnDescription = "重置周期：0不重置 1按日 2按月 3按年", ColumnDataType = "tinyint")]
    public WmsEncodingResetEnum SeqResetType { get; set; } = WmsEncodingResetEnum.Never;

    /// <summary>上次重置时间（生成时若已跨过重置周期，先归到初始值再取号）</summary>
    [SugarColumn(ColumnDescription = "上次重置时间", IsNullable = true)]
    public DateTime? SeqLastResetTime { get; set; }
}
