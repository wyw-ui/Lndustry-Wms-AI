namespace Wms.Application;

/// <summary>
/// WmsInboundOrderVo —— WmsInboundOrder 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsInboundOrderVo
{

    /// <summary>入库单号</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>来源预约单Id（手工新增时为空）</summary>
    public long? ReserveId { get; set; }

    /// <summary>来源预约单号（冗余，便于列表直接展示）</summary>
    public string ReserveNo { get; set; } = "";

    /// <summary>入库类型</summary>
    public WmsInboundTypeEnum Type { get; set; } = WmsInboundTypeEnum.Purchase;

    /// <summary>来源方名称</summary>
    public string MerchantName { get; set; } = "";

    /// <summary>收货仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>收货员用户Id（原型：分配收货员）</summary>
    public long? ReceiverUserId { get; set; }

    /// <summary>收货员姓名</summary>
    public string ReceiverUserName { get; set; } = "";

    /// <summary>是否需要质检（关闭则收货后直接进入上架环节）</summary>
    public bool NeedQc { get; set; } = true;

    /// <summary>状态</summary>
    public WmsInboundOrderStatusEnum Status { get; set; } = WmsInboundOrderStatusEnum.WaitingReceive;

    /// <summary>开始收货时间</summary>
    public DateTime? ReceiveTime { get; set; }

    /// <summary>完成时间</summary>
    public DateTime? FinishTime { get; set; }

    /// <summary>取消原因</summary>
    public string CancelReason { get; set; } = "";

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
