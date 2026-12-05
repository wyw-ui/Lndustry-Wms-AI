namespace Wms.Application;

/// <summary>
/// 库位预占用服务（内部表，无独立页面，主要供其他业务服务调用）
/// 用途：入库目标位 / 出库源位 / 移库 / 盘点冻结时登记一条预占，用于库位并发争用判定；
///       设备任务结束时（完成/删除/作废）删除预占，超时行由定时任务置「已过期」清理。
/// 【与 DDL 的对应】wms_location_reservation 无 is_delete 列，且审计列名为
///   created_by / created_time / updated_time（非框架默认列名），实体只继承 EntityBaseId，
///   不套用 WmsCrudService/WmsHardCrudService（两者都要求 EntityBase，CodeFirst 会补列），
///   因此本服务显式实现同一套增删改查接口，路由与基类保持一致。
/// 【唯一键】uk_loc_task(location_id, task_id)：同一任务同一库位只能有一条预占，Add 里显式校验兜底。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsLocationReservationService : IDynamicApiController, ITransient
{
    /// <summary>合法占用类型（与 DDL reserve_type 契约值一致）</summary>
    private static readonly HashSet<string> ReserveTypes = new(StringComparer.OrdinalIgnoreCase)
    {
        WmsLocationReserveType.Inbound,
        WmsLocationReserveType.Outbound,
        WmsLocationReserveType.Move,
        WmsLocationReserveType.Count,
    };

    private readonly SqlSugarRepository<WmsLocationReservation> _rep;

    public WmsLocationReservationService(SqlSugarRepository<WmsLocationReservation> rep) => _rep = rep;

    /// <summary>分页查询：固定按创建时间倒序，字段按名称映射到 Vo</summary>
    [DisplayName("分页查询")]
    public async Task<SqlSugarPagedList<WmsLocationReservationVo>> GetPage([FromQuery] WmsLocationReservationPageInput input)
    {
        return (await BuildQuery(input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsLocationReservation, WmsLocationReservationVo>();
    }

    /// <summary>详情</summary>
    [DisplayName("详情")]
    public async Task<WmsLocationReservationVo> GetDetail([FromQuery] long id)
    {
        var entity = await _rep.GetByIdAsync(id);
        return entity?.Adapt<WmsLocationReservationVo>();
    }

    /// <summary>全部列表（本表为内部派生数据，仅供排查/联动查询，不做下拉框）</summary>
    [DisplayName("列表")]
    public async Task<List<WmsLocationReservationVo>> GetList()
        => (await _rep.GetListAsync()).Select(u => u.Adapt<WmsLocationReservationVo>()).ToList();

    /// <summary>新增：校验必填/枚举值，并兜底唯一键（同一任务 + 库位只允许一条预占）</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增库位预占")]
    public async Task<long> Add(WmsLocationReservation entity)
    {
        CheckReservation(entity, isAdd: true);
        await EnsureUniqueAsync(entity);
        await _rep.InsertAsync(entity);
        return entity.Id;
    }

    /// <summary>编辑：同样校验占用类型与唯一键；显式列出可编辑列，保证清空过期时间/释放时间能落库</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑库位预占")]
    public async Task<bool> Update(WmsLocationReservation entity)
    {
        CheckReservation(entity, isAdd: false);
        await EnsureUniqueAsync(entity);

        // 改回「预占」时清释放时间；改成已释放/已过期且未填时间时补当前时间
        if (entity.Status == WmsLocationReserveStatusEnum.Reserved)
            entity.ReleasedTime = null;
        else if (entity.ReleasedTime == null)
            entity.ReleasedTime = DateTime.Now;

        return await _rep.AsUpdateable(entity)
            .UpdateColumns(u => new
            {
                u.WarehouseId,
                u.LocationId,
                u.TaskId,
                u.TaskNo,
                u.ReserveType,
                u.ReservedQty,
                u.Status,
                u.ExpireTime,
                u.ReleasedTime,
                u.Remark,
                u.UpdateTime
            })
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>删除：物理删除（本表是任务派生数据；任务/库位主数据仍可追溯）</summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除库位预占")]
    public async Task<bool> Delete([FromQuery] long id)
        => await _rep.AsDeleteable().Where(u => u.Id == id).ExecuteCommandAsync() > 0;

    /// <summary>查询条件：仓库 / 库位 / 任务 / 占用类型 / 状态 / 关键字（任务号）</summary>
    private ISugarQueryable<WmsLocationReservation> BuildQuery(WmsLocationReservationPageInput input)
    {
        return _rep.AsQueryable()
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.LocationId > 0, u => u.LocationId == input.LocationId)
            .WhereIF(input.TaskId > 0, u => u.TaskId == input.TaskId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.ReserveType), u => u.ReserveType == input.ReserveType)
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.TaskNo != null && u.TaskNo.Contains(input.Keyword));
    }

    /// <summary>基础校验：任务/库位必填、类型合法、数量非负、新增时过期时间必须晚于当前</summary>
    private static void CheckReservation(WmsLocationReservation entity, bool isAdd)
    {
        if (entity.LocationId <= 0) throw Oops.Oh("库位Id不能为空");
        if (entity.TaskId <= 0) throw Oops.Oh("占用任务Id不能为空");
        if (isAdd && entity.WarehouseId <= 0) throw Oops.Oh("仓库Id不能为空");
        if (!ReserveTypes.Contains(entity.ReserveType ?? ""))
            throw Oops.Oh("占用类型只能是 Inbound / Outbound / Move / Count");
        if (entity.ReservedQty < 0) throw Oops.Oh("预占数量不能小于 0");
        if (isAdd && entity.ExpireTime != null && entity.ExpireTime <= DateTime.Now)
            throw Oops.Oh("预占过期时间必须晚于当前时间");
        if (isAdd) entity.Status = WmsLocationReserveStatusEnum.Reserved; // 新增一律从「预占」开始
    }

    /// <summary>唯一键兜底：同一任务 + 库位只允许一条预占（对齐 uk_loc_task）</summary>
    private async Task EnsureUniqueAsync(WmsLocationReservation entity)
    {
        var exists = await _rep.IsAnyAsync(u => u.LocationId == entity.LocationId
            && u.TaskId == entity.TaskId && u.Id != entity.Id);
        if (exists) throw Oops.Oh("该任务在该库位已有预占记录");
    }

    /// <summary>
    /// 登记预占（幂等）：同一任务 + 库位已有记录时直接返回，不再插入。
    /// 供入库/出库/移库/盘点等服务在创建任务后调用；调用方已开事务时自动纳入同一事务。
    /// </summary>
    internal async Task<WmsLocationReservation> ReserveAsync(long warehouseId, long locationId, long taskId,
        string? taskNo, string reserveType, decimal reservedQty, DateTime? expireTime = null, string? remark = null)
    {
        var exists = await _rep.AsQueryable()
            .FirstAsync(u => u.LocationId == locationId && u.TaskId == taskId);
        if (exists != null) return exists;

        var entity = new WmsLocationReservation
        {
            WarehouseId = warehouseId,
            LocationId = locationId,
            TaskId = taskId,
            TaskNo = string.IsNullOrWhiteSpace(taskNo) ? null : taskNo,
            ReserveType = reserveType,
            ReservedQty = reservedQty,
            ExpireTime = expireTime,
            Remark = remark
        };
        await Add(entity);
        return entity;
    }

    /// <summary>
    /// 设备任务创建时登记库位预占（统一入口，供任务中心各建设备任务的方法调用）：
    ///   入库 → 目标库位；出库 → 源库位；移库 → 源库位 + 目标库位各一条。
    /// 「创建即完成」的任务没有在途占位，不登记；库位为空（历史镜像行等）自动跳过。
    /// 幂等由 ReserveAsync 的「任务 + 库位」唯一键保证。
    /// 【过期兜底】统一带默认过期时间（WmsConst.LocationReservationExpireHours），
    ///   设备任务异常中断后预占不会永久占位，由清理作业置「已过期」。
    /// </summary>
    internal async Task ReserveByTaskAsync(WmsTask task)
    {
        if (task == null || task.Id <= 0 || task.Status == WmsTaskStatusEnum.Done || task.WarehouseId <= 0) return;

        var expireTime = DateTime.Now.AddHours(WmsConst.LocationReservationExpireHours);
        foreach (var (locationId, reserveType) in ResolveReservations(task))
            await ReserveAsync(task.WarehouseId, locationId, task.Id, task.TaskNo, reserveType,
                task.Quantity ?? 0, expireTime, task.Remark);
    }

    /// <summary>
    /// 按任务语义解析要预占的库位：入库→目标位、出库→源位、移库→源位+目标位（源=目标时只留一条）。
    /// 与 ReserveByTaskAsync / EnsureRetryLocationsFreeAsync 共用同一口径，避免两处规则漂移。
    /// </summary>
    private static IEnumerable<(long LocationId, string ReserveType)> ResolveReservations(WmsTask task)
    {
        switch (task.OptType)
        {
            case WmsTaskOptTypeEnum.Inbound when task.TargetLocationId is > 0:
                yield return (task.TargetLocationId.Value, WmsLocationReserveType.Inbound);
                break;
            case WmsTaskOptTypeEnum.Outbound when task.SourceLocationId is > 0:
                yield return (task.SourceLocationId.Value, WmsLocationReserveType.Outbound);
                break;
            case WmsTaskOptTypeEnum.Move:
                if (task.SourceLocationId is > 0)
                    yield return (task.SourceLocationId.Value, WmsLocationReserveType.Move);
                // 源=目标（异常数据）时只登记一条，避免撞 uk_loc_task
                if (task.TargetLocationId is > 0 && task.TargetLocationId != task.SourceLocationId)
                    yield return (task.TargetLocationId.Value, WmsLocationReserveType.Move);
                break;
        }
    }

    /// <summary>
    /// 重新执行前的库位争用复核：失败态会删除预占，库位可能已被其他在途任务占用；
    /// 若本任务要用的库位上挂着「其它任务」的有效预占，直接拒绝重试，避免两个任务抢同一库位。
    /// </summary>
    internal async Task EnsureRetryLocationsFreeAsync(WmsTask task)
    {
        if (task == null || task.Id <= 0) return;
        foreach (var (locationId, _) in ResolveReservations(task))
        {
            var active = await GetActiveByLocationAsync(locationId);
            if (active.Any(r => r.TaskId != task.Id))
                throw Oops.Oh("任务要用的库位已被其他在途任务预占，不能重新执行，请等待该任务完成或重新分配库位");
        }
    }

    /// <summary>
    /// 设备任务结束（完成/删除/作废）时删除该任务的库位预占（幂等）。
    /// 预占只是任务在途期间的占用标记：任务一结束，库位即可再次被其他任务预占；
    /// 镜像/历史任务本就没有预占，删除 0 行不报错。
    /// </summary>
    internal async Task<int> DeleteByTaskAsync(long taskId)
    {
        if (taskId <= 0) return 0;
        return await _rep.AsDeleteable().Where(u => u.TaskId == taskId).ExecuteCommandAsync();
    }

    /// <summary>超时清理：把已过 expire_time 仍「预占」的行置「已过期」（幂等，供定时任务调用）</summary>
    internal async Task<int> ReleaseExpiredAsync()
    {
        var now = DateTime.Now;
        return await _rep.AsUpdateable()
            .SetColumns(u => new WmsLocationReservation
            {
                Status = WmsLocationReserveStatusEnum.Expired,
                ReleasedTime = now
            })
            .Where(u => u.Status == WmsLocationReserveStatusEnum.Reserved
                && u.ExpireTime != null && u.ExpireTime < now)
            .ExecuteCommandAsync();
    }

    /// <summary>查某库位当前有效预占（预占中且未过期），供入库/出库前争用判断</summary>
    internal async Task<List<WmsLocationReservation>> GetActiveByLocationAsync(long locationId)
    {
        var now = DateTime.Now;
        return await _rep.AsQueryable()
            .Where(u => u.LocationId == locationId
                && u.Status == WmsLocationReserveStatusEnum.Reserved
                && (u.ExpireTime == null || u.ExpireTime > now))
            .ToListAsync();
    }

    /// <summary>
    /// 【批量有效预占查询】取指定仓库当前有效预占（预占中且未过期）的库位 Id 集合，
    /// 供入库候选库位 / 出库可拣装载行的查询阶段一次性排除，避免逐个库位查库的 N+1。
    /// 有效口径与 GetActiveByLocationAsync 一致：Status=Reserved 且未过期；
    /// 任务完成/作废/删除会物理删预占、超时行置 Expired，故有效预占即「设备任务未完成的单据占用」。
    /// 【reserveTypes 过滤】按占用类型收窄，避免入库预占误伤出库匹配、出库预占误伤入库匹配：
    ///   不传 = 全部类型（默认兼容）；传集合 = 仅返回这些类型。调用方按业务方向传入。
    /// warehouseId=0 表示不限仓库（与查询侧约定一致）。
    /// </summary>
    internal async Task<HashSet<long>> GetActiveLocationIdsAsync(long warehouseId, params string[] reserveTypes)
    {
        var now = DateTime.Now;
        var query = _rep.AsQueryable()
            .Where(u => u.Status == WmsLocationReserveStatusEnum.Reserved
                     && (u.ExpireTime == null || u.ExpireTime > now))
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId);
        if (reserveTypes != null && reserveTypes.Length > 0)
            query = query.Where(u => reserveTypes.Contains(u.ReserveType));
        var ids = await query.Select(u => u.LocationId).ToListAsync();
        return ids.ToHashSet();
    }
}
