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
/// WmsHardCrudService —— 无软删列（未继承 EntityBaseDel）实体的通用 CRUD 基类（物理删除版）
///
/// 【与 WmsCrudService 的关系】
///   WmsCrudService 约束 TEntity : EntityBaseDel，Delete 走软删除（置 IsDelete=true，数据留痕）；
///   但部分 DDL 契约表（如 wms_aisle / wms_location）没有 is_delete、delete_time 列，
///   实体只能继承 EntityBase —— 若强行套用 EntityBaseDel，CodeFirst 启动时会给表补出软删列，
///   破坏「以库内实际结构为准」的契约。因此这里提供一个结构完全对齐的兄弟基类：
///   方法集、注释口径、参数绑定约定与 WmsCrudService 一致，仅删除语义不同。
///
/// 【参数绑定约定 · 重要】与 WmsCrudService 相同：简单标量参数一律显式标注 [FromQuery]，
///   前端统一以 ?id=xxx 传参；复杂 DTO（新增/编辑/批量生成）走 JSON 请求体。
///
/// 接口清单（路由前缀 = 实类名去掉 Service，如 WmsAisleService → /api/wmsAisle/）：
///   GET  GetPage     分页查询（/page，分页入参走查询串）
///   GET  GetDetail   详情（/detail?id=123）
///   GET  GetList     全部列表（/list，供下拉框使用）
///   POST Add         新增（/add，实体 JSON 请求体）
///   POST Update      编辑（/update，实体 JSON 请求体）
///   POST Delete      删除（/delete?id=123，物理删除，DELETE 语句直接删行）
/// </summary>
/// <typeparam name="TEntity">实体类型，必须继承 EntityBase（审计字段，无软删列）</typeparam>
/// <typeparam name="TPageInput">分页入参类型，必须继承 WmsPageInput</typeparam>
/// <typeparam name="TOutVo">返回视图对象类型（Dao/ 下的 XxxVo，与前端字段一一对应）</typeparam>
public abstract class WmsHardCrudService<TEntity, TPageInput, TOutVo> : IDynamicApiController, ITransient
    where TEntity : EntityBase, new()
    where TPageInput : WmsPageInput, new()
    where TOutVo : class
{
    protected readonly SqlSugarRepository<TEntity> Rep;

    protected WmsHardCrudService(SqlSugarRepository<TEntity> rep) => Rep = rep;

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
    /// 删除（物理删除：表无 is_delete 列，DELETE 直接删行；子类重写时先做业务引用校验再调 base.Delete）
    /// </summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除")]
    public virtual async Task<bool> Delete([FromQuery] long id)
    {
        return await Rep.AsDeleteable()
            .Where(u => u.Id == id)
            .ExecuteCommandAsync() > 0;
    }
}
