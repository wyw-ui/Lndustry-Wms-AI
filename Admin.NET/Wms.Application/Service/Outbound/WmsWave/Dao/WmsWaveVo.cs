namespace Wms.Application;

/// <summary>
/// WmsWaveVo —— WmsWave 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsWaveVo
{

    /// <summary>波次</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>波次名称（人工可读，如 10-20 上午波次）</summary>
    public string Name { get; set; } = "";

    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>包含订单数（冗余统计，列表直接显示）</summary>
    public int OrderCount { get; set; }

    // ===== 自动成波快照字段（人工建波为空） =====
    public string? StrategyCode { get; set; }
    public string? StrategyName { get; set; }
    public bool AutoFlag { get; set; }
    public int? MaxOrderCount { get; set; }
    public decimal? MaxQty { get; set; }

    /// <summary>状态</summary>
    public WmsWaveStatusEnum Status { get; set; } = WmsWaveStatusEnum.Waiting;

    /// <summary>下发拣货时间</summary>
    public DateTime? IssueTime { get; set; }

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
