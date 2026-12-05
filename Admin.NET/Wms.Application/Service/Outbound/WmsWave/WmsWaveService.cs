namespace Wms.Application;

/// <summary>
/// 波次与拣货服务（原型：出库管理 → 波次管理 + 拣货任务）
///
/// 【业务定位】
///   波次把多张出库订单合并成一次拣货，按「库位就近 + 先进先出」生成拣货任务，
///   拣货员一趟走完，显著减少行走距离。这是立库/电商仓最常见的出库提速手段。
///
/// 【单据流转】审核通过即建「待出库」拣货任务（一订单一任务），设备出库完成后转「待拣货」：
///   加入波次(已加波次) ──创建出库任务──▶ 订单「出库任务已创建」（同规格合并后按库位+托盘批量生成出库设备任务）
///                   ──全部设备任务完成、按订单激活对应拣货任务──▶ 订单「拣货中」
///                   ──逐行拣货（明细逐条完成）──全部明细完成──▶ 拣货任务「已完成」
///                   ──人工确认──▶ 订单「待复核」并按「一任务一单」生成复核包装单
///
/// 【订单直发入口】出库订单列表「出库任务」不建波次：已审核 → 出库任务已创建（WaveId 保持空），
///   设备任务以 LinkType=DirectOrder + OrderId 锚定订单，全部完成后按订单激活拣货任务并流转「拣货中」；
///   见 IssueByOrder 与 WmsTaskService.ActivateDirectOrderPickTaskAsync。手工波次流程仍保留在波次管理页。
///
/// 【扣账时机 · 两账分工】
///   整体库存（wms_inventory）：出库订单「审核通过」那一刻扣（见 WmsOutboundOrderService.Approve → OutAsync）；
///   托盘装载/托盘库存：每个出库设备任务硬件执行完成那一刻各扣自己那部分
///   （见 WmsTaskService.SyncContainerByTaskAsync → SettleOutboundTaskAsync）——波次链路账面已在审核扣过，设备任务不重复扣。
///
/// 【查询与算法分离】可拣货源查询全部走 WmsStrategyDispatcher → WmsOutboundSourceQueryService：
///   ① QueryPickableSourcesAsync 查询候选装载行 → ② SortPickSources 按策略排序 → ③ 逐行切分分配。
///   本服务不直接查托盘装载表，查询条件集中在出库查询服务（与入库查询服务物理分开）。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsWaveService : WmsCrudService<WmsWave, WmsWavePageInput, WmsWavePageVo>
{
    private readonly SqlSugarRepository<WmsOutboundOrder> _orderRep;
    private readonly SqlSugarRepository<WmsOutboundOrderDetail> _orderDetailRep;
    private readonly SqlSugarRepository<WmsPickTask> _taskRep;
    private readonly SqlSugarRepository<WmsPickTaskDetail> _taskDetailRep;
    private readonly SqlSugarRepository<WmsRecheckOrder> _recheckRep;
    private readonly SqlSugarRepository<WmsWaveOrder> _waveOrderRep;
    // 出库查询统一走 WmsStrategyDispatcher → WmsOutboundSourceQueryService
    private readonly WmsStrategyDispatcher _dispatcher;
    private readonly WmsTaskService _taskCenter;
    private readonly WmsEncodingRuleService _encodingRuleService;

    public WmsWaveService(SqlSugarRepository<WmsWave> rep,
        SqlSugarRepository<WmsOutboundOrder> orderRep,
        SqlSugarRepository<WmsOutboundOrderDetail> orderDetailRep,
        SqlSugarRepository<WmsPickTask> taskRep,
        SqlSugarRepository<WmsPickTaskDetail> taskDetailRep,
        SqlSugarRepository<WmsRecheckOrder> recheckRep,
        SqlSugarRepository<WmsWaveOrder> waveOrderRep,
        WmsStrategyDispatcher dispatcher,
        WmsTaskService taskCenter,
        WmsEncodingRuleService encodingRuleService) : base(rep)
    {
        _orderRep = orderRep;
        _orderDetailRep = orderDetailRep;
        _taskRep = taskRep;
        _taskDetailRep = taskDetailRep;
        _recheckRep = recheckRep;
        _waveOrderRep = waveOrderRep;
        _dispatcher = dispatcher;
        _taskCenter = taskCenter;
        _encodingRuleService = encodingRuleService;
    }

    /// <summary>分页：额外加载仓库导航（列表「仓库」列用 warehouse.name 展示，不冗余 WarehouseName 字段）</summary>
    public override async Task<SqlSugarPagedList<WmsWavePageVo>> GetPage([FromQuery] WmsWavePageInput input)
    {
        return (await ApplyFilter(Rep.AsQueryable().Includes(u => u.Warehouse), input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsWave, WmsWavePageVo>();
    }

    /// <summary>查询条件：波次号 / 名称 / 状态 / 仓库</summary>
    protected override ISugarQueryable<WmsWave> ApplyFilter(ISugarQueryable<WmsWave> query, WmsWavePageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.OrderNo.Contains(input.Keyword) || u.Name.Contains(input.Keyword))
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>详情：带出本波次下的出库订单及其明细（列表「详细」按钮使用）</summary>
    public override async Task<WmsWavePageVo> GetDetail([FromQuery] long id)
    {
        var wave = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("波次不存在");
        var vo = wave.Adapt<WmsWavePageVo>();

        var orders = await _orderRep.AsQueryable()
            .Where(o => o.WaveId == id)
            .OrderBy(o => o.OrderNo)
            .ToListAsync();
        var allDetails = await _orderDetailRep.AsQueryable()
            .Where(d => orders.Select(o => o.Id).Contains(d.OrderId))
            .Includes(d => d.Sku)
            .ToListAsync();
        foreach (var o in orders)
            o.Details = allDetails.Where(d => d.OrderId == o.Id).ToList();
        vo.Orders = orders.Select(o => o.Adapt<WmsOutboundOrderPageVo>()).ToList();
        return vo;
    }

    /// <summary>
    /// 加入波次：把若干张「已审核」的出库订单挂到新建的波次上
    /// 路由名用 AddWave 而非 Add：基类 WmsCrudService 已有一个 Add(WmsWave 实体) 动作，
    /// 同名会撞路由（AmbiguousMatchException，/add 直接 500），详见 WmsCrudService 参数绑定约定。
    /// 【防抢占】订单挂波次用条件更新（仅「已审核且未挂波次」可挂），并发把同一订单加进两个波次时
    /// 后到者受影响 0 行 → 整体回滚，不会出现一张订单挂两个波次。
    /// 【关联同步】入波成功后统一同步 wms_wave_order 分播关联行，并累加波次订单数。
    /// </summary>
    [ApiDescriptionSettings(Name = "AddWave"), HttpPost]
    [DisplayName("新建波次")]
    public async Task<long> Add(AddWaveInput input)
    {
        // ① 校验入参并加载可入波订单（已审核、同仓库）
        var orders = await ValidateWaveOrdersAsync(input);

        // ② 组装波次实体（波次号走编码规则生成）；自动成波时写入策略快照，人工建波留空
        var wave = await BuildWaveAsync(orders, input.Name);
        if (input.AutoFlag)
        {
            wave.AutoFlag = true;
            wave.StrategyCode = input.StrategyCode;
            wave.StrategyName = input.StrategyName;
            wave.MaxOrderCount = input.MaxOrderCount;
            wave.MaxQty = input.MaxQty;
        }

        // ③ 事务内落波次 + 条件绑定订单 + 同步分播关联，返回波次 Id
        return await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            await Rep.InsertAsync(wave);
            await BindOrdersToWaveAsync(wave, orders);
            return wave.Id;
        });
    }

    /// <summary>
    /// 自动成波内部入口：把新审核订单追加到尚未下发的自动波次。
    /// ① 校验波次仍为「自动、待拣货、未下发」；② 校验订单可追加且与波次同仓；
    /// ③ 事务内复用入波绑定：条件改订单 + 同步 wms_wave_order + 累加波次订单数。
    /// 【兼容】不加公开路由，仅供 WmsWaveAutoService 调；人工波次仍只走 Add/CreateTask。
    /// </summary>
    [NonAction]
    public async Task<bool> AppendToWave(AppendWaveInput input)
    {
        if (input == null || input.WaveId <= 0) throw Oops.Oh("追加波次Id不能为空");
        if (input.OrderIds == null || input.OrderIds.Count == 0) return false;

        // ① 只有自动建、待拣货、未下发、未删除的波次可继续接收新订单
        var wave = await Rep.AsQueryable().FirstAsync(w => w.Id == input.WaveId && !w.IsDelete);
        if (wave == null) throw Oops.Oh("波次不存在");
        if (!wave.AutoFlag) throw Oops.Oh("只有自动成波产生的波次支持追加订单");
        if (wave.Status != WmsWaveStatusEnum.Waiting || wave.IssueTime != null)
            throw Oops.Oh("波次已下发或状态已变化，不能追加订单");

        // ② 追加订单必须已审核、未挂波次，且同仓
        var orders = await ValidateAppendOrdersAsync(wave, input.OrderIds);

        // ③ 事务内复用同一绑定口径，避免自动链路另写一套 UPDATE/INSERT
        return await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            await BindOrdersToWaveAsync(wave, orders);
            return true;
        });
    }

    /// <summary>① 校验订单 Id 列表并加载订单：数量对齐、已审核、同仓库</summary>
    private async Task<List<WmsOutboundOrder>> ValidateWaveOrdersAsync(AddWaveInput input)
    {
        if (input.OrderIds == null || input.OrderIds.Count == 0) throw Oops.Oh("请选择要加入波次的出库订单");
        var ids = input.OrderIds.Distinct().ToList();
        var orders = await _orderRep.AsQueryable()
            .Where(o => ids.Contains(o.Id))
            .ToListAsync();
        if (orders.Count != ids.Count) throw Oops.Oh("存在无效的出库订单");
        if (orders.Any(o => o.Status != WmsOutboundOrderStatusEnum.Approved))
            throw Oops.Oh("只能把「已审核」状态的订单加入波次");
        if (orders.Select(o => o.WarehouseId).Distinct().Count() > 1)
            throw Oops.Oh("同一个波次只能包含同一仓库的订单");
        return orders;
    }

    /// <summary>追加校验：订单存在、已审核未挂波、与现有自动波次同仓</summary>
    private async Task<List<WmsOutboundOrder>> ValidateAppendOrdersAsync(WmsWave wave, List<long> orderIds)
    {
        var ids = orderIds.Distinct().ToList();
        var orders = await _orderRep.AsQueryable().Where(o => ids.Contains(o.Id)).ToListAsync();
        if (orders.Count != ids.Count) throw Oops.Oh("存在无效的出库订单");
        if (orders.Any(o => o.Status != WmsOutboundOrderStatusEnum.Approved || o.WaveId != null))
            throw Oops.Oh("只能追加「已审核且未入波」的订单");
        if (orders.Any(o => o.WarehouseId != wave.WarehouseId))
            throw Oops.Oh("只能追加与波次同仓库的订单");
        return orders;
    }

    /// <summary>波次单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GenerateWaveNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.Wave,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(w => w.OrderNo == code));

    /// <summary>复核单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GenerateRecheckOrderNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.RecheckOrder,
            code => _recheckRep.AsQueryable().ClearFilter().AnyAsync(r => r.OrderNo == code));

    /// <summary>② 组装波次实体：单号按编码规则生成，状态初始待拣货；订单数由绑定阶段统一累加</summary>
    private async Task<WmsWave> BuildWaveAsync(List<WmsOutboundOrder> orders, string name) => new()
    {
        OrderNo = await GenerateWaveNoAsync(),
        Name = name,
        WarehouseId = orders[0].WarehouseId,
        OrderCount = 0,
        Status = WmsWaveStatusEnum.Waiting
    };

    /// <summary>
    /// ③ 批量条件绑定订单到波次：① 条件改订单防抢占 → ② 同步 wms_wave_order 分播关联 → ③ 累加波次订单数。
    /// 三步共用同一事务；任一步失败整体回滚，保证订单 WaveId、关联表、波次订单数一致。
    /// </summary>
    private async Task BindOrdersToWaveAsync(WmsWave wave, List<WmsOutboundOrder> orders)
    {
        if (orders.Count == 0) return;
        var orderIds = orders.Select(o => o.Id).ToList();

        // ① 一次批量条件更新（仅已审核且未挂波次），并发改动的订单不会被更新
        var affected = await _orderRep.AsUpdateable()
            .SetColumns(u => new WmsOutboundOrder { WaveId = wave.Id, Status = WmsOutboundOrderStatusEnum.InWave })
            .Where(u => orderIds.Contains(u.Id)
                && u.Status == WmsOutboundOrderStatusEnum.Approved && u.WaveId == null)
            .ExecuteCommandAsync();
        if (affected != orders.Count)
        {
            var conflict = orders.FirstOrDefault(o => o.Status != WmsOutboundOrderStatusEnum.Approved || o.WaveId != null);
            throw Oops.Oh($"订单 {conflict?.OrderNo ?? "（部分）"} 状态已变化（可能已被其他波次加入或作废），请刷新重试");
        }

        // ② 同步分播关联行（幂等：已有关系保留，避免历史手工维护数据被覆盖）
        await SyncWaveOrderRowsAsync(wave.Id, orders);

        // ③ 累加波次订单数（新建/追加统一口径）
        await IncreaseWaveOrderCountAsync(wave.Id, orders.Count);
    }

    /// <summary>
    /// 同步 wms_wave_order：① 查已有关系 → ② 按波次最大格口续号 → ③ 仅插入缺失关系。
    /// 主关系仍为 wms_outbound_order.wave_id，本表只补充分播墙格口/作业状态，不反向回写。
    /// </summary>
    private async Task SyncWaveOrderRowsAsync(long waveId, List<WmsOutboundOrder> orders)
    {
        var orderIds = orders.Select(o => o.Id).ToList();
        var exists = await _waveOrderRep.AsQueryable()
            .Where(x => x.WaveId == waveId && orderIds.Contains(x.OutboundOrderId))
            .Select(x => x.OutboundOrderId)
            .ToListAsync();

        var sortPositions = await _waveOrderRep.AsQueryable()
            .Where(x => x.WaveId == waveId && x.SortPosition != null)
            .Select(x => x.SortPosition ?? 0)
            .ToListAsync();
        var nextSort = sortPositions.DefaultIfEmpty(0).Max() + 1;

        var rows = orders
            .Where(o => !exists.Contains(o.Id))
            .OrderBy(o => o.CreateTime)
            .ThenBy(o => o.Id)
            .Select(o => new WmsWaveOrder
            {
                WaveId = waveId,
                OutboundOrderId = o.Id,
                SortPosition = nextSort++,
                Status = WmsWaveOrderStatusEnum.Arrived
            })
            .ToList();
        if (rows.Count == 0) return;

        await _waveOrderRep.Context.Insertable(rows).ExecuteCommandAsync();
    }

    /// <summary>累加波次订单数：仅待拣货且未下发的波次可累加，防止下发后订单数被并发追加污染</summary>
    private async Task IncreaseWaveOrderCountAsync(long waveId, int count)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsWave { OrderCount = u.OrderCount + count })
            .Where(u => u.Id == waveId && u.Status == WmsWaveStatusEnum.Waiting && u.IssueTime == null)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("波次状态已变化（可能已下发），请刷新重试");
    }

    /// <summary>
    /// 创建出库任务（波次列表「出库任务」按钮）：按「库位 + 先进先出」分配出库货源，
    /// 同规格物料合并后按「库位 + 托盘」分组批量生成「出库设备任务（待执行）」——一组一个任务，设备协议只认一对源坐标；
    /// 全部设备任务完成后按订单激活审核时建的拣货任务（见 WmsTaskService.ActivateWavePickTasksAsync）。
    /// 【扣账分工】整体库存已在出库单审核通过时扣掉（Approve → OutAsync），此处只动托盘装载账。
    /// 【事务】设备任务、任务明细、波次状态、订单状态必须一起生效，避免出现「任务生成了但订单没变」。
    /// 【防重复下发】先用条件更新抢占波次（仅「待拣货」可创建），并发重复点击时后到者
    /// 受影响 0 行 → 整体回滚，不会生成两份出库任务。
    /// 【手动选库位】manualSources 非空时跳过策略分配，按操作员指定的装载行组装货源；
    ///   与订单直发复用 BuildManualPickDetailsAsync（按波次下全部订单明细校验数量守恒）。
    /// </summary>
    /// <param name="id">波次Id</param>
    /// <param name="strategyCode">
    /// 拣货策略编码（与推荐弹框所选一致；留空 = 该仓库优先级最高的拣货策略）。
    /// 传同一个编码才能保证「弹框预览的货源」与「实际下发的货源」完全一致。
    /// </param>
    /// <param name="manualSources">手动选定的货源行（装载明细Id + 数量）；为空 = 走策略推荐</param>
    [ApiDescriptionSettings(Name = "Issue"), HttpPost]
    [DisplayName("创建出库任务")]
    public async Task<bool> Issue([FromQuery] long id, [FromQuery] string? strategyCode = null,
        [FromBody] List<WmsManualSourceInput>? manualSources = null)
    {
        // ① 校验波次存在且待拣货
        var wave = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("波次不存在");
        if (wave.Status != WmsWaveStatusEnum.Waiting) throw Oops.Oh("只有待拣货的波次可以创建出库任务");

        // ② 事务内：条件抢占 → 货源组装 → 下发设备任务 → 订单流转
        return await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            await OccupyWaveForIssueAsync(id);
            var orders = await _orderRep.AsQueryable().Where(o => o.WaveId == id).ToListAsync();
            var details = await ResolvePickDetailsAsync(orders, strategyCode, manualSources, "波次下没有可出库的明细");
            await _taskCenter.CreateWaveOutboundDeviceAsync(wave, details);
            await MarkOrdersTaskCreatedAsync(id, orders);
            return true;
        });
    }

    /// <summary>① 条件抢占波次：待拣货 → 拣货中，并发重复创建在此被拦</summary>
    private async Task OccupyWaveForIssueAsync(long waveId)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsWave { Status = WmsWaveStatusEnum.Picking, IssueTime = DateTime.Now })
            .Where(u => u.Id == waveId && u.Status == WmsWaveStatusEnum.Waiting)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("波次已创建出库任务，请勿重复提交");
    }

    /// <summary>④ 订单流转「出库任务已创建」：条件更新兜底并发作废</summary>
    private async Task MarkOrdersTaskCreatedAsync(long waveId, List<WmsOutboundOrder> orders)
    {
        var orderAffected = await _orderRep.AsUpdateable()
            .SetColumns(u => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.TaskCreated })
            .Where(u => u.WaveId == waveId && u.Status == WmsOutboundOrderStatusEnum.InWave)
            .ExecuteCommandAsync();
        if (orderAffected != orders.Count)
            throw Oops.Oh("订单状态已变化（可能已被并发作废），请刷新重试");
    }

    /// <summary>
    /// 货源组装（波次下发 / 订单直发 / 推荐共用口径）：手动选库位优先，否则按策略分配；空明细抛错。
    /// </summary>
    private async Task<List<WmsPickTaskDetail>> ResolvePickDetailsAsync(List<WmsOutboundOrder> orders,
        string? strategyCode, List<WmsManualSourceInput>? manualSources, string emptyMessage)
    {
        var details = manualSources?.Count > 0
            ? await BuildManualPickDetailsAsync(orders, manualSources)
            : (await AllocateForOrdersAsync(orders, strategyCode)).Details;
        if (details.Count == 0) throw Oops.Oh(emptyMessage);
        return details;
    }

    /// <summary>
    /// 出库任务（出库订单列表「出库任务」按钮）：已审核订单**不创建波次**，直接生成出库设备任务。
    /// 【不建波次】订单状态 已审核 → 出库任务已创建（不经过「已加波次」，WaveId 保持空）；
    ///   设备任务用 LinkType=DirectOrder + OrderId 锚定订单，全部完成后按订单激活审核时建的拣货任务并流转「拣货中」
    ///   （收口逻辑见 WmsTaskService.ActivateDirectOrderPickTaskAsync）。
    /// 【复用】策略路径仍走 AllocateForOrdersAsync（与波次下发、推荐弹框同一口径），
    ///   建任务始终走任务中心门面 CreateDirectOutboundDeviceAsync；不另写一套建模逻辑。
    /// 【手动选库位】manualSources 非空时跳过策略分配，按操作员指定的装载行组装货源，
    ///   后端按 Id 回查仓库/规格/可用量并校验，产出同源的 WmsPickTaskDetail，锁量与结算链路不变。
    /// 【数量口径】手动路径按「规格提交数量 = 订单明细剩余需求」强校验；策略路径按现有可用量生成，不做不足拦截。
    /// </summary>
    /// <param name="orderId">出库订单Id</param>
    /// <param name="strategyCode">拣货策略编码（与推荐弹框所选一致；手动选库位时忽略）</param>
    /// <param name="manualSources">手动选定的货源行（装载明细Id + 数量）；为空 = 走策略推荐</param>
    [ApiDescriptionSettings(Name = "IssueByOrder"), HttpPost]
    [DisplayName("订单创建出库任务")]
    public async Task<bool> IssueByOrder([FromQuery] long orderId, [FromQuery] string? strategyCode = null,
        [FromBody] List<WmsManualSourceInput>? manualSources = null)
    {
        // ① 只有「已审核」的订单支持（下面的条件更新再兜一次并发）
        var order = await _orderRep.AsQueryable().FirstAsync(o => o.Id == orderId)
            ?? throw Oops.Oh("出库订单不存在");
        if (order.Status != WmsOutboundOrderStatusEnum.Approved)
            throw Oops.Oh($"订单当前状态为「{order.Status.GetDescription()}」，只有已审核的订单可以创建出库任务");

        // ② 事务内：条件抢占 → 货源组装 → 下发设备任务（任务锚点=订单Id，不建波次）
        return await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            await OccupyOrderForIssueAsync(order);
            var orders = new List<WmsOutboundOrder> { order };
            var details = await ResolvePickDetailsAsync(orders, strategyCode, manualSources, "该订单当前没有可出库的货源明细");
            await _taskCenter.CreateDirectOutboundDeviceAsync(order.Id, order.WarehouseId, order.OrderNo, details);
            return true;
        });
    }

    /// <summary>② 条件抢占订单：已审核 → 出库任务已创建，不写 WaveId、不落波次记录</summary>
    private async Task OccupyOrderForIssueAsync(WmsOutboundOrder order)
    {
        var affected = await _orderRep.AsUpdateable()
            .SetColumns(o => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.TaskCreated })
            .Where(o => o.Id == order.Id && o.Status == WmsOutboundOrderStatusEnum.Approved)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("订单状态已变化（可能已创建出库任务），请刷新重试");
    }

    /// <summary>查看波次下的拣货任务（原型：拣货任务页；含仓库导航与明细物料，返回 Vo 不直接吐实体）</summary>
    [DisplayName("查询拣货任务")]
    public async Task<WmsPickTaskPageVo?> GetPickTask([FromQuery] long waveId)
    {
        var task = await _taskRep.AsQueryable().Includes(u => u.Warehouse).FirstAsync(t => t.WaveId == waveId);
        if (task == null) return null;

        task.Details = await _taskDetailRep.AsQueryable()
            .Where(d => d.TaskId == task.Id)
            .Includes(d => d.Sku)
            .OrderBy(d => d.LocationCode)
            .ToListAsync();
        return task.Adapt<WmsPickTaskPageVo>();
    }

    /// <summary>
    /// 提交拣货：按物料逐行（可分多趟）录入实拣数量，只回写拣货数据，不动库存账。
    /// 【拣货不扣库存 · 业务口径】账面在出库订单审核时已处理、实物装载在出库设备任务完成时已扣减，
    ///   拣货阶段只补齐实拣数量与状态，绝不再产生任何库存增减（再扣一次就是重复扣账）。
    ///
    /// 【扣账时机 · 与硬件出库衔接】出库设备任务在波次「出库任务」下发阶段已按库位+托盘创建多个，
    ///   每个硬件执行完成那一刻扣自己那部分托盘/装载；全部完成后按订单激活审核时建的拣货任务
    ///   （见 WmsTaskService.SyncContainerByTaskAsync → SettleOutboundTaskAsync / ActivateWavePickTasksAsync）；
    ///   整体库存已在出库单审核通过时扣掉——拣货环节两账都不再动，只回写实拣数据。
    /// 【可重复提交】前端允许分多趟、逐行提交，因此只回写「本次比上次多拣的差值」，
    ///   数量回退直接拒绝，避免实拣数据反向漂移。
    /// 【乐观锁】每行按「实拣数 = 本次读到的旧值 + 增量」条件更新，订单明细用 SQL 级
    ///   PickedQty = PickedQty + delta 原子累加——并发双击提交时后到者受影响 0 行 → 整体回滚。
    /// 【短拣结案】input.Finish = true 表示现场确认剩余货物找不到：
    ///   已拣部分照常出库并转复核，任务标记「有异常」并记录短拣数量，供后续补发/责任追溯。
    /// 【事务】回写明细、回写订单、结案流转必须同生共死，任一失败整体回滚。
    /// </summary>
    [ApiDescriptionSettings(Name = "SubmitPick"), HttpPost]
    [DisplayName("提交拣货")]
    public async Task<bool> SubmitPick(SubmitPickInput input)
    {
        // ① 校验任务/波次状态与明细行（重复 Id 拦截），加载任务明细与输入映射
        var (task, details, inputMap) = await ValidatePickSubmitAsync(input);

        // ② 事务内：拣货员回写 → 逐行实拣增量 → 订单累加 → 中间态/结案分支
        //    保持 _taskRep.Context 与其他方法一致（拣货任务主表事务上下文）
        return await WmsDbScope.RunAsync(_taskRep.Context, async () =>
        {
            await SavePickerIfProvidedAsync(task, input);
            var deltaMap = await WritePickActualsAsync(details, inputMap);
            await RollUpOrderPickedQtyAsync(deltaMap);
            await CloseOrKeepPickingAsync(task, details, input.Finish);
            return true;
        });
    }

    /// <summary>① 提交拣货前置校验：任务状态、波次状态、明细行不重复；返回任务/明细/输入映射</summary>
    private async Task<(WmsPickTask Task, List<WmsPickTaskDetail> Details, Dictionary<long, PickDetailInput> InputMap)>
        ValidatePickSubmitAsync(SubmitPickInput input)
    {
        var task = await _taskRep.GetByIdAsync(input.Id) ?? throw Oops.Oh("拣货任务不存在");
        if (task.Status is not (WmsPickStatusEnum.Waiting or WmsPickStatusEnum.Picking))
            throw Oops.Oh("当前状态不允许提交拣货");

        // 波次已作废/已完成不能继续拣；看板快捷出库任务无波次（WaveId=0）跳过
        if (task.WaveId > 0)
        {
            var wave = await Rep.GetByIdAsync(task.WaveId) ?? throw Oops.Oh("波次不存在");
            if (wave.Status is not (WmsWaveStatusEnum.Waiting or WmsWaveStatusEnum.Picking))
                throw Oops.Oh("波次已作废或已完成，不能再提交拣货");
        }

        // 明细 Id 不可重复，否则 ToDictionary 抛 ArgumentException 冒泡成 500
        var pickDetails = input.Details ?? new();
        if (pickDetails.Select(d => d.DetailId).Distinct().Count() != pickDetails.Count)
            throw Oops.Oh("提交明细存在重复行，请检查后重试");

        var details = await _taskDetailRep.AsQueryable().Where(d => d.TaskId == task.Id).ToListAsync();
        return (task, details, pickDetails.ToDictionary(d => d.DetailId));
    }

    /// <summary>⓪ 拣货员：传了就回写任务，未传保留原值</summary>
    private async Task SavePickerIfProvidedAsync(WmsPickTask task, SubmitPickInput input)
    {
        if (input.PickerUserId is not > 0) return;
        task.PickerUserId = input.PickerUserId;
        task.PickerUserName = input.PickerUserName ?? "";
        await _taskRep.AsUpdateable()
            .SetColumns(u => new WmsPickTask { PickerUserId = task.PickerUserId, PickerUserName = task.PickerUserName })
            .Where(u => u.Id == task.Id)
            .ExecuteCommandAsync();
    }

    /// <summary>③④ 中间态保持拣货中 / 结案收口拣货任务与波次（复核单由 ConfirmPick 人工建）</summary>
    private async Task CloseOrKeepPickingAsync(WmsPickTask task, List<WmsPickTaskDetail> details, bool finish)
    {
        // 明细未全部完成且未显式结束 → 保持拣货中，等后续逐行提交
        if (!details.All(d => d.Status == WmsPickDetailStatusEnum.Finished) && !finish)
        {
            await _taskRep.AsUpdateable()
                .SetColumns(u => new WmsPickTask { Status = WmsPickStatusEnum.Picking })
                .Where(u => u.Id == task.Id)
                .ExecuteCommandAsync();
            return;
        }
        // 结案：只收口拣货任务/波次
        await ClosePickTaskAsync(task, details);
    }

    /// <summary>
    /// 确认拣货完成 → 创建复核包装单（一拣货任务一张，1:1）。
    /// 【时机】拣货任务结案（已完成/短拣完成）后由人工确认才建单，不再在提交拣货时自动建。
    /// 【幂等】按关联出库订单Id查重复核单，重复确认直接返回成功。
    /// 【事务】复核单与订单「拣货中 → 待复核」同生共死。
    /// </summary>
    [ApiDescriptionSettings(Name = "ConfirmPick"), HttpPost]
    [DisplayName("确认生成复核包装")]
    public async Task<bool> ConfirmPick([FromQuery] long id)
    {
        var task = await _taskRep.GetByIdAsync(id) ?? throw Oops.Oh("拣货任务不存在");
        if (task.Status is not (WmsPickStatusEnum.Finished or WmsPickStatusEnum.ShortPick))
            throw Oops.Oh("只有已完成/短拣完成的拣货任务可以确认生成复核包装");
        if (task.OutboundOrderId <= 0) throw Oops.Oh("该拣货任务未关联出库订单，无法生成复核包装");
        // 幂等：已存在有效复核单（非取消）直接返回；复核被取消后允许重新生成，故取消单不算重复
        if (await _recheckRep.IsAnyAsync(r => r.OutboundOrderId == task.OutboundOrderId
                && r.Status != WmsRecheckStatusEnum.Canceled)) return true;

        var order = await _orderRep.GetByIdAsync(task.OutboundOrderId) ?? throw Oops.Oh("关联出库订单不存在");
        if (order.Status != WmsOutboundOrderStatusEnum.Picking) throw Oops.Oh("出库订单当前状态不允许生成复核包装");

        // 事务内：建复核单 + 订单流转待复核（条件更新兜底并发）
        return await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            await CreateRecheckOrderAsync(order, task);
            var affected = await _orderRep.AsUpdateable()
                .SetColumns(o => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.WaitingRecheck })
                .Where(o => o.Id == order.Id && o.Status == WmsOutboundOrderStatusEnum.Picking)
                .ExecuteCommandAsync();
            if (affected == 0) throw Oops.Oh("订单状态已变化，请刷新重试");
            return true;
        });
    }

    /// <summary>生成复核包装单：单号走编码规则，短拣缺口写进备注供复核环节查看</summary>
    private async Task CreateRecheckOrderAsync(WmsOutboundOrder order, WmsPickTask task)
    {
        var remark = task.Status == WmsPickStatusEnum.ShortPick ? task.AbnormalReason : "";
        await _recheckRep.InsertAsync(new WmsRecheckOrder
        {
            OrderNo = await GenerateRecheckOrderNoAsync(),
            OutboundOrderId = order.Id,
            OutboundOrderNo = order.OrderNo,
            WarehouseId = order.WarehouseId,
            Status = WmsRecheckStatusEnum.Waiting,
            Remark = remark.Length > 256 ? remark[..256] : remark
        });
    }

    /// <summary>
    /// 拣货异常上报（原型：拣货任务 → 异常上报）。
    /// 现场遇到缺货、破损、库位不符时先挂异常，任务暂停拣货（不能再提交实拣数量），
    /// 由主管处理后点「恢复拣货」继续；异常原因会随任务留档，便于事后统计拣货差异。
    /// 【事务】主表状态更新与任务中心镜像同步同事务，中途失败整体回滚，杜绝状态漂移。
    /// </summary>
    [ApiDescriptionSettings(Name = "ReportAbnormal"), HttpPost]
    [DisplayName("上报拣货异常")]
    public async Task<bool> ReportAbnormal(PickAbnormalInput input)
    {
        if (string.IsNullOrWhiteSpace(input.Reason)) throw Oops.Oh("请填写异常原因");

        var task = await _taskRep.GetByIdAsync(input.Id) ?? throw Oops.Oh("拣货任务不存在");
        if (task.Status is not (WmsPickStatusEnum.Waiting or WmsPickStatusEnum.Picking))
            throw Oops.Oh("当前状态不允许上报异常");

        await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            // ① 条件更新（带原状态）：并发下若已被 SubmitPick/Resume 改态，后到者受影响 0 行直接回滚
            var affected = await _taskRep.AsUpdateable()
                .SetColumns(u => new WmsPickTask { Status = WmsPickStatusEnum.Abnormal, AbnormalReason = input.Reason })
                .Where(u => u.Id == task.Id
                    && (u.Status == WmsPickStatusEnum.Waiting || u.Status == WmsPickStatusEnum.Picking))
                .ExecuteCommandAsync();
            if (affected == 0) throw Oops.Oh("任务状态已变化，请刷新重试");

            // ② 双写同步：统一任务中心镜像行同步挂「操作失败待处理」
            task.Status = WmsPickStatusEnum.Abnormal;
            task.AbnormalReason = input.Reason;
            await _taskCenter.SyncPickTaskAsync(task);
        });
        return true;
    }

    /// <summary>恢复拣货：异常处理完毕后把任务退回拣货中，继续录实拣数量（主表 + 镜像同事务）</summary>
    [ApiDescriptionSettings(Name = "Resume"), HttpPost]
    [DisplayName("恢复拣货")]
    public async Task<bool> Resume([FromQuery] long id)
    {
        var task = await _taskRep.GetByIdAsync(id) ?? throw Oops.Oh("拣货任务不存在");
        if (task.Status != WmsPickStatusEnum.Abnormal) throw Oops.Oh("只有异常状态的拣货任务可以恢复");

        await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            // ① 条件更新（带原状态）：并发重复恢复/上报时后到者受影响 0 行直接回滚；
            //    异常原因按原实现保留（留档），不改业务口径
            var affected = await _taskRep.AsUpdateable()
                .SetColumns(u => new WmsPickTask { Status = WmsPickStatusEnum.Picking })
                .Where(u => u.Id == task.Id && u.Status == WmsPickStatusEnum.Abnormal)
                .ExecuteCommandAsync();
            if (affected == 0) throw Oops.Oh("任务状态已变化，请刷新重试");

            // ② 双写同步：镜像行退回「执行中」
            task.Status = WmsPickStatusEnum.Picking;
            await _taskCenter.SyncPickTaskAsync(task);
        });
        return true;
    }

    /// <summary>
    /// 作废波次：把订单退回已审核状态。
    /// 【死锁出口】除「待拣货」外，「拣货中但一行都没拣到」的波次也允许作废——
    /// 否则现场拣错一次就永远回不了头，订单卡在「拣货中」、库存与单据全部僵死。
    /// 有任何实拣出库（实拣数量 > 0）的波次仍拒绝作废，避免库存已扣、订单却作废的账实错乱。
    /// 【出库任务护栏】出库任务已开始执行/已完成（库存可能已扣）的波次拒绝作废；
    /// 「待执行」的出库任务不拦，随作废一并在任务中心终止（见下方 MirrorVoidPickTaskAsync）。
    /// 【事务边界】入口只负责开事务，写操作委托 VoidCoreAsync；订单作废联动复用同一核心方法，
    ///   使「波次作废 + 订单作废」处于同一事务，杜绝一方成功一方失败的状态脱钩。
    /// </summary>
    [ApiDescriptionSettings(Name = "Void"), HttpPost]
    [DisplayName("作废波次")]
    public async Task<bool> Void(VoidInput input)
    {
        return await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            await VoidCoreAsync(input);
            return true;
        });
    }

    /// <summary>
    /// 波次作废核心写操作（不自带事务，调用方须已开事务）：
    ///   ① 状态与在途任务校验 → ② 条件收口波次 → ③ 订单退回解绑 → ④ 分播关联取消 → ⑤ 拣货任务回退 → ⑥ 任务中心镜像收口。
    /// 供 Void 入口与「订单作废联动波次」共用，保证两条链路口径一致、同生共死。
    /// </summary>
    internal async Task VoidCoreAsync(VoidInput input)
    {
        // ① 校验波次可作废（状态白名单 + 在途任务护栏 + 拣货量护栏）
        var wave = await ValidateWaveVoidableCoreAsync(input);

        // ② 条件收口波次 → ③ 订单退回解绑 → ④ 分播关联取消 → ⑤ 拣货任务回退 → ⑥ 任务中心镜像收口
        await CloseWaveForVoidAsync(wave, input.Reason);
        await ReturnOrdersToApprovedAsync(wave.Id);
        await CancelWaveOrderRowsAsync(wave.Id);
        await ReturnPickTasksToWaitingOutboundAsync(wave.Id, input.Reason);
        await _taskCenter.MirrorVoidPickTaskAsync(wave.Id, $"波次已作废：{input.Reason}");
    }

    /// <summary>① 校验波次可作废：状态白名单、出库任务未执行、拣货中波次一行未拣</summary>
    private async Task<WmsWave> ValidateWaveVoidableCoreAsync(VoidInput input)
    {
        var wave = await Rep.GetByIdAsync(input.Id) ?? throw Oops.Oh("波次不存在");
        if (wave.Status is not (WmsWaveStatusEnum.Waiting or WmsWaveStatusEnum.Picking))
            throw Oops.Oh("只有待拣货、或未拣到任何货的拣货中波次可以作废");

        // 出库任务已下发执行/完成（库存可能已扣）→ 禁止作废，防止作废后重新组波二次出库
        await _taskCenter.EnsureWaveOutboundNotExecutingAsync(wave.Id);
        // 拣货中的波次必须「一行都没拣到」才允许作废（按波次下全部任务汇总）
        if (wave.Status == WmsWaveStatusEnum.Picking)
            await EnsureWaveVoidableAsync(wave.Id);
        return wave;
    }

    /// <summary>② 条件收口波次为已作废：并发状态变化时受影响 0 行 → 回滚</summary>
    private async Task CloseWaveForVoidAsync(WmsWave wave, string reason)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsWave { Status = WmsWaveStatusEnum.Voided, Remark = reason })
            .Where(u => u.Id == wave.Id
                && (u.Status == WmsWaveStatusEnum.Waiting || u.Status == WmsWaveStatusEnum.Picking))
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("波次状态已变化，请刷新重试");
    }

    /// <summary>③ 订单退回已审核并解绑波次</summary>
    private async Task ReturnOrdersToApprovedAsync(long waveId) =>
        await _orderRep.AsUpdateable()
            .SetColumns(u => new WmsOutboundOrder { WaveId = null, Status = WmsOutboundOrderStatusEnum.Approved })
            .Where(u => u.WaveId == waveId)
            .ExecuteCommandAsync();

    /// <summary>④ 作废波次下的分播关联行：保留历史关联，状态改为已取消，避免继续显示在待作业队列</summary>
    private async Task CancelWaveOrderRowsAsync(long waveId) =>
        await _waveOrderRep.AsUpdateable()
            .SetColumns(x => new WmsWaveOrder { Status = WmsWaveOrderStatusEnum.Canceled })
            .Where(x => x.WaveId == waveId)
            .ExecuteCommandAsync();

    /// <summary>⑤ 拣货任务批量退回待出库并解绑波次（任务不删，保留审核时 1:1 关系供重新激活）</summary>
    private async Task ReturnPickTasksToWaitingOutboundAsync(long waveId, string reason) =>
        await _taskRep.AsUpdateable()
            .SetColumns(u => new WmsPickTask
            {
                Status = WmsPickStatusEnum.WaitingOutbound,
                WaveId = 0,
                WaveNo = "",
                AbnormalReason = $"波次作废退回：{reason}"
            })
            .Where(u => u.WaveId == waveId
                && (u.Status == WmsPickStatusEnum.Waiting || u.Status == WmsPickStatusEnum.Picking || u.Status == WmsPickStatusEnum.Abnormal))
            .ExecuteCommandAsync();

    /// <summary>
    /// 作废前置校验：波次下已有结案任务或任何实拣数量都不允许作废，避免账实脱钩。
    /// 一订单一任务，按波次下全部任务汇总实拣量，不能只查第一张。
    /// </summary>
    private async Task EnsureWaveVoidableAsync(long waveId)
    {
        var tasks = await _taskRep.AsQueryable().Where(t => t.WaveId == waveId).ToListAsync();
        if (tasks.Any(t => t.Status is WmsPickStatusEnum.Finished or WmsPickStatusEnum.ShortPick))
            throw Oops.Oh("波次的拣货任务已结案，不能再作废波次");
        if (tasks.Count == 0) return;

        var taskIds = tasks.Select(t => t.Id).ToList();
        var pickedQty = await _taskDetailRep.AsQueryable()
            .Where(d => taskIds.Contains(d.TaskId))
            .SumAsync(d => d.ActualQty);
        if (pickedQty > 0)
            throw Oops.Oh("波次已有拣货出库（实拣数量大于 0），不能作废；请完成拣货后按订单处理");
    }

    /// <summary>
    /// 【出库货源推荐】创建出库任务前的只读预览：把「按策略分配」的结果按明细汇总给前端弹框确认。
    ///   波次入口校验波次必须「待拣货」；订单入口校验订单必须「已审核」（免手工建波次的单订单场景）。
    ///   分配算法与 Issue 创建任务共用同一方法（AllocateForOrdersAsync），预览到什么就会创建什么。
    /// 【切换策略】input.StrategyCode 由前端弹框的策略下拉传入；返回行里带上命中策略信息供展示。
    /// </summary>
    [ApiDescriptionSettings(Name = "RecommendOutboundSources"), HttpGet]
    [DisplayName("推荐出库货源库位")]
    public async Task<List<WmsOutboundRecommendVo>> RecommendOutboundSources([FromQuery] WmsOutboundRecommendInput input)
    {
        // ① 按波次/订单解析订单集合并校验状态
        var orders = await ResolveRecommendOrdersAsync(input);

        // ② 与创建任务同一分配算法（只读），保证「推荐即所得」
        var (allocRows, strategy) = await AllocateForOrdersAsync(orders, input.StrategyCode);

        // ③ 加载明细物料名/需求量，投影为 Vo 返回
        var detailMap = await LoadRecommendDetailMapAsync(allocRows);
        return ProjectRecommendVos(allocRows, detailMap, strategy);
    }

    /// <summary>① 按波次或订单解析待推荐订单：波次要待拣货、订单要已审核，二选一</summary>
    private async Task<List<WmsOutboundOrder>> ResolveRecommendOrdersAsync(WmsOutboundRecommendInput input)
    {
        List<WmsOutboundOrder> orders;
        if (input.WaveId > 0)
        {
            var wave = await Rep.GetByIdAsync(input.WaveId) ?? throw Oops.Oh("波次不存在");
            if (wave.Status != WmsWaveStatusEnum.Waiting) throw Oops.Oh("只有待拣货的波次可以推荐出库货源");
            orders = await _orderRep.AsQueryable().Where(o => o.WaveId == input.WaveId).ToListAsync();
        }
        else if (input.OrderId > 0)
        {
            var order = await _orderRep.AsQueryable().FirstAsync(o => o.Id == input.OrderId)
                ?? throw Oops.Oh("出库订单不存在");
            if (order.Status != WmsOutboundOrderStatusEnum.Approved)
                throw Oops.Oh($"订单当前状态为「{order.Status.GetDescription()}」，只有已审核的订单可以推荐出库货源");
            orders = new List<WmsOutboundOrder> { order };
        }
        else throw Oops.Oh("请指定波次或出库订单");

        if (orders.Count == 0) throw Oops.Oh("没有可出库的订单明细");
        return orders;
    }

    /// <summary>③-1 加载分配行对应的订单明细（含物料），供 Vo 展示规格名称与剩余需求</summary>
    private async Task<Dictionary<long, WmsOutboundOrderDetail>> LoadRecommendDetailMapAsync(
        List<WmsPickTaskDetail> allocRows)
    {
        var detailIds = allocRows.Select(r => r.OrderDetailId).Distinct().ToList();
        return (await _orderDetailRep.AsQueryable()
                .Includes(d => d.Sku)
                .Where(d => detailIds.Contains(d.Id))
                .ToListAsync())
            .ToDictionary(d => d.Id);
    }

    /// <summary>③-2 分配行投影为推荐 Vo：带出物料名/剩余需求与命中策略信息</summary>
    private static List<WmsOutboundRecommendVo> ProjectRecommendVos(List<WmsPickTaskDetail> allocRows,
        Dictionary<long, WmsOutboundOrderDetail> detailMap, WmsStrategy? strategy) =>
        allocRows.Select(r =>
        {
            var d = detailMap[r.OrderDetailId];
            return new WmsOutboundRecommendVo
            {
                OrderId = r.OutboundOrderId,
                OrderNo = r.OutboundOrderNo,
                OrderDetailId = r.OrderDetailId,
                SkuId = r.SkuId,
                SkuName = d.Sku?.Name ?? "",
                SkuSpec = d.Sku?.Spec ?? "",
                SkuUnit = d.Sku?.Unit ?? "",
                NeedQty = d.ExpectQty - d.PickedQty,
                AllocQty = r.ExpectQty,
                LocationId = r.LocationId,
                LocationCode = r.LocationCode,
                ContainerCode = r.ContainerCode,
                BatchNo = r.BatchNo,
                // 命中策略信息随行返回（同批相同）：前端取首行展示「当前策略」，切换后重新拉取
                StrategyCode = strategy?.StrategyCode ?? "",
                StrategyName = strategy?.StrategyName ?? "",
                AllocationRule = strategy?.AllocationRule ?? WmsAllocationRule.DefaultOf(WmsStrategyTypeEnum.Outbound)
            };
        }).ToList();

    /// <summary>
    /// 【手动选库位】按「单据仓库 + 明细物料规格」列出可拣库位/托盘/批次、可用量及明细需求数量。
    /// 与策略推荐共用同一候选池口径（货在可用库位上、未清空/未锁定、Quantity - LockedQuantity > 0），
    /// 只是把「策略自动排序切分」换成「操作员逐行指定出库数量」；只读，不写库。
    /// 【数量口径】expectQty = 同规格明细 ExpectQty 合计，needQty = ExpectQty - PickedQty 合计；
    ///   波次入口合并该波次下所有订单明细，提交时按规格校验「手动选择数量合计 = needQty」。
    /// </summary>
    /// <param name="orderId">出库订单Id（订单直发入口，与 waveId 二选一）</param>
    /// <param name="waveId">波次Id（波次下发入口，与 orderId 二选一）</param>
    /// <param name="keyword">库位/托盘/规格号码/物料名称关键字（可空）</param>
    [ApiDescriptionSettings(Name = "ManualSources"), HttpGet]
    [DisplayName("手动选库位可选货源")]
    public async Task<List<WmsManualSourceVo>> GetManualSources([FromQuery] long orderId = 0,
        [FromQuery] long waveId = 0, [FromQuery] string? keyword = null)
    {
        var (warehouseId, details) = await LoadManualDemandAsync(orderId, waveId);
        if (details.Count == 0) return new List<WmsManualSourceVo>();

        var demand = details.GroupBy(d => d.SkuId).ToDictionary(g => g.Key, g => new
        {
            ExpectQty = g.Sum(d => d.ExpectQty),
            NeedQty = g.Sum(d => d.ExpectQty - d.PickedQty)
        });
        var rows = await _dispatcher.QueryPickableSourcesAsync(warehouseId, demand.Keys.ToList());
        return rows
            .Where(c => string.IsNullOrWhiteSpace(keyword) || MatchManualKeyword(c, keyword))
            .OrderBy(c => c.SkuId)
            .ThenBy(c => c.Location?.Code ?? "")
            .Select(c => new WmsManualSourceVo
            {
                ContentId = c.Id,
                SkuId = c.SkuId,
                SkuCode = c.Sku?.Code ?? "",
                SkuName = c.Sku?.Name ?? "",
                Spec = c.Sku?.Spec ?? "",
                LocationId = c.LocationId ?? 0,
                LocationCode = c.Location?.Code ?? "",
                ContainerCode = c.Container?.Code ?? "",
                BatchNo = c.Batch?.BatchNo ?? "",
                AvailableQty = c.Quantity - c.LockedQuantity,
                ExpectQty = demand[c.SkuId].ExpectQty,
                NeedQty = demand[c.SkuId].NeedQty
            }).ToList();
    }

    #region 内部实现

    /// <summary>
    /// 手动货源的需求主体：按 orderId / waveId 取同一仓库的出库订单（波次合并其下所有订单）。
    /// 只读；两参数必须二选一，保证候选规格与提交校验落在同一批单据明细上。
    /// </summary>
    private async Task<(long WarehouseId, List<WmsOutboundOrderDetail> Details)> LoadManualDemandAsync(long orderId, long waveId)
    {
        if ((orderId > 0) == (waveId > 0)) throw Oops.Oh("请指定出库订单或波次（二者选一）");
        var orders = orderId > 0
            ? await _orderRep.AsQueryable().Where(o => o.Id == orderId).ToListAsync()
            : await _orderRep.AsQueryable().Where(o => o.WaveId == waveId).ToListAsync();
        if (orders.Count == 0) throw Oops.Oh("出库订单不存在");

        var warehouseIds = orders.Select(o => o.WarehouseId).Distinct().ToList();
        if (warehouseIds.Count > 1) throw Oops.Oh("手动选库位只支持同一仓库的出库订单");
        return (warehouseIds[0], await LoadPendingDetailsAsync(orders.Select(o => o.Id).ToList()));
    }

    /// <summary>未拣完明细：候选规格展示与提交数量校验共用同一口径 ExpectQty - PickedQty > 0（只读）</summary>
    private async Task<List<WmsOutboundOrderDetail>> LoadPendingDetailsAsync(List<long> orderIds)
    {
        return await _orderDetailRep.AsQueryable()
            .Where(d => orderIds.Contains(d.OrderId) && d.ExpectQty - d.PickedQty > 0)
            .ToListAsync();
    }

    /// <summary>关键字命中：规格号码 / 物料名称 / 库位编码 / 托盘编码</summary>
    private static bool MatchManualKeyword(WmsContainerContent c, string keyword)
        => (c.Sku?.Code ?? "").Contains(keyword)
           || (c.Sku?.Name ?? "").Contains(keyword)
           || (c.Location?.Code ?? "").Contains(keyword)
           || (c.Container?.Code ?? "").Contains(keyword);

    /// <summary>
    /// 【手动货源】把操作员选中的装载行转成设备任务货源明细（订单直发 / 波次下发共用）：
    ///   只按 ContentId 回查实物（仓库/规格/库位/可用量以后端为准），先按「规格提交数量 = 明细剩余需求」强校验，
    ///   再按订单明细剩余需求分摊数量。产出与策略分配同一种 WmsPickTaskDetail，建模/锁量/结算完全复用任务中心。
    /// 【事务口径】只读校验 + 组装，不写库；由调用方 Issue / IssueByOrder 统一事务提交。
    /// </summary>
    private async Task<List<WmsPickTaskDetail>> BuildManualPickDetailsAsync(
        List<WmsOutboundOrder> orders, List<WmsManualSourceInput> manualSources)
    {
        // 同一装载行可能被重复勾选：先合并数量，避免锁量时按多行重复预占
        var picked = manualSources.Where(s => s.ContentId > 0 && s.Qty > 0)
            .GroupBy(s => s.ContentId).ToDictionary(g => g.Key, g => g.Sum(s => s.Qty));
        if (picked.Count == 0) throw Oops.Oh("请选择出库库位并填写大于 0 的出库数量");

        var details = await LoadPendingDetailsAsync(orders.Select(o => o.Id).ToList());
        var rows = await _dispatcher.LoadSourceByIdsAsync(picked.Keys.ToList());
        ValidateManualSources(orders, rows, picked, details);
        await EnsureManualSourcesNotReservedAsync(rows, orders[0].WarehouseId);

        var remainOf = details.ToDictionary(d => d.Id, d => d.ExpectQty - d.PickedQty);
        var orderById = orders.ToDictionary(o => o.Id, o => o);
        var result = new List<WmsPickTaskDetail>();
        foreach (var row in rows)
            result.AddRange(SplitManualDetail(row, picked[row.Id], details, remainOf, orderById));
        if (remainOf.Any(kv => kv.Value > 0)) throw Oops.Oh("手动出库数量未覆盖全部订单明细需求");
        return result;
    }

    /// <summary>
    /// 手动货源提交强校验：货源行必须全部有效（存在、在库位、未清空、属于本单仓库与明细规格、可用量足够）；
    /// 且每个规格的提交数量必须正好等于该规格「明细配置数量 - 已拣数量」之和，不多不少才允许下发。
    /// </summary>
    private static void ValidateManualSources(List<WmsOutboundOrder> orders, List<WmsContainerContent> rows,
        Dictionary<long, decimal> picked, List<WmsOutboundOrderDetail> details)
    {
        if (rows.Count != picked.Count) throw Oops.Oh("存在不存在或已失效的手动货源行，请重新选择库位");
        var warehouseIds = orders.Select(o => o.WarehouseId).Distinct().ToList();
        foreach (var row in rows)
        {
            var qty = picked[row.Id];
            if (row.Container == null || !warehouseIds.Contains(row.Container.WarehouseId ?? 0))
                throw Oops.Oh($"装载行 {row.Id} 不属于出库仓库");
            if (details.All(d => d.SkuId != row.SkuId)) throw Oops.Oh($"装载行 {row.Id} 的物料不属于该订单明细");
            if (row.LocationId == null || row.LocationId <= 0 || row.Status == WmsContainerContentStatusEnum.Cleared)
                throw Oops.Oh($"装载行 {row.Id} 不在库位上或已清空");
            if (row.Location == null || row.Location.Status != WmsLocationStatus.Available)
                throw Oops.Oh($"装载行 {row.Id} 所在库位已锁定/禁用，不能出库");
            if (row.Status == WmsContainerContentStatusEnum.Locked)
                throw Oops.Oh($"装载行 {row.Id} 已锁定，不能出库");
            if (row.Quantity - row.LockedQuantity < qty) throw Oops.Oh($"装载行 {row.Id} 可出数量不足（需 {qty}）");
        }

        var needBySku = details.GroupBy(d => d.SkuId)
            .ToDictionary(g => g.Key, g => g.Sum(d => d.ExpectQty - d.PickedQty));
        var pickedBySku = rows.GroupBy(r => r.SkuId)
            .ToDictionary(g => g.Key, g => g.Sum(r => picked[r.Id]));
        foreach (var kv in needBySku)
            if (pickedBySku.GetValueOrDefault(kv.Key) != kv.Value)
                throw Oops.Oh($"物料规格 {kv.Key} 手动选择数量 {pickedBySku.GetValueOrDefault(kv.Key)} 与订单明细配置数量 {kv.Value} 不一致");
    }

    /// <summary>
    /// 手动货源预占护栏：与自动分配共用「有效预占」口径，手动选中的装载行若位于被占用库位直接拒绝，
    /// 避免绕过 QueryPickableSourcesAsync 的排除逻辑造成同一库位被两张出库任务双占。
    /// </summary>
    private async Task EnsureManualSourcesNotReservedAsync(List<WmsContainerContent> rows, long warehouseId)
    {
        var reservedIds = await _dispatcher.GetActiveReservedLocationIdsAsync(warehouseId,
            WmsLocationReserveType.Outbound, WmsLocationReserveType.Move, WmsLocationReserveType.Count);
        if (reservedIds.Count == 0) return;
        var hit = rows.FirstOrDefault(r => r.LocationId != null && reservedIds.Contains(r.LocationId.Value));
        if (hit != null)
            throw Oops.Oh($"装载行 {hit.Id} 所在库位 {hit.Location?.Code ?? ""} 正被其它未完成任务占用，不能手动选择出库");
    }

    /// <summary>按物料规格把一条手动货源分摊到订单明细：超出剩余需求直接拒绝；波次下按明细所属订单回填单号</summary>
    private static List<WmsPickTaskDetail> SplitManualDetail(WmsContainerContent row, decimal qty,
        List<WmsOutboundOrderDetail> details, Dictionary<long, decimal> remainOf,
        Dictionary<long, WmsOutboundOrder> orderById)
    {
        var result = new List<WmsPickTaskDetail>();
        foreach (var d in details.Where(d => d.SkuId == row.SkuId))
        {
            if (qty <= 0) break;
            var remain = remainOf[d.Id];
            if (remain <= 0) continue;
            var take = Math.Min(qty, remain);
            remainOf[d.Id] = remain - take;
            qty -= take;
            var order = orderById[d.OrderId];
            result.Add(new WmsPickTaskDetail
            {
                OutboundOrderId = order.Id,
                OrderDetailId = d.Id,
                OutboundOrderNo = order.OrderNo,
                SkuId = row.SkuId,
                BatchNo = row.Batch?.BatchNo ?? "",
                ContainerCode = row.Container?.Code ?? "",
                LocationId = row.LocationId ?? 0,
                LocationCode = row.Location?.Code ?? "",
                ExpectQty = take,
                Remark = "手动选择库位"
            });
        }
        if (qty > 0) throw Oops.Oh($"物料 {row.SkuId} 手动出库数量超过订单明细需求");
        return result;
    }

    /// <summary>
    /// 【拣货分配算法】为一批出库订单逐行分配具体托盘装载行 —— 波次「创建出库任务」与
    /// 「货源推荐预览」共用（同一算法保证推荐即所得），已接入策略执行器（策略模式分发）：
    ///   候选装载行先由 WmsOutboundSourceQueryService 查出（可用量/库位/仓库过滤），
    ///   再由 WmsStrategyDispatcher 按「出库策略（type=1）」的 AllocationRule 排序
    ///   （整托优先/FIFO/FEFO/LIFO/波次拣选/清空优先，默认 PALLET_FIRST＝整托优先 + 最少出库任务），
    ///   再按顺序能拣多少拣多少直到需求满足。
    ///   可用量 = 装载行总数 - 冻结数（冻结货不允许出库）；不足直接抛错拒绝下发。
    ///   新增规则时只需在 Strategy/Outbound/ 加一个继承 OutboundStrategyBase 的 sealed 类，注册表反射自动收录。
    /// 【为什么不再做仓库级库存汇总校验】整体库存已在出库单审核通过时扣减（Approve → OutAsync），
    ///   此处只分配托盘装载行，装载行自身的「可用量口径」已足够，重复汇总反而会误判。
    /// </summary>
    /// <param name="orders">同仓库的出库订单（波次内订单，或单订单直发）</param>
    /// <param name="strategyCode">
    /// 拣货策略编码（推荐弹框与下发接口传同一个值）；null/空 = 该仓库优先级最高的拣货策略。
    /// </param>
    /// <returns>分配结果 + 命中的策略（供推荐接口回传策略信息，下发侧忽略）</returns>
    private async Task<(List<WmsPickTaskDetail> Details, WmsStrategy? Strategy)> AllocateForOrdersAsync(
        List<WmsOutboundOrder> orders, string? strategyCode = null)
    {
        var result = new List<WmsPickTaskDetail>();
        // 【波次内内存预占】按装载行 Id 累计本次已分配量，避免多单重复命中同一托盘导致超卖；
        // 出库任务创建时才原子写 LockedQuantity，因此这里按 Quantity - LockedQuantity 单一口径即可。
        var reserved = new Dictionary<long, decimal>();
        var ctx = new AllocationContext(strategyCode);

        foreach (var order in orders)
        {
            var orderDetails = await _orderDetailRep.AsQueryable()
                .Where(d => d.OrderId == order.Id && d.ExpectQty - d.PickedQty > 0)
                .ToListAsync();
            foreach (var od in orderDetails)
            {
                var need = RemainingNeed(od);
                // ① 查询可拣装载行（出库查询服务）→ ② 解析策略并排序 → ③ 逐行切分分配
                var candidates = await _dispatcher.QueryPickableSourcesAsync(order.WarehouseId, new List<long> { od.SkuId });
                var sorted = await ResolveAndSortSourcesAsync(candidates, need, order.WarehouseId, ctx);
                AllocateOneDetail(result, order, od, sorted, need, reserved);
            }
        }
        // 策略随结果返回：推荐接口据此回填策略编码/名称/规则
        return (result, ctx.Strategy);
    }

    /// <summary>分配上下文：按仓库缓存已解析策略，避免同仓订单重复解析</summary>
    private sealed class AllocationContext
    {
        public AllocationContext(string? strategyCode) => StrategyCode = strategyCode;
        public string? StrategyCode { get; }
        public WmsStrategy? Strategy { get; set; }
        public long StrategyWarehouseId { get; set; }
    }

    /// <summary>② 解析策略（按仓库缓存）并排序候选，传入需求量供整托优先择优</summary>
    private async Task<List<WmsContainerContent>> ResolveAndSortSourcesAsync(
        List<WmsContainerContent> rows, decimal need, long warehouseId, AllocationContext ctx)
    {
        if (ctx.Strategy == null || ctx.StrategyWarehouseId != warehouseId)
        {
            // 编码精确匹配优先；编码为空/未命中回退该仓库优先级最高的出库策略
            ctx.Strategy = await _dispatcher.ResolveAsync(warehouseId, WmsStrategyTypeEnum.Outbound, ctx.StrategyCode);
            ctx.StrategyWarehouseId = warehouseId;
        }
        return _dispatcher.SortPickSources(rows, ctx.Strategy, need);
    }

    /// <summary>③ 逐行切分分配：可用量=实物-锁量-本波次预占，累加预占并生成拣货明细（不足不拦截）</summary>
    private static void AllocateOneDetail(List<WmsPickTaskDetail> result, WmsOutboundOrder order,
        WmsOutboundOrderDetail od, List<WmsContainerContent> rows, decimal need, Dictionary<long, decimal> reserved)
    {
        foreach (var row in rows)
        {
            if (need <= 0) break;
            reserved.TryGetValue(row.Id, out var used);
            var available = row.Quantity - row.LockedQuantity - used;
            var take = Math.Min(need, available);
            if (take <= 0) continue;
            reserved[row.Id] = used + take;
            result.Add(BuildPickDetail(order, od, row, take));
            need -= take;
        }
        // 剩余需求不在此拦截：不足留给后续补货/拣货，推荐与下发共用本方法保证一致
    }

    /// <summary>拣货明细投影（策略分配路径）：由订单/明细/装载行/数量组装</summary>
    private static WmsPickTaskDetail BuildPickDetail(WmsOutboundOrder order, WmsOutboundOrderDetail od,
        WmsContainerContent row, decimal qty) => new()
    {
        OutboundOrderId = order.Id,
        OrderDetailId = od.Id,
        OutboundOrderNo = order.OrderNo,
        SkuId = od.SkuId,
        BatchNo = row.Batch?.BatchNo ?? "",
        ContainerCode = row.Container?.Code ?? "",
        LocationId = row.LocationId ?? 0,
        LocationCode = row.Location?.Code ?? "",
        ExpectQty = qty
    };

    /// <summary>明细剩余需求 = 应拣量 - 已拣量</summary>
    private static decimal RemainingNeed(WmsOutboundOrderDetail d) => d.ExpectQty - d.PickedQty;

    /// <summary>
    /// 【提交拣货 · 逐行回写】按物料行录入实拣增量：只更新拣货明细，不动库存账
    /// （托盘/装载由出库设备任务在硬件完成时扣，见 WmsTaskService.DeductStockOnPickDeviceAsync；
    ///   整体库存已在订单审核通过时扣）。
    /// 乐观锁：WHERE 实拣数 = 本次读到的旧值，并发提交后到者受影响 0 行 → 抛错由外层事务回滚。
    /// </summary>
    /// <returns>订单明细Id → 本次新增实拣量（供回写订单已拣数量）</returns>
    private async Task<Dictionary<long, decimal>> WritePickActualsAsync(
        List<WmsPickTaskDetail> details, Dictionary<long, PickDetailInput> inputMap)
    {
        var deltaMap = new Dictionary<long, decimal>();
        foreach (var detail in details)
        {
            if (!inputMap.TryGetValue(detail.Id, out var item)) continue;
            if (item.ActualQty < 0) throw Oops.Oh("实拣数量不能为负数");
            if (item.ActualQty > detail.ExpectQty) throw Oops.Oh($"实拣数量不能大于应拣数量 {detail.ExpectQty}");

            var delta = item.ActualQty - detail.ActualQty;
            if (delta < 0) throw Oops.Oh($"物料 {detail.LocationCode} 的实拣数量不能小于已提交数量 {detail.ActualQty}");
            if (delta == 0) continue;

            // 逐行拣满即把该明细置「已完成」，未拣满保持「待拣货」：明细状态可逐条追溯
            var rowStatus = item.ActualQty >= detail.ExpectQty
                ? WmsPickDetailStatusEnum.Finished
                : WmsPickDetailStatusEnum.Waiting;

            // 条件更新：并发提交同一条明细时，后到者按旧值匹配不到 → 回滚
            var affected = await _taskDetailRep.AsUpdateable()
                .SetColumns(d => new WmsPickTaskDetail { ActualQty = d.ActualQty + delta, Status = rowStatus })
                .Where(d => d.Id == detail.Id && d.ActualQty == detail.ActualQty)
                .ExecuteCommandAsync();
            if (affected == 0) throw Oops.Oh($"明细 {detail.LocationCode} 已被其他拣货提交修改，请刷新重试");

            // 内存对象同步为本次提交后的实拣数与状态：结案判断「全部明细是否完成」必须用最新值，
            // 否则首次一次性拣满提交时仍读到旧的 0，会一直停在「拣货中」，要再点一次提交才能结案
            detail.ActualQty = item.ActualQty;
            detail.Status = rowStatus;

            deltaMap[detail.OrderDetailId] = deltaMap.GetValueOrDefault(detail.OrderDetailId) + delta;
        }
        return deltaMap;
    }

    /// <summary>本次新增的实拣数量原子累加到出库订单明细（SQL 级 +=，不依赖读到的旧值）</summary>
    private async Task RollUpOrderPickedQtyAsync(Dictionary<long, decimal> deltaMap)
    {
        foreach (var (orderDetailId, qty) in deltaMap)
        {
            var affected = await _orderDetailRep.AsUpdateable()
                .SetColumns(d => new WmsOutboundOrderDetail { PickedQty = d.PickedQty + qty })
                .Where(d => d.Id == orderDetailId)
                .ExecuteCommandAsync();
            if (affected == 0) throw Oops.Oh("订单明细已被并发修改，请刷新重试");
        }
    }

    /// <summary>
    /// 【拣货结案】只收口拣货任务与波次状态；**复核包装单不再自动创建**，
    /// 由人工在拣货任务页点「确认生成复核包装」时按「一任务一单」创建（见 ConfirmPick）。
    /// 【短拣】未拣满但现场显式结束标「短拣完成」，缺口写进异常说明供复核追溯。
    /// 【责任拆分】任务收口、波次收口各自独立方法，主方法只做编排。
    /// </summary>
    private async Task ClosePickTaskAsync(WmsPickTask task, List<WmsPickTaskDetail> details)
    {
        await CloseTaskStatusAsync(task, details);
        await CloseWaveStatusAsync(task.WaveId);
    }

    /// <summary>收口拣货任务：全部明细完成=已完成，有缺口=短拣完成；并同步任务中心镜像行</summary>
    private async Task CloseTaskStatusAsync(WmsPickTask task, List<WmsPickTaskDetail> details)
    {
        var shortage = details.Where(d => d.ActualQty < d.ExpectQty).ToList();
        task.Status = shortage.Count == 0 ? WmsPickStatusEnum.Finished : WmsPickStatusEnum.ShortPick;
        task.FinishTime = DateTime.Now;
        task.AbnormalReason = shortage.Count == 0
            ? ""
            : "短拣：" + string.Join("；", shortage.Select(d =>
                $"{d.OutboundOrderNo} 应拣 {d.ExpectQty} 实拣 {d.ActualQty}（缺 {d.ExpectQty - d.ActualQty}）"));
        await _taskRep.UpdateAsync(task);
        await _taskCenter.SyncPickTaskAsync(task);
    }

    /// <summary>
    /// 波次下全部拣货任务都结案后才收口波次：一订单一任务，第一张结案就关波次会让其余任务无法继续提交拣货。
    /// 快捷出库无波次（WaveId=0）直接跳过；并发作废时受影响 0 行 → 整体回滚。
    /// </summary>
    private async Task CloseWaveStatusAsync(long waveId)
    {
        if (waveId <= 0) return;
        var pending = await _taskRep.IsAnyAsync(t => t.WaveId == waveId
            && t.Status != WmsPickStatusEnum.Finished
            && t.Status != WmsPickStatusEnum.ShortPick
            && t.Status != WmsPickStatusEnum.Voided);
        if (pending) return;

        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsWave { Status = WmsWaveStatusEnum.Finished, FinishTime = DateTime.Now })
            .Where(u => u.Id == waveId
                && (u.Status == WmsWaveStatusEnum.Waiting || u.Status == WmsWaveStatusEnum.Picking))
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("波次状态已变化（可能已被作废），请刷新后重试");
    }

    #endregion 内部实现
}
