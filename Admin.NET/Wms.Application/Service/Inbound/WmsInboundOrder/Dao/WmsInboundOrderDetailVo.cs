namespace Wms.Application;

/// <summary>
/// WmsInboundOrderDetailVo —— WmsInboundOrderDetail 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsInboundOrderDetailVo
{

    /// <summary>入库单Id</summary>
    public long OrderId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>应收数量（来自预约单预期数量）</summary>
    public decimal ExpectQty { get; set; }

    /// <summary>实收数量（收货作业逐条录入）</summary>
    public decimal RecvQty { get; set; }

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>生产日期</summary>
    public DateTime? ProductionDate { get; set; }

    /// <summary>有效期至</summary>
    public DateTime? ExpireDate { get; set; }

    /// <summary>容器编码（组托后填写，空表示散件暂存）</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>收货暂存库位Id（货先落到暂存位，上架时再移到存储位）</summary>
    public long? SourceLocationId { get; set; }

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
