namespace Wms.Application;

/// <summary>
/// 库区/货区（原型：系统设置 → 仓储信息 → 库区管理）
/// 说明：仓库 → 库区 → 库位 三级建模，库区用于划定作业策略（存储/拣货/不良品等）。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsZone", "WMS库区表")]
[SugarIndex("index_{table}_C", nameof(Code), OrderByType.Asc, IsUnique = true)]
public class WmsZone : EntityBase
{
    /// <summary>所属仓库Id</summary>
    [SugarColumn(ColumnDescription = "所属仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>所属仓库（导航，仅用于列表带出仓库名，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>库区名称</summary>
    [SugarColumn(ColumnDescription = "库区名称", Length = 64)]
    [Required, MaxLength(64)]
    public string Name { get; set; } = "";

    /// <summary>库区编码（唯一，如 Q-A01）。留空时由 WmsZoneService.Add 按库区名称自动生成。
    /// 不标 [Required]：框架模型校验会挡在动作方法之外，留空生成必须放行，由服务端兜底。</summary>
    [SugarColumn(ColumnDescription = "库区编码", Length = 64)]
    [MaxLength(64)]
    public string Code { get; set; } = "";

    /// <summary>库区类型</summary>
    [SugarColumn(ColumnDescription = "库区类型：1存储区 2拣货区 3收货暂存区 4发货暂存区 5不良品区")]
    public WmsZoneTypeEnum Type { get; set; } = WmsZoneTypeEnum.Storage;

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
