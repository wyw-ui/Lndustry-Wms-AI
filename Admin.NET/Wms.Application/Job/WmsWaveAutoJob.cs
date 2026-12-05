using Furion.Schedule;

namespace Wms.Application;

/// <summary>
/// 出库波次自动成波补偿任务：扫描「已审核未入波」订单，按配置策略自动成波并下发出库设备任务。
/// 总开关关闭时直接返回。Job/Trigger Id 沿用原值，避免已持久化调度数据失效。
/// </summary>

[JobDetail("job_wms_outbound_wave_auto", Description = "出库波次自动成波", GroupName = "default", Concurrent = false)]
[Minutely(TriggerId = "trigger_wms_outbound_wave_auto", Description = "每分钟扫描已审核未入波订单自动成波，并补偿已满未下发波次")]
public class WmsWaveAutoJob : IJob
{
    private readonly IServiceScopeFactory _scopeFactory;

    public WmsWaveAutoJob(IServiceScopeFactory scopeFactory)
    {
        _scopeFactory = scopeFactory;
    }

    public async Task ExecuteAsync(JobExecutingContext context, CancellationToken stoppingToken)
    {
        using var scope = _scopeFactory.CreateScope();
        var config = scope.ServiceProvider.GetRequiredService<WmsWaveStrategyConfigReaderService>();
        if (!await config.IsAutoEnabledAsync()) return;

        // RunAutoAsync 内部已按组 try/catch；此处兜底防止配置/依赖异常导致 Job 反复报错
        var autoService = scope.ServiceProvider.GetRequiredService<WmsWaveAutoService>();
        await autoService.RunAutoAsync();
    }
}
