namespace Wms.Application;

/// <summary>波次分页入参</summary>
public class WmsWavePageInput : WmsPageInput
{
    /// <summary>波次状态</summary>
    public WmsWaveStatusEnum? Status { get; set; }
}

/// <summary>出库货源推荐入参：WaveId / OrderId 二选一（波次入口 或 单订单入口）</summary>
public class WmsOutboundRecommendInput
{
    /// <summary>波次Id（>0 时按波次推荐）</summary>
    public long WaveId { get; set; }

    /// <summary>出库订单Id（WaveId 未传时按单订单推荐）</summary>
    public long OrderId { get; set; }

    /// <summary>
    /// 拣货策略编码（弹框「切换策略」时回传；留空 = 该仓库优先级最高的拣货策略）。
    /// 推荐与真正下发必须用同一条编码，否则会出现「弹框看到的货源」和「实际下发的货源」不一致。
    /// </summary>
    public string? StrategyCode { get; set; }
}
