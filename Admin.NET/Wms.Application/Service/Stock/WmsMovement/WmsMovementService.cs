namespace Wms.Application;

/// <summary>
/// 库存操作服务（原型：库存管理 → 库存操作：移库调拨 / 冻结 / 解冻 / 损益调整）
///
/// 【移库单 · 2026-11 流程（整托 + 审核）】
///   移库的对象是「托盘」，不是库存：移库单只描述「源库位 → 目标库位」的托盘移动；
///   创建（Add）：前端只传「源库位 → 目标库位」，后端按托盘装载明细生成明细快照
///     （空托盘生成 1 行 SkuId=0/Qty=0 占位明细，只记容器编码），单据状态 = 待审核（WaitingAudit），
///     不动库存、不建任务；
///   审核（Audit）：待审核 → 生成移库设备任务（wms_task 待处理=待执行），单据置待执行（Waiting）；
///   执行：设备任务完成后由 WmsTaskService.SyncContainerOnMoveTaskAsync 只改托盘位置；
///     托盘上有装载内容时才同步装载行位置 + 写 delta=0 流水（库存总量始终不变），空托盘不动任何库存；
///     并回写单据为已完成。真正的库存变动只发生在这个阶段，审核本身不改库存。
///
/// 【其它操作】冻结/解冻/损益仍为「创建即执行」（台账快捷入口），保持原有记账路径不变。
/// 【入口唯一性】改库存只有 WmsStockService 一条路径，本服务只做编排与留痕。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsMovementService : WmsCrudService<WmsMovementOrder, WmsMovementPageInput, WmsMovementOrderPageVo>
{
    private readonly SqlSugarRepository<WmsMovementOrderDetail> _detailRep;
    private readonly SqlSugarRepository<WmsInventory> _invRep;
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    // 【单源头】移库/损益要落到装载明细：实物在 wms_container_content 上，统计行只是汇总
    private readonly SqlSugarRepository<WmsContainer> _containerRep;
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    private readonly SqlSugarRepository<WmsBatch> _batchRep;
    private readonly WmsStockService _stock;
    private readonly WmsTaskService _taskCenter;
    private readonly WmsEncodingRuleService _encodingRuleService;

    public WmsMovementService(SqlSugarRepository<WmsMovementOrder> rep,
        SqlSugarRepository<WmsMovementOrderDetail> detailRep,
        SqlSugarRepository<WmsInventory> invRep,
        SqlSugarRepository<WmsLocation> locationRep,
        SqlSugarRepository<WmsContainer> containerRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        SqlSugarRepository<WmsBatch> batchRep,
        WmsStockService stock,
        WmsTaskService taskCenter,
        WmsEncodingRuleService encodingRuleService) : base(rep)
    {
        _detailRep = detailRep;
        _invRep = invRep;
        _locationRep = locationRep;
        _containerRep = containerRep;
        _contentRep = contentRep;
        _batchRep = batchRep;
        _stock = stock;
        _taskCenter = taskCenter;
        _encodingRuleService = encodingRuleService;
    }

    /// <summary>查询条件：单号 / 操作类型 / 状态 / 仓库</summary>
    protected override ISugarQueryable<WmsMovementOrder> ApplyFilter(ISugarQueryable<WmsMovementOrder> query, WmsMovementPageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u => u.OrderNo.Contains(input.Keyword))
            .WhereIF(input.Type != null, u => u.Type == input.Type)
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>详情：额外加载操作明细（含物料与源/目标库位，供详情弹窗展示「规格名称」「库位名称」）</summary>
    public override async Task<WmsMovementOrderPageVo> GetDetail([FromQuery] long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("库存操作单不存在");
        order.Details = await _detailRep.AsQueryable()
            .Where(d => d.OrderId == id)
            .Includes(d => d.Sku)
            .Includes(d => d.Location)
            .Includes(d => d.TargetLocation)
            .ToListAsync();
        return order.Adapt<WmsMovementOrderPageVo>();
    }

    /// <summary>
    /// 新建库存操作单
    /// 【移库（type=1/2）】整托移动：只接收「源库位 → 目标库位」（一行），
    ///   明细由后端按源库位容器装载明细生成快照，状态=待审核，不执行库存变动；
    /// 【其它类型】保持「创建即执行」，明细按原有逻辑逐行记账。
    /// </summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新建库存操作单")]
    public override async Task<long> Add(WmsMovementOrder entity)
    {
        // ① 移库走「整托 + 审核」链路
        if (entity.Type is WmsMovementTypeEnum.Move or WmsMovementTypeEnum.Transfer)
            return await AddMoveOrderAsync(entity);

        // ② 普通单校验明细并组装「创建即执行」单据
        if (entity.Details == null || entity.Details.Count == 0) throw Oops.Oh("请至少添加一行操作明细");
        await FillOrderNoAsync(entity);
        entity.Status = WmsMovementStatusEnum.Finished;

        // ③ 事务内落单据、逐行记账、落明细；任一行失败整体回滚，不留幽灵单据
        return await ExecuteInTransactionAsync(async () =>
        {
            await Rep.InsertAsync(entity);
            foreach (var d in entity.Details)
            {
                d.OrderId = entity.Id;
                await ExecuteAsync(entity, d);
            }
            await _detailRep.Context.Insertable(entity.Details).ExecuteCommandAsync();
            return entity.Id;
        });
    }

    /// <summary>
    /// 创建移库单（整托）：只落单据 + 明细快照，状态=待审核。
    /// 明细来源 = 源库位上「容器装载明细」（物料/批次/容器/数量），提交时前端不再传这些字段。
    /// </summary>
    private async Task<long> AddMoveOrderAsync(WmsMovementOrder entity)
    {
        // ① 生成整托明细快照（不动库存）
        entity.Details = await BuildMoveDetailsAsync(entity);
        // ② 组装待审核单据
        await FillOrderNoAsync(entity);
        entity.Status = WmsMovementStatusEnum.WaitingAudit;
        // ③ 事务内落单据 + 明细快照
        return await ExecuteInTransactionAsync(async () =>
        {
            await Rep.InsertAsync(entity);
            foreach (var d in entity.Details) d.OrderId = entity.Id;
            await _detailRep.Context.Insertable(entity.Details).ExecuteCommandAsync();
            return entity.Id;
        });
    }

    /// <summary>
    /// 生成移库明细快照（整托口径 = 移动托盘，不是移动库存）：
    ///   校验 源≠目标、同仓库、目标库位无托盘无散货、源库位有且仅有一个托盘；
    ///   · 托盘上有装载内容 → 按装载行生成明细（每行物料/批次/容器/数量，供库存位置同步与流水追溯）；
    ///   · 托盘是空的（无装载明细）→ 生成 1 行占位明细（SkuId=0、Qty=0、只记容器编码），
    ///     整托移库照样能建单，执行时只搬托盘、完全不碰库存（不刷新统计、不写移库流水）。
    /// </summary>
    private async Task<List<WmsMovementOrderDetail>> BuildMoveDetailsAsync(WmsMovementOrder entity)
    {
        // ① 校验入参：一张单 = 一个源库位 → 一个目标库位（整托移动）
        var input = ValidateMoveInput(entity);

        // ② 加载并校验源/目标库位（存在、属于所选仓库）
        var (from, to) = await LoadMoveLocationsAsync(entity, input);

        // ③ 复核目标库位为空（无在库货、无托盘，避免混放/撞托）
        await EnsureTargetEmptyAsync(to);

        // ④ 定位源库位上「有且仅有一个」托盘（空托盘也要能移）
        var pallet = await LoadSourcePalletAsync(from);

        // ⑤ 组装明细快照：有装载行按行生成；空托盘生成 1 行占位
        return await BuildMoveDetailRowsAsync(input, from, to, pallet);
    }

    /// <summary>① 移库入参校验：只取有效行，限制单源单目标且源≠目标</summary>
    private static WmsMovementOrderDetail ValidateMoveInput(WmsMovementOrder entity)
    {
        var inputs = (entity.Details ?? new()).Where(d => d.LocationId > 0 || d.TargetLocationId != null).ToList();
        if (inputs.Count == 0) throw Oops.Oh("请选择源库位与目标库位");
        // 一张单 = 一次整托移动（一个源库位 → 一个目标库位），避免同一托盘被拆成多单重复审核
        if (inputs.Count > 1) throw Oops.Oh("移库单只能包含一个源库位（整托移动）");

        var input = inputs[0];
        if (input.LocationId <= 0) throw Oops.Oh("请选择源库位");
        if (input.TargetLocationId is not > 0) throw Oops.Oh("请选择目标库位");
        if (input.LocationId == input.TargetLocationId) throw Oops.Oh("源库位与目标库位不能相同");
        return input;
    }

    /// <summary>② 加载源/目标库位并校验均属于所选仓库</summary>
    private async Task<(WmsLocation From, WmsLocation To)> LoadMoveLocationsAsync(
        WmsMovementOrder entity, WmsMovementOrderDetail input)
    {
        var from = await _locationRep.GetByIdAsync(input.LocationId) ?? throw Oops.Oh("源库位不存在");
        var to = await _locationRep.GetByIdAsync(input.TargetLocationId!.Value) ?? throw Oops.Oh("目标库位不存在");
        if (from.WarehouseId != entity.WarehouseId) throw Oops.Oh($"源库位【{from.Code}】不属于所选仓库");
        if (to.WarehouseId != entity.WarehouseId) throw Oops.Oh($"目标库位【{to.Code}】不属于所选仓库");
        return (from, to);
    }

    /// <summary>③ 整托移动要求目标库位为空：有货会混放，有托盘会撞托</summary>
    private async Task EnsureTargetEmptyAsync(WmsLocation to)
    {
        // 任务完成时 SyncContainerOnMoveTaskAsync 见目标位有托盘会直接跳过，货物就搬不过去
        if (await _contentRep.IsAnyAsync(c => c.LocationId == to.Id && c.Quantity > 0
                && c.Status != WmsContainerContentStatusEnum.Cleared))
            throw Oops.Oh($"目标库位【{to.Code}】已有在库货物，整托移库请选择空库位");
        if (await _containerRep.IsAnyAsync(c => c.CurrentLocationId == to.Id))
            throw Oops.Oh($"目标库位【{to.Code}】已有托盘，整托移库请选择空库位");
    }

    /// <summary>④ 源库位必须「有且仅有一个托盘」，移库对象是托盘本身（空托盘也要能移）</summary>
    private async Task<WmsContainer> LoadSourcePalletAsync(WmsLocation from)
    {
        var sourceContainers = await _containerRep.AsQueryable()
            .Where(c => c.CurrentLocationId == from.Id).ToListAsync();
        if (sourceContainers.Count == 0)
            throw Oops.Oh($"源库位【{from.Code}】上没有托盘，整托移库只能移动托盘（散货请先用入库上架绑定托盘）");
        if (sourceContainers.Count > 1)
            throw Oops.Oh($"源库位【{from.Code}】存在多个托盘，请按托盘逐个移库");
        return sourceContainers[0];
    }

    /// <summary>⑤ 明细快照：托盘装载行逐行生成；空托盘生成 1 行占位（SkuId=0/Qty=0）</summary>
    private async Task<List<WmsMovementOrderDetail>> BuildMoveDetailRowsAsync(
        WmsMovementOrderDetail input, WmsLocation from, WmsLocation to, WmsContainer pallet)
    {
        var rows = await _contentRep.AsQueryable()
            .Includes(c => c.Batch)
            .Where(c => c.LocationId == from.Id && c.Quantity > 0
                     && c.Status != WmsContainerContentStatusEnum.Cleared)
            .ToListAsync();

        // 空托盘（无装载内容）：1 行占位明细承载容器编码，任务完成时只改托盘位置，库存零变动
        if (rows.Count == 0)
            return new()
            {
                new WmsMovementOrderDetail
                {
                    SkuId = 0,
                    BatchNo = "",
                    ContainerCode = pallet.Code,
                    LocationId = from.Id,
                    TargetLocationId = to.Id,
                    Qty = 0,
                    Remark = input.Remark ?? ""
                }
            };

        return rows.Select(row => new WmsMovementOrderDetail
        {
            SkuId = row.SkuId,
            BatchNo = row.Batch?.BatchNo ?? "",
            // 源库位已限定「有且仅有一个托盘」：明细统一记该托盘编码，任务完成时按编码精确定位要搬的托盘
            ContainerCode = pallet.Code,
            LocationId = from.Id,
            TargetLocationId = to.Id,
            Qty = row.Quantity,
            Remark = input.Remark ?? ""
        }).ToList();
    }

    /// <summary>
    /// 【库位看板 · 移库发起】看板已完成整托校验与待搬行收集，这里只落移库单 + 明细快照（待执行），
    /// 设备任务由调用方随后创建并把单据Id回填到任务头；任务完成时由
    /// WmsTaskService.FinishMovementOrderAsync 把单据「待执行 → 已完成」。
    /// 明细口径与手动建单一致：空托盘生成 1 行 SkuId=0/Qty=0 占位行，只记容器编码。
    /// </summary>
    internal async Task<(WmsMovementOrder Order, string TaskNo)> CreateBoardMoveAsync(long warehouseId,
        long fromLocationId, long toLocationId, string containerCode, List<WmsTaskDetail> rows, string remark)
    {
        // ① 校验待搬明细非空
        if (rows.Count == 0) throw Oops.Oh("移库任务至少需要一行明细");

        // ② 落移库单 + 明细快照（看板已校验，直接进入「待执行」）
        var order = await CreateBoardOrderAsync(warehouseId, remark);
        var details = BuildBoardMoveDetails(order.Id, fromLocationId, toLocationId, containerCode, rows, remark);
        await _detailRep.Context.Insertable(details).ExecuteCommandAsync();

        // ③ 建设备任务，失败则收掉已落单据
        var taskNo = await CreateBoardMoveTaskAsync(order, warehouseId, fromLocationId, toLocationId, rows);
        return (order, taskNo);
    }

    /// <summary>②-1 落看板移库单（待执行，不再走二次审核）</summary>
    private async Task<WmsMovementOrder> CreateBoardOrderAsync(long warehouseId, string remark)
    {
        var order = new WmsMovementOrder
        {
            OrderNo = await GenerateOrderNoAsync(),
            Type = WmsMovementTypeEnum.Move,
            WarehouseId = warehouseId,
            // 看板发起时已完成源/目标与托盘校验，直接进入「待执行」，不再走二次审核
            Status = WmsMovementStatusEnum.Waiting,
            Remark = remark
        };
        await Rep.InsertAsync(order);
        return order;
    }

    /// <summary>②-2 由待搬行生成移库明细快照（容器码缺省回填整托编码）</summary>
    private static List<WmsMovementOrderDetail> BuildBoardMoveDetails(long orderId, long fromLocationId,
        long toLocationId, string containerCode, List<WmsTaskDetail> rows, string remark) =>
        rows.Select(r => new WmsMovementOrderDetail
        {
            OrderId = orderId,
            SkuId = r.SkuId,
            BatchNo = r.BatchNo ?? "",
            ContainerCode = string.IsNullOrWhiteSpace(r.ContainerCode) ? containerCode : r.ContainerCode,
            LocationId = fromLocationId,
            TargetLocationId = toLocationId,
            Qty = r.Quantity,
            Remark = remark
        }).ToList();

    /// <summary>③ 建设备任务；失败收掉已落单据，避免无任务的「待执行」移库单</summary>
    private async Task<string> CreateBoardMoveTaskAsync(WmsMovementOrder order, long warehouseId,
        long fromLocationId, long toLocationId, List<WmsTaskDetail> rows)
    {
        try
        {
            return await _taskCenter.CreateMoveTaskAsync(warehouseId, fromLocationId, toLocationId, rows,
                order.Id, finished: false);
        }
        catch
        {
            // 设备任务创建失败 → 收掉已落单据，避免留下无任务的「待执行」移库单
            await _detailRep.DeleteAsync(d => d.OrderId == order.Id);
            await Rep.AsUpdateable()
                .SetColumns(o => new WmsMovementOrder { IsDelete = true, DeleteTime = DateTime.Now })
                .Where(o => o.Id == order.Id)
                .ExecuteCommandAsync();
            throw;
        }
    }

    /// <summary>
    /// 审核移库单：待审核 → 生成移库设备任务（状态待处理=待执行）→ 单据置待执行。
    /// 【重要】审核不改库存：真正的搬货在设备任务完成时由 WmsTaskService 执行，
    ///   保证「审核只是放行，设备执行才动物货」；这里只复核源/目标库位仍然有效。
    /// </summary>
    [ApiDescriptionSettings(Name = "Audit"), HttpPost]
    [DisplayName("审核移库单")]
    public async Task<bool> Audit([FromQuery] long id)
    {
        // ① 加载单据 + 校验类型/状态可审核
        var order = await LoadAuditableOrderAsync(id);

        // ② 加载明细并解析源/目标库位
        var (details, fromId, toId) = await LoadAuditLocationsAsync(id);

        // ③ 复核：目标库位仍空、源托盘仍在（创建到审核期间可能已被占用）
        await VerifyAuditPreconditionsAsync(fromId, toId, details);

        // ④ 状态抢占：待审核 → 待执行（并发重复审核在此被拦）
        await ClaimAuditStatusAsync(id);

        // ⑤ 生成设备任务，失败则回滚状态为待审核
        await CreateAuditTaskAsync(order, fromId, toId, details, id);
        return true;
    }

    /// <summary>① 加载移库单并校验类型/状态可审核</summary>
    private async Task<WmsMovementOrder> LoadAuditableOrderAsync(long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("移库单不存在");
        if (order.Type is not (WmsMovementTypeEnum.Move or WmsMovementTypeEnum.Transfer))
            throw Oops.Oh("只有移库单需要审核");
        if (order.Status != WmsMovementStatusEnum.WaitingAudit)
            throw Oops.Oh($"只有待审核的移库单可以审核（当前：{order.Status.GetDescription()}）");
        return order;
    }

    /// <summary>② 加载明细并解析源/目标库位</summary>
    private async Task<(List<WmsMovementOrderDetail> Details, long FromId, long ToId)> LoadAuditLocationsAsync(long id)
    {
        var details = await _detailRep.AsQueryable().Where(d => d.OrderId == id).ToListAsync();
        if (details.Count == 0) throw Oops.Oh("移库单没有明细，无法审核");
        var fromId = details[0].LocationId;
        var toId = details[0].TargetLocationId ?? 0;
        if (fromId <= 0 || toId <= 0) throw Oops.Oh("移库明细缺少源库位或目标库位");
        return (details, fromId, toId);
    }

    /// <summary>③ 复核审核前置条件：目标库位仍空、源库位托盘仍在</summary>
    private async Task VerifyAuditPreconditionsAsync(long fromId, long toId, List<WmsMovementOrderDetail> details)
    {
        // 创建到审核之间，目标库位可能已被其它单据占用（散货/托盘都会挡住整托移入）
        if (await _contentRep.IsAnyAsync(c => c.LocationId == toId && c.Quantity > 0
                && c.Status != WmsContainerContentStatusEnum.Cleared))
            throw Oops.Oh("目标库位已有在库货物，请调整移库单后再审核");
        if (await _containerRep.IsAnyAsync(c => c.CurrentLocationId == toId))
            throw Oops.Oh("目标库位已有托盘，请调整移库单后再审核");

        // 托盘的唯一来源是明细上的容器编码（空托盘也带编码），源库位该托盘必须还在
        var containerCode = details.Select(d => d.ContainerCode)
            .FirstOrDefault(c => !string.IsNullOrWhiteSpace(c));
        if (!string.IsNullOrWhiteSpace(containerCode)
            && !await _containerRep.IsAnyAsync(c => c.CurrentLocationId == fromId && c.Code == containerCode))
            throw Oops.Oh($"源库位上的托盘【{containerCode}】已不在该库位，请重新创建移库单");
    }

    /// <summary>④ 状态抢占：待审核 → 待执行，靠条件更新拦截并发重复审核</summary>
    private async Task ClaimAuditStatusAsync(long id)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(o => new WmsMovementOrder { Status = WmsMovementStatusEnum.Waiting })
            .Where(o => o.Id == id && o.Status == WmsMovementStatusEnum.WaitingAudit)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("移库单状态已变更，请刷新重试");
    }

    /// <summary>⑤ 生成设备任务（待执行）：明细=单据明细快照，失败回滚状态为待审核</summary>
    private async Task CreateAuditTaskAsync(WmsMovementOrder order, long fromId, long toId,
        List<WmsMovementOrderDetail> details, long id)
    {
        try
        {
            var rows = details.Select(d => new WmsTaskDetail
            {
                SkuId = d.SkuId,
                Quantity = d.Qty,
                BatchNo = d.BatchNo,
                ContainerCode = d.ContainerCode
            }).ToList();
            await _taskCenter.CreateMoveTaskAsync(order.WarehouseId, fromId, toId, rows, order.Id, finished: false);
        }
        catch
        {
            // 建任务失败 → 状态回滚为待审核，可重新审核（避免单据卡在「待执行」却没有任务）
            await Rep.AsUpdateable()
                .SetColumns(o => new WmsMovementOrder { Status = WmsMovementStatusEnum.WaitingAudit })
                .Where(o => o.Id == id && o.Status == WmsMovementStatusEnum.Waiting)
                .ExecuteCommandAsync();
            throw;
        }
    }

    /// <summary>
    /// 删除：待执行（已审核且设备任务在途）的移库单不能删——任务完成时 FinishMovementOrderAsync
    /// 还要回写单据状态，删掉后会出现「任务在跑、单据已消失」的孤儿任务。
    /// </summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除库存操作单")]
    public override async Task<bool> Delete([FromQuery] long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("库存操作单不存在");
        if (order.Status == WmsMovementStatusEnum.Waiting)
            throw Oops.Oh("移库单已审核并生成设备任务，待执行期间不能删除；请先终止对应设备任务");
        return await base.Delete(id);
    }

    /// <summary>台账快捷操作：冻结 / 解冻 / 移位（内部同样生成一张操作单留痕）</summary>
    [ApiDescriptionSettings(Name = "QuickAction"), HttpPost]
    [DisplayName("台账快捷操作")]
    public async Task<long> QuickAction(QuickActionInput input)
    {
        // ① 加载库存记录
        var inv = await _invRep.GetByIdAsync(input.InventoryId) ?? throw Oops.Oh("库存记录不存在");

        // ② 组装快捷操作单据与明细（无单号输入，按编码规则生成）
        var (order, detail) = await BuildQuickActionOrderAsync(inv, input);

        // ③ 事务内落单据、执行库存、落明细；同 Add 避免半成品单据
        return await ExecuteInTransactionAsync(async () =>
        {
            await Rep.InsertAsync(order);
            detail.OrderId = order.Id;
            await ExecuteAsync(order, detail);
            await _detailRep.InsertAsync(detail);
            return order.Id;
        });
    }

    /// <summary>组装台账快捷操作单据与明细（库存行不带库位/容器维度，明细位置留空）</summary>
    private async Task<(WmsMovementOrder Order, WmsMovementOrderDetail Detail)> BuildQuickActionOrderAsync(
        WmsInventory inv, QuickActionInput input)
    {
        var detail = new WmsMovementOrderDetail
        {
            SkuId = inv.SkuId,
            BatchNo = inv.BatchNo,
            // 【新库存模型】库存行不带库位/容器维度：明细位置留空，移位实际改的是托盘装载明细的位置
            ContainerCode = "",
            LocationId = 0,
            TargetLocationId = input.TargetLocationId,
            Qty = input.Qty
        };
        var order = new WmsMovementOrder
        {
            OrderNo = await GenerateOrderNoAsync(),
            Type = input.Type,
            WarehouseId = inv.WarehouseId,
            Status = WmsMovementStatusEnum.Finished,
            Remark = input.Remark,
            Details = new() { detail }
        };
        return (order, detail);
    }

    #region 内部实现

    /// <summary>统一事务模板：开事务 → 执行 → 提交；异常回滚并重抛，保证单据/库存/明细同生共死</summary>
    private async Task<T> ExecuteInTransactionAsync<T>(Func<Task<T>> action)
    {
        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            var result = await action();
            db.Ado.CommitTran();
            return result;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    /// <summary>单号留空时按编码规则生成，手工传入的保留</summary>
    private async Task FillOrderNoAsync(WmsMovementOrder entity)
    {
        if (string.IsNullOrWhiteSpace(entity.OrderNo))
            entity.OrderNo = await GenerateOrderNoAsync();
    }

    /// <summary>
    /// 库存操作单取号：统一走查重取号，撞到已落库单号时自动跳号，避免业务事务回滚后旧号回退导致重号。
    /// </summary>
    private Task<string> GenerateOrderNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.MovementOrder,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(o => o.OrderNo == code));

    /// <summary>
    /// 【策略分发】按操作类型把明细交给 WmsStockService 对应的方法执行。
    /// 新增一种库存操作时，只需在这里加一个 case，不需要改库存逻辑本身。
    /// </summary>
    private async Task ExecuteAsync(WmsMovementOrder order, WmsMovementOrderDetail detail)
    {
        // ① 组装统一库存变更入参（各操作共用）
        var biz = BuildStockChangeInput(order, detail);

        // ② 按类型分发到对应库存入口；新增操作只加一个 case，不改库存逻辑
        switch (order.Type)
        {
            case WmsMovementTypeEnum.Move:
            case WmsMovementTypeEnum.Transfer:
                await ExecuteMoveAsync(order, detail, biz);
                break;
            case WmsMovementTypeEnum.Freeze:
                await _stock.FreezeAsync(biz with { OperType = WmsStockOperTypeEnum.Freeze });
                break;
            case WmsMovementTypeEnum.Unfreeze:
                await _stock.UnfreezeAsync(biz with { OperType = WmsStockOperTypeEnum.Unfreeze });
                break;
            case WmsMovementTypeEnum.Adjust:
                await ExecuteAdjustAsync(order, detail, biz);
                break;
            default:
                throw Oops.Oh("不支持的库存操作类型");
        }
    }

    /// <summary>组装统一库存变更入参（单据头 + 明细行 → 库存服务入参）</summary>
    private static WmsStockChangeInput BuildStockChangeInput(WmsMovementOrder order, WmsMovementOrderDetail detail) => new()
    {
        WarehouseId = order.WarehouseId,
        LocationId = detail.LocationId,
        SkuId = detail.SkuId,
        BatchNo = detail.BatchNo,
        ContainerCode = detail.ContainerCode,
        Qty = detail.Qty,
        BizType = "库存操作",
        BizId = order.Id,
        BizNo = order.OrderNo,
        Remark = detail.Remark ?? order.Remark
    };

    /// <summary>移库/调拨：校验目标 → 推导源位 → 库存流水 → 同步装载 → 登记任务轨迹</summary>
    private async Task ExecuteMoveAsync(WmsMovementOrder order, WmsMovementOrderDetail detail, WmsStockChangeInput biz)
    {
        // ① 校验目标库位必填
        if (detail.TargetLocationId == null || detail.TargetLocationId <= 0) throw Oops.Oh("移库必须指定目标库位");

        // ② 源库位缺省（台账快捷移位）→ 从装载明细推导唯一源库位（统计行无库位维度）
        if (detail.LocationId <= 0)
            detail.LocationId = await ResolveSourceLocationAsync(order.WarehouseId, detail.SkuId, detail.BatchNo);

        // ③ 兜底校验：源=目标等于原地搬运，净变化为零却写误导性流水和无效任务
        if (detail.TargetLocationId == detail.LocationId) throw Oops.Oh("源库位与目标库位不能相同");

        // ④ 统一库存入口落 delta=0 流水
        await _stock.MoveAsync(new WmsStockMoveInput
        {
            WarehouseId = order.WarehouseId,
            FromLocationId = detail.LocationId,
            FromLocationCode = await GetLocationCodeAsync(detail.LocationId),
            ToLocationId = detail.TargetLocationId.Value,
            ToLocationCode = await GetLocationCodeAsync(detail.TargetLocationId.Value),
            SkuId = detail.SkuId,
            BatchNo = detail.BatchNo,
            ContainerCode = detail.ContainerCode,
            Qty = detail.Qty,
            BizType = biz.BizType,
            BizId = biz.BizId,
            BizNo = biz.BizNo
        });

        // ⑤ 【单源头】实物位置由装载明细搬、搬空的托盘跟随
        await SyncContentMoveAsync(order, detail);

        // ⑥ 登记任务轨迹：本单创建即执行，任务直接以 Done 落痕，供任务中心审计
        await _taskCenter.CreateMoveTaskAsync(order.WarehouseId, detail.LocationId, detail.TargetLocationId.Value,
            detail.SkuId, detail.Qty, detail.BatchNo, detail.ContainerCode, order.Id,
            finished: true);
    }

    /// <summary>损益调整：库存服务算差额写流水，能唯一定位装载行时同步改数并回写统计</summary>
    private async Task ExecuteAdjustAsync(WmsMovementOrder order, WmsMovementOrderDetail detail, WmsStockChangeInput biz)
    {
        // ① Qty 表示调整后的目标数量，差额由库存服务自动算并写流水
        await _stock.AdjustAsync(biz with { OperType = WmsStockOperTypeEnum.Adjust }, detail.Qty);
        // ② 【单源头】能唯一定位装载明细时同步改数并回写统计；圈不出来（散货/多库位分布）只留统计账
        await SyncContentAdjustAsync(order, detail);
    }

    private async Task<string> GetLocationCodeAsync(long locationId)
        => (await _locationRep.GetByIdAsync(locationId))?.Code ?? "";

    /// <summary>
    /// 源库位缺省（台账快捷移位）→ 从装载明细推导：该「物料+批次」的在库装载行只落在一个
    /// 且属于本仓库的库位上才能定位；散货无装载明细 / 多库位分布 → 明确报错（统计行没有库位维度，
    /// 圈不出实物位置，必须在移库单里指定源库位）。
    /// </summary>
    private async Task<long> ResolveSourceLocationAsync(long warehouseId, long skuId, string? batchNo)
    {
        var rows = await _contentRep.AsQueryable().Includes(c => c.Batch)
            .Where(c => c.SkuId == skuId && c.LocationId != null
                     && c.Quantity > 0 && c.Status != WmsContainerContentStatusEnum.Cleared)
            .ToListAsync();
        if (!string.IsNullOrWhiteSpace(batchNo))
            rows = rows.Where(c => (c.Batch?.BatchNo ?? "") == batchNo).ToList();
        else
            rows = rows.Where(c => c.BatchId == null).ToList();

        var locIds = rows.Select(c => c.LocationId!.Value).Distinct().ToList();
        if (locIds.Count > 0)
        {
            // 圈仓库：content 无仓库列，经所属库位过滤（只保留本仓库的库位）
            locIds = await _locationRep.AsQueryable()
                .Where(l => locIds.Contains(l.Id) && l.WarehouseId == warehouseId)
                .Select(l => l.Id).ToListAsync();
        }

        if (locIds.Count == 1) return locIds[0];
        throw Oops.Oh(locIds.Count == 0
            ? "该物料/批次没有装载明细（圈不出实物库位），请在移库单中指定源库位"
            : "该物料/批次分布在多个库位，请在移库单中指定源库位");
    }

    /// <summary>
    /// 移库同步装载明细（单源头）：源库位该「物料+批次（+容器）」的在库行按明细数量搬到目标库位，
    /// 搬空的容器跟随到目标（目标已有托盘则防撞跳过）。统计不参与数量变化（MoveAsync 已落流水）；
    /// 无装载明细（散货）→ 静默跳过。
    /// </summary>
    private async Task SyncContentMoveAsync(WmsMovementOrder order, WmsMovementOrderDetail detail)
    {
        var fromId = detail.LocationId;
        var toId = detail.TargetLocationId!.Value;

        var rows = await LoadMoveRowsAsync(detail, fromId);
        if (rows.Count == 0) return;

        var touched = await MoveRowsAsync(order, detail, rows, toId);
        await FollowContainersAsync(touched, fromId, toId);
    }

    /// <summary>查源库位在库装载行，按批次/容器收口（容器码、批次号在关联表上，内存过滤）</summary>
    private async Task<List<WmsContainerContent>> LoadMoveRowsAsync(WmsMovementOrderDetail detail, long fromId)
    {
        var rows = await _contentRep.AsQueryable().Includes(c => c.Container).Includes(c => c.Batch)
            .Where(c => c.SkuId == detail.SkuId && c.LocationId == fromId
                     && c.Quantity > 0 && c.Status != WmsContainerContentStatusEnum.Cleared)
            .ToListAsync();
        if (!string.IsNullOrWhiteSpace(detail.BatchNo))
            rows = rows.Where(c => (c.Batch?.BatchNo ?? "") == detail.BatchNo).ToList();
        else
            rows = rows.Where(c => c.BatchId == null).ToList();
        if (!string.IsNullOrWhiteSpace(detail.ContainerCode))
            rows = rows.Where(c => c.Container?.Code == detail.ContainerCode).ToList();
        return rows;
    }

    /// <summary>按明细数量逐行搬：数量切分后逐行落库，返回被触碰的容器供后续跟随</summary>
    private async Task<HashSet<long>> MoveRowsAsync(WmsMovementOrder order, WmsMovementOrderDetail detail,
        List<WmsContainerContent> rows, long toId)
    {
        var remaining = detail.Qty;
        var touched = new HashSet<long>();
        foreach (var row in rows)
        {
            if (remaining <= 0) break;
            var take = Math.Min(remaining, row.Quantity);
            await MoveOneRowAsync(order, row, toId, take);
            remaining -= take;
            touched.Add(row.ContainerId);
        }
        return touched;
    }

    /// <summary>单行搬：整行改库位；部分搬运源行减量、目标库位补行（同容器，货卸目标托盘留源）</summary>
    private async Task MoveOneRowAsync(WmsMovementOrder order, WmsContainerContent row, long toId, decimal take)
    {
        if (take >= row.Quantity)
        {
            await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent { LocationId = toId })
                .Where(c => c.Id == row.Id)
                .ExecuteCommandAsync();
        }
        else
        {
            await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent { Quantity = row.Quantity - take })
                .Where(c => c.Id == row.Id)
                .ExecuteCommandAsync();
            await _contentRep.InsertAsync(new WmsContainerContent
            {
                ContainerId = row.ContainerId,
                LocationId = toId,
                SkuId = row.SkuId,
                BatchId = row.BatchId,
                Quantity = take,
                QualityStatus = row.QualityStatus,
                SourceOrderNo = order.OrderNo,
                Status = WmsContainerContentStatusEnum.InStock,
                Unit = row.Unit
            });
        }
    }

    /// <summary>源库位搬空的容器跟随到目标（目标已有托盘跳过），容器剩余装载行一并落到目标库位</summary>
    private async Task FollowContainersAsync(HashSet<long> containerIds, long fromId, long toId)
    {
        // ① 目标已有托盘则跳过跟随（防撞托）
        if (await _containerRep.IsAnyAsync(c => c.CurrentLocationId == toId)) return;
        var to = await _locationRep.GetByIdAsync(toId);
        if (to == null) return;

        // ② 逐个容器：搬空才跟随，把容器与其剩余装载行一并落到目标
        foreach (var cid in containerIds)
            await FollowOneContainerAsync(cid, fromId, to);
    }

    /// <summary>单容器跟随：源位已无在库装载行时改容器位置并同步剩余装载行</summary>
    private async Task FollowOneContainerAsync(long containerId, long fromId, WmsLocation to)
    {
        var hasRest = await _contentRep.AsQueryable()
            .AnyAsync(i => i.ContainerId == containerId && i.LocationId == fromId && i.Quantity > 0
                        && i.Status != WmsContainerContentStatusEnum.Cleared);
        if (hasRest) return;

        // ① 容器改位（PreLocation 留痕，归属同步为目标库位仓库）
        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer
            {
                PreLocationId = fromId,
                CurrentLocationId = to.Id,
                LocationCode = to.Code,
                WarehouseId = to.WarehouseId
            })
            .Where(c => c.Id == containerId)
            .ExecuteCommandAsync();

        // ② 容器内剩余装载行（清空/零量行）一并落到目标
        await _contentRep.AsUpdateable()
            .SetColumns(c => new WmsContainerContent { LocationId = to.Id })
            .Where(c => c.ContainerId == containerId && c.LocationId == fromId)
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 损益调整同步装载明细（单源头）：能唯一定位装载行时改数（0 → 置「已清空」），
    /// 重算容器合计并以装载明细回写统计行；散货/多库位多托分布圈不出唯一行 → 不动装载明细
    /// （统计由 AdjustAsync 留痕，实物差异由盘点修正）。
    /// </summary>
    private async Task SyncContentAdjustAsync(WmsMovementOrder order, WmsMovementOrderDetail detail)
    {
        var row = await FindUniqueContentRowAsync(detail);
        if (row == null) return;

        await SetContentQtyAsync(row.Id, detail.Qty);
        await RefreshContainerQtyAsync(row.ContainerId);
        // 批次口径取行自身的 BatchId，与统计维度一致
        await _stock.EnsureInventoryRowFromContentAsync(order.WarehouseId, detail.SkuId, row.BatchId, detail.BatchNo ?? "");
    }

    /// <summary>圈唯一装载行：明细带库位先按库位收口，再按批次/容器过滤；0 行或 &gt;1 行返回 null</summary>
    private async Task<WmsContainerContent?> FindUniqueContentRowAsync(WmsMovementOrderDetail detail)
    {
        var rows = await _contentRep.AsQueryable().Includes(c => c.Batch).Includes(c => c.Container)
            .Where(c => c.SkuId == detail.SkuId && c.Status != WmsContainerContentStatusEnum.Cleared)
            .ToListAsync();
        if (detail.LocationId > 0) rows = rows.Where(c => c.LocationId == detail.LocationId).ToList();
        if (!string.IsNullOrWhiteSpace(detail.BatchNo))
            rows = rows.Where(c => (c.Batch?.BatchNo ?? "") == detail.BatchNo).ToList();
        else
            rows = rows.Where(c => c.BatchId == null).ToList();
        if (!string.IsNullOrWhiteSpace(detail.ContainerCode))
            rows = rows.Where(c => c.Container?.Code == detail.ContainerCode).ToList();
        return rows.Count == 1 ? rows[0] : null; // 0=散货无明细；>1=圈不出唯一行
    }

    /// <summary>装载行改为目标数：0 置「已清空」，否则回到在库</summary>
    private async Task SetContentQtyAsync(long contentId, decimal target) =>
        await _contentRep.AsUpdateable()
            .SetColumns(c => new WmsContainerContent
            {
                Quantity = target,
                Status = target > 0 ? WmsContainerContentStatusEnum.InStock : WmsContainerContentStatusEnum.Cleared
            })
            .Where(c => c.Id == contentId)
            .ExecuteCommandAsync();

    /// <summary>容器装载合计以装载明细为准重算（入库上限校验口径）</summary>
    private async Task RefreshContainerQtyAsync(long containerId)
    {
        var total = await _contentRep.AsQueryable().Where(c => c.ContainerId == containerId).SumAsync(c => c.Quantity);
        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer { CurrentUnitQty = total })
            .Where(c => c.Id == containerId)
            .ExecuteCommandAsync();
    }

    #endregion 内部实现
}
