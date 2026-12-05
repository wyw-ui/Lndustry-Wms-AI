namespace Wms.Application;

/// <summary>
/// WmsPutawayTaskDetailVo —— WmsPutawayTaskDetail 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsPutawayTaskDetailVo
{

    /// <summary>上架任务Id</summary>
    public long TaskId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>容器编码</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>上架数量</summary>
    public decimal Qty { get; set; }

    /// <summary>源库位（收货暂存位）</summary>
    public long FromLocationId { get; set; }

    /// <summary>目标库位（存储位，上架前由上架策略推荐，可人工改）</summary>
    public long? ToLocationId { get; set; }

    /// <summary>目标库位编码（冗余，便于任务列表直接显示）</summary>
    public string ToLocationCode { get; set; } = "";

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
