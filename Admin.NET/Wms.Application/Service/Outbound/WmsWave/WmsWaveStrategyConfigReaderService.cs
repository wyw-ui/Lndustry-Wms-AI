namespace Wms.Application;

/// <summary>自动成波运行时参数快照：一次查询取齐策略码/名称/容量，避免同一分组重复读配置表。</summary>
public sealed class WmsWaveStrategySnapshot
{
    /// <summary>命中的独立成波策略码（非法配置回退 WAVE_FIFO）</summary>
    public string Code { get; set; } = WmsWaveRule.Default;

    /// <summary>策略显示名（写波次快照，便于追溯）</summary>
    public string Name { get; set; } = "先进先出";

    /// <summary>单波最大订单数（&lt;=0 不限）</summary>
    public int MaxOrderCount { get; set; }

    /// <summary>单波最大应收数量（&lt;=0 不限）</summary>
    public decimal MaxQty { get; set; }

    /// <summary>规则扩展参数（排除SKU/分类、订单结构模式）</summary>
    public WmsWaveRuleParams RuleParams { get; set; } = new();
}

/// <summary>
/// 出库波次策略配置读取：策略与参数统一由 wms_wave_strategy_config 配置表决定。
/// ① 总开关/自动下发开关读系统参数；② 生效策略 = 该仓库下优先级最高的启用模板；
/// ③ 配置表无数据时给安全默认值（FIFO / 50单 / 不限）。
/// </summary>
public class WmsWaveStrategyConfigReaderService : ITransient
{
    private const int DefaultMaxOrderCount = 50;
    private const decimal DefaultMaxQty = 0m;

    private readonly SysConfigService _sysConfigService;
    private readonly SqlSugarRepository<WmsWaveStrategyConfig> _configRep;

    public WmsWaveStrategyConfigReaderService(SysConfigService sysConfigService,
        SqlSugarRepository<WmsWaveStrategyConfig> configRep)
    {
        _sysConfigService = sysConfigService;
        _configRep = configRep;
    }

    /// <summary>
    /// 自动成波总开关（默认 false）。
    /// 仅读取出库语义新码；新码缺失或非法时按关闭处理。
    /// </summary>
    public async Task<bool> IsAutoEnabledAsync()
        => await GetSwitchAsync(ConfigConst.WmsWaveAutoEnabled);

    /// <summary>成波后是否自动创建出库任务（总开关开启后生效）</summary>
    public async Task<bool> IsAutoIssueEnabledAsync()
        => await GetSwitchAsync(ConfigConst.WmsWaveAutoIssueEnabled);

    /// <summary>读布尔开关：仅按配置码读取，缺失或非法值均返回 false</summary>
    private async Task<bool> GetSwitchAsync(string code)
    {
        var value = await _sysConfigService.GetConfigValue<string>(code);
        return bool.TryParse(value, out var enabled) && enabled;
    }

    /// <summary>
    /// 一次读取自动成波完整参数：① 取仓库级优先的启用模板 → ② 规则码白名单校验 → ③ 组装快照。
    /// 自动成波/补偿任务统一走本方法，保证分组容量、波次快照、满波判定使用同一份配置。
    /// </summary>
    public async Task<WmsWaveStrategySnapshot> GetStrategySnapshotAsync(long warehouseId = 0)
    {
        var config = await QueryConfigAsync(warehouseId);
        var code = config != null && WmsWaveRule.Rules.Contains(config.StrategyCode)
            ? config.StrategyCode
            : WmsWaveRule.Default;
        var name = string.IsNullOrWhiteSpace(config?.StrategyName) ? DefaultRuleName(code) : config!.StrategyName;
        return new WmsWaveStrategySnapshot
        {
            Code = code,
            Name = name,
            MaxOrderCount = config?.MaxOrderCount ?? DefaultMaxOrderCount,
            MaxQty = config?.MaxQty ?? DefaultMaxQty,
            RuleParams = WmsWaveRuleParamsParser.Parse(config?.RuleParamsJson)
        };
    }

    /// <summary>当前生效策略码：取该仓库下启用模板中优先级最高的 StrategyCode；无配置回退 FIFO</summary>
    public async Task<string> GetStrategyCodeAsync(long warehouseId = 0)
        => (await GetStrategySnapshotAsync(warehouseId)).Code;

    /// <summary>单波最大订单数（模板优先，默认 50）</summary>
    public async Task<int> GetMaxOrderCountAsync(long warehouseId = 0)
        => (await GetStrategySnapshotAsync(warehouseId)).MaxOrderCount;

    /// <summary>单波最大数量（模板优先，默认不限）</summary>
    public async Task<decimal> GetMaxQtyAsync(long warehouseId = 0)
        => (await GetStrategySnapshotAsync(warehouseId)).MaxQty;

    /// <summary>策略名称（成波快照）</summary>
    public async Task<string> GetStrategyNameAsync(long warehouseId = 0)
        => (await GetStrategySnapshotAsync(warehouseId)).Name;

    /// <summary>配置未维护策略名称时的默认展示名，按规则码逐项兜底。</summary>
    private static string DefaultRuleName(string code) => code switch
    {
        WmsWaveRule.Customer => "客户聚合",
        WmsWaveRule.OrderStructure => "订单结构分层",
        WmsWaveRule.SkuOverlap => "SKU重合聚合",
        _ => "先进先出"
    };

    /// <summary>按仓库取当前生效模板：仓库级配置优先于全局(0)，多个按优先级取第一条</summary>
    private async Task<WmsWaveStrategyConfig?> QueryConfigAsync(long warehouseId)
        => await _configRep.AsQueryable()
            .Where(c => !c.IsDelete 
                        && c.Status == WmsStrategyStatusEnum.Enable
                        && (c.WarehouseId == warehouseId || c.WarehouseId == 0))
            .OrderBy(c => c.WarehouseId, OrderByType.Desc)
            .OrderBy(c => c.Priority, OrderByType.Asc)
            .FirstAsync();
}
