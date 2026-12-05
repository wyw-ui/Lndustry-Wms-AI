namespace Wms.Application;

/// <summary>
/// 物料类型（原型：系统设置 → 物料信息 → 物料类型，支持三级分类）
/// 说明：用 ParentId + Level 组织成树，前端用 el-tree 渲染；三级是原型约定的最深层级。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsItemCategory", "WMS物料类型表")]
public class WmsItemCategory : EntityBase
{
    /// <summary>父级Id（0  表示根节点）</summary>
    [SugarColumn(ColumnDescription = "父级Id")]
    public long ParentId { get; set; }

    /// <summary>层级：1=一级 2=二级 3=三级（原型备注「物料类型三级」）</summary>
    [SugarColumn(ColumnDescription = "层级")]
    public int Level { get; set; } = 1;

    /// <summary>类型编码（全局唯一）</summary>
    [SugarColumn(ColumnDescription = "类型编码", Length = 64)]
    [MaxLength(64)]
    public string Code { get; set; } = "";

    /// <summary>类型名称</summary>
    [SugarColumn(ColumnDescription = "类型名称", Length = 64)]
    [Required, MaxLength(64)]
    public string Name { get; set; } = "";

    /// <summary>排序</summary>
    [SugarColumn(ColumnDescription = "排序")]
    public int OrderNo { get; set; } = 100;

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>子级（导航，前端树形展示用，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsItemCategory> Children { get; set; } = new();

    /// <summary>是否已有下级（前端控制「三级以下不可再建子级」）</summary>
    [SugarColumn(IsIgnore = true)]
    public bool HasChildren => Children.Count > 0;
}
