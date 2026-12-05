using System.Text.RegularExpressions;

namespace Admin.NET.Core.Service;

// ============================================================================
// 代码生成器 · 命名工具
//
// 只处理「表名/列名 -> C#/前端命名」这一件事，保持无状态，便于单测和复用。
// ============================================================================

internal static class WmsCodeGenNaming
{
    /// <summary>是否审计字段（名单统一收敛在 WmsCodeGenConst.AuditColumns，改一处即可）</summary>
    public static bool IsAuditColumn(string columnName) => WmsCodeGenConst.AuditColumns.Contains(columnName);

    /// <summary>
    /// 表名转实体类名：wms_customer -> WmsCustomer；不以 Wms 开头的自动补前缀。
    /// 元数据读取与配置工厂共用此方法，保证「表列表展示的类名」与「导入后的类名」完全一致。
    /// </summary>
    public static string ToEntityClassName(string tableName)
    {
        var name = ToPascal(tableName);
        return name.StartsWith("Wms", StringComparison.Ordinal) ? name : "Wms" + name;
    }

    /// <summary>下划线/中划线命名转 PascalCase，并保证是合法的 C# 标识符</summary>
    public static string ToPascal(string name)
    {
        if (string.IsNullOrWhiteSpace(name)) return string.Empty;

        var buffer = new string(name.Select(c => char.IsLetterOrDigit(c) ? c : '_').ToArray());
        var parts = buffer.Split('_', StringSplitOptions.RemoveEmptyEntries);
        var result = string.Concat(parts.Select(p => char.ToUpperInvariant(p[0]) + p[1..]));
        if (string.IsNullOrWhiteSpace(result)) return string.Empty;
        if (char.IsDigit(result[0])) result = "_" + result;
        return result;
    }

    /// <summary>下划线/中划线命名转 camelCase</summary>
    public static string ToCamel(string name)
    {
        var pascal = ToPascal(name);
        return string.IsNullOrEmpty(pascal) ? pascal : char.ToLowerInvariant(pascal[0]) + pascal[1..];
    }

    /// <summary>清理表注释：去掉结尾的「表」和多余空白</summary>
    public static string CleanComment(string comment, string fallback)
    {
        var text = (comment ?? string.Empty)
            .Replace("\r", " ")
            .Replace("\n", " ")
            .Trim()
            .TrimEnd('表', ' ')
            .Trim();

        // 表注释通常是「WMS品牌表」，业务名去掉 WMS 前缀更接近菜单标题
        if (text.StartsWith("WMS", StringComparison.OrdinalIgnoreCase) && text.Length > 3)
            text = text[3..].Trim();

        return string.IsNullOrWhiteSpace(text) ? fallback : text;
    }

    /// <summary>
    /// 按表名推断模块目录（只做默认值，前端可改）。
    /// 原理：顺序匹配 WmsCodeGenConst.ModuleRules 里的关键词，命中即返回；
    /// 全部未命中回退 DefaultModule（basic）。新增模块规则改常量表即可。
    /// 例：wms_inbound_order 含 inbound -> inbound；wms_brand 未命中 -> basic。
    /// </summary>
    public static string InferModule(string tableName)
    {
        var name = (tableName ?? string.Empty).ToLowerInvariant();
        foreach (var (keywords, module) in WmsCodeGenConst.ModuleRules)
        {
            if (keywords.Any(k => name.Contains(k, StringComparison.Ordinal))) return module;
        }
        return WmsCodeGenConst.DefaultModule;
    }

    /// <summary>
    /// 前端目录名：去掉 Wms 前缀后转 camel。
    /// 例：WmsBrand -> brand，WmsInboundOrder -> inboundOrder。
    /// </summary>
    public static string ToViewFolder(string className)
    {
        var name = className ?? string.Empty;
        if (name.StartsWith("Wms", StringComparison.Ordinal) && name.Length > 3) name = name[3..];
        return ToCamel(name);
    }

    /// <summary>是否为合法 C# 标识符</summary>
    public static bool IsValidIdentifier(string value) => !string.IsNullOrWhiteSpace(value) && Regex.IsMatch(value, @"^[A-Za-z_][A-Za-z0-9_]*$");

    /// <summary>是否为合法目录名（防止路径穿越；模块目录已改由 WmsCodeGenConst.Modules 白名单校验，此处仅留作通用校验）</summary>
    public static bool IsValidModule(string value) => !string.IsNullOrWhiteSpace(value) && Regex.IsMatch(value, @"^[A-Za-z0-9_-]+$");

    /// <summary>是否为合法表名（表名会进入 ZIP 路径，必须防止路径穿越）</summary>
    public static bool IsValidTableName(string value) => !string.IsNullOrWhiteSpace(value) && Regex.IsMatch(value, @"^[A-Za-z0-9_]+$");

    /// <summary>转义 C# 普通字符串字面量内容（换行统一压成空格，避免破坏生成代码）</summary>
    public static string EscapeCSharp(string value) => (value ?? string.Empty)
        .Replace("\r", " ")
        .Replace("\n", " ")
        .Replace("\\", "\\\\")
        .Replace("\"", "\\\"");

    /// <summary>转义 SQL 单引号字符串</summary>
    public static string EscapeSql(string value) => (value ?? string.Empty)
        .Replace("\r", " ")
        .Replace("\n", " ")
        .Replace("'", "''");
}
