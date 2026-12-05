namespace Wms.Application;

// ============================================================================
// 分配规则取值常量（对应 wms_strategy.allocation_rule 字符串契约）
//
// 【2026-11 规则集重构】规则按策略类型分成两套，互不混用：
//   入库策略（strategy_type=2）：空库位(默认) / 固定库位 / 就近邻近 / 合并混放 / 属性匹配 / 托盘散堆
//   出库策略（strategy_type=1）：整托优先(默认) / 先进先出 / 先到期先出 / 后进先出 / 波次拣选 / 补货清空优先
// 每条规则对应 Strategy/Inbound、Strategy/Outbound 目录下一个继承基类的 sealed 策略类；
// 前端下拉与后端白名单校验都读 RulesOf() / 注册表，新增规则时只改这里 + 加一个类（不要在前端另写一份清单）。
// ============================================================================

/// <summary>分配规则字典键（写入 wms_strategy.allocation_rule 的字符串值）</summary>
public static class WmsAllocationRule
{
    // ===== 入库策略（strategy_type = 2） =====

    /// <summary>固定库位：按排/列/层/编码确定性落位，同一物料恒定命中同一库位</summary>
    public const string FixedLocation = "FIXED_LOCATION";

    /// <summary>空库位（系统默认）：无托盘空位优先，其次有托盘无货、未满库位</summary>
    public const string EmptyLocation = "EMPTY_LOCATION";

    /// <summary>就近/邻近：巷道行走代价升序 + 低层优先 + 剩余承载大的优先</summary>
    public const string Nearest = "NEAREST";

    /// <summary>合并/混放：优先推荐已有同物料的库位（同品聚拢）</summary>
    public const string Merge = "MERGE";

    /// <summary>属性匹配：按库位承重/库位类型与物料重量/单位匹配</summary>
    public const string AttributeMatch = "ATTRIBUTE_MATCH";

    /// <summary>托盘/散堆：整托优先托盘位，其次箱位，最后地堆</summary>
    public const string PalletStack = "PALLET_STACK";

    // ===== 出库策略（strategy_type = 1） =====

    /// <summary>整托优先（系统默认）：单托盘够用优先、多个按先进先出、无整托时最少托盘组合，最少创建出库任务</summary>
    public const string PalletFirst = "PALLET_FIRST";

    /// <summary>先进先出：按装载/入库时间升序</summary>
    public const string Fifo = "FIFO";

    /// <summary>先到期先出：按批次失效日期升序（无失效日期排最后）</summary>
    public const string Fefo = "FEFO";

    /// <summary>后进先出：按装载/入库时间降序</summary>
    public const string Lifo = "LIFO";

    /// <summary>波次拣选：按库位编码聚簇，一次走到位减少往返</summary>
    public const string WaveBatch = "WAVE_BATCH";

    /// <summary>补货/清空优先：剩余可用量少的托盘先出，快速清空零散库存</summary>
    public const string ReplenishFirst = "REPLENISH_FIRST";

    // ===== 规则清单（前端下拉 + 后端校验的唯一数据源） =====

    /// <summary>入库策略可选规则（按展示顺序）</summary>
    public static readonly IReadOnlyList<WmsAllocationRuleOptionVo> InboundRules = new List<WmsAllocationRuleOptionVo>
    {
        new() { Value = FixedLocation, Label = "固定库位", Description = "按库位编码确定性落位，同一物料恒定命中同一库位", StrategyType = WmsStrategyTypeEnum.Inbound },
        new() { Value = EmptyLocation, Label = "空库位（系统默认）", Description = "无托盘空位优先，其次有托盘无货、未满库位，避免混放", StrategyType = WmsStrategyTypeEnum.Inbound },
        new() { Value = Nearest, Label = "就近/邻近", Description = "巷道行走代价升序 + 低层优先 + 剩余承载大的优先", StrategyType = WmsStrategyTypeEnum.Inbound },
        new() { Value = Merge, Label = "合并/混放", Description = "优先推荐已有同物料的库位（同品聚拢），其次空库位", StrategyType = WmsStrategyTypeEnum.Inbound },
        new() { Value = AttributeMatch, Label = "属性匹配", Description = "按库位承重与库位类型匹配物料重量/单位（可扩展温层等属性）", StrategyType = WmsStrategyTypeEnum.Inbound },
        new() { Value = PalletStack, Label = "托盘/散堆", Description = "整托上架优先托盘位，其次箱位，最后地堆位", StrategyType = WmsStrategyTypeEnum.Inbound },
    };

