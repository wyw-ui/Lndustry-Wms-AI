namespace Admin.NET.Core.Service;

// ============================================================================
// WMS 代码生成器 · API 服务
//
// 只做「参数校验 + 编排」：
//   元数据读取 -> WmsCodeGenMetadataReader
//   默认配置   -> WmsCodeGenModelFactory
//   代码渲染   -> WmsCodeGenEngine
//   打包下载   -> WmsCodeGenEngine
// ============================================================================

/// <summary>
/// WMS 代码生成器服务
/// 路由前缀：/api/wmsCodeGen
/// </summary>
[ApiDescriptionSettings(Order = 271)]
public class WmsCodeGenService : IDynamicApiController, ITransient
{
    private readonly WmsCodeGenMetadataReader _metadataReader;
    private readonly WmsCodeGenEngine _engine;

    public WmsCodeGenService(WmsCodeGenMetadataReader metadataReader, WmsCodeGenEngine engine)
    {
        _metadataReader = metadataReader;
        _engine = engine;
    }

    /// <summary>获取可选择的数据库连接（WMS 业务库排第一，导入弹窗默认选中）</summary>
    [DisplayName("获取数据库连接")]
    public List<WmsCodeGenDbOption> GetDbList() => _metadataReader.GetDbList();

    /// <summary>
    /// 获取生成器可选项（模块 / 控件 / 查询方式）。
    /// 原理：这些下拉清单原来前后端各写一份，改选项要改两处；现在后端单一来源，
    /// 前端打开配置弹窗时拉取，保证「配置页能选的」=「生成器认识的」。
    /// </summary>
    [DisplayName("获取生成器可选项")]
    public WmsCodeGenOptionsOutput GetOptions() => new()
    {
        Modules = WmsCodeGenConst.Modules
            .Select(u => new WmsCodeGenOptionItem { Value = u, Label = u })
            .ToList(),
        HtmlTypes = WmsCodeGenConst.HtmlTypes
            .Select(u => new WmsCodeGenOptionItem { Value = u.Value, Label = u.Label })
            .ToList(),
        QueryTypes = WmsCodeGenConst.QueryTypes
            .Select(u => new WmsCodeGenOptionItem { Value = u.Value, Label = u.Label })
            .ToList(),
    };

    /// <summary>获取数据库表列表（keyword 按表名/表注释模糊匹配）</summary>
    [DisplayName("获取数据库表列表")]
    public List<WmsCodeGenTableOption> GetTableList([FromQuery] string keyword = null, [FromQuery] string configId = null)
    {
        return _metadataReader.GetTableList(
            string.IsNullOrWhiteSpace(configId) ? _metadataReader.DefaultConfigId : configId,
            keyword);
    }

    /// <summary>
    /// 导入表结构（读取数据库元数据并生成默认配置）。
    /// 原理：每张表走 MetadataReader 读原始列 → ModelFactory 推导默认配置（类型映射/开关/控件），
    /// 推导结果只是默认值，前端可在配置弹窗逐项改；表数量做上限防止一次拉全库。
    /// </summary>
    [HttpPost]
    [DisplayName("导入表结构")]
    public List<WmsCodeGenTable> Import(WmsCodeGenImportInput input)
    {
        if (input?.TableNames == null || input.TableNames.Count == 0)
            throw Oops.Oh("请先选择要导入的表");
        if (input.TableNames.Count > WmsCodeGenConst.MaxImportTables)
            throw Oops.Oh($"一次最多导入 {WmsCodeGenConst.MaxImportTables} 张表");

        var configId = string.IsNullOrWhiteSpace(input.ConfigId) ? _metadataReader.DefaultConfigId : input.ConfigId;
        return input.TableNames
            .Where(u => !string.IsNullOrWhiteSpace(u))
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .Select(tableName =>
            {
                var (table, columns) = _metadataReader.GetTable(configId, tableName);
                return WmsCodeGenModelFactory.Create(configId, table, columns);
            })
            .ToList();
    }

    /// <summary>预览代码（渲染全部模板，返回文件清单，不落盘不打包）</summary>
    [HttpPost]
    [DisplayName("预览代码")]
    public List<WmsCodeGenFile> Preview(WmsCodeGenTable input)
    {
        if (input == null) throw Oops.Oh("生成配置不能为空");
        return _engine.Generate(input);
    }

    /// <summary>下载代码 ZIP（多张表打包，内存流直出，服务端不产生临时文件）</summary>
    [HttpPost, NonUnify]
    [DisplayName("下载代码ZIP")]
    public IActionResult Download(WmsCodeGenDownloadInput input)
    {
        var (bytes, fileName) = _engine.ToZip(input?.Tables);
        return new FileContentResult(bytes, "application/zip") { FileDownloadName = fileName };
    }
}
