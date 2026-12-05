namespace Wms.Application;

/// <summary>库存操作单分页入参</summary>
public class WmsMovementPageInput : WmsPageInput
{
    /// <summary>操作类型</summary>
    public WmsMovementTypeEnum? Type { get; set; }
    /// <summary>单据状态</summary>
    public WmsMovementStatusEnum? Status { get; set; }
}
