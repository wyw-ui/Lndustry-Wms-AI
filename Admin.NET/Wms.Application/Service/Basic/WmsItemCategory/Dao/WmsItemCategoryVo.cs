namespace Wms.Application;

/// <summary>
/// WmsItemCategoryVo —— WmsItemCategory 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsItemCategoryVo
{

    /// <summary>父级Id（0  表示根节点）</summary>
    public long ParentId { get; set; }

    /// <summary>层级：1=一级 2=二级 3=三级（原型备注「物料类型三级」）</summary>
    public int Level { get; set; } = 1;

    /// <summary>类型编码（全局唯一）</summary>
    public string Code { get; set; } = "";

    /// <summary>类型名称</summary>
    public string Name { get; set; } = "";

    /// <summary>排序</summary>
    public int OrderNo { get; set; } = 100;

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
