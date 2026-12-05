namespace Wms.Application;

/// <summary>
/// WmsBatchVo —— 批次档案的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsBatchVo
{
    /// <summary>所属仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>供应商Id（可选）</summary>
    public long? SupplierId { get; set; }

    /// <summary>生产日期</summary>
    public DateTime? ProductionDate { get; set; }

    /// <summary>失效日期（FEFO 按此排序）</summary>
    public DateTime? ExpiryDate { get; set; }

    /// <summary>首次入库日期</summary>
    public DateTime? InboundDate { get; set; }

    /// <summary>批次扩展属性（json 字符串）</summary>
    public string? Attributes { get; set; }

    /// <summary>备注</summary>
    public string? Remark { get; set; }

    // ===== 审计字段（与 EntityBase 对齐，保证前端既有字段不变） =====

    /// <summary>主键Id（库内注释为「批次主键」）</summary>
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
