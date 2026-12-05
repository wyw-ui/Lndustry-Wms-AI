namespace Wms.Application;

/// <summary>库位预占用分页入参（无独立页面，供运维排查与其他服务调试调用）</summary>
public class WmsLocationReservationPageInput : WmsPageInput
{
    /// <summary>库位Id（按库位查当前/历史预占）</summary>
    public long? LocationId { get; set; }

    /// <summary>占用任务Id（按任务查预占/释放记录）</summary>
    public long? TaskId { get; set; }

    /// <summary>占用类型（Inbound/Outbound/Move/Count，见 WmsLocationReserveType）</summary>
    public string? ReserveType { get; set; }

    /// <summary>状态（0预占 1已消耗 2已释放 3已过期）</summary>
    public WmsLocationReserveStatusEnum? Status { get; set; }
}
