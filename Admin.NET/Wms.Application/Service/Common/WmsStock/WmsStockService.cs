namespace Wms.Application;

/// <summary>
/// 【设计模式 · 门面模式 Facade】库存变更统一入口
///
/// 为什么必须有它：
///   库存是 WMS 里最容易写错的地方——增减、冻结、移库、盘点都要改 WmsInventory，
///   如果每个业务服务都自己 UPDATE，很快就会出现「改了库存没写流水」「可用数和冻结数对不上」。
///   这里把「校验 → 原子更新库存 → 追加流水 → 刷新库位状态」封装成唯一入口，
///   业务服务（入库/出库/上架/盘点）只管调用，不许直接碰 WmsInventory 表。
///
/// 并发说明：
///   所有库存更新都用 SQL 层的自增语句（SET Qty = Qty ± n）并附带可用量校验条件，
///   由数据库保证原子性，避免「读出来算完再写回去」的丢失更新问题。
/// </summary>
public class WmsStockService : ITransient
{
    private readonly SqlSugarRepository<WmsInventory> _invRep;
    private readonly SqlSugarRepository<WmsLocation> _locRep;
    // 托盘装载明细 = 实物口径；wms_inventory.Qty = 实物在库总数（SUM(Quantity)），
    // LockedQty = 出库锁定量（出库单审核通过即锁定、作废释放、出库完成随结算释放），业务直接维护、刷新绝不覆盖，
    // AvailableQty = Qty - LockedQty - FrozenQty（见 WmsInventory）。
    // 补缺行只按装载汇总对齐 Qty；全量对齐由台账页「刷新统计总库存」触发，
    // 平时业务动作走 In/Out/Lock/ReleaseLocked/AdjustAsync。
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    // 库存流水统一写入口（RecordAsync）：出入库/移库/盘点改完账后都经它留痕
    private readonly WmsInventoryHistoryService _history;

    public WmsStockService(SqlSugarRepository<WmsInventory> invRep,
        SqlSugarRepository<WmsLocation> locRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        WmsInventoryHistoryService history)
    {
        _invRep = invRep;
        _locRep = locRep;
        _contentRep = contentRep;
        _history = history;
    }

    /// <summary>
    /// 入库：增加库存总数（目标行不存在时新建一行——收货/盘盈入到空库位是合法场景）
    /// </summary>
    public Task InAsync(WmsStockChangeInput input) => ChangeQtyAsync(input, input.Qty, createIfMissing: true);

    /// <summary>
    /// 出库：扣减库存总数，可用量不足直接抛错（可用 = 总数 - 冻结数）。
    /// 目标行不存在直接报错而不是静默建行：扣减只会发生在「已有账」的行上，
    /// 静默新建 0 库存行会让可用不足被掩盖、并留下垃圾行。
    /// </summary>
    public Task OutAsync(WmsStockChangeInput input) => ChangeQtyAsync(input, -input.Qty, createIfMissing: false);

    /// <summary>
    /// 入库落位留痕：收货时已 InAsync 入过总账的货（上架设备任务），任务完成落到目标库位时
    /// 不再重复增加 Qty，只刷新最近入库时间并追加一条 delta=0 的入库流水（库位/托盘/来源单据可追溯）。
    /// 与 MoveAsync 同口径——位置变化不改总量，但「改账必留痕」；业务侧仍只经本门面碰台账与流水。
    /// 行不存在直接报错（与出库/移库一致），避免凭空建出 0 库存的幽灵账。
    /// </summary>
    public async Task LocateInboundAsync(WmsStockChangeInput input)
    {
        if (input.Qty <= 0) throw Oops.Oh("库存变动数量必须大于 0");

        var inv = await GetOrCreateAsync(input, createIfMissing: false);
        await _invRep.AsUpdateable()
            .SetColumns(u => new WmsInventory { LastInTime = DateTime.Now, UpdateTime = DateTime.Now })
            .Where(u => u.Id == inv.Id)
            .ExecuteCommandAsync();
        await WriteHistoryAsync(input, inv.Id, 0, 0, inv.Qty, inv.Qty, inv.FrozenQty);
    }

    /// <summary>
    /// 冻结：只增加冻结数，不动总数（质检不合格、待处理货物占用）。行不存在直接报错。
    /// </summary>
    public Task FreezeAsync(WmsStockChangeInput input) => ChangeFrozenAsync(input, input.Qty, createIfMissing: false);

    /// <summary>
    /// 解冻：只减少冻结数。行不存在直接报错。
    /// </summary>
    public Task UnfreezeAsync(WmsStockChangeInput input) => ChangeFrozenAsync(input, -input.Qty, createIfMissing: false);

