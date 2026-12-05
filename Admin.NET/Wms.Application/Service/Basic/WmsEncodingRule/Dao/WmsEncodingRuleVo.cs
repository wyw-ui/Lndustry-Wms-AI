namespace Wms.Application;

/// <summary>
/// WmsEncodingRuleVo —— WMS 编码规则的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// 注意：含 IsDelete —— 编辑弹窗回传整行时必须带上，防止更新时把软删标志写回 false。
/// （原 Version 乐观锁字段已随列移除）
/// </summary>
public class WmsEncodingRuleVo
{
    /// <summary>业务对象唯一标识（如 INBOUND_ORDER、LOCATION）</summary>
    public string BizCode { get; set; } = "";

    /// <summary>规则名称</summary>
    public string RuleName { get; set; } = "";

    /// <summary>场景（1库位/2入库单/3出库单/4波次/9其他）</summary>
    public WmsEncodingRuleSceneEnum SceneType { get; set; } = WmsEncodingRuleSceneEnum.Other;

    /// <summary>库位模板归属（1仓库模板/2库区模板，仅 scene_type=1 有效）</summary>
    public WmsEncodingWarehouseTypeEnum? WarehouseType { get; set; }

    /// <summary>段间统一分隔符</summary>
    public string SectionSymbol { get; set; } = "-";

    /// <summary>分段配置数组（JSON 字符串，示例见实体注释）</summary>
    public string SegmentConfig { get; set; } = "[]";

    /// <summary>状态（1启用/0停用）</summary>
    public WmsEncodingRuleStatusEnum Status { get; set; } = WmsEncodingRuleStatusEnum.Enable;

    /// <summary>备注</summary>
    public string? Remark { get; set; }

    /// <summary>逻辑删除（回传整行时必须带上，见类注释）</summary>
    public bool IsDelete { get; set; }

    /// <summary>流水当前值（已发出的最后一个号；0 表示尚未生成过）</summary>
    public long SeqCurrentValue { get; set; }

    /// <summary>流水步长</summary>
    public int SeqStep { get; set; } = 1;

    /// <summary>流水初始值</summary>
    public long SeqInitValue { get; set; } = 1;

    /// <summary>流水位数（不足左补 0）</summary>
    public int SeqLength { get; set; } = 4;

    /// <summary>流水重置周期（0不重置/1按日/2按月/3按年）</summary>
    public WmsEncodingResetEnum SeqResetType { get; set; } = WmsEncodingResetEnum.Never;

    /// <summary>上次重置时间</summary>
    public DateTime? SeqLastResetTime { get; set; }

    // ===== 审计字段（与 EntityBase 对齐，保证前端既有字段不变） =====

    /// <summary>主键Id</summary>
    public long Id { get; set; }

    /// <summary>创建时间</summary>
    public DateTime CreateTime { get; set; }

    /// <summary>更新时间</summary>
    public DateTime? UpdateTime { get; set; }

    /// <summary>创建者Id</summary>
    public long? CreateUserId { get; set; }

    /// <summary>创建者姓名</summary>
    public string? CreateUserName { get; set; }

    /// <summary>修改者Id</summary>
    public long? UpdateUserId { get; set; }

    /// <summary>修改者姓名</summary>
    public string? UpdateUserName { get; set; }
}
