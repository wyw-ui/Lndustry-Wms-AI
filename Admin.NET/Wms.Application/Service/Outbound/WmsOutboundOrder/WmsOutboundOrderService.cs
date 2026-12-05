namespace Wms.Application;

/// <summary>
/// 出库订单服务（原型：出库管理 → 出库订单）
///
/// 【单据流转】（一订单一拣货任务一复核包装单；已审核单可加入波次一起建任务，也可自己单独建任务）
///   待审核 ──审核(扣整体库存 + 创建待出库拣货任务)──▶ 已审核 ──加入波次──▶ 已加波次 ──波次「出库任务」──┐
///          └──────────────自己「出库任务」(订单直发、不建波次)────────────────┘
///          ──▶ 出库任务已创建（同规格合并后批量建设备任务）──全部完成、拣货任务转待拣货──▶ 拣货中
///          └──逐行拣货完成──人工确认生成复核包装──▶ 待复核 ──确认出库──▶ 已出库
///   任一未出库环节可「作废」（出库任务执行中/已完成的除外，托盘库存已扣不可作废）。
///
/// 【库存扣减时机】整体库存（wms_inventory）在「审核通过」时按明细 OutAsync 扣减（预留）；
///   出库设备任务执行完成只扣托盘装载/托盘（实物），不再动整体库存（两账执行完成时自然对冲）；
///   订单作废按明细 InAsync 回补未出余量；波次作废不回补（预留随已审核订单保留）。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsOutboundOrderService : WmsCrudService<WmsOutboundOrder, WmsOutboundOrderPageInput, WmsOutboundOrderPageVo>
{
    private readonly SqlSugarRepository<WmsOutboundOrderDetail> _detailRep;
    private readonly SqlSugarRepository<WmsRecheckOrder> _recheckRep;
    private readonly SqlSugarRepository<WmsPickTask> _pickTaskRep;
    private readonly SqlSugarRepository<WmsPickTaskDetail> _pickDetailRep;
    private readonly WmsEncodingRuleService _encodingRuleService;
    // 出库可用量预检：新增/编辑/审核时校验「出库数量 ≤ 库存可用量」（与出库预约共用同一预检）
    private readonly WmsStockService _stock;
    // 出库任务在途护栏：订单作废前确认波次出库任务未执行/未完成（托盘库存已扣的订单不允许作废）
    private readonly WmsTaskService _taskCenter;
    // 单订单波次联动作废：订单作废时复用波次作废动作（终止待执行出库任务、订单退已审核），防状态脱钩
    private readonly WmsWaveService _waveService;
    // 自动成波：审核通过后按配置把已审核订单自动加入波次
    private readonly WmsWaveAutoService _waveAutoService;

    /// <summary>库位看板快捷出库单的商户名标识：单据创建即「出库任务已创建」，未经审核（扣账挂在出库任务发起时）</summary>
    private const string BoardQuickMerchantName = "库位看板快捷出库";

    public WmsOutboundOrderService(SqlSugarRepository<WmsOutboundOrder> rep,
        SqlSugarRepository<WmsOutboundOrderDetail> detailRep,
        SqlSugarRepository<WmsRecheckOrder> recheckRep,
        SqlSugarRepository<WmsPickTask> pickTaskRep,
        SqlSugarRepository<WmsPickTaskDetail> pickDetailRep,
        WmsEncodingRuleService encodingRuleService,
        WmsStockService stock,
        WmsTaskService taskCenter,
        WmsWaveService waveService,
        WmsWaveAutoService waveAutoService) : base(rep)
    {
        _detailRep = detailRep;
        _recheckRep = recheckRep;
        _pickTaskRep = pickTaskRep;
        _pickDetailRep = pickDetailRep;
        _encodingRuleService = encodingRuleService;
        _stock = stock;
        _taskCenter = taskCenter;
        _waveService = waveService;
        _waveAutoService = waveAutoService;
    }

    /// <summary>查询条件：单号 / 出库类型 / 状态 / 仓库 / 波次</summary>
    protected override ISugarQueryable<WmsOutboundOrder> ApplyFilter(ISugarQueryable<WmsOutboundOrder> query, WmsOutboundOrderPageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.OrderNo.Contains(input.Keyword) || u.ReserveNo.Contains(input.Keyword))
            .WhereIF(input.Type != null, u => u.Type == input.Type)
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.WaveId > 0, u => u.WaveId == input.WaveId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>分页：额外加载仓库导航（列表「出库仓库」列用 warehouse.name 展示，不冗余 WarehouseName 字段）</summary>
    public override async Task<SqlSugarPagedList<WmsOutboundOrderPageVo>> GetPage([FromQuery] WmsOutboundOrderPageInput input)
    {
        return (await ApplyFilter(Rep.AsQueryable().Includes(u => u.Warehouse), input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsOutboundOrder, WmsOutboundOrderPageVo>();
    }

    /// <summary>详情：额外加载仓库导航（弹窗头展示）与明细行（含物料信息）</summary>
    public override async Task<WmsOutboundOrderPageVo> GetDetail([FromQuery] long id) => (await LoadWithDetailsAsync(id)).Adapt<WmsOutboundOrderPageVo>();

    /// <summary>业务内部复用：加载带仓库与明细的实体（写操作直接操作实体，不走 Vo）</summary>
    private async Task<WmsOutboundOrder> LoadWithDetailsAsync(long id)
    {
        var order = await Rep.AsQueryable().Includes(u => u.Warehouse).FirstAsync(u => u.Id == id)
            ?? throw Oops.Oh("出库订单不存在");
        order.Details = await _detailRep.AsQueryable().Where(d => d.OrderId == id).Includes(d => d.Sku).ToListAsync();
        return order;
    }

    /// <summary>
    /// 【库位看板 · 出库发起】建「出库任务已创建」出库单 + 「待出库」拣货任务：
    /// 看板发起出库时只落单据与拣货任务骨架，库存/装载数量由设备任务完成时统一结算；
    /// 同一订单只建一张拣货任务（1:1），设备出库完成后由 WmsTaskService 激活为「待拣货」、
    /// 并把出库单推进到「拣货中」，后续拣货/复核流程与出库订单完全一致。
    /// 明细的已拣/已复核量保持 0，等拣货提交时累加；返回出库单供调用方建设备任务。
    /// </summary>
    internal async Task<WmsOutboundOrder> CreateBoardOutboundAsync(long warehouseId, long locationId,
        string locationCode, string containerCode, List<LocationInOutDetailInput> details, string remark)
    {
        // ① 校验明细非空
        if (details == null || details.Count == 0) throw Oops.Oh("出库明细不能为空");

        // ② 组装并落出库单头 + 明细（任务已发起，状态直接待执行）
        var order = await BuildBoardOrderAsync(warehouseId, details, remark);
        await Rep.InsertAsync(order);
        foreach (var d in order.Details) d.OrderId = order.Id;
        await _detailRep.Context.Insertable(order.Details).ExecuteCommandAsync();

        // ③ 建一订单一拣货任务（待出库）+ 拣货明细，设备完成后由任务中心激活
        var pickTask = await CreateBoardPickTaskAsync(order, warehouseId);
        var rows = BuildBoardPickDetailRows(order, pickTask.Id, locationId, locationCode, containerCode);
        if (rows.Count > 0) await _pickDetailRep.Context.Insertable(rows).ExecuteCommandAsync();

        return order;
    }

    /// <summary>出库单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GenerateOrderNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.OutboundOrder,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(o => o.OrderNo == code));

    /// <summary>拣货单号取号：wms_pick_task.order_no 为唯一索引，软删行同样占号。</summary>
    private Task<string> GeneratePickTaskNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.PickTask,
            code => _pickTaskRep.AsQueryable().ClearFilter().AnyAsync(t => t.OrderNo == code));

    /// <summary>②-1 组装看板出库单（单号按编码规则生成，明细一行一物料）</summary>
    private async Task<WmsOutboundOrder> BuildBoardOrderAsync(long warehouseId,
        List<LocationInOutDetailInput> details, string remark)
    {
        var order = new WmsOutboundOrder
        {
            OrderNo = await GenerateOrderNoAsync(),
            Type = WmsOutboundTypeEnum.Other,
            MerchantName = BoardQuickMerchantName,
            WarehouseId = warehouseId,
            Status = WmsOutboundOrderStatusEnum.TaskCreated,
            Remark = remark
        };
        // 批次由调用方按装载行解析后传入，保证扣的就是那一行账
        foreach (var d in details)
            order.Details.Add(new WmsOutboundOrderDetail
            {
                SkuId = d.SkuId,
                ExpectQty = d.Qty,
                PickedQty = 0,
                RecheckQty = 0,
                BatchNo = d.BatchNo ?? "",
                Remark = "库位看板快捷出库"
            });
        return order;
    }

    /// <summary>③-1 建拣货任务：初始待出库，无波次记快捷出库单号便于溯源</summary>
    private async Task<WmsPickTask> CreateBoardPickTaskAsync(WmsOutboundOrder order, long warehouseId)
    {
        var pickTask = new WmsPickTask
        {
            OrderNo = await GeneratePickTaskNoAsync(),
            OutboundOrderId = order.Id,
            OutboundOrderNo = order.OrderNo,
            WaveId = 0,
            WaveNo = order.OrderNo,
            WarehouseId = warehouseId,
            Status = WmsPickStatusEnum.WaitingOutbound,
            Remark = $"库位看板快捷出库 {order.OrderNo}（待出库）"
        };
        await _pickTaskRep.InsertAsync(pickTask);
        return pickTask;
    }

    /// <summary>③-2 由出库明细投影拣货明细行（统一源库位/托盘坐标）</summary>
    private static List<WmsPickTaskDetail> BuildBoardPickDetailRows(WmsOutboundOrder order, long pickTaskId,
        long locationId, string locationCode, string containerCode) =>
        order.Details.Select(d => new WmsPickTaskDetail
        {
            TaskId = pickTaskId,
            OutboundOrderId = order.Id,
            OrderDetailId = d.Id,
            OutboundOrderNo = order.OrderNo,
            SkuId = d.SkuId,
            BatchNo = d.BatchNo ?? "",
            LocationId = locationId,
            LocationCode = locationCode,
            ContainerCode = containerCode ?? "",
            ExpectQty = d.ExpectQty,
            ActualQty = 0,
            Status = WmsPickDetailStatusEnum.Waiting
        }).ToList();

    /// <summary>新增出库订单 + 明细（手工建单场景；物料从所选仓库的现有库存中挑选，出库数量不得超过库存可用量）</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增出库订单")]
    public override async Task<long> Add(WmsOutboundOrder entity)
    {
        CheckDetails(entity.Details);
        await CheckStockAsync(entity.WarehouseId, entity.Details);

        // 单号新建默认不填（前端无单号输入框），留空时按编码规则自动生成；手工传入的保留
        if (string.IsNullOrWhiteSpace(entity.OrderNo))
            entity.OrderNo = await GenerateOrderNoAsync();
        entity.Status = WmsOutboundOrderStatusEnum.Pending;
        await Rep.InsertAsync(entity);

        foreach (var d in entity.Details) d.OrderId = entity.Id;
        await _detailRep.Context.Insertable(entity.Details).ExecuteCommandAsync();
        return entity.Id;
    }

    /// <summary>编辑订单：仅「待审核」可改，明细整单重写。
    /// 状态/单号以库内为准锁死，防止客户端借编辑接口把订单改到任意状态；三步写入放同一事务。</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑出库订单")]
    public override async Task<bool> Update(WmsOutboundOrder entity)
    {
        var old = await Rep.GetByIdAsync(entity.Id) ?? throw Oops.Oh("出库订单不存在");
        if (old.Status != WmsOutboundOrderStatusEnum.Pending) throw Oops.Oh("只有待审核状态的出库订单可以编辑");

        CheckDetails(entity.Details);
        await CheckStockAsync(entity.WarehouseId, entity.Details);
        entity.OrderNo = old.OrderNo;
        entity.Status = old.Status; // 不可经编辑接口篡改状态

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            await Rep.AsUpdateable(entity).IgnoreColumns(true).ExecuteCommandAsync();

            await _detailRep.DeleteAsync(d => d.OrderId == entity.Id);
            foreach (var d in entity.Details)
            {
                d.Id = 0;          // 客户端带来的明细 Id 一律丢弃，避免插入撞主键
                d.OrderId = entity.Id;
                d.PickedQty = 0;   // 待审核订单必然未拣货，已拣量只能由拣货提交写入
            }
            await _detailRep.Context.Insertable(entity.Details).ExecuteCommandAsync();

            db.Ado.CommitTran();
            return true;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    /// <summary>
    /// 作废解锁：审核时按明细锁定过整体库存（LockedQty），作废即按「未出余量」释放并写流水。
    /// 只减 LockedQty、不减实物 Qty——作废不产生库存增减，可用量随解锁自动恢复。
    /// 锁量不足时按实际锁量减到 0，保证作废不被卡死。
    /// 仅锁定过的状态（已审核/出库任务已创建等）调用；待审核单未锁过、实拣>0 的死锁出口已在调用处拦截。
    /// </summary>
    private async Task RestoreReservedStockAsync(WmsOutboundOrder order)
    {
        var details = await _detailRep.AsQueryable().Where(d => d.OrderId == order.Id).ToListAsync();
        foreach (var d in details)
        {
            var qty = d.ExpectQty - d.PickedQty;
            if (qty <= 0) continue;
            await _stock.ReleaseLockedAsync(new WmsStockChangeInput
            {
                WarehouseId = order.WarehouseId,
                SkuId = d.SkuId,
                BatchNo = d.BatchNo ?? "",
                Qty = qty,
                OperType = WmsStockOperTypeEnum.Unlock,
                BizType = "出库订单作废",
                BizId = order.Id,
                BizNo = order.OrderNo,
                Remark = $"作废解锁（释放出库锁定，订单 {order.OrderNo}）"
            });
        }
    }

    /// <summary>
    /// 审核：待审核 → 已审核，同时按「一订单一拣货任务」创建状态「待出库」的拣货任务。
    /// 【四步同事务】预检可用量 → 逐明细 LockAsync 锁定整体库存（写流水）→ 条件更新状态 → 建拣货任务与明细；
    ///   任一失败整体回滚，保证「已审核 = 已锁定库存 + 已有待出库拣货任务」不变式。
    /// 审核只增加 LockedQty（可用量 = 库存 - 锁定 - 冻结），实物 Qty 不动；
    ///   实物扣减发生在出库任务完成结算，锁定同时按实出量释放。
    /// </summary>
    [ApiDescriptionSettings(Name = "Approve"), HttpPost]
    [DisplayName("审核出库订单")]
    public async Task<bool> Approve([FromQuery] long id)
    {
        var order = await LoadWithDetailsAsync(id);
        if (order.Status != WmsOutboundOrderStatusEnum.Pending) throw Oops.Oh("只有待审核状态的订单可以审核");

        await CheckStockAsync(order.WarehouseId, order.Details, d => d.ExpectQty - d.PickedQty);

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            await LockStockOnApproveAsync(order);
            await ApproveOrderStatusAsync(order);
            await CreatePickTaskOnApproveAsync(order);
            db.Ado.CommitTran();

            // 审核成功后自动入波：失败只记日志，不回滚已成功的审核业务
            await _waveAutoService.TryJoinWaveAfterApproveAsync(order.Id);
            return true;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    /// <summary>审核锁定整体库存：逐明细 LockAsync（LockedQty += 未出余量）并写库存流水，后续设备完成只扣托盘装载</summary>
    private async Task LockStockOnApproveAsync(WmsOutboundOrder order)
    {
        foreach (var d in order.Details)
        {
            var qty = d.ExpectQty - d.PickedQty;
            if (qty <= 0) continue;
            await _stock.LockAsync(new WmsStockChangeInput
            {
                WarehouseId = order.WarehouseId,
                SkuId = d.SkuId,
                BatchNo = d.BatchNo ?? "",
                Qty = qty,
                OperType = WmsStockOperTypeEnum.Lock,
                BizType = "出库订单审核",
                BizId = order.Id,
                BizNo = order.OrderNo,
                Remark = $"审核锁定（出库锁定，订单 {order.OrderNo}）"
            });
        }
    }

    /// <summary>条件更新收口：并发重复审核时后到者受影响 0 行 → 回滚已扣库存</summary>
    private async Task ApproveOrderStatusAsync(WmsOutboundOrder order)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.Approved })
            .Where(u => u.Id == order.Id && u.Status == WmsOutboundOrderStatusEnum.Pending)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("订单状态已变化，请刷新重试");
    }

    /// <summary>
    /// 审核通过创建拣货任务：一张出库订单一张（1:1），初始状态「待出库」；
    /// 明细按出库订单明细逐行建（每行「待拣货」），设备出库完成后由 WmsTaskService 转为「待拣货」并回填货源。
    /// 【幂等】按 OutboundOrderId 查重，重复审核不会建第二张。
    /// </summary>
    private async Task CreatePickTaskOnApproveAsync(WmsOutboundOrder order)
    {
        if (await _pickTaskRep.IsAnyAsync(t => t.OutboundOrderId == order.Id)) return;

        var pickTask = new WmsPickTask
        {
            OrderNo = await GeneratePickTaskNoAsync(),
            OutboundOrderId = order.Id,
            OutboundOrderNo = order.OrderNo,
            WarehouseId = order.WarehouseId,
            Status = WmsPickStatusEnum.WaitingOutbound,
            Remark = $"出库订单 {order.OrderNo} 审核通过生成（待出库）"
        };
        await _pickTaskRep.InsertAsync(pickTask);
        await InsertPickDetailsOnApproveAsync(pickTask.Id, order);
    }

    /// <summary>按出库订单明细生成逐行拣货明细：应拣量 = 订单应收量，行状态初始「待拣货」</summary>
    private async Task InsertPickDetailsOnApproveAsync(long pickTaskId, WmsOutboundOrder order)
    {
        var rows = order.Details.Select(d => new WmsPickTaskDetail
        {
            TaskId = pickTaskId,
            OutboundOrderId = order.Id,
            OrderDetailId = d.Id,
            OutboundOrderNo = order.OrderNo,
            SkuId = d.SkuId,
            BatchNo = d.BatchNo ?? "",
            ExpectQty = d.ExpectQty,
            Status = WmsPickDetailStatusEnum.Waiting
        }).ToList();
        if (rows.Count > 0) await _pickDetailRep.Context.Insertable(rows).ExecuteCommandAsync();
    }

    /// <summary>
    /// 作废订单：待审核/已审核/出库任务已创建均可作废；已挂波次的单订单波次联动自动作废，
    /// 多订单波次必须先到波次管理作废（否则出「订单已作废仍挂在波次里」的脏数据）。
    /// 【订单直发】无波次的「出库任务已创建」订单作废时，同事务终止待执行设备任务并归还装载锁量。
    /// 【库存解锁】已审核起审核时按未出余量锁定了整体库存，作废按明细未出余量 ReleaseLockedAsync 释放
    /// （待审核未锁过不释放；波次作废不释放，锁定随已审核订单保留）。
    /// 【死锁出口】「拣货中 / 待复核」但已拣数量为 0 的订单允许直接作废——
    /// 波次可能因其他订单长期卡住，此时本订单一行货都没被拣走，作废它不影响实物账；
    /// 作废时解绑波次并同步取消挂起的复核单。已拣数量大于 0 仍拒绝作废。
    /// </summary>
    [ApiDescriptionSettings(Name = "Void"), HttpPost]
    [DisplayName("作废出库订单")]
    public async Task<bool> Void(VoidInput input)
    {
        // ① 加载订单并校验非终态
        var order = await Rep.GetByIdAsync(input.Id) ?? throw Oops.Oh("出库订单不存在");
        if (order.Status is WmsOutboundOrderStatusEnum.Shipped or WmsOutboundOrderStatusEnum.Voided)
            throw Oops.Oh("已出库或已作废的订单不能再操作");

        // ② 死锁出口分支：拣货中/待复核且实拣为 0，走独立内层事务收口
        if (order.Status is WmsOutboundOrderStatusEnum.Picking or WmsOutboundOrderStatusEnum.WaitingRecheck)
            return await VoidDeadlockExitAsync(order, input.Reason);

        // ③ 常规分支：先做只读波次校验，再在统一事务内联动收口
        var waveIdToVoid = await ResolveWaveToVoidAsync(order);
        return await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            await VoidNormalInTransactionAsync(order, waveIdToVoid, input.Reason);
            return true;
        });
    }

    /// <summary>②-1 死锁出口护栏：在途/已完成出库任务、实拣为 0、无进行中复核</summary>
    private async Task EnsureDeadlockExitVoidableAsync(WmsOutboundOrder order)
    {
        // 新链路「先出库后拣货」：进入拣货中/待复核前出库任务已执行、托盘实物已扣，
        // 此时作废会「实物出库位却回补库存」账实脱钩，故在途/已完成任务必须拦下
        if (order.WaveId != null)
            await _taskCenter.EnsureWaveOutboundNotExecutingAsync(order.WaveId.Value);
        else
            await _taskCenter.EnsureDirectOutboundNotExecutingAsync(order.Id);

        var picked = await _detailRep.AsQueryable().Where(d => d.OrderId == order.Id).SumAsync(d => d.PickedQty);
        if (picked > 0) throw Oops.Oh("订单已有拣货出库（已拣数量大于 0），不能作废");
        if (await _recheckRep.IsAnyAsync(r => r.OutboundOrderId == order.Id && r.Status == WmsRecheckStatusEnum.Doing))
            throw Oops.Oh("订单复核进行中，请先等复核完成再作废");
    }

    /// <summary>② 死锁出口整段：护栏校验 + 内层事务收口（实拣为 0 的 Picking/WaitingRecheck 订单）</summary>
    private async Task<bool> VoidDeadlockExitAsync(WmsOutboundOrder order, string reason)
    {
        await EnsureDeadlockExitVoidableAsync(order);

        // 内层事务（与主事务独立）；保持 Rep.Context 与其他写操作一致
        return await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            await CloseDeadlockExitCoreAsync(order, reason);
            return true;
        });
    }

    /// <summary>②-2 死锁出口写操作：条件收口 → 取消复核单 → 摘除待拣行 → 释放审核锁定</summary>
    private async Task CloseDeadlockExitCoreAsync(WmsOutboundOrder order, string reason)
    {
        // 条件更新收口：并发下订单状态变化（如拣货刚好提交）时后到者受影响 0 行 → 回滚
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsOutboundOrder
            {
                Status = WmsOutboundOrderStatusEnum.Voided,
                CancelReason = reason,
                WaveId = null
            })
            .Where(u => u.Id == order.Id
                && (u.Status == WmsOutboundOrderStatusEnum.Picking || u.Status == WmsOutboundOrderStatusEnum.WaitingRecheck))
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("订单状态已变化，请刷新重试");

        // 挂起的复核单一并取消（复核一张已作废的订单没有意义）
        await _recheckRep.AsUpdateable()
            .SetColumns(u => new WmsRecheckOrder { Status = WmsRecheckStatusEnum.Canceled, Remark = $"订单作废：{reason}" })
            .Where(u => u.OutboundOrderId == order.Id && u.Status == WmsRecheckStatusEnum.Waiting)
            .ExecuteCommandAsync();

        // 摘掉本订单的待拣行：实拣为 0、行上无已拣量，删除不丢账；不摘则残行仍会被拣出扣库存
        await _pickDetailRep.AsDeleteable().Where(d => d.OutboundOrderId == order.Id).ExecuteCommandAsync();
        // 回补审核预留（实拣必为 0、护栏已确证出库任务未执行）——按未出余量解锁台账
        await RestoreReservedStockAsync(order);
    }

    /// <summary>③-1 只读波次校验：多订单波次先去波次管理作废；返回需联动的单订单波次 Id</summary>
    private async Task<long?> ResolveWaveToVoidAsync(WmsOutboundOrder order)
    {
        if (order.WaveId == null) return null;
        var memberCount = await Rep.AsQueryable().CountAsync(o => o.WaveId == order.WaveId);
        if (memberCount > 1) throw Oops.Oh("订单已加入波次，请先作废波次后再作废订单");
        return order.WaveId.Value;
    }

    /// <summary>③-2 常规分支写操作：联动波次 → 直发护栏 → 状态收口 → 库存回补</summary>
    private async Task VoidNormalInTransactionAsync(WmsOutboundOrder order, long? waveIdToVoid, string reason)
    {
        // ① 联动作废单订单波次：与订单收口、库存回补同事务，杜绝「波次已废订单未废」
        if (waveIdToVoid != null)
        {
            await _waveService.VoidCoreAsync(new VoidInput { Id = waveIdToVoid.Value, Reason = $"订单作废联动：{reason}" });
            order.Status = WmsOutboundOrderStatusEnum.Approved;   // 服务端已退到已审核，本地同步继续作废
            order.WaveId = null;
        }

        // ② 订单直发（无波次、出库任务已创建）：设备未执行才允许作废，同步作废预建拣货任务
        if (order.WaveId == null && order.Status == WmsOutboundOrderStatusEnum.TaskCreated)
        {
            await _taskCenter.EnsureDirectOutboundNotExecutingAsync(order.Id);
            await _taskCenter.VoidDirectOutboundTasksAsync(order.Id, $"订单作废：{reason}");
            await VoidPendingPickTasksAsync(order.Id, reason);
        }

        // ③ 条件更新收口：待审核/已审核/出库任务已创建才能作废（波次联动作废后已退到已审核）
        var voidAffected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.Voided, CancelReason = reason })
            .Where(u => u.Id == order.Id
                && (u.Status == WmsOutboundOrderStatusEnum.Pending
                    || u.Status == WmsOutboundOrderStatusEnum.Approved
                    || u.Status == WmsOutboundOrderStatusEnum.TaskCreated))
            .ExecuteCommandAsync();
        if (voidAffected == 0) throw Oops.Oh("订单状态已变化，请刷新重试");

        // ④ 释放审核锁定的整体库存：待审核单从未锁过；看板快捷单的锁定挂在出库任务上，
        //    由 VoidDirectOutboundTasksAsync → ReleaseOutboundLockAsync 释放装载锁并解锁台账，这里排除避免重复释放
        if (order.Status != WmsOutboundOrderStatusEnum.Pending && !IsBoardQuickOrder(order))
            await RestoreReservedStockAsync(order);
    }

    /// <summary>是否库位看板快捷出库单：创建即「出库任务已创建」且未经审核（整体库存在任务发起时锁定，作废时随任务释放解锁）</summary>
    private static bool IsBoardQuickOrder(WmsOutboundOrder order) => order.MerchantName == BoardQuickMerchantName;

    /// <summary>
    /// 作废订单时清理预建的「待出库」拣货任务：直发/看板发起时就建好了拣货单，
    /// 订单作废后必须同步作废，避免残留可被误拣的悬空单据。
    /// 只处理「待出库」状态——已激活的任务说明设备已执行，订单本身已被在途护栏拦住作废。
    /// </summary>
    private async Task VoidPendingPickTasksAsync(long orderId, string reason)
    {
        await _pickTaskRep.AsUpdateable()
            .SetColumns(t => new WmsPickTask { Status = WmsPickStatusEnum.Voided, Remark = $"订单作废：{reason}" })
            .Where(t => t.OutboundOrderId == orderId && t.Status == WmsPickStatusEnum.WaitingOutbound)
            .ExecuteCommandAsync();
    }

    /// <summary>删除订单：仅「已作废」可删——有效的订单删了会让波次/拣货/复核引用悬空。</summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除出库订单")]
    public override async Task<bool> Delete([FromQuery] long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("出库订单不存在");
        if (order.Status != WmsOutboundOrderStatusEnum.Voided)
            throw Oops.Oh("只有已作废的出库订单可以删除，有效订单请走「作废」");
        return await base.Delete(id);
    }

    #region 内部实现

    private static void CheckDetails(List<WmsOutboundOrderDetail> details)
    {
        if (details == null || details.Count == 0) throw Oops.Oh("请至少添加一行物料明细");
        if (details.Any(d => d.SkuId <= 0 || d.ExpectQty <= 0)) throw Oops.Oh("明细中物料与出库数量必须填写且大于 0");
    }

    /// <summary>
    /// 出库数量校验：按仓库汇总各物料待出量，不得超过库存可用量（新增/编辑=整行预期量；审核=未拣余量）。
    /// </summary>
    /// <param name="warehouseId">出库仓库</param>
    /// <param name="details">出库明细</param>
    /// <param name="demand">待出量口径（默认预期出库数量，审核时按 预期-已拣）</param>
    private Task CheckStockAsync(long warehouseId, List<WmsOutboundOrderDetail> details,
        Func<WmsOutboundOrderDetail, decimal>? demand = null)
        => _stock.EnsureOutboundAvailableAsync(warehouseId,
            details.Select(d => (d.SkuId, demand == null ? d.ExpectQty : demand(d))));

    #endregion 内部实现
}
