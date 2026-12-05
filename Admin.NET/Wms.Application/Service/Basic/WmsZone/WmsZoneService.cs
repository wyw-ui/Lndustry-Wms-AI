namespace Wms.Application;

/// <summary>
/// 库区服务（原型：系统设置 → 仓储信息 → 库区管理）
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsZoneService : WmsHardCrudService<WmsZone, WmsZonePageInput, WmsZonePageVo>
{
    public WmsZoneService(SqlSugarRepository<WmsZone> rep) : base(rep) { }

    /// <summary>列表查询时把所属仓库名称一并带出，避免前端二次查询</summary>
    public override async Task<SqlSugarPagedList<WmsZonePageVo>> GetPage([FromQuery] WmsZonePageInput input)
    {
        // SqlSugar 的 OrderBy 可以连续调用，等价于 ORDER BY OrderNo, Id
        return (await ApplyFilter(Rep.AsQueryable().Includes(u => u.Warehouse), input)
            .OrderBy(u => u.OrderNo)
            .OrderBy(u => u.Id)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsZone, WmsZonePageVo>();
    }

    /// <summary>查询条件：仓库 / 关键字 / 类型 / 状态</summary>
    protected override ISugarQueryable<WmsZone> ApplyFilter(ISugarQueryable<WmsZone> query, WmsZonePageInput input)
    {
        return query
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.Name.Contains(input.Keyword) || u.Code.Contains(input.Keyword))
            .WhereIF(input.Type != null, u => u.Type == input.Type)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>新增：库区编码留空时按名称自动生成 → 复用基类统一新增入口</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增库区")]
    public override async Task<long> Add(WmsZone entity)
    {
        entity.Code = await WmsAutoCodeHelper.EnsureAsync(entity.Code, entity.Name, c => Rep.IsAnyAsync(u => u.Code == c));
        return await base.Add(entity);
    }
}
