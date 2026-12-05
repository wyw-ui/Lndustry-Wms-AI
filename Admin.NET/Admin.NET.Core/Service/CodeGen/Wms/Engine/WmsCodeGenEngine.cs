using System.IO.Compression;
using System.Text;

namespace Admin.NET.Core.Service;

// ============================================================================
// 代码生成器 · 渲染/打包引擎
//
// 职责：
//   1. 校验并规范化前端提交的配置；
//   2. 调用各模板生成文件；
//   3. 把文件列表打成 ZIP（不落盘，直接返回字节流）。
// 模板只负责「长什么样」，路径与打包规则集中在这里。
// ============================================================================

/// <summary>代码生成引擎</summary>
public class WmsCodeGenEngine : ITransient
{
    /// <summary>
    /// 生成单张表的全部文件（内存态，不落盘）。
    /// 原理：先 Normalize 校验/补齐前端提交的配置，再按「一个产物一个模板方法」渲染；
    /// 文件路径统一取自 WmsCodeGenConst 的路径函数，保证 ZIP 结构与 README 清单一致。
    /// 产物固定 9 个：4 后端（Entity/Service/PageInput/Vo）+ 3 前端（api/index/edit）+ 1 SQL + 1 README。
    /// </summary>
    public List<WmsCodeGenFile> Generate(WmsCodeGenTable table)
    {
        table = Normalize(table);

        return new List<WmsCodeGenFile>
        {
            File(WmsCodeGenConst.EntityPath(table), "csharp", WmsCodeGenBackendTemplates.Entity(table)),
            File(WmsCodeGenConst.ServicePath(table), "csharp", WmsCodeGenBackendTemplates.Service(table)),
            File(WmsCodeGenConst.DaoPath(table, "PageInput"), "csharp", WmsCodeGenBackendTemplates.PageInput(table)),
            File(WmsCodeGenConst.DaoPath(table, "Vo"), "csharp", WmsCodeGenBackendTemplates.Vo(table)),
            File(WmsCodeGenConst.ApiPath(table), "typescript", WmsCodeGenFrontendTemplates.Api(table)),
            File(WmsCodeGenConst.ViewIndexPath(table), "html", WmsCodeGenFrontendTemplates.Index(table)),
            File(WmsCodeGenConst.ViewEditPath(table), "html", WmsCodeGenFrontendTemplates.EditDialog(table)),
            File(WmsCodeGenConst.MenuSqlPath(table), "sql", WmsCodeGenSqlTemplates.MenuSql(table)),
            File(WmsCodeGenConst.ReadmePath(table), "markdown", WmsCodeGenSqlTemplates.Readme(table))
        };
    }

    /// <summary>多张表打包为 ZIP（内存流，不产生临时文件）</summary>
    public (byte[] Bytes, string FileName) ToZip(IEnumerable<WmsCodeGenTable> tables)
    {
        var list = (tables ?? Enumerable.Empty<WmsCodeGenTable>()).ToList();
        if (list.Count == 0) throw Oops.Oh("请先导入要生成的表");

        var classNames = list.Select(u => u.ClassName).Where(u => !string.IsNullOrWhiteSpace(u)).ToList();
        if (classNames.Count != classNames.Distinct(StringComparer.OrdinalIgnoreCase).Count())
            throw Oops.Oh("存在重复的类名，请先修改后再下载");

        using var stream = new MemoryStream();
        using (var zip = new ZipArchive(stream, ZipArchiveMode.Create, true, Encoding.UTF8))
        {
            foreach (var table in list)
            {
                foreach (var file in Generate(table))
                {
                    var entry = zip.CreateEntry(file.Path, CompressionLevel.Optimal);
                    using var writer = new StreamWriter(entry.Open(), new UTF8Encoding(false));
                    writer.Write(file.Content);
                }
            }
        }

        return (stream.ToArray(), $"{WmsCodeGenConst.ZipFileNamePrefix}{DateTime.Now:yyyyMMddHHmmss}.zip");
    }

