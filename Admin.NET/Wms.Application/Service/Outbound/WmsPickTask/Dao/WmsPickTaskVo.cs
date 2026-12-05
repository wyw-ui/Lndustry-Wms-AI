namespace Wms.Application;

/// <summary>
/// WmsPickTaskVo —— WmsPickTask 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsPickTaskVo
{

    /// <summary>拣货任务单号</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>关联出库订单Id（一订单一拣货任务；快捷出库无审核单时为 0）</summary>
    public long OutboundOrderId { get; set; }

    /// <summary>关联出库订单号（冗余，拣货任务列表直接展示）</summary>
    public string OutboundOrderNo { get; set; } = "";

    /// <summary>来源波次Id</summary>
    public long WaveId { get; set; }

    /// <summary>波次号（冗余）</summary>
    public string WaveNo { get; set; } = "";

    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>拣货员用户Id</summary>
    public long? PickerUserId { get; set; }

    /// <summary>拣货员姓名</summary>
    public string PickerUserName { get; set; } = "";

    /// <summary>状态</summary>
    public WmsPickStatusEnum Status { get; set; } = WmsPickStatusEnum.Waiting;

    /// <summary>是否已生成复核包装单（按关联出库订单存在复核单判定，与 ConfirmPick 幂等口径一致；列表据此隐藏「确认复核包装」按钮）</summary>
    public bool HasRecheck { get; set; }

    /// <summary>异常说明（提交拣货时填写）</summary>
    public string AbnormalReason { get; set; } = "";

    /// <summary>完成时间</summary>
    public DateTime? FinishTime { get; set; }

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
