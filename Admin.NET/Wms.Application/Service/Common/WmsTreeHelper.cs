namespace Wms.Application;

/// <summary>
/// 【公共服务】树形数据组装帮助类
///
/// 为什么抽成公共：
///   仓储业务里凡是「有父子层级」的数据（物料类型、分类、差异原因等），
///   后端统一只返回「平铺列表」，由前端拼树渲染（接口保持简单、可复用统一 CRUD）。
///   「平铺 → 树」的组装规则完全一致，散落到各 Service 就是复制粘贴，因此收敛到此处。
///
/// 使用方式：
///   var list = await Rep.GetListAsync();                  // 平铺数据（含 ParentId）
///   return WmsTreeHelper.BuildTree(list, u => u.ParentId); // 组装成树返回
/// </summary>
public static class WmsTreeHelper
{
    /// <summary>
    /// 把平铺集合组装成树（子级挂在实体的 Children 属性上）
    /// </summary>
    /// <param name="source">平铺数据（建议调用前已按排序号排好序，同级顺序才稳定）</param>
    /// <param name="getParentId">取父级Id的委托，如 u => u.ParentId</param>
    /// <param name="rootParentId">根节点的父级Id约定值，WMS 统一为 0</param>
    /// <returns>只含根节点的列表，子级递归挂在 Children 上</returns>
    public static List<T> BuildTree<T>(IEnumerable<T> source,
        Func<T, long> getParentId,
        long rootParentId = 0) where T : class
    {
        // Children 属性的反射结果（只解析一次，避免组树过程重复反射）
        var childrenProp = typeof(T).GetProperty("Children")
            ?? throw new InvalidOperationException($"{typeof(T).Name} 缺少 Children 属性，无法组树");

        // Id 属性的反射结果（同上，只解析一次）
        var idProp = typeof(T).GetProperty("Id")
            ?? throw new InvalidOperationException($"{typeof(T).Name} 缺少 Id 属性，无法组树");

        var items = source as IList<T> ?? source.ToList();

        // 第一步：按父级Id分组 —— 一次遍历 O(n)，后续「取某节点的直接子级」为 O(1)
        //   （不用递归里逐层 FindAll 的 O(n²) 写法，数据量大时更稳）
        var kidsOf = items.GroupBy(getParentId)
                          .ToDictionary(g => g.Key, g => g.ToList());

        // 第二步：清空每个节点的 Children（防止实体残留历史数据导致重复挂载/死循环）
        foreach (var item in items)
            childrenProp.SetValue(item, new List<T>());

        // 第三步：挂载 —— 对每个节点，把「父Id == 它的Id」的记录挂到它的 Children 上
        foreach (var item in items)
        {
            var id = Convert.ToInt64(idProp.GetValue(item)!);
            if (!kidsOf.TryGetValue(id, out var kids)) continue;

            // 排除「自己是自己父级」的脏数据，避免死循环
            var realKids = kids.Where(k => !ReferenceEquals(k, item)).ToList();
            childrenProp.SetValue(item, realKids);
        }

        // 第四步：根节点 = 父Id 等于约定根值（0）的数据；再按 Id 排序保证同级顺序稳定
        return kidsOf.TryGetValue(rootParentId, out var roots)
            ? roots.OrderBy(r => Convert.ToInt64(idProp.GetValue(r)!)).ToList()
            : new List<T>();
    }

    /// <summary>
    /// 收集某节点「自身 + 全部子孙」的 Id 列表（逐轮扩展，不限层数）
    ///
    /// 场景：
    ///   1. 左树右表页面点父分类时，连同其子孙分类一起过滤物料（SKU 分页 includeChildren）；
    ///   2. 任何「按子树取数」的通用需求（级联统计、级联删除等）都可复用，避免各处手写递归。
    /// </summary>
    /// <param name="source">平铺数据（含 Id 与 ParentId，一次查出即可）</param>
    /// <param name="rootId">起点节点 Id（自身会包含在返回结果中）</param>
    /// <param name="getId">取 Id 的委托，如 u => u.Id</param>
    /// <param name="getParentId">取父级Id的委托，如 u => u.ParentId</param>
    /// <returns>起点 Id + 所有子孙 Id（去重、起点在首位）</returns>
    public static List<long> CollectSelfAndDescendantIds<T>(IEnumerable<T> source, long rootId,
        Func<T, long> getId, Func<T, long> getParentId) where T : class
    {
        var items = source as IList<T> ?? source.ToList();
        var ids = new List<long> { rootId };

        // 逐轮扫描：只要还有「父Id 已在集合中、自己还不在」的节点就继续下一轮，
        // 层级从三级放开到 N 级也无需改这段代码
        bool changed;
        do
        {
            changed = false;
            foreach (var item in items)
            {
                var id = getId(item);
                if (!ids.Contains(id) && ids.Contains(getParentId(item)))
                {
                    ids.Add(id);
                    changed = true;
                }
            }
        } while (changed);

        return ids;
    }
}