    /// <summary>
    /// 校验并补齐配置，避免前端传入空值/非法路径。
    /// 原理：这是生成前的唯一闸门——表名/类名/模块走白名单正则（防 ZIP 路径穿越），
    /// 类型走 AllowedCSharpTypes 白名单（防拼错类型生成编译不过的代码），
    /// 缺省的业务名/基类/作者/图标在这里兜底，模板拿到的一定是「可直接渲染」的配置。
    /// 注意：基类与服务基类按表是否有 is_delete 强制推导，前端传入会被覆盖——
    ///       软删表必须配 WmsCrudService（走逻辑删除），否则删除接口行为与实体基类不一致。
    /// </summary>
    private static WmsCodeGenTable Normalize(WmsCodeGenTable table)
    {
        if (table == null) throw Oops.Oh("生成配置不能为空");
        if (string.IsNullOrWhiteSpace(table.TableName)) throw Oops.Oh("表名不能为空");
        if (!WmsCodeGenNaming.IsValidTableName(table.TableName)) throw Oops.Oh($"表名不合法：{table.TableName}");
        if (!WmsCodeGenNaming.IsValidIdentifier(table.ClassName)) throw Oops.Oh($"类名不是合法的 C# 标识符：{table.ClassName}");
        if (string.IsNullOrWhiteSpace(table.ModuleName)) table.ModuleName = WmsCodeGenConst.DefaultModule;
        if (!WmsCodeGenConst.Modules.Contains(table.ModuleName, StringComparer.OrdinalIgnoreCase))
            throw Oops.Oh($"模块目录不合法：{table.ModuleName}（可选：{string.Join("/", WmsCodeGenConst.Modules)}）");
        table.ModuleName = table.ModuleName.ToLowerInvariant();
        if (table.Columns == null || table.Columns.Count == 0) throw Oops.Oh("表字段不能为空");

        table.BusinessName = string.IsNullOrWhiteSpace(table.BusinessName) ? table.ClassName : table.BusinessName.Trim();
        table.AuthorName = string.IsNullOrWhiteSpace(table.AuthorName) ? WmsCodeGenConst.DefaultAuthor : table.AuthorName.Trim();
        table.Icon = string.IsNullOrWhiteSpace(table.Icon) ? WmsCodeGenConst.DefaultIcon : table.Icon.Trim();
        if (table.MenuParentId < 0) table.MenuParentId = 0;
        table.BaseClass = table.BaseClass == WmsCodeGenConst.SoftBaseClass ? WmsCodeGenConst.SoftBaseClass : WmsCodeGenConst.HardBaseClass;
        table.ServiceBase = table.BaseClass == WmsCodeGenConst.SoftBaseClass ? WmsCodeGenConst.SoftServiceBase : WmsCodeGenConst.HardServiceBase;

        foreach (var column in table.Columns)
        {
            if (!WmsCodeGenNaming.IsValidIdentifier(column.PropertyName))
                throw Oops.Oh($"属性名不是合法的 C# 标识符：{column.PropertyName}");
            if (!WmsCodeGenConst.AllowedCSharpTypes.Contains(column.CSharpType))
                throw Oops.Oh($"不支持的 C# 类型：{column.CSharpType}（字段 {column.ColumnName}）");
            if (column.IsAudit || column.IsPrimaryKey) continue;

            column.Label = string.IsNullOrWhiteSpace(column.Label) ? column.PropertyName : column.Label.Trim();
            column.QueryType = column.QueryType == "like" ? "like" : "eq";
            column.HtmlType = string.IsNullOrWhiteSpace(column.HtmlType) ? "input" : column.HtmlType;
            column.DictType = column.DictType?.Trim() ?? string.Empty;
        }

        return table;
    }

    private static WmsCodeGenFile File(string path, string language, string content) => new()
    {
        Path = path,
        Language = language,
        Content = content
    };
}
