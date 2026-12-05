namespace Wms.Application;

/// <summary>
/// 往来单位服务（原型：系统设置 → 往来单位）
/// 说明：入库预约的「来源方」、出库预约的「收货方」都从这里选，故支持按类型过滤下拉。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsMerchantService : WmsHardCrudService<WmsMerchant, WmsMerchantPageInput, WmsMerchantVo>
{
    public WmsMerchantService(SqlSugarRepository<WmsMerchant> rep) : base(rep) { }

    /// <summary>查询条件：类型 / 关键字（名称、编码）/ 状态</summary>
    protected override ISugarQueryable<WmsMerchant> ApplyFilter(ISugarQueryable<WmsMerchant> query, WmsMerchantPageInput input)
    {
        return query
            .WhereIF(input.Type != null, u => u.Type == input.Type)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.Name.Contains(input.Keyword) || u.Code.Contains(input.Keyword))
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>新增：单位编码留空时按名称自动生成 → 复用基类统一新增入口</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增往来单位")]
    public override async Task<long> Add(WmsMerchant entity)
    {
        entity.Code = await WmsAutoCodeHelper.EnsureAsync(entity.Code, entity.Name, c => Rep.IsAnyAsync(u => u.Code == c));
        return await base.Add(entity);
    }
}
