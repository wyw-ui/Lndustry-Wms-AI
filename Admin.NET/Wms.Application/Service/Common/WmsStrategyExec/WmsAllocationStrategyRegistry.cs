namespace Wms.Application;

/// <summary>
/// 【策略注册表 · 规则分发表】上层输入策略编码/规则码 → 找到对应策略实现。
/// ① 反射扫描本程序集所有 IWmsInboundStrategy / IWmsOutboundStrategy 实现（跳过抽象基类/接口），
///    按 Rule（忽略大小写）分别装进两个字典 —— 新增策略零登记；
/// ② 取不到（未配置/规则码写错）时回落该类型的默认规则，口径统一取 WmsAllocationRule.DefaultOf；
/// ③ InboundRules / OutboundRules 同时作为策略保存校验的白名单，与运行时取实现同源。
/// </summary>
public static class WmsAllocationStrategyRegistry
{
    private static readonly Dictionary<string, IWmsInboundStrategy> InboundStrategies;
    private static readonly Dictionary<string, IWmsOutboundStrategy> OutboundStrategies;

    static WmsAllocationStrategyRegistry()
    {
        InboundStrategies = new Dictionary<string, IWmsInboundStrategy>(StringComparer.OrdinalIgnoreCase);
        OutboundStrategies = new Dictionary<string, IWmsOutboundStrategy>(StringComparer.OrdinalIgnoreCase);

        foreach (var type in typeof(WmsAllocationStrategyRegistry).Assembly.GetTypes())
        {
            if (type.IsAbstract || type.IsInterface) continue;

            if (typeof(IWmsInboundStrategy).IsAssignableFrom(type)
                && Activator.CreateInstance(type) is IWmsInboundStrategy inbound)
                InboundStrategies[inbound.Rule] = inbound;

            if (typeof(IWmsOutboundStrategy).IsAssignableFrom(type)
                && Activator.CreateInstance(type) is IWmsOutboundStrategy outbound)
                OutboundStrategies[outbound.Rule] = outbound;
        }
    }

    /// <summary>按规则码取入库策略：未配置/未知规则回落该类型默认规则（空库位优先）</summary>
    public static IWmsInboundStrategy GetInbound(string? rule)
        => GetOrFallback(InboundStrategies, rule, WmsStrategyTypeEnum.Inbound);

    /// <summary>按规则码取出库策略：未配置/未知规则回落该类型默认规则（整托优先）</summary>
    public static IWmsOutboundStrategy GetOutbound(string? rule)
        => GetOrFallback(OutboundStrategies, rule, WmsStrategyTypeEnum.Outbound);

    /// <summary>② 通用取实现：命中直接返回，未命中按 DefaultOf 回退，字典异常时取首个保证不阻断业务</summary>
    private static TStrategy GetOrFallback<TStrategy>(
        Dictionary<string, TStrategy> strategies, string? rule, WmsStrategyTypeEnum strategyType)
    {
        if (!string.IsNullOrWhiteSpace(rule) && strategies.TryGetValue(rule, out var strategy))
            return strategy;
        return strategies.TryGetValue(WmsAllocationRule.DefaultOf(strategyType), out var fallback)
            ? fallback
            : strategies.Values.First();
    }

    /// <summary>已注册的入库规则码（入库分发表；策略保存校验白名单之一，也作排障/自检用）</summary>
    public static IReadOnlyCollection<string> InboundRules => InboundStrategies.Keys;

    /// <summary>已注册的出库规则码（出库分发表；策略保存校验白名单之一，也作排障/自检用）</summary>
    public static IReadOnlyCollection<string> OutboundRules => OutboundStrategies.Keys;
}
