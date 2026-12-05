namespace Wms.Application;

/// <summary>
/// 库存序列号台账服务（库存管理 → 序列号管理）
///
/// 【职责】
///   1. 收货登记：SN 物料提交收货时按实收件数逐件登记（由 WmsInboundOrderService.Receive 在事务内调用），
///      未录入序列号时按编码规则 SN_NO 自动生成，避免「必须手工逐件录入」卡住收货；
///   2. 台账查询：按仓库 / 物料 / 批次 / 序列号 / 状态检索，单件级追溯；
///   3. 出库核销：P0 手工核销（选中在库 SN → 标记已出库并记录出库单号/时间），
///      只改 SN 状态，不重复扣库存 —— 库存扣减仍由出库审核 / 复核出库链路负责。
///
/// 【边界】本服务不负责库存数量、不建批次；SN 与库存的唯一关联是「仓库 + 物料 + 批次号」。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsInventorySnService : IDynamicApiController, ITransient
{
    /// <summary>单次自动生成上限：防止误填超大数量一次取走上万流水</summary>
    private const int MaxGenerateCount = 1000;

    private readonly SqlSugarRepository<WmsInventorySn> _snRep;
    private readonly SqlSugarRepository<WmsItemSku> _skuRep;
    private readonly WmsEncodingRuleService _encodingRuleService;

    public WmsInventorySnService(SqlSugarRepository<WmsInventorySn> snRep, SqlSugarRepository<WmsItemSku> skuRep,
        WmsEncodingRuleService encodingRuleService)
    {
        _snRep = snRep;
        _skuRep = skuRep;
        _encodingRuleService = encodingRuleService;
    }

    /// <summary>序列号台账分页查询：在库优先、同状态按登记时间倒序；关键字命中序列号或物料编码/名称</summary>
    [DisplayName("序列号台账分页查询")]
    public async Task<SqlSugarPagedList<WmsInventorySnPageVo>> GetPage([FromQuery] WmsInventorySnPageInput input)
    {
        return (await _snRep.AsQueryable()
                .Includes(u => u.Sku)
                .Includes(u => u.Warehouse)
                .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
                .WhereIF(input.SkuId > 0, u => u.SkuId == input.SkuId)
                .WhereIF(!string.IsNullOrWhiteSpace(input.BatchNo), u => u.BatchNo == input.BatchNo)
                .WhereIF(!string.IsNullOrWhiteSpace(input.SnCode), u => u.SnCode.Contains(input.SnCode))
                .WhereIF(input.Status != null, u => u.Status == input.Status)
                // 关键字：序列号直匹；物料编码/名称走 EXISTS 子查询（导航属性不能直接进 Where，见库存台账注释）
                .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u =>
                    u.SnCode.Contains(input.Keyword)
                    || SqlFunc.Subqueryable<WmsItemSku>()
                        .Where(s => s.Id == u.SkuId
                                    && (s.Code.Contains(input.Keyword) || s.Name.Contains(input.Keyword)))
                        .Any())
                .OrderBy(u => u.Status)
                .OrderBy(u => u.CreateTime, OrderByType.Desc)
                .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsInventorySn, WmsInventorySnPageVo>();
    }

    /// <summary>
    /// 【收货登记】SN 物料按实收件数登记序列号（仅供入库收货在事务内调用，不暴露为前端 API）。
    /// 未录入序列号时按编码规则 SN_NO 自动生成（收货物料不必逐件手工录入，生成号同样进台账可追溯）；
    /// 校验：SN 数量 = 实收数量；本次提交内不可重复；同仓库同物料不可重复登记（含已出库 SN）。
    /// 非 SN 物料直接跳过（忽略前端多传的 SN，避免脏数据）。
    /// </summary>
    internal async Task RegisterInboundAsync(WmsInboundOrder order, WmsInboundOrderDetail detail,
        IReadOnlyCollection<string>? snCodes)
    {
        var isSnManage = detail.Sku?.IsSnManage
                         ?? (await _skuRep.GetByIdAsync(detail.SkuId))?.IsSnManage
                         ?? false;
        if (!isSnManage) return;

        var skuName = detail.Sku?.Name ?? $"物料 {detail.SkuId}";
        var codes = NormalizeSnCodes(snCodes);
        if (codes.Count == 0) codes = await GenerateInboundCodesAsync(order.WarehouseId, detail.SkuId, detail.RecvQty);
        if (codes.Count != detail.RecvQty)
            throw Oops.Oh($"物料【{skuName}】启用 SN 管理：SN 数量（{codes.Count}）必须等于实收数量（{detail.RecvQty}）");

        var distinct = codes.Distinct().ToList();
        if (distinct.Count != codes.Count)
            throw Oops.Oh($"物料【{skuName}】的序列号存在重复，请检查后重新提交");

        var exists = await _snRep.AsQueryable()
            .Where(u => u.WarehouseId == order.WarehouseId && u.SkuId == detail.SkuId && distinct.Contains(u.SnCode))
            .ToListAsync();
        if (exists.Count > 0)
            throw Oops.Oh($"序列号【{string.Join("、", exists.Select(u => u.SnCode))}】已登记，不能重复入库");

        var rows = distinct.Select(code => new WmsInventorySn
        {
            WarehouseId = order.WarehouseId,
            SkuId = detail.SkuId,
            BatchNo = detail.BatchNo ?? "",
            SnCode = code,
            Status = WmsInventorySnStatusEnum.InStock,
            InboundOrderId = order.Id,
            InboundOrderNo = order.OrderNo,
            InboundTime = DateTime.Now
        }).ToList();

        try
        {
            await _snRep.Context.Insertable(rows).ExecuteCommandAsync();
        }
        catch
        {
            // 并发收货撞 uk_inv_sn_wh_sku_code：给出可操作提示，外层事务统一回滚
            throw Oops.Oh("序列号登记失败：可能有序列号已被其他收货登记，请刷新后重试");
        }
    }

    /// <summary>
    /// 【手工出库核销】把选中的在库 SN 标记为已出库并记录出库单号/时间。
    /// 只改 SN 台账，不改库存数量（避免和出库审核/复核链路重复扣减）；
    /// 全部选中行必须仍在库，部分已出库则整体回滚并提示刷新。
    /// </summary>
    [ApiDescriptionSettings(Name = "WriteOff"), HttpPost]
    [DisplayName("序列号出库核销")]
    public async Task<int> WriteOff(WriteOffSnInput input)
    {
        var ids = input.Ids?.Distinct().ToList() ?? new List<long>();
        if (ids.Count == 0) throw Oops.Oh("请选择要核销的序列号");

        var affected = await _snRep.AsUpdateable()
            .SetColumns(u => new WmsInventorySn
            {
                Status = WmsInventorySnStatusEnum.Outbound,
                OutboundOrderNo = input.OutboundOrderNo,
                OutboundTime = DateTime.Now,
                Remark = input.Remark
            })
            .Where(u => ids.Contains(u.Id) && u.Status == WmsInventorySnStatusEnum.InStock)
            .ExecuteCommandAsync();

        if (affected != ids.Count) throw Oops.Oh("部分序列号已出库或不存在，请刷新后重试");
        return affected;
    }

    /// <summary>该物料是否还有在库序列号（物料编辑时禁止关闭 SN 管理，防止台账悬空）</summary>
    internal async Task<bool> HasInStockAsync(long skuId)
        => await _snRep.IsAnyAsync(u => u.SkuId == skuId && u.Status == WmsInventorySnStatusEnum.InStock);

    /// <summary>
    /// 【自动生成序列号】SN 物料收货时补号 / 手工批量取号（页面「自动生成」按钮）。
    /// 校验仓库、物料与数量后，一次向编码规则 SN_NO 取一段连续号；
    /// 生成结果可能落在该物料已登记的号段上（例如历史上手工录过同格式号），查到冲突就重新取一段。
    /// </summary>
    [ApiDescriptionSettings(Name = "GenerateCodes"), HttpPost]
    [DisplayName("自动生成序列号")]
    public async Task<List<string>> GenerateCodes(GenerateSnCodesInput input)
    {
        if (input.WarehouseId <= 0) throw Oops.Oh("请选择仓库");
        if (input.Count <= 0) throw Oops.Oh("生成数量必须大于 0");
        if (input.Count > MaxGenerateCount) throw Oops.Oh($"单次最多生成 {MaxGenerateCount} 个序列号");

        var sku = await _skuRep.GetByIdAsync(input.SkuId) ?? throw Oops.Oh("物料不存在");
        if (!sku.IsSnManage) throw Oops.Oh($"物料【{sku.Name}】未启用序列号管理，无需生成序列号");

        return await GenerateCoreAsync(input.WarehouseId, input.SkuId, input.Count);
    }

    /// <summary>
    /// 【收货自动补号】按实收数量生成序列号（仅供收货登记调用）：
    /// SN 是单件级凭证，实收必须是正整数，否则无法做到「一件一号」。
    /// </summary>
    internal async Task<List<string>> GenerateInboundCodesAsync(long warehouseId, long skuId, decimal recvQty)
    {
        if (recvQty <= 0 || recvQty != decimal.Truncate(recvQty))
            throw Oops.Oh("启用 SN 管理的物料实收数量必须为正整数（一件一个序列号）");
        if (recvQty > MaxGenerateCount)
            throw Oops.Oh($"启用 SN 管理的物料单行实收数量不能超过 {MaxGenerateCount}，请分单收货");

        return await GenerateCoreAsync(warehouseId, skuId, (int)recvQty);
    }

    /// <summary>取号 + 查重：生成的一段号若与本仓库本物料已有 SN 冲突，重新取号（最多 3 次，避免死循环空耗流水）</summary>
    private async Task<List<string>> GenerateCoreAsync(long warehouseId, long skuId, int count)
    {
        for (var attempt = 0; attempt < 3; attempt++)
        {
            var codes = await _encodingRuleService.GenerateManyAsync(WmsConst.EncodingBizCode.SerialNo, count);
            var exists = await _snRep.AsQueryable()
                .Where(u => u.WarehouseId == warehouseId && u.SkuId == skuId && codes.Contains(u.SnCode))
                .Select(u => u.SnCode)
                .ToListAsync();
            if (exists.Count == 0) return codes;
        }
        throw Oops.Oh("自动生成序列号冲突，请重试或手工录入序列号");
    }

    /// <summary>
    /// 【批量取物料 SN 开关】快捷入库等没有 SN 录入入口的链路据此提前拦截，避免 SN 台账缺件；
    /// 一次查完，避免明细逐行查物料表（N+1）。物料缺失按未启用处理（与历史行为一致）。
    /// </summary>
    internal async Task<Dictionary<long, bool>> GetSnManageMapAsync(IEnumerable<long> skuIds)
    {
        var ids = skuIds?.Distinct().ToList() ?? new List<long>();
        if (ids.Count == 0) return new Dictionary<long, bool>();

        var rows = await _skuRep.AsQueryable()
            .Where(u => ids.Contains(u.Id))
            .Select(u => new { u.Id, u.IsSnManage })
            .ToListAsync();
        return rows.ToDictionary(u => u.Id, u => u.IsSnManage);
    }

    /// <summary>
    /// 【取消入库】删除该入库单已登记、且仍在库的序列号（收货已入账，取消时库存同步回冲，SN 台账不能留下无主件）。
    /// 已出库的 SN 不在此处理（正常流程下取消发生在出库前）。
    /// </summary>
    internal async Task RemoveByInboundOrderAsync(long inboundOrderId)
        => await _snRep.DeleteAsync(u => u.InboundOrderId == inboundOrderId && u.Status == WmsInventorySnStatusEnum.InStock);

    /// <summary>清洗序列号：去首尾空格、丢弃空行（数量校验会因此提示，避免空串入库）</summary>
    private static List<string> NormalizeSnCodes(IReadOnlyCollection<string>? snCodes)
        => snCodes?.Where(u => !string.IsNullOrWhiteSpace(u)).Select(u => u.Trim()).ToList() ?? new List<string>();
}
