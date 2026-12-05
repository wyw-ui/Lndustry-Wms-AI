namespace Wms.Application;

/// <summary>
/// 单行收货结果。
/// 【改造口径】容器编码 / 收货库位 / 上架目标库位不再由收货环节录入：
/// 容器后置到上架任务，上架库位由「上架策略」按策略 + 容量分配。
/// </summary>
public class ReceiveDetailInput
{
    /// <summary>入库单明细Id</summary>
    public long DetailId { get; set; }
    /// <summary>实收数量</summary>
    public decimal RecvQty { get; set; }
    /// <summary>批次号（留空则沿用单据上的批次）</summary>
    public string BatchNo { get; set; } = "";
    /// <summary>序列号列表（SN 物料必填：数量必须等于本次实收数量，每行一个 SN）</summary>
    public List<string> SnCodes { get; set; } = new();
}
