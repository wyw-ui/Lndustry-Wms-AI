namespace Wms.Application;

/// <summary>
/// 【出库策略 · 独立执行器】只处理「候选托盘装载行怎么排序、先拣哪一行」，
/// 与入库的「找哪个库位」完全隔离：独立文件、独立上下文（WmsOutboundStrategyContext）、
/// 独立实现目录（Strategy/Outbound/），不感知库位承重与上架分配。
/// 【执行顺序】① 组装统一出库上下文 → ② 按 Rule 取实现排序
/// → ③ 仅「整托优先」叠加最少出库任务次级优化（整托满足优先、其余按可用量降序与库位编码聚簇）。
/// </summary>
public class WmsOutboundStrategyExecutor : ITransient
{
    /// <summary>【兼容入口】已解析策略的出库行排序，内部走统一上下文与规则分发</summary>
    public List<WmsContainerContent> SortPickSources(
        List<WmsContainerContent> rows, WmsStrategy? strategy = null, decimal needQty = 0)
    {
        if (rows == null || rows.Count == 0) return rows ?? new List<WmsContainerContent>();
        var context = BuildSortContext(rows[0].Container?.WarehouseId ?? 0, rows, strategy, needQty);
        return SortByStrategy(context);
    }

    /// <summary>① 组装统一出库上下文：公共字段走基类，出库派生只见 Rows，不带任何入库快照</summary>
    private static WmsOutboundStrategyContext BuildSortContext(
        long warehouseId, List<WmsContainerContent> rows, WmsStrategy? strategy, decimal needQty) => new()
    {
        WarehouseId = warehouseId,
        StrategyType = WmsStrategyTypeEnum.Outbound,
        Strategy = strategy,
        SkuId = rows.Count > 0 ? rows[0].SkuId : 0,
        Qty = needQty,
        Rows = rows
    };

    /// <summary>
    /// ② 规则排序：默认 PALLET_FIRST；FEFO 看批次失效日期；LIFO 反向；波次拣选按库位聚簇；
    /// 补货/清空优先按剩余可用量升序。
    /// ③ 次级优化只对「整托优先」叠加——最少任务本身就是该规则的语义，其它规则（FIFO/FEFO/LIFO/波次/清空）
    ///   的主序不能被「可用量降序」覆盖，否则同一条策略会因需求量不同而出现两套顺序。
    /// 入参校验由策略基类统一执行。
    /// </summary>
    private static List<WmsContainerContent> SortByStrategy(WmsOutboundStrategyContext context)
    {
        var strategy = WmsAllocationStrategyRegistry.GetOutbound(context.Rule);
        var sorted = strategy.Sort(context);
        return strategy.Rule == WmsAllocationRule.PalletFirst
            ? ApplyLeastTasks(sorted, context.NeedQty)
            : sorted;
    }

    /// <summary>
    /// ③ 次级优化 · 最少创建出库任务：少占一个托盘就少建一条任务。
    ///   ① 单个托盘可用量 ≥ 需求量的行（整托满足）优先，组内保持策略原序；
    ///   ② 其余行按可用量降序贪心（最少组合），同量按库位编码聚簇、再按策略原序兜底保证结果确定。
    /// 需求量为 0（只排序、不分配）时原样返回。
    /// </summary>
    private static List<WmsContainerContent> ApplyLeastTasks(List<WmsContainerContent> sorted, decimal needQty)
    {
        if (needQty <= 0 || sorted.Count <= 1) return sorted;

        var indexed = sorted.Select((row, index) => (Row: row, Index: index,
            Avail: Math.Max(0, row.Quantity - row.LockedQuantity))).ToList();
        var full = indexed.Where(x => x.Avail >= needQty);
        var rest = indexed.Where(x => x.Avail < needQty)
            .OrderByDescending(x => x.Avail)
            .ThenBy(x => x.Row.Location?.Code ?? WmsAllocationSortHelper.EmptyLastKey, StringComparer.Ordinal)
            .ThenBy(x => x.Index);
        return full.Concat(rest).Select(x => x.Row).ToList();
    }
}
