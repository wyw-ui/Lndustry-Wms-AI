namespace Admin.NET.Core.Service;

// ============================================================================
// WMS 代码生成器 · 全局常量与路径规则
//
// 【为什么单独抽一个文件】
//   生成器原来把「目录前缀、模块列表、关键字列、菜单按钮、默认值」等魔法字符串
//   散落在 Engine / 三个模板 / ModelFactory 里，改一处要翻多个文件，且容易改漏
//   （README 里写的路径和实际生成路径就是两份拷贝）。
//   现在全部收敛到本文件：**调整生成规则 = 只改这里**。
//
// 【使用约定】
//   Engine、Templates、ModelFactory、Naming 一律引用本类，禁止再写死字面量。
//
// 【三个问题】生成任何一个文件都要回答：
//   1. 放哪 —— 见下方 XxxPath() 路径函数（唯一真源）
//   2. 写什么 —— 见 Engine/Templates（只负责拼内容）
//   3. 字段怎么推断 —— 见 WmsCodeGenModelFactory（默认值，前端可改）
// ============================================================================

/// <summary>WMS 代码生成器全局常量（含 ZIP 内相对路径规则）</summary>
internal static class WmsCodeGenConst
{
    // ==========================================================================
    // 一、生成路径（ZIP 内相对路径，解压后与仓库根目录对齐，可直接覆盖到项目）
    //     后端目录按项目现有习惯用 PascalCase（Service/Basic、Entity/Outbound），
    //     前端目录按现有习惯用小写（views/wms/outbound），两边各遵循各的。
    // ==========================================================================

    /// <summary>后端工程根（ZIP 内）</summary>
    public const string BackendRoot = "Admin.NET/Wms.Application";

    /// <summary>后端实体目录名（项目实际目录：Entity/Basic、Entity/Outbound…）</summary>
    public const string EntityFolder = "Entity";

    /// <summary>后端服务目录名（项目实际目录：Service/Basic、Service/Outbound…）</summary>
    public const string ServiceFolder = "Service";

    /// <summary>Dao 目录名（PageInput/Vo 放在各服务的 Dao 子目录）</summary>
    public const string DaoFolder = "Dao";

    /// <summary>前端接口目录（每个实体一个 {camel}.ts）</summary>
    public const string ApiFolder = "Web/src/api/wms";

    /// <summary>前端页面根目录（实际目录为小写：views/wms/basic、views/wms/outbound…）</summary>
    public const string ViewRoot = "Web/src/views/wms";

    /// <summary>菜单 SQL 输出目录</summary>
    public const string SqlFolder = "sql";

    // ==========================================================================
    // 二、ZIP 与批量限制
    // ==========================================================================

    /// <summary>下载 ZIP 文件名前缀（后接时间戳）</summary>
    public const string ZipFileNamePrefix = "wms-codegen-";

    /// <summary>单次最多导入的表数量（防止一次拉全库元数据把页面拖垮）</summary>
    public const int MaxImportTables = 50;

    // ==========================================================================
    // 三、默认配置（导入表时的兜底值，前端配置弹窗可逐项覆盖）
    // ==========================================================================

    /// <summary>默认作者（生成代码注释用）</summary>
    public const string DefaultAuthor = "WMS";

    /// <summary>默认菜单图标</summary>
    public const string DefaultIcon = "ele-Menu";

    /// <summary>默认模块目录（表名推断不出模块时的兜底）</summary>
    public const string DefaultModule = "basic";

    /// <summary>物理删除实体基类（表没有 is_delete 列时）</summary>
    public const string HardBaseClass = "EntityBase";

    /// <summary>软删除实体基类（表有 is_delete 列时）</summary>
    public const string SoftBaseClass = "EntityBaseDel";

    /// <summary>物理删除对应的服务基类</summary>
    public const string HardServiceBase = "WmsHardCrudService";

    /// <summary>软删除对应的服务基类</summary>
    public const string SoftServiceBase = "WmsCrudService";

    /// <summary>状态列默认字典编码（生成的字典组件 code）</summary>
    public const string DefaultDictType = "StatusEnum";

    /// <summary>状态字段默认值（前端新增表单 status: 1 = 启用）</summary>
    public const int DefaultStatus = 1;

    /// <summary>排序号字段默认值（WMS 页面惯例 100，便于前后插入）</summary>
    public const int DefaultOrderNo = 100;

