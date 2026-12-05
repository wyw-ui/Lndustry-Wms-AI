﻿namespace Wms.Application;

/// <summary>
/// 物料分类服务（原型：系统设置 → 物料信息 → 物料类型，支持三级分类）
/// 说明：分类是树形结构 —— GetTree 返回整棵树（组树逻辑走 WmsTreeHelper 公共服务），
///       与「物料管理」合并为左树右表页面：左侧树的增删改查、右侧物料按分类联动。
///       校验逻辑（最多三级、有子级/被物料引用不可删等）放在后端，保证数据规则不被绕过。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsItemCategoryService : WmsHardCrudService<WmsItemCategory, WmsItemCategoryPageInput, WmsItemCategoryPageVo>
{
    public WmsItemCategoryService(SqlSugarRepository<WmsItemCategory> rep) : base(rep) { }

    /// <summary>
    /// 获取整棵类型树（树形页面不分页：一次拿到全树，由前端 el-table 树形渲染）
    /// 说明：平铺转树的通用逻辑统一走 WmsTreeHelper 公共服务，避免各处复制粘贴
    /// </summary>
    /// <param name="keyword">类型名称/编码模糊过滤（可空，空则返回全树）</param>
    [DisplayName("获取类型树")]
    public async Task<List<WmsItemCategoryPageVo>> GetTree([FromQuery] string? keyword)
    {
        var list = await Rep.AsQueryable()
            .WhereIF(!string.IsNullOrWhiteSpace(keyword),
                u => u.Name.Contains(keyword!) || u.Code.Contains(keyword!))
            .OrderBy(u => u.Level).OrderBy(u => u.OrderNo).OrderBy(u => u.Id)
            .ToListAsync();

        // 统计各分类【直接挂载】的物料数量（前端据此禁止「有商品的分类再添加子分类」）
        var skuCountMap = new Dictionary<long, int>();
        var catIds = list.Select(u => u.Id).ToList();
        if (catIds.Count > 0)
        {
            var countList = await Rep.ChangeRepository<SqlSugarRepository<WmsItemSku>>().AsQueryable()
                .Where(u => catIds.Contains(u.CategoryId))
                .GroupBy(u => u.CategoryId)
                .Select(u => new { u.CategoryId, Count = SqlFunc.AggregateCount(u.Id) })
                .ToListAsync();
            skuCountMap = countList.ToDictionary(u => u.CategoryId, u => u.Count);
        }

        // 组树：父Id=0 为根，子级挂在 Children 上（实体已预留 Children 忽略字段）
        var vos = list.Select(u =>
        {
            var vo = u.Adapt<WmsItemCategoryPageVo>();
            skuCountMap.TryGetValue(u.Id, out var skuCount);
            vo.SkuCount = skuCount;
            return vo;
        }).ToList();
        return WmsTreeHelper.BuildTree(vos, u => u.ParentId);
    }

    /// <summary>列表按「层级 + 排序号」输出，前端可直接按顺序递归渲染</summary>
    public override async Task<SqlSugarPagedList<WmsItemCategoryPageVo>> GetPage([FromQuery] WmsItemCategoryPageInput input)
    {
        return (await ApplyFilter(Rep.AsQueryable(), input)
            .OrderBy(u => u.Level).OrderBy(u => u.OrderNo).OrderBy(u => u.Id)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsItemCategory, WmsItemCategoryPageVo>();
    }

    /// <summary>查询条件：父级 / 关键字</summary>
    protected override ISugarQueryable<WmsItemCategory> ApplyFilter(ISugarQueryable<WmsItemCategory> query, WmsItemCategoryPageInput input)
    {
        return query
            .WhereIF(input.ParentId > 0, u => u.ParentId == input.ParentId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u => u.Name.Contains(input.Keyword));
    }

    /// <summary>
    /// 新增：自动计算层级（父级为空=一级；父级是一级=二级；父级是二级=三级）
    /// 原型备注「物料类型三级」→ 最多三级，第四级直接拒绝
    /// 业务规则：父级分类下已直接挂了商品则不能再添加子分类（前端禁用按钮 + 此处二次校验兜底）
    /// </summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增物料类型")]
    public override async Task<long> Add(WmsItemCategory entity)
    {
        // 0. 类型编码留空则按名称自动生成（须在 InsertAsync 之前赋值）
        entity.Code = await WmsAutoCodeHelper.EnsureAsync(entity.Code, entity.Name, c => Rep.IsAnyAsync(u => u.Code == c));

        // 1. 计算层级
        var level = 1;
        if (entity.ParentId > 0)
        {
            var parent = await Rep.GetByIdAsync(entity.ParentId) ?? throw Oops.Oh("父级类型不存在");
            if (parent.Level >= 3) throw Oops.Oh("物料类型最多三级，不能再新增子级");

            // 父级分类下已有商品 → 禁止再挂子分类（分类与商品互斥，保证商品只能挂在末级）
            var parentSkuCount = await Rep.ChangeRepository<SqlSugarRepository<WmsItemSku>>().CountAsync(u => u.CategoryId == parent.Id);
            if (parentSkuCount > 0) throw Oops.Oh($"分类【{parent.Name}】下已有 {parentSkuCount} 个商品，不能再添加子分类");

            level = parent.Level + 1;
        }

        entity.Level = level;
        await Rep.InsertAsync(entity);
        return entity.Id;
    }

    /// <summary>
    /// 编辑：不允许把节点改到自己的子孙节点下（会造成死循环的树）
    /// </summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑物料类型")]
    public override async Task<bool> Update(WmsItemCategory entity)
    {
        if (entity.ParentId == entity.Id) throw Oops.Oh("父级不能是自己");

        // 若父级是自己的子孙，则禁止
        if (entity.ParentId > 0)
        {
            var node = await Rep.GetByIdAsync(entity.Id);
            if (node == null) throw Oops.Oh("类型不存在");
            var parentId = entity.ParentId;
            while (parentId > 0)
            {
                if (parentId == entity.Id) throw Oops.Oh("不能把类型挂到它自己的子级下面");
                var p = await Rep.GetByIdAsync(parentId);
                parentId = p?.ParentId ?? 0;
            }
            // 同步层级：父级层级 + 1
            var parent = await Rep.GetByIdAsync(entity.ParentId);
            entity.Level = parent.Level + 1;
        }
        else
        {
            entity.Level = 1;
        }

        return await Rep.AsUpdateable(entity).IgnoreColumns(true).ExecuteCommandAsync() > 0;
    }

    /// <summary>
    /// 删除：有子级或已被物料引用时不允许删除（保护数据完整性）
    /// 提示带出具体数量，让维护人员知道要先处理多少条数据
    /// </summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除物料类型")]
    public override async Task<bool> Delete([FromQuery] long id)
    {
        var childCount = await Rep.CountAsync(u => u.ParentId == id);
        if (childCount > 0) throw Oops.Oh($"该分类下还有 {childCount} 个子分类，请先删除子分类");

        var skuCount = await Rep.ChangeRepository<SqlSugarRepository<WmsItemSku>>().CountAsync(u => u.CategoryId == id);
        if (skuCount > 0) throw Oops.Oh($"该分类下存在 {skuCount} 个物料，禁止删除");

        return await base.Delete(id);
    }
}