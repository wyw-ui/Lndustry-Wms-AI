namespace Wms.Application;

// ============================================================================
// 出库波次自动成波策略 · 独立目录（不放入 WmsStrategyExec，不复用 wms_strategy）
//
// 【为什么独立】现有 WmsStrategy 表达「库位/货源排序」；波次自动成波表达「订单如何成波」。
//   二者输入、输出、执行时机都不同，混在一起会污染现有策略下拉与校验。
//
// 【分层约定】
//   ① 查询：WmsWaveAutoService 查出候选出库单（已审核、未入波、带明细/SKU）；
//   ② 策略：本目录只按规则分组，不查库、不落库、不感知 HTTP；
//   ③ 执行：WmsWaveAutoService 调 WmsWaveService.Add/Issue 建波与下发（与人工完全同口径）。
//
// 【扩展方式】① WmsWaveRule 加常量并登记 Rules；② 加 sealed 策略类，Rule 返回该常量。
// ============================================================================

/// <summary>出库波次自动成波独立规则码（与 wms_strategy.allocation_rule 完全隔离）</summary>
public static class WmsWaveRule
{
    /// <summary>先进先出（默认）：候选单按计划出库时间升序成波</summary>
    public const string Fifo = "WAVE_FIFO";

    /// <summary>收货方聚合：同客户单据优先成同一波</summary>
    public const string Customer = "WAVE_CUSTOMER";

    /// <summary>订单结构分层：单品单件/单品多件/多品分别成波</summary>
    public const string OrderStructure = "WAVE_ORDER_STRUCTURE";

    /// <summary>SKU重合聚合：存在相同 SkuId（物料规格）的订单加入同一波次</summary>
    public const string SkuOverlap = "WAVE_SKU_OVERLAP";

    /// <summary>规则清单（配置校验与前端下拉使用，不进入 wms_strategy 下拉）</summary>
    public static readonly IReadOnlyList<string> Rules = new[]
    {
        Fifo,
        Customer,
        OrderStructure,
        SkuOverlap
    };

    /// <summary>默认规则（未知规则回退值）</summary>
    public const string Default = Fifo;

    /// <summary>
    /// 是否需要按 GroupKey（波次名称）精确匹配现有波次。
    /// FIFO 允许不同分组键合流；其余策略必须按分组键隔离，避免混波。
    /// </summary>
    public static bool NeedMatchGroupKey(string? code)
        => !string.Equals(code, Fifo, StringComparison.OrdinalIgnoreCase);
}

/// <summary>订单结构模式：控制订单结构策略是全部分组，还是只处理某一种结构。</summary>
public static class WmsWaveStructureMode
{
    public const string All = "ALL";
    public const string SingleOne = "SINGLE_ONE";
    public const string SingleMulti = "SINGLE_MULTI";
    public const string MultiSku = "MULTI_SKU";

    /// <summary>合法模式清单（配置保存校验使用）</summary>
    public static readonly IReadOnlyList<string> Values = new[]
    {
        All,
        SingleOne,
        SingleMulti,
        MultiSku
    };

    /// <summary>规范化结构模式：空值回退 ALL，统一大写。</summary>
    public static string Normalize(string? mode)
        => string.IsNullOrWhiteSpace(mode) ? All : mode.Trim().ToUpperInvariant();
}

/// <summary>
/// 自动成波扩展参数：
/// ① excludeSkuIds/excludeCategoryIds 为所有策略共用的前置过滤；
/// ② structureMode 仅订单结构策略读取；
/// ③ 参数从 wms_wave_strategy_config.rule_params_json 解析，空值使用默认。
/// </summary>
public sealed class WmsWaveRuleParams
{
    /// <summary>排除SKU：订单明细任一 SkuId 命中则整单不进自动波次</summary>
    public List<long> ExcludeSkuIds { get; set; } = new();

    /// <summary>排除分类：订单明细任一 Sku.CategoryId 命中则整单不进自动波次</summary>
    public List<long> ExcludeCategoryIds { get; set; } = new();

