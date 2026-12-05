namespace Wms.Application;

/// <summary>
/// 工作台服务（原型：工作台首页）
///
/// 【设计说明】
///   工作台是给仓库主管看的「今日概览」：待办任务数量 + 今日出入库量 + 库存概况。
///   为了首页一次加载完成，这里把多个统计合并成一个接口返回，避免前端并发发十几个请求。
/// 【代码结构】
///   公开方法只负责编排；概览、图表、列表各自的查询与组装放到私有方法，
///   同一数据只在一个地方定义过滤口径，避免统计卡与列表各算一套。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsWorkbenchService : IDynamicApiController, ITransient
{
    // 列表接口的默认/最大返回条数：防止前端传超大 Size 一次拉取海量数据
    private const int DefaultListSize = 8;
    private const int MaxRecentSize = 100;
    private const int MaxTodoSize = 50;

    private readonly SqlSugarRepository<WmsInboundReserve> _inReserveRep;
    private readonly SqlSugarRepository<WmsInboundOrder> _inOrderRep;
    private readonly SqlSugarRepository<WmsQcOrder> _qcRep;
    private readonly SqlSugarRepository<WmsPutawayTask> _putawayRep;
    private readonly SqlSugarRepository<WmsOutboundReserve> _outReserveRep;
    private readonly SqlSugarRepository<WmsOutboundOrder> _outOrderRep;
    private readonly SqlSugarRepository<WmsWave> _waveRep;
    private readonly SqlSugarRepository<WmsRecheckOrder> _recheckRep;
    private readonly SqlSugarRepository<WmsCheckOrder> _checkRep;
    private readonly SqlSugarRepository<WmsInventory> _invRep;
    private readonly SqlSugarRepository<WmsInventoryHistory> _hisRep;
    private readonly SqlSugarRepository<WmsTask> _taskRep;
    // 托盘装载明细：库存概况的「有货库位数」从它统计（库存行已不带库位维度）
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    // 库位：库位利用率的「总库位数」从它统计
    private readonly SqlSugarRepository<WmsLocation> _locationRep;

    public WmsWorkbenchService(
        SqlSugarRepository<WmsInboundReserve> inReserveRep,
        SqlSugarRepository<WmsInboundOrder> inOrderRep,
        SqlSugarRepository<WmsQcOrder> qcRep,
        SqlSugarRepository<WmsPutawayTask> putawayRep,
        SqlSugarRepository<WmsOutboundReserve> outReserveRep,
        SqlSugarRepository<WmsOutboundOrder> outOrderRep,
        SqlSugarRepository<WmsWave> waveRep,
        SqlSugarRepository<WmsRecheckOrder> recheckRep,
        SqlSugarRepository<WmsCheckOrder> checkRep,
        SqlSugarRepository<WmsInventory> invRep,
        SqlSugarRepository<WmsInventoryHistory> hisRep,
        SqlSugarRepository<WmsTask> taskRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        SqlSugarRepository<WmsLocation> locationRep)
    {
        _inReserveRep = inReserveRep;
        _inOrderRep = inOrderRep;
        _qcRep = qcRep;
        _putawayRep = putawayRep;
        _outReserveRep = outReserveRep;
        _outOrderRep = outOrderRep;
        _waveRep = waveRep;
        _recheckRep = recheckRep;
        _checkRep = checkRep;
        _invRep = invRep;
        _hisRep = hisRep;
        _taskRep = taskRep;
        _contentRep = contentRep;
        _locationRep = locationRep;
    }

    #region 概览

    /// <summary>
    /// 工作台概览：待办任务 + 今日出入库 + 库存概况，一次返回
    /// </summary>
    [DisplayName("工作台概览")]
    public async Task<WmsWorkbenchVo> GetOverview([FromQuery] long warehouseId)
    {
        //  待办任务：各业务表单据计数 + 统一任务中心三聚合
        var todo = await BuildTodoAsync(warehouseId);
        // 今日出入库：从库存流水按方向汇总。移库是一出一入、冻结/解冻只是占用变化，均不计入。
        var today = await BuildTodayStatAsync(warehouseId, DateTime.Today);
        // 库存概况：从库存表统计在库物料种类数、有货库位数、库位总数、库存总数、冻结数量、可用数量
        var stock = await BuildStockStatAsync(warehouseId);

        return new WmsWorkbenchVo { Todo = todo, Today = today, Stock = stock };
    }

    /// <summary>
    /// 待办任务：各业务表单据计数 + 统一任务中心三聚合
    /// </summary>
    private async Task<WmsWorkbenchTodo> BuildTodoAsync(long warehouseId)
    {
        // 统一任务中心：一次取状态列后内存分组，避免按状态多次 Count
        var taskStatusCounts = await CountTaskStatusesAsync(warehouseId);

        // 单据表各自独立 Count（跨表无法合并，按 SqlSugar 同一请求串行查询）
        return new WmsWorkbenchTodo
        {
            InboundReserve = await CountInboundReserveAsync(warehouseId),
            InboundOrder = await CountInboundOrderAsync(warehouseId),
            QcOrder = await CountQcOrderAsync(warehouseId),
            PutawayTask = await CountPutawayTaskAsync(warehouseId),
            OutboundReserve = await CountOutboundReserveAsync(warehouseId),
            OutboundOrder = await CountOutboundOrderAsync(warehouseId),
            Wave = await CountWaveAsync(warehouseId),
            RecheckOrder = await CountRecheckOrderAsync(warehouseId),
            CheckOrder = await CountCheckOrderAsync(warehouseId),

            // 待处理 = 待定/待处理/重新执行；执行中 = 执行中/设备已完成；失败待处理 = 设备失败/操作失败
            TaskWaiting = CountTaskStatus(taskStatusCounts, WmsTaskStatusEnum.Undefined, WmsTaskStatusEnum.Waiting, WmsTaskStatusEnum.Retry),
            TaskRunning = CountTaskStatus(taskStatusCounts, WmsTaskStatusEnum.Running, WmsTaskStatusEnum.DeviceDone),
            TaskFailed = CountTaskStatus(taskStatusCounts, WmsTaskStatusEnum.DeviceFailed, WmsTaskStatusEnum.Failed)
        };
    }

    /// <summary>统一任务中心：一次取状态列后内存分组，避免按状态多次 Count</summary>
    private async Task<Dictionary<WmsTaskStatusEnum, int>> CountTaskStatusesAsync(long warehouseId)
    {
        var statuses = await _taskRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Select(u => u.Status)
            .ToListAsync();

        return statuses.GroupBy(s => s).ToDictionary(g => g.Key, g => g.Count());
    }

    /// <summary>按状态集合累加统一任务数</summary>
    private static int CountTaskStatus(IReadOnlyDictionary<WmsTaskStatusEnum, int> counts, params WmsTaskStatusEnum[] statuses)
        => statuses.Sum(s => counts.GetValueOrDefault(s));

    /// <summary>待审核入库预约数</summary>
    private async Task<int> CountInboundReserveAsync(long warehouseId)
        => await _inReserveRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsInboundReserveStatusEnum.Pending)
            .CountAsync();

    /// <summary>待收货 / 收货中入库单数</summary>
    private async Task<int> CountInboundOrderAsync(long warehouseId)
        => await _inOrderRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsInboundOrderStatusEnum.WaitingReceive
                || u.Status == WmsInboundOrderStatusEnum.Receiving)
            .CountAsync();

    /// <summary>待质检 / 质检中质检单数</summary>
    private async Task<int> CountQcOrderAsync(long warehouseId)
        => await _qcRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsQcStatusEnum.Waiting
                || u.Status == WmsQcStatusEnum.Inspecting)
            .CountAsync();

    /// <summary>待下发 / 上架中上架任务数</summary>
    private async Task<int> CountPutawayTaskAsync(long warehouseId)
        => await _putawayRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsPutawayStatusEnum.Waiting
                || u.Status == WmsPutawayStatusEnum.Doing)
            .CountAsync();

    /// <summary>待审核出库预约数</summary>
    private async Task<int> CountOutboundReserveAsync(long warehouseId)
        => await _outReserveRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsOutboundReserveStatusEnum.Pending)
            .CountAsync();

    /// <summary>待审核 / 已审核待处理出库订单数</summary>
    private async Task<int> CountOutboundOrderAsync(long warehouseId)
        => await _outOrderRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsOutboundOrderStatusEnum.Pending
                || u.Status == WmsOutboundOrderStatusEnum.Approved)
            .CountAsync();

    /// <summary>待拣货 / 拣货中波次数</summary>
    private async Task<int> CountWaveAsync(long warehouseId)
        => await _waveRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsWaveStatusEnum.Waiting
                || u.Status == WmsWaveStatusEnum.Picking)
            .CountAsync();

    /// <summary>待复核 / 复核中复核单数</summary>
    private async Task<int> CountRecheckOrderAsync(long warehouseId)
        => await _recheckRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsRecheckStatusEnum.Waiting
                || u.Status == WmsRecheckStatusEnum.Doing)
            .CountAsync();

    /// <summary>待盘点 / 盘点中 / 待差异处理盘点单数</summary>
    private async Task<int> CountCheckOrderAsync(long warehouseId)
        => await _checkRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsCheckStatusEnum.Waiting
                || u.Status == WmsCheckStatusEnum.Counting
                || u.Status == WmsCheckStatusEnum.Diff)
            .CountAsync();

    /// <summary>
    /// 今日出入库：从库存流水按方向汇总。移库是一出一入、冻结/解冻只是占用变化，均不计入。
    /// </summary>
    private async Task<WmsTodayStat> BuildTodayStatAsync(long warehouseId, DateTime today)
    {
        var rows = await LoadTodayHistoryRowsAsync(warehouseId, today);
        return BuildTodayStat(rows);
    }

    /// <summary>
    /// 取今日有效出入库流水：只保留方向与数量两列，并排除移库/冻结/解冻
    /// </summary>
    private async Task<List<(WmsDirectionEnum Direction, decimal ChangeQty)>> LoadTodayHistoryRowsAsync(
        long warehouseId, DateTime today)
    {
        var rows = await _hisRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.CreateTime >= today)
            .Where(u => u.OperType != WmsStockOperTypeEnum.Move
                && u.OperType != WmsStockOperTypeEnum.Freeze
                && u.OperType != WmsStockOperTypeEnum.Unfreeze)
            .Select(u => new { u.Direction, u.ChangeQty })
            .ToListAsync();

        return rows.Select(row => (row.Direction, row.ChangeQty)).ToList();
    }

    /// <summary>
    /// 组装今日出入库：按方向统计行数与数量，出库数量取绝对值展示
    /// </summary>
    private static WmsTodayStat BuildTodayStat(List<(WmsDirectionEnum Direction, decimal ChangeQty)> rows)
    {
        var inRows = rows.Where(row => row.Direction == WmsDirectionEnum.In).ToList();
        var outRows = rows.Where(row => row.Direction == WmsDirectionEnum.Out).ToList();

        return new WmsTodayStat
        {
            InCount = inRows.Count,
            InQty = inRows.Sum(row => row.ChangeQty),
            OutCount = outRows.Count,
            OutQty = Math.Abs(outRows.Sum(row => row.ChangeQty))
        };
    }

    /// <summary>
    /// 库存概况：在库物料种类、有货库位数、总库位数、库存总数、冻结数量
    /// </summary>
    private async Task<WmsStockStat> BuildStockStatAsync(long warehouseId)
    {
        return new WmsStockStat
        {
            SkuCount = await CountInventorySkuAsync(warehouseId),
            LocationCount = await CountOccupiedLocationsAsync(warehouseId),
            LocationTotal = await CountLocationsAsync(warehouseId),
            TotalQty = await SumInventoryQtyAsync(warehouseId),
            LockedQty = await SumInventoryLockedQtyAsync(warehouseId),
            FrozenQty = await SumInventoryFrozenQtyAsync(warehouseId)
        };
    }

    /// <summary>
    /// 库存查询入口：库存行已无库位维度，统一按「仓库 + 物料 + 批次」过滤
    /// </summary>
    private ISugarQueryable<WmsInventory> InventoryQuery(long warehouseId)
        => _invRep.AsQueryable().WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId);

    /// <summary>在库物料种类数（按物料去重）</summary>
    private async Task<int> CountInventorySkuAsync(long warehouseId)
        => await InventoryQuery(warehouseId).Select(u => u.SkuId).Distinct().CountAsync();

    /// <summary>库存总数（实物 = SUM(Qty)，Qty 已是实物口径）</summary>
    private async Task<decimal> SumInventoryQtyAsync(long warehouseId)
        => await InventoryQuery(warehouseId).SumAsync(u => u.Qty);

    /// <summary>锁定/在途库存总数</summary>
    private async Task<decimal> SumInventoryLockedQtyAsync(long warehouseId)
        => await InventoryQuery(warehouseId).SumAsync(u => u.LockedQty);

    /// <summary>冻结库存总数</summary>
    private async Task<decimal> SumInventoryFrozenQtyAsync(long warehouseId)
        => await InventoryQuery(warehouseId).SumAsync(u => u.FrozenQty);

    /// <summary>总库位数（按仓库过滤）</summary>
    private async Task<int> CountLocationsAsync(long warehouseId)
        => await _locationRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .CountAsync();

    /// <summary>
    /// 有货库位数：按托盘装载明细去重统计。
    /// 装载明细没有仓库列，必须按库位归属联查过滤，否则切换仓库后仍会统计到其它仓库。
    /// </summary>
    private async Task<int> CountOccupiedLocationsAsync(long warehouseId)
    {
        return await _contentRep.AsQueryable()
            .LeftJoin<WmsLocation>((content, location) => content.LocationId == location.Id)
            .WhereIF(warehouseId > 0, (content, location) => location.WarehouseId == warehouseId)
            .Where((content, location) => content.LocationId != null && location.Id != 0
                && content.Quantity > 0
                && content.Status != WmsContainerContentStatusEnum.Cleared)
            .Select(content => content.LocationId)
            .Distinct()
            .CountAsync();
    }

    #endregion

    #region 图表

    /// <summary>
    /// 工作台图表：月度每日出入库、库存状态占比、月度上架/拣货任务、月度作业类型频次，一次返回。
    /// 与 GetOverview 同一套「按仓库过滤 + 移库/冻结/解冻不计入出入库」口径。
    /// </summary>
    [DisplayName("工作台图表")]
    public async Task<WmsWorkbenchChartsVo> GetCharts([FromQuery] long warehouseId)
    {
        // 本月开始时间：按月计算，避免跨月统计
        var now = DateTime.Now;
        var monthStart = new DateTime(now.Year, now.Month, 1);
        var daysInMonth = DateTime.DaysInMonth(now.Year, now.Month);

        // 查询与组装分开：加载器只负责取精简列，Builder 只负责内存聚合
        var historyRows = await LoadMonthlyHistoryRowsAsync(warehouseId, monthStart);
        // 加载本月任务精简行：只取任务类型与创建时间，供每日上架/拣货与作业频次聚合
        var taskRows = await LoadMonthlyTaskRowsAsync(warehouseId, monthStart);
        // 库存状态占比：从库存表统计在库物料种类数、有货库位数、库位总数、库存总数、冻结数量、可用数量
        var stockPie = await BuildStockPieAsync(warehouseId);

        return new WmsWorkbenchChartsVo
        {
            DailyInOut = BuildDailyInOut(historyRows, daysInMonth),
            StockPie = stockPie,
            TaskDaily = BuildTaskDaily(taskRows, daysInMonth),
            TaskTypes = BuildTaskTypes(taskRows)
        };
    }

    /// <summary>
    /// 加载本月库存流水精简行：只取方向与创建时间，供每日出入库聚合
    /// </summary>
    private async Task<List<(WmsDirectionEnum Direction, DateTime CreateTime)>> LoadMonthlyHistoryRowsAsync(
        long warehouseId, DateTime monthStart)
    {
        var rows = await _hisRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.CreateTime >= monthStart)
            .Where(u => u.OperType != WmsStockOperTypeEnum.Move
                && u.OperType != WmsStockOperTypeEnum.Freeze
                && u.OperType != WmsStockOperTypeEnum.Unfreeze)
            .Select(u => new { u.Direction, u.CreateTime })
            .ToListAsync();

        return rows.Select(row => (row.Direction, row.CreateTime)).ToList();
    }

    /// <summary>
    /// 组装每日出入库：按「日 + 方向」分组，补齐整月日期；SqlSugar 对 DateTime.Day 的 SQL 端分组支持不稳，故放内存
    /// </summary>
    private static List<WmsDayCount> BuildDailyInOut(
        List<(WmsDirectionEnum Direction, DateTime CreateTime)> rows, int daysInMonth)
    {
        var rowsByDay = rows.ToLookup(row => (Day: row.CreateTime.Day, row.Direction));

        return Enumerable.Range(1, daysInMonth)
            .Select(day => new WmsDayCount
            {
                Day = $"{day}日",
                InCount = rowsByDay[(day, WmsDirectionEnum.In)].Count(),
                OutCount = rowsByDay[(day, WmsDirectionEnum.Out)].Count()
            })
            .ToList();
    }

    /// <summary>
    /// 库存状态占比：正常 = 实物总数 - 锁定 - 冻结；锁定取 LockedQty，不良暂无独立账面字段，占位 0
    /// </summary>
    private async Task<WmsStockPie> BuildStockPieAsync(long warehouseId)
    {
        // 直接复用库存查询口径，避免图表与概览各写一套仓库过滤
        var totalQty = await SumInventoryQtyAsync(warehouseId);
        var lockedQty = await SumInventoryLockedQtyAsync(warehouseId);
        var frozenQty = await SumInventoryFrozenQtyAsync(warehouseId);

        return new WmsStockPie
        {
            Normal = totalQty - lockedQty - frozenQty,
            Frozen = frozenQty,
            Locked = lockedQty,
            Defective = 0
        };
    }

    /// <summary>
    /// 加载本月任务精简行：只取任务类型与创建时间，供每日上架/拣货与作业频次聚合
    /// </summary>
    private async Task<List<(WmsTaskOrderTypeEnum? OrderType, DateTime CreateTime)>> LoadMonthlyTaskRowsAsync(
        long warehouseId, DateTime monthStart)
    {
        var rows = await _taskRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.CreateTime >= monthStart)
            .Select(u => new { u.OrderType, u.CreateTime })
            .ToListAsync();

        return rows.Select(row => (row.OrderType, row.CreateTime)).ToList();
    }

    /// <summary>
    /// 组装每日上架/拣货任务：按「日 + 任务类型」分组，补齐整月日期
    /// </summary>
    private static List<WmsTaskDayCount> BuildTaskDaily(
        List<(WmsTaskOrderTypeEnum? OrderType, DateTime CreateTime)> rows, int daysInMonth)
    {
        var rowsByDay = rows.ToLookup(row => (Day: row.CreateTime.Day, row.OrderType));

        return Enumerable.Range(1, daysInMonth)
            .Select(day => new WmsTaskDayCount
            {
                Day = $"{day}日",
                Putaway = rowsByDay[(day, WmsTaskOrderTypeEnum.InboundTask)].Count(),
                Pick = rowsByDay[(day, WmsTaskOrderTypeEnum.OutboundTask)].Count()
            })
            .ToList();
    }

    /// <summary>
    /// 组装本月作业类型频次：按任务类型分组计数
    /// </summary>
    private static WmsTaskTypeCount BuildTaskTypes(
        List<(WmsTaskOrderTypeEnum? OrderType, DateTime CreateTime)> rows)
    {
        var rowsByType = rows.ToLookup(row => row.OrderType);

        return new WmsTaskTypeCount
        {
            Inbound = rowsByType[WmsTaskOrderTypeEnum.InboundTask].Count(),
            Outbound = rowsByType[WmsTaskOrderTypeEnum.OutboundTask].Count(),
            Move = rowsByType[WmsTaskOrderTypeEnum.MoveTask].Count(),
            Check = rowsByType[WmsTaskOrderTypeEnum.Check].Count()
        };
    }

    #endregion

    #region 最近单据 / 待办单据

    /// <summary>
    /// 最近单据：按创建时间倒序取指定类型的前 N 条
    /// </summary>
    [DisplayName("最近单据")]
    public async Task<List<WmsRecentOrder>> GetRecent([FromQuery] WmsRecentInput input)
    {
       // 列表条数兜底：不传或传 0 用默认值，超过上限按上限截断
        var take = ClampListSize(input.Size, MaxRecentSize);
        var warehouseId = input.WarehouseId ?? 0;

        return input.Type switch
        {
            //最近入库单：按创建时间倒序取前 N 条
            "inbound" => await LoadRecentInboundAsync(warehouseId, take),
            // 最近出库订单：按创建时间倒序取前 N 条
            "outbound" => await LoadRecentOutboundAsync(warehouseId, take),
            // 最近库存流水：标题带操作类型与变化数量，状态取出入库方向
            "history" => await LoadRecentHistoryAsync(warehouseId, take),
            _ => throw Oops.Oh("type 只支持 inbound / outbound / history")
        };
    }

    /// <summary>最近入库单：按创建时间倒序取前 N 条</summary>
    private async Task<List<WmsRecentOrder>> LoadRecentInboundAsync(long warehouseId, int take)
    {
        var orders = await _inOrderRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .Take(take)
            .ToListAsync();

        return orders.Select(u => BuildRecentOrder(u.OrderNo, u.MerchantName, u.Status, u.CreateTime)).ToList();
    }

    /// <summary>最近出库订单：按创建时间倒序取前 N 条</summary>
    private async Task<List<WmsRecentOrder>> LoadRecentOutboundAsync(long warehouseId, int take)
    {
        var orders = await _outOrderRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .Take(take)
            .ToListAsync();

        return orders.Select(u => BuildRecentOrder(u.OrderNo, u.MerchantName, u.Status, u.CreateTime)).ToList();
    }

    /// <summary>最近库存流水：标题带操作类型与变化数量，状态取出入库方向</summary>
    private async Task<List<WmsRecentOrder>> LoadRecentHistoryAsync(long warehouseId, int take)
    {
        var rows = await _hisRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .Take(take)
            .ToListAsync();

        return rows.Select(u => BuildRecentOrder(
            u.BizNo, $"{u.OperType.GetDescription()} {u.ChangeQty}", u.Direction, u.CreateTime)).ToList();
    }

    /// <summary>统一构造最近单据行：单号 / 摘要 / 状态值 / 状态文本 / 时间</summary>
    private static WmsRecentOrder BuildRecentOrder(string orderNo, string title, Enum status, DateTime time)
        => new()
        {
            OrderNo = orderNo,
            Title = title ?? string.Empty,
            Status = Convert.ToInt32(status).ToString(),
            StatusName = status.GetDescription(),
            Time = time
        };

    /// <summary>
    /// 工作台「待处理业务单据」列表：与 GetOverview 待办计数的四类单据保持同一过滤口径，
    /// 各取最近 N 条后合并排序，避免首页列表与卡片数字来自不同数据源。
    /// </summary>
    [DisplayName("工作台待办单据")]
    public async Task<List<WmsWorkbenchTodoRow>> GetTodo([FromQuery] WmsTodoInput input)
    {
        var take = ClampListSize(input.Size, MaxTodoSize);
        var rows = await LoadTodoRowsAsync(input.WarehouseId, take);
        return MergeTodoRows(rows, take);
    }

    /// <summary>
    /// 加载四类待办单据：SqlSugar 同一请求内共享连接上下文，逐表串行查询（不能并行）
    /// </summary>
    private async Task<List<WmsWorkbenchTodoRow>> LoadTodoRowsAsync(long warehouseId, int take)
    {
        var rows = new List<WmsWorkbenchTodoRow>();
        // 待审核入库预约
        rows.AddRange(await LoadInboundReserveTodoAsync(warehouseId, take));
        // 待审核出库预约
        rows.AddRange(await LoadOutboundReserveTodoAsync(warehouseId, take));
        // 待质检 / 质检中
        rows.AddRange(await LoadQcTodoAsync(warehouseId, take));
        // 待出库订单
        rows.AddRange(await LoadOutboundOrderTodoAsync(warehouseId, take));
        return rows;
    }

    /// <summary>合并待办列表：按创建时间倒序，只保留前 N 条</summary>
    private static List<WmsWorkbenchTodoRow> MergeTodoRows(List<WmsWorkbenchTodoRow> rows, int take)
        => rows.OrderByDescending(u => u.Time).Take(take).ToList();

    /// <summary>待审核入库预约</summary>
    private async Task<List<WmsWorkbenchTodoRow>> LoadInboundReserveTodoAsync(long warehouseId, int take)
    {
        var orders = await _inReserveRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsInboundReserveStatusEnum.Pending)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .Take(take)
            .ToListAsync();

        return orders.Select(u => BuildTodoRow(
            "inboundReserve", u.OrderNo, $"入库预约 · {u.MerchantName}", u.Status, u.CreateTime)).ToList();
    }

    /// <summary>待审核出库预约</summary>
    private async Task<List<WmsWorkbenchTodoRow>> LoadOutboundReserveTodoAsync(long warehouseId, int take)
    {
        var orders = await _outReserveRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsOutboundReserveStatusEnum.Pending)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .Take(take)
            .ToListAsync();

        return orders.Select(u => BuildTodoRow(
            "outboundReserve", u.OrderNo, $"出库预约 · {u.MerchantName}", u.Status, u.CreateTime)).ToList();
    }

    /// <summary>待质检 / 质检中</summary>
    private async Task<List<WmsWorkbenchTodoRow>> LoadQcTodoAsync(long warehouseId, int take)
    {
        var orders = await _qcRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsQcStatusEnum.Waiting || u.Status == WmsQcStatusEnum.Inspecting)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .Take(take)
            .ToListAsync();

        return orders.Select(u => BuildTodoRow(
            "qcOrder",
            u.OrderNo,
            string.IsNullOrEmpty(u.InboundOrderNo) ? "质检单" : $"质检单 · 入库单 {u.InboundOrderNo}",
            u.Status,
            u.CreateTime)).ToList();
    }

    /// <summary>待审核 / 已审核待处理出库订单</summary>
    private async Task<List<WmsWorkbenchTodoRow>> LoadOutboundOrderTodoAsync(long warehouseId, int take)
    {
        var orders = await _outOrderRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .Where(u => u.Status == WmsOutboundOrderStatusEnum.Pending
                || u.Status == WmsOutboundOrderStatusEnum.Approved)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .Take(take)
            .ToListAsync();

        return orders.Select(u => BuildTodoRow(
            "outboundOrder", u.OrderNo, $"出库订单 · {u.MerchantName}", u.Status, u.CreateTime)).ToList();
    }

    /// <summary>统一构造待办单据行：类型 / 单号 / 摘要 / 状态文本 / 时间</summary>
    private static WmsWorkbenchTodoRow BuildTodoRow(
        string type, string orderNo, string title, Enum status, DateTime time)
        => new()
        {
            Type = type,
            OrderNo = orderNo,
            Title = title,
            StatusName = status.GetDescription(),
            Time = time
        };

    /// <summary>列表条数兜底：不传或传 0 用默认值，超过上限按上限截断</summary>
    private static int ClampListSize(int size, int maxSize)
        => size <= 0 ? DefaultListSize : Math.Min(size, maxSize);

    #endregion
}
