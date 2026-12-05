namespace Wms.Application;

/// <summary>
/// 巷道服务（原型：系统设置 → 仓储信息 → 巷道管理）
/// 说明：本表 DDL 无 is_delete 软删列，基类为物理删除版 WmsHardCrudService；
///       删除前做引用校验（巷道下还有库位则不允许删），避免产生孤儿库位。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsAisleService : WmsHardCrudService<WmsAisle, WmsAislePageInput, WmsAislePageVo>
{
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    private readonly SqlSugarRepository<WmsDevice> _deviceRep;

    public WmsAisleService(
        SqlSugarRepository<WmsAisle> rep,
        SqlSugarRepository<WmsLocation> locationRep,
        SqlSugarRepository<WmsDevice> deviceRep) : base(rep)
    {
        _locationRep = locationRep;
        _deviceRep = deviceRep;
    }

    /// <summary>列表查询把所属仓库名称一并带出，避免前端二次查询</summary>
    public override async Task<SqlSugarPagedList<WmsAislePageVo>> GetPage([FromQuery] WmsAislePageInput input)
    {
        var page = (await ApplyFilter(Rep.AsQueryable().Includes(u => u.Warehouse), input)
            .OrderBy(u => u.Code)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsAisle, WmsAislePageVo>();

        await FillStackerAsync(page.Items);
        return page;
    }

    /// <summary>列表补充堆垛机名称：按巷道自身 StackerDeviceId 关联设备台账，避免前端二次查询</summary>
    private async Task FillStackerAsync(IEnumerable<WmsAislePageVo> aisles)
    {
        var list = aisles.ToList();
        var deviceIds = list.Where(a => a.StackerDeviceId is > 0)
            .Select(a => a.StackerDeviceId!.Value).Distinct().ToList();
        if (deviceIds.Count == 0) return;

        var stackers = await _deviceRep.AsQueryable()
            .Where(d => deviceIds.Contains(d.Id))
            .ToListAsync();
        var stackerById = stackers.ToDictionary(d => d.Id);

        foreach (var aisle in list)
        {
            if (aisle.StackerDeviceId is not > 0 || !stackerById.TryGetValue(aisle.StackerDeviceId.Value, out var stacker)) continue;
            aisle.StackerCode = stacker.DeviceCode;
            aisle.StackerName = stacker.DeviceName;
        }
    }

    /// <summary>
    /// 按仓库列巷道（下拉框用，批量生成库位选完仓库后只列该仓库的巷道）
    /// warehouseId 不传（0）时返回全部，语义与基类 GetList 一致，只是多了仓库过滤。
    /// 单独开一个方法而不改基类 GetList：基类签名无参数，硬加会影响其它服务的重写。
    /// </summary>
    [DisplayName("按仓库列表")]
    public async Task<List<WmsAisleVo>> GetListByWarehouse([FromQuery] long warehouseId)
    {
        var list = await Rep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .OrderBy(u => u.Code)
            .ToListAsync();
        return list.Select(u => u.Adapt<WmsAisleVo>()).ToList();
    }

    /// <summary>查询条件：仓库 / 关键字（编码或名称）/ 状态</summary>
    protected override ISugarQueryable<WmsAisle> ApplyFilter(ISugarQueryable<WmsAisle> query, WmsAislePageInput input)
    {
        return query
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.Code.Contains(input.Keyword) || u.Name.Contains(input.Keyword))
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>新增巷道：同仓库内 row_no（排号）不能重复——库位批量生成以 row_no 作为行号与编码首段，重复会撞库位位置唯一索引</summary>
    public override async Task<long> Add(WmsAisle entity)
    {
        // 编码留空则按巷道名称自动生成（仓库内唯一：查重含仓库维度）
        entity.Code = await WmsAutoCodeHelper.EnsureAsync(entity.Code, entity.Name,
            c => Rep.IsAnyAsync(u => u.WarehouseId == entity.WarehouseId && u.Code == c));
        await CheckRowNoUniqueAsync(entity);
        await CheckStackerAsync(entity);
        return await base.Add(entity);
    }

    /// <summary>编辑巷道：同上校验 row_no 唯一（排除自身）</summary>
    public override async Task<bool> Update(WmsAisle entity)
    {
        await CheckRowNoUniqueAsync(entity);
        await CheckStackerAsync(entity);
        // 基类 Update 用 IgnoreColumns(true) 只更新非 null 字段，
        // 会导致「解绑堆垛机」「取消关联排号」这类把值改回 null 的操作写不进库；
        // 巷道字段固定，这里显式列出可编辑列，让 null 也能正常落库（审计字段仍由 AOP 赋值）。
        return await Rep.AsUpdateable(entity)
            .UpdateColumns(u => new
            {
                u.WarehouseId,
                u.Code,
                u.Name,
                u.RowNo,
                u.ColNo,
                u.StackerDeviceId,
                u.RelatedRowNo,
                u.Length,
                u.Width,
                u.Status,
                u.Remark,
                u.UpdateTime,
                u.UpdateUserId,
                u.UpdateUserName
            })
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>堆垛机绑定校验：设备必须存在、属于同一仓库且类型为堆垛机</summary>
    private async Task CheckStackerAsync(WmsAisle entity)
    {
        if (!entity.StackerDeviceId.HasValue || entity.StackerDeviceId <= 0)
        {
            entity.StackerDeviceId = null;
            return;
        }

        var device = await _deviceRep.AsQueryable().FirstAsync(d => d.Id == entity.StackerDeviceId.Value);
        if (device == null) throw Oops.Oh("绑定的堆垛机设备不存在");
        if (device.WarehouseId != entity.WarehouseId) throw Oops.Oh("绑定的堆垛机不属于该仓库");
        if (device.DeviceType != WmsDeviceTypeEnum.Stacker) throw Oops.Oh("绑定的设备不是堆垛机");

        // 一台堆垛机只能服务一条巷道：新增/编辑时排除自身，检查是否已被其它巷道占用
        var boundAisle = await Rep.AsQueryable()
            .Where(u => u.StackerDeviceId == entity.StackerDeviceId.Value && u.Id != entity.Id)
            .FirstAsync();
        if (boundAisle != null)
        {
            var deviceName = string.IsNullOrWhiteSpace(device.DeviceName) ? device.DeviceCode : device.DeviceName;
            throw Oops.Oh($"堆垛机 [{deviceName}] 已绑定巷道 [{boundAisle.Code}]，一台设备只能绑定一个巷道");
        }
    }

    /// <summary>排号唯一校验：row_no 可选（NULL/未设不校验），填了则同一仓库内不允许重复</summary>
    private async Task CheckRowNoUniqueAsync(WmsAisle entity)
    {
        if (entity.RowNo == null || entity.RowNo <= 0) return;

        var dup = await Rep.AsQueryable()
            .Where(u => u.WarehouseId == entity.WarehouseId && u.RowNo == entity.RowNo && u.Id != entity.Id)
            .FirstAsync();
        if (dup != null) throw Oops.Oh($"该仓库下排号 row_no={entity.RowNo} 已被巷道 [{dup.Code}] 使用，不能重复");
    }

    /// <summary>物理删除巷道：库位通过 aisle_id 引用巷道（无外键约束），删除前先校验还有没有库位挂在下面</summary>
    public override async Task<bool> Delete([FromQuery] long id)
    {
        var hasLocation = await _locationRep.AsQueryable().AnyAsync(u => u.AisleId == id);
        if (hasLocation) throw Oops.Oh("该巷道下存在库位，请先删除库位");

        return await base.Delete(id);
    }
}
