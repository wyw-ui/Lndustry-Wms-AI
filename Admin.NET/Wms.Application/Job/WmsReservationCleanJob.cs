using System.Threading;
using Furion.Schedule;
using Microsoft.Extensions.Logging;

namespace Wms.Application;

/// <summary>
/// 库位预占超时清理作业：把已过 expire_time 仍处于「预占」的行置「已过期」。
/// 【为什么需要】设备任务失败/中断后不会自己走到完成收口，预占会一直挂在库位上，
///   而预占参与上架候选与出库货源的排除，僵尸预占会静默缩小可用库位/库存。
/// 【频率】每小时一次；查询侧本身也按 expire_time 实时过滤，
///   作业主要负责落状态留痕，便于任务中心/排查页面看到「已过期」。
/// </summary>
[JobDetail("job_wms_reservation_clean", Description = "清理过期库位预占", GroupName = "default", Concurrent = false)]
[Hourly(TriggerId = "trigger_wms_reservation_clean", Description = "清理过期库位预占")]
public class WmsReservationCleanJob : IJob
{
    private readonly IServiceScopeFactory _scopeFactory;
    private readonly ILogger _logger;

    public WmsReservationCleanJob(IServiceScopeFactory scopeFactory, ILoggerFactory loggerFactory)
    {
        _scopeFactory = scopeFactory;
        _logger = loggerFactory.CreateLogger(CommonConst.SysLogCategoryName);
    }

    public async Task ExecuteAsync(JobExecutingContext context, CancellationToken stoppingToken)
    {
        using var scope = _scopeFactory.CreateScope();
        var reservation = scope.ServiceProvider.GetRequiredService<WmsLocationReservationService>();
        var count = await reservation.ReleaseExpiredAsync();
        if (count > 0) _logger.LogInformation($"【{DateTime.Now}】清理过期库位预占 {count} 条");
    }
}
