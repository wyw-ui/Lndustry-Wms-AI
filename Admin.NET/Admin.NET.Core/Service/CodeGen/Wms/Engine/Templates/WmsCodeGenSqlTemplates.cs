using System.Text;

namespace Admin.NET.Core.Service;

// ======================================================================
// 代码生成器 · SQL / 说明文件模板
//
// 菜单 SQL 默认按 MySQL 编写（本项目系统库为 MySQL）。
// Id 采用「当前最大 Id + 1」分配，执行前请确认没有并发插入菜单。
// ======================================================================

internal static class WmsCodeGenSqlTemplates
{
    /// <summary>
    /// 生成菜单/按钮权限 SQL（在系统库执行）。
    /// 原理：Id 用「当前 sys_menu 最大 Id + 1」动态分配，避免写死 Id 与现有菜单冲突；
    /// 按钮清单取自 WmsCodeGenConst.MenuButtons，与 WMS 现有 CRUD 菜单（查询/新增/编辑/删除）保持一致。
    /// </summary>
    public static string MenuSql(WmsCodeGenTable table)
    {
        var camel = WmsCodeGenNaming.ToCamel(table.ClassName);
        var path = WmsCodeGenConst.PageRoute(table);
        var component = $"{path}/index";
        var title = WmsCodeGenNaming.EscapeSql(table.BusinessName);
        var icon = WmsCodeGenNaming.EscapeSql(table.Icon);

        var sb = new StringBuilder();
        sb.AppendLine("-- ============================================================");
        sb.AppendLine($"-- {table.BusinessName} 菜单与按钮权限");
        sb.AppendLine("-- 执行位置：系统库（默认 admin_wms），不是 WMS 业务库");
        sb.AppendLine("-- 说明：Id 从当前 sys_menu 最大 Id 顺延，执行前请确认没有并发新增菜单");
        sb.AppendLine("-- ============================================================");
        sb.AppendLine("SET @menu_id = (SELECT IFNULL(MAX(Id), 0) + 1 FROM sys_menu);");
        sb.AppendLine();
        sb.AppendLine("INSERT INTO sys_menu");
        sb.AppendLine("    (Id, Pid, Type, Name, Path, Component, Permission, Title, Icon, IsIframe, IsHide, IsKeepAlive, IsAffix, OrderNo, Status, Remark, CreateTime)");
        sb.AppendLine("VALUES");
        sb.AppendLine($"    (@menu_id, {table.MenuParentId}, 2, '{camel}', '{path}', '{component}', NULL, '{title}', '{icon}', 0, 0, 1, 0, 100, 1, '{WmsCodeGenConst.MenuRemark}', NOW());");
        sb.AppendLine();
        for (var i = 0; i < WmsCodeGenConst.MenuButtons.Length; i++)
        {
            var (key, btnTitle, orderNo) = WmsCodeGenConst.MenuButtons[i];
            AppendButton(sb, $"@menu_id + {i + 1}", camel, key, btnTitle, orderNo);
        }
        return sb.ToString();
    }

    /// <summary>
    /// 生成 README。
    /// 原理：文件清单与导入步骤里的每一条路径都调用 WmsCodeGenConst 的路径函数，
    /// 与实际生成的 ZIP 结构同源，改路径规则不会出现「README 写 A、ZIP 里是 B」。
    /// </summary>
    public static string Readme(WmsCodeGenTable table)
    {
        var camel = WmsCodeGenNaming.ToCamel(table.ClassName);
        var sb = new StringBuilder();
        sb.AppendLine($"# {table.BusinessName}（{table.ClassName}）");
        sb.AppendLine();
        sb.AppendLine("> 本目录由 WMS 代码生成器生成，代码风格与项目现有 WMS 模块保持一致。");
        sb.AppendLine("> 后端服务继承通用 CRUD 基类，已内置分页/详情/列表/新增/编辑/删除接口。");
        sb.AppendLine();
        sb.AppendLine("## 文件清单");
        sb.AppendLine();
        sb.AppendLine("| 文件 | 说明 |");
        sb.AppendLine("| --- | --- |");
        sb.AppendLine($"| `{WmsCodeGenConst.EntityPath(table)}` | 实体（{(table.BaseClass == WmsCodeGenConst.SoftBaseClass ? "含软删除" : "物理删除")}） |");
        sb.AppendLine($"| `{WmsCodeGenConst.ServicePath(table)}` | 动态 API 服务 |");
        sb.AppendLine($"| `{WmsCodeGenConst.DaoPath(table, "PageInput")}` | 分页入参 |");
        sb.AppendLine($"| `{WmsCodeGenConst.DaoPath(table, "Vo")}` | 返回视图对象 |");
        sb.AppendLine($"| `{WmsCodeGenConst.ApiPath(table)}` | 前端接口 |");
        sb.AppendLine($"| `{WmsCodeGenConst.ViewIndexPath(table)}` | 列表页 |");
        sb.AppendLine($"| `{WmsCodeGenConst.ViewEditPath(table)}` | 新增/编辑弹窗 |");
        sb.AppendLine($"| `{WmsCodeGenConst.MenuSqlPath(table)}` | 菜单与按钮权限 SQL |");
        sb.AppendLine();
        sb.AppendLine("## 导入步骤");
        sb.AppendLine();
        sb.AppendLine("1. 将 `Admin.NET` 下的文件按原目录复制到后端 `Wms.Application` 工程；");
        sb.AppendLine("2. 将 `Web` 下的文件按原目录复制到前端 `Web` 工程；");
        sb.AppendLine("3. 在系统库执行 `sql` 下的菜单 SQL（按需修改 `Pid` 上级菜单）；");
        sb.AppendLine("4. 重启后端，Furion 会自动注册 `/api/" + camel + "` 动态 API；");
        sb.AppendLine("5. 前端刷新菜单权限后即可访问。");
        sb.AppendLine();
        sb.AppendLine("## 接口");
        sb.AppendLine();
        sb.AppendLine("| 方法 | 路由 | 说明 |");
        sb.AppendLine("| --- | --- | --- |");
        sb.AppendLine($"| GET | `/api/{camel}/page` | 分页查询 |");
        sb.AppendLine($"| GET | `/api/{camel}/detail?id=` | 详情 |");
        sb.AppendLine($"| GET | `/api/{camel}/list` | 全部列表 |");
        sb.AppendLine($"| POST | `/api/{camel}/add` | 新增 |");
        sb.AppendLine($"| POST | `/api/{camel}/update` | 编辑 |");
        sb.AppendLine($"| POST | `/api/{camel}/delete?id=` | 删除 |");
        return sb.ToString();
    }

    /// <summary>追加一条按钮权限 INSERT（Id 用 @menu_id + N 顺延，与主菜单同批执行）</summary>
    private static void AppendButton(StringBuilder sb, string id, string camel, string key, string title, int orderNo)
    {
        sb.AppendLine("INSERT INTO sys_menu");
        sb.AppendLine("    (Id, Pid, Type, Name, Path, Component, Permission, Title, Icon, IsIframe, IsHide, IsKeepAlive, IsAffix, OrderNo, Status, Remark, CreateTime)");
        sb.AppendLine("VALUES");
        sb.AppendLine($"    ({id}, @menu_id, 3, NULL, NULL, NULL, '{camel}:{key}', '{title}', NULL, 0, 0, 1, 0, {orderNo}, 1, NULL, NOW());");
        sb.AppendLine();
    }
}
