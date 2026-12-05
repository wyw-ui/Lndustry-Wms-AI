namespace Wms.Application;

/// <summary>
/// 【上架预览】弹框的数据源（只读，不落库）：
///   展示「任务明细（物料/规格/数量/规格重量/总重/源暂存位）」+
///   「按所选上架策略排序后的候选目标库位」+「本次命中的策略信息」+「按承重算出的库位分布」。
/// 前端弹框切换策略 → 带 strategyCode 重新调本接口 → 候选与默认库位随策略变化；
/// 点「确认下发」时把选中库位随 issue 一起提交（issue 内部再按同策略兜底未指定行）。
/// </summary>
public class WmsPutawayIssuePreviewVo
{
    /// <summary>上架任务Id</summary>
    public long TaskId { get; set; }

    /// <summary>上架任务号</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>入库单号</summary>
    public string InboundOrderNo { get; set; } = "";

    /// <summary>仓库Id（策略按仓库隔离）</summary>
    public long WarehouseId { get; set; }

    /// <summary>命中策略编码（空 = 未配置上架策略，走默认口径）</summary>
    public string StrategyCode { get; set; } = "";

    /// <summary>命中策略名称</summary>
    public string StrategyName { get; set; } = "";

    /// <summary>实际生效的分配规则（见 WmsAllocationRule，默认 EMPTY_LOCATION）</summary>
    public string AllocationRule { get; set; } = "";

    /// <summary>任务明细（含推荐/已指定的目标库位）</summary>
    public List<WmsPutawayIssuePreviewRowVo> Details { get; set; } = new();
}

/// <summary>上架任务下发预览 · 明细行</summary>
public class WmsPutawayIssuePreviewRowVo
{
    /// <summary>上架任务明细Id（确认下发/上架完成时回传）</summary>
    public long DetailId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>物料编码</summary>
    public string SkuCode { get; set; } = "";

    /// <summary>物料名称</summary>
    public string SkuName { get; set; } = "";

    /// <summary>规格型号（弹框「规格」列）</summary>
    public string Spec { get; set; } = "";

    /// <summary>基本单位</summary>
    public string Unit { get; set; } = "";

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>容器/托盘编码</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>上架数量（件）</summary>
    public decimal Qty { get; set; }

    /// <summary>物料规格单件重量（kg，来自 wms_item_sku.weight）</summary>
    public decimal UnitWeight { get; set; }

    /// <summary>该明细总重量（kg）= Qty × UnitWeight</summary>
    public decimal TotalWeight { get; set; }

    /// <summary>源库位Id（收货暂存位）</summary>
    public long FromLocationId { get; set; }

    /// <summary>源库位编码</summary>
    public string FromLocationCode { get; set; } = "";

    /// <summary>目标库位Id：已指定则原值，未指定则默认取候选第一个（仅预览，下发时才落库）</summary>
    public long? ToLocationId { get; set; }

    /// <summary>目标库位编码（与 ToLocationId 对应，弹框直接显示，避免前端再转码）</summary>
    public string ToLocationCode { get; set; } = "";

    /// <summary>候选目标库位（按当前策略排序，前端下拉可直接切换）</summary>
    public List<WmsPutawayLocationCandidateVo> Candidates { get; set; } = new();

    /// <summary>策略库位分布：按策略顺序 + 规格重量/库位剩余承重，从前往后选库位，装不下才拆到这几个库位</summary>
    public List<WmsPutawayAllocationVo> Allocations { get; set; } = new();
}

/// <summary>
/// 上架策略 · 库位分布行：一个上架明细的数量被分解到某个目标库位的部分。
/// 各行 Qty 合计等于明细上架数量；按「规格重量 × 件数」与库位剩余承重分配，通常只占 1 个库位，装不下才拆多个。
/// RemainWeight / RemainCapacity = -1 表示对应维度未配置上限（不限）。
/// </summary>
public class WmsPutawayAllocationVo
{
    /// <summary>目标库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>目标库位编码</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>目标库位名称（与编码一起供弹框展示；库位未维护名称时为空）</summary>
    public string LocationName { get; set; } = "";

    /// <summary>该库位使用的托盘编码（无托盘库位由用户指定已有托盘；落库后传给设备任务）</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>该库位分配的上架数量（件）</summary>
    public decimal Qty { get; set; }

    /// <summary>该库位分配重量（kg）= Qty × UnitWeight</summary>
    public decimal Weight { get; set; }

    /// <summary>物料规格单件重量（kg）</summary>
    public decimal UnitWeight { get; set; }

    /// <summary>分配前该库位剩余承重（kg，-1 = 未配最大承重）</summary>
    public decimal RemainWeight { get; set; }

    /// <summary>分配前该库位容器剩余可放件数（-1 = 未配上限）</summary>
    public decimal RemainCapacity { get; set; }
}
