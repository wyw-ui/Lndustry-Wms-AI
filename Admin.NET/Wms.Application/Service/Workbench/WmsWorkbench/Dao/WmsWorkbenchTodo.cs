namespace Wms.Application;

/// <summary>待办任务统计</summary>
public class WmsWorkbenchTodo
{
    /// <summary>待审核入库预约</summary>
    public int InboundReserve { get; set; }
    /// <summary>待收货入库单</summary>
    public int InboundOrder { get; set; }
    /// <summary>待质检</summary>
    public int QcOrder { get; set; }
    /// <summary>待上架任务</summary>
    public int PutawayTask { get; set; }
    /// <summary>待审核出库预约</summary>
    public int OutboundReserve { get; set; }
    /// <summary>待处理出库订单</summary>
    public int OutboundOrder { get; set; }
    /// <summary>进行中波次</summary>
    public int Wave { get; set; }
    /// <summary>待复核</summary>
    public int RecheckOrder { get; set; }
    /// <summary>进行中盘点</summary>
    public int CheckOrder { get; set; }

    // ===== 统一任务中心（wms_task，拣货/上架/移库合并）的三个聚合口径 =====

    /// <summary>待处理统一任务（含待定/待处理/重新执行——现场还没开始干的）</summary>
    public int TaskWaiting { get; set; }
    /// <summary>执行中统一任务（含执行中/设备操作已完成待回调——现场或设备正在干的）</summary>
    public int TaskRunning { get; set; }
    /// <summary>失败待处理统一任务（含设备失败/操作失败——需要主管介入的）</summary>
    public int TaskFailed { get; set; }
}
