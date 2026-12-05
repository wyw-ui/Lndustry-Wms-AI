namespace Admin.NET.Core.Service;

// ============================================================================
// 代码生成器 · 表结构 -> 生成配置
//
// 责任：把数据库原始元数据翻译成「适合 WMS 代码风格」的默认配置。
// 所有推断都只是默认值，前端字段配置页可以逐项修改。
// ============================================================================

/// <summary>生成配置工厂</summary>
public static class WmsCodeGenModelFactory
{
    /// <summary>根据数据库表/列元数据生成默认配置</summary>
    public static WmsCodeGenTable Create(string configId, DbTableInfo table, List<DbColumnInfo> columns)
    {
        var className = ToClassName(table.Name);
        var businessName = WmsCodeGenNaming.CleanComment(table.Description, className);
        var hasSoftDelete = columns.Any(u => string.Equals(u.DbColumnName, "is_delete", StringComparison.OrdinalIgnoreCase));

        var result = new WmsCodeGenTable
        {
            ConfigId = configId,
            TableName = table.Name,
            TableComment = table.Description ?? businessName,
            ClassName = className,
            BusinessName = businessName,
            ModuleName = WmsCodeGenNaming.InferModule(table.Name),
            // 有 is_delete 列 -> 软删除基类（EntityBaseDel + WmsCrudService，删除走逻辑删）
            BaseClass = hasSoftDelete ? WmsCodeGenConst.SoftBaseClass : WmsCodeGenConst.HardBaseClass,
            ServiceBase = hasSoftDelete ? WmsCodeGenConst.SoftServiceBase : WmsCodeGenConst.HardServiceBase,
            AuthorName = WmsCodeGenConst.DefaultAuthor,
            Icon = WmsCodeGenConst.DefaultIcon
        };

        foreach (var item in columns)
            result.Columns.Add(CreateColumn(item));

        return result;
    }

    /// <summary>单列元数据 -> 字段配置</summary>
    private static WmsCodeGenColumn CreateColumn(DbColumnInfo column)
    {
        var name = column.DbColumnName;
        var label = WmsCodeGenNaming.CleanComment(column.ColumnDescription, WmsCodeGenNaming.ToPascal(name));
        var (csharpType, tsType, htmlType) = MapType(name, column);
        var isAudit = WmsCodeGenNaming.IsAuditColumn(name);
        // 状态列规则统一收敛在常量：列名 = status 或以 _status 结尾
        var isStatus = string.Equals(name, WmsCodeGenConst.StatusColumnName, StringComparison.OrdinalIgnoreCase)
            || name.EndsWith(WmsCodeGenConst.StatusColumnSuffix, StringComparison.OrdinalIgnoreCase);

        if (isStatus)
        {
            csharpType = column.IsNullable ? "StatusEnum?" : "StatusEnum";
            htmlType = "dict";
        }

        var isKeywordField = IsKeywordField(name);
        // 查询默认值放宽：字符串列（编码/名称等常用检索列）默认打开「查询」，导入后开箱即可按名称/编码查；
        // 审计列不参与查询；关键字列（name/code/no/title/barcode）由生成器的「统一关键字框」OR 检索覆盖，
        // 这里保持关闭，避免再生成一个重复的单字段输入框；长文本（textarea，如备注/大报文）不默认开；
        // 状态/类型列沿用原有默认开。
        var isDefaultQuery = isStatus || string.Equals(name, "type", StringComparison.OrdinalIgnoreCase)
            || name.EndsWith("_type", StringComparison.OrdinalIgnoreCase)
            || (IsStringType(csharpType) && htmlType != "textarea");
        var isQuery = !isAudit && !isKeywordField && isDefaultQuery;

        return new WmsCodeGenColumn
        {
            ColumnName = name,
            PropertyName = WmsCodeGenNaming.ToPascal(name),
            Label = label,
            DbType = NormalizeDbType(column.DataType),
            CSharpType = csharpType,
            TsType = tsType,
            IsPrimaryKey = column.IsPrimarykey,
            IsNullable = column.IsNullable,
            IsAudit = isAudit,
            Length = column.Length,
            IsList = !isAudit && htmlType != "textarea" && htmlType != "binary",
            IsQuery = isQuery,
            IsEdit = !isAudit && !column.IsPrimarykey && htmlType != "binary",
            IsRequired = !column.IsNullable && IsKeywordField(name),
            QueryType = IsStringType(csharpType) ? "like" : "eq",
            HtmlType = htmlType,
            DictType = isStatus ? WmsCodeGenConst.DefaultDictType : string.Empty
        };
    }

    /// <summary>数据库类型 -> C#/TS/表单控件</summary>
    private static (string CSharpType, string TsType, string HtmlType) MapType(string name, DbColumnInfo column)
    {
        var dbType = NormalizeDbType(column.DataType).ToLowerInvariant();
        switch (dbType)
        {
            case "bigint":
                return ("long", "number", "number");

            case "int":
            case "integer":
            case "mediumint":
            case "smallint":
                return ("int", "number", "number");

            case "tinyint":
                // tinyint(1) 在 WMS 里既可能是布尔也可能是枚举，只有明确 is_/has_ 前缀才按 bool 生成
                // （前缀名单见 WmsCodeGenConst.BoolPrefixes）
                if (WmsCodeGenConst.BoolPrefixes.Any(p => name.StartsWith(p, StringComparison.OrdinalIgnoreCase)))
                    return ("bool", "boolean", "switch");
                return ("int", "number", "number");

            case "bit":
            case "bool":
            case "boolean":
                return ("bool", "boolean", "switch");

            case "decimal":
            case "numeric":
            case "money":
            case "float":
            case "double":
            case "real":
                return ("decimal", "number", "decimal");

            case "date":
                return ("DateTime", "string", "date");

            case "datetime":
            case "timestamp":
                return ("DateTime", "string", "datetime");

            case "time":
                return ("TimeSpan", "string", "input");

            case "blob":
            case "binary":
            case "varbinary":
            case "longblob":
            case "mediumblob":
            case "tinyblob":
                return ("byte[]", "string", "binary");

            case "json":
            case "text":
            case "mediumtext":
            case "longtext":
            case "tinytext":
                return ("string", "string", "textarea");

            default:
                return ("string", "string", column.Length >= 500 ? "textarea" : "input");
        }
    }

    /// <summary>将 decimal(18,4) 之类的类型统一成 decimal</summary>
    private static string NormalizeDbType(string dbType)
    {
        if (string.IsNullOrWhiteSpace(dbType)) return "varchar";
        var index = dbType.IndexOf('(');
        return (index > 0 ? dbType[..index] : dbType).Trim();
    }

    private static bool IsStringType(string csharpType) => csharpType == "string";

    /// <summary>
    /// 是否关键字检索列（命中则默认打开「查询」开关并生成必填校验）。
    /// 名单统一在 WmsCodeGenConst.KeywordColumns，与后端过滤、删除确认文案共用一份。
    /// </summary>
    private static bool IsKeywordField(string name) =>
        WmsCodeGenConst.KeywordColumns.Any(u => string.Equals(u, name, StringComparison.OrdinalIgnoreCase));

    private static string ToClassName(string tableName) => WmsCodeGenNaming.ToEntityClassName(tableName);
}
