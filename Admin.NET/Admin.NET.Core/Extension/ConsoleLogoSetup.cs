// Admin.NET Admin.NET 项目的版权、商标、专利和其他相关权利均受相应法律法规的保护。使用本项目应遵守相关法律法规和许可证的要求。
//
// 本项目主要遵循 MIT 许可证和 Apache 许可证（版本 2.0）进行分发和使用。许可证位于源代码树根目录中的 LICENSE-MIT 和 LICENSE-APACHE 文件。
//
// 

namespace Admin.NET.Core;

/// <summary>
/// 控制台logo
/// </summary>
public static class ConsoleLogoSetup
{
    public static void AddConsoleLogo(this IServiceCollection services)
    {
        Console.ForegroundColor = ConsoleColor.Blue;
        Console.WriteLine(@"
WMS立库管理系统.net-1.0.0
******************************************************************************
*                                                                            *
*                                       o  o                                 *
*               .d888b. db   d8b   db  .d88b.  db      d88888b               *
*               VP  `8D 88   I8I   88 .8P  Y8. 88      88'                   *
*                  odD' 88   I8I   88 88    88 88      88ooo                 *
*                .88'   Y8   I8I   88 88    88 88      88~~~                 *
*               `8b  b. `8b d8'8b d8' `8b  d8' 88booo. 88                    *
*               `Y888P'  `8b8' `8d8'   `Y88P'  Y88888P YP                    *
*                                                                            *
******************************************************************************
                           ::   思迈孚软件   ::
                           -----思迈孚智造-----
****************************************************************************** ");
        Console.ForegroundColor = ConsoleColor.Yellow;
        Console.WriteLine(@"系统启动成功！==========================================================");
    }
}