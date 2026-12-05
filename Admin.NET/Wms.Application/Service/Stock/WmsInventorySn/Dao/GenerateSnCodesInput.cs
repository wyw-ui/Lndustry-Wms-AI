namespace Wms.Application;

/// <summary>
/// 自动生成序列号入参（SN 物料收货补号 / 手工批量取号使用）
/// 生成规则取编码规则表 bizCode = SN_NO，页面可在「编码规则」里调整前缀/位数/重置周期。
/// </summary>
public class GenerateSnCodesInput
{
    /// <summary>仓库Id（序列号同仓库同物料唯一，取号时用于查重）</summary>
    public long WarehouseId { get; set; }

    /// <summary>物料Id（必须启用 SN 管理）</summary>
    public long SkuId { get; set; }

    /// <summary>生成数量（1 ~ 1000，按实收件数逐件生成）</summary>
    public int Count { get; set; }
}
