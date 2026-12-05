namespace Wms.Application;

// ============================================================================
// 策略模式 · 契约层（只定义「输入什么、输出什么」，不含任何一条具体规则）
//
// 【统一上下文】两个接口都吃 WmsStrategyContext 的派生上下文：
//   IWmsInboundStrategy  —— 入库（type=2）：WmsInboundStrategyContext（Strategy/Inbound/）
//   IWmsOutboundStrategy —— 出库（type=1）：WmsOutboundStrategyContext（Strategy/Outbound/）
//   上下文按类型隔离，规则码 → 实现由 WmsAllocationStrategyRegistry 反射收录，新增规则零登记。
//
// 【职责边界】策略只做「排序」，返回有序候选；不查库、不落库、不感知 HTTP 与前端 Vo。
//   ① 候选库的查询与可用性过滤（状态/缓存位/已满）由执行器负责；
//   ④ 前端 Vo 构建由 WmsPutawayRecommendBuilder 负责。
//
// 【扩展方式】新增规则只需三步：① WmsAllocationRule 加常量并登记规则清单；
//   ② 在对应目录加一个继承基类的 sealed 类（Rule 返回该常量）；③ 注册表反射自动收录。
// ============================================================================

/// <summary>入库库位策略（strategy_type=2）：排序可选库位，返回上层可直接推荐的有序库位</summary>
public interface IWmsInboundStrategy
{
    /// <summary>规则码（对应 wms_strategy.allocation_rule，见 WmsAllocationRule）</summary>
    string Rule { get; }

    /// <summary>按本规则排序可选库位（输入统一入库上下文，不查库、不落库、不做筛选）</summary>
    List<WmsLocation> Sort(WmsInboundStrategyContext context);
}

/// <summary>出库货源策略（strategy_type=1）：排序候选装载行</summary>
public interface IWmsOutboundStrategy
{
    /// <summary>规则码（对应 wms_strategy.allocation_rule，见 WmsAllocationRule）</summary>
    string Rule { get; }

    /// <summary>排序候选装载行（输入统一出库上下文，不增减、不改数量）</summary>
    List<WmsContainerContent> Sort(WmsOutboundStrategyContext context);
}

/// <summary>策略公共工具：状态优先级、库位坐标/编码键、装载行时间序（保证各策略结果确定、可复现）</summary>
internal static class WmsAllocationSortHelper
{
    /// <summary>空编码兜底字符（排序落在常见字符之后，空编码排最后）；策略与执行器共用</summary>
    public const string EmptyLastKey = "\uffff";

    /// <summary>可用状态优先的排序键（AVAILABLE=0，其余=1）</summary>
    public static int StatusRank(WmsLocation l) => l.Status == WmsLocationStatus.Available ? 0 : 1;

    /// <summary>库位编码排序键（空编码排最后，保证确定性）</summary>
    public static string CodeKey(WmsLocation l) => string.IsNullOrWhiteSpace(l.Code) ? EmptyLastKey : l.Code;

    /// <summary>排号键（未维护排最后）</summary>
    public static int RowKey(WmsLocation l) => l.RowNo ?? int.MaxValue;

    /// <summary>列号键（未维护排最后）</summary>
    public static int ColKey(WmsLocation l) => l.ColNo ?? int.MaxValue;

    /// <summary>层号键（未维护排最后）</summary>
    public static int LayerKey(WmsLocation l) => l.LayerNo ?? int.MaxValue;

    /// <summary>装载行入库时间键（CreateTime 为空视为最早，参与 FIFO 排序）</summary>
    public static DateTime InTime(WmsContainerContent r) => r.CreateTime == default ? DateTime.MinValue : r.CreateTime;
}
