// Admin.NET Admin.NET 项目的版权、商标、专利和其他相关权利均受相应法律法规的保护。使用本项目应遵守相关法律法规和许可证的要求。
//
// 本项目主要遵循 MIT 许可证和 Apache 许可证（版本 2.0）进行分发和使用。许可证位于源代码树根目录中的 LICENSE-MIT 和 LICENSE-APACHE 文件。
//
// 

using AspNetCoreRateLimit;
using Microsoft.AspNetCore.Builder;

namespace Admin.NET.Core;

/// <summary>
/// 配置中间件扩展
/// </summary>
public static class UseApplicationBuilder
{
    // 配置限流中间件策略
    public static void UsePolicyRateLimit(this IApplicationBuilder app)
    {
        var ipPolicyStore = app.ApplicationServices.GetRequiredService<IIpPolicyStore>();
        ipPolicyStore.SeedAsync().GetAwaiter().GetResult();

        var clientPolicyStore = app.ApplicationServices.GetRequiredService<IClientPolicyStore>();
        clientPolicyStore.SeedAsync().GetAwaiter().GetResult();
    }
}