namespace Wms.Application;

/// <summary>批次分页入参</summary>
public class WmsBatchPageInput : WmsPageInput
{
    /// <summary>物料Id</summary>
    public long? SkuId { get; set; }
}