    /// <summary>
    /// 出库锁定：按「仓库 + 物料」占用可用量（LockedQty ↑），实物 Qty 不动。
    /// 明细批次只是预约参考，锁定落在物料维度，与可用量的物料汇总口径（Qty - FrozenQty - LockedQty）一致。
    /// 逐行 SQL 条件更新防超锁；可用量不足直接抛错，由调用方事务回滚。
    /// </summary>
    public async Task LockAsync(WmsStockChangeInput input)
    {
        if (input.Qty <= 0) throw Oops.Oh("锁定数量必须大于 0");

        var rows = await LoadAvailableRowsAsync(input);
        if (await LockRowsAsync(rows, input.Qty) > 0) throw Oops.Oh("可用库存不足，无法锁定");

        await WriteHistoryAsync(input, rows[0].Id, 0, 0, rows[0].Qty, rows[0].Qty, rows[0].FrozenQty);
    }

    /// <summary>
    /// 释放锁定：出库单作废/取消、出库任务完成、复核短拣回补统一走这里。
    /// 只减 LockedQty、不动实物；锁量不足时按实际锁量减到 0，作废与结算不会被卡死。
    /// </summary>
    public async Task ReleaseLockedAsync(WmsStockChangeInput input)
    {
        if (input.Qty <= 0) return;

        var rows = await LoadLockedRowsAsync(input);
        if (rows.Count == 0) return;

        await ReleaseRowsAsync(rows, input.Qty);
        await WriteHistoryAsync(input, rows[0].Id, 0, 0, rows[0].Qty, rows[0].Qty, rows[0].FrozenQty);
    }

    /// <summary>取该物料仍有可用量的库存行（条件在 SQL 侧过滤，按 Id 稳定顺序分摊）</summary>
    private async Task<List<WmsInventory>> LoadAvailableRowsAsync(WmsStockChangeInput input)
        => await _invRep.AsQueryable()
            .Where(u => u.WarehouseId == input.WarehouseId && u.SkuId == input.SkuId
                        && u.Qty - u.FrozenQty - u.LockedQty > 0)
            .OrderBy(u => u.Id)
            .ToListAsync();

    /// <summary>取该物料仍有锁量的库存行（条件在 SQL 侧过滤）</summary>
    private async Task<List<WmsInventory>> LoadLockedRowsAsync(WmsStockChangeInput input)
        => await _invRep.AsQueryable()
            .Where(u => u.WarehouseId == input.WarehouseId && u.SkuId == input.SkuId && u.LockedQty > 0)
            .OrderBy(u => u.Id)
            .ToListAsync();

    /// <summary>逐行占用锁定量，返回未锁满的剩余量（0 = 全部锁上；并发被抢时落在后续行继续占）</summary>
    private async Task<decimal> LockRowsAsync(List<WmsInventory> rows, decimal qty)
    {
        var remaining = qty;
        foreach (var inv in rows)
        {
            if (remaining <= 0) break;
            var take = Math.Min(remaining, inv.Qty - inv.FrozenQty - inv.LockedQty);
            if (take <= 0) continue;
            var affected = await _invRep.AsUpdateable()
                .SetColumns(u => new WmsInventory { LockedQty = u.LockedQty + take, UpdateTime = DateTime.Now })
                .Where(u => u.Id == inv.Id && u.Qty - u.FrozenQty - u.LockedQty >= take)
                .ExecuteCommandAsync();
            if (affected > 0) remaining -= take;
        }
        return remaining;
    }

    /// <summary>逐行归还锁定量，锁量不足的行按实际锁量归还，不产生负锁</summary>
    private async Task ReleaseRowsAsync(List<WmsInventory> rows, decimal qty)
    {
        var remaining = qty;
        foreach (var inv in rows)
        {
            if (remaining <= 0) break;
            var take = Math.Min(remaining, inv.LockedQty);
            if (take <= 0) continue;
            var affected = await _invRep.AsUpdateable()
                .SetColumns(u => new WmsInventory { LockedQty = u.LockedQty - take, UpdateTime = DateTime.Now })
                .Where(u => u.Id == inv.Id && u.LockedQty >= take)
                .ExecuteCommandAsync();
            if (affected > 0) remaining -= take;
        }
    }

