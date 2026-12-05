namespace Wms.Application;

/// <summary>
/// WmsDeviceVo —— 立库 WCS 设备档案的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsDeviceVo
{
    /// <summary>设备编码（唯一）</summary>
    public string DeviceCode { get; set; } = "";

    /// <summary>设备名称</summary>
    public string DeviceName { get; set; } = "";

    /// <summary>设备类型（1堆垛机/2穿梭车/3输送线/4升降机/5扫码设备）</summary>
    public WmsDeviceTypeEnum DeviceType { get; set; } = WmsDeviceTypeEnum.Stacker;

    /// <summary>所属仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>状态（0停用/1正常/2故障/3维护中）</summary>
    public WmsDeviceStatusEnum Status { get; set; } = WmsDeviceStatusEnum.Normal;

    /// <summary>维保周期（天）</summary>
    public int? MaintainCycle { get; set; }

    /// <summary>上次维保时间</summary>
    public DateTime? LastMaintainTime { get; set; }

    /// <summary>提醒天数（维保到期日 ≤ 今天 + 提醒天数 时标记设备待维护）</summary>
    public int? NextMaintainTime { get; set; }

    /// <summary>设备通讯IP</summary>
    public string? DeviceIp { get; set; }

    /// <summary>通讯端口</summary>
    public int? Port { get; set; }

    /// <summary>通讯协议（OPC UA/TCP/Modbus）</summary>
    public string? ProtocolType { get; set; }

    /// <summary>前X坐标（用于匹配算法计算距离最近设备）</summary>
    public int? CurrentX { get; set; }

    /// <summary>当前Y坐标</summary>
    public int? CurrentY { get; set; }

    /// <summary>当前Z坐标</summary>
    public int? CurrentZ { get; set; }

    /// <summary>设备优先级（避让算法用，越小越优先）</summary>
    public int? Priority { get; set; }

    // ===== 审计字段（与 EntityBase 对齐，保证前端既有字段不变） =====

    /// <summary>主键Id</summary>
    public long Id { get; set; }

    /// <summary>创建时间</summary>
    public DateTime CreateTime { get; set; }

    /// <summary>更新时间</summary>
    public DateTime? UpdateTime { get; set; }

    /// <summary>创建者Id</summary>
    public long? CreateUserId { get; set; }

    /// <summary>创建者姓名</summary>
    public string? CreateUserName { get; set; }

    /// <summary>修改者Id</summary>
    public long? UpdateUserId { get; set; }

    /// <summary>修改者姓名</summary>
    public string? UpdateUserName { get; set; }
}
