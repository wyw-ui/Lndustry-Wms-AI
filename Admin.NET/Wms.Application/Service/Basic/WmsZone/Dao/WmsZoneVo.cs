namespace Wms.Application;

/// <summary>
/// WmsZoneVo —— WmsZone 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsZoneVo
{

    /// <summary>所属仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>库区名称</summary>
    public string Name { get; set; } = "";

    /// <summary>库区编码（唯一，如 Q-A01）</summary>
    public string Code { get; set; } = "";

    /// <summary>库区类型</summary>
    public WmsZoneTypeEnum Type { get; set; } = WmsZoneTypeEnum.Storage;

    /// <summary>排序</summary>
    public int OrderNo { get; set; } = 100;

    /// <summary>备注</summary>
    public string Remark { get; set; } = "";

    /// <summary>状态</summary>
    public StatusEnum Status { get; set; } = StatusEnum.Enable;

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
