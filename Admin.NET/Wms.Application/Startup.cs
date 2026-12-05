using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;

namespace Wms.Application;

/// <summary>
/// WMS 应用层启动配置
/// 说明：Furion 会按 <see cref="AppStartupAttribute"/> 的 Order 自动依次调用，
/// 这里目前没有额外的依赖注入/中间件，保留骨架便于后续扩展（如 WMS 专有配置、后台任务等）。
/// </summary>
[AppStartup(110)]
public class Startup : AppStartup
{
    public void ConfigureServices(IServiceCollection services)
    {
    }

    public void Configure(IApplicationBuilder app, IWebHostEnvironment env)
    {
    }
}
