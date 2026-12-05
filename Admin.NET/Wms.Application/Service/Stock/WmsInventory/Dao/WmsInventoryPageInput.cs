﻿namespace Wms.Application;

/// <summary>
/// 库存分页入参（统一继承 WmsPageInput：Keyword 用基类 BaseFilter 的、WarehouseId 用 WmsPageInput 的，勿重复声明）
/// 2026-10 结构对齐：由 BasePageInput 改继承 WmsPageInput 并删除重复的 WarehouseId——
/// JSON 字段名仍为 warehouseId，前端传参不变。
/// </summary>
public class WmsInventoryPageInput : WmsPageInput
{
    /// <summary>物料Id</summary>
    public long? SkuId { get; set; }
    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";
}
