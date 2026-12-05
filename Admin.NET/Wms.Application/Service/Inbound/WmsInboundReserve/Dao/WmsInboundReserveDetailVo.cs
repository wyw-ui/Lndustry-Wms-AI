namespace Wms.Application;

/// <summary>
/// WmsInboundReserveDetailVo —— WmsInboundReserveDetail 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsInboundReserveDetailVo
{

    /// <summary>预约单Id</summary>
    public long ReserveId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>预期数量</summary>
    public decimal ExpectQty { get; set; }

    // 预约明细不返回批次号（批次在「开始入库」转入库单时生成）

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
