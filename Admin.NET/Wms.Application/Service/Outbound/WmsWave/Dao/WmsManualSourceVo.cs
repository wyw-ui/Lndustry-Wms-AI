namespace Wms.Application;

/// <summary>
/// 手动选库位 · 可选货源行：按「当前订单仓库 + 订单明细的物料规格」从托盘装载明细取出的可用库位。
/// 【口径】与策略分配候选池一致：货在库位上、未清空、可用量 = Quantity - LockedQuantity > 0；
///   批次只作展示，具体出哪一批由操作员在这里指定。
/// 【数量口径】每行附带该规格在单据明细中的配置数量与剩余需求（同规格多张明细/多张订单合并汇总），
///   提交时按规格校验「手动选择数量合计 = 剩余需求」，前端提示、后端强校验。
/// </summary>
public class WmsManualSourceVo
{
    /// <summary>装载明细Id（下发时回传，后端按 Id 回查实物，不信任前端业务字段）</summary>
    public long ContentId { get; set; }

    /// <summary>物料规格Id</summary>
    public long SkuId { get; set; }

    /// <summary>规格号码（物料编码）</summary>
    public string SkuCode { get; set; } = "";

    /// <summary>物料名称</summary>
    public string SkuName { get; set; } = "";

    /// <summary>规格型号</summary>
    public string Spec { get; set; } = "";

    /// <summary>库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>库位编码</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>托盘/容器编码</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>批次号（仅展示；出库完成后按实际出库内容回写订单明细批次）</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>可出数量 = 装载数量 - 已锁定数量</summary>
    public decimal AvailableQty { get; set; }

    /// <summary>该规格在单据明细中的配置数量合计（ExpectQty 汇总，供页面对照）</summary>
    public decimal ExpectQty { get; set; }

    /// <summary>该规格剩余需求数量合计（ExpectQty - PickedQty 汇总；手动选择数量必须与之相等）</summary>
    public decimal NeedQty { get; set; }
}

/// <summary>
/// 手动选库位 · 下发入参：只传装载明细Id + 本次出库数量。
/// SKU / 仓库 / 库位 / 托盘 / 批次全部由后端按 Id 回查校验，前端不传业务字段，避免伪造货源；
/// 需求数量同样以单据明细为准，后端按规格强校验「提交合计 = 明细剩余需求」。
/// </summary>
public class WmsManualSourceInput
{
    /// <summary>装载明细Id</summary>
    public long ContentId { get; set; }

    /// <summary>本次从该库位出库的数量（须 ≤ 可出数量、≤ 订单明细剩余需求）</summary>
    public decimal Qty { get; set; }
}
