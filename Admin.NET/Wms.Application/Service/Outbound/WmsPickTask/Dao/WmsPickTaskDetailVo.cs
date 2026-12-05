namespace Wms.Application;

/// <summary>
/// WmsPickTaskDetailVo —— WmsPickTaskDetail 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsPickTaskDetailVo
{

    /// <summary>拣货任务Id</summary>
    public long TaskId { get; set; }

    /// <summary>所属出库订单Id（冗余，拣货页直接显示订单号）</summary>
    public long OutboundOrderId { get; set; }

    /// <summary>所属出库订单明细Id（拣货提交时回写该行的已拣数量）</summary>
    public long OrderDetailId { get; set; }

    /// <summary>出库订单号（冗余）</summary>
    public string OutboundOrderNo { get; set; } = "";

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>拣货库位Id（推荐策略：先拣近效期/先入先出）</summary>
    public long LocationId { get; set; }

    /// <summary>拣货库位编码（冗余）</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>容器编码（从库存行带出，便于现场按托盘/料箱找货）</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>应拣数量</summary>
    public decimal ExpectQty { get; set; }

    /// <summary>实拣数量</summary>
    public decimal ActualQty { get; set; }

    /// <summary>拣货明细状态：逐行拣满置「已完成」，全部完成才能结案</summary>
    public WmsPickDetailStatusEnum Status { get; set; } = WmsPickDetailStatusEnum.Waiting;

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
