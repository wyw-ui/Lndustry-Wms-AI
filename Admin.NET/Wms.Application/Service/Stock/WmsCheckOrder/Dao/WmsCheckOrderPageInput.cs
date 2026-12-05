namespace Wms.Application;

/// <summary>盘点单分页入参</summary>
public class WmsCheckOrderPageInput : WmsPageInput
{
    /// <summary>盘点范围</summary>
    public WmsCheckScopeEnum? Scope { get; set; }
    /// <summary>单据状态</summary>
    public WmsCheckStatusEnum? Status { get; set; }
}