    /// <summary>
    /// 移库：校验源/目标库位合法并留一条移库流水——库存不增不减（总量只由托盘装载明细汇总而来）。
    /// 所有移库调用方（上架确认、库存操作单）都经这里校验：库位必须存在且同仓，目标库位必须「可用」。
    /// </summary>
    public async Task MoveAsync(WmsStockMoveInput input)
    {
        // ① 校验源/目标库位合法（存在、同仓、目标可用）
        await ValidateMoveLocationsAsync(input);

        // ② 组装移库流水入参：库存不增不减，来源/去向写在备注与库位字段
        // 托盘与装载明细的位置由调用方改 wms_container / wms_container_content
        var common = BuildMoveChangeInput(input);

        // ③ 行不存在直接报错（没有账就没有移库，防幽灵流水），再留一条 delta=0 移库流水
        var inv = await GetOrCreateAsync(common, createIfMissing: false);
        await WriteHistoryAsync(common, inv.Id, 0, 0, inv.Qty, inv.Qty, inv.FrozenQty);
    }

    /// <summary>① 移库库位校验：源≠目标、源存在且同仓、目标存在同仓且为可用状态</summary>
    private async Task ValidateMoveLocationsAsync(WmsStockMoveInput input)
    {
        if (input.FromLocationId == input.ToLocationId) throw Oops.Oh("源库位与目标库位不能相同");

        var fromLoc = await _locRep.GetByIdAsync(input.FromLocationId)
            ?? throw Oops.Oh($"源库位不存在（Id={input.FromLocationId}），无法移库");
        if (fromLoc.WarehouseId != input.WarehouseId)
            throw Oops.Oh($"源库位 {fromLoc.Code} 不属于该仓库，不能作为移库源库位");

        var toLoc = await _locRep.GetByIdAsync(input.ToLocationId)
            ?? throw Oops.Oh($"目标库位不存在（Id={input.ToLocationId}），无法移库");
        if (toLoc.WarehouseId != input.WarehouseId)
            throw Oops.Oh($"目标库位 {toLoc.Code} 不属于该仓库，不能作为移库目标库位");
        if (toLoc.Status != WmsLocationStatus.Available)
            throw Oops.Oh($"目标库位 {toLoc.Code} 当前状态为「{toLoc.Status}」，仅可用（AVAILABLE）状态的库位可以移入/上架");
    }

    /// <summary>② 移库流水入参组装： OperType=Move、数量来自明细，备注带来源/去向库位编码</summary>
    private static WmsStockChangeInput BuildMoveChangeInput(WmsStockMoveInput input) => new()
    {
        WarehouseId = input.WarehouseId,
        SkuId = input.SkuId,
        BatchNo = input.BatchNo,
        ContainerCode = input.ContainerCode,
        LocationId = input.FromLocationId,
        Qty = input.Qty,
        OperType = WmsStockOperTypeEnum.Move,
        BizType = input.BizType,
        BizId = input.BizId,
        BizNo = input.BizNo,
        Remark = $"移库：{input.FromLocationCode} → {input.ToLocationCode}"
    };

    /// <summary>
    /// 【出库可用量预检】出库单据「新增/编辑/审核」共用的只读校验：
    /// 按「仓库+物料」在 SQL 侧汇总可用量，逐物料比对需求，不足时抛错并带出可用/需求数。
    /// 本方法只校验不改账；真正的占用由审核 LockAsync 完成，并发下以 SQL 条件更新为准。
    /// </summary>
    /// <param name="warehouseId">出库仓库</param>
    /// <param name="demands">待出明细（物料Id + 出库数量）</param>
    public async Task EnsureOutboundAvailableAsync(long warehouseId, IEnumerable<(long SkuId, decimal Qty)> demands)
    {
        // ① 按物料汇总需求，无需求直接返回
        var needMap = demands.GroupBy(d => d.SkuId)
            .Select(g => new { SkuId = g.Key, Need = g.Sum(d => d.Qty) })
            .Where(g => g.Need > 0)
            .ToList();
        if (needMap.Count == 0) return;

        // ② SQL 一次分组算出各物料可用量（可用 = Σ(Qty - FrozenQty - LockedQty)），不在内存汇总
        var skuIds = needMap.Select(g => g.SkuId).ToList();
        var availableMap = (await _invRep.AsQueryable()
                .Where(u => u.WarehouseId == warehouseId && skuIds.Contains(u.SkuId))
                .GroupBy(u => u.SkuId)
                .Select(g => new
                {
                    SkuId = g.SkuId,
                    Available = SqlFunc.AggregateSum(g.Qty - g.FrozenQty - g.LockedQty)
                })
                .ToListAsync())
            .ToDictionary(g => g.SkuId, g => g.Available);

        // ③ 逐物料比对，不足即抛错
        foreach (var g in needMap)
        {
            var available = availableMap.GetValueOrDefault(g.SkuId);
            if (available < g.Need)
                throw Oops.Oh($"物料 {g.SkuId} 可用库存不足（可用 {available}，需 {g.Need}）");
        }
    }

