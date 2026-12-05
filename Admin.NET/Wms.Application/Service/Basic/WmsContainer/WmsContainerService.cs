﻿﻿﻿namespace Wms.Application;

/// <summary>
/// 容器服务（原型：系统设置 → 容器管理）
/// 说明：托盘/料箱等载具，库存行通过 ContainerCode 关联容器，支撑并托、拆托、组托作业。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsContainerService : WmsHardCrudService<WmsContainer, WmsContainerPageInput, WmsContainerPageVo>
{
    // 库位仓库（批量生成容器以库位表为数据源）
    private readonly SqlSugarRepository<WmsLocation> _locRep;
    // 删除引用校验：托盘下还挂着装载明细时不能物理删除（否则统计与流水成孤儿）
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;

    public WmsContainerService(SqlSugarRepository<WmsContainer> rep, SqlSugarRepository<WmsLocation> locRep,
        SqlSugarRepository<WmsContainerContent> contentRep) : base(rep)
    {
        _locRep = locRep;
        _contentRep = contentRep;
    }

    /// <summary>删除：托盘仍绑定库位或挂着装载行时拒绝删除，避免留下无主库存明细</summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除容器")]
    public override async Task<bool> Delete([FromQuery] long id)
    {
        var con = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("容器不存在");
        if (con.CurrentLocationId != null)
            throw Oops.Oh($"容器【{con.Code}】仍绑定在库位上，请先做托盘出库/移库后再删除");
        if (await _contentRep.IsAnyAsync(c => c.ContainerId == id && c.Quantity > 0
                && c.Status != WmsContainerContentStatusEnum.Cleared))
            throw Oops.Oh($"容器【{con.Code}】还有在库装载明细，不能删除");
        return await base.Delete(id);
    }

    /// <summary>列表查询带出所属仓库名（页面无仓库过滤条件，仅展示用，避免前端二次查询），
    /// 并批量回填「前一个所在库位名称」（移库轨迹展示，在当前所在库位列前一列）</summary>
    public override async Task<SqlSugarPagedList<WmsContainerPageVo>> GetPage([FromQuery] WmsContainerPageInput input)
    {
        var page = (await ApplyFilter(Rep.AsQueryable().Includes(u => u.Warehouse), input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsContainer, WmsContainerPageVo>();
        await FillPreLocationNamesAsync(page.Items);
        return page;
    }

    /// <summary>
    /// 批量回填「前一个所在库位名称」（PreLocationId → 库位表名称，名称为空回退库位编码，与批量生成容器口径一致）：
    /// 按页内去重后一次 IN 查询，不逐行查库；无移库轨迹或库位已删除的行保持 null 由前端显示为空
    /// </summary>
    private async Task FillPreLocationNamesAsync(IEnumerable<WmsContainerPageVo> rows)
    {
        var ids = rows.Where(r => r.PreLocationId > 0).Select(r => r.PreLocationId!.Value).Distinct().ToList();
        if (ids.Count == 0) return;
        var locs = await _locRep.AsQueryable()
            .Where(l => ids.Contains(l.Id))
            .Select(l => new { l.Id, l.Code, l.Name })
            .ToListAsync();
        var nameMap = locs.ToDictionary(l => l.Id, l => string.IsNullOrWhiteSpace(l.Name) ? l.Code : l.Name);
        foreach (var row in rows)
            if (row.PreLocationId > 0 && nameMap.TryGetValue(row.PreLocationId.Value, out var name))
                row.PreLocationName = name;
    }

    /// <summary>查询条件：① 仓库/类型/状态 → ② 仅未绑定库位 → ③ 关键字（编码、名称）</summary>
    protected override ISugarQueryable<WmsContainer> ApplyFilter(ISugarQueryable<WmsContainer> query, WmsContainerPageInput input)
    {
        return query
            // ① 归属与状态
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.ContainerType != null, u => u.ContainerType == input.ContainerType)
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            // ② 可用空托：当前未在库位上，避免把已占库位的托盘选到新入库任务
            .WhereIF(input.OnlyUnlocated, u => u.CurrentLocationId == null
                && (u.LocationCode == null || u.LocationCode == ""))
            // ③ 关键字
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.Code.Contains(input.Keyword) || u.Name.Contains(input.Keyword));
    }

    /// <summary>
    /// 按容器编码查询（PDA 扫码装载货物时使用）
    /// </summary>
    [DisplayName("按编码查询容器")]
    public async Task<WmsContainer?> GetByCode([FromQuery] string code)
    {
        return await Rep.GetFirstAsync(u => u.Code == code);
    }

    /// <summary>新增：校验容器编码不重复</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增容器")]
    public override async Task<long> Add(WmsContainer entity)
    {
        if (await Rep.IsAnyAsync(u => u.Code == entity.Code)) throw Oops.Oh("容器编码已存在");
        await Rep.InsertAsync(entity);
        return entity.Id;
    }

    /// <summary>
    /// 批量生成容器（原型：容器管理 → 批量生成）
    /// 【数据源】以库位表现有数据为准：按 仓库/巷道/库区（均可不选，不选=全部）过滤库位，
    ///          每个库位生成一个对应容器：编码 = 前缀 + 库位编码，名称取库位名称（空则用编码）。
    /// 【整批参数】类型 / 状态 / 载重 / 长宽高 / 备注应用到本批全部容器；
    ///          InLocation 决定库位绑定：true → 写 LocationCode + CurrentLocationId；
    ///          false → 两者留空（容器不占用库位，与托盘出库解绑口径一致）。
    /// 【幂等】目标编码已存在的容器自动跳过（可重复执行补缺），返回本次新生成数量。
    /// </summary>
    [ApiDescriptionSettings(Name = "BatchAdd"), HttpPost]
    [DisplayName("批量生成容器")]
    public async Task<int> BatchAdd(BatchContainerInput input)
    {
        ValidateBatchInput(input);

        var locs = await LoadTargetLocationsAsync(input);
        var prefix = NormalizeCodePrefix(input.CodePrefix);
        var existCodes = await LoadExistingCodesAsync(locs, prefix);
        var containers = BuildContainers(input, locs, prefix, existCodes);

        await InsertContainersAsync(containers);
        return containers.Count;
    }

    /// <summary>参数校验：状态必须是已定义枚举值，长宽高不能为负</summary>
    private static void ValidateBatchInput(BatchContainerInput input)
    {
        if (!Enum.IsDefined(typeof(WmsContainerStatusEnum), input.Status))
            throw Oops.Oh("容器状态无效");
        if (input.ContainerLong.GetValueOrDefault() < 0
            || input.ContainerWide.GetValueOrDefault() < 0
            || input.ContainerHeight.GetValueOrDefault() < 0)
            throw Oops.Oh("容器长宽高不能为负数");
    }

    /// <summary>取范围内的库位；上限 5000 与库位批量生成一致，防止不选条件一次打爆</summary>
    private async Task<List<WmsLocation>> LoadTargetLocationsAsync(BatchContainerInput input)
    {
        var locs = await _locRep.AsQueryable()
            .WhereIF(input.WarehouseId > 0, l => l.WarehouseId == input.WarehouseId)
            .WhereIF(input.AisleId > 0, l => l.AisleId == input.AisleId)
            .WhereIF(input.ZoneId > 0, l => l.ZoneId == input.ZoneId)
            .ToListAsync();
        if (locs.Count == 0) throw Oops.Oh("所选范围内没有库位，请先在库位管理生成库位");
        if (locs.Count > 5000) throw Oops.Oh("所选范围的库位超过 5000 个，请按仓库/巷道缩小范围");
        return locs;
    }

    /// <summary>编码前缀归一化：去首尾空格，空值当无前缀</summary>
    private static string NormalizeCodePrefix(string codePrefix) => codePrefix?.Trim() ?? "";

    /// <summary>容器编码 = 前缀 + 库位编码（查库、构建容器共用同一口径）</summary>
    private static string BuildCode(string prefix, WmsLocation loc) => prefix + loc.Code;

    /// <summary>目标编码查重：已存在的跳过（支持重复执行补缺，也规避编码唯一索引冲突）</summary>
    private async Task<HashSet<string>> LoadExistingCodesAsync(List<WmsLocation> locs, string prefix)
    {
        var codes = locs.Select(l => BuildCode(prefix, l)).Distinct().ToList();
        var exist = await Rep.AsQueryable()
            .Where(u => codes.Contains(u.Code))
            .Select(u => u.Code)
            .ToListAsync();
        return exist.ToHashSet();
    }

    /// <summary>逐库位构建待插入容器，跳过已存在的编码</summary>
    private static List<WmsContainer> BuildContainers(BatchContainerInput input, List<WmsLocation> locs,
        string prefix, HashSet<string> existCodes)
    {
        return locs
            .Where(l => !existCodes.Contains(BuildCode(prefix, l)))
            .Select(l => NewContainer(input, l, prefix))
            .ToList();
    }

    /// <summary>单个容器：库位相关字段由「是否在对应库位」一次性决定是否写入</summary>
    private static WmsContainer NewContainer(BatchContainerInput input, WmsLocation loc, string prefix) => new()
    {
        Code = BuildCode(prefix, loc),
        Name = string.IsNullOrWhiteSpace(loc.Name) ? loc.Code : loc.Name!, // 库位名称可空，回退用库位编码
        ContainerType = input.ContainerType,
        LoadWeight = input.LoadWeight,
        WarehouseId = loc.WarehouseId,
        // 在库位：编码给人看 + Id 给关联查询用；不在库位：两者都留空，容器不占位
        LocationCode = input.InLocation ? loc.Code : "",
        CurrentLocationId = input.InLocation ? loc.Id : (long?)null,
        // 生成入库不修 pre_location_id（上一库位仅在出库时写入，初始为 null）
        Status = input.Status,
        ContainerLong = input.ContainerLong,
        ContainerWide = input.ContainerWide,
        ContainerHeight = input.ContainerHeight,
        Remark = input.Remark ?? ""
    };

    /// <summary>批量落库（无新增时跳过，不产生空 Insertable）</summary>
    private async Task InsertContainersAsync(List<WmsContainer> containers)
    {
        if (containers.Count == 0) return;
        await Rep.Context.Insertable(containers).ExecuteCommandAsync();
    }
}
