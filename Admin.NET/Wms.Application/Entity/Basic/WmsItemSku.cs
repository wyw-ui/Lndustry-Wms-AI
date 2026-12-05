namespace Wms.Application;

/// <summary>
/// 物料/SKU（原型：系统设置 → 物料信息 → 物料管理）
/// 说明：SKU 是库存、入库、出库全部单据的最小业务单元，Barcode 用于 PDA/扫码收货识别。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsItemSku", "WMS物料表")]
[SugarIndex("index_{table}_C", nameof(Code), OrderByType.Asc, IsUnique = true)]
public class WmsItemSku : EntityBase
{
    /// <summary>物料编码（全局唯一，如 SKU-10001）。留空时由 WmsItemSkuService.Add 按物料名称自动生成。
    /// 不标 [Required]：框架模型校验会挡在动作方法之外，留空生成必须放行，由服务端兜底。</summary>
    [SugarColumn(ColumnDescription = "物料编码", Length = 64)]
    [MaxLength(64)]
    public string Code { get; set; } = "";

    /// <summary>物料名称</summary>
    [SugarColumn(ColumnDescription = "物料名称", Length = 128)]
    [Required, MaxLength(128)]
    public string Name { get; set; } = "";

    /// <summary>物料类型Id（三级分类的末级节点）</summary>
    [SugarColumn(ColumnDescription = "物料类型Id")]
    public long CategoryId { get; set; }

    /// <summary>物料类型（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(CategoryId))]
    public virtual WmsItemCategory Category { get; set; }

    /// <summary>品牌Id</summary>
    [SugarColumn(ColumnDescription = "品牌Id", IsNullable = true)]
    public long? BrandId { get; set; }

    /// <summary>品牌（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(BrandId))]
    public virtual WmsBrand Brand { get; set; }

    /// <summary>条码（收货/拣货扫码识别用）</summary>
    [SugarColumn(ColumnDescription = "条码", Length = 64)]
    [MaxLength(64)]
    public string Barcode { get; set; } = "";

    /// <summary>规格型号（对应原型「规格模版」录入的内容）</summary>
    [SugarColumn(ColumnDescription = "规格型号", Length = 128)]
    [MaxLength(128)]
    public string Spec { get; set; } = "";

    /// <summary>基本单位（个/箱/托…）</summary>
    [SugarColumn(ColumnDescription = "单位", Length = 16)]
    [MaxLength(16)]
    public string Unit { get; set; } = "个";

    /// <summary>是否启用批次管理（开启后入库/库存按批次记账，库内 tinyint(1)）</summary>
    [SugarColumn(ColumnDescription = "是否启用批次管理(0否 1是)", ColumnDataType = "tinyint(1)")]
    public bool IsBatchManage { get; set; }

    /// <summary>是否启用SN序列号管理（开启后按单件序列号追溯，库内 tinyint(1)）</summary>
    [SugarColumn(ColumnDescription = "是否启用SN序列号管理(0否 1是)", ColumnDataType = "tinyint(1)")]
    public bool IsSnManage { get; set; }

    /// <summary>保质期天数（仅启用批次管理时维护，用于入库计算临期/过期）</summary>
    [SugarColumn(ColumnDescription = "保质期天数", IsNullable = true)]
    public int? ShelfLifeDays { get; set; }

    /// <summary>参考单价</summary>
    [SugarColumn(ColumnDescription = "参考单价T", Length = 18, DecimalDigits = 4)]
    public decimal Price { get; set; }

    /// <summary>单件重量(kg)，波次配重、运输计费用</summary>
    [SugarColumn(ColumnDescription = "单件重量", Length = 18, DecimalDigits = 4)]
    public decimal Weight { get; set; }

    /// <summary>长(mm)，用于判断能放进多大的货架</summary>
    [SugarColumn(ColumnDescription = "长(mm)", Length = 10, DecimalDigits = 2, IsNullable = true)]
    public decimal? Length { get; set; }

    /// <summary>宽(mm)</summary>
    [SugarColumn(ColumnDescription = "宽(mm)", Length = 10, DecimalDigits = 2, IsNullable = true)]
    public decimal? Width { get; set; }

    /// <summary>高(mm)</summary>
    [SugarColumn(ColumnDescription = "高(mm)", Length = 10, DecimalDigits = 2, IsNullable = true)]
    public decimal? Height { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1启用 2停用")]
    public StatusEnum Status { get; set; } = StatusEnum.Enable;
}
