namespace Wms.Application;

/// <summary>
/// WmsQcOrderVo —— WmsQcOrder 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsQcOrderVo
{

    /// <summary>质检单号</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>入库单Id</summary>
    public long InboundOrderId { get; set; }

    /// <summary>入库单号（冗余）</summary>
    public string InboundOrderNo { get; set; } = "";

    /// <summary>收货仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>质检员用户Id（原型：分配）</summary>
    public long? InspectorUserId { get; set; }

    /// <summary>质检员姓名</summary>
    public string InspectorUserName { get; set; } = "";

    /// <summary>质检结果（明细全部提交后汇总得出）</summary>
    public WmsQcResultEnum? Result { get; set; }

    /// <summary>不合格处理方式</summary>
    public WmsDefectHandleEnum? DefectHandle { get; set; }

    /// <summary>状态</summary>
    public WmsQcStatusEnum Status { get; set; } = WmsQcStatusEnum.Waiting;

    /// <summary>质检时间</summary>
    public DateTime? QcTime { get; set; }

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
