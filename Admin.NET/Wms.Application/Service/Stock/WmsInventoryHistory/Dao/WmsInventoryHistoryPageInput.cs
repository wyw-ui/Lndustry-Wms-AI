namespace Wms.Application;

/// <summary>
/// 库存流水分页入参（只读模块，无写操作）
/// Keyword 用基类 BaseFilter 的、不重复声明；Status 无需——流水没有状态列，见 WmsPageInput 注释。
/// </summary>
public class WmsInventoryHistoryPageInput : WmsPageInput
{
    /// <summary>库位Id（操作库位精确筛选，仓库Id 继承自 WmsPageInput）</summary>
    public long? LocationId { get; set; }

    /// <summary>物料Id</summary>
    public long? SkuId { get; set; }

    /// <summary>操作类型（WmsStockOperTypeEnum：采购入库/销售出库/移库/盘盈/盘亏/冻结解冻…）</summary>
    public WmsStockOperTypeEnum? OperType { get; set; }

    /// <summary>方向（WmsDirectionEnum：入库/出库）</summary>
    public WmsDirectionEnum? Direction { get; set; }

    /// <summary>来源单号模糊匹配</summary>
    public string BizNo { get; set; } = "";

    /// <summary>操作时间起（含）</summary>
    public DateTime? StartTime { get; set; }

    /// <summary>操作时间止（含）</summary>
    public DateTime? EndTime { get; set; }
}
