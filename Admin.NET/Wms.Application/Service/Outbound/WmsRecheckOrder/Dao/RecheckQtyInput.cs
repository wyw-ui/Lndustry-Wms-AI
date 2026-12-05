namespace Wms.Application;

/// <summary>复核数量入参（复核包装 → 明细逐条手工核对）</summary>
public class RecheckQtyInput
{
    /// <summary>复核单Id</summary>
    public long RecheckOrderId { get; set; }
    /// <summary>出库订单明细Id</summary>
    public long DetailId { get; set; }
    /// <summary>复核数量（手工录入的实际核对数）</summary>
    public decimal RecheckQty { get; set; }
}
