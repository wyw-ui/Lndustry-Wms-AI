namespace Wms.Application;

/// <summary>
/// WmsInventorySnVo —— 库存序列号台账的返回视图对象（接口不直接返回实体）
/// </summary>
public class WmsInventorySnVo
{
    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次号（非批次物料为空串）</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>序列号</summary>
    public string SnCode { get; set; } = "";

    /// <summary>状态（1在库 2已出库）</summary>
    public WmsInventorySnStatusEnum Status { get; set; }

    /// <summary>入库单Id</summary>
    public long? InboundOrderId { get; set; }

    /// <summary>入库单号</summary>
    public string InboundOrderNo { get; set; } = "";

    /// <summary>入库时间</summary>
    public DateTime? InboundTime { get; set; }

    /// <summary>出库单号</summary>
    public string OutboundOrderNo { get; set; } = "";

    /// <summary>出库时间</summary>
    public DateTime? OutboundTime { get; set; }

    /// <summary>备注</summary>
    public string Remark { get; set; } = "";

    // ===== 审计字段（与 EntityBase 对齐） =====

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
