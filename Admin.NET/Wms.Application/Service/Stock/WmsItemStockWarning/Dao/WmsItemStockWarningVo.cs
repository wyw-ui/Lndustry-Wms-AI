namespace Wms.Application;

/// <summary>
/// WmsItemStockWarningVo —— 库存预警配置的返回视图对象（接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsItemStockWarningVo
{
    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>最低库存预警值（可用库存低于该值即提示低库存）</summary>
    public decimal MinStock { get; set; }

    /// <summary>最高库存预警值（可空；可用库存高于该值即提示超储）</summary>
    public decimal? MaxStock { get; set; }

    /// <summary>状态（1启用 2停用）</summary>
    public StatusEnum Status { get; set; } = StatusEnum.Enable;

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