    /// <summary>订单结构模式：ALL=三类分别成波；其他值=只处理指定结构</summary>
    public string StructureMode { get; set; } = WmsWaveStructureMode.All;
}

/// <summary>
/// 规则参数解析：① 空JSON用默认值；② JSON非法时严格模式抛错、宽松模式回退默认；③ 统一规范化集合。
/// </summary>
public static class WmsWaveRuleParamsParser
{
    /// <summary>宽松解析：运行时读取配置使用，非法JSON回退默认参数，保证自动链路不中断。</summary>
    public static WmsWaveRuleParams Parse(string? json)
    {
        var result = TryDeserialize(json, out var error);
        if (!string.IsNullOrWhiteSpace(error)) return new WmsWaveRuleParams();
        return Normalize(result);
    }

    /// <summary>严格解析：配置保存使用，非法JSON或非法ID直接抛参数错误。</summary>
    public static WmsWaveRuleParams ParseStrict(string? json)
    {
        var result = TryDeserialize(json, out var error);
        if (!string.IsNullOrWhiteSpace(error)) throw new ArgumentException(error);

        result = Normalize(result);
        if (result.ExcludeSkuIds.Any(id => id <= 0))
            throw new ArgumentException("排除SKU Id必须大于0");
        if (result.ExcludeCategoryIds.Any(id => id <= 0))
            throw new ArgumentException("排除分类 Id必须大于0");
        if (!WmsWaveStructureMode.Values.Contains(result.StructureMode))
            throw new ArgumentException("订单结构模式不在合法清单内");
        return result;
    }

    private static WmsWaveRuleParams TryDeserialize(string? json, out string error)
    {
        error = "";
        if (string.IsNullOrWhiteSpace(json)) return new WmsWaveRuleParams();
        try
        {
            var options = new System.Text.Json.JsonSerializerOptions
            {
                PropertyNameCaseInsensitive = true
            };
            return System.Text.Json.JsonSerializer.Deserialize<WmsWaveRuleParams>(json, options)
                   ?? new WmsWaveRuleParams();
        }
        catch
        {
            error = "规则参数JSON格式不正确";
            return new WmsWaveRuleParams();
        }
    }

    private static WmsWaveRuleParams Normalize(WmsWaveRuleParams value)
    {
        value.ExcludeSkuIds = (value.ExcludeSkuIds ?? new()).Where(id => id > 0).Distinct().ToList();
        value.ExcludeCategoryIds = (value.ExcludeCategoryIds ?? new()).Where(id => id > 0).Distinct().ToList();
        value.StructureMode = WmsWaveStructureMode.Normalize(value.StructureMode);
        return value;
    }
}

/// <summary>SKU重合策略使用的现有自动波次SKU索引（查询层准备，策略层只读取）</summary>
public sealed class WmsWaveSkuIndex
{
    /// <summary>现有自动波次Id</summary>
    public long WaveId { get; set; }

    /// <summary>现有波次名称（稳定分组键来源）</summary>
    public string WaveName { get; set; } = "";

    /// <summary>波次下已包含的出库订单物料规格集合（SkuId）</summary>
    public HashSet<long> SkuIds { get; set; } = new();
}

/// <summary>波次策略上下文（已查询好的候选出库单 + 分组容量参数 + 扩展参数）</summary>
public sealed class WmsWaveStrategyContext
{
    public long WarehouseId { get; set; }

    /// <summary>候选出库单（上层已过滤：已审核、未入波、同仓、未命中排除规则，且已加载明细/SKU）</summary>
    public List<WmsOutboundOrder> Candidates { get; set; } = new();

    /// <summary>单波最大订单数（&lt;=0 表示不限）</summary>
    public int MaxOrderCount { get; set; } = 50;

    /// <summary>单波最大数量（&lt;=0 表示不限）</summary>
    public decimal MaxQty { get; set; }

