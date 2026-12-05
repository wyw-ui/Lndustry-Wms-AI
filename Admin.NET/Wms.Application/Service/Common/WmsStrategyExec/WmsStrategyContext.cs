namespace Wms.Application;

// ============================================================================
// 【统一策略上下文】出入库策略的唯一输入契约（策略模式里的 Context 角色）
//
// 【为什么统一】旧实现有 WmsRecommendContext / WmsLocationSortContext / WmsPickSortContext
//   三套上下文，「仓库 / 策略 / 物料 / 数量」在请求级与策略级反复拷贝，逐明细行还要重建排序上下文；
//   现在收敛为「1 个公共基类 + 2 个按类型隔离的派生上下文」，策略只读上下文、不查库、不落库。
//
// 【四步主链路】调用方（WmsInboundStrategyExecutor → WmsPutawayAllocationService）严格按序执行：
//   ① 统一查询条件库位：解析策略 → SQL 查「本仓库/可用状态/非缓存/允许类型」并按承载快照排除已满，
//      得到可选库位池与三类快照（可用性过滤只在这一步做）；
//   ② 执行策略排序：按策略编码/规则码从注册表取实现，只对可选库位给出「规则序 + 基础序」；
//   ③ 规格物料数量匹配：ForItem 派生本行规格/数量/单件重量，取前 N 返回有序结果；
//   ④ 处理给前端推荐：由 WmsPutawayRecommendBuilder 把有序库位映射成弹框推荐项（只此一个入口）。
//
// 【出入库隔离】WmsInboundStrategyContext（Strategy/Inbound/）只见库位，
//   WmsOutboundStrategyContext（Strategy/Outbound/）只见托盘装载行；
//   两类策略实现、目录、输入互不交叉，新增规则只需在对应目录加一个继承基类的 sealed 类。
// ============================================================================

/// <summary>
/// 统一策略上下文基类：所有策略共享「哪个仓 / 哪条规则 / 什么物料 / 多少量」。
/// ① 字段统一；② 入参校验统一（Validate + ValidateCore 可扩展）；③ 规则码统一（Rule）。
/// </summary>
public abstract record WmsStrategyContext
{
    /// <summary>仓库Id（策略与候选池按仓库隔离；0 = 只查全局模板）</summary>
    public long WarehouseId { get; init; }

    /// <summary>策略类型：1 出库 / 2 入库（决定取哪张规则分发表）</summary>
    public WmsStrategyTypeEnum StrategyType { get; init; } = WmsStrategyTypeEnum.Inbound;

    /// <summary>按策略编码解析到的策略（null = 未配置，走该类型默认规则）</summary>
    public WmsStrategy? Strategy { get; init; }

    /// <summary>实际生效的规则码：策略配置优先，未配置统一回落 DefaultOf（口径唯一）</summary>
    public string Rule => Strategy?.AllocationRule ?? WmsAllocationRule.DefaultOf(StrategyType);

    /// <summary>本次处理的物料Id（入库待上架 / 出库待拣选）</summary>
    public long SkuId { get; init; }

    /// <summary>本次处理数量：入库 = 上架数量，出库 = 需求量（供承载匹配与整托优先判断）</summary>
    public decimal Qty { get; init; }

    /// <summary>物料档案（规格/单位/重量；可能为空 = 未维护或已删除）</summary>
    public WmsItemSku? Sku { get; init; }

    /// <summary>物料单件重量（kg，0 = 未维护，承重维度视为不限）</summary>
    public decimal UnitWeight => Sku?.Weight ?? 0;

    /// <summary>物料规格（属性匹配策略判断「同规格托盘」；空 = 不做规格匹配）</summary>
    public string SkuSpec => Sku?.Spec ?? "";

    /// <summary>
    /// ① 统一入参校验：公共字段 + 派生上下文自己的字段（ValidateCore）。
    /// 【分层边界】此处只校验「策略上下文公共字段」（仓库/类型/物料/数量），与执行器入口的 type 校验、
    /// 解析器的策略类型校验各有职责、触发时机不同，刻意保留各自的校验点，不合并避免改变失败顺序。
    /// </summary>
    public void Validate()
    {
        if (WarehouseId < 0) throw Oops.Oh("仓库Id不能为负数");
        if (!Enum.IsDefined(StrategyType)) throw Oops.Oh($"不支持的策略类型（{(int)StrategyType}）");
        if (SkuId < 0) throw Oops.Oh("物料Id不能为负数");
        if (Qty < 0) throw Oops.Oh("业务数量不能为负数");
        ValidateCore();
    }

    /// <summary>② 派生上下文扩展点：只校验自己新增的字段，新增上下文无需改基类</summary>
    protected virtual void ValidateCore() { }
}
