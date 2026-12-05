namespace Wms.Application;

/// <summary>
/// WmsCheckOrderVo —— WmsCheckOrder 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsCheckOrderVo
{

    /// <summary>盘点单号</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>盘点名称</summary>
    public string Name { get; set; } = "";

    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>盘点范围</summary>
    public WmsCheckScopeEnum Scope { get; set; } = WmsCheckScopeEnum.Whole;

    /// <summary>指定库区Id（Scope=Zone 时使用）</summary>
    public long? ZoneId { get; set; }

    /// <summary>状态</summary>
    public WmsCheckStatusEnum Status { get; set; } = WmsCheckStatusEnum.Waiting;

    /// <summary>盘点明细条数（冗余统计）</summary>
    public int ItemCount { get; set; }

    /// <summary>已录入条数（冗余统计，前端显示进度）</summary>
    public int InputCount { get; set; }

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