    // ==========================================================================
    // 四、模块规则（模块目录决定后端 Service/Entity 路径 + 前端页面路径 + 菜单路径）
    // ==========================================================================

    /// <summary>合法模块目录白名单（校验 + 前端下拉数据源共用，改这里即可增删模块）</summary>
    public static readonly string[] Modules = { "basic", "inbound", "outbound", "stock", "workbench" };

    /// <summary>
    /// 表名关键词 → 模块 推断规则（按顺序匹配，命中即止，未命中回退 DefaultModule）。
    /// 新增业务模块时在这里补一条即可，无需改推断方法。
    /// </summary>
    public static readonly (string[] Keywords, string Module)[] ModuleRules =
    {
        (new[] { "inbound", "putaway", "qc" }, "inbound"),
        (new[] { "outbound", "pick", "wave", "recheck" }, "outbound"),
        (new[] { "stock", "movement", "check", "inventory" }, "stock"),
        (new[] { "workbench", "dashboard" }, "workbench"),
    };

    // ==========================================================================
    // 五、字段规则（推断 + 过滤 + 文案三处共用，避免三份拷贝改漏）
    // ==========================================================================

    /// <summary>框架审计字段：由 EntityBase 提供，生成实体/VO/入参时跳过</summary>
    public static readonly HashSet<string> AuditColumns = new(StringComparer.OrdinalIgnoreCase)
    {
        "id", "create_time", "create_user_id", "create_user_name",
        "update_time", "update_user_id", "update_user_name",
        "is_delete", "delete_time"
    };

    /// <summary>
    /// 关键字检索列：命中这些列时 ①默认打开「查询」开关 ②后端 Keyword 做 OR 模糊
    /// ③前端删除确认文案优先取这些列的值。
    /// </summary>
    public static readonly string[] KeywordColumns = { "name", "code", "no", "title", "barcode" };

    /// <summary>
    /// 已由分页基类提供、生成 PageInput 时必须排除的属性：
    ///   WmsPageInput 提供 WarehouseId，BaseFilter 提供 Keyword——重复声明会触发
    ///   Swagger 反射 AmbiguousMatchException（见 WmsPageInput 注释）。
    /// </summary>
    public static readonly string[] ReservedInputProperties = { "WarehouseId", "Keyword" };

    /// <summary>布尔列前缀：tinyint(1) 只有这些前缀才按 bool + switch 生成</summary>
    public static readonly string[] BoolPrefixes = { "is_", "has_" };

    /// <summary>状态列判定：列名等于 status 或以 _status 结尾 → 生成枚举 + 字典组件</summary>
    public const string StatusColumnName = "status";
    public const string StatusColumnSuffix = "_status";

    /// <summary>
    /// 允许生成的 C# 类型白名单（前端提交的配置必须落在这里，防注入/防拼错）。
    /// 需要支持新类型时在这里加，同时确认 SqlSugar/前端控件能对应上。
    /// </summary>
    public static readonly HashSet<string> AllowedCSharpTypes = new()
    {
        "string", "int", "int?", "long", "long?", "decimal", "decimal?", "double", "double?", "float", "float?",
        "bool", "bool?", "DateTime", "DateTime?", "TimeSpan", "TimeSpan?", "StatusEnum", "StatusEnum?", "byte[]"
    };

    /// <summary>
    /// 生成 VO 时固定补齐的审计字段（与 EntityBase 对齐）。
    /// 顺序即生成顺序；改这里可增删审计列，不用动模板方法。
    /// </summary>
    public static readonly (string Type, string Name, string Comment)[] VoAuditFields =
    {
        ("long", "Id", "主键Id"),
        ("DateTime", "CreateTime", "创建时间"),
        ("DateTime?", "UpdateTime", "更新时间"),
        ("long?", "CreateUserId", "创建者Id"),
        ("string?", "CreateUserName", "创建者姓名"),
        ("long?", "UpdateUserId", "修改者Id"),
        ("string?", "UpdateUserName", "修改者姓名"),
    };

    // ==========================================================================
    // 六、前端表单/查询控件选项（后端 GetOptions 下发，前端下拉直接用，避免两份清单）
    // ==========================================================================

