namespace Wms.Application;

/// <summary>
/// 【入库策略 · 独立执行器】查询与算法分离后的纯推荐编排者，本身不写排序规则、不查库（规则全在 Strategy/Inbound/）：
///   ① 组装上下文：用 WmsPutawayLocationQueryService 查好的「可选库位 + 三类快照」构建统一上下文（纯内存）；
///   ② 执行策略排序：按统一上下文的 Rule 从注册表取实现，只对可选库位排序，不做任何筛选；
///   ③ 规格物料数量匹配：ForItem 派生本行规格/数量/单件重量，取前 N 返回有序结果；
///   ④ 处理给前端推荐：结果由 WmsAllocationResultFactory 包装，Vo 由 WmsPutawayRecommendBuilder 统一构建。
/// 与出库执行器（WmsOutboundStrategyExecutor）文件、类、上下文完全隔离，避免两类规则混淆。
/// 【职责边界】库位查询与可用性过滤已移出到 WmsPutawayLocationQueryService；策略层只读「查好的可选库位」决定先后。
/// 【性能】上下文一次组装、逐明细行复用；查询 SQL 全在查询服务，与明细行数无关，零 N+1。
/// </summary>
public class WmsInboundStrategyExecutor : ITransient
{
    private readonly SqlSugarRepository<WmsItemSku> _skuRep;

    public WmsInboundStrategyExecutor(SqlSugarRepository<WmsItemSku> skuRep)
    {
        _skuRep = skuRep;
    }

    #region ① 组装上下文（纯内存，查询已在 WmsPutawayLocationQueryService 完成）

    /// <summary>
    /// 【① 组装上下文】① 入参校验 → ② 用查询结果填充统一上下文（池 / 快照 / 策略一次给到策略层）
    /// → ③ 构建托盘快照（WmsLocationSlotBuilder，纯内存）。
    /// 本方法不查库、不筛选：可用库位与快照由查询服务产出，排序由 RecommendLocationsAsync 负责。
    /// </summary>
    /// <param name="result">查询服务产出的候选库位与快照（一次查询、逐明细行复用）</param>
    public WmsInboundStrategyContext BuildContext(WmsPutawayLocationQueryResult result)
    {
        // ① 入参校验
        if (result == null) throw Oops.Oh("入库候选库位查询结果不能为空");

        // ② 组装统一上下文：候选池、承载快照、托盘快照一次性给到策略
        var context = new WmsInboundStrategyContext
        {
            WarehouseId = result.WarehouseId,
            StrategyType = WmsStrategyTypeEnum.Inbound,
            Strategy = result.Strategy,
            LocationPool = result.Pool,
            LocationSkuQtys = result.LocationSkuQtys,
            LocationCapacities = result.Capacity
        };
        foreach (var (skuId, sku) in result.SkuArchive) context.SkuCache[skuId] = sku;

        // ③ 构建托盘快照（纯内存 O(库位数)）
        return context with { Slots = WmsLocationSlotBuilder.Build(context) };
    }

    #endregion ① 组装上下文

    #region ②③ 对外推荐入口（薄封装）

    /// <summary>
    /// 【逐行推荐 · 上下文重载】① 入参校验 → ② 策略排序 + 规格数量匹配 + 取前 N
    /// → ③ 包装统一结果。不解析策略、不查库位池，循环内调用零 N+1。
    /// </summary>
    public async Task<WmsAllocationResult<WmsLocation>> RecommendLocationsAsync(
        WmsInboundStrategyContext context, int topN = 3, long? skuId = null, decimal? qty = null)
    {
        // ① 入参校验
        if (context == null) throw Oops.Oh("入库策略上下文不能为空");
        ValidateRecommendInput(context.WarehouseId, topN, skuId ?? 0, qty ?? 0);

        // ② 排序 + 匹配 + 取前 N
        var items = await RecommendFromContextAsync(context, topN, skuId ?? 0, qty ?? 0);

        // ③ 包装结果（命中策略信息随候选一起返回，供前端展示「当前策略」）
        return WmsAllocationResultFactory.Wrap(context.Strategy, items, context.StrategyType);
    }

    /// <summary>① 推荐入参校验：仓库Id 非负、候选条数为正、物料Id 与数量非负</summary>
    private static void ValidateRecommendInput(long warehouseId, int topN, long skuId, decimal qty)
    {
        if (warehouseId < 0) throw Oops.Oh("仓库Id不能为负数");
        if (topN <= 0) throw Oops.Oh("推荐库位条数必须大于 0");
        if (skuId < 0) throw Oops.Oh("物料Id不能为负数");
        if (qty < 0) throw Oops.Oh("上架数量不能为负数");
    }

    #endregion ②③ 对外推荐入口

    #region ②③ 策略排序与规格数量匹配

    /// <summary>
    /// 逐行推荐核心：① 取物料档案 → ② 按本行规格/数量派生上下文（ForItem）
    /// → ③ 执行策略排序（只对可选库位排先后，不做任何筛选）→ ④ 取前 topN 返回有序结果。
    /// 全程不查库位池、不解析策略；有序结果交给 ④ 步 WmsPutawayRecommendBuilder 处理给前端。
    /// </summary>
    private async Task<List<WmsLocation>> RecommendFromContextAsync(
        WmsInboundStrategyContext context, int topN, long skuId, decimal qty)
    {
        // ① 取物料档案（上下文内缓存；在库物料已批量预取，新物料最多补查 1 次）
        var sku = skuId > 0 ? await GetSkuCachedAsync(context, skuId) : null;

        // ② 规格物料数量匹配：派生本行 SkuId/Qty/Sku/单件重量与逐行占用（纯内存）
        var itemContext = context.ForItem(skuId, qty, sku);

        // ③ 执行策略排序：按 Rule 从注册表取实现，对可选库位给出规则序 + 基础序
        var ranked = SortByStrategy(itemContext);

        // ④ 取前 topN，返回有序库位
        return ranked.Take(Math.Max(1, topN)).ToList();
    }

    /// <summary>③ 按规则码取策略实现；入参校验由策略基类统一执行，策略不查库，返回前端可直接推荐的有序库位</summary>
    private static List<WmsLocation> SortByStrategy(WmsInboundStrategyContext itemContext)
        => WmsAllocationStrategyRegistry.GetInbound(itemContext.Rule).Sort(itemContext);

    /// <summary>① 取物料档案：按 skuId 在上下文内缓存，查不到也缓存 null，避免不存在物料反复穿透查库</summary>
    private async Task<WmsItemSku?> GetSkuCachedAsync(WmsInboundStrategyContext context, long skuId)
    {
        if (context.SkuCache.TryGetValue(skuId, out var cached)) return cached;
        var sku = await _skuRep.GetByIdAsync(skuId);
        context.SkuCache[skuId] = sku;
        return sku;
    }

    #endregion ②③ 策略排序与规格数量匹配
}
