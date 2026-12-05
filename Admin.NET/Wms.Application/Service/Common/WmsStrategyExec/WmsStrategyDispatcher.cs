namespace Wms.Application;

/// <summary>
/// 【出入库分配 · 统一门面】对外只暴露「策略解析 / 查询候选库位 / 组装上下文 / 入库推荐 / 出库排序」入口，
/// 本类不含任何查询条件或排序算法，只做转发与两步编排，避免调用方散落注入多个组件。
///
/// 【实现分层 · 入库与出库物理隔离，避免规则串用】
///   WmsStrategyResolver              —— 公共：按「仓库 + 类型 + 编码」解析策略；
///   WmsPutawayLocationQueryService   —— 入库查询：按策略查询「可选库位池 + 承载/占用/物料快照」，可用性过滤只在此处；
///   WmsOutboundSourceQueryService    —— 出库查询：查询「可拣托盘装载行」，可用性过滤只在此处（与入库查询物理分开）；
///   WmsInboundStrategyExecutor       —— 入库算法：用查询结果组装上下文 + 库位排序（不查库）；
///   WmsOutboundStrategyExecutor      —— 出库算法：托盘装载行排序、最少创建出库任务。
/// 五个组件各自独立文件，出入库查询/算法各自分开，互不感知对方概念；新增规则只加对应目录的策略类。
///
/// 【查询与算法分离】
///   入库两步：① QueryPutawayLocationsAsync 查询符合条件的库位 → ② BuildInboundContext 组装上下文 → 逐行 RecommendLocationsAsync 排序。
///   出库两步：① QueryPickableSourcesAsync 查询可拣装载行 → ② SortPickSources 排序切分。
///   旧 LoadRecommendContextAsync 保留为兼容入口，新调用方请用两步入口。
/// 【策略下拉】HTTP 下拉由 WmsStrategyService.Options 提供，本门面不再转发同一查询。
/// 【扩展方式】规则码 → 排序实现由 WmsAllocationStrategyRegistry 反射注册，新增算法只加一个策略类。
/// </summary>
public class WmsStrategyDispatcher : ITransient
{
    private readonly WmsStrategyResolver _resolver;
    private readonly WmsPutawayLocationQueryService _locationQuery;
    private readonly WmsOutboundSourceQueryService _sourceQuery;
    private readonly WmsInboundStrategyExecutor _inbound;
    private readonly WmsOutboundStrategyExecutor _outbound;
    private readonly WmsLocationReservationService _reservation;

    public WmsStrategyDispatcher(
        WmsStrategyResolver resolver,
        WmsPutawayLocationQueryService locationQuery,
        WmsOutboundSourceQueryService sourceQuery,
        WmsInboundStrategyExecutor inbound,
        WmsOutboundStrategyExecutor outbound,
        WmsLocationReservationService reservation)
    {
        _resolver = resolver;
        _locationQuery = locationQuery;
        _sourceQuery = sourceQuery;
        _inbound = inbound;
        _outbound = outbound;
        _reservation = reservation;
    }

    #region 公共：策略解析

    /// <summary>
    /// 【公共 · 有效预占库位】取仓库内被未完成设备任务预占的库位 Id 集合（Reserved 且未过期），
    /// 可按 reserveTypes 收窄类型。供手动选位/手动货源与主查询服务共用同一排除口径，避免手动入口绕过护栏。
    /// 调用方按业务方向传入类型：出库传 Outbound/Move/Count，入库传 Inbound/Move/Count。
    /// </summary>
    public Task<HashSet<long>> GetActiveReservedLocationIdsAsync(long warehouseId, params string[] reserveTypes)
        => _reservation.GetActiveLocationIdsAsync(warehouseId, reserveTypes);

    /// <summary>解析启用中的策略：编码精确优先 → 仓库/模板 Priority 最小 → null（走默认规则）</summary>
    public Task<WmsStrategy?> ResolveAsync(
        long warehouseId, WmsStrategyTypeEnum strategyType, string? strategyCode = null)
        => _resolver.ResolveAsync(warehouseId, strategyType, strategyCode);

    #endregion 公共：策略解析

    #region 入库：查询候选库位 → 组装上下文 → 推荐

