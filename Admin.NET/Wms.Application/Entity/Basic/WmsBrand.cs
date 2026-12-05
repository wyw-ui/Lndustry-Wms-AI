namespace Wms.Application;

/// <summary>
/// 品牌（原型：系统设置 → 物料信息 → 品牌管理）
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsBrand", "WMS品牌表")]
[SugarIndex("index_{table}_C", nameof(Code), OrderByType.Asc, IsUnique = true)]
public class WmsBrand : EntityBase
{
    /// <summary>品牌名称</summary>
    [SugarColumn(ColumnDescription = "品牌名称", Length = 64)]
    [Required, MaxLength(64)]
    public string Name { get; set; } = "";

    /// <summary>品牌编码（唯一）</summary>
    [SugarColumn(ColumnDescription = "品牌编码", Length = 64)]
    [MaxLength(64)]
    public string Code { get; set; } = "";

    /// <summary>排序</summary>
    [SugarColumn(ColumnDescription = "排序")]
    public int OrderNo { get; set; } = 100;

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1启用 2停用")]
    public StatusEnum Status { get; set; } = StatusEnum.Enable;
}