    /// <summary>规则扩展参数（排除项/订单结构模式等）</summary>
    public WmsWaveRuleParams RuleParams { get; set; } = new();

    /// <summary>SKU重合策略可用的现有未下发波次SKU索引；非该策略为空即可</summary>
    public List<WmsWaveSkuIndex> OpenWaveSkuIndexes { get; set; } = new();
}

/// <summary>波次分组结果（策略输出）</summary>
public sealed class WmsWaveGroup
{
    public string GroupKey { get; set; } = "";
    public List<long> OrderIds { get; set; } = new();
    public decimal TotalQty { get; set; }

    /// <summary>本组所属仓库（自动建波写快照用）</summary>
    public long WarehouseId { get; set; }

    /// <summary>命中策略码（自动建波写快照用）</summary>
    public string? StrategyCode { get; set; }

    /// <summary>目标现有波次Id：SKU重合策略命中现有波次时设置，0表示新建波次</summary>
    public long TargetWaveId { get; set; }
}

/// <summary>波次策略契约：只分组，不查库/不落库</summary>
public interface IWmsWaveStrategy
{
    string Rule { get; }
    List<WmsWaveGroup> Group(WmsWaveStrategyContext context);
}

/// <summary>
/// 波次策略基类：统一空候选、稳定排序和容量切分；具体策略只给分组键与组内顺序。
/// ① 空候选返回空 → ② 具体策略分组 → ③ 基类按订单数/数量切分。
/// </summary>
public abstract class WmsWaveStrategyBase : IWmsWaveStrategy
{
    public abstract string Rule { get; }

    public List<WmsWaveGroup> Group(WmsWaveStrategyContext context)
    {
        if (context?.Candidates == null || context.Candidates.Count == 0) return new();
        return BuildGroups(context)
            .Where(g => g.OrderIds.Count > 0)
            .SelectMany(g => SplitByCapacity(g, context))
            .ToList();
    }

    protected abstract IEnumerable<WmsWaveGroup> BuildGroups(WmsWaveStrategyContext context);

    private static IEnumerable<WmsWaveGroup> SplitByCapacity(WmsWaveGroup group, WmsWaveStrategyContext context)
    {
        var orders = group.OrderIds;
        if (context.MaxOrderCount <= 0 && context.MaxQty <= 0)
        {
            group.TotalQty = SumQty(group, context);
            yield return group;
            yield break;
        }

        var batch = new List<long>();
        var batchQty = 0m;
        var index = 0;
        foreach (var orderId in orders)
        {
            var qty = GetQty(orderId, context);
            var exceedCount = context.MaxOrderCount > 0 && batch.Count >= context.MaxOrderCount;
            var exceedQty = context.MaxQty > 0 && batch.Count > 0 && batchQty + qty > context.MaxQty;
            if (exceedCount || exceedQty)
            {
                yield return Fragment(group, batch, batchQty, ref index);
                batch = new List<long>();
                batchQty = 0m;
            }

            batch.Add(orderId);
            batchQty += qty;
        }

        if (batch.Count > 0) yield return Fragment(group, batch, batchQty, ref index);
    }

    private static WmsWaveGroup Fragment(WmsWaveGroup source, List<long> ids, decimal qty, ref int index)
        => new()
        {
            GroupKey = ids.Count == source.OrderIds.Count ? source.GroupKey : $"{source.GroupKey}#{++index}",
            OrderIds = ids,
            TotalQty = qty,
            WarehouseId = source.WarehouseId,
            StrategyCode = source.StrategyCode,
            TargetWaveId = source.TargetWaveId
        };

    private static decimal SumQty(WmsWaveGroup group, WmsWaveStrategyContext context)
        => group.OrderIds.Sum(id => GetQty(id, context));

    private static decimal GetQty(long orderId, WmsWaveStrategyContext context)
        => context.Candidates.First(o => o.Id == orderId).Details.Sum(d => d.ExpectQty);
}
