namespace Wms.Application;

/// <summary>
/// 序列号出库核销入参（库存 SN 页手工核销：只改 SN 状态，不重复扣库存）
/// </summary>
public class WriteOffSnInput
{
    /// <summary>要核销的序列号台账 Id 集合（必须全部为在库状态）</summary>
    public List<long> Ids { get; set; } = new();

    /// <summary>出库单号（可空，便于与出库单据对账）</summary>
    public string OutboundOrderNo { get; set; } = "";

    /// <summary>备注</summary>
    public string Remark { get; set; } = "";
}
