namespace Wms.Application;

/// <summary>
/// 自动成波追加订单入参（内部 DTO，仅供 WmsWaveService.AppendToWave 使用）。
/// 不暴露给前端：自动服务按策略命中现有自动波次后直接调用。
/// </summary>
public class AppendWaveInput
{
    /// <summary>目标波次Id：必须是自动成波、待拣货、未下发、未删除的波次</summary>
    public long WaveId { get; set; }

    /// <summary>要追加的出库订单Id集合：必须已审核、未挂波次，且与波次同仓库</summary>
    public List<long> OrderIds { get; set; } = new();
}
