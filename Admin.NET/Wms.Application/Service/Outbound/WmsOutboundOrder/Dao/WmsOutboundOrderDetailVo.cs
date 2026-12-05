namespace Wms.Application;

/// <summary>
/// WmsOutboundOrderDetailVo —— WmsOutboundOrderDetail 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsOutboundOrderDetailVo
{

    /// <summary>出库订单Id</summary>
    public long OrderId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>应收数量（预约数量）</summary>
    public decimal ExpectQty { get; set; }

    /// <summary>已拣数量（拣货任务提交后累加）</summary>
    public decimal PickedQty { get; set; }

    /// <summary>已复核数量（复核包装录入后累加）</summary>
    public decimal RecheckQty { get; set; }

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>备注</summary>
    public string Remark { get; set; } = "";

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
