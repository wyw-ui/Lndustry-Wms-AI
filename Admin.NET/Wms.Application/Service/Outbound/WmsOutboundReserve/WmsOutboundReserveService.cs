﻿namespace Wms.Application;

/// <summary>
/// 出库预约服务（原型：出库管理 → 出库预约）
///
/// 【单据流转】
///   新增预约(待审核) ──审核通过──▶ 已通过 ──开始出库──▶ 已转出库订单（同时生成出库订单）
///                └──驳回──▶ 已驳回          └──取消──▶ 已取消
/// 与入库预约对称，状态机同样收敛在本类的 ChangeStatusAsync 里。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsOutboundReserveService : WmsCrudService<WmsOutboundReserve, WmsOutboundReservePageInput, WmsOutboundReservePageVo>
{
    private readonly SqlSugarRepository<WmsOutboundReserveDetail> _detailRep;
    private readonly SqlSugarRepository<WmsOutboundOrder> _orderRep;
    private readonly SqlSugarRepository<WmsOutboundOrderDetail> _orderDetailRep;
    private readonly WmsEncodingRuleService _encodingRuleService;
    // 出库可用量预检：新增/编辑预约时校验「出库数量 ≤ 库存可用量」（前端选库存行后这里兜底）
    private readonly WmsStockService _stock;

    public WmsOutboundReserveService(SqlSugarRepository<WmsOutboundReserve> rep,
        SqlSugarRepository<WmsOutboundReserveDetail> detailRep,
        SqlSugarRepository<WmsOutboundOrder> orderRep,
        SqlSugarRepository<WmsOutboundOrderDetail> orderDetailRep,
        WmsEncodingRuleService encodingRuleService,
        WmsStockService stock) : base(rep)
    {
        _detailRep = detailRep;
        _orderRep = orderRep;
        _orderDetailRep = orderDetailRep;
        _encodingRuleService = encodingRuleService;
        _stock = stock;
    }

    /// <summary>查询条件：单号 / 出库类型 / 收货方 / 状态 / 仓库</summary>
    protected override ISugarQueryable<WmsOutboundReserve> ApplyFilter(ISugarQueryable<WmsOutboundReserve> query, WmsOutboundReservePageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u => u.OrderNo.Contains(input.Keyword))
            .WhereIF(input.Type != null, u => u.Type == input.Type)
            .WhereIF(input.MerchantId > 0, u => u.MerchantId == input.MerchantId)
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>
    /// 分页：优先级高的排前面（WmsPriorityEnum 1高/2中/3低，数值越小越优先 → 升序），
    /// 其次创建时间倒序，同优先级且同创建时间用 Id 倒序兜底保证分页稳定；
    /// 额外加载仓库导航（列表「出库仓库」列用 warehouse.name 展示，不冗余 WarehouseName 字段）。
    /// </summary>
    public override async Task<SqlSugarPagedList<WmsOutboundReservePageVo>> GetPage([FromQuery] WmsOutboundReservePageInput input)
    {
        return (await ApplyFilter(Rep.AsQueryable().Includes(u => u.Warehouse), input)
            .OrderBy(u => u.Priority, OrderByType.Asc)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .OrderBy(u => u.Id, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsOutboundReserve, WmsOutboundReservePageVo>();
    }

    /// <summary>详情：额外加载仓库导航（弹窗头展示）与明细行（含物料）</summary>
    public override async Task<WmsOutboundReservePageVo> GetDetail([FromQuery] long id) => (await LoadWithDetailsAsync(id)).Adapt<WmsOutboundReservePageVo>();

    /// <summary>业务内部复用：加载带仓库与明细的实体（写操作直接操作实体，不走 Vo）</summary>
    private async Task<WmsOutboundReserve> LoadWithDetailsAsync(long id)
    {
        var order = await Rep.AsQueryable().Includes(u => u.Warehouse).FirstAsync(u => u.Id == id)
            ?? throw Oops.Oh("出库预约单不存在");
        order.Details = await _detailRep.AsQueryable().Where(d => d.ReserveId == id).Includes(d => d.Sku).ToListAsync();
        return order;
    }

    /// <summary>出库预约单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GenerateOutboundReserveNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.OutboundReserve,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(o => o.OrderNo == code));

    /// <summary>预约转出库单号取号：与手工建单同口径，避免转单撞 CK 唯一索引。</summary>
    private Task<string> GenerateOutboundOrderNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.OutboundOrder,
            code => _orderRep.AsQueryable().ClearFilter().AnyAsync(o => o.OrderNo == code));

    /// <summary>新增预约单 + 明细（物料从所选仓库的现有库存中挑选，出库数量不得超过库存可用量）</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增出库预约单")]
    public override async Task<long> Add(WmsOutboundReserve entity)
    {
        CheckDetails(entity.Details);
        await CheckStockAsync(entity.WarehouseId, entity.Details);

        // 单号新建默认不填（前端无单号输入框），留空时按编码规则自动生成；手工传入的保留
        if (string.IsNullOrWhiteSpace(entity.OrderNo))
            entity.OrderNo = await GenerateOutboundReserveNoAsync();
        entity.Status = WmsOutboundReserveStatusEnum.Pending;
        await Rep.InsertAsync(entity);

        foreach (var d in entity.Details) d.ReserveId = entity.Id;
        await _detailRep.Context.Insertable(entity.Details).ExecuteCommandAsync();
        return entity.Id;
    }

    /// <summary>编辑预约单：仅「待审核 / 已驳回」可改，明细整单重写</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑出库预约单")]
    public override async Task<bool> Update(WmsOutboundReserve entity)
    {
        var old = await Rep.GetByIdAsync(entity.Id) ?? throw Oops.Oh("出库预约单不存在");
        if (old.Status != WmsOutboundReserveStatusEnum.Pending && old.Status != WmsOutboundReserveStatusEnum.Rejected)
            throw Oops.Oh("当前状态不允许编辑");

        CheckDetails(entity.Details);
        await CheckStockAsync(entity.WarehouseId, entity.Details);
        entity.OrderNo = old.OrderNo;
        await Rep.AsUpdateable(entity).IgnoreColumns(true).ExecuteCommandAsync();

        await _detailRep.DeleteAsync(d => d.ReserveId == entity.Id);
        foreach (var d in entity.Details) d.ReserveId = entity.Id;
        await _detailRep.Context.Insertable(entity.Details).ExecuteCommandAsync();
        return true;
    }

    /// <summary>审核通过：待审核 → 已通过</summary>
    [ApiDescriptionSettings(Name = "Approve"), HttpPost]
    [DisplayName("审核通过")]
    public async Task<bool> Approve([FromQuery] long id)
        => await ChangeStatusAsync(id, WmsOutboundReserveStatusEnum.Pending, WmsOutboundReserveStatusEnum.Approved, "已通过审核");

    /// <summary>驳回：待审核 → 已驳回</summary>
    [ApiDescriptionSettings(Name = "Reject"), HttpPost]
    [DisplayName("驳回")]
    public async Task<bool> Reject(RejectInput input)
    {
        if (string.IsNullOrWhiteSpace(input.Reason)) throw Oops.Oh("请填写驳回原因");
        return await ChangeStatusAsync(input.Id, WmsOutboundReserveStatusEnum.Pending, WmsOutboundReserveStatusEnum.Rejected, input.Reason);
    }

    /// <summary>取消：仅待审核 / 已驳回可取消</summary>
    [ApiDescriptionSettings(Name = "Cancel"), HttpPost]
    [DisplayName("取消")]
    public async Task<bool> Cancel(CancelInput input)
    {
        var old = await Rep.GetByIdAsync(input.Id) ?? throw Oops.Oh("出库预约单不存在");
        if (old.Status is not (WmsOutboundReserveStatusEnum.Pending or WmsOutboundReserveStatusEnum.Rejected))
            throw Oops.Oh("当前状态不允许取消");

        await ChangeStatusAsync(input.Id, old.Status, WmsOutboundReserveStatusEnum.Canceled, input.Reason);
        return true;
    }

    /// <summary>
    /// 开始出库：审核通过的预约单生成出库订单（状态=待审核），预约单置为「已转订单」。
    /// 预约单只负责「计划确认」，真正的执行从出库订单开始。
    /// </summary>
    [ApiDescriptionSettings(Name = "StartOutbound"), HttpPost]
    [DisplayName("开始出库")]
    public async Task<long> StartOutbound([FromQuery] long id)
    {
        var reserve = await LoadWithDetailsAsync(id);
        if (reserve.Status != WmsOutboundReserveStatusEnum.Approved) throw Oops.Oh("只有审核通过的预约单才能开始出库");

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            // ① 先抢占状态：条件更新成功才继续，避免重复点击/并发请求生成多张出库订单
            var affected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsOutboundReserve { Status = WmsOutboundReserveStatusEnum.Converted })
                .Where(u => u.Id == id && u.Status == WmsOutboundReserveStatusEnum.Approved)
                .ExecuteCommandAsync();
            if (affected == 0) throw Oops.Oh("该预约单已转过出库订单，请勿重复操作");

            // ② 生成出库订单（状态=待审核）与明细，后续执行在出库订单页进行
            //    单号走编码规则通用方法（流程内部派单，无用户输入，直接生成）
            var order = new WmsOutboundOrder
            {
                OrderNo = await GenerateOutboundOrderNoAsync(),
                ReserveId = reserve.Id,
                ReserveNo = reserve.OrderNo,
                Type = reserve.Type,
                MerchantId = reserve.MerchantId,
                MerchantName = reserve.MerchantName,
                Address = reserve.Address,
                WarehouseId = reserve.WarehouseId,
                Priority = reserve.Priority,
                PlanTime = reserve.PlanTime,
                Status = WmsOutboundOrderStatusEnum.Pending
            };
            await _orderRep.InsertAsync(order);

            var details = reserve.Details.Select(d => new WmsOutboundOrderDetail
            {
                OrderId = order.Id,
                SkuId = d.SkuId,
                ExpectQty = d.ExpectQty,
                BatchNo = d.BatchNo,
                Remark = d.Remark
            }).ToList();
            await _orderDetailRep.Context.Insertable(details).ExecuteCommandAsync();

            db.Ado.CommitTran();
            return order.Id;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    #region 内部实现

    private static void CheckDetails(List<WmsOutboundReserveDetail> details)
    {
        if (details == null || details.Count == 0) throw Oops.Oh("请至少添加一行物料明细");
        if (details.Any(d => d.SkuId <= 0 || d.ExpectQty <= 0)) throw Oops.Oh("明细中物料与预期数量必须填写且大于 0");
    }

    /// <summary>出库数量校验：按仓库汇总各物料的预期出库量，不得超过库存可用量（与出库订单共用同一预检）</summary>
    private Task CheckStockAsync(long warehouseId, List<WmsOutboundReserveDetail> details)
        => _stock.EnsureOutboundAvailableAsync(warehouseId, details.Select(d => (d.SkuId, d.ExpectQty)));

    /// <summary>【状态机】只有 from 状态才允许流转到 to 状态</summary>
    private async Task<bool> ChangeStatusAsync(long id, WmsOutboundReserveStatusEnum from, WmsOutboundReserveStatusEnum to, string remark)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsOutboundReserve { Status = to, CancelReason = remark })
            .Where(u => u.Id == id && u.Status == from)
            .ExecuteCommandAsync();

        if (affected == 0) throw Oops.Oh($"出库预约单不存在或当前状态不允许该操作（需为{from.GetDescription()}）");
        return true;
    }

    #endregion 内部实现
}
