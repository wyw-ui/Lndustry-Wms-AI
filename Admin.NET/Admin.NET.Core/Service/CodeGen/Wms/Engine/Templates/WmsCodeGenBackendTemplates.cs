using System.Text;

namespace Admin.NET.Core.Service;

// ============================================================================
// 代码生成器 · 后端模板
//
// 生成结果刻意贴近 WMS 现有代码：
//   Entity      -> EntityBase / EntityBaseDel + [Tenant] + [SugarTable]
//   PageInput   -> 继承 WmsPageInput，只放查询条件
//   Service     -> 继承 WmsHardCrudService / WmsCrudService，只写 ApplyFilter
//   Vo          -> 业务字段 + 审计字段
// 这样生成出来的代码可以直接放进项目，不需要再手工改结构。
// ============================================================================

internal static class WmsCodeGenBackendTemplates
{
    /// <summary>
    /// 生成实体类。
    /// 原理：主键 Id 与审计字段由 EntityBase/EntityBaseDel 提供，这里只生成业务列；
    /// [Tenant] 把实体路由到 WMS 业务库，[SugarTable] 带表注释，生成后可直接入库不改名。
    /// </summary>
    public static string Entity(WmsCodeGenTable table)
    {
        var sb = new StringBuilder();
        sb.AppendLine("namespace Wms.Application;");
        sb.AppendLine();
        sb.AppendLine("/// <summary>");
        sb.AppendLine($"/// {table.BusinessName}");
        sb.AppendLine("/// </summary>");
        sb.AppendLine($"[Tenant(WmsConst.DbConfigId)][SugarTable(\"{Escape(table.TableName)}\", \"{Escape(TableDescription(table))}\")]");
        sb.AppendLine($"public class {table.ClassName} : {table.BaseClass}");
        sb.AppendLine("{");

        var fields = table.Columns.Where(u => !u.IsAudit && !u.IsPrimaryKey).ToList();
        for (var i = 0; i < fields.Count; i++)
        {
            AppendProperty(sb, fields[i], true);
            if (i < fields.Count - 1) sb.AppendLine();
        }

        sb.AppendLine("}");
        return sb.ToString();
    }

    /// <summary>
    /// 生成分页入参。
    /// 原理：只收录勾选了「查询」的字段，类型全部转可空（值类型查询条件必须可空才能判「未传」）；
    /// 继承 WmsPageInput 即自动带上 Page/PageSize/Keyword/WarehouseId，不重复声明。
    /// </summary>
    public static string PageInput(WmsCodeGenTable table)
    {
        var sb = new StringBuilder();
        sb.AppendLine("namespace Wms.Application;");
        sb.AppendLine();
        sb.AppendLine("/// <summary>");
        sb.AppendLine($"/// {table.BusinessName}分页入参");
        sb.AppendLine("/// </summary>");
        sb.AppendLine($"public class {table.ClassName}PageInput : WmsPageInput");
        sb.AppendLine("{");

        var fields = QueryFields(table);
        for (var i = 0; i < fields.Count; i++)
        {
            var column = fields[i];
            sb.AppendLine($"    /// <summary>{column.Label}</summary>");
            sb.AppendLine($"    public {InputType(column)} {column.PropertyName} {{ get; set; }}");
            if (i < fields.Count - 1) sb.AppendLine();
        }

        sb.AppendLine("}");
        return sb.ToString();
    }

