namespace Wms.Application;

/// <summary>库位分页入参</summary>
public class WmsLocationPageInput : WmsPageInput
{
    /// <summary>物理巷道Id</summary>
    public long? AisleId { get; set; }

    /// <summary>库区Id（可空）</summary>
    public long? ZoneId { get; set; }

    /// <summary>库位类型（PALLET/BOX/FLOOR/PICK 字符串契约值，见 WmsLocationType）</summary>
    public string? LocationType { get; set; }

    /// <summary>库位状态（AVAILABLE/DISABLED/LOCKED 字符串契约值，见 WmsLocationStatus；
    /// 基类已不放 Status，此处为唯一声明，见 WmsPageInput 注释）</summary>
    public string? Status { get; set; }

    /// <summary>只返回无托盘库位（false/不传 = 不按有无托盘筛选；口径：wms_container.current_location_id 未指向该库位）</summary>
    public bool OnlyNoPallet { get; set; }
}
