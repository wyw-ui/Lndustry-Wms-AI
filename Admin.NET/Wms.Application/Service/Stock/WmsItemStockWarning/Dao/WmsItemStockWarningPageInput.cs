namespace Wms.Application;

/// <summary>
/// 库存预警配置分页入参：仓库 / 物料 / 状态 + 关键字（物料编码、名称）
/// （WarehouseId、Keyword 来自 WmsPageInput/BaseFilter，不重复声明）
/// </summary>
public class WmsItemStockWarningPageInput : WmsPageInput
{
    /// <summary>物料Id</summary>
    public long? SkuId { get; set; }

    /// <summary>状态（1启用 2停用，空=全部）</summary>
    public StatusEnum? Status { get; set; }
}
