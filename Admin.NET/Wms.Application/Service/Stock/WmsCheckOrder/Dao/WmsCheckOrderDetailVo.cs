namespace Wms.Application;

/// <summary>
/// WmsCheckOrderDetailVo —— WmsCheckOrderDetail 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsCheckOrderDetailVo
{

    /// <summary>盘点单Id</summary>
    public long CheckOrderId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>库位编码（冗余）</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>容器编码</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>账面数量（生成盘点明细时快照）</summary>
    public decimal BookQty { get; set; }

    /// <summary>实盘数量（盘点执行时录入；为空表示尚未盘点）</summary>
    public decimal? RealQty { get; set; }

    /// <summary>差异数量 = 实盘 - 账面（计算列，不落库）</summary>
    public decimal DiffQty => (RealQty ?? 0) - BookQty;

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