    /// <summary>
    /// 调整到指定数量：用于盘点差异入账（盘盈/盘亏）和损益调整。
    /// 库存行不存在时默认直接报错，不凭空建行；仅库位盘点确认托盘在该库位时，
    /// 才由调用方传 createIfMissing:true 建行盘盈。
    /// </summary>
    /// <param name="input">库存变动入参（仓库/库位/物料/批次/容器等定位信息）</param>
    /// <param name="targetQty">调整目标值（账面最终数量）</param>
    /// <param name="createIfMissing">库存行不存在时是否允许建行（库位盘点盘盈场景：实物在托盘上但台账缺行，按实盘数建账）</param>
    public async Task AdjustAsync(WmsStockChangeInput input, decimal targetQty, bool createIfMissing = false)
    {
        // ① 台账不允许出现负库存
        if (targetQty < 0) throw Oops.Oh("调整后的库存数量不能为负数");

        var inv = await GetOrCreateAsync(input, createIfMissing);

        // ② 冻结/锁定货不允许被调整掉：调整后可用库存（Qty - LockedQty - FrozenQty）必须 >= 0。
        //    否则该库存行会永久卡死——后续任何出库都被「可用不足」拦截，且解冻/解锁时也会校验失败。
        if (inv.FrozenQty + inv.LockedQty > targetQty)
            throw Oops.Oh($"调整后数量 {targetQty} 小于当前冻结+锁定数量 {inv.FrozenQty + inv.LockedQty}，请先处理冻结/锁定货物");

        // 调整方向：变多=盘盈（入库方向），变少=盘亏（出库方向）
        var delta = targetQty - inv.Qty;
        var operType = input.OperType == WmsStockOperTypeEnum.Adjust
            ? WmsStockOperTypeEnum.Adjust
            : delta >= 0 ? WmsStockOperTypeEnum.CheckGain : WmsStockOperTypeEnum.CheckLoss;

        // ③ 原子更新：把「冻结量校验 + 账面未被并发改动」一并写进 WHERE。
        //    仅当两者都成立才更新成功，避免并发下用过期快照算出错误 delta 写脏账。
        if (await _invRep.AsUpdateable()
            .SetColumns(u => new WmsInventory { Qty = targetQty, UpdateTime = DateTime.Now })
            .Where(u => u.Id == inv.Id && u.Qty == inv.Qty && u.FrozenQty + u.LockedQty <= targetQty)
            .ExecuteCommandAsync() == 0)
            throw Oops.Oh("库存已被其他单据变更，请重试");

        await WriteHistoryAsync(input with { OperType = operType }, inv.Id, delta, 0, inv.Qty, targetQty, inv.FrozenQty);
        // 库位状态只表达运营状态（AVAILABLE/DISABLED/LOCKED），占用与否由库存表体现，无需回写库位
    }

    #region 内部实现

    /// <summary>
    /// 改变库存总数的公共实现（入库/出库共用，方向由变化量正负自动判定）
    /// </summary>
    private async Task ChangeQtyAsync(WmsStockChangeInput input, decimal delta, bool createIfMissing)
    {
        if (input.Qty <= 0) throw Oops.Oh("库存变动数量必须大于 0");

        var inv = await GetOrCreateAsync(input, createIfMissing);

        // ① 原子更新库存：SQL 直接做加减，避免「先读后写」的并发丢失更新
        var update = _invRep.AsUpdateable()
            .SetColumns(u => new WmsInventory { Qty = u.Qty + delta, UpdateTime = DateTime.Now })
            .Where(u => u.Id == inv.Id);

        // ② 出库时追加可用量校验（实物 - 冻结 - 锁定）；校验不过则影响行数为 0，下面直接抛错（fail-fast）
        if (delta < 0) update = update.Where(u => u.Qty - u.FrozenQty - u.LockedQty >= input.Qty);

        if (await update.ExecuteCommandAsync() == 0)
            throw Oops.Oh($"该物料/批次在本仓库的可用库存不足（需 {input.Qty}）");

        // ③ 单独刷新出入库时间（拆成独立语句，SQL 生成更稳，数据量下性能差异可忽略）
        if (delta > 0)
            await _invRep.AsUpdateable().SetColumns(u => new WmsInventory { LastInTime = DateTime.Now }).Where(u => u.Id == inv.Id).ExecuteCommandAsync();
        else
            await _invRep.AsUpdateable().SetColumns(u => new WmsInventory { LastOutTime = DateTime.Now }).Where(u => u.Id == inv.Id).ExecuteCommandAsync();

        // ④ 写流水（【新版库位模型】不再回写库位占用状态：占用由库存表体现，库位状态仅为运营状态）
        await WriteHistoryAsync(input, inv.Id, delta, 0, inv.Qty, inv.Qty + delta, inv.FrozenQty);
    }

