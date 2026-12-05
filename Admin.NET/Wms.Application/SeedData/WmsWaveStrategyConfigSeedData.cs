namespace Wms.Application;

// ============================================================================
// 出库波次策略配置种子（wms_wave_strategy_config）
//
// 【默认口径】warehouse_id=0 全局模板，仓库级同规则码配置优先；
//   Priority 越小越优先（具体模板在前、兜底模板在后）。
// 【启动行为】[IgnoreUpdateSeed] 只增不改，页面调整过的同 Id 行不回刷。
// 【Id 段】130000000089x
// ============================================================================

/// <summary>出库波次策略配置种子（2 条全局模板）</summary>
//[IgnoreUpdateSeed]
public class WmsWaveStrategyConfigSeedData : ISqlSugarEntitySeedData<WmsWaveStrategyConfig>
{
    private static readonly DateTime SeedTime = DateTime.Parse("2026-11-24 00:00:00");

    public IEnumerable<WmsWaveStrategyConfig> HasData()
    {
        // ① 兜底模板：条件最宽松、Priority 最大
        yield return Seed(1300000000891, WmsWaveRule.Fifo, "出库波次-先进先出（兜底模板）", 100, 50, 0m, DefaultParams,
            "① 分组：已审核未入波出库单按计划出库时间升序，先到先成波；② 容量：单波最多50单、数量不限；③ 成波后按人工同口径推荐库位、创建出库设备任务。");

        // ② 具体模板：同客户聚合，Priority 更小优先命中
        yield return Seed(1300000000892, WmsWaveRule.Customer, "出库波次-客户聚合模板", 50, 50, 0m, DefaultParams,
            "① 分组：同客户（收货方）出库单优先成同一波，组内按计划出库时间升序；② 容量：单波最多50单；③ 成波后按人工同口径推荐库位、创建出库设备任务。");

        // ③ 订单结构分层：默认停用，页面启用并调整优先级后才生效
        yield return Seed(1300000000893, WmsWaveRule.OrderStructure, "出库波次-订单结构分层模板", 200, 50, 0m, DefaultParams,
            "① 过滤：命中排除SKU/排除分类的订单整单不进自动波次；② 分组：单品单件/单品多件/多品分别成波；③ 默认停用，启用后请按仓库调整优先级。");

        // ④ SKU重合聚合：默认停用；相同SkuId（物料规格）的订单加入同一波次
        yield return Seed(1300000000894, WmsWaveRule.SkuOverlap, "出库波次-SKU重合聚合模板", 210, 50, 0m, DefaultParams,
            "① 过滤：命中排除SKU/排除分类的订单整单不进自动波次；② 分组：订单间有相同SkuId即聚合同波，优先追加已有同SKU自动波次；③ 默认停用。");
    }

    private const string DefaultParams = "{\"excludeSkuIds\":[],\"excludeCategoryIds\":[],\"structureMode\":\"ALL\"}";

    private static WmsWaveStrategyConfig Seed(long id, string code, string name, int priority,
        int maxOrderCount, decimal maxQty, string ruleParamsJson, string remark) => new()
    {
        Id = id,
        WarehouseId = 0,
        StrategyCode = code,
        StrategyName = name,
        Priority = priority,
        MaxOrderCount = maxOrderCount,
        MaxQty = maxQty,
        RuleParamsJson = ruleParamsJson,
        Status = WmsStrategyStatusEnum.Enable,
            // == WmsWaveRule.OrderStructure || code == WmsWaveRule.SkuOverlap
           // ? WmsStrategyStatusEnum.Disable
           // : WmsStrategyStatusEnum.Enable,
        SortOrder = priority,
        Remark = remark,
        IsDelete = false,
        CreateTime = SeedTime,
        UpdateTime = SeedTime
    };
}
