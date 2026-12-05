namespace Wms.Application;

/// <summary>打包信息入参</summary>
public class PackageInput
{
    /// <summary>复核单Id</summary>
    public long Id { get; set; }
    /// <summary>包裹数量</summary>
    public int PackageCount { get; set; }
    /// <summary>总重量(kg)</summary>
    public decimal TotalWeight { get; set; }
    /// <summary>物流方式</summary>
    public string ExpressType { get; set; } = "";
    /// <summary>物流单号</summary>
    public string ExpressNo { get; set; } = "";
}
