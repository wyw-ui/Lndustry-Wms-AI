﻿namespace Wms.Application;

/// <summary>
/// 质检服务（原型：入库管理 → 质检管理）
///
/// 【单据流转】
///   待质检 ──分配质检员──▶ 质检中 ──提交质检结果──▶ 已合格 / 已不合格
///
/// 【与上下游的关系】
///   上游：入库单完成收货时自动生成本单（送检数 = 实收数）
///   下游：提交质检后，合格数量生成「上架任务」；不合格数量按处理方式冻结在暂存位，等待人工处置
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsQcOrderService : WmsCrudService<WmsQcOrder, WmsQcOrderPageInput, WmsQcOrderPageVo>
{
    private readonly SqlSugarRepository<WmsQcOrderDetail> _detailRep;
    private readonly SqlSugarRepository<WmsInboundOrder> _inboundRep;
    private readonly SqlSugarRepository<WmsInboundOrderDetail> _inboundDetailRep;
    private readonly SqlSugarRepository<WmsPutawayTask> _taskRep;
    private readonly SqlSugarRepository<WmsPutawayTaskDetail> _taskDetailRep;
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    private readonly WmsStockService _stock;
    private readonly WmsEncodingRuleService _encodingRuleService;

    public WmsQcOrderService(SqlSugarRepository<WmsQcOrder> rep,
        SqlSugarRepository<WmsQcOrderDetail> detailRep,
        SqlSugarRepository<WmsInboundOrder> inboundRep,
        SqlSugarRepository<WmsInboundOrderDetail> inboundDetailRep,
        SqlSugarRepository<WmsPutawayTask> taskRep,
        SqlSugarRepository<WmsPutawayTaskDetail> taskDetailRep,
        SqlSugarRepository<WmsLocation> locationRep,
        WmsStockService stock,
        WmsEncodingRuleService encodingRuleService) : base(rep)
    {
        _detailRep = detailRep;
        _inboundRep = inboundRep;
        _inboundDetailRep = inboundDetailRep;
        _taskRep = taskRep;
        _taskDetailRep = taskDetailRep;
        _locationRep = locationRep;
        _stock = stock;
        _encodingRuleService = encodingRuleService;
    }

    /// <summary>查询条件：质检单号 / 入库单号 / 状态 / 质检员</summary>
    protected override ISugarQueryable<WmsQcOrder> ApplyFilter(ISugarQueryable<WmsQcOrder> query, WmsQcOrderPageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.OrderNo.Contains(input.Keyword) || u.InboundOrderNo.Contains(input.Keyword))
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>详情：额外加载质检明细（带物料信息）</summary>
    public override async Task<WmsQcOrderPageVo> GetDetail([FromQuery] long id) => (await LoadWithDetailsAsync(id)).Adapt<WmsQcOrderPageVo>();

    /// <summary>业务内部复用：加载带明细的实体（写操作直接操作实体，不走 Vo）</summary>
    private async Task<WmsQcOrder> LoadWithDetailsAsync(long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("质检单不存在");
        order.Details = await _detailRep.AsQueryable().Where(d => d.QcOrderId == id).Includes(d => d.Sku).ToListAsync();
        return order;
    }

    /// <summary>分配质检员</summary>
    [ApiDescriptionSettings(Name = "Assign"), HttpPost]
    [DisplayName("分配质检员")]
    public async Task<bool> Assign(AssignInput input)
    {
        return await Rep.AsUpdateable()
            .SetColumns(u => new WmsQcOrder { InspectorUserId = input.UserId, InspectorUserName = input.UserName })
            .Where(u => u.Id == input.Id)
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>开始质检：待质检 → 质检中</summary>
    [ApiDescriptionSettings(Name = "Start"), HttpPost]
    [DisplayName("开始质检")]
    public async Task<bool> Start([FromQuery] long id)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsQcOrder { Status = WmsQcStatusEnum.Inspecting })
            .Where(u => u.Id == id && u.Status == WmsQcStatusEnum.Waiting)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("只有待质检状态的质检单可以开始质检");
        return true;
    }

    /// <summary>
    /// 提交质检结果：
    ///              ① 校验 合格数 + 不合格数 = 送检数，且所有明细行必须一次性提交全
    ///              ② 合格数量 → 生成上架任务（货仍在暂存位，等待搬运到存储位）
    ///              ③ 不合格数量 → 在暂存位上冻结，等待人工处置（冻结可在库存操作里解冻/报废）
    ///              ④ 入库单状态从「待质检」流转为「待上架」
    /// 【事务】冻结库存、生成上架任务、单据流转必须同生共死，避免「货冻了但没生成任务」。
    /// 【防重复提交】条件更新收口：并发重复提交时后到者受影响 0 行 → 整体回滚，不会双份冻结/双份上架。
    /// </summary>
    [ApiDescriptionSettings(Name = "Submit"), HttpPost]
    [DisplayName("提交质检结果")]
    public async Task<bool> Submit(QcSubmitInput input)
    {
        var qc = await LoadWithDetailsAsync(input.Id);
        if (qc.Status is not (WmsQcStatusEnum.Waiting or WmsQcStatusEnum.Inspecting))
            throw Oops.Oh("当前状态不允许提交质检结果");

        if (input.Details == null || input.Details.Count == 0) throw Oops.Oh("请填写质检结果");
        if (input.Details.Select(d => d.DetailId).Distinct().Count() != input.Details.Count)
            throw Oops.Oh("提交数据中存在重复的明细行，请检查");

        // 所有明细行必须提交全：漏行的行合格/不合格数停留在 0，账面会凭空「消失」送检数
        var missing = qc.Details.Where(d => input.Details.All(i => i.DetailId != d.Id)).ToList();
        if (missing.Count > 0)
            throw Oops.Oh($"还有 {missing.Count} 行质检明细未提交结果（物料Id {missing[0].SkuId} 等），请一次性提交全部明细");

        var detailMap = qc.Details.ToDictionary(d => d.Id);
        var inbound = await _inboundRep.GetByIdAsync(qc.InboundOrderId) ?? throw Oops.Oh("关联入库单不存在");
        // 【上游状态护栏】质检提交会无条件回写入库单状态；若入库单已取消/已完成/待上架（重复提交），
        // 必须拦截，否则会把已取消单据「复活」并重复生成上架任务。
        if (inbound.Status != WmsInboundOrderStatusEnum.WaitingQc)
            throw Oops.Oh($"关联入库单当前为「{inbound.Status.GetDescription()}」，只有待质检状态可以提交质检结果");
        var inboundDetailMap = (await _inboundDetailRep.AsQueryable().Where(d => d.OrderId == inbound.Id).ToListAsync())
            .ToDictionary(d => d.Id);

        var putawayDetails = new List<WmsPutawayTaskDetail>();

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            foreach (var item in input.Details)
            {
                if (!detailMap.TryGetValue(item.DetailId, out var detail)) throw Oops.Oh($"质检明细行 {item.DetailId} 不存在");
                if (item.PassQty < 0 || item.FailQty < 0) throw Oops.Oh("合格数与不合格数不能为负");
                if (item.PassQty + item.FailQty != detail.SendQty)
                    throw Oops.Oh($"物料 {detail.SkuId} 的合格数 + 不合格数必须等于送检数 {detail.SendQty}");

                detail.PassQty = item.PassQty;
                detail.FailQty = item.FailQty;
                detail.Remark = item.Remark;

                // ① 合格数量进入上架任务（从入库单明细带出暂存位、容器）
                if (item.PassQty > 0)
                {
                    // 关联的入库单明细缺失不能静默跳过——否则货有账却永远等不到上架任务，入库单卡死在「待上架」
                    if (!inboundDetailMap.TryGetValue(detail.InboundOrderDetailId, out var inboundDetail))
                        throw Oops.Oh($"物料 {detail.SkuId} 关联的入库单明细 {detail.InboundOrderDetailId} 缺失，无法生成上架任务");

                    putawayDetails.Add(new WmsPutawayTaskDetail
                    {
                        SkuId = detail.SkuId,
                        BatchNo = detail.BatchNo,
                        ContainerCode = inboundDetail.ContainerCode,
                        Qty = item.PassQty,
                        FromLocationId = inboundDetail.SourceLocationId ?? 0,
                        Remark = "质检合格上架"
                    });
                }

                // ② 不合格数量冻结在暂存位
                if (item.FailQty > 0)
                {
                    if (!inboundDetailMap.TryGetValue(detail.InboundOrderDetailId, out var fd))
                        throw Oops.Oh($"物料 {detail.SkuId} 关联的入库单明细 {detail.InboundOrderDetailId} 缺失，无法冻结不合格品");

                    await _stock.FreezeAsync(new WmsStockChangeInput
                    {
                        WarehouseId = inbound.WarehouseId,
                        LocationId = fd.SourceLocationId ?? 0,
                        SkuId = detail.SkuId,
                        BatchNo = detail.BatchNo,
                        ContainerCode = fd.ContainerCode,
                        Qty = item.FailQty,
                        OperType = WmsStockOperTypeEnum.Freeze,
                        BizType = "质检",
                        BizId = qc.Id,
                        BizNo = qc.OrderNo,
                        Remark = $"质检不合格冻结（处理方式：{input.DefectHandle?.GetDescription() ?? "待定"}）"
                    });
                }
            }
            await _detailRep.Context.Updateable(qc.Details).ExecuteCommandAsync();

            // ③ 汇总质检单状态
            var totalSend = qc.Details.Sum(d => d.SendQty);
            var totalFail = qc.Details.Sum(d => d.FailQty);
            // 不合格数量要冻结在暂存位等待人工处置：没有处置方式就冻结，等于留下无主冻结库存
            if (totalFail > 0 && input.DefectHandle == null)
                throw Oops.Oh("存在不合格数量时必须选择不合格处理方式（冻结待处理/报废/退回供应商/让步接收）");
            qc.DefectHandle = input.DefectHandle;
            qc.QcTime = DateTime.Now;
            qc.Result = totalFail == 0 ? WmsQcResultEnum.Pass
                : totalFail == totalSend ? WmsQcResultEnum.Fail : WmsQcResultEnum.Partial;
            qc.Status = totalFail == 0 ? WmsQcStatusEnum.Passed : WmsQcStatusEnum.Failed;

            // 条件更新收口：只有质检单仍处于「待质检/质检中」才允许落结果（防并发重复提交）
            var qcAffected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsQcOrder { DefectHandle = qc.DefectHandle, QcTime = qc.QcTime, Result = qc.Result, Status = qc.Status })
                .Where(u => u.Id == qc.Id
                    && (u.Status == WmsQcStatusEnum.Waiting || u.Status == WmsQcStatusEnum.Inspecting))
                .ExecuteCommandAsync();
            if (qcAffected == 0) throw Oops.Oh("质检单已被其他提交处理，请勿重复提交");

            // ④ 有合格数量才生成上架任务
            if (putawayDetails.Count > 0)
            {
                var task = new WmsPutawayTask
                {
                    OrderNo = await GeneratePutawayTaskNoAsync(),
                    InboundOrderId = inbound.Id,
                    InboundOrderNo = inbound.OrderNo,
                    WarehouseId = inbound.WarehouseId,
                    Status = WmsPutawayStatusEnum.Waiting
                };
                await _taskRep.InsertAsync(task);

                foreach (var d in putawayDetails) d.TaskId = task.Id;
                await _taskDetailRep.Context.Insertable(putawayDetails).ExecuteCommandAsync();

                // 设备任务在上架确认完成时才按已分配库位创建（见 WmsPutawayTaskService.Complete）

                // 入库单流转到待上架
                inbound.Status = WmsInboundOrderStatusEnum.WaitingPutaway;
            }
            else
            {
                // 全部不合格：无货可上架，但冻结量与处置方式必须留痕，避免「已完成」却无人知道
                // 暂存位还压着一批待处置的冻结货（报废/退货由库存操作按此备注继续处理）
                inbound.Status = WmsInboundOrderStatusEnum.Finished;
                inbound.FinishTime = DateTime.Now;
                inbound.Remark = $"质检全不合格：{totalSend} 件已冻结在暂存位待处置（处理方式：{input.DefectHandle?.GetDescription() ?? "待定"}，质检单 {qc.OrderNo}）";
            }
            await _inboundRep.UpdateAsync(inbound);

            db.Ado.CommitTran();
            return true;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    /// <summary>上架任务单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GeneratePutawayTaskNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.PutawayTask,
            code => _taskRep.AsQueryable().ClearFilter().AnyAsync(t => t.OrderNo == code));

    /// <summary>取消质检单（仅待质检状态）</summary>
    [ApiDescriptionSettings(Name = "Cancel"), HttpPost]
    [DisplayName("取消质检单")]
    public async Task<bool> Cancel(CancelInput input)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsQcOrder { Status = WmsQcStatusEnum.Canceled })
            .Where(u => u.Id == input.Id && u.Status == WmsQcStatusEnum.Waiting)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("只有待质检状态的质检单可以取消");
        return true;
    }
}
