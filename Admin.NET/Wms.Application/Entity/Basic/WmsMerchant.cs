namespace Wms.Application;

/// <summary>
/// 往来单位（原型：系统设置 → 往来单位）
/// 说明：入库预约的「来源方」、出库预约的「收货方」都指向这里；同一实体既可当供应商也可当客户。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsMerchant", "WMS往来单位表")]
[SugarIndex("index_{table}_C", nameof(Code), OrderByType.Asc, IsUnique = true)]
public class WmsMerchant : EntityBase
{
    /// <summary>单位名称（原型列表里的「供应商名称/客户名称」）</summary>
    [SugarColumn(ColumnDescription = "单位名称", Length = 128)]
    [Required, MaxLength(128)]
    public string Name { get; set; } = "";

    /// <summary>单位编码（唯一）</summary>
    [SugarColumn(ColumnDescription = "单位编码", Length = 64)]
    [MaxLength(64)]
    public string Code { get; set; } = "";

    /// <summary>单位类型（供应商/客户/两者都是）</summary>
    [SugarColumn(ColumnDescription = "单位类型：1供应商 2客户 3供应商及客户")]
    public WmsMerchantTypeEnum Type { get; set; } = WmsMerchantTypeEnum.Supplier;

    /// <summary>联系人</summary>
    [SugarColumn(ColumnDescription = "联系人T", Length = 32)]
    [MaxLength(32)]
    public string ContactName { get; set; } = "";

    /// <summary>联系电话</summary>
    [SugarColumn(ColumnDescription = "联系电话", Length = 32)]
    [MaxLength(32)]
    public string ContactPhone { get; set; } = "";

    /// <summary>详细地址</summary>
    [SugarColumn(ColumnDescription = "详细地址", Length = 256)]
    [MaxLength(256)]
    public string Address { get; set; } = "";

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
