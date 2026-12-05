namespace Wms.Application;

/// <summary>
/// WmsAisleVo —— WmsAisle 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsAisleVo
{
    /// <summary>所属仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>巷道编码（仓库内唯一，如 A01）</summary>
    public string Code { get; set; } = "";

    /// <summary>巷道名称</summary>
    public string Name { get; set; } = "";

    /// <summary>仓库平面图 X 坐标（排/行号，可选）</summary>
    public int? RowNo { get; set; }

    /// <summary>仓库平面图 Y 坐标（列号，可选）</summary>
    public int? ColNo { get; set; }

    /// <summary>绑定的堆垛机设备Id（可选）</summary>
    public long? StackerDeviceId { get; set; }

    /// <summary>关联排号：指向同仓库另一条巷道的排号（可选）</summary>
    public int? RelatedRowNo { get; set; }

    /// <summary>巷道长度（米，可选）</summary>
    public decimal? Length { get; set; }

    /// <summary>巷道宽度（米，可选）</summary>
    public decimal? Width { get; set; }

    /// <summary>状态：1启用 0停用</summary>
    public WmsAisleStatusEnum Status { get; set; } = WmsAisleStatusEnum.Enable;

    /// <summary>备注</summary>
    public string? Remark { get; set; }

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
