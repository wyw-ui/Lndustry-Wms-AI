namespace Wms.Application;

// ============================================================================
// 【入库候选库位查询 · 独立服务】把「加载匹配的库位查询」从策略分配代码中移出：
//   ① 静态条件下推 SQL（本仓库 / 状态可用 / 非缓存 / 策略允许类型）；
//   ② 策略库区黑名单收窄；
//   ③ 排除被未完成设备任务预占的库位（wms_location_reservation 有效预占）；
//   ④ 整池承载 / 占用 / 物料档案快照一次批量取回，并按「已满」排除；
//   ⑤ 可选：只保留无托盘库位（开关关闭时不过滤）；
//   ⑥ 产出纯数据结果 WmsPutawayLocationQueryResult，由调用方传入策略执行器组装上下文。
//
// 【职责边界】只回答「哪些库位有资格参与上架」，不含任何排序规则、不感知策略分发；
//   可用性过滤集中在此处一次完成，与推荐 / 分布阶段共用同一份快照口径（见 WmsLocationCapacity）。
// 【性能】查询条件 + 快照固定 5 条批量 SQL，与明细行数无关；一次查询、逐明细行复用。
// ============================================================================

/// <summary>
/// 【入库候选库位查询结果】查询阶段产出的纯数据快照，作为「查询」与「推荐算法」的解耦契约：
///   ① WarehouseId / Strategy 本次查询的仓库与命中策略（组装上下文 / 规则分发 / 结果展示同源）；
///   ② Pool 可选库位池（已排除非本仓 / 状态不可用 / 缓存位 / 策略禁止库区 / 有效预占 / 已满；开关打开时只含无托盘库位）；
///   ③ Capacity 承载快照（分配阶段按可放件数切分、手动校验复核，与查询阶段同源）；
///   ④ LocationSkuQtys 库位占用快照（合并 / 属性匹配策略判断同品同规格）；
///   ⑤ SkuArchive 物料档案（规格 / 重量，避免逐明细行穿透查库）。
/// 策略执行器只读本结果组装上下文，不再查库、不再筛选。
/// </summary>
public sealed record WmsPutawayLocationQueryResult(
    long WarehouseId,
    WmsStrategy? Strategy,
    List<WmsLocation> Pool,
    IReadOnlyDictionary<long, WmsLocationCapacity> Capacity,
    IReadOnlyDictionary<long, Dictionary<long, decimal>> LocationSkuQtys,
    Dictionary<long, WmsItemSku> SkuArchive);

/// <summary>
/// 【入库候选库位查询服务】统一查询 + 过滤入口。方法按执行顺序编号：
///   QueryAsync ① 解析类型 ② 查候选池 ③ 库区黑名单 ④ 排除预占 ⑤ 快照 + 排除已满 ⑥ 可选仅无托盘 ⑦ 组装结果。
/// </summary>
public class WmsPutawayLocationQueryService : ITransient
{
    private readonly WmsLocationCapacityLoader _capacityLoader;
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    private readonly WmsLocationReservationService _reservation;

    public WmsPutawayLocationQueryService(
        WmsLocationCapacityLoader capacityLoader,
        SqlSugarRepository<WmsLocation> locationRep,
        WmsLocationReservationService reservation)
    {
        _capacityLoader = capacityLoader;
        _locationRep = locationRep;
        _reservation = reservation;
    }

    /// <summary>
    /// 【查询入口】查询符合条件的入库候选库位 + 快照：
    ///   ① 解析候选库位类型（策略配置优先，未配置取可上架类型最小集）→
    ///   ② 静态条件下推 SQL →
    ///   ③ 库区黑名单收窄 →
    ///   ④ 排除被未完成设备任务预占的库位（有效预占）→
    ///   ⑤ 整池快照一次构建并按「已满」排除 →
    ///   ⑥ 开关打开时只保留无托盘库位 →
    ///   ⑦ 组装查询结果（纯数据，不含排序逻辑）。
    /// </summary>
    /// <param name="warehouseId">仓库Id（候选池按仓库隔离）</param>
    /// <param name="strategy">命中的入库策略（null = 默认口径，仅取类型 / 库区偏好）</param>
    /// <param name="onlyNoPallet">只取无托盘库位（无容器占用的真空位）；默认 false，保持原候选池口径</param>
    public async Task<WmsPutawayLocationQueryResult> QueryAsync(
        long warehouseId, WmsStrategy? strategy, bool onlyNoPallet = false)
    {
        // ① 解析候选库位类型
        var types = WmsStrategyLocationFilter.ResolveLocationTypes(strategy?.LocationTypeLimit);

        // ② 静态条件下推 SQL
        var pool = await LoadCandidatesAsync(warehouseId, types);

        // ③ 库区黑名单收窄
        pool = FilterByStrategy(pool, strategy);

        // ④ 排除被未完成设备任务预占的库位（wms_location_reservation 有效预占，一次批量查询）
        pool = await ExceptReservedAsync(pool, warehouseId);

        // ⑤ 整池快照 + 排除已满（「满位」唯一口径 = WmsLocationCapacity.IsFull）
        var snapshot = await _capacityLoader.LoadSnapshotAsync(pool);
        pool = ExceptFull(pool, snapshot.Capacities);

        // ⑥ 可选：只保留无托盘库位（开关关闭时原样返回）
        if (onlyNoPallet)
            pool = pool.Where(l => !snapshot.Capacities.TryGetValue(l.Id, out var capacity) || !capacity.HasPallet).ToList();

        // ⑦ 组装查询结果
        return new WmsPutawayLocationQueryResult(
            warehouseId, strategy, pool, snapshot.Capacities, snapshot.LocationSkuQtys, snapshot.SkuArchive);
    }

