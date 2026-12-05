namespace Wms.Application;

/// <summary>
/// WmsMovementOrderDetailVo —— WmsMovementOrderDetail 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsMovementOrderDetailVo
{

    /// <summary>操作单Id</summary>
    public long OrderId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>容器编码</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>库位Id（移库=源库位；冻结/损益=所在库位）</summary>
    public long LocationId { get; set; }

    /// <summary>目标库位Id（仅移库/调拨使用）</summary>
    public long? TargetLocationId { get; set; }

    /// <summary>数量（移库/调拨=移动数量；冻结/解冻=冻结数量；损益=调整后实盘数量与账面的差额）</summary>
    public decimal Qty { get; set; }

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
