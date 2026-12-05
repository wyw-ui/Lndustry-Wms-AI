namespace Wms.Application;

/// <summary>今日出入库统计</summary>
public class WmsTodayStat
{
    /// <summary>入库笔数</summary>
    public int InCount { get; set; }
    /// <summary>入库数量</summary>
    public decimal InQty { get; set; }
    /// <summary>出库笔数</summary>
    public int OutCount { get; set; }
    /// <summary>出库数量</summary>
    public decimal OutQty { get; set; }
}
