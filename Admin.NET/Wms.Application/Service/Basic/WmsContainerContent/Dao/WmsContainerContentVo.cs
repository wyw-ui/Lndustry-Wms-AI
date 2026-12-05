namespace Wms.Application;

/// <summary>
/// WmsContainerContentVo —— 容器装载明细的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsContainerContentVo
{
    /// <summary>容器Id（装载行挂在哪个托盘/料箱上）</summary>
    public long ContainerId { get; set; }

    /// <summary>当前所在库位Id</summary>
    public long? LocationId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次Id（空表示批次混装未区分）</summary>
    public long? BatchId { get; set; }

    /// <summary>装载数量</summary>
    public decimal Quantity { get; set; }

    /// <summary>锁定数量（被出库预占等冻结的部分）</summary>
    public decimal LockedQuantity { get; set; }

    /// <summary>质量状态（1-合格 2-待检 3-不合格 4-冻结）</summary>
    public WmsContainerQualityEnum QualityStatus { get; set; } = WmsContainerQualityEnum.Qualified;

    /// <summary>来源单号</summary>
    public string? SourceOrderNo { get; set; }

    /// <summary>状态（1-在库 2-锁定 3-已清空）</summary>
    public WmsContainerContentStatusEnum Status { get; set; } = WmsContainerContentStatusEnum.InStock;

    /// <summary>库存单位快照</summary>
    public string? Unit { get; set; }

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
