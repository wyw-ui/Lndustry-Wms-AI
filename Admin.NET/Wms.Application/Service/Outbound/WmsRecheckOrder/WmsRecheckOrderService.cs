namespace Wms.Application;

/// <summary>
/// 复核包装服务（原型：出库管理 → 复核包装）
///
/// 【业务定位】
///   出库前最后一道关卡：核对拣出来的货与订单是否一致，录入包裹数/物流信息，确认后才算正式出库。
///   库存口径：订单审核时扣整体账面、出库设备任务完成时扣托盘实物；本服务只做「核对 + 单据闭环」，
///   唯一动账点是出库确认时回补短拣缺口（见 Ship 注释）。
///
/// 【单据流转】
///   待复核 ──开始复核──▶ 复核中 ──录入打包信息──▶ 复核中 ──确认正式出库──▶ 已出库（订单同步完成）
///   待复核/复核中 ──取消复核──▶ 已取消（订单退回拣货中，可重新确认拣货生成新复核单）
///
/// 【账务口径 · 重要】两类差异处理方式不同，不可混为一谈：
///   ① 短拣缺口（应收 - 实拣）：审核按应收扣过账面、设备只按实出扣实物，差额货从未出库位，
///      出库确认时按明细批次回补账面，否则该部分库存永久悬空；
///   ② 复核差异（实拣 - 复核）：货已出库位摆在复核台，账面实物均已扣净，只留痕不自动改账，
///      需走退货入库/报损等后续流程，避免凭空造出库存。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsRecheckOrderService : WmsCrudService<WmsRecheckOrder, WmsRecheckOrderPageInput, WmsRecheckOrderPageVo>
{
    private readonly SqlSugarRepository<WmsOutboundOrder> _orderRep;
    private readonly SqlSugarRepository<WmsOutboundOrderDetail> _orderDetailRep;
    private readonly WmsStockService _stock;

    public WmsRecheckOrderService(SqlSugarRepository<WmsRecheckOrder> rep,
        SqlSugarRepository<WmsOutboundOrder> orderRep,
        SqlSugarRepository<WmsOutboundOrderDetail> orderDetailRep,
        WmsStockService stock) : base(rep)
    {
        _orderRep = orderRep;
        _orderDetailRep = orderDetailRep;
        _stock = stock;
    }

    /// <summary>分页：额外加载仓库导航（列表「仓库」列用 warehouse.name 展示，不冗余 WarehouseName 字段）</summary>
    public override async Task<SqlSugarPagedList<WmsRecheckOrderPageVo>> GetPage([FromQuery] WmsRecheckOrderPageInput input)
    {
        return (await ApplyFilter(Rep.AsQueryable().Includes(u => u.Warehouse), input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsRecheckOrder, WmsRecheckOrderPageVo>();
    }

    /// <summary>查询条件：复核单号 / 出库订单号 / 状态 / 仓库</summary>
    protected override ISugarQueryable<WmsRecheckOrder> ApplyFilter(ISugarQueryable<WmsRecheckOrder> query, WmsRecheckOrderPageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.OrderNo.Contains(input.Keyword) || u.OutboundOrderNo.Contains(input.Keyword))
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>详情：带出所属出库订单及明细（复核就是核对这些行）</summary>
    public override async Task<WmsRecheckOrderPageVo> GetDetail([FromQuery] long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("复核单不存在");

        // 把订单信息临时挂到 Details 之前的字段上返回：用匿名包装太绕，这里直接回填到实体的导航属性
        var outbound = await _orderRep.AsQueryable()
            .Where(o => o.Id == order.OutboundOrderId)
            .Includes(o => o.Warehouse)
            .FirstAsync() ?? throw Oops.Oh("关联出库订单不存在");

        outbound.Details = await _orderDetailRep.AsQueryable()
            .Where(d => d.OrderId == outbound.Id)
            .Includes(d => d.Sku)
            .ToListAsync();

        order.OutboundOrder = outbound;
        return order.Adapt<WmsRecheckOrderPageVo>();
    }

    /// <summary>
    /// 【封禁通用新增】复核单必须由拣货任务「确认生成复核包装」（ConfirmPick）创建——
    /// 手工新增会脱离拣货任务/出库订单上下文，产生无明细、无货源的孤儿复核单。
    /// </summary>
    public override async Task<long> Add(WmsRecheckOrder entity)
        => throw Oops.Oh("复核单只能由拣货任务「确认生成复核包装」创建，不允许手工新增");

    /// <summary>
    /// 【封禁通用编辑】通用编辑用 IgnoreColumns 只更新传值字段，外部可直接改 status 绕过
    /// 开始复核/打包校验/订单状态校验，把待复核单直接改成已出库；状态流转必须走业务接口。
    /// </summary>
    public override async Task<bool> Update(WmsRecheckOrder entity)
        => throw Oops.Oh("复核单不允许通用编辑，请使用开始复核/录入打包/录入复核数量/确认出库等业务操作");

    /// <summary>【封禁通用删除】删除会让出库订单悬空在「待复核」，如需终止请走「取消复核」</summary>
    public override async Task<bool> Delete([FromQuery] long id)
        => throw Oops.Oh("复核单不允许删除，如需终止请使用「取消复核」");

    /// <summary>分配复核员（与收货员/质检员/拣货员一致的分配动作）。
    /// 【状态约束】只有待复核/复核中的单据可分配——已出库的单据是历史凭证，不允许再改复核员。</summary>
    [ApiDescriptionSettings(Name = "Assign"), HttpPost]
    [DisplayName("分配复核员")]
    public async Task<bool> Assign(AssignInput input)
    {
        if (input.UserId <= 0) throw Oops.Oh("请选择复核员");

        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsRecheckOrder { CheckerUserId = input.UserId, CheckerUserName = input.UserName })
            .Where(u => u.Id == input.Id
                && (u.Status == WmsRecheckStatusEnum.Waiting || u.Status == WmsRecheckStatusEnum.Doing))
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("只有待复核/复核中的单据可以分配复核员");
        return true;
    }

    /// <summary>开始复核：待复核 → 复核中</summary>
    [ApiDescriptionSettings(Name = "Start"), HttpPost]
    [DisplayName("开始复核")]
    public async Task<bool> Start([FromQuery] long id)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsRecheckOrder { Status = WmsRecheckStatusEnum.Doing })
            .Where(u => u.Id == id && u.Status == WmsRecheckStatusEnum.Waiting)
            .ExecuteCommandAsync();
        if (affected == 0) throw Oops.Oh("只有待复核的单据可以开始复核");
        return true;
    }

    /// <summary>录入打包信息（包裹数、重量、物流方式与单号）。
    /// 【状态约束】仅待复核/复核中可录：已出库是历史凭证，已取消的复核单不允许复活成复核中。</summary>
    [ApiDescriptionSettings(Name = "SavePackage"), HttpPost]
    [DisplayName("录入打包信息")]
    public async Task<bool> SavePackage(PackageInput input)
    {
        if (input.PackageCount <= 0) throw Oops.Oh("包裹数量必须大于 0");
        if (input.TotalWeight < 0) throw Oops.Oh("包裹总重量不能为负数");
        if (string.IsNullOrWhiteSpace(input.ExpressType)) throw Oops.Oh("请填写物流方式");
        if (input.ExpressNo?.Length > 64 || input.ExpressType?.Length > 64) throw Oops.Oh("物流方式/单号不能超过 64 个字符");

        var order = await Rep.GetByIdAsync(input.Id) ?? throw Oops.Oh("复核单不存在");
        if (order.Status is not (WmsRecheckStatusEnum.Waiting or WmsRecheckStatusEnum.Doing))
            throw Oops.Oh("只有待复核/复核中的单据可以录入打包信息");

        return await Rep.AsUpdateable()
            .SetColumns(u => new WmsRecheckOrder
            {
                PackageCount = input.PackageCount,
                TotalWeight = input.TotalWeight,
                ExpressType = input.ExpressType,
                ExpressNo = input.ExpressNo ?? "",
                Status = WmsRecheckStatusEnum.Doing
            })
            .Where(u => u.Id == input.Id
                && (u.Status == WmsRecheckStatusEnum.Waiting || u.Status == WmsRecheckStatusEnum.Doing))
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>
    /// 录入复核数量（复核包装 → 明细行「录入复核」）。
    /// 【状态约束】仅复核中可录：待复核还没开始核对，已出库是历史凭证。
    /// 【数量约束】复核数量必须大于 0 且不超过已拣数量，避免录入比实拣还多的数。
    /// 【口径】只改订单明细的 recheck_qty，不动库存与订单状态；确认出库时未录入的行再按已拣数补齐。
    /// </summary>
    [ApiDescriptionSettings(Name = "SaveRecheckQty"), HttpPost]
    [DisplayName("录入复核数量")]
    public async Task<bool> SaveRecheckQty(RecheckQtyInput input)
    {
        var order = await Rep.GetByIdAsync(input.RecheckOrderId) ?? throw Oops.Oh("复核单不存在");
        if (order.Status != WmsRecheckStatusEnum.Doing) throw Oops.Oh("只有复核中的单据可以录入复核数量");

        var detail = await _orderDetailRep.GetByIdAsync(input.DetailId) ?? throw Oops.Oh("出库订单明细不存在");
        if (detail.OrderId != order.OutboundOrderId) throw Oops.Oh("该明细不属于当前复核单");
        if (input.RecheckQty <= 0) throw Oops.Oh("复核数量必须大于 0");
        if (input.RecheckQty > detail.PickedQty) throw Oops.Oh($"复核数量不能大于已拣数量 {detail.PickedQty}");

        return await _orderDetailRep.AsUpdateable()
            .SetColumns(d => new WmsOutboundOrderDetail { RecheckQty = input.RecheckQty })
            .Where(d => d.Id == input.DetailId)
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>
    /// 取消复核：待复核/复核中 → 已取消，出库订单退回「拣货中」，可重新确认拣货生成新复核单。
    /// 【为什么需要】复核发现货损/货不对版必须有退出通道：订单作废要求已拣数量为 0，
    ///   而进入复核的单必然已有实拣，两条老路都走不通，只能卡死。
    /// 【账务】不动库存：实物在设备任务完成时已扣、账面在订单审核时已扣，取消只是单据回退。
    /// 【数据】清空订单明细上已录入的复核数量，避免新复核单继承旧的核对值。
    /// 【事务】复核单取消 + 订单回退 + 复核数清零同生共死，任一失败整体回滚。
    /// </summary>
    [ApiDescriptionSettings(Name = "Cancel"), HttpPost]
    [DisplayName("取消复核")]
    public async Task<bool> Cancel(VoidInput input)
    {
        var order = await Rep.GetByIdAsync(input.Id) ?? throw Oops.Oh("复核单不存在");
        if (order.Status is not (WmsRecheckStatusEnum.Waiting or WmsRecheckStatusEnum.Doing))
            throw Oops.Oh("只有待复核/复核中的单据可以取消");

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            // ① 复核单取消（条件更新守卫，并发下状态已变则后到者受影响 0 行）
            var recheckAffected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsRecheckOrder
                {
                    Status = WmsRecheckStatusEnum.Canceled,
                    Remark = $"复核取消：{input.Reason}"
                })
                .Where(u => u.Id == input.Id
                    && (u.Status == WmsRecheckStatusEnum.Waiting || u.Status == WmsRecheckStatusEnum.Doing))
                .ExecuteCommandAsync();
            if (recheckAffected == 0) throw Oops.Oh("复核单状态已变化，请刷新重试");

            // ② 出库订单退回拣货中，允许重新「确认生成复核包装」
            var orderAffected = await _orderRep.AsUpdateable()
                .SetColumns(o => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.Picking })
                .Where(o => o.Id == order.OutboundOrderId && o.Status == WmsOutboundOrderStatusEnum.WaitingRecheck)
                .ExecuteCommandAsync();
            if (orderAffected == 0) throw Oops.Oh("出库订单状态已变化，请刷新重试");

            // ③ 清空已录入的复核数量，新复核单从零核对
            await _orderDetailRep.AsUpdateable()
                .SetColumns(d => new WmsOutboundOrderDetail { RecheckQty = 0 })
                .Where(d => d.OrderId == order.OutboundOrderId)
                .ExecuteCommandAsync();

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
    /// 确认正式出库：
    ///   ① 未手工录入复核数量（=0）的行按已拣数量补齐，已录入的行保留人工核对值
    ///   ② 短拣缺口（应收 - 实拣）按明细批次回补整体库存并写流水——这部分货从未出库位
    ///   ③ 复核差异（实拣 - 复核）只把差异与原因写进复核单备注留痕，不自动改账
    ///   ④ 复核单与出库订单同时置为「已出库」，出库链路闭环
    /// 【前置校验】订单必须处于「待复核」，避免拣货未完成 / 已作废的单据被复核出库；
    ///   存在短拣/复核差异时必须填写原因（差异是要因，事后追溯的唯一线索）。
    /// 【并发】复核单与订单都用「原状态」条件更新，后到者受影响 0 行整体回滚，杜绝重复出库。
    /// 【事务】四步同生共死，避免复核单已出库而订单仍挂着的半截状态。
    /// </summary>
    [ApiDescriptionSettings(Name = "Ship"), HttpPost]
    [DisplayName("确认正式出库")]
    public async Task<bool> Ship([FromQuery] long id, [FromQuery] string? reason = null)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("复核单不存在");
        if (order.Status != WmsRecheckStatusEnum.Doing) throw Oops.Oh("请先开始复核并录入打包信息");
        if (order.PackageCount <= 0) throw Oops.Oh("请先录入包裹数量");

        var outbound = await _orderRep.GetByIdAsync(order.OutboundOrderId) ?? throw Oops.Oh("关联出库订单不存在");
        if (outbound.Status != WmsOutboundOrderStatusEnum.WaitingRecheck) throw Oops.Oh("出库订单当前状态不允许复核出库");

        var details = await _orderDetailRep.AsQueryable().Where(d => d.OrderId == order.OutboundOrderId).ToListAsync();
        if (details.Sum(d => d.PickedQty) <= 0) throw Oops.Oh("该订单没有已拣数量，不能出库");

        // 未手工录入复核数量的行按实拣数补齐（补齐后再算差异，口径才完整）
        foreach (var d in details.Where(x => x.RecheckQty <= 0)) d.RecheckQty = d.PickedQty;

        // 差异分类：短拣缺口要回补账面，复核差异只留痕；只要有差异就必须填写原因
        var shortRows = details.Where(d => d.ExpectQty - d.PickedQty > 0).ToList();
        var diffRows = details.Where(d => d.PickedQty - d.RecheckQty > 0).ToList();
        if ((shortRows.Count > 0 || diffRows.Count > 0) && string.IsNullOrWhiteSpace(reason))
            throw Oops.Oh("存在短拣缺口或复核差异，请填写差异原因后再确认出库");

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            // ① 复核数量回填到订单明细
            await _orderDetailRep.Context.Updateable(details).ExecuteCommandAsync();

            // ② 短拣缺口释放锁定（货从未出库位，审核时按应收锁过台账，差额部分要放开可用量）
            await RestoreShortPickStockAsync(outbound, shortRows, reason);

            // ③ 复核差异留痕（货已出库位在复核台，不动账面）
            await RecordRecheckDiffAsync(order, diffRows, reason);

            // ④ 复核单完成（条件守卫：并发重复提交时后到者受影响 0 行）
            var recheckAffected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsRecheckOrder { Status = WmsRecheckStatusEnum.Shipped, ShipTime = DateTime.Now })
                .Where(u => u.Id == id && u.Status == WmsRecheckStatusEnum.Doing)
                .ExecuteCommandAsync();
            if (recheckAffected == 0) throw Oops.Oh("复核单状态已变化，请刷新重试");

            // ⑤ 出库订单完成（条件守卫：与复核单同生共死）
            var orderAffected = await _orderRep.AsUpdateable()
                .SetColumns(u => new WmsOutboundOrder { Status = WmsOutboundOrderStatusEnum.Shipped, ShipTime = DateTime.Now })
                .Where(u => u.Id == order.OutboundOrderId && u.Status == WmsOutboundOrderStatusEnum.WaitingRecheck)
                .ExecuteCommandAsync();
            if (orderAffected == 0) throw Oops.Oh("出库订单状态已变化，请刷新重试");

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
    /// 短拣缺口释放锁定：逐明细按「应收 - 实拣」把审核时锁定的 LockedQty 还回去，批次沿用明细批次。
    /// 审核按应收锁台账、设备按实出扣实物，差额部分从未离开库位，不释放会永久占住这部分可用量。
    /// 实物 Qty 由装载明细汇总而来、本就包含短拣货物，这里只释放锁定、不动实物。
    /// 锁量不足时按实际锁量减到 0，不阻断复核。
    /// </summary>
    private async Task RestoreShortPickStockAsync(WmsOutboundOrder outbound, List<WmsOutboundOrderDetail> shortRows, string? reason)
    {
        foreach (var d in shortRows)
        {
            var qty = d.ExpectQty - d.PickedQty;
            if (qty <= 0) continue;
            await _stock.ReleaseLockedAsync(new WmsStockChangeInput
            {
                WarehouseId = outbound.WarehouseId,
                SkuId = d.SkuId,
                BatchNo = d.BatchNo ?? "",
                Qty = qty,
                OperType = WmsStockOperTypeEnum.Unlock,
                BizType = "复核出库短拣释放",
                BizId = outbound.Id,
                BizNo = outbound.OrderNo,
                Remark = $"短拣缺口释放锁定（应收 {d.ExpectQty}，实拣 {d.PickedQty}，原因：{reason}）"
            });
        }
    }

    /// <summary>
    /// 复核差异留痕：把差异行与原因追加到复核单备注（不自动改账）。
    /// 【为什么不回补】差异货已出库位摆在复核台，账面/实物都已扣净；
    ///   自动 InAsync 会凭空造出没有实物承载的库存，只能走退货入库或报损处理。
    /// </summary>
    private async Task RecordRecheckDiffAsync(WmsRecheckOrder order, List<WmsOutboundOrderDetail> diffRows, string? reason)
    {
        if (diffRows.Count == 0) return;

        var text = $"复核差异：{string.Join("；", diffRows.Select(d => $"明细{d.Id} 实拣 {d.PickedQty} / 复核 {d.RecheckQty}"))}；原因：{reason}";
        var remark = string.IsNullOrWhiteSpace(order.Remark) ? text : $"{order.Remark}｜{text}";
        // 截断在表达式外算好，SetColumns 内只留变量，避免 SqlSugar 解析复杂三元失败
        if (remark.Length > 500) remark = remark[..500];

        await Rep.AsUpdateable()
            .SetColumns(u => new WmsRecheckOrder { Remark = remark })
            .Where(u => u.Id == order.Id)
            .ExecuteCommandAsync();
    }
}
