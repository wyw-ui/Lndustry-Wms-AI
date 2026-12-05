// ============================================================================
// 位置说明：
//   本文件位于 Admin.NET.Core/Service/WmsCrud/（与代码生成模块 Service/CodeGen/ 同级），
//   原位置为 Wms.Application/Service/Common/WmsCrud/。
//   迁移原因：WMS 代码生成器（Service/CodeGen/Wms）生成的子类服务依赖本基类与
//   WmsPageInput/MapPageTo，三者放同一侧便于对照维护；依赖项 WmsPageInput、WmsVoExtensions
//   已随迁到本目录（否则 Wms.Application → Admin.NET.Core 单向引用会成环）。
//   Wms.Application 侧通过 GlobalUsings.cs 的 global using Admin.NET.Core.Service; 引用，
//   28 个子类服务与生成的模板代码均无需改动。
// ============================================================================

namespace Admin.NET.Core.Service;

/// <summary>
/// 【设计模式 · 模板方法 + 泛型复用】基础资料通用增删改查基类
///
/// 为什么要有它：
///   仓库/库区/库位/物料/品牌/往来单位/容器 这些基础资料表的操作完全一致
///   （分页 + 详情 + 列表 + 新增 + 编辑 + 软删除），差异只在「分页入参字段」和「查询过滤条件」。
///   把公共流程抽到基类固定下来，子类只填差异，避免 7 份几乎一样的复制粘贴。
///
/// 子类怎么用：
///   public class WmsWarehouseService : WmsCrudService&lt;WmsWarehouse, WmsWarehousePageInput, WmsWarehouseVo&gt;
///   {
///       public WmsWarehouseService(SqlSugarRepository&lt;WmsWarehouse&gt; rep) : base(rep) { }
///
///       // 唯一需要实现的「可变环节」：按自己的入参字段追加过滤条件
///       protected override ISugarQueryable&lt;WmsWarehouse&gt; ApplyFilter(ISugarQueryable&lt;WmsWarehouse&gt; q, WmsWarehousePageInput input)
///           => q.WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u => u.Name.Contains(input.Keyword) || u.Code.Contains(input.Keyword));
///   }
///
/// 【返回值约定 · 重要】查询类接口（page/detail/list）一律返回 Dao/ 下的 Vo 视图对象，
///   绝不直接返回实体——实体带 [SugarTable]/[Navigate] 等 ORM 特性与导航属性，
///   直接序列化会泄露表结构、产生循环引用风险，且前后端字段不受控。
///   基类用 Mapster Adapt 按字段名自动映射（嵌套 Vo 递归映射）。
///   新增/编辑的请求体仍绑定实体（写入侧由后端字段白名单控制），返回仍走 Vo 或简单类型。
///
/// 接口清单（路由前缀 = 实类名去掉 Service，如 WmsWarehouseService → /api/wmsWarehouse/）：
///   GET  GetPage     分页查询（/page，分页入参走查询串）
///   GET  GetDetail   详情（/detail?id=123）
///   GET  GetList     全部列表（/list，供下拉框使用）
///   POST Add         新增（/add，实体 JSON 请求体）
///   POST Update      编辑（/update，实体 JSON 请求体）
///   POST Delete      删除（/delete?id=123，软删除）
///
/// 【参数绑定约定 · 重要】Admin.NET 动态 API 会把「未标注绑定来源的简单标量参数」自动放进
/// 路由模板（变成 /detail/{id} 路径段），导致前后端约定的查询串 ?id= 形式 404。
/// 因此本层所有简单参数一律显式标注 [FromQuery]（框架 GetDetail([FromQuery] XxxInput)
/// 亦是同款惯例），前端统一以 ?id=xxx 传参；复杂 DTO（新增/编辑/收货等）走 JSON 请求体。
/// </summary>
/// <typeparam name="TEntity">实体类型，必须继承 EntityBaseDel（软删除 + 审计字段）</typeparam>
/// <typeparam name="TPageInput">分页入参类型，必须继承 WmsPageInput</typeparam>
/// <typeparam name="TOutVo">返回视图对象类型（Dao/ 下的 XxxVo，与前端字段一一对应）</typeparam>
public abstract class WmsCrudService<TEntity, TPageInput, TOutVo> : IDynamicApiController, ITransient
    where TEntity : EntityBaseDel, new()
    where TPageInput : WmsPageInput, new()
    where TOutVo : class
{
    protected readonly SqlSugarRepository<TEntity> Rep;

    protected WmsCrudService(SqlSugarRepository<TEntity> rep) => Rep = rep;

    /// <summary>
    /// 分页查询：基类固定「过滤 → 按创建时间倒序 → 分页」的流程，结果映射为 Vo
    /// </summary>
    [DisplayName("分页查询")]
    public virtual async Task<SqlSugarPagedList<TOutVo>> GetPage([FromQuery] TPageInput input)
    {
        return (await ApplyFilter(Rep.AsQueryable(), input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<TEntity, TOutVo>();
    }

    /// <summary>
    /// 【模板方法 · 可变环节】子类重写此方法追加自己的查询条件
    /// </summary>
    protected virtual ISugarQueryable<TEntity> ApplyFilter(ISugarQueryable<TEntity> query, TPageInput input) => query;

    /// <summary>
    /// 详情（返回 Vo；子类重写时先加载明细实体，再 Adapt 成 Vo 返回）
    /// </summary>
    [DisplayName("详情")]
    public virtual async Task<TOutVo> GetDetail([FromQuery] long id)
    {
        var entity = await Rep.GetByIdAsync(id);
        return entity == null ? null : entity.Adapt<TOutVo>();
    }

    /// <summary>
    /// 全部列表（基础资料数据量小，直接用于前端下拉框/引用选择器；返回 Vo）
    /// </summary>
    [DisplayName("列表")]
    public virtual async Task<List<TOutVo>> GetList() => (await Rep.GetListAsync()).Select(u => u.Adapt<TOutVo>()).ToList();

    /// <summary>
    /// 新增，返回新记录 Id
    /// </summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增")]
    public virtual async Task<long> Add(TEntity entity)
    {
        await Rep.InsertAsync(entity);
        return entity.Id;
    }

    /// <summary>
    /// 编辑（IgnoreColumns(true)：只更新传了值的字段）
    /// </summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑")]
    public virtual async Task<bool> Update(TEntity entity)
    {
        return await Rep.AsUpdateable(entity).IgnoreColumns(true).ExecuteCommandAsync() > 0;
    }

    /// <summary>
    /// 删除（软删除：只置 IsDelete=true，数据仍可追溯，符合仓储留痕要求）
    /// </summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除")]
    public virtual async Task<bool> Delete([FromQuery] long id)
    {
        return await Rep.AsUpdateable()
            .SetColumns(u => u.IsDelete == true)
            .Where(u => u.Id == id)
            .ExecuteCommandAsync() > 0;
    }
}