    /// <summary>
    /// 改变冻结数量（冻结/解冻共用）
    /// </summary>
    private async Task ChangeFrozenAsync(WmsStockChangeInput input, decimal delta, bool createIfMissing)
    {
        if (input.Qty <= 0) throw Oops.Oh("冻结/解冻数量必须大于 0");

        var inv = await GetOrCreateAsync(input, createIfMissing);

        var update = _invRep.AsUpdateable()
            .SetColumns(u => new WmsInventory { FrozenQty = u.FrozenQty + delta, UpdateTime = DateTime.Now })
            .Where(u => u.Id == inv.Id);

        // 冻结要校验可用量够不够（实物 - 冻结 - 锁定）；解冻要校验冻结量不会减成负数
        update = delta > 0
            ? update.Where(u => u.Qty - u.FrozenQty - u.LockedQty >= input.Qty)
            : update.Where(u => u.FrozenQty >= input.Qty);

        if (await update.ExecuteCommandAsync() == 0)
            throw Oops.Oh(delta > 0 ? "可用库存不足，无法冻结" : "冻结数量不足，无法解冻");

        await WriteHistoryAsync(input, inv.Id, 0, delta, inv.Qty, inv.Qty, inv.FrozenQty + delta);
    }

    /// <summary>
    /// 按唯一维度（仓库+物料+批次）取库存行；createIfMissing=false 时行不存在直接抛错（防幽灵账），
    /// =true 时新建。并发同时新建由库存表唯一索引兜底：插入撞唯一键后重查一次，拿回并发方建的行。
    /// 【新库存模型】库存不再按库位/容器分账——库位信息在托盘装载明细 wms_container_content 上。
    /// </summary>
    private async Task<WmsInventory> GetOrCreateAsync(WmsStockChangeInput input, bool createIfMissing)
    {
        // ① 按唯一维度查库存行（仓库+物料+批次）
        var inv = await FindInventoryAsync(input);

        // ② 查到直接返回；查不到时按 createIfMissing 决定建行还是报错（防幽灵账）
        if (inv != null) return inv;
        if (!createIfMissing)
            throw Oops.Oh("不存在该物料/批次的库存记录，账实不符，请先核实库存台账");

        // ③ 新建行，并发撞唯一键时重查拿回对方建的行
        return await InsertInventoryAsync(input);
    }

    /// <summary>① 按「仓库+物料+批次」查库存行；batchNo 先归一化避免表达式树写 ?? 解析不稳</summary>
    private async Task<WmsInventory?> FindInventoryAsync(WmsStockChangeInput input)
    {
        var batchNo = input.BatchNo ?? "";
        var exp = Expressionable.Create<WmsInventory>()
            .And(u => u.WarehouseId == input.WarehouseId)
            .And(u => u.SkuId == input.SkuId)
            .AndIF(!string.IsNullOrEmpty(batchNo), u => u.BatchNo == batchNo);
        return await _invRep.GetFirstAsync(exp.ToExpression());
    }

    /// <summary>③ 新建库存行；仅唯一键冲突时重查兜底，其它异常原样上抛避免掩盖真实故障</summary>
    private async Task<WmsInventory> InsertInventoryAsync(WmsStockChangeInput input)
    {
        var batchNo = input.BatchNo ?? "";
        var inv = new WmsInventory
        {
            WarehouseId = input.WarehouseId,
            SkuId = input.SkuId,
            BatchNo = batchNo,
            Qty = 0,
            FrozenQty = 0
        };
        try
        {
            await _invRep.InsertAsync(inv);
        }
        catch (SqlSugarException ex) when (IsDuplicateKeyException(ex))
        {
            var existing = await _invRep.GetFirstAsync(u =>
                u.WarehouseId == input.WarehouseId &&
                u.SkuId == input.SkuId &&
                u.BatchNo == batchNo);
            if (existing == null) throw;
            return existing;
        }
        return inv;
    }

    /// <summary>
    /// 判断是否为数据库唯一键冲突：MySQL 报错号 1062（Duplicate entry）；
    /// 同时兼容 MySqlException 被包装在 InnerException 中的情况。只让这类异常走「重查兜底」。
    /// </summary>
    private static bool IsDuplicateKeyException(Exception ex)
    {
        for (var cur = ex; cur != null; cur = cur.InnerException)
        {
            var msg = cur.Message ?? "";
            if (msg.Contains("Duplicate entry", StringComparison.OrdinalIgnoreCase)
                || msg.Contains("1062", StringComparison.Ordinal))
                return true;
        }
        return false;
    }

