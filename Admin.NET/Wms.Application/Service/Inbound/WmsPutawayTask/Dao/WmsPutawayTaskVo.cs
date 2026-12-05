namespace Wms.Application;

/// <summary>
/// WmsPutawayTaskVo —— WmsPutawayTask 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsPutawayTaskVo
{

    /// <summary>上架任务单号</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>入库单Id</summary>
    public long InboundOrderId { get; set; }

    /// <summary>入库单号（冗余）</summary>
    public string InboundOrderNo { get; set; } = "";

    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>任务执行人用户Id</summary>
    public long? OperatorUserId { get; set; }

    /// <summary>任务执行人姓名</summary>
    public string OperatorUserName { get; set; } = "";

    /// <summary>状态</summary>
    public WmsPutawayStatusEnum Status { get; set; } = WmsPutawayStatusEnum.Waiting;

    /// <summary>任务完成时间</summary>
    public DateTime? FinishTime { get; set; }

    /// <summary>终止原因</summary>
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
