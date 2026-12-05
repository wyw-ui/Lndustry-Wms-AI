namespace Wms.Application;

/// <summary>
/// 波次策略注册表：反射扫描 IWmsWaveStrategy 实现，按 Rule 建字典。
/// 未知/空规则回退 WmsWaveRule.Default，避免自动链路中断。新增策略无需改注册表。
/// </summary>
public static class WmsWaveStrategyRegistry
{
    private static readonly Dictionary<string, IWmsWaveStrategy> Strategies;

    static WmsWaveStrategyRegistry()
    {
        Strategies = new Dictionary<string, IWmsWaveStrategy>(StringComparer.OrdinalIgnoreCase);
        foreach (var type in typeof(WmsWaveStrategyRegistry).Assembly.GetTypes())
        {
            if (type.IsAbstract || type.IsInterface) continue;
            if (!typeof(IWmsWaveStrategy).IsAssignableFrom(type)) continue;
            if (Activator.CreateInstance(type) is not IWmsWaveStrategy strategy) continue;
            Strategies[strategy.Rule] = strategy;
        }
    }

    /// <summary>按规则码取策略；未命中回退 FIFO</summary>
    public static IWmsWaveStrategy Get(string? rule)
        => !string.IsNullOrWhiteSpace(rule) && Strategies.TryGetValue(rule, out var strategy)
            ? strategy
            : Strategies[WmsWaveRule.Default];

    /// <summary>已注册规则码（配置保存校验使用）</summary>
    public static IReadOnlyCollection<string> Rules => Strategies.Keys;
}
