namespace Admin.NET.Core.Service;

// ============================================================================
// WMS 代码生成器 · 数据传输对象
//
// 设计说明：
//   1. 这里只放「前后端交换」的数据结构，不包含任何数据库/模板逻辑；
//   2. 字段全部可序列化，前端导入表结构后直接在这些对象上做配置；
//   3. 命名与 WMS 业务代码保持一致（Table/Column/ClassName/PropertyName）。
// ============================================================================

/// <summary>数据库连接选项（导入表时的库选择）</summary>
public class WmsCodeGenDbOption
{
    /// <summary>连接标识（对应 Database.json 的 ConfigId）</summary>
    public string ConfigId { get; set; }

    /// <summary>库昵称</summary>
    public string DbNickName { get; set; }

    /// <summary>数据库类型</summary>
    public string DbType { get; set; }
}

/// <summary>数据库表选项（导入弹窗列表）</summary>
public class WmsCodeGenTableOption
{
    /// <summary>连接标识</summary>
    public string ConfigId { get; set; }

    /// <summary>表名</summary>
    public string TableName { get; set; }

    /// <summary>表注释</summary>
    public string TableComment { get; set; }

    /// <summary>按表名推导出的实体类名</summary>
    public string ClassName { get; set; }
}

/// <summary>导入表结构入参</summary>
public class WmsCodeGenImportInput
{
    /// <summary>连接标识，为空时由后端从配置中解析默认 WMS 业务库</summary>
    public string ConfigId { get; set; }

    /// <summary>要导入的表名集合</summary>
    public List<string> TableNames { get; set; } = new();
}

/// <summary>下载 ZIP 入参</summary>
public class WmsCodeGenDownloadInput
{
    /// <summary>要打包的生成配置（可以一次下载多张表）</summary>
    public List<WmsCodeGenTable> Tables { get; set; } = new();
}

/// <summary>生成器可选项（GetOptions 返回，前端下拉数据源）</summary>
public class WmsCodeGenOptionsOutput
{
    /// <summary>合法模块目录</summary>
    public List<WmsCodeGenOptionItem> Modules { get; set; } = new();

    /// <summary>字段控件选项</summary>
    public List<WmsCodeGenOptionItem> HtmlTypes { get; set; } = new();

    /// <summary>查询方式选项</summary>
    public List<WmsCodeGenOptionItem> QueryTypes { get; set; } = new();
}

/// <summary>可选项键值对</summary>
public class WmsCodeGenOptionItem
{
    /// <summary>值（提交给后端的编码）</summary>
    public string Value { get; set; }

    /// <summary>显示名</summary>
    public string Label { get; set; }
}

/// <summary>代码生成 · 表配置</summary>
public class WmsCodeGenTable
{
    /// <summary>连接标识，为空时由后端从配置中解析默认 WMS 业务库</summary>
    public string ConfigId { get; set; }

    /// <summary>数据库表名</summary>
    public string TableName { get; set; }

    /// <summary>表注释</summary>
    public string TableComment { get; set; }

    /// <summary>实体类名（如 WmsCustomer）</summary>
    public string ClassName { get; set; }

    /// <summary>业务名（菜单/注释显示用）</summary>
    public string BusinessName { get; set; }

    /// <summary>模块目录（basic/inbound/outbound/stock/workbench，决定生成路径）</summary>
    public string ModuleName { get; set; } = WmsCodeGenConst.DefaultModule;

    /// <summary>作者</summary>
    public string AuthorName { get; set; } = WmsCodeGenConst.DefaultAuthor;

    /// <summary>菜单图标</summary>
    public string Icon { get; set; } = WmsCodeGenConst.DefaultIcon;

    /// <summary>菜单上级 Id（0 表示顶级菜单）</summary>
    public long MenuParentId { get; set; }

    /// <summary>实体基类（EntityBase / EntityBaseDel，由表结构自动推断）</summary>
    public string BaseClass { get; set; } = WmsCodeGenConst.HardBaseClass;

    /// <summary>服务基类（WmsHardCrudService / WmsCrudService，由表结构自动推断）</summary>
    public string ServiceBase { get; set; } = WmsCodeGenConst.HardServiceBase;

    /// <summary>字段配置</summary>
    public List<WmsCodeGenColumn> Columns { get; set; } = new();
}

/// <summary>代码生成 · 字段配置</summary>
public class WmsCodeGenColumn
{
    /// <summary>数据库列名</summary>
    public string ColumnName { get; set; }

    /// <summary>C# 属性名（PascalCase）</summary>
    public string PropertyName { get; set; }

    /// <summary>显示标签（列注释）</summary>
    public string Label { get; set; }

    /// <summary>数据库类型</summary>
    public string DbType { get; set; }

    /// <summary>C# 类型（string/int/long/decimal/DateTime/bool/StatusEnum...）</summary>
    public string CSharpType { get; set; }

    /// <summary>前端 TypeScript 类型</summary>
    public string TsType { get; set; }

    /// <summary>是否主键</summary>
    public bool IsPrimaryKey { get; set; }

    /// <summary>是否允许为空</summary>
    public bool IsNullable { get; set; }

    /// <summary>是否框架审计字段（不生成实体/VO 字段）</summary>
    public bool IsAudit { get; set; }

    /// <summary>字段长度</summary>
    public int Length { get; set; }

    /// <summary>是否在列表展示</summary>
    public bool IsList { get; set; } = true;

    /// <summary>是否作为查询条件</summary>
    public bool IsQuery { get; set; }

    /// <summary>是否在新增/编辑表单展示</summary>
    public bool IsEdit { get; set; } = true;

    /// <summary>是否必填</summary>
    public bool IsRequired { get; set; }

    /// <summary>查询方式：eq / like</summary>
    public string QueryType { get; set; } = "eq";

    /// <summary>表单控件：input/textarea/number/decimal/datetime/date/switch/dict</summary>
    public string HtmlType { get; set; } = "input";

    /// <summary>字典编码（如 StatusEnum），为空则不用字典组件</summary>
    public string DictType { get; set; }
}

/// <summary>生成后的单个文件</summary>
public class WmsCodeGenFile
{
    /// <summary>文件相对路径（ZIP 内路径）</summary>
    public string Path { get; set; }

    /// <summary>语言（monaco 高亮用）</summary>
    public string Language { get; set; }

    /// <summary>文件内容</summary>
    public string Content { get; set; }
}
