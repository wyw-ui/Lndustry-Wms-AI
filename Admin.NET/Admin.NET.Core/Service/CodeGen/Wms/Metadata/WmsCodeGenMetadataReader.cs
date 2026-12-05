using Microsoft.Extensions.Options;

namespace Admin.NET.Core.Service;

// ============================================================================
// 代码生成器 · 数据库元数据读取
//
// 职责：只和 SqlSugar 的 DbMaintenance 打交道，把「表/列」读成生成器需要的元数据。
// 不参与命名推导、不参与模板渲染，保证数据库差异被限制在这一层。
// ============================================================================

/// <summary>数据库元数据读取器</summary>
public class WmsCodeGenMetadataReader : ITransient
{
    private readonly ISqlSugarClient _db;
    private readonly DbConnectionOptions _dbOptions;
    private readonly IConfiguration _configuration;

    public WmsCodeGenMetadataReader(ISqlSugarClient db, IOptions<DbConnectionOptions> dbOptions, IConfiguration configuration)
    {
        _db = db;
        _dbOptions = dbOptions.Value;
        _configuration = configuration;
        DefaultConfigId = ResolveDefaultConfigId();
    }

    /// <summary>默认 WMS 业务库连接标识（优先读取配置，其次按连接名称识别）</summary>
    public string DefaultConfigId { get; }

    /// <summary>可选择的数据库连接</summary>
    public List<WmsCodeGenDbOption> GetDbList()
    {
        return _dbOptions.ConnectionConfigs
            // WMS 业务库放在第一位，导入弹窗默认选中它
            .OrderByDescending(u => u.ConfigId.ToString() == DefaultConfigId)
            .Select(u => new WmsCodeGenDbOption
            {
                ConfigId = u.ConfigId.ToString(),
                DbNickName = u.DbNickName,
                DbType = u.DbType.ToString()
            })
            .ToList();
    }

    /// <summary>读取数据库表列表</summary>
    public List<WmsCodeGenTableOption> GetTableList(string configId, string keyword)
    {
        var provider = GetProvider(configId);
        return provider.DbMaintenance.GetTableInfoList(false)
            .Where(u => string.IsNullOrWhiteSpace(keyword)
                || u.Name.Contains(keyword, StringComparison.OrdinalIgnoreCase)
                || (u.Description ?? string.Empty).Contains(keyword, StringComparison.OrdinalIgnoreCase))
            .OrderBy(u => u.Name)
            .Select(u => new WmsCodeGenTableOption
            {
                ConfigId = configId,
                TableName = u.Name,
                TableComment = u.Description ?? string.Empty,
                ClassName = ToClassName(u.Name)
            })
            .ToList();
    }

    /// <summary>读取表 + 字段元数据；表不存在时抛出业务异常</summary>
    public (DbTableInfo Table, List<DbColumnInfo> Columns) GetTable(string configId, string tableName)
    {
        var provider = GetProvider(configId);
        var table = provider.DbMaintenance.GetTableInfoList(false)
            .FirstOrDefault(u => string.Equals(u.Name, tableName, StringComparison.OrdinalIgnoreCase))
            ?? throw Oops.Oh($"数据库表不存在：{tableName}");

        var columns = provider.DbMaintenance.GetColumnInfosByTableName(table.Name, false);
        return (table, columns);
    }

    private ISqlSugarClient GetProvider(string configId)
    {
        configId = string.IsNullOrWhiteSpace(configId) ? DefaultConfigId : configId;
        if (string.IsNullOrWhiteSpace(configId))
            throw Oops.Oh("未配置可用的数据库连接");
        if (_dbOptions.ConnectionConfigs.All(u => u.ConfigId.ToString() != configId))
            throw Oops.Oh($"数据库连接不存在：{configId}");

        return _db.AsTenant().GetConnectionScope(configId);
    }

    /// <summary>从 Configuration 解析默认连接：先读 DbConnection:WmsConfigId，再按连接名称兜底</summary>
    private string ResolveDefaultConfigId()
    {
        var configured = _configuration["DbConnection:WmsConfigId"];
        if (!string.IsNullOrWhiteSpace(configured)) return configured.Trim();

        var wms = _dbOptions.ConnectionConfigs.FirstOrDefault(u =>
            !string.IsNullOrWhiteSpace(u.DbNickName) && u.DbNickName.Contains("WMS", StringComparison.OrdinalIgnoreCase));
        return (wms ?? _dbOptions.ConnectionConfigs.FirstOrDefault())?.ConfigId.ToString();
    }

    /// <summary>表名转实体类名（统一走 WmsCodeGenNaming，保证与配置工厂推导结果一致）</summary>
    private static string ToClassName(string tableName) => WmsCodeGenNaming.ToEntityClassName(tableName);
}