    /// <summary>
    /// 【① 查询符合条件的库位】① 入参校验 → ② 解析入库策略 → ③ 查询可选库位池 + 三类快照 → ④ 返回查询结果。
    /// 查询条件（状态 / 缓存位 / 类型 / 库区黑名单 / 预占 / 已满 / 仅无托盘）全部收敛在 WmsPutawayLocationQueryService。
    /// 逐明细行场景请在进入循环【前】调用一次，循环内复用同一份结果。
    /// </summary>
    public async Task<WmsPutawayLocationQueryResult> QueryPutawayLocationsAsync(
        long warehouseId, string? strategyCode = null, bool onlyNoPallet = false)
    {
        // ① 入参校验（入库只支持策略类型 2）
        if (warehouseId < 0) throw Oops.Oh("仓库Id不能为负数");

        // ② 解析入库策略（编码精确优先 → 仓库/模板 Priority 最小 → null 走默认规则）
        var strategy = await _resolver.ResolveAsync(warehouseId, WmsStrategyTypeEnum.Inbound, strategyCode);

        // ③ 查询可选库位池 + 承载 / 占用 / 物料档案快照（过滤口径全在查询服务）
        return await _locationQuery.QueryAsync(warehouseId, strategy, onlyNoPallet);
    }

    /// <summary>
    /// 【② 组装上下文】用查询结果组装统一入库上下文（纯内存、不查库）：
    /// 调用方把 QueryPutawayLocationsAsync 的结果传入，得到可供逐行排序的上下文。
    /// </summary>
    public WmsInboundStrategyContext BuildInboundContext(WmsPutawayLocationQueryResult result)
        => _inbound.BuildContext(result);

    /// <summary>
    /// 【兼容入口】逐明细行推荐前调用一次，内部组合「查询候选库位 + 组装上下文」两步。
    /// 仅供未改造的旧调用方使用；新代码请用 QueryPutawayLocationsAsync + BuildInboundContext 显式两步。
    /// </summary>
    public async Task<WmsInboundStrategyContext> LoadRecommendContextAsync(long warehouseId, int type, string? strategyCode)
    {
        // ① 兼容校验：入库只接 type=2，避免出入库口径串用
        if (type != (int)WmsStrategyTypeEnum.Inbound)
            throw Oops.Oh("入库策略门面只支持策略类型 2（入库），出库请使用 SortPickSources");

        // ② 查询 + ③ 组装
        var result = await QueryPutawayLocationsAsync(warehouseId, strategyCode);
        return BuildInboundContext(result);
    }

    /// <summary>逐行推荐：复用上下文，只做排序 + 取前 N（不查库、不解析策略、不做筛选）</summary>
    public Task<WmsAllocationResult<WmsLocation>> RecommendLocationsAsync(
        WmsInboundStrategyContext context, int topN = 3, long? skuId = null, decimal? qty = null)
        => _inbound.RecommendLocationsAsync(context, topN, skuId, qty);

    #endregion 入库：查询候选库位 → 组装上下文 → 推荐

    #region 出库：查询可拣货源 → 装载行排序

    /// <summary>
    /// 【① 查询可拣装载行】按仓库 + 物料规格查询可出库的托盘装载行（与入库查询物理分开，各自独立服务）：
    /// 查询条件（在库位 / 未清空 / 未锁定 / 可用量 > 0 / 容器属本仓 / 库位可用）全部收敛在 WmsOutboundSourceQueryService。
    /// 单规格分配传 1 个 SkuId，手动选货源传全部规格；策略排序请接 SortPickSources。
    /// </summary>
    public Task<List<WmsContainerContent>> QueryPickableSourcesAsync(long warehouseId, List<long> skuIds)
        => _sourceQuery.LoadPickableAsync(warehouseId, skuIds);

    /// <summary>【手动货源 · 按 Id 回查实物】提交时以后端实物为准强校验，不做可用量过滤（失效行需回传报错）</summary>
    public Task<List<WmsContainerContent>> LoadSourceByIdsAsync(List<long> contentIds)
        => _sourceQuery.LoadByIdsAsync(contentIds);

    /// <summary>② 已解析策略的出库行排序（只决定先后，不增减行、不改数量）</summary>
    public List<WmsContainerContent> SortPickSources(
        List<WmsContainerContent> rows, WmsStrategy? strategy = null, decimal needQty = 0)
        => _outbound.SortPickSources(rows, strategy, needQty);

    #endregion 出库：查询可拣货源 → 装载行排序
}
