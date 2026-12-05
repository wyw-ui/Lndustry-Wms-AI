namespace Wms.Application;

/// <summary>
/// WmsMovementOrderVo —— WmsMovementOrder 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsMovementOrderVo
{

    /// <summary>操作单号</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>操作类型（移库/调拨/冻结/解冻/损益调整）</summary>
    public WmsMovementTypeEnum Type { get; set; } = WmsMovementTypeEnum.Move;

    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>状态</summary>
    public WmsMovementStatusEnum Status { get; set; } = WmsMovementStatusEnum.Finished;

    /// <summary>操作说明</summary>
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
