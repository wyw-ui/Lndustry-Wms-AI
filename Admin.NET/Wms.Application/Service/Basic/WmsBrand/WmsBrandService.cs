namespace Wms.Application;

/// <summary>
/// 品牌服务（原型：系统设置 → 物料信息 → 品牌管理）
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsBrandService : WmsHardCrudService<WmsBrand, WmsBrandPageInput, WmsBrandVo>
{
    public WmsBrandService(SqlSugarRepository<WmsBrand> rep) : base(rep) { }

    protected override ISugarQueryable<WmsBrand> ApplyFilter(ISugarQueryable<WmsBrand> query, WmsBrandPageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.Name.Contains(input.Keyword) || u.Code.Contains(input.Keyword))
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>新增：品牌编码留空时按名称自动生成 → 复用基类统一新增入口</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增品牌")]
    public override async Task<long> Add(WmsBrand entity)
    {
        entity.Code = await WmsAutoCodeHelper.EnsureAsync(entity.Code, entity.Name, c => Rep.IsAnyAsync(u => u.Code == c));
        return await base.Add(entity);
    }
}
