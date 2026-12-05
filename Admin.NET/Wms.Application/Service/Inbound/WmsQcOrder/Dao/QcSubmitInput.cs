namespace Wms.Application;

/// <summary>提交质检结果入参</summary>
public class QcSubmitInput
{
    /// <summary>质检单Id</summary>
    public long Id { get; set; }
    /// <summary>逐行质检结果</summary>
    public List<QcDetailInput> Details { get; set; }
    /// <summary>不合格处理方式</summary>
    public WmsDefectHandleEnum? DefectHandle { get; set; }
}
