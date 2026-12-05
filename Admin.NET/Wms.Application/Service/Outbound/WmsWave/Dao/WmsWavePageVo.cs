namespace Wms.Application;

/// <summary>
/// WmsWave 扩展 Vo —— 继承实体同构的 <see cref="WmsWaveVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsWavePageVo : WmsWaveVo
{
    /// <summary>仓库（导航）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    /// <summary>波次下的出库订单（「详细」按钮展示）</summary>
    public List<WmsOutboundOrderPageVo> Orders { get; set; } = new();
}

/// <summary>
/// 出库货源推荐行（创建出库任务前的弹框预览）：
/// 按策略分配的结果，一行 = 「某订单明细 从某托盘/库位 出多少」。
/// </summary>
public class WmsOutboundRecommendVo
{
    /// <summary>出库订单Id</summary>
    public long OrderId { get; set; }

    /// <summary>出库单号</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>订单明细Id</summary>
    public long OrderDetailId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>物料名称</summary>
    public string SkuName { get; set; } = "";

    /// <summary>规格型号（弹框「规格」列，避免再联表）</summary>
    public string SkuSpec { get; set; } = "";

    /// <summary>基本单位（弹框数量列的单位提示用）</summary>
    public string SkuUnit { get; set; } = "";

    /// <summary>该明细剩余需求数量（应收 - 已拣）</summary>
    public decimal NeedQty { get; set; }

    /// <summary>本行建议出库数量（同一明细拆多库位时各行之和 = 需求）</summary>
    public decimal AllocQty { get; set; }

    /// <summary>货源库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>货源库位编码</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>托盘容器编码</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    // ===== 本次推荐命中的策略（同一批推荐行取值相同，前端取首行展示「当前策略」即可） =====
    // 说明：切换策略后前端重新调推荐接口，从首行读回这三个字段用于展示，避免额外开一个查询接口。

    /// <summary>命中策略编码（空 = 该仓库未配置拣货策略，走默认口径）</summary>
    public string StrategyCode { get; set; } = "";

    /// <summary>命中策略名称</summary>
    public string StrategyName { get; set; } = "";

    /// <summary>实际生效的分配规则（见 WmsAllocationRule）</summary>
    public string AllocationRule { get; set; } = "";
}
