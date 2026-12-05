namespace Wms.Application;

/// <summary>工作台概览 VO（输出侧：接口 GetOverview 的返回视图对象，对应 Output 语义并统一 *Vo 命名）</summary>
public class WmsWorkbenchVo
{
    /// <summary>待办任务</summary>
    public WmsWorkbenchTodo Todo { get; set; }
    /// <summary>今日出入库</summary>
    public WmsTodayStat Today { get; set; }
    /// <summary>库存概况</summary>
    public WmsStockStat Stock { get; set; }
}