    /// <summary>
    /// 【统计行兜底 · 补建 / 对齐】按托盘装载明细汇总「仓库+物料+批次」的实物总数，
    /// 缺行时按汇总值建行，已有行则同步 Qty（有装载数据就保持台账可见）。
    /// 【口径】Qty = SUM(Quantity)；LockedQty 是出库锁定量，由审核/作废/出库完成直接维护，本方法不覆盖；
    ///   FrozenQty 同为独立字段，不参与统计。与台账「刷新统计总库存」按钮同一口径
    ///   （见 RefreshTotalFromContentAsync，那里是全量覆盖重算的入口）。
    /// 【为什么同步已有行】出库清零后同一物料再次入库时，旧统计行仍是 0，若只补缺不更新，
    ///   台账会一直看不到这行，直到用户手动刷新；单维度汇总成本很低，顺手对齐即可。
    /// batchId 为空 ↔ 无批次行；口径与写入方 GetBatchIdAsync 一致。
    /// </summary>
    public async Task EnsureInventoryRowFromContentAsync(long warehouseId, long skuId, long? batchId, string? batchNo)
    {
        // ① 汇总目标仓库/物料/批次的实物总数（仓库归属兜底 + 单行非负）
        var total = await LoadContentTotalAsync(warehouseId, skuId, batchId);

        // ② 台账已有该行 → 按装载汇总对齐 Qty；装载已清零则归 0（台账不再显示）
        var batch = batchNo ?? "";
        var inv = await _invRep.GetFirstAsync(u =>
            u.WarehouseId == warehouseId && u.SkuId == skuId && u.BatchNo == batch);
        if (inv != null)
        {
            if (inv.Qty == total) return;
            await _invRep.AsUpdateable()
                .SetColumns(u => new WmsInventory { Qty = total, UpdateTime = DateTime.Now })
                .Where(u => u.Id == inv.Id)
                .ExecuteCommandAsync();
            return;
        }

        // ③ 台账缺行且实物有货 → 按汇总值补建；为 0 说明新物料还没入过账，无需建行
        if (total <= 0) return;
        await CreateInventoryRowWithConcurrencyFallbackAsync(warehouseId, skuId, batch, total);
    }

    /// <summary>
    /// ① 汇总目标物料批次的实物总数（锁定量不参与，由业务直接维护台账）。
    /// 仓库归属优先取容器、为空退回库位；批次条件与「负数列不计」都在 SQL 侧过滤。
    /// </summary>
    private async Task<decimal> LoadContentTotalAsync(long warehouseId, long skuId, long? batchId)
    {
        // 容器未绑仓库时按装载行所在库位判定，避免整托漏算导致台账缺行
        var quantities = await _contentRep.AsQueryable()
            .LeftJoin<WmsContainer>((c, ct) => c.ContainerId == ct.Id)
            .LeftJoin<WmsLocation>((c, ct, lc) => c.LocationId == lc.Id)
            .Where((c, ct, lc) => (ct.WarehouseId == warehouseId
                                   || (ct.WarehouseId == null && lc.WarehouseId == warehouseId))
                                  && c.SkuId == skuId && c.Quantity > 0)
            .WhereIF(batchId == null, (c, ct, lc) => c.BatchId == null)
            .WhereIF(batchId != null, (c, ct, lc) => c.BatchId == batchId)
            .Select((c, ct, lc) => c.Quantity)
            .ToListAsync();
        return quantities.Sum();
    }

    /// <summary>③ 按汇总值补建统计行（LockedQty / FrozenQty 从 0 起）；并发下另一线程已建同维度行则确认存在即可，绝不覆盖对方账面值</summary>
    private async Task CreateInventoryRowWithConcurrencyFallbackAsync(
        long warehouseId, long skuId, string batch, decimal total)
    {
        var inv = new WmsInventory
        {
            WarehouseId = warehouseId,
            SkuId = skuId,
            BatchNo = batch,
            Qty = total,
            LockedQty = 0,
            FrozenQty = 0,
            LastInTime = DateTime.Now
        };
        try
        {
            await _invRep.InsertAsync(inv);
        }
        catch
        {
            // 并发兜底：另一线程刚建了同维度的行 → 确认存在即可，绝不覆盖对方刚写的账面值
            var existing = await _invRep.GetFirstAsync(u =>
                u.WarehouseId == warehouseId && u.SkuId == skuId && u.BatchNo == batch);
            if (existing == null) throw;
        }
    }

