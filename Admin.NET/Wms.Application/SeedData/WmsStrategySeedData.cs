namespace Wms.Application;

// ============================================================================
// WMS 通用策略 种子数据（wms_strategy 全局模板，2026-11-05）
//
// 【为什么需要】
//   1）策略表按仓库隔离，但新仓库不可能每次都手工配 12 条策略（入库 6 + 出库 6）；这里提供 warehouse_id = 0 的
//      「全局模板」，WmsStrategyDispatcher.ResolveAsync 在仓库没有配置时回退到模板，开箱即用；
//   2）前端「切换策略」下拉也需要有可选策略，否则弹框里只有一个空选项。
//
// 【策略类型 · 2026-11 语义】
//   1 = 出库策略（对托盘装载行排序：整托优先/FIFO/FEFO/LIFO/波次拣选/清空优先）
//   2 = 入库策略（对候选目标库位排序：固定/空位/就近/合并混放/属性匹配/托盘散堆）
//
// 【每条策略 Remark = 该策略实际执行的排序规则】与 Strategy/Inbound、Strategy/Outbound 目录下
//   同名 sealed 策略类的 OrderByRule 一一对应，按「① ② ③」写清排序键的先后顺序。
//   公共部分由基类统一，不在每条备注里重复：
//     入库 InboundStrategyBase：只按「可选库位」排序，最后追加
//       「可用状态 → 排 → 列 → 层 → 编码 → Id」基础序兜底；可用性与已满过滤在查询阶段完成；
//     出库 OutboundStrategyBase：最后追加 Id 兜底序，保证结果确定可复现。
//   改规则时请同步改「策略类 → 本处 Remark → WmsAllocationRule 规则清单描述」，保证页面显示 = 实际执行。
//
// 【默认口径】同类型内 Priority 最小的一条生效：入库 = 空库位(100)，出库 = 整托优先(50)；
//   其余策略作为「可切换项」，在出库/入库弹框的策略下拉里选择后按对应规则重新推荐。
//
// 【启动行为】[IgnoreUpdateSeed] 只增不改：用户已在页面调整过的同 Id 行不会被刷回；
//   新建仓库时可在策略管理页复制模板或直接新增仓库级策略（仓库级优先于模板）。
//
// 【Id 分配】取 130000000087x~88x 段（避开字典 81x/82x/83x/84x、波次 85x、编码规则 86x 段）。
//
// 【字段范围 · 2026-11 精简】种子只赋业务必要列，**不包含**已删除的 5 个字段：
//   enable_same_item_cluster / assistant_rule / enable_lane_balance / balance_dimension / load_diff_threshold。
//   实体属性已删，DDL 需手工 DROP COLUMN（SqlSugar CodeFirst 不会删列）；同品聚拢能力改由
//   allocation_rule = MERGE（合并/混放）策略类实现，种子里的 PUTAWAY_MERGE 就是它的模板。
// ============================================================================

/// <summary>WMS 通用策略种子（全局模板 warehouse_id=0，入库 6 条 + 出库 6 条，共 12 条规则）</summary>
[IgnoreUpdateSeed]
public class WmsStrategySeedData : ISqlSugarEntitySeedData<WmsStrategy>
{
    private static readonly DateTime SeedTime = DateTime.Parse("2026-11-05 00:00:00");

