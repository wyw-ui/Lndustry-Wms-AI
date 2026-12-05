namespace Wms.Application;

/// <summary>单行拣货结果</summary>
public class PickDetailInput
{
    /// <summary>拣货明细Id</summary>
    public long DetailId { get; set; }
    /// <summary>实拣数量</summary>
    public decimal ActualQty { get; set; }
}