    /// <summary>
    /// 【刷新统计当前总库存】按业务口径重算 wms_inventory.Qty：
    ///   Qty = SUM(wms_container_content.Quantity)，按「仓库 + 物料 + 批次」分组。
    ///   ① LockedQty 是出库锁定量：出库单审核通过时增加、作废/取消时释放、建任务转锁时减少，
    ///      由业务直接维护，本方法绝不覆盖（否则会把审核锁定抹掉，可用量凭空变大）；
    ///   ② FrozenQty 同为独立字段，不参与本统计、不被本方法改动（冻结/解冻走 Freeze/UnfreezeAsync）；
    ///   ③ 账面行已存在 → 覆盖 Qty；装载有货但账面缺行 → 补建；装载已清零 → Qty 归 0（台账不再显示）。
    /// 【为什么允许覆盖 Qty】Qty 是实物口径（装载数量之和），只能由装载明细推导；
    ///   每次变更都写一条库存流水留痕，事务内完成，失败整体回滚。
    ///   唯一例外是「盘点收尾」的静默对齐（writeHistory=false）：账变已由逐行差异流水覆盖，不再重复记汇总流水。
    /// 【入口】① 台账页「刷新统计总库存」按钮（WmsInventoryService.RefreshTotal，独立事务，写流水）；
    ///   ② 设备出入库 / 移库 / 盘点任务执行完成后由任务收口自动调用（按任务仓库，沿用调用方事务，写流水）；
    ///   ③ 盘点单 / 库位看板盘点（含立体库演示盘点）收尾调用（静默对齐，不写流水，见 writeHistory 参数）。
    /// 【事务】manageTran=true 自开事务；嵌在任务完成链路的外层事务内时传 false，避免二次 BeginTran 让外层回滚失效。
    /// </summary>
    /// <param name="warehouseId">0 = 全部仓库；传值 = 只刷新该仓库</param>
    /// <param name="manageTran">是否由本方法自行开启/提交事务（默认 true；外层已有事务时传 false）</param>
    /// <param name="writeHistory">
    /// 是否写「库存刷新统计」流水（默认 true）。
    /// 盘点收尾传 false：盘点的账变已由逐行差异流水（带库位）留痕，刷新只是把汇总账对齐，
    /// 再写一条无库位的汇总流水会在流水列表里造成「盘点完成多出一条无库位记录」的错觉。
    /// </param>
    /// <returns>实际发生变化的库存行数</returns>
    public async Task<int> RefreshTotalFromContentAsync(long warehouseId = 0, bool manageTran = true, bool writeHistory = true)
    {
        // ① 装载明细按「仓库+物料+批次」汇总实物总数：Qty = SUM(Quantity)，LockedQty 不参与刷新
        var totals = await LoadContentTotalsAsync(warehouseId);

        // ② 取台账现有行：与装载汇总比对，决定覆盖/补建
        var invs = await _invRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .ToListAsync();

        // ③ 事务内：覆盖已有行 → 补建缺失行；均由 manageTran 控制是否自开事务
        var bizNo = $"INV-REFRESH-{DateTime.Now:yyyyMMddHHmmss}";
        var db = _invRep.Context.Ado;
        if (manageTran) db.BeginTran();
        try
        {
            // 先覆盖已有行（同时从 totals 移除已处理的 key，剩余即台账缺行）
            var changed = await OverwriteExistingInventoriesAsync(invs, totals, bizNo, writeHistory);
            // 再按剩余汇总补建缺行
            changed += await CreateMissingInventoriesAsync(totals, bizNo, writeHistory);

            if (manageTran) db.CommitTran();
            return changed;
        }
        catch
        {
            if (manageTran) db.RollbackTran();
            throw;
        }
    }

    /// <summary>
    /// ① 汇总装载明细：按「仓库+物料+批次」分组，数量取单行非负值，无批次行统一归到 BatchNo = ""。
    /// 锁定量不参与——出库锁定记在台账 LockedQty 上，由业务直接维护。
    /// 仓库归属优先容器、为空退回库位；两步都在 SQL 侧过滤，归属不明的行不进台账（避免串仓）。
    /// </summary>
    private async Task<Dictionary<(long Wh, long Sku, string Batch), decimal>> LoadContentTotalsAsync(long warehouseId)
    {
        var rows = await _contentRep.AsQueryable()
            .LeftJoin<WmsContainer>((c, ct) => c.ContainerId == ct.Id)
            .LeftJoin<WmsLocation>((c, ct, lc) => c.LocationId == lc.Id)
            .LeftJoin<WmsBatch>((c, ct, lc, b) => c.BatchId == b.Id)
            .Where((c, ct, lc, b) => ct.WarehouseId > 0 || lc.WarehouseId > 0)
            .WhereIF(warehouseId > 0, (c, ct, lc, b) =>
                ct.WarehouseId == warehouseId || (ct.WarehouseId == null && lc.WarehouseId == warehouseId))
            .Select((c, ct, lc, b) => new
            {
                ContainerWh = ct.WarehouseId,
                LocationWh = lc.WarehouseId,
                c.SkuId,
                BatchNo = b.BatchNo,
                c.Quantity
            }).ToListAsync();

        var totals = new Dictionary<(long Wh, long Sku, string Batch), decimal>();
        foreach (var r in rows)
        {
            var wh = r.ContainerWh ?? r.LocationWh;
            if (wh <= 0) continue; // 容器/库位都未归属仓库的行不进台账
            var key = (wh, r.SkuId, r.BatchNo ?? "");
            var qty = Math.Max(0, r.Quantity);
            totals[key] = totals.TryGetValue(key, out var v) ? v + qty : qty;
        }
        return totals;
    }

