namespace Wms.Application;

/// <summary>
/// 工作台图表数据：一次返回月度每日出入库、库存状态占比、月度上架/拣货任务、月度作业类型频次。
/// 口径：所有统计基于库存流水(wms_inventory_history)、库存(wms_inventory)、统一任务(wms_task)；
///       移库/冻结/解冻流水不计入出入库单据量（与 GetOverview 今日口径一致）。
/// </summary>
public class WmsWorkbenchChartsVo
{
    /// <summary>月度每日出入库单据量：按日分组的条数（date=日，inCount/outCount）</summary>
    public List<WmsDayCount> DailyInOut { get; set; } = new();

    /// <summary>库存状态占比：正常可用 / 冻结（锁定、不良暂无独立账面字段，暂置 0 占位以满足图例）</summary>
    public WmsStockPie StockPie { get; set; } = new();

    /// <summary>月度上架/拣货任务统计：按日分组（day，putaway=入库任务5，pick=出库任务6）</summary>
    public List<WmsTaskDayCount> TaskDaily { get; set; } = new();

    /// <summary>月度作业类型频次：入库/出库/移库/盘库（wms_task.order_type 5/6/7/4 本月计数）</summary>
    public WmsTaskTypeCount TaskTypes { get; set; } = new();
}

/// <summary>某日的出入库条数</summary>
public class WmsDayCount
{
    public string Day { get; set; } = "";
    public int InCount { get; set; }
    public int OutCount { get; set; }
}

/// <summary>库存状态占比</summary>
public class WmsStockPie
{
    /// <summary>正常可用 = 总库存 - 冻结</summary>
    public decimal Normal { get; set; }
    /// <summary>订单锁定（库存表暂无独立字段，占位 0）</summary>
    public decimal Locked { get; set; }
    /// <summary>冻结库存</summary>
    public decimal Frozen { get; set; }
    /// <summary>不良冻结（库存表暂无独立字段，占位 0）</summary>
    public decimal Defective { get; set; }
}

/// <summary>某日的上架/拣货任务数</summary>
public class WmsTaskDayCount
{
    public string Day { get; set; } = "";
    public int Putaway { get; set; }
    public int Pick { get; set; }
}

/// <summary>月度各作业类型任务数</summary>
public class WmsTaskTypeCount
{
    public int Inbound { get; set; }
    public int Outbound { get; set; }
    public int Move { get; set; }
    public int Check { get; set; }
}