    /// <summary>
    /// ② 静态条件下推 SQL：本仓库 + 状态 AVAILABLE + 非 CACHE 缓存位 + 策略允许的库位类型。
    /// 禁用 / 锁定 / 缓存库位不进候选池，调用方拿到的即「可选库位」全集。
    /// </summary>
    private async Task<List<WmsLocation>> LoadCandidatesAsync(long warehouseId, List<string> locationTypes)
    {
        var query = _locationRep.AsQueryable()
            .Where(u => u.WarehouseId == warehouseId
                        && u.Status == WmsLocationStatus.Available
                        && u.LocationType != WmsLocationType.Cache);
        if (locationTypes.Count > 0)
            query = query.Where(u => locationTypes.Contains(u.LocationType));
        return await query.ToListAsync();
    }

    /// <summary>
    /// ③ 库区黑名单收窄：库位类型已在候选池阶段过滤；JSON 解析失败按「不过滤」降级，避免配置写坏卡死业务。
    /// </summary>
    private static List<WmsLocation> FilterByStrategy(List<WmsLocation> list, WmsStrategy? strategy)
    {
        var forbid = WmsStrategyLocationFilter.ParseForbidZoneIds(strategy?.ForbidZoneIds);
        if (forbid != null && forbid.Count > 0)
            list = list.Where(l => l.ZoneId == null || !forbid.Contains(l.ZoneId.Value)).ToList();
        return list;
    }

    /// <summary>
    /// ④ 排除被未完成设备任务预占的库位：一次批量取本仓有效预占 Id（Reserved 且未过期），空池/无预占原样返回。
    /// 仅按入库方向相关的占用类型过滤（Inbound 入库目标位 / Move 移库 / Count 盘点冻结），
    /// 避免出库源位预占误伤入库匹配；出库预占的是待搬走的货，搬完即空，不影响作为上架目标。
    /// 预占由 wms_location_reservation 维护：任务完成/作废/删除即删预占，超时置 Expired。
    /// </summary>
    private async Task<List<WmsLocation>> ExceptReservedAsync(List<WmsLocation> pool, long warehouseId)
    {
        if (pool.Count == 0) return pool;
        // 只认会占用/冻结本库位空间的预占类型（入库目标位 / 移库源或目标位 / 盘点冻结），
        // 出库源位预占不影响本库位作为上架目标（该位货正被搬走，搬完即空）
        var reservedIds = await _reservation.GetActiveLocationIdsAsync(warehouseId,
            WmsLocationReserveType.Inbound, WmsLocationReserveType.Move, WmsLocationReserveType.Count);
        if (reservedIds.Count == 0) return pool;
        return pool.Where(l => !reservedIds.Contains(l.Id)).ToList();
    }

    /// <summary>
    /// ⑤ 查询阶段排除已满库位：① 空池直接返回 → ② 逐位按 IsFull 过滤 → ③ 返回新池，不修改原池。
    /// 【口径唯一】「满位」只在 WmsLocationCapacity.IsFull 定义，查询阶段据此收窄候选池，
    /// 分配阶段手动选位仍以同一 IsFull 口径复核，两处共用同一实现、不各写一套判定。
    /// </summary>
    private static List<WmsLocation> ExceptFull(
        List<WmsLocation> pool, IReadOnlyDictionary<long, WmsLocationCapacity> capacities)
    {
        // ① 入参校验
        if (pool == null) throw Oops.Oh("候选库位池不能为空");
        if (capacities == null) throw Oops.Oh("库位承载快照不能为空");
        if (pool.Count == 0) return new List<WmsLocation>();

        // ②③ 逐位过滤并返回新池
        return pool.Where(l => !capacities.TryGetValue(l.Id, out var capacity) || !capacity.IsFull).ToList();
    }
}
