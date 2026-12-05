namespace Wms.Application;

/// <summary>
/// 库存流水列表页 Vo —— 继承实体同构的 <see cref="WmsInventoryHistoryVo"/>，只补充联表展示列
/// 说明：分页走「流水 → 物料 → 仓库」LeftJoin，物料编码/名称/规格取自物料表、仓库名取自仓库表，
///       这些列实体上没有，因此放在扩展 Vo 里；其余字段全部复用基类，不重复声明。
/// </summary>
public class WmsInventoryHistoryPageVo : WmsInventoryHistoryVo
{
    /// <summary>商品信息 · 物料编码（联表列）</summary>
    public string SkuCode { get; set; } = "";

    /// <summary>商品信息 · 物料名称（联表列）</summary>
    public string SkuName { get; set; } = "";

    /// <summary>规格信息（物料规格，联表列）</summary>
    public string Spec { get; set; } = "";

    /// <summary>仓库名称（联表列）</summary>
    public string WarehouseName { get; set; } = "";

    /// <summary>物料（导航）</summary>
    public WmsItemSkuPageVo? Sku { get; set; }
}
