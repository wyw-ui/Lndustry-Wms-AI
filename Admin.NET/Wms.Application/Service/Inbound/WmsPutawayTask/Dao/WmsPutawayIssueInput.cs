namespace Wms.Application;

/// <summary>
/// 「上架」入参：分配库位、拆分明细并创建待执行设备任务。
/// Allocations 是弹框最终确认的库位分布：前端可在策略推荐基础上手动改库位 / 数量（下拉只列本仓库库位），
/// 传了就以后端二次校验后的手动结果为准（校验仓库归属、数量守恒、规格重量 ≤ 库位剩余承重）；
/// 不传则按 StrategyCode 重新计算（兼容旧调用）。
/// </summary>
public class WmsPutawayIssueInput
{
    /// <summary>上架任务Id</summary>
    public long Id { get; set; }

    /// <summary>上架策略编码（Allocations 为空时按它计算；留空 = 仓库默认策略）</summary>
    public string StrategyCode { get; set; } = "";

    /// <summary>上架执行人用户Id（前端默认当前登录用户、可手选；不传则保留任务原执行人）</summary>
    public long? OperatorUserId { get; set; }

    /// <summary>上架执行人姓名（用户改名不影响历史任务显示）</summary>
    public string OperatorUserName { get; set; } = "";

    /// <summary>只使用无托盘库位（弹框开关，默认 false；Allocations 为空时影响策略推荐）</summary>
    public bool OnlyNoPallet { get; set; }

    /// <summary>确认的库位分布（一条上架明细 → 多个库位及数量）</summary>
    public List<WmsPutawayManualAllocation> Allocations { get; set; } = new();
}

/// <summary>一条上架明细的手动库位分布</summary>
public class WmsPutawayManualAllocation
{
    /// <summary>上架任务明细Id</summary>
    public long DetailId { get; set; }

    /// <summary>该明细分配到的库位与数量（合计必须等于明细上架数量）</summary>
    public List<WmsPutawayManualLine> Lines { get; set; } = new();
}

/// <summary>手动分配的一行：一个目标库位 + 该库位分配数量</summary>
public class WmsPutawayManualLine
{
    /// <summary>目标库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>分配到该库位的数量</summary>
    public decimal Qty { get; set; }

    /// <summary>该库位使用的已有托盘编码（仅无托盘库位上架必填；填了就不自动建托盘）</summary>
    public string ContainerCode { get; set; } = "";
}

/// <summary>
/// 上架分配需求：一行 = 一个「物料规格 + 数量」（对应一条未分配的上架任务明细）。
/// 分配服务只依赖这个轻量模型，不直接吃数据库实体，便于预览/落库/校验共用。
/// </summary>
public class WmsPutawayAllocationItem
{
    /// <summary>上架任务明细Id（分配结果的键）</summary>
    public long DetailId { get; set; }

    /// <summary>物料Id（策略的合并/属性匹配规则按它区分）</summary>
    public long SkuId { get; set; }

    /// <summary>物料名称（错误提示用）</summary>
    public string SkuName { get; set; } = "";

    /// <summary>物料规格（错误提示/设备任务明细用）</summary>
    public string Spec { get; set; } = "";

    /// <summary>待分配数量</summary>
    public decimal Qty { get; set; }
}
