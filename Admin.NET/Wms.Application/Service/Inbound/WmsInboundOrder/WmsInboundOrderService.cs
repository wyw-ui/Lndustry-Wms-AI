namespace Wms.Application;

/// <summary>
/// 入库单服务（原型：入库管理 → 入库单）
///
/// 【单据流转】
///   待收货 ──开始收货──▶ 收货中 ──提交收货──▶ 待质检 ──质检合格──▶ 待上架
///                                    └─免检─┘                          │
///                              待上架 ──上架策略分配──▶ 上架中 ──确认上架──▶ 已完成
///
/// 【库存入账时机】提交收货时按「仓库+物料+批次」入账（不指定库位，流水 LocationId=0）；
///   有暂存库位的历史单据在确认上架时补一条移库流水，新模型下移库不改变库存总量。
/// 【收货只建单据数据】不校验收货暂存位是否存在，免检直接建上架任务、需质检建质检单；
///   容器/目标库位由「上架任务 → 上架策略」按默认或切换后的策略 + 容器承载统一分配。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsInboundOrderService : WmsCrudService<WmsInboundOrder, WmsInboundOrderPageInput, WmsInboundOrderPageVo>
{
    private readonly SqlSugarRepository<WmsInboundOrderDetail> _detailRep;
    private readonly SqlSugarRepository<WmsQcOrder> _qcRep;
    private readonly SqlSugarRepository<WmsQcOrderDetail> _qcDetailRep;
    private readonly SqlSugarRepository<WmsPutawayTask> _taskRep;
    private readonly SqlSugarRepository<WmsPutawayTaskDetail> _taskDetailRep;
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    // 收货落装载明细：实物收进暂存位时按「容器+物料+批次」写 wms_container_content（库存单源头，见 SyncReceiveContentAsync）
    private readonly SqlSugarRepository<WmsContainer> _containerRep;
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    private readonly SqlSugarRepository<WmsBatch> _batchRep;
    private readonly WmsStockService _stock;
    private readonly WmsTaskService _taskCenter;
    private readonly WmsEncodingRuleService _encodingRuleService;
    private readonly WmsBatchService _batchService; // 明细批次号按物料批次开关解析（方案 A：非批次允许空批次）
    private readonly WmsInventorySnService _snService; // 收货登记序列号台账（SN 物料实收逐件登记）
    private readonly WmsStrategyDispatcher _dispatcher; // 上架库位推荐：WMS通用策略表策略模式分发（见 RecommendPutawayTargets）

    public WmsInboundOrderService(SqlSugarRepository<WmsInboundOrder> rep,
        SqlSugarRepository<WmsInboundOrderDetail> detailRep,
        SqlSugarRepository<WmsQcOrder> qcRep,
        SqlSugarRepository<WmsQcOrderDetail> qcDetailRep,
        SqlSugarRepository<WmsPutawayTask> taskRep,
        SqlSugarRepository<WmsPutawayTaskDetail> taskDetailRep,
        SqlSugarRepository<WmsLocation> locationRep,
        SqlSugarRepository<WmsContainer> containerRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        SqlSugarRepository<WmsBatch> batchRep,
        WmsStockService stock,
        WmsTaskService taskCenter,
        WmsEncodingRuleService encodingRuleService,
        WmsBatchService batchService,
        WmsInventorySnService snService,
        WmsStrategyDispatcher dispatcher) : base(rep)
    {
        _detailRep = detailRep;
        _qcRep = qcRep;
        _qcDetailRep = qcDetailRep;
        _taskRep = taskRep;
        _taskDetailRep = taskDetailRep;
        _locationRep = locationRep;
        _containerRep = containerRep;
        _contentRep = contentRep;
        _batchRep = batchRep;
        _stock = stock;
        _taskCenter = taskCenter;
        _encodingRuleService = encodingRuleService;
        _batchService = batchService;
        _snService = snService;
        _dispatcher = dispatcher;
    }

    /// <summary>查询条件：单号 / 入库类型 / 状态 / 仓库 / 收货员</summary>
    protected override ISugarQueryable<WmsInboundOrder> ApplyFilter(ISugarQueryable<WmsInboundOrder> query, WmsInboundOrderPageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.OrderNo.Contains(input.Keyword) || u.ReserveNo.Contains(input.Keyword))
            .WhereIF(input.Type != null, u => u.Type == input.Type)
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>详情：额外加载明细行（带物料信息）</summary>
    public override async Task<WmsInboundOrderPageVo> GetDetail([FromQuery] long id) => (await LoadWithDetailsAsync(id)).Adapt<WmsInboundOrderPageVo>();

    /// <summary>业务内部复用：加载带明细的实体（写操作直接操作实体，不走 Vo）</summary>
    private async Task<WmsInboundOrder> LoadWithDetailsAsync(long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("入库单不存在");
        order.Details = await _detailRep.AsQueryable().Where(d => d.OrderId == id).Includes(d => d.Sku).ToListAsync();
        return order;
    }

    /// <summary>
    /// 【库位看板 · 入库发起】建「待上架」入库单 + 「上架中」上架任务：
    /// 看板发起入库即视为已收货（RecvQty = 入库数量），但库存总账不在这里入——
    /// 由库位设备任务完成时统一 InAsync 入账，随后回写上架任务/入库单为已完成。
    /// 返回上架任务Id及其明细Id顺序：前者关联库位设备任务（RelatedTaskId），后者写入设备明细 OrderDetailId，
    /// 使详情状态按真实明细Id定位，不再依赖 SKU/批次/库位业务键猜测。
    /// </summary>
    internal async Task<(WmsInboundOrder Order, long PutawayTaskId, List<long> PutawayDetailIds)> CreateBoardInboundAsync(
        long warehouseId, long locationId, string locationCode, List<LocationInOutDetailInput> details,
        string containerCode, string remark)
    {
        var order = await InsertQuickOrderAsync(warehouseId, locationId, details, containerCode, remark,
            WmsInboundOrderStatusEnum.WaitingPutaway, null);

        var putaway = new WmsPutawayTask
        {
            OrderNo = await GeneratePutawayTaskNoAsync(),
            InboundOrderId = order.Id,
            InboundOrderNo = order.OrderNo,
            WarehouseId = warehouseId,
            Status = WmsPutawayStatusEnum.Doing, // 看板发起即上架中：设备任务已在同事务内创建
            Remark = "库位看板快捷入库（设备任务完成后闭环）"
        };
        await _taskRep.InsertAsync(putaway);

        var rows = order.Details.Select(d => new WmsPutawayTaskDetail
        {
            TaskId = putaway.Id,
            SkuId = d.SkuId,
            BatchNo = d.BatchNo ?? "",
            ContainerCode = containerCode ?? "",
            Qty = d.ExpectQty,
            FromLocationId = 0,
            ToLocationId = locationId,
            ToLocationCode = locationCode,
            Remark = "库位看板快捷入库"
        }).ToList();
        if (rows.Count > 0) await _taskDetailRep.Context.Insertable(rows).ExecuteCommandAsync();

        // ① 明细Id 与 order.Details / rows 顺序一致，供设备任务明细写 OrderDetailId；
        //    SqlSugar 未回填雪花Id时按任务Id回查，避免依赖批量插入的回填行为。
        var putawayDetailIds = rows.Select(r => r.Id).Where(id => id > 0).ToList();
        if (putawayDetailIds.Count != rows.Count)
            putawayDetailIds = await _taskDetailRep.AsQueryable()
                .Where(d => d.TaskId == putaway.Id)
                .OrderBy(d => d.Id)
                .Select(d => d.Id)
                .ToListAsync();

        return (order, putaway.Id, putawayDetailIds);
    }

    /// <summary>入库单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GenerateOrderNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.InboundOrder,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(o => o.OrderNo == code));

    /// <summary>上架任务单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GeneratePutawayTaskNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.PutawayTask,
            code => _taskRep.AsQueryable().ClearFilter().AnyAsync(t => t.OrderNo == code));

    /// <summary>质检单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GenerateQcOrderNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.QcOrder,
            code => _qcRep.AsQueryable().ClearFilter().AnyAsync(q => q.OrderNo == code));

    /// <summary>建快捷入库单头 + 明细（单据状态与完成时间由调用方按业务流程指定）</summary>
    private async Task<WmsInboundOrder> InsertQuickOrderAsync(long warehouseId, long locationId,
        List<LocationInOutDetailInput> details, string containerCode, string remark,
        WmsInboundOrderStatusEnum status, DateTime? finishTime)
    {
        if (details == null || details.Count == 0) throw Oops.Oh("入库明细不能为空");
        var order = new WmsInboundOrder
        {
            // 单号统一走查重取号助手，软删行占号也自动跳过
            OrderNo = await GenerateOrderNoAsync(),
            Type = WmsInboundTypeEnum.Other,
            MerchantName = "库位看板快捷入库",
            WarehouseId = warehouseId,
            NeedQc = false, // 快捷入库免检
            Status = status,
            FinishTime = finishTime,
            Remark = remark
        };
        await Rep.InsertAsync(order);

        // 多规格明细：一行一个物料；批次按物料开关解析（启用则生成/建档，未启用允许空批次），见 WmsBatchService.ResolveInboundBatchNoAsync
        var batchFlags = await _batchService.GetBatchManageMapAsync(details.Select(d => d.SkuId));
        var snFlags = await _snService.GetSnManageMapAsync(details.Select(d => d.SkuId));
        if (details.Any(d => snFlags.GetValueOrDefault(d.SkuId)))
            throw Oops.Oh("快捷入库没有序列号录入入口，SN 物料请通过入库单收货逐件登记序列号");

        foreach (var d in details)
        {
            order.Details.Add(new WmsInboundOrderDetail
            {
                OrderId = order.Id,
                SkuId = d.SkuId,
                ExpectQty = d.Qty,
                RecvQty = d.Qty, // 看板直达货位：应收 = 实收 = 入库数量（免收货录入）
                BatchNo = await _batchService.ResolveInboundBatchNoAsync(
                    warehouseId, d.SkuId, d.BatchNo, batchFlags.GetValueOrDefault(d.SkuId, true)),
                ContainerCode = containerCode ?? "",
                SourceLocationId = locationId, // 货直接落指定库位
                Remark = "库位看板快捷入库"
            });
        }
        await _detailRep.Context.Insertable(order.Details).ExecuteCommandAsync();
        return order;
    }

    /// <summary>新增入库单 + 明细（手工建单场景，如无预约直接到货）</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增入库单")]
    public override async Task<long> Add(WmsInboundOrder entity)
    {
        CheckDetails(entity.Details);

        // 单号新建默认不填（前端无单号输入框），留空时按编码规则自动生成；手工传入的保留
        if (string.IsNullOrWhiteSpace(entity.OrderNo))
            entity.OrderNo = await GenerateOrderNoAsync();
        entity.Status = WmsInboundOrderStatusEnum.WaitingReceive;
        await Rep.InsertAsync(entity);
        await InsertDetailsAsync(entity);
        return entity.Id;
    }

    /// <summary>编辑入库单：仅「待收货」状态可改，明细整单重写。
    /// 状态/单号以库内为准锁死，防止客户端借编辑接口把单据改到任意状态；
    /// 明细重写后同步把新的生产/有效期写回对应批次主数据；四步写入放同一事务。</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑入库单")]
    public override async Task<bool> Update(WmsInboundOrder entity)
    {
        var old = await Rep.GetByIdAsync(entity.Id) ?? throw Oops.Oh("入库单不存在");
        if (old.Status != WmsInboundOrderStatusEnum.WaitingReceive) throw Oops.Oh("只有待收货状态的入库单可以编辑");

        CheckDetails(entity.Details);
        entity.OrderNo = old.OrderNo;
        entity.Status = old.Status; // 不可经编辑接口篡改状态

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            await Rep.AsUpdateable(entity).IgnoreColumns(true).ExecuteCommandAsync();

            await _detailRep.DeleteAsync(d => d.OrderId == entity.Id);
            await InsertDetailsAsync(entity);
            await SyncBatchDatesAsync(entity); // 明细生产/有效期改动同步到批次主数据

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
    /// 删除入库单：仅「已取消」或「从未收过货的待收货」可删。
    /// 已收货的单据删掉后，暂存位里的库存就成了无主账（流水指向一张看不见的单据），必须先走「取消入库单」回冲。
    /// </summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除入库单")]
    public override async Task<bool> Delete([FromQuery] long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("入库单不存在");

        if (order.Status == WmsInboundOrderStatusEnum.Canceled) return await base.Delete(id);

        if (order.Status == WmsInboundOrderStatusEnum.WaitingReceive)
        {
            var hasRecv = await _detailRep.IsAnyAsync(d => d.OrderId == id && d.RecvQty > 0);
            if (!hasRecv) return await base.Delete(id);
            throw Oops.Oh("该入库单已录入实收数量，请先「取消入库单」回冲库存后再删除");
        }

        throw Oops.Oh("只有已取消或未收货的入库单可以删除");
    }

    /// <summary>分配收货员（原型：入库单「分配收货员」按钮）</summary>
    [ApiDescriptionSettings(Name = "Assign"), HttpPost]
    [DisplayName("分配收货员")]
    public async Task<bool> Assign(AssignInput input)
    {
        return await Rep.AsUpdateable()
            .SetColumns(u => new WmsInboundOrder { ReceiverUserId = input.UserId, ReceiverUserName = input.UserName })
            .Where(u => u.Id == input.Id)
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>
    /// 提交收货：回写实收/批次并按「仓库+物料+批次」入账，然后【只创建单据数据】。
    ///
    /// 【不校验库位】不再要求「收货暂存位」存在：库存按仓库维度统计（见 WmsStockService.GetOrCreateAsync），
    ///   流水 LocationId 传 0 即可；源库位留空，上架库位由「上架任务 → 上架策略」推荐。
    /// 【按 NeedQc 分流】免检 → 直接创建上架任务，单据流转「待上架」；
    ///   需质检 → 创建质检单（出现在质检管理列表），单据流转「待质检」，质检合格后再由
    ///   WmsQcOrderService.Submit 生成上架任务。容器编码 / 目标库位均不在收货环节生成。
    /// 【防重复提交】同一明细行合并累加；并发靠结尾条件流转拦截，后到者受影响 0 行 → 整体回滚。
    /// 【防超收 / 防幽灵收货】实收不能大于应收；全部为 0 直接拒绝。
    /// </summary>
    [ApiDescriptionSettings(Name = "Receive"), HttpPost]
    [DisplayName("提交收货")]
    public async Task<bool> Receive(ReceiveInput input)
    {
        var order = await LoadWithDetailsAsync(input.Id);
        if (order.Status is not (WmsInboundOrderStatusEnum.WaitingReceive or WmsInboundOrderStatusEnum.Receiving))
            throw Oops.Oh("当前状态不允许收货");

        if (input.Details == null || input.Details.Count == 0) throw Oops.Oh("请填写实收数量");

        // ① 同一明细行的多段提交合并累加（后段覆盖批次号），避免重复行各记一次账
        var mergedItems = new Dictionary<long, ReceiveDetailInput>();
        foreach (var item in input.Details)
        {
            if (item.RecvQty < 0) throw Oops.Oh("实收数量不能为负数");
            if (mergedItems.TryGetValue(item.DetailId, out var prev))
            {
                prev.RecvQty += item.RecvQty;
                if (!string.IsNullOrWhiteSpace(item.BatchNo)) prev.BatchNo = item.BatchNo;
                if (item.SnCodes is { Count: > 0 }) prev.SnCodes.AddRange(item.SnCodes);
            }
            else mergedItems[item.DetailId] = item;
        }

        var detailMap = order.Details.ToDictionary(d => d.Id);
        var batchFlags = await _batchService.GetBatchManageMapAsync(order.Details.Select(d => d.SkuId));
        var hasReceivedAny = false;
        // 需质检：只建质检单进「待质检」；免检：只建上架任务进「待上架」
        var targetStatus = order.NeedQc
            ? WmsInboundOrderStatusEnum.WaitingQc
            : WmsInboundOrderStatusEnum.WaitingPutaway;

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            // ② 逐行回写实收/批次并入账（不指定库位，库存不依赖库位主数据）
            foreach (var item in mergedItems.Values)
            {
                if (!detailMap.TryGetValue(item.DetailId, out var detail)) throw Oops.Oh($"明细行 {item.DetailId} 不存在");
                if (item.RecvQty > detail.ExpectQty)
                    throw Oops.Oh($"物料行实收数量 {item.RecvQty} 不能大于应收数量 {detail.ExpectQty}");

                detail.RecvQty = item.RecvQty;
                detail.BatchNo = string.IsNullOrWhiteSpace(item.BatchNo) ? detail.BatchNo : item.BatchNo;
                // 批次按物料开关解析：启用批次必生成/建档，非批次物料允许空批次（方案 A）
                detail.BatchNo = await _batchService.ResolveInboundBatchNoAsync(order.WarehouseId, detail.SkuId,
                    detail.BatchNo, batchFlags.GetValueOrDefault(detail.SkuId, true),
                    detail.ProductionDate, detail.ExpireDate);

                if (detail.RecvQty <= 0) continue; // 实收 0 视为未到货，不入账、不进单据明细
                hasReceivedAny = true;

                // SN 物料：实收逐件登记序列号（数量必须与实收一致，重复/已登记直接拦截，随本事务回滚）
                await _snService.RegisterInboundAsync(order, detail, item.SnCodes);

                await _stock.InAsync(new WmsStockChangeInput
                {
                    WarehouseId = order.WarehouseId,
                    LocationId = 0,
                    SkuId = detail.SkuId,
                    BatchNo = detail.BatchNo,
                    Qty = detail.RecvQty,
                    OperType = GetInOperType(order.Type),
                    BizType = "入库",
                    BizId = order.Id,
                    BizNo = order.OrderNo,
                    Remark = "收货入库（库位待上架策略分配）"
                });
            }

            if (!hasReceivedAny) throw Oops.Oh("所有明细的实收数量均为 0，请填写实际收货数量");
            await _detailRep.Context.Updateable(order.Details).ExecuteCommandAsync();

            // ③ 按 NeedQc 只创建单据数据（目标库位留空，等「上架策略」分配）
            if (order.NeedQc)
            {
                // 防重：已有未作废的质检单则不再重建，避免双份送检
                if (!await _qcRep.IsAnyAsync(q => q.InboundOrderId == order.Id && q.Status != WmsQcStatusEnum.Canceled))
                    await CreateQcOrderAsync(order);
            }
            else
            {
                await CreatePutawayTaskAsync(order);
            }

            // ④ 条件流转：并发重复提交时后到者受影响 0 行 → 整体回滚
            var flowAffected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsInboundOrder { Status = targetStatus, ReceiveTime = DateTime.Now })
                .Where(u => u.Id == order.Id
                    && (u.Status == WmsInboundOrderStatusEnum.WaitingReceive || u.Status == WmsInboundOrderStatusEnum.Receiving))
                .ExecuteCommandAsync();
            if (flowAffected == 0) throw Oops.Oh("入库单已被其他收货请求处理，请勿重复提交");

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
    /// 入库上架目标库位推荐（免检收货提交前的弹框，只读预览不写库）：
    ///   按「WMS通用策略表」入库策略（type=2）经策略模式字典分发排序，为每个未收明细行返回
    ///   前 topN 个候选目标库位；前端弹框确认后再提交收货，选定值写进 ReceiveDetailInput.PutawayLocationId。
    ///   需质检单据在质检合格后再走上架（本弹框仅接免检收货链路）。
    /// 【为什么把查询提到循环外】原实现循环内逐行调推荐：每行都要两次策略查询（仓库+全局模板）
    ///   + 整仓可推荐库位全表查询（+ 占用快照查询），N 行明细 ≈ 3N 条 SQL；同批明细的策略与库位池相同，
    ///   故改为循环外 QueryPutawayLocationsAsync 查询一次 + BuildInboundContext 组装，循环内只排序取前 topN（消逐行 N+1）。
    /// </summary>
    /// <param name="orderId">入库单Id（取该单仓库与明细，逐行返回候选）</param>
    /// <param name="topN">返回前 N 个候选库位（弹框备选，默认 3）</param>
    /// <param name="strategyCode">上架策略编码（弹框「切换策略」时回传；留空 = 该仓库优先级最高的上架策略）</param>
    [ApiDescriptionSettings(Name = "RecommendPutawayTargets"), HttpGet]
    [DisplayName("推荐入库上架库位")]
    public async Task<List<WmsPutawayTargetRecommendVo>> RecommendPutawayTargets(
        [FromQuery] long orderId, [FromQuery] int topN = 3, [FromQuery] string? strategyCode = null)
    {
        var order = await LoadWithDetailsAsync(orderId);
        if (order.Status is not (WmsInboundOrderStatusEnum.WaitingReceive or WmsInboundOrderStatusEnum.Receiving))
            throw Oops.Oh("只有待收货/收货中的入库单可以推荐上架库位");

        // 逐行按「该行物料 + 收货数量」排序：合并混放、属性匹配等入库规则的排序结果与物料/数量强相关，
        // 不能所有明细共用一份候选顺序。
        // 【提到循环外 · 消逐行 N+1】原实现在循环内逐行调 RecommendLocationsAsync：每行都要
        // ResolveAsync 解析策略（仓库 + 全局模板两次查询）+ 整仓可推荐库位全表拉回 + 占用快照查询，
        // N 行明细 ≈ 3N 条 SQL；而同一批明细的策略与库位池完全相同，故改为循环外
        // QueryPutawayLocationsAsync 一次查询（解析策略 + 查询服务产出库位池/快照）+ BuildInboundContext 组装，
        // 循环内走上下文重载只做「按该行物料排序 + 取前 topN」，不再查库、不再解析策略（快照口径 = 本次弹框请求内一致）。
        // 查询与算法分离：查询服务查好可选库位 + 快照，传入门面组装上下文（循环内只排序、零查询）
        var query = await _dispatcher.QueryPutawayLocationsAsync(order.WarehouseId, strategyCode);
        var context = _dispatcher.BuildInboundContext(query);

        var rows = new List<WmsPutawayTargetRecommendVo>();
        foreach (var d in order.Details.Where(d => d.ExpectQty > 0))
        {
            var alloc = await _dispatcher.RecommendLocationsAsync(context, topN, d.SkuId, d.ExpectQty);
            if (alloc.Items.Count == 0)
                throw Oops.Oh("该仓库没有可用的上架候选库位，请检查库位状态或上架策略的库位类型限制");

            rows.Add(new WmsPutawayTargetRecommendVo
            {
                DetailId = d.Id,
                SkuId = d.SkuId,
                SkuName = d.Sku?.Name ?? "",
                ExpectQty = d.ExpectQty,
                Candidates = WmsPutawayRecommendBuilder.Build(alloc.Items, context),
                // 命中策略信息随行返回（同批相同）：前端取首行展示「当前策略」
                StrategyCode = alloc.StrategyCode,
                StrategyName = alloc.StrategyName,
                AllocationRule = alloc.AllocationRule
            });
        }

        return rows;
    }

    /// <summary>
    /// 取消入库单：「待收货 / 待质检 / 待上架」可取消。
    /// 收货已按「仓库+物料+批次」入账（不指定库位），取消必须把这部分库存退回，
    /// 否则单据作废了库存却留在系统里，越积越多形成「幽灵库存」；质检单/上架任务同步作废。
    /// 【待上架也要能取消】上架任务被撤销后单据原本会永久卡在 4（Cancel 不收、Delete 不收、无重建上架入口）。
    /// </summary>
    [ApiDescriptionSettings(Name = "Cancel"), HttpPost]
    [DisplayName("取消入库单")]
    public async Task<bool> Cancel(CancelInput input)
    {
        var order = await LoadWithDetailsAsync(input.Id);
        if (order.Status is not (WmsInboundOrderStatusEnum.WaitingReceive
            or WmsInboundOrderStatusEnum.WaitingQc
            or WmsInboundOrderStatusEnum.WaitingPutaway))
            throw Oops.Oh("当前状态不允许取消");
        var fromStatus = order.Status;

        // 待上架取消的在途护栏：该单的上架设备任务只要已下发/已完成，货就在设备上或已落位，
        // 此时回滚已收库存会账实脱钩，必须拦下（与出库作废的 EnsureXxxNotExecuting 同口径）
        if (fromStatus == WmsInboundOrderStatusEnum.WaitingPutaway)
            await _taskCenter.EnsurePutawayNotExecutingAsync(inboundOrderId: order.Id);

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            // 回滚已收货但未上架的库存：收货已不指定库位（SourceLocationId 为空），
            // 按「实收 > 0」回滚即可，LocationId 仅用于流水；历史单据指定了库位时再退装载明细。
            foreach (var detail in order.Details.Where(d => d.RecvQty > 0))
            {
                var locationId = detail.SourceLocationId ?? 0;
                await _stock.OutAsync(new WmsStockChangeInput
                {
                    WarehouseId = order.WarehouseId,
                    LocationId = locationId,
                    SkuId = detail.SkuId,
                    BatchNo = detail.BatchNo,
                    ContainerCode = detail.ContainerCode,
                    Qty = detail.RecvQty,
                    OperType = WmsStockOperTypeEnum.OtherOut,
                    BizType = "取消入库",
                    BizId = order.Id,
                    BizNo = order.OrderNo,
                    Remark = $"取消入库单，退回已收货物（原因：{input.Reason}）"
                });

                if (locationId > 0)
                    await SyncReceiveContentAsync(order.WarehouseId, locationId,
                        detail.ContainerCode, detail.SkuId, detail.BatchNo, detail.RecvQty, isIn: false);
            }

            // 收货已登记的在库序列号随取消一并删除，避免 SN 台账留下已回冲的无主件
            await _snService.RemoveByInboundOrderAsync(order.Id);

            // 未提交的质检单一并作废（含「质检中」）：只作废 Waiting 会留下可被 Submit 的质检单，
            // 提交后无条件 UpdateAsync(入库单) 会把已取消的单据「复活」并生成上架任务。
            var qcOrders = await _qcRep.AsQueryable()
                .Where(q => q.InboundOrderId == order.Id
                    && (q.Status == WmsQcStatusEnum.Waiting || q.Status == WmsQcStatusEnum.Inspecting))
                .ToListAsync();
            if (qcOrders.Count > 0)
            {
                await _qcRep.AsUpdateable()
                    .SetColumns(q => new WmsQcOrder { Status = WmsQcStatusEnum.Canceled })
                    .Where(q => q.InboundOrderId == order.Id
                        && (q.Status == WmsQcStatusEnum.Waiting || q.Status == WmsQcStatusEnum.Inspecting))
                    .ExecuteCommandAsync();
            }

            // 待上架取消：同步终止该单未完成的上架任务及任务中心镜像行，避免留下僵尸待处理任务
            if (fromStatus == WmsInboundOrderStatusEnum.WaitingPutaway)
            {
                var putaways = await _taskRep.AsQueryable()
                    .Where(t => t.InboundOrderId == order.Id
                        && (t.Status == WmsPutawayStatusEnum.Waiting || t.Status == WmsPutawayStatusEnum.Doing))
                    .ToListAsync();
                foreach (var p in putaways)
                {
                    await _taskRep.AsUpdateable()
                        .SetColumns(t => new WmsPutawayTask { Status = WmsPutawayStatusEnum.Terminated, CancelReason = input.Reason })
                        .Where(t => t.Id == p.Id)
                        .ExecuteCommandAsync();
                    p.Status = WmsPutawayStatusEnum.Terminated;
                    p.CancelReason = input.Reason;
                    await _taskCenter.SyncPutawayTaskAsync(p);
                }
            }

            order.Status = WmsInboundOrderStatusEnum.Canceled;
            order.CancelReason = input.Reason;
            await Rep.UpdateAsync(order);

            db.Ado.CommitTran();
            return true;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    #region 内部实现

    /// <summary>校验明细：至少一行、数量大于 0、同物料不允许重复添加（一单一种物料一行，重复会破坏后续收货/上架的行粒度）</summary>
    private static void CheckDetails(List<WmsInboundOrderDetail> details)
    {
        if (details == null || details.Count == 0) throw Oops.Oh("请至少添加一行物料明细");
        if (details.Any(d => d.SkuId <= 0 || d.ExpectQty <= 0)) throw Oops.Oh("明细中物料与应收数量必须填写且大于 0");
        if (details.GroupBy(d => d.SkuId).Any(g => g.Count() > 1)) throw Oops.Oh("明细中存在重复物料，请合并为一行后再保存");
    }

    /// <summary>批量写入明细（新建/整单重写共用）。
    /// 客户端带来的明细 Id 与收货进度一律丢弃：Id 由雪花重发，避免插入撞主键；
    /// RecvQty/SourceLocationId 只能由「提交收货」写入，不能随编辑请求混进来；
    /// 批次号按物料批次开关解析（启用批次才强制生成/建档，非批次物料允许空批次）。</summary>
    private async Task InsertDetailsAsync(WmsInboundOrder entity)
    {
        var batchFlags = await _batchService.GetBatchManageMapAsync(entity.Details.Select(d => d.SkuId));
        // 同「仓库+物料+批次号+效期」的多行只解析建档一次（批次主数据唯一键同维度），结果复用，
        // 避免逐行重复 IsAny/Insert；非批次物料留空批次的行本来就无需建档，保持原状。
        var resolvedBatches = new Dictionary<(long Sku, string Batch, DateTime? Prod, DateTime? Exp), string>();
        foreach (var d in entity.Details)
        {
            d.Id = 0;
            d.OrderId = entity.Id;
            d.RecvQty = 0;
            d.SourceLocationId = null;

            var isBatch = batchFlags.GetValueOrDefault(d.SkuId, true);
            if (!isBatch && string.IsNullOrWhiteSpace(d.BatchNo))
            {
                d.BatchNo = ""; // 非批次物料未填批次 → 空批次，不建档（与原 ResolveInboundBatchNoAsync 一致）
                continue;
            }

            var key = (d.SkuId, d.BatchNo ?? "", d.ProductionDate, d.ExpireDate);
            // 批次号留空时原逻辑逐行生成新号，不能复用缓存；仅「显式填了批次号」的去重建档才安全
            var canReuse = !string.IsNullOrWhiteSpace(d.BatchNo);
            string batchNo;
            if (canReuse && resolvedBatches.TryGetValue(key, out var cached))
                batchNo = cached;
            else
            {
                batchNo = await _batchService.ResolveInboundBatchNoAsync(entity.WarehouseId, d.SkuId, d.BatchNo,
                    isBatch, d.ProductionDate, d.ExpireDate);
                if (canReuse) resolvedBatches[key] = batchNo;
            }
            d.BatchNo = batchNo;
        }
        await _detailRep.Context.Insertable(entity.Details).ExecuteCommandAsync();
    }

    /// <summary>
    /// 编辑时同步批次效期：明细整单重写后，按新明细的生产/有效期覆盖对应批次主数据。
    /// 与 InsertDetailsAsync 的「首次建档写日期」互补（批次已存在时 EnsureBatchAsync 不覆盖），
    /// 保证页面上改了日期后批次档案立即一致；与编辑主流程同一事务，失败一并回滚。
    /// </summary>
    private async Task SyncBatchDatesAsync(WmsInboundOrder entity)
    {
        foreach (var d in entity.Details)
            await _batchService.SyncDatesAsync(entity.WarehouseId, d.SkuId, d.BatchNo, d.ProductionDate, d.ExpireDate);
    }

    /// <summary>按入库类型映射到库存流水类型（前后端枚举一一对应的关键映射）</summary>
    private static WmsStockOperTypeEnum GetInOperType(WmsInboundTypeEnum type) => type switch
    {
        WmsInboundTypeEnum.Purchase => WmsStockOperTypeEnum.PurchaseIn,
        WmsInboundTypeEnum.Return => WmsStockOperTypeEnum.ReturnIn,
        WmsInboundTypeEnum.Produce => WmsStockOperTypeEnum.ProduceIn,
        _ => WmsStockOperTypeEnum.OtherIn
    };

    /// <summary>
    /// 收货后创建上架任务（头 + 明细）；货的库位留空，等「上架策略」按策略 + 容器承载分配。
    /// 【改造口径】明细只带物料/批次/数量/源库位，不写容器、不写目标库位；
    ///   目标库位与「把数量分解到哪几个库位」统一由「上架任务 → 上架策略」按策略 + 容器承载分配。
    /// </summary>
    private async Task CreatePutawayTaskAsync(WmsInboundOrder order)
    {
        var task = new WmsPutawayTask
        {
            OrderNo = await GeneratePutawayTaskNoAsync(),
            InboundOrderId = order.Id,
            InboundOrderNo = order.OrderNo,
            WarehouseId = order.WarehouseId,
            Status = WmsPutawayStatusEnum.Waiting
        };
        await _taskRep.InsertAsync(task);

        var details = order.Details.Where(d => d.RecvQty > 0).Select(d => new WmsPutawayTaskDetail
        {
            TaskId = task.Id,
            SkuId = d.SkuId,
            BatchNo = d.BatchNo,
            Qty = d.RecvQty,
            FromLocationId = d.SourceLocationId ?? 0,
            // 目标库位留空（不能写 0）：等「上架策略」分配后再按库位拆分明细行
            ToLocationId = null,
            Remark = "收货生成上架任务"
        }).ToList();
        await _taskDetailRep.Context.Insertable(details).ExecuteCommandAsync();

        // 【设备任务】不在收货时创建：上架策略会按容器承载把明细拆成多行（一行一个目标库位），
        // 只有「上架确认」完成后库位与数量才确定，届时由 WmsPutawayTaskService.Complete 创建设备任务。
    }

    /// <summary>
    /// 生成质检单（一单一明细，送检数 = 实收数）：入库单勾选「需质检」时由提交收货创建，
    /// 单据出现在「质检管理」列表；质检合格由 WmsQcOrderService.Submit 生成上架任务。
    /// </summary>
    private async Task CreateQcOrderAsync(WmsInboundOrder order)
    {
        var qc = new WmsQcOrder
        {
            OrderNo = await GenerateQcOrderNoAsync(),
            InboundOrderId = order.Id,
            InboundOrderNo = order.OrderNo,
            WarehouseId = order.WarehouseId,
            Status = WmsQcStatusEnum.Waiting
        };
        await _qcRep.InsertAsync(qc);

        var qcDetails = order.Details.Where(d => d.RecvQty > 0).Select(d => new WmsQcOrderDetail
        {
            QcOrderId = qc.Id,
            InboundOrderDetailId = d.Id,
            SkuId = d.SkuId,
            BatchNo = d.BatchNo,
            SendQty = d.RecvQty,
            PassQty = 0,
            FailQty = 0
        }).ToList();
        await _qcDetailRep.Context.Insertable(qcDetails).ExecuteCommandAsync();
    }

    /// <summary>
    /// 收货/取消入库同步托盘装载明细（单源头）：收货在暂存位按「容器+物料+批次」增装载行（无行补建），
    /// 取消按量扣减（归零置「已清空」）；容器跟随落到收货库位；末尾重算容器合计并回写统计行。
    /// 【散货无托盘】容器编码为空或台账不存在 → 跳过（装载明细必须挂容器，散货只记统计账）。
    /// 【不读 wms_inventory】数量增减全部作用于装载明细，统计表只在末尾被回写。
    /// </summary>
    private async Task SyncReceiveContentAsync(long warehouseId, long locationId, string? containerCode,
        long skuId, string? batchNo, decimal qty, bool isIn)
    {
        if (locationId <= 0 || string.IsNullOrWhiteSpace(containerCode) || qty <= 0) return;

        var con = await _containerRep.GetFirstAsync(c => c.Code == containerCode);
        if (con == null) return;

        // 【跨仓抢托防护】托盘带着别仓的货被本仓收货时，旧实现只把容器整体改仓、
        // 只改命中那一行装载行的库位 → 旧仓统计漏算、同一托盘装载行分裂在两个仓库。
        // 整托跨仓必须先走「空容器调拨」，不能直接借托盘收货。
        if (isIn)
        {
            if (con.WarehouseId.HasValue && con.WarehouseId.Value != warehouseId)
                throw Oops.Oh($"托盘【{con.Code}】归属其它仓库，请先做空容器调拨后再收货");
            if (con.CurrentLocationId.HasValue && con.CurrentLocationId.Value != locationId)
            {
                var curLoc = await _locationRep.GetByIdAsync(con.CurrentLocationId.Value);
                if (curLoc != null && curLoc.WarehouseId != warehouseId)
                    throw Oops.Oh($"托盘【{con.Code}】当前位于其它仓库库位【{curLoc.Code}】，请先做空容器调拨后再收货");
            }
        }

        if (isIn && con.CurrentLocationId != locationId)
            await FollowContainerToLocationAsync(con, locationId);

        var batchId = await GetBatchIdAsync(warehouseId, skuId, batchNo);
        await ApplyContentQtyAsync(con, locationId, skuId, batchId, qty, isIn);
        await RefreshContainerQtyAsync(con.Id);
        await _stock.EnsureInventoryRowFromContentAsync(warehouseId, skuId, batchId, batchNo ?? "");
    }

    /// <summary>收货落暂存位：容器不在该库位 → 跟随货落到该库位（入库不修改 pre_location_id，
    /// 上一库位仅在出库时写入；归属=该库位仓库）</summary>
    private async Task FollowContainerToLocationAsync(WmsContainer con, long locationId)
    {
        var loc = await _locationRep.GetByIdAsync(locationId);
        var locCode = loc?.Code ?? "";
        var warehouseId = loc?.WarehouseId ?? con.WarehouseId; // 表达式树不能用 ?.，先算值再进 SetColumns
        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer
            {
                // 入库不修 pre_location_id（保持出库时记录的上一库位）
                CurrentLocationId = locationId,
                LocationCode = locCode,
                WarehouseId = warehouseId
            })
            .Where(c => c.Id == con.Id)
            .ExecuteCommandAsync();

        // 整托移动时该托盘的「全部」装载行都要跟着落位；只改本次收货命中的那一行
        // 会让同一托盘的其它物料行仍指向旧库位，按仓库汇总时漏算。
        await _contentRep.AsUpdateable()
            .SetColumns(c => new WmsContainerContent { LocationId = locationId })
            .Where(c => c.ContainerId == con.Id)
            .ExecuteCommandAsync();
    }

    /// <summary>批次号 → 批次Id（无批次号/无主数据为 null，与装载明细/统计的批次口径一致）</summary>
    private async Task<long?> GetBatchIdAsync(long warehouseId, long skuId, string? batchNo)
    {
        if (string.IsNullOrWhiteSpace(batchNo)) return null;
        var batch = await _batchRep.GetFirstAsync(b =>
            b.WarehouseId == warehouseId && b.SkuId == skuId && b.BatchNo == batchNo);
        return batch?.Id;
    }

    /// <summary>按「容器+物料+批次」增减装载行：无行且收货补建；有行增/减（归零置清空，不落负数）</summary>
    private async Task ApplyContentQtyAsync(WmsContainer con, long locationId, long skuId, long? batchId,
        decimal qty, bool isIn)
    {
        var rows = await _contentRep.AsQueryable()
            .Where(c => c.ContainerId == con.Id && c.SkuId == skuId).ToListAsync();
        // 优先批次Id精确匹配，主数据缺失时退化为唯一装载行
        var content = rows.FirstOrDefault(c => c.BatchId == batchId) ?? (rows.Count == 1 ? rows[0] : null);

        if (content == null)
        {
            if (isIn)
                await _contentRep.InsertAsync(new WmsContainerContent
                {
                    ContainerId = con.Id,
                    LocationId = locationId,
                    SkuId = skuId,
                    BatchId = batchId,
                    Quantity = qty,
                    Status = WmsContainerContentStatusEnum.InStock
                });
            return;
        }

        // 【原子增减】SQL 层直接 Quantity ± qty，避免「先读出来算完再写回去」在并发收货时丢更新。
        // 扣减带 Quantity >= qty 条件；账实漂移导致不足时归零置「已清空」，不落负数。
        if (isIn)
        {
            await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent
                {
                    Quantity = c.Quantity + qty,
                    LocationId = locationId,
                    Status = WmsContainerContentStatusEnum.InStock
                })
                .Where(c => c.Id == content.Id)
                .ExecuteCommandAsync();
            return;
        }

        var affected = await _contentRep.AsUpdateable()
            .SetColumns(c => new WmsContainerContent { Quantity = c.Quantity - qty, LocationId = locationId })
            .Where(c => c.Id == content.Id && c.Quantity >= qty)
            .ExecuteCommandAsync();
        if (affected == 0)
            await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent { Quantity = 0, LocationId = locationId })
                .Where(c => c.Id == content.Id)
                .ExecuteCommandAsync();

        await _contentRep.AsUpdateable()
            .SetColumns(c => new WmsContainerContent { Status = WmsContainerContentStatusEnum.Cleared })
            .Where(c => c.Id == content.Id && c.Quantity <= 0)
            .ExecuteCommandAsync();
        await _contentRep.AsUpdateable()
            .SetColumns(c => new WmsContainerContent { Status = WmsContainerContentStatusEnum.InStock })
            .Where(c => c.Id == content.Id && c.Quantity > 0)
            .ExecuteCommandAsync();
    }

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
