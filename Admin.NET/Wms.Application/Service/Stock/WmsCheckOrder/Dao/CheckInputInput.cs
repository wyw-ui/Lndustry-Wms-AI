namespace Wms.Application;

/// <summary>录入实盘数入参</summary>
public class CheckInputInput
{
    /// <summary>盘点单Id</summary>
    public long Id { get; set; }
    /// <summary>逐行实盘结果</summary>
    public List<CheckDetailInput> Details { get; set; }
}
