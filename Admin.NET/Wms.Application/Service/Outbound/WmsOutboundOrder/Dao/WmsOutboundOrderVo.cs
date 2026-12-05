namespace Wms.Application;

/// <summary>
/// WmsOutboundOrderVo —— WmsOutboundOrder 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsOutboundOrderVo
{

    /// <summary>出库订单</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>来源预约单Id（手工新增时为空）</summary>
    public long? ReserveId { get; set; }

    /// <summary>来源预约单号</summary>
    public string ReserveNo { get; set; } = "";

    /// <summary>出库类型</summary>
    public WmsOutboundTypeEnum Type { get; set; } = WmsOutboundTypeEnum.Sale;

    /// <summary>收货方Id（销售=客户、调拨=目标仓库…）</summary>
    public long? MerchantId { get; set; }

    /// <summary>收货方名称</summary>
    public string MerchantName { get; set; } = "";

    /// <summary>收货地址</summary>
    public string Address { get; set; } = "";

    /// <summary>出库仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>所属波次Id（加入波次后回填）</summary>
    public long? WaveId { get; set; }

    /// <summary>状态</summary>
    public WmsOutboundOrderStatusEnum Status { get; set; } = WmsOutboundOrderStatusEnum.Pending;

    /// <summary>优先级</summary>
    public WmsPriorityEnum Priority { get; set; } = WmsPriorityEnum.Medium;

    /// <summary>计划出库时间</summary>
    public DateTime? PlanTime { get; set; }

    /// <summary>实际出库时间</summary>
    public DateTime? ShipTime { get; set; }

    /// <summary>作废原因</summary>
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