    /// <summary>出库策略可选规则（按展示顺序）</summary>
    public static readonly IReadOnlyList<WmsAllocationRuleOptionVo> OutboundRules = new List<WmsAllocationRuleOptionVo>
    {
        new() { Value = PalletFirst, Label = "整托优先（最少出库任务）", Description = "单托盘够用优先，多个按先进先出；无整托时按可用量降序最少组合，同规格尽量同库位出库", StrategyType = WmsStrategyTypeEnum.Outbound },
        new() { Value = Fifo, Label = "先进先出（FIFO）", Description = "按装载/入库时间升序，先入库的先出", StrategyType = WmsStrategyTypeEnum.Outbound },
        new() { Value = Fefo, Label = "先到期先出（FEFO）", Description = "按批次失效日期升序，效期近的先出，适合食品/医药", StrategyType = WmsStrategyTypeEnum.Outbound },
        new() { Value = Lifo, Label = "后进先出（LIFO）", Description = "按装载/入库时间降序，最新入库的先出，适合堆叠存放", StrategyType = WmsStrategyTypeEnum.Outbound },
        new() { Value = WaveBatch, Label = "波次拣选", Description = "按库位编码聚簇排序，同库位一次拣完，减少往返", StrategyType = WmsStrategyTypeEnum.Outbound },
        new() { Value = ReplenishFirst, Label = "补货/清空优先", Description = "剩余可用量少的托盘先出，先清空尾货腾出货位", StrategyType = WmsStrategyTypeEnum.Outbound },
    };

    /// <summary>取某策略类型的可选规则（非出库即入库；其它类型返回空列表）</summary>
    public static IReadOnlyList<WmsAllocationRuleOptionVo> RulesOf(WmsStrategyTypeEnum strategyType) => strategyType switch
    {
        WmsStrategyTypeEnum.Outbound => OutboundRules,
        WmsStrategyTypeEnum.Inbound => InboundRules,
        _ => Array.Empty<WmsAllocationRuleOptionVo>()
    };

    /// <summary>
    /// 【默认规则唯一口径】未配置/规则码写错时的回落值：
    /// 入库 EMPTY_LOCATION（与种子数据 PUTAWAY_EMPTY 的 Priority=100 一致）、出库 PALLET_FIRST。
    /// 注册表回退、结果包装、预览展示都读这里，避免多处硬编码出现不同默认值。
    /// </summary>
    public static string DefaultOf(WmsStrategyTypeEnum strategyType)
        => strategyType == WmsStrategyTypeEnum.Outbound ? PalletFirst : EmptyLocation;
}

/// <summary>
/// 分配规则选项（接口返回给前端下拉，也作后端规则清单）：
/// 选择策略类型 → 只展示该类型下的规则，避免「出库策略选到入库规则」这种配置事故。
/// </summary>
public class WmsAllocationRuleOptionVo
{
    /// <summary>规则码（写入 wms_strategy.allocation_rule 的值）</summary>
    public string Value { get; set; } = "";

    /// <summary>规则名称（下拉展示）</summary>
    public string Label { get; set; } = "";

    /// <summary>规则说明（下拉项副标题/提示）</summary>
    public string Description { get; set; } = "";

    /// <summary>归属策略类型（1出库 2入库）</summary>
    public WmsStrategyTypeEnum StrategyType { get; set; }
}

/// <summary>
/// 【通用分配结果】策略推荐/排序的统一返回体 —— 任何服务调用策略执行器都拿这个结构，
/// 既拿到「实际用了哪条策略」，也拿到「排序后的候选集合」，前端弹框据此显示策略名并支持切换。
///
/// 约定：
///   Items 是已按策略排序的候选（入库=库位，出库=托盘装载行），调用方直接取第一个或全部展示；
///   未配置策略时 StrategyId=0、AllocationRule 回落该类型默认规则，但仍会返回候选（不影响既有业务）。
/// </summary>
/// <typeparam name="T">候选类型：WmsLocation（入库库位）/ WmsContainerContent（出库装载行）</typeparam>
public class WmsAllocationResult<T>
{
    /// <summary>命中的策略Id（0 = 该仓库该类型下没有启用策略，走了默认口径）</summary>
    public long StrategyId { get; set; }

    /// <summary>命中的策略编码（如 PUTAWAY_EMPTY；未配置时为空）</summary>
    public string StrategyCode { get; set; } = "";

    /// <summary>命中的策略名称（前端「当前策略」展示用）</summary>
    public string StrategyName { get; set; } = "";

    /// <summary>实际生效的分配规则（见 WmsAllocationRule）</summary>
    public string AllocationRule { get; set; } = WmsAllocationRule.DefaultOf(WmsStrategyTypeEnum.Inbound);

    /// <summary>排序后的候选集合</summary>
    public List<T> Items { get; set; } = new();
}

/// <summary>
/// 【策略下拉选项】供前端「切换策略」下拉使用（只读、轻量）：
/// 只返回该仓库该类型下「启用且未删除」的策略（含全局模板 warehouse_id=0），按优先级升序。
/// </summary>
public class WmsStrategyOptionVo
{
    /// <summary>策略Id</summary>
    public long Id { get; set; }

    /// <summary>策略编码（切换时回传给推荐/下发接口的就是它）</summary>
    public string StrategyCode { get; set; } = "";

    /// <summary>策略名称</summary>
    public string StrategyName { get; set; } = "";

    /// <summary>库位规则（见 WmsAllocationRule）</summary>
    public string AllocationRule { get; set; } = "";

    /// <summary>执行优先级（越小越优先，前端可展示）</summary>
    public int Priority { get; set; }
}

// 2026-11：wms_strategy.fallback_strategy 字段已删除（实体/VO/种子/页面/算法同步移除）。
// 选不出候选时统一返回空列表，由调用方提示「无可用库位，请调整策略或补充库位」，不再自动放宽口径。
