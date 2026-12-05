namespace Wms.Application;

/// <summary>编码规则分页入参</summary>
public class WmsEncodingRulePageInput : WmsPageInput
{
    /// <summary>场景（1库位/2入库单/3出库单/4波次/9其他）</summary>
    public WmsEncodingRuleSceneEnum? SceneType { get; set; }

    /// <summary>状态（1启用/0停用）</summary>
    public WmsEncodingRuleStatusEnum? Status { get; set; }
}