    /// <summary>
    /// 生成服务类。
    /// 原理：继承 WmsCrudService（软删）/ WmsHardCrudService（硬删）即自动获得
    /// page/detail/list/add/update/delete 六个动态 API，本类只需覆写 ApplyFilter 声明查询条件，
    /// 与项目现有手写服务的结构完全一致（对照 WmsBrandService）。
    /// </summary>
    public static string Service(WmsCodeGenTable table)
    {
        var sb = new StringBuilder();
        sb.AppendLine("namespace Wms.Application;");
        sb.AppendLine();
        sb.AppendLine("/// <summary>");
        sb.AppendLine($"/// {table.BusinessName}服务");
        sb.AppendLine($"/// 继承 {table.ServiceBase}，自动获得分页/详情/列表/新增/编辑/删除接口。");
        sb.AppendLine("/// </summary>");
        sb.AppendLine("[ApiDescriptionSettings(WmsConst.GroupName)]");
        sb.AppendLine($"public class {table.ClassName}Service : {table.ServiceBase}<{table.ClassName}, {table.ClassName}PageInput, {table.ClassName}Vo>");
        sb.AppendLine("{");
        sb.AppendLine($"    public {table.ClassName}Service(SqlSugarRepository<{table.ClassName}> rep) : base(rep) {{ }}");
        sb.AppendLine();
        sb.AppendLine("    /// <summary>查询条件（由代码生成器按字段配置生成）</summary>");
        sb.AppendLine($"    protected override ISugarQueryable<{table.ClassName}> ApplyFilter(ISugarQueryable<{table.ClassName}> query, {table.ClassName}PageInput input)");
        sb.AppendLine("    {");

        var filters = BuildFilters(table);
        if (filters.Count == 0)
        {
            sb.AppendLine("        return query;");
        }
        else
        {
            sb.AppendLine("        return query");
            for (var i = 0; i < filters.Count; i++)
            {
                sb.AppendLine($"            {filters[i]}{(i == filters.Count - 1 ? ";" : "")}");
            }
        }

        sb.AppendLine("    }");
        sb.AppendLine("}");
        return sb.ToString();
    }

    /// <summary>生成返回 VO</summary>
    public static string Vo(WmsCodeGenTable table)
    {
        var sb = new StringBuilder();
        sb.AppendLine("namespace Wms.Application;");
        sb.AppendLine();
        sb.AppendLine("/// <summary>");
        sb.AppendLine($"/// {table.ClassName}Vo —— {table.BusinessName}返回视图对象（接口不直接返回实体）");
        sb.AppendLine("/// </summary>");
        sb.AppendLine($"public class {table.ClassName}Vo");
        sb.AppendLine("{");

        var fields = table.Columns.Where(u => !u.IsAudit && !u.IsPrimaryKey).ToList();
        for (var i = 0; i < fields.Count; i++)
        {
            AppendProperty(sb, fields[i], false);
            sb.AppendLine();
        }

        // 审计字段清单统一在 WmsCodeGenConst.VoAuditFields，与 EntityBase 对齐，改常量即可增删
        sb.AppendLine("    // ===== 审计字段（与 EntityBase 对齐）=====");
        sb.AppendLine();
        for (var i = 0; i < WmsCodeGenConst.VoAuditFields.Length; i++)
        {
            var (type, name, comment) = WmsCodeGenConst.VoAuditFields[i];
            sb.AppendLine($"    /// <summary>{comment}</summary>");
            sb.AppendLine($"    public {type} {name} {{ get; set; }}");
            if (i < WmsCodeGenConst.VoAuditFields.Length - 1) sb.AppendLine();
        }

        sb.AppendLine("}");
        return sb.ToString();
    }

    private static void AppendProperty(StringBuilder sb, WmsCodeGenColumn column, bool withAttributes)
    {
        sb.AppendLine($"    /// <summary>{column.Label}</summary>");
        if (withAttributes)
        {
            var args = new List<string> { $"ColumnDescription = \"{Escape(column.Label)}\"" };
            if (column.CSharpType == "string" && column.Length > 0 && column.Length < 8000)
                args.Add($"Length = {column.Length}");
            if (column.CSharpType.StartsWith("decimal", StringComparison.Ordinal))
            {
                args.Add("Length = 18");
                args.Add("DecimalDigits = 4");
            }
            if (column.IsNullable) args.Add("IsNullable = true");

            sb.AppendLine($"    [SugarColumn({string.Join(", ", args)})]");

            var validators = new List<string>();
            if (column.CSharpType == "string" && !column.IsNullable && column.IsRequired) validators.Add("Required");
            if (column.CSharpType == "string" && column.Length > 0 && column.Length <= 1024) validators.Add($"MaxLength({column.Length})");
            if (validators.Count > 0) sb.AppendLine($"    [{string.Join(", ", validators)}]");
        }

        sb.AppendLine($"    public {column.CSharpType} {column.PropertyName} {{ get; set; }}{DefaultValue(column)}");
    }

