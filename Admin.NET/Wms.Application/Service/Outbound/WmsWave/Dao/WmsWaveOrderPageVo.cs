namespace Wms.Application;

/// <summary>
/// WmsWaveOrder 扩展 Vo —— 继承实体同构的 <see cref="WmsWaveOrderVo"/>，只补充【关联对象/回填】字段
/// 说明：Vo 与实体表字段一一对应；导航与服务层回填的信息不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsWaveOrderPageVo : WmsWaveOrderVo
{
    /// <summary>所属波次（导航，仅用于带出波次单号/名称，不落库）</summary>
    public WmsWaveVo? Wave { get; set; }

    /// <summary>出库单号（服务层按 OutboundOrderId 反查 wms_outbound_order 回填，查不到为 null）</summary>
    public string? OutboundOrderNo { get; set; }
}
