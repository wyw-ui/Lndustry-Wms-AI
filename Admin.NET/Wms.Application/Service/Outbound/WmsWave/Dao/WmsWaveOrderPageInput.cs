namespace Wms.Application;

/// <summary>
/// 波次-订单关联分页入参（简单标量走查询串：?waveId=xxx &amp; status=1 &amp; keyword=CK…）
/// Keyword 用基类 BaseFilter 的（勿重复声明，见 WmsPageInput 注释），此处语义 = 出库单号模糊匹配 / 出库单Id 精确匹配。
/// </summary>
public class WmsWaveOrderPageInput : WmsPageInput
{
    /// <summary>波次Id 过滤（空=全部）</summary>
    public long? WaveId { get; set; }

    /// <summary>状态过滤（1已到货 2已拣选 3已分类 4已打包 5已取消；空=全部）</summary>
    public WmsWaveOrderStatusEnum? Status { get; set; }
}
