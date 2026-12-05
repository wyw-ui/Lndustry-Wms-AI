namespace Wms.Application;

/// <summary>
/// 【策略解析 · 公共组件】只负责「按仓库 + 类型 + 编码找出该用哪条策略」，
/// 不含任何入库/出库排序规则。入库、出库两个执行器都注入本类，避免各自复制一套解析口径。
/// 【性能】一次查出「本仓 + 全局模板」的启用策略后在内存里按优先级挑选，替代原先最多 4 条 FirstAsync。
/// </summary>
public class WmsStrategyResolver : ITransient
{
    private readonly SqlSugarRepository<WmsStrategy> _strategyRep;

    public WmsStrategyResolver(SqlSugarRepository<WmsStrategy> strategyRep) => _strategyRep = strategyRep;

    /// <summary>
    /// 按策略类型/编码解析启用中的策略（仓库优先，仓库没有则回退全局模板 warehouse_id=0）：
    ///   ① 校验入参；② 一次查出仓库 + 模板的启用策略；
    ///   ③ 编码精确匹配（先仓库后模板）；④ 回退该类型 Priority 最小（仍先仓库后模板）；⑤ 都没有返回 null。
    /// </summary>
    /// <param name="warehouseId">策略按仓库隔离（0 表示只查全局模板）</param>
    /// <param name="strategyType">策略类型：1 出库 / 2 入库</param>
    /// <param name="strategyCode">可选：策略编码精确匹配（如 PUTAWAY_EMPTY），留空只按类型</param>
    public async Task<WmsStrategy?> ResolveAsync(
        long warehouseId, WmsStrategyTypeEnum strategyType, string? strategyCode = null)
    {
        // ① 入参校验
        ValidateResolveInput(warehouseId, strategyType);

        // ② 一次查出「本仓库 + 全局模板」的启用策略（仓库Id=0 时两者等价，条件自然收敛）
        var candidates = await QueryStrategy(warehouseId, strategyType).ToListAsync();

        // ③ 编码精确匹配优先（先仓库后模板，避免模板同名编码遮住仓库自定义策略）
        if (!string.IsNullOrWhiteSpace(strategyCode))
        {
            var hit = PickByScope(candidates, warehouseId, strategyCode);
            if (hit != null) return hit;
        }

        // ④ 回退：该类型下 Priority 最小的启用策略（仍先仓库后模板）
        return PickByScope(candidates, warehouseId, code: null);
    }

    /// <summary>① 解析入参校验：仓库Id 非负、策略类型必须是已定义的枚举值</summary>
    private static void ValidateResolveInput(long warehouseId, WmsStrategyTypeEnum strategyType)
    {
        if (warehouseId < 0) throw Oops.Oh("仓库Id不能为负数");
        if (!Enum.IsDefined(strategyType)) throw Oops.Oh($"不支持的策略类型（{(int)strategyType}）");
    }

    /// <summary>策略基础口径：「本仓库 + 全局模板」+ 未删除 + 启用 + 类型命中</summary>
    private ISugarQueryable<WmsStrategy> QueryStrategy(long warehouseId, WmsStrategyTypeEnum strategyType)
        => _strategyRep.AsQueryable().Where(s => (s.WarehouseId == warehouseId || s.WarehouseId == 0)
            && !s.IsDelete
            && s.Status == WmsStrategyStatusEnum.Enable
            && s.StrategyType == strategyType);

    /// <summary>② 按「先仓库后模板」的固定顺序挑一条：code 为空表示只按 Priority 最小；同优先级按 Id 兜底保证可复现</summary>
    private static WmsStrategy? PickByScope(List<WmsStrategy> candidates, long warehouseId, string? code)
    {
        foreach (var scope in warehouseId == 0 ? new[] { 0L } : new[] { warehouseId, 0L })
        {
            var hit = candidates
                .Where(s => s.WarehouseId == scope && (code == null || s.StrategyCode == code))
                .OrderBy(s => s.Priority)
                .ThenBy(s => s.Id)
                .FirstOrDefault();
            if (hit != null) return hit;
        }
        return null;
    }
}

/// <summary>
/// 【结果包装 · 公共组件】把「命中策略 + 候选集合」装成统一结果体；
/// 未命中策略时回落该类型默认规则标识。入库、出库执行器共用，保证弹框展示口径一致。
/// </summary>
public static class WmsAllocationResultFactory
{
    public static WmsAllocationResult<T> Wrap<T>(
        WmsStrategy? strategy, List<T> items, WmsStrategyTypeEnum strategyType) => new()
    {
        StrategyId = strategy?.Id ?? 0,
        StrategyCode = strategy?.StrategyCode ?? "",
        StrategyName = strategy?.StrategyName ?? "",
        AllocationRule = strategy?.AllocationRule ?? WmsAllocationRule.DefaultOf(strategyType),
        Items = items
    };
}