    /// <summary>
    /// ③-1 覆盖已有台账行的 Qty：无装载汇总则归 0；处理过的 key 从 totals 移除，剩余即台账缺行。
    /// LockedQty / FrozenQty 由业务直接维护，本方法不参与；只有 Qty 变化才写库存流水。
    /// </summary>
    private async Task<int> OverwriteExistingInventoriesAsync(List<WmsInventory> invs,
        Dictionary<(long Wh, long Sku, string Batch), decimal> totals, string bizNo, bool writeHistory)
    {
        var changed = 0;
        foreach (var inv in invs)
        {
            var key = (inv.WarehouseId, inv.SkuId, inv.BatchNo ?? "");
            totals.TryGetValue(key, out var target);
            totals.Remove(key);
            if (inv.Qty == target) continue;

            await _invRep.AsUpdateable()
                .SetColumns(u => new WmsInventory { Qty = target, UpdateTime = DateTime.Now })
                .Where(u => u.Id == inv.Id)
                .ExecuteCommandAsync();
            if (writeHistory)
                await WriteRefreshHistoryAsync(inv, inv.Qty, target, bizNo);
            changed++;
        }
        return changed;
    }

    /// <summary>
    /// ③-2 装载有实物但台账缺行 → 按汇总值批量建行（LockedQty / FrozenQty 均从 0 起）。
    /// 一次批量插入替代逐条 InsertAsync 的 N 次往返，SqlSugar 回填 Id 供逐条写流水。
    /// </summary>
    private async Task<int> CreateMissingInventoriesAsync(
        Dictionary<(long Wh, long Sku, string Batch), decimal> totals, string bizNo, bool writeHistory)
    {
        var toCreate = totals
            .Where(pair => pair.Value > 0)
            .Select(pair => new WmsInventory
            {
                WarehouseId = pair.Key.Wh,
                SkuId = pair.Key.Sku,
                BatchNo = pair.Key.Batch,
                Qty = pair.Value,
                LockedQty = 0,
                FrozenQty = 0,
                LastInTime = DateTime.Now
            })
            .ToList();
        if (toCreate.Count == 0) return 0;

        await _invRep.Context.Insertable(toCreate).ExecuteCommandAsync();
        if (writeHistory)
            foreach (var inv in toCreate)
                await WriteRefreshHistoryAsync(inv, 0, inv.Qty, bizNo);
        return toCreate.Count;
    }

    /// <summary>刷新产生的差额写一条流水（改账必留痕）：盘盈/盘亏分别记增加/减少</summary>
    private Task WriteRefreshHistoryAsync(WmsInventory inv, decimal before, decimal target, string bizNo)
    {
        var delta = target - before;
        return WriteHistoryAsync(new WmsStockChangeInput
        {
            WarehouseId = inv.WarehouseId,
            SkuId = inv.SkuId,
            BatchNo = inv.BatchNo ?? "",
            Qty = Math.Abs(delta),
            OperType = delta >= 0 ? WmsStockOperTypeEnum.CheckGain : WmsStockOperTypeEnum.CheckLoss,
            BizType = "库存刷新统计",
            BizNo = bizNo,
            Remark = $"按装载明细（Quantity）刷新统计：{before} → {target}"
        }, inv.Id, delta, 0, before, target, inv.FrozenQty);
    }

    /// <summary>
    /// 追加一条库存流水：转调库存历史服务的统一记录接口 RecordAsync（唯一写入口，只增不改不删）。
    /// 出入库/移库/盘点/冻结解冻改完账后都走这里留痕，保证「改账必留痕」。
    /// </summary>
    private Task WriteHistoryAsync(WmsStockChangeInput input, long inventoryId, decimal changeQty, decimal changeFrozen,
        decimal beforeQty, decimal afterQty, decimal afterFrozen)
        => _history.RecordAsync(input, changeQty, changeFrozen, beforeQty, afterQty, afterFrozen);

    #endregion 内部实现
}
