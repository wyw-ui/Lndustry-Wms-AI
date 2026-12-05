namespace Wms.Application;

/// <summary>
/// 仓库（原型：系统设置 → 仓储信息 → 仓库管理）
/// 说明：仓库是 WMS 最顶层的业务边界，库区/库位/库存都挂在仓库下。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsWarehouse", "WMS仓库表")]
[SugarIndex("index_{table}_C", nameof(Code), OrderByType.Asc, IsUnique = true)]
public class WmsWarehouse : EntityBase
{
    /// <summary>仓库名称</summary>
    [SugarColumn(ColumnDescription = "仓库名称", Length = 64)]
    [Required, MaxLength(64)]
    public string Name { get; set; } = "";

    /// <summary>仓库编码（唯一，如 CK_SH_0001，原型列「仓库1（ck_sh_0001）」）。
    /// 默认不填——留空时由 WmsWarehouseService.Add 按仓库名称调用 EnglishCodeGenerator 自动生成；
    /// 不标 [Required]：框架模型校验会把空串/缺省挡在动作方法之外，留空生成必须放行，由服务端兜底。</summary>
    [SugarColumn(ColumnDescription = "仓库编码", Length = 64)]
    [MaxLength(64)]
    public string Code { get; set; } = "";

    /// <summary>仓库类型 ：1-原料库，2-半成品库，3-成品库，4-退货库</summary>
    [SugarColumn(ColumnDescription = "仓库类型：1原料库 2半成品库 3成品库 4退货库")]
    public WmsWarehouseTypeEnum Type { get; set; } = WmsWarehouseTypeEnum.RawMaterial;

    /// <summary>仓库地址</summary>
    [SugarColumn(ColumnDescription = "仓库地址", Length = 256)]
    [MaxLength(256)]
    public string Address { get; set; } = "";

    /// <summary>负责人</summary>
    [SugarColumn(ColumnDescription = "负责人T", Length = 32)]
    [MaxLength(32)]
    public string ContactName { get; set; } = "";

    /// <summary>联系电话</summary>
    [SugarColumn(ColumnDescription = "联系电话", Length = 32)]
    [MaxLength(32)]
    public string ContactPhone { get; set; } = "";

    /// <summary>
    /// 负责人对应的系统用户 Id（可空；通过通用人员下拉选择，用于编辑回显与人员关联）。
    /// ContactName / ContactPhone 仍保留为快照：列表直接显示、历史数据兼容、用户离职后记录仍有效。
    /// </summary>
    [SugarColumn(ColumnDescription = "负责人系统用户Id", IsNullable = true)]
    public long? ContactUserId { get; set; }

    /// <summary>排序</summary>
    [SugarColumn(ColumnDescription = "排序")]
    public int OrderNo { get; set; } = 100;

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>状态（启用/停用，取框架 StatusEnum）</summary>
    [SugarColumn(ColumnDescription = "状态：1启用 2停用")]
    public StatusEnum Status { get; set; } = StatusEnum.Enable;
}
