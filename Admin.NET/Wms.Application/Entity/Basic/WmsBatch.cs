namespace Wms.Application;

/// <summary>
/// 批次主数据；批次绑定SKU和仓库
///
/// 说明：库存按「仓库 + SKU + 批次号」唯一标识一批货（库内 uk_batch_wh_sku_no），
/// 支撑效期管理（FEFO 拣选按 expiry_date 排序）与质量追溯。
/// 批次号默认不手工填写：Add 时为空则按编码规则表（bizCode=BATCH_NO）通用方法生成，
/// 见 WmsBatchService.EnsureBatchNoAsync。
/// attributes 为 json 扩展属性列（SqlSugar 用 ColumnDataType="json" 对齐库内列类型，实体用 string 承载）。
/// 表无 is_delete 列 → 继承 EntityBase + WmsHardCrudService 物理删除。
/// （原 qc_status 质检状态列及字段已按需求移除）
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsBatch", "批次主数据；批次绑定SKU和仓库")]
// 唯一索引与库内同名对齐：(仓库, SKU, 批次号) 唯一；
// 库内还有 uk_batch_id_wh(id, warehouse_id) 冗余唯一索引（含主键列）与 idx_batch_sku、idx_batch_expiry 普通索引，
// 普通索引不声明也会保留在库（CodeFirst 只增不删不改），为减少声明面仅声明业务唯一键。
[SugarIndex("uk_batch_wh_sku_no", nameof(WarehouseId), OrderByType.Asc, nameof(SkuId), OrderByType.Asc, nameof(BatchNo), OrderByType.Asc, IsUnique = true)]
public class WmsBatch : EntityBase
{
    /// <summary>批次主键（库内注释即为「批次主键」，覆盖基类 Id 的注释与之逐字对齐）</summary>
    [SugarColumn(ColumnName = "Id", ColumnDescription = "批次主键", IsPrimaryKey = true, IsIdentity = false)]
    public override long Id { get; set; }

    /// <summary>所属仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库ID")]
    public long WarehouseId { get; set; }

    /// <summary>所属仓库（导航，仅用于列表带出仓库名，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>物料Id</summary>
    [SugarColumn(ColumnDescription = "SKU ID")]
    public long SkuId { get; set; }

    /// <summary>物料（导航，仅用于列表带出物料名称，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(SkuId))]
    public virtual WmsItemSku Sku { get; set; }

    /// <summary>批次号（同仓库同物料下唯一；默认不填——留空时后端按编码规则自动生成，如 B-20261030-0001。
    /// 不标 [Required]：框架模型校验会把空串/缺省挡在动作方法之外，留空生成就必须放行，由服务端 EnsureBatchNoAsync 兜底）</summary>
    [SugarColumn(ColumnDescription = "批次号", Length = 64)]
    [MaxLength(64)]
    public string BatchNo { get; set; } = "";

    /// <summary>供应商Id（可选，进货物料的供货商）</summary>
    [SugarColumn(ColumnDescription = "供应商ID，可选", IsNullable = true)]
    public long? SupplierId { get; set; }

    /// <summary>生产日期（date 列，ColumnDataType="date" 与库内 date 类型对齐，避免被按 datetime 建列）</summary>
    [SugarColumn(ColumnDescription = "生产日期", ColumnDataType = "date", IsNullable = true)]
    public DateTime? ProductionDate { get; set; }

    /// <summary>失效日期（FEFO 拣选按此字段排序，空表示无效期）</summary>
    [SugarColumn(ColumnDescription = "失效日期", ColumnDataType = "date", IsNullable = true)]
    public DateTime? ExpiryDate { get; set; }

    /// <summary>首次入库日期</summary>
    [SugarColumn(ColumnDescription = "首次入库日期", ColumnDataType = "date", IsNullable = true)]
    public DateTime? InboundDate { get; set; }

    /// <summary>批次扩展属性（库内 json 列；前端传 JSON 字符串，如 {"temperature":"cold"}）</summary>
    [SugarColumn(ColumnDescription = "批次扩展属性", ColumnDataType = "json", IsNullable = true)]
    public string? Attributes { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 500, IsNullable = true)]
    [MaxLength(500)]
    public string? Remark { get; set; }
}
