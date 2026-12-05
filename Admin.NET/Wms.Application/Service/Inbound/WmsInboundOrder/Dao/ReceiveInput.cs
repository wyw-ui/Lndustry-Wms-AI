namespace Wms.Application;

/// <summary>提交收货入参：明细行的实收结果</summary>
public class ReceiveInput
{
    /// <summary>入库单Id</summary>
    public long Id { get; set; }
    /// <summary>收货明细</summary>
    public List<ReceiveDetailInput> Details { get; set; }
}
