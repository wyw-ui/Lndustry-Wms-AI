namespace Wms.Application;

/// <summary>
/// 序列号台账分页入参（只读查询 + 手工核销；WarehouseId/Keyword 继承自 WmsPageInput）
/// </summary>
public class WmsInventorySnPageInput : WmsPageInput
{
    /// <summary>物料Id</summary>
    public long? SkuId { get; set; }

    /// <summary>批次号（精确匹配）</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>序列号（模糊匹配）</summary>
    public string SnCode { get; set; } = "";

    /// <summary>状态（1在库 2已出库）</summary>
    public WmsInventorySnStatusEnum? Status { get; set; }
}