    /// <summary>字段控件选项（value 对应 WmsCodeGenColumn.HtmlType）</summary>
    public static readonly (string Value, string Label)[] HtmlTypes =
    {
        ("input", "文本框"), ("textarea", "文本域"), ("number", "整数"), ("decimal", "小数"),
        ("date", "日期"), ("datetime", "日期时间"), ("switch", "开关"), ("dict", "字典"),
    };

    /// <summary>查询方式选项（value 对应 WmsCodeGenColumn.QueryType）</summary>
    public static readonly (string Value, string Label)[] QueryTypes =
    {
        ("eq", "等于"), ("like", "模糊"),
    };

    // ==========================================================================
    // 七、菜单 SQL（在系统库执行，与 WMS 现有 CRUD 菜单按钮保持一致）
    // ==========================================================================

    /// <summary>生成的菜单按钮（Key → Permission = {camel}:{Key}，OrderNo 依次 +10）</summary>
    public static readonly (string Key, string Title, int OrderNo)[] MenuButtons =
    {
        ("page", "查询", 100), ("add", "新增", 110), ("update", "编辑", 120), ("delete", "删除", 130),
    };

    /// <summary>菜单 SQL 里写入的备注（标记来源，便于排查）</summary>
    public const string MenuRemark = "代码生成器生成";

    // ==========================================================================
    // 八、路径函数（唯一真源：Engine 生成文件、README 文件清单都调这里）
    // ==========================================================================

    /// <summary>后端模块目录（PascalCase：basic -> Basic，与项目现有目录一致）</summary>
    private static string ModulePascal(WmsCodeGenTable table) => WmsCodeGenNaming.ToPascal(table.ModuleName);

    /// <summary>前端页面目录名（去 Wms 前缀转 camel：WmsInboundOrder -> inboundOrder）</summary>
    public static string ViewFolder(WmsCodeGenTable table) => WmsCodeGenNaming.ToViewFolder(table.ClassName);

    /// <summary>实体文件：Entity/{Module}/{类名}.cs</summary>
    public static string EntityPath(WmsCodeGenTable table) =>
        $"{BackendRoot}/{EntityFolder}/{ModulePascal(table)}/{table.ClassName}.cs";

    /// <summary>服务文件：Service/{Module}/{类名}/{类名}Service.cs</summary>
    public static string ServicePath(WmsCodeGenTable table) =>
        $"{BackendRoot}/{ServiceFolder}/{ModulePascal(table)}/{table.ClassName}/{table.ClassName}Service.cs";

    /// <summary>Dao 文件（suffix 取 PageInput / Vo）：Service/{Module}/{类名}/Dao/{类名}{suffix}.cs</summary>
    public static string DaoPath(WmsCodeGenTable table, string suffix) =>
        $"{BackendRoot}/{ServiceFolder}/{ModulePascal(table)}/{table.ClassName}/{DaoFolder}/{table.ClassName}{suffix}.cs";

    /// <summary>前端接口文件：Web/src/api/wms/{camel}.ts</summary>
    public static string ApiPath(WmsCodeGenTable table) =>
        $"{ApiFolder}/{WmsCodeGenNaming.ToCamel(table.ClassName)}.ts";

    /// <summary>前端列表页：Web/src/views/wms/{模块}/{页面目录}/index.vue</summary>
    public static string ViewIndexPath(WmsCodeGenTable table) =>
        $"{ViewRoot}/{table.ModuleName}/{ViewFolder(table)}/index.vue";

    /// <summary>前端编辑弹窗：Web/src/views/wms/{模块}/{页面目录}/component/edit{类名}.vue</summary>
    public static string ViewEditPath(WmsCodeGenTable table) =>
        $"{ViewRoot}/{table.ModuleName}/{ViewFolder(table)}/component/edit{table.ClassName}.vue";

    /// <summary>菜单 SQL：sql/{表名}.menu.sql</summary>
    public static string MenuSqlPath(WmsCodeGenTable table) => $"{SqlFolder}/{table.TableName}.menu.sql";

    /// <summary>说明文档：README-{类名}.md（ZIP 根目录）</summary>
    public static string ReadmePath(WmsCodeGenTable table) => $"README-{table.ClassName}.md";

    /// <summary>前端页面路由（菜单 Path / Component 共用）：/wms/{模块}/{页面目录}</summary>
    public static string PageRoute(WmsCodeGenTable table) => $"/wms/{table.ModuleName}/{ViewFolder(table)}";
}
