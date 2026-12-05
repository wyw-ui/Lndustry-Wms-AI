namespace Wms.Application;

// ============================================================================
// 【出库货源查询 · 独立服务】与入库查询服务（WmsPutawayLocationQueryService）对称分开：
//   入库查询 = 哪些「库位」可放货；出库查询 = 哪些「托盘装载行」可拣货。
//   本服务只回答「哪些装载行有资格参与出库」，不含任何排序规则、不感知前端 Vo。
//
// 【职责边界】出库候选装载行的可用性过滤集中在此处：
//   ① 有库位 / 未清空 / 未锁定 / 可用量 > 0（SQL 条件下推）；
//   ② 容器属本仓 + 库位状态可用（导航属性下推不到 SQL，内存统一收口）；
//   ③ 排除会占用/冻结本库位货源的有效预占（Outbound 出库源位 / Move 移库 / Count 盘点冻结），
//      Inbound 目标位预占不影响本库位已有货出库。
// 【复用】原散落在 WmsWaveService 的 LoadPickableContentsAsync / LoadAllocatableContentsAsync 两处同源查询
//   收敛为 LoadPickableAsync 一个口径；手动货源提交按 Id 回查单独走 LoadByIdsAsync（强校验用，不做可用过滤）。
// ============================================================================

/// <summary>
/// 【出库货源查询服务】方法按执行顺序编号：
///   LoadPickableAsync ① 入参校验 ② 可用量条件下推 SQL ③ 导航属性内存收口 ④ 排除有效预占库位；
///   LoadByIdsAsync    ① 入参校验 ② 按 Id 批量回查实物。
/// </summary>
public class WmsOutboundSourceQueryService : ITransient
{
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    private readonly WmsLocationReservationService _reservation;

    public WmsOutboundSourceQueryService(SqlSugarRepository<WmsContainerContent> contentRep,
        WmsLocationReservationService reservation)
    {
        _contentRep = contentRep;
        _reservation = reservation;
    }

    /// <summary>
    /// 【可拣装载行查询】按仓库 + 物料规格查询可出库的托盘装载行，与出库分配 / 手动选货源共用同一口径：
    ///   ① 入参校验 →
    ///   ② 静态条件下推 SQL（指定规格 / 在库位 / 未清空 / 未锁定 / 可用量 > 0，导航一次带出）→
    ///   ③ 内存收口（容器属本仓 + 库位可用）—— 导航属性下推不到 SQL，统一在此处理 →
    ///   ④ 排除被未完成设备任务预占的库位（有效预占库位上的装载行不可参与出库匹配）。
    /// </summary>
    /// <param name="warehouseId">出库仓库Id（按容器归属隔离）</param>
    /// <param name="skuIds">待出库物料规格集合（单规格分配传 1 个，手动选货源传全部）</param>
    public async Task<List<WmsContainerContent>> LoadPickableAsync(long warehouseId, List<long> skuIds)
    {
        // ① 入参校验
        if (skuIds == null || skuIds.Count == 0) return new List<WmsContainerContent>();

        // ② 静态条件下推 SQL（规格 / 在库位 / 未清空 / 未锁定 / 可用量 > 0）
        var rows = await _contentRep.AsQueryable()
            .Includes(c => c.Container).Includes(c => c.Location)
            .Includes(c => c.Sku).Includes(c => c.Batch)
            .Where(c => skuIds.Contains(c.SkuId)
                     && c.LocationId != null
                     && c.Status != WmsContainerContentStatusEnum.Cleared
                     && c.Status != WmsContainerContentStatusEnum.Locked
                     && c.Quantity - c.LockedQuantity > 0)
            .ToListAsync();

        // ③ 内存收口：容器必须属于本仓库；库位必须存在且「可用」——锁定/禁用库位不参与拣选
        var rowsInWarehouse = rows.Where(c => c.Container?.WarehouseId == warehouseId
                                           && c.Location != null
                                           && c.Location.Status == WmsLocationStatus.Available).ToList();
        if (rowsInWarehouse.Count == 0) return rowsInWarehouse;

        // ④ 排除被未完成设备任务预占的库位：只认会拿走/冻结本库位货源的占用类型
        // （出库源位 / 移库源或目标位 / 盘点冻结），入库目标位预占不影响本库位已有货出库
        var reservedIds = await _reservation.GetActiveLocationIdsAsync(warehouseId,
            WmsLocationReserveType.Outbound, WmsLocationReserveType.Move, WmsLocationReserveType.Count);
        if (reservedIds.Count == 0) return rowsInWarehouse;
        return rowsInWarehouse.Where(c => !reservedIds.Contains(c.LocationId ?? 0)).ToList();
    }

    /// <summary>
    /// 【按 Id 回查实物】手动货源提交时按操作员勾选的装载行 Id 批量回查（仓库 / 规格 / 库位 / 可用量以后端为准）：
    ///   ① 入参校验（空集合直接返回）→ ② 按 Id 批量回查（带导航，强校验在调用方 ValidateManualSources）。
    /// 与 LoadPickableAsync 的区别：本方法不做可用量过滤——失效行要回传给调用方明确报错，而非静默丢弃。
    /// </summary>
    public async Task<List<WmsContainerContent>> LoadByIdsAsync(List<long> contentIds)
    {
        // ① 入参校验
        if (contentIds == null || contentIds.Count == 0) return new List<WmsContainerContent>();

        // ② 按 Id 批量回查实物
        return await _contentRep.AsQueryable()
            .Includes(c => c.Container).Includes(c => c.Location).Includes(c => c.Batch)
            .Where(c => contentIds.Contains(c.Id)).ToListAsync();
    }
}
