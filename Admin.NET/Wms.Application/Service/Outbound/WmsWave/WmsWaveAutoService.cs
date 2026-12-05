using Microsoft.Extensions.Logging;

namespace Wms.Application;

/// <summary>
/// 出库波次自动成波服务（总开关开启才生效）：
/// ① 审核后/补偿任务查询「已审核未入波」订单，按配置策略分组；
/// ② 优先追加到同策略、同仓库、未下发且未满的自动波次，容量不足部分再新建波次；
/// ③ 入波统一复用 WmsWaveService：条件挂订单 + 同步 wms_wave_order + 累加订单数；
/// ④ 波次达到容量上限后更新状态为拣货中，复用 Issue 推荐库位并创建出库设备任务；
/// ⑤ 单组/单波失败只记日志，不回滚已审核订单，也不影响人工波次。
/// 【分层】查询 → 策略分组 → 执行；策略只做内存分组，不查库、不落库。
/// </summary>
public class WmsWaveAutoService : ITransient
{
    private readonly SqlSugarRepository<WmsOutboundOrder> _orderRep;
    private readonly SqlSugarRepository<WmsOutboundOrderDetail> _detailRep;
    private readonly SqlSugarRepository<WmsWave> _waveRep;
    private readonly WmsWaveStrategyConfigReaderService _config;
    private readonly WmsWaveService _waveService;
    private readonly ILogger<WmsWaveAutoService> _logger;

    public WmsWaveAutoService(
        SqlSugarRepository<WmsOutboundOrder> orderRep,
        SqlSugarRepository<WmsOutboundOrderDetail> detailRep,
        SqlSugarRepository<WmsWave> waveRep,
        WmsWaveStrategyConfigReaderService config,
        WmsWaveService waveService,
        ILogger<WmsWaveAutoService> logger)
    {
        _orderRep = orderRep;
        _detailRep = detailRep;
        _waveRep = waveRep;
        _config = config;
        _waveService = waveService;
        _logger = logger;
    }