    /// <summary>字段默认值（生成代码里的初始化，避免 null 引发前端/校验问题）</summary>
    private static string DefaultValue(WmsCodeGenColumn column)
    {
        if (column.CSharpType == "string") return " = \"\";";
        if (column.CSharpType == "StatusEnum") return " = StatusEnum.Enable;";
        if (column.CSharpType == "byte[]") return " = Array.Empty<byte>();";
        if (column.PropertyName.Equals("OrderNo", StringComparison.OrdinalIgnoreCase)) return $" = {WmsCodeGenConst.DefaultOrderNo};";
        return "";
    }

    private static string TableDescription(WmsCodeGenTable table)
    {
        return string.IsNullOrWhiteSpace(table.TableComment) ? table.BusinessName : table.TableComment;
    }

    /// <summary>
    /// 分页入参字段：需要查询、非审计、非主键。
    /// 排除 WmsPageInput/BaseFilter 已提供的属性（WarehouseId/Keyword）——
    /// 重复声明同名属性会让 Swagger 反射抛 AmbiguousMatchException，名单见 ReservedInputProperties。
    /// </summary>
    private static List<WmsCodeGenColumn> QueryFields(WmsCodeGenTable table)
    {
        return table.Columns
            .Where(u => u.IsQuery && !u.IsAudit && !u.IsPrimaryKey)
            .Where(u => !WmsCodeGenConst.ReservedInputProperties.Contains(u.PropertyName, StringComparer.OrdinalIgnoreCase))
            .ToList();
    }

    /// <summary>值类型查询条件需要可空，字符串保持原样</summary>
    private static string InputType(WmsCodeGenColumn column)
    {
        if (column.CSharpType == "string") return "string";
        if (column.CSharpType.EndsWith("?", StringComparison.Ordinal)) return column.CSharpType;
        return column.CSharpType + "?";
    }

    /// <summary>
    /// 生成 ApplyFilter 查询条件链。
    /// 原理：关键字列（KeywordColumns，仅取字符串型，最多 4 列）用 OR 拼成一条 Keyword 模糊条件；
    /// 其余勾选了「查询」的字段按 QueryType 生成 eq / like 单条件——
    /// WhereIF 让前端不传该字段时条件整体失效，保证「空条件 = 不过滤」。
    /// </summary>
    private static List<string> BuildFilters(WmsCodeGenTable table)
    {
        var filters = new List<string>();

        // 关键字：常用检索列做 OR（名单统一在 WmsCodeGenConst.KeywordColumns）
        var keywordFields = table.Columns
            .Where(u => !u.IsAudit && u.CSharpType == "string")
            .Where(u => WmsCodeGenConst.KeywordColumns.Contains(u.ColumnName, StringComparer.OrdinalIgnoreCase))
            .Take(4)
            .ToList();

        if (keywordFields.Count > 0)
        {
            var expression = string.Join(" || ", keywordFields.Select(u => $"u.{u.PropertyName}.Contains(input.Keyword)"));
            filters.Add(".WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),");
            filters.Add($"    u => {expression})");
        }

        foreach (var column in QueryFields(table))
        {
            if (column.CSharpType == "string")
            {
                var expression = column.QueryType == "like"
                    ? $"u.{column.PropertyName}.Contains(input.{column.PropertyName})"
                    : $"u.{column.PropertyName} == input.{column.PropertyName}";
                filters.Add($".WhereIF(!string.IsNullOrWhiteSpace(input.{column.PropertyName}), u => {expression})");
            }
            else
            {
                filters.Add($".WhereIF(input.{column.PropertyName} != null, u => u.{column.PropertyName} == input.{column.PropertyName})");
            }
        }

        return filters;
    }

    private static string Escape(string value) => WmsCodeGenNaming.EscapeCSharp(value);
}
