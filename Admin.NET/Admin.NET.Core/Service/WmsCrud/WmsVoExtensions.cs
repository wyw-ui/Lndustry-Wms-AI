namespace Admin.NET.Core.Service;

/// <summary>
/// 返回 Vo 映射扩展
/// （随 WmsCrudService 基类从 Wms.Application/Service/Common/ 迁入 Admin.NET.Core/Service/WmsCrud/，
///   它是基类 GetPage 的硬依赖——Wms.Application 引用 Admin.NET.Core 单向，不能反向依赖）
///
/// 【为什么需要它】接口返回值一律用 Dao/ 下的 Vo（不直接返回实体），分页查询的结果是
/// SqlSugarPagedList&lt;实体&gt;，需要整体把每一条 Items 映射成 Vo 后再返回。
/// 用 Mapster 逐条 Adapt，字段按名称自动对齐（嵌套 Vo 同样递归映射，如明细行的 Sku）。
///
/// 用法：await query.ToPagedListAsync(...).MapPageTo&lt;TEntity, XxxVo&gt;()
///       （源实体类型 + 目标 Vo 类型都显式给出：C# 不支持「只给一个、另一个靠推断」的部分实参）
/// </summary>
public static class WmsVoExtensions
{
    /// <summary>分页结果整体映射为 Vo 列表（页码/总数等分页元数据原样保留）</summary>
    public static SqlSugarPagedList<TDest> MapPageTo<TSource, TDest>(this SqlSugarPagedList<TSource> src)
        where TDest : class
    {
        return new SqlSugarPagedList<TDest>
        {
            Page = src.Page,
            PageSize = src.PageSize,
            Total = src.Total,
            TotalPages = src.TotalPages,
            HasPrevPage = src.HasPrevPage,
            HasNextPage = src.HasNextPage,
            Items = src.Items?.Select(u => u.Adapt<TDest>()).ToList()
        };
    }
}