    public IEnumerable<WmsStrategy> HasData()
    {
        // ===== 入库策略（strategy_type = 2）=====
        // 【公共】① 查询阶段得到可选库位（排除缓存位/状态不可用/已满）→ ② 下列规则键 → ③ 基础序兜底（状态/排/列/层/编码/Id）
        yield return Seed(1300000000871, "PUTAWAY_FIXED", "入库策略-固定库位", WmsStrategyTypeEnum.Inbound,
            WmsAllocationRule.FixedLocation, 130,
            "① 可选库位；② 不叠加额外规则键，直接按基础序「可用状态→排→列→层→编码→Id」确定性落位；③ 同一物料恒定命中同一库位。将来接 SKU↔库位绑定表只需改本类");
        yield return Seed(1300000000872, "PUTAWAY_EMPTY", "入库策略-空库位", WmsStrategyTypeEnum.Inbound,
            WmsAllocationRule.EmptyLocation, 100,
            "默认策略。① 可选库位；② 空位三档：无托盘空位→有托盘无货→已有货的未满位；③ 同档按剩余可放件数降序；④ 基础序兜底。优先全新空位，避免同库位混放多品");
        yield return Seed(1300000000873, "PUTAWAY_NEAREST", "入库策略-就近邻近", WmsStrategyTypeEnum.Inbound,
            WmsAllocationRule.Nearest, 110,
            "① 可选库位；② 巷道行走代价 AisleWeight 升序（=排×1000+列×10+前后位，越小越近）；③ 低层优先；④ 剩余可承载重量降序（不限视为最大）；⑤ 基础序兜底");
        yield return Seed(1300000000874, "PUTAWAY_MERGE", "入库策略-合并混放", WmsStrategyTypeEnum.Inbound,
            WmsAllocationRule.Merge, 120,
            "① 可选库位；② 已有同 SKU 的库位优先；③ 同品在库数量降序（同品集中）；④ 已有货优先于空位；⑤ 基础序兜底。同品聚拢，出库拣货少走位");
        yield return Seed(1300000000875, "PUTAWAY_ATTRIBUTE", "入库策略-属性匹配", WmsStrategyTypeEnum.Inbound,
            WmsAllocationRule.AttributeMatch, 140,
            "① 可选库位；② 同规格托盘优先（库位已有物料规格=本次物料规格）；③ 库位类型匹配物料单位（托/箱→PALLET/BOX，其余→FLOOR）；④ 承重满足优先；⑤ 基础序兜底");
        yield return Seed(1300000000876, "PUTAWAY_PALLET", "入库策略-托盘散堆", WmsStrategyTypeEnum.Inbound,
            WmsAllocationRule.PalletStack, 150,
            "① 可选库位；② 库位类型 PALLET→BOX→FLOOR→其它；③ 基础序兜底。整托上架优先托盘位，避免整托货被拆到地堆");

        // ===== 出库策略（strategy_type = 1）=====
        // 【公共】① 下列规则键 → ② Id 兜底序；仅「整托优先」再叠加「整托满足组优先 + 不足组最少组合」最少创建设备任务
        // （其它规则的主序不被数量重排覆盖，需求量不同也保持同一条策略的先后关系）
        // 整托优先 Priority=50 最小 → 仓库未配置策略时默认命中
        yield return Seed(1300000000882, "PICK_PALLET_FIRST", "出库策略-整托优先（默认）", WmsStrategyTypeEnum.Outbound,
            WmsAllocationRule.PalletFirst, 50,
            "默认策略。① 单托盘可用量≥本明细需求量的行优先；② 多个够用托盘按装载时间升序（FIFO）；③ 可用量降序；④ Id 兜底。叠加最少任务优化后，同规格尽量同库位出库");
        yield return Seed(1300000000877, "PICK_FIFO", "出库策略-先进先出", WmsStrategyTypeEnum.Outbound,
            WmsAllocationRule.Fifo, 100,
            "① 装载/入库时间升序（空时间视为最早）；② Id 升序兜底。先入库的托盘先出");
        yield return Seed(1300000000878, "PICK_FEFO", "出库策略-先到期先出", WmsStrategyTypeEnum.Outbound,
            WmsAllocationRule.Fefo, 110,
            "① 批次失效日期升序（无到期日/无批次排最后）；② 装载时间升序；③ Id 兜底。效期近的先出，适合食品/医药");
        yield return Seed(1300000000879, "PICK_LIFO", "出库策略-后进先出", WmsStrategyTypeEnum.Outbound,
            WmsAllocationRule.Lifo, 120,
            "① 装载时间降序；② Id 降序；③ 基类 Id 兜底序。最新入库的托盘先出，适合堆叠存放");
        yield return Seed(1300000000880, "PICK_WAVE", "出库策略-波次拣选", WmsStrategyTypeEnum.Outbound,
            WmsAllocationRule.WaveBatch, 130,
            "① 库位编码升序聚簇（无库位编码排最后）；② 同库位内装载时间升序（FIFO）；③ Id 兜底。同库位一次拣完，减少往返");
        yield return Seed(1300000000881, "PICK_REPLENISH", "出库策略-补货清空优先", WmsStrategyTypeEnum.Outbound,
            WmsAllocationRule.ReplenishFirst, 140,
            "① 剩余可用量升序（Quantity−LockedQuantity，尾货先清空）；② 装载时间升序；③ Id 兜底。适合货位紧张、快速腾出货位");
    }

    /// <summary>构造一条全局模板策略（warehouse_id=0，仓库快照显示「全局模板」）</summary>
    private static WmsStrategy Seed(long id, string code, string name, WmsStrategyTypeEnum type,
        string allocationRule, int priority, string remark) => new()
    {
        Id = id,
        StrategyCode = code,
        StrategyName = name,
        WarehouseId = 0,
        WarehouseCode = "GLOBAL",
        WarehouseName = "全局模板",
        StrategyType = type,
        Priority = priority,
        AllocationRule = allocationRule,
        SortOrder = priority,
        Status = WmsStrategyStatusEnum.Enable,
        Remark = remark,
        IsDelete = false,
        CreateTime = SeedTime,
        UpdateTime = SeedTime
    };
}
