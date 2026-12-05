namespace Wms.Application;

/// <summary>单行盘点结果（已有行只改实盘数；DetailId=0 表示新增物料行）</summary>
public class CheckDetailInput
{
    /// <summary>盘点明细Id（0 = 新增物料行，需带 SkuId/LocationId）</summary>
    public long DetailId { get; set; }
    /// <summary>实盘数量</summary>
    public decimal RealQty { get; set; }

    // ---------------- 以下仅在 DetailId=0（新增行）时使用 ----------------
    /// <summary>物料Id</summary>
    public long SkuId { get; set; }
    /// <summary>库位Id</summary>
    public long LocationId { get; set; }
    /// <summary>批次号（可空）</summary>
    public string? BatchNo { get; set; }
    /// <summary>容器编码（空则取该库位当前托盘）</summary>
    public string? ContainerCode { get; set; }
}
