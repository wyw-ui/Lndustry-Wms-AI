namespace Wms.Application;

/// <summary>容器装载明细分页入参</summary>
public class WmsContainerContentPageInput : WmsPageInput
{
    /// <summary>容器Id（按容器查看其装载内容）</summary>
    public long? ContainerId { get; set; }

    /// <summary>物料Id</summary>
    public long? SkuId { get; set; }

    /// <summary>内容状态（1在库/2锁定/3已清空）</summary>
    public WmsContainerContentStatusEnum? Status { get; set; }

    /// <summary>质量状态（1合格/2待检/3不合格/4冻结）</summary>
    public WmsContainerQualityEnum? QualityStatus { get; set; }
}