    /// <summary>
    /// 审核后触发：满足策略的订单自动加入/追加波次，满波后按需自动下发。
    /// 【兼容】整段包 try/catch：自动逻辑异常（含开关读取失败）只记日志，绝不回滚/打断已成功的审核业务。
    /// </summary>
    [NonAction]
    public async Task TryJoinWaveAfterApproveAsync(long outboundOrderId)
    {
        try
        {
            if (outboundOrderId <= 0 || !await _config.IsAutoEnabledAsync()) return;
            await RunOnceAsync(new List<long> { outboundOrderId });
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "出库订单 {OrderId} 审核后自动入波失败，已跳过（审核业务不受影响）", outboundOrderId);
        }
    }

    /// <summary>补偿入口：① 扫描全部已审核未入波订单 → ② 按策略入波 → ③ 重试已满未下发的自动波次</summary>
    [NonAction]
    public async Task RunAutoAsync()
    {
        try
        {
            if (!await _config.IsAutoEnabledAsync()) return;
            await RunOnceAsync(null);
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "出库波次自动补偿任务失败，已跳过本轮");
        }
    }

    /// <summary>
    /// 一次自动成波编排：① 查询候选单 → ② 策略分组 → ③ 逐组追加/建波 → ④ 补偿已满未下发波次。
    /// 单组失败由 ProcessGroupSafelyAsync 隔离；本层兜底整体异常，保证 Job/审核钩子稳定。
    /// </summary>
    private async Task RunOnceAsync(List<long>? orderIds)
    {
        try
        {
            var candidates = await QueryJoinableAsync(orderIds);
            if (candidates.Count > 0)
            {
                var groups = await CalculateGroupsAsync(candidates);
                foreach (var group in groups)
                    await ProcessGroupSafelyAsync(group);
            }

            // ④ 候选单为空也要补偿：上一轮已满但下发失败的自动波次需要继续重试
            await IssueReadyWavesSafelyAsync();
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "出库波次自动成波失败，已跳过本次");
        }
    }

    /// <summary>
    /// 查询层：① 已审核未入波（可按单张审核订单过滤）→ ② 一次查出明细挂到订单。
    /// 明细只在内存使用，策略层不查库；不同仓库在分组阶段隔离。
    /// </summary>
    private async Task<List<WmsOutboundOrder>> QueryJoinableAsync(List<long>? orderIds)
    {
        var orders = await _orderRep.AsQueryable()
            .Where(o => !o.IsDelete && o.Status == WmsOutboundOrderStatusEnum.Approved && o.WaveId == null)
            .WhereIF(orderIds != null && orderIds.Count > 0, o => orderIds.Contains(o.Id))
            .OrderBy(o => o.CreateTime)
            .ToListAsync();
        if (orders.Count == 0) return new();

        var ids = orders.Select(o => o.Id).ToList();
        // 加载SKU：排除分类与SKU重合策略都依赖明细上的物料信息；策略层不再查库
        var details = await _detailRep.AsQueryable()
            .Includes(d => d.Sku)
            .Where(d => ids.Contains(d.OrderId))
            .ToListAsync();
        foreach (var order in orders)
            order.Details = details.Where(d => d.OrderId == order.Id).ToList();
        return orders;
    }

    /// <summary>
    /// 策略计算：① 按仓库隔离 → ② 读策略快照 → ③ 通用排除过滤 → ④ 准备策略上下文 → ⑤ 策略分组。
    /// 容量、排除项、结构模式均来自同一快照，避免重复读配置造成口径漂移。
    /// </summary>
    private async Task<List<AutoWaveGroup>> CalculateGroupsAsync(List<WmsOutboundOrder> candidates)
    {
        var result = new List<AutoWaveGroup>();
        foreach (var warehouseGroup in candidates.GroupBy(o => o.WarehouseId))
        {
            var warehouseId = warehouseGroup.Key;
            var config = await _config.GetStrategySnapshotAsync(warehouseId);

            // ③ 排除SKU/排除分类对所有策略统一前置生效
            var orders = FilterExcludedOrders(warehouseGroup.ToList(), config.RuleParams);
            if (orders.Count == 0) continue;

            var qtyMap = orders.ToDictionary(o => o.Id, o => o.Details.Sum(d => d.ExpectQty));
            var context = new WmsWaveStrategyContext
            {
                WarehouseId = warehouseId,
                Candidates = orders,
                MaxOrderCount = config.MaxOrderCount,
                MaxQty = config.MaxQty,
                RuleParams = config.RuleParams
            };

            // ④ SKU重合策略需要现有波次SKU索引；查询动作留在查询层，策略只消费结果
            if (config.Code == WmsWaveRule.SkuOverlap)
                context.OpenWaveSkuIndexes = await QueryOpenWaveSkuIndexesAsync(warehouseId);

            var grouped = WmsWaveStrategyRegistry.Get(config.Code).Group(context);
            foreach (var group in grouped)
            {
                group.WarehouseId = warehouseId;
                group.StrategyCode = config.Code;
                result.Add(new AutoWaveGroup
                {
                    Group = group,
                    WarehouseId = warehouseId,
                    Config = config,
                    OrderQtyMap = qtyMap
                });
            }
        }
        return result;
    }

    /// <summary>
    /// 通用排除过滤：① 排除SKU命中整单剔除 → ② 排除分类命中整单剔除 → ③ 剩余订单进入策略。
    /// 【口径】排除整单，不拆明细，避免下游拣货/复核数量守恒被破坏。
    /// </summary>
    private static List<WmsOutboundOrder> FilterExcludedOrders(List<WmsOutboundOrder> orders, WmsWaveRuleParams ruleParams)
    {
        var excludeSkuIds = ruleParams.ExcludeSkuIds.ToHashSet();
        var excludeCategoryIds = ruleParams.ExcludeCategoryIds.ToHashSet();
        if (excludeSkuIds.Count == 0 && excludeCategoryIds.Count == 0) return orders;

        return orders.Where(o => o.Details.All(d =>
            !excludeSkuIds.Contains(d.SkuId)
            && !excludeCategoryIds.Contains(d.Sku?.CategoryId ?? 0))).ToList();
    }

    /// <summary>
    /// 查询SKU重合策略可用的现有波次索引：① 开放自动波次 → ② 波次下订单 → ③ 订单明细SkuId集合。
    /// 只查同仓、同策略、待拣货、未下发、未删除波次，避免已下发波次被继续追加。
    /// </summary>
    private async Task<List<WmsWaveSkuIndex>> QueryOpenWaveSkuIndexesAsync(long warehouseId)
    {
        var waves = await _waveRep.AsQueryable()
            .Where(w => !w.IsDelete && w.AutoFlag && w.WarehouseId == warehouseId
                && w.StrategyCode == WmsWaveRule.SkuOverlap
                && w.Status == WmsWaveStatusEnum.Waiting && w.IssueTime == null)
            .Select(w => new { w.Id, w.Name })
            .ToListAsync();
        if (waves.Count == 0) return new();

        var waveIds = waves.Select(w => w.Id).ToList();
        var orderRows = await _orderRep.AsQueryable()
            .Where(o => !o.IsDelete && o.WaveId != null && waveIds.Contains(o.WaveId.Value))
            .Select(o => new { o.Id, WaveId = o.WaveId.Value })
            .ToListAsync();
        if (orderRows.Count == 0) return new();

        var orderIds = orderRows.Select(o => o.Id).ToList();
        var detailRows = await _detailRep.AsQueryable()
            .Where(d => orderIds.Contains(d.OrderId) && d.SkuId > 0)
            .Select(d => new { d.OrderId, d.SkuId })
            .ToListAsync();
        var orderWaveMap = orderRows.ToDictionary(o => o.Id, o => o.WaveId);

        return waves.Select(w => new WmsWaveSkuIndex
        {
            WaveId = w.Id,
            WaveName = w.Name,
            SkuIds = detailRows
                .Where(d => orderWaveMap.TryGetValue(d.OrderId, out var waveId) && waveId == w.Id)
                .Select(d => d.SkuId)
                .ToHashSet()
        }).ToList();
    }

    /// <summary>单组异常隔离：一组失败不影响其他组，也不影响已满波次补偿</summary>
    private async Task ProcessGroupSafelyAsync(AutoWaveGroup group)
    {
        try
        {
            await ProcessGroupAsync(group);
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "出库波次自动分组处理失败（分组={GroupKey}），已跳过", group.Group.GroupKey);
        }
    }

    /// <summary>
    /// 单组入波编排：① 有目标波次先追加 → ② 查同策略分组键匹配的未下发波次 → ③ 按容量追加 →
    /// ④ 剩余订单新建波次 → ⑤ 满波自动下发。失败只记日志，下发失败由Job补偿。
    /// </summary>
    private async Task ProcessGroupAsync(AutoWaveGroup group)
    {
        var remaining = group.Group.OrderIds.Distinct().ToList();

        // ① SKU重合策略命中的现有波次优先追加
        if (group.Group.TargetWaveId > 0)
            remaining = await AppendToTargetWaveAsync(group, remaining);
        if (remaining.Count == 0) return;

        var openWaves = await QueryOpenWavesAsync(group);
        foreach (var wave in openWaves)
        {
            if (remaining.Count == 0) break;

            var capacity = await QueryWaveCapacityAsync(wave.Id);
            var available = BuildRemainingCapacity(capacity, group.Config);
            var appendIds = TakeOrdersByCapacity(remaining, group.OrderQtyMap, available);
            if (appendIds.Count == 0) continue;

            if (!await AppendSafelyAsync(wave.Id, appendIds)) continue;
            remaining.RemoveAll(id => appendIds.Contains(id));
            await IssueIfFullSafelyAsync(wave.Id, group.Config);
        }

        if (remaining.Count == 0) return;
        var newWaveId = await CreateWaveSafelyAsync(group, remaining);
        if (newWaveId > 0) await IssueIfFullSafelyAsync(newWaveId, group.Config);
    }

    /// <summary>
    /// 追加到SKU重合策略命中的目标波次：① 校验目标波次仍可追加 → ② 按剩余容量取单 → ③ 追加并判断满波。
    /// 目标波次失效或容量不足时返回剩余订单，由后续新建波次兜底。
    /// </summary>
    private async Task<List<long>> AppendToTargetWaveAsync(AutoWaveGroup group, List<long> remaining)
    {
        var targetWave = await _waveRep.AsQueryable().FirstAsync(w =>
            w.Id == group.Group.TargetWaveId && !w.IsDelete && w.AutoFlag
            && w.WarehouseId == group.WarehouseId && w.StrategyCode == group.Config.Code
            && w.Status == WmsWaveStatusEnum.Waiting && w.IssueTime == null);
        if (targetWave == null) return remaining;

        var capacity = await QueryWaveCapacityAsync(targetWave.Id);
        var available = BuildRemainingCapacity(capacity, group.Config);
        var appendIds = TakeOrdersByCapacity(remaining, group.OrderQtyMap, available);
        if (appendIds.Count == 0) return remaining;
        if (!await AppendSafelyAsync(targetWave.Id, appendIds)) return remaining;

        remaining.RemoveAll(id => appendIds.Contains(id));
        await IssueIfFullSafelyAsync(targetWave.Id, group.Config);
        return remaining;
    }

    /// <summary>
    /// 查询可追加波次：同仓库、同策略、自动建、待拣货、未下发、未删除。
    /// 非FIFO策略按分组键（波次名称）再过滤，避免不同客户/结构/SKU分组混入同一波。
    /// </summary>
    private async Task<List<WmsWave>> QueryOpenWavesAsync(AutoWaveGroup group)
    {
        // 局部变量取值，避免 SqlSugar 表达式解析嵌套成员时生成异常 SQL
        var warehouseId = group.WarehouseId;
        var strategyCode = group.Config.Code;
        var groupKey = group.Group.GroupKey;

        var query = _waveRep.AsQueryable()
            .Where(w => !w.IsDelete && w.AutoFlag
                && w.Status == WmsWaveStatusEnum.Waiting && w.IssueTime == null
                && w.WarehouseId == warehouseId
                && w.StrategyCode == strategyCode);
        if (WmsWaveRule.NeedMatchGroupKey(strategyCode))
            query = query.Where(w => w.Name == groupKey);

        return await query.OrderBy(w => w.CreateTime).ToListAsync();
    }

    /// <summary>按波次剩余容量取订单：先判剩余单数，再判剩余数量；装不下的留给下一波，不拆单。</summary>
    private static List<long> TakeOrdersByCapacity(List<long> candidates,
        Dictionary<long, decimal> qtyMap, WaveRemainingCapacity available)
    {
        var picked = new List<long>();
        var pickedQty = 0m;
        foreach (var id in candidates)
        {
            if (picked.Count >= available.OrderLimit) break;
            var qty = qtyMap.TryGetValue(id, out var value) ? value : 0m;
            if (available.QtyLimit < decimal.MaxValue && pickedQty + qty > available.QtyLimit) continue;
            picked.Add(id);
            pickedQty += qty;
        }
        return picked;
    }

    /// <summary>
    /// 查询波次当前占用：① 取未删除的入波订单Id → ② 汇总应收数量 → ③ 返回当前单数/数量。
    /// 用于追加容量判断与满波判定；数据源与波次详情一致（wms_outbound_order.wave_id）。
    /// </summary>
    private async Task<WaveCapacity> QueryWaveCapacityAsync(long waveId)
    {
        var orderIds = await _orderRep.AsQueryable()
            .Where(o => o.WaveId == waveId && !o.IsDelete)
            .Select(o => o.Id)
            .ToListAsync();
        if (orderIds.Count == 0) return new WaveCapacity();

        var qtyList = await _detailRep.AsQueryable()
            .Where(d => orderIds.Contains(d.OrderId))
            .Select(d => d.ExpectQty)
            .ToListAsync();
        return new WaveCapacity
        {
            CurrentOrderCount = orderIds.Count,
            CurrentQty = qtyList.Sum()
        };
    }

    /// <summary>把配置容量换算成波次剩余容量；&lt;=0 的配置表示不限，用 int/decimal 最大值表示。</summary>
    private static WaveRemainingCapacity BuildRemainingCapacity(WaveCapacity capacity, WmsWaveStrategySnapshot config)
    {
        return new WaveRemainingCapacity
        {
            OrderLimit = config.MaxOrderCount > 0
                ? Math.Max(0, config.MaxOrderCount - capacity.CurrentOrderCount)
                : int.MaxValue,
            QtyLimit = config.MaxQty > 0
                ? Math.Max(0m, config.MaxQty - capacity.CurrentQty)
                : decimal.MaxValue
        };
    }

    /// <summary>满波判定：容量均不限视为建波即满；否则任一容量上限达到即触发自动下发。</summary>
    private static bool IsWaveFull(WaveCapacity capacity, WmsWaveStrategySnapshot config)
    {
        if (config.MaxOrderCount <= 0 && config.MaxQty <= 0) return true;
        return (config.MaxOrderCount > 0 && capacity.CurrentOrderCount >= config.MaxOrderCount)
            || (config.MaxQty > 0 && capacity.CurrentQty >= config.MaxQty);
    }

    /// <summary>追加异常隔离：单波追加失败不影响同组其他波次，失败订单继续尝试新建波次</summary>
    private async Task<bool> AppendSafelyAsync(long waveId, List<long> orderIds)
    {
        try
        {
            return await _waveService.AppendToWave(new AppendWaveInput
            {
                WaveId = waveId,
                OrderIds = orderIds
            });
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "自动波次 {WaveId} 追加订单失败，已跳过该波次", waveId);
            return false;
        }
    }

    /// <summary>
    /// 新建波次：复用人工 Add 同口径（条件挂订单 + 同步 wms_wave_order + 累加订单数），
    /// 并写入自动成波策略快照，便于列表/详情追溯本次分组依据。
    /// </summary>
    private async Task<long> CreateWaveSafelyAsync(AutoWaveGroup group, List<long> orderIds)
    {
        try
        {
            return await _waveService.Add(new AddWaveInput
            {
                OrderIds = orderIds,
                Name = group.Group.GroupKey,
                AutoFlag = true,
                StrategyCode = group.Config.Code,
                StrategyName = group.Config.Name,
                MaxOrderCount = group.Config.MaxOrderCount,
                MaxQty = group.Config.MaxQty
            });
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "出库波次自动建波失败（分组={GroupKey}），已跳过", group.Group.GroupKey);
            return 0;
        }
    }

    /// <summary>满波自动下发：① 开关判断 → ② 重新读当前容量 → ③ 满波则复用人工 Issue 推荐库位建设备任务</summary>
    private async Task IssueIfFullSafelyAsync(long waveId, WmsWaveStrategySnapshot config)
    {
        try
        {
            if (waveId <= 0 || !await _config.IsAutoIssueEnabledAsync()) return;
            var capacity = await QueryWaveCapacityAsync(waveId);
            if (!IsWaveFull(capacity, config)) return;

            // strategyCode 传 null：成波策略(FIFO/客户)与出库库位分配策略独立，
            // 下发仍走人工「创建出库任务」默认口径，保证自动/人工货源一致。
            await _waveService.Issue(waveId, null, null);
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "自动波次 {WaveId} 满波下发失败，留待补偿任务重试", waveId);
        }
    }

    /// <summary>补偿下发：扫描已满但仍待拣货且未下发的自动波次，逐波重试，避免审核钩子瞬时失败导致卡波。</summary>
    private async Task IssueReadyWavesSafelyAsync()
    {
        try
        {
            if (!await _config.IsAutoIssueEnabledAsync()) return;
            var waves = await _waveRep.AsQueryable()
                .Where(w => !w.IsDelete && w.AutoFlag
                    && w.Status == WmsWaveStatusEnum.Waiting && w.IssueTime == null)
                .OrderBy(w => w.CreateTime)
                .ToListAsync();
            foreach (var wave in waves)
                await IssueOneReadyWaveSafelyAsync(wave);
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "自动波次满波补偿扫描失败，已跳过本轮");
        }
    }

    /// <summary>单波补偿：① 读当前配置 → ② 策略码一致才按新配置判定满波 → ③ 满波则下发，失败只记日志</summary>
    private async Task IssueOneReadyWaveSafelyAsync(WmsWave wave)
    {
        try
        {
            var config = await _config.GetStrategySnapshotAsync(wave.WarehouseId);
            if (!string.Equals(wave.StrategyCode, config.Code, StringComparison.OrdinalIgnoreCase)) return;

            var capacity = await QueryWaveCapacityAsync(wave.Id);
            if (!IsWaveFull(capacity, config)) return;
            await _waveService.Issue(wave.Id, null, null);
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "自动波次 {WaveId} 补偿下发失败，已跳过", wave.Id);
        }
    }

    /// <summary>自动分组上下文：策略分组结果 + 当前仓库生效配置 + 订单数量映射（内存态，不落库）</summary>
    private sealed class AutoWaveGroup
    {
        public WmsWaveGroup Group { get; set; } = new();
        public long WarehouseId { get; set; }
        public WmsWaveStrategySnapshot Config { get; set; } = new();
        public Dictionary<long, decimal> OrderQtyMap { get; set; } = new();
    }

    /// <summary>波次占用快照：当前订单数 + 应收数量合计</summary>
    private sealed class WaveCapacity
    {
        public int CurrentOrderCount { get; set; }
        public decimal CurrentQty { get; set; }
    }

    /// <summary>波次剩余容量：订单数/数量上限；最大值表示不限</summary>
    private sealed class WaveRemainingCapacity
    {
        public int OrderLimit { get; set; } = int.MaxValue;
        public decimal QtyLimit { get; set; } = decimal.MaxValue;
    }
}
