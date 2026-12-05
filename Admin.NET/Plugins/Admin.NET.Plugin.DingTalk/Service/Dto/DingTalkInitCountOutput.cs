// Admin.NET Admin.NET 项目的版权、商标、专利和其他相关权利均受相应法律法规的保护。使用本项目应遵守相关法律法规和许可证的要求。
//
// 本项目主要遵循 MIT 许可证和 Apache 许可证（版本 2.0）进行分发和使用。许可证位于源代码树根目录中的 LICENSE-MIT 和 LICENSE-APACHE 文件。
//
// 

namespace Admin.NET.Plugin.DingTalk;

/// <summary>
/// 通用初始化对账结果（新增/更新/删除数量）
/// </summary>
public class DingTalkInitCountOutput
{
    /// <summary>
    /// 新增数量
    /// </summary>
    public int Inserted { get; set; }

    /// <summary>
    /// 更新数量
    /// </summary>
    public int Updated { get; set; }

    /// <summary>
    /// 删除数量
    /// </summary>
    public int Deleted { get; set; }
}
