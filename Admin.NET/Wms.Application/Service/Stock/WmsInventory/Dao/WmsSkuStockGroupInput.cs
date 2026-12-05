namespace Wms.Application;

/// <summary>
/// 出库选料分组入参：分页与仓库/关键字字段全部复用 <see cref="WmsPageInput"/>。
/// 数据源是该仓库下的全部托盘/库位装载明细，按物料规格分组；不带物料、批次、库位等过滤条件。
/// </summary>
public class WmsSkuStockGroupInput : WmsPageInput
{
}
