namespace Wms.Application;

/// <summary>
/// WmsLocationReservationVo —— 库位预占用返回视图对象（接口不直接返回实体）
/// 字段与 wms_location_reservation 一一对应；审计字段沿用框架命名（CreateUserId 对应库内 created_by）。
/// </summary>
public class WmsLocationReservationVo
{
    /// <summary>主键Id</summary>
    public long Id { get; set; }

    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>占用任务Id</summary>
    public long TaskId { get; set; }

    /// <summary>任务号（冗余，便于排查）</summary>
    public string? TaskNo { get; set; }

    /// <summary>占用类型：Inbound/Outbound/Move/Count</summary>
    public string ReserveType { get; set; } = "";

    /// <summary>预占数量（出库=预占件数，入库=占用容量）</summary>
    public decimal ReservedQty { get; set; }

    /// <summary>状态：0预占 1已消耗 2已释放 3已过期</summary>
    public WmsLocationReserveStatusEnum Status { get; set; }

    /// <summary>预占过期时间（为空表示不自动过期）</summary>
    public DateTime? ExpireTime { get; set; }

    /// <summary>实际释放时间</summary>
    public DateTime? ReleasedTime { get; set; }

    /// <summary>创建人Id（库内列 created_by）</summary>
    public long? CreateUserId { get; set; }

    /// <summary>创建时间（库内列 created_time）</summary>
    public DateTime CreateTime { get; set; }

    /// <summary>更新时间（库内列 updated_time）</summary>
    public DateTime UpdateTime { get; set; }

    /// <summary>备注</summary>
    public string? Remark { get; set; }
}
