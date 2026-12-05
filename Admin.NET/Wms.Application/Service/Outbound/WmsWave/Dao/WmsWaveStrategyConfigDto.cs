namespace Wms.Application;

/// <summary>出库波次策略配置分页入参</summary>
public class WmsWaveStrategyConfigPageInput : WmsPageInput
{
    /// <summary>按波次策略码筛选（WAVE_FIFO / WAVE_CUSTOMER / WAVE_ORDER_STRUCTURE / WAVE_SKU_OVERLAP）</summary>
    public string? StrategyCode { get; set; }

    /// <summary>按启用状态筛选</summary>
    public WmsStrategyStatusEnum? Status { get; set; }

    /// <summary>仓库Id（与基类同名字段，显式 new 消除隐藏警告）</summary>
    public new long WarehouseId { get; set; }
}

/// <summary>出库波次策略配置 VO</summary>
public class WmsWaveStrategyConfigVo
{
    public long Id { get; set; }

    /// <summary>适用仓库Id，0=全局模板</summary>
    public long WarehouseId { get; set; }

    /// <summary>波次策略码</summary>
    public string StrategyCode { get; set; } = "";

    /// <summary>策略名称</summary>
    public string StrategyName { get; set; } = "";

    /// <summary>优先级，越小越优先</summary>
    public int Priority { get; set; }

    /// <summary>单波最大订单数，0=不限</summary>
    public int MaxOrderCount { get; set; }

    /// <summary>单波最大数量，0=不限</summary>
    public decimal MaxQty { get; set; }

    /// <summary>启用状态</summary>
    public WmsStrategyStatusEnum Status { get; set; }

    /// <summary>展示排序</summary>
    public int SortOrder { get; set; }

    /// <summary>规则扩展参数JSON（排除SKU/分类、订单结构模式）</summary>
    public string? RuleParamsJson { get; set; }

    /// <summary>模板说明</summary>
    public string? Remark { get; set; }

    /// <summary>软删标志：编辑时随整行回传，避免把已删除行更新复活</summary>
    public bool IsDelete { get; set; }
    public DateTime CreateTime { get; set; }
    public DateTime? UpdateTime { get; set; }
}

/// <summary>独立波次规则下拉选项</summary>
public class WmsWaveRuleOptionVo
{
    public string Code { get; set; } = "";
    public string Name { get; set; } = "";
}

/// <summary>自动波次平台参数开关视图：对应平台参数中的自动处理/自动下发</summary>
public class WmsWaveAutoSwitchVo
{
    /// <summary>出库波次自动处理总开关</summary>
    public bool AutoEnabled { get; set; }

    /// <summary>满波后自动创建出库设备任务开关</summary>
    public bool AutoIssueEnabled { get; set; }
}

/// <summary>自动波次平台参数开关入参</summary>
public class WmsWaveAutoSwitchInput
{
    /// <summary>出库波次自动处理总开关</summary>
    public bool AutoEnabled { get; set; }

    /// <summary>满波后自动创建出库设备任务开关</summary>
    public bool AutoIssueEnabled { get; set; }
}
