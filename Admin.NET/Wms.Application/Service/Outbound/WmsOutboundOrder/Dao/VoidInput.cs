namespace Wms.Application;

/// <summary>作废入参</summary>
public class VoidInput
{
    /// <summary>单据Id</summary>
    public long Id { get; set; }
    /// <summary>作废原因</summary>
    public string Reason { get; set; } = "";
}
