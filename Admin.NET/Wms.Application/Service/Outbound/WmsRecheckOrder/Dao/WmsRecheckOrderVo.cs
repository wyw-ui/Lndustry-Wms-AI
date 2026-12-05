namespace Wms.Application;

/// <summary>
/// WmsRecheckOrderVo —— WmsRecheckOrder 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsRecheckOrderVo
{

    /// <summary>复核单号</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>出库订单Id</summary>
    public long OutboundOrderId { get; set; }

    /// <summary>出库订单号（冗余）</summary>
    public string OutboundOrderNo { get; set; } = "";

    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>复核员用户Id</summary>
    public long? CheckerUserId { get; set; }

    /// <summary>复核员姓名</summary>
    public string CheckerUserName { get; set; } = "";

    /// <summary>包裹数量（录入打包信息）</summary>
    public int PackageCount { get; set; }

    /// <summary>总重量(kg)</summary>
    public decimal TotalWeight { get; set; }

    /// <summary>物流方式（快递/自提/专线…自由文本，后续可抽成字典）</summary>
    public string ExpressType { get; set; } = "";

    /// <summary>物流单号</summary>
    public string ExpressNo { get; set; } = "";

    /// <summary>状态</summary>
    public WmsRecheckStatusEnum Status { get; set; } = WmsRecheckStatusEnum.Waiting;

    /// <summary>出库时间（确认正式出库）</summary>
    public DateTime? ShipTime { get; set; }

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
