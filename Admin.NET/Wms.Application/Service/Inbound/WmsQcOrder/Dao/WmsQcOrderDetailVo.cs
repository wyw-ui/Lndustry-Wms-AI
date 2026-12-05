namespace Wms.Application;

/// <summary>
/// WmsQcOrderDetailVo —— WmsQcOrderDetail 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsQcOrderDetailVo
{

    /// <summary>质检单Id</summary>
    public long QcOrderId { get; set; }

    /// <summary>入库单明细Id（回溯到具体收货行）</summary>
    public long InboundOrderDetailId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>送检数量（=  实收数量）</summary>
    public decimal SendQty { get; set; }

    /// <summary>合格数量</summary>
    public decimal PassQty { get; set; }

    /// <summary>不合格数量</summary>
    public decimal FailQty { get; set; }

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
