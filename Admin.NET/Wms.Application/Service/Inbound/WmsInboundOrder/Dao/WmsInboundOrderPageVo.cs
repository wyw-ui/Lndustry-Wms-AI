namespace Wms.Application;

/// <summary>
/// WmsInboundOrder 扩展 Vo —— 继承实体同构的 <see cref="WmsInboundOrderVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsInboundOrderPageVo : WmsInboundOrderVo
{
    /// <summary>收货仓库（导航）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    /// <summary>明细（导航）</summary>
    public List<WmsInboundOrderDetailPageVo> Details { get; set; } = new();
}

/// <summary>
/// 入库上架目标库位推荐行（免检收货提交前的弹框预览）：一行 = 「一个明细行 建议上架到哪几个库位」。
/// 候选来自 WMS通用策略表（入库策略 type=2）经策略模式分发排序后的前 N 个库位（默认托盘位）。
/// </summary>
public class WmsPutawayTargetRecommendVo
{
    /// <summary>入库单明细Id</summary>
    public long DetailId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>物料名称</summary>
    public string SkuName { get; set; } = "";

    /// <summary>应收数量</summary>
    public decimal ExpectQty { get; set; }

    /// <summary>候选目标库位（按策略排序，取前 N 个，前端弹框让用户确认/切换）</summary>
    public List<WmsPutawayLocationCandidateVo> Candidates { get; set; } = new();

    // ===== 本次推荐命中的策略（同一批推荐行取值相同，前端取首行展示「当前策略」即可） =====

    /// <summary>命中策略编码（空 = 该仓库未配置上架策略，走默认口径）</summary>
    public string StrategyCode { get; set; } = "";

    /// <summary>命中策略名称</summary>
    public string StrategyName { get; set; } = "";

    /// <summary>实际生效的分配规则（见 WmsAllocationRule，默认 EMPTY_LOCATION）</summary>
    public string AllocationRule { get; set; } = "";
}

/// <summary>上架候选库位（推荐弹框备选项）</summary>
public class WmsPutawayLocationCandidateVo
{
    /// <summary>库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>库位编码</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>库位状态（AVAILABLE/DISABLED/LOCKED 字符串契约值，见 WmsLocationStatus）</summary>
    public string Status { get; set; } = WmsLocationStatus.Available;

    /// <summary>库位类型（PALLET/BOX/FLOOR 等，见 WmsLocationType）</summary>
    public string LocationType { get; set; } = "";

    /// <summary>该库位是否已有托盘（空库位策略据此区分「无托盘空位」与「有托盘无货」）</summary>
    public bool HasPallet { get; set; }

    /// <summary>是否为无托盘且无货的真空位</summary>
    public bool IsEmpty { get; set; }

    /// <summary>剩余可放件数（-1 = 未配上限，不限）</summary>
    public decimal RemainQty { get; set; } = -1;

    /// <summary>剩余可承载重量（kg，-1 = 未配上限，不限）</summary>
    public decimal RemainWeight { get; set; } = -1;

    /// <summary>巷道行走代价（越小越近，就近策略排序依据，前端可作推荐理由展示）</summary>
    public decimal AisleWeight { get; set; }
}
