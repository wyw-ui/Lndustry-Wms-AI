namespace Wms.Application;

/// <summary>物料类型分页入参</summary>
public class WmsItemCategoryPageInput : WmsPageInput
{
    /// <summary>父级Id（0=一级类型）</summary>
    public long? ParentId { get; set; }
}
