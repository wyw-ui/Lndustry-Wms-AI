namespace Wms.Application;

/// <summary>单行质检结果</summary>
public class QcDetailInput
{
    /// <summary>质检明细Id</summary>
    public long DetailId { get; set; }
    /// <summary>合格数量</summary>
    public decimal PassQty { get; set; }
    /// <summary>不合格数量</summary>
    public decimal FailQty { get; set; }
    /// <summary>备注</summary>
    public string Remark { get; set; } = "";
}
