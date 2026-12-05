namespace Wms.Application;

/// <summary>统一任务分页入参（简单标量走查询串：?orderType=6 &amp; status=1 &amp; warehouseId=...）</summary>
public class WmsTaskPageInput : WmsPageInput
{
    /// <summary>订单任务类型过滤（5入库任务 6出库任务 7移库任务；空=全部）</summary>
    public WmsTaskOrderTypeEnum? OrderType { get; set; }

    /// <summary>操作类型过滤（0入库 1出库 3移库；空=全部）</summary>
    public WmsTaskOptTypeEnum? OptType { get; set; }

    /// <summary>任务状态过滤（0~7；空=全部）</summary>
    public WmsTaskStatusEnum? Status { get; set; }

    // 注意：WarehouseId 已由基类 WmsPageInput 提供，不得重复声明（Swagger 反射会抛 AmbiguousMatchException）

    /// <summary>波次Id 过滤（出库任务按波次查；空=全部）</summary>
    public long? WaveId { get; set; }

    /// <summary>来源单据Id 过滤（按入库单/出库订单查任务；空=全部）</summary>
    public long? OrderId { get; set; }

    /// <summary>任务单号模糊查询（空=不过滤）</summary>
    public string? TaskNo { get; set; }
}
