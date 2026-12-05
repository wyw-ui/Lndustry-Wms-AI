namespace Wms.Application;

/// <summary>
/// 入库预约服务（原型：入库管理 → 入库预约）
///
/// 【单据流转】
///   新增预约(待审核) ──审核通过──▶ 已通过 ──开始入库──▶ 已转入库单（同时生成入库单）
///                └──驳回──▶ 已驳回          └──取消──▶ 已取消
/// 说明：状态流转全部集中在本类的独立方法里，前端只调用动作接口，不直接改状态字段，
///       这样「什么状态能做什么操作」只有一处定义，不会前后端各写一套导致绕过校验。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsInboundReserveService : WmsCrudService<WmsInboundReserve, WmsInboundReservePageInput, WmsInboundReservePageVo>
{
    private readonly SqlSugarRepository<WmsInboundReserveDetail> _detailRep;
    private readonly SqlSugarRepository<WmsInboundOrder> _orderRep;
    private readonly SqlSugarRepository<WmsInboundOrderDetail> _orderDetailRep;
    private readonly WmsEncodingRuleService _encodingRuleService;
    private readonly WmsBatchService _batchService; // 「开始入库」转单时生成批次号并关联批次主数据（预约明细不再录批次）

    public WmsInboundReserveService(SqlSugarRepository<WmsInboundReserve> rep,
        SqlSugarRepository<WmsInboundReserveDetail> detailRep,
        SqlSugarRepository<WmsInboundOrder> orderRep,
        SqlSugarRepository<WmsInboundOrderDetail> orderDetailRep,
        WmsEncodingRuleService encodingRuleService,
        WmsBatchService batchService) : base(rep)
    {
        _detailRep = detailRep;
        _orderRep = orderRep;
        _orderDetailRep = orderDetailRep;
        _encodingRuleService = encodingRuleService;
        _batchService = batchService;
    }

    /// <summary>查询条件：单号 / 入库类型 / 来源方 / 状态 / 仓库</summary>
    protected override ISugarQueryable<WmsInboundReserve> ApplyFilter(ISugarQueryable<WmsInboundReserve> query, WmsInboundReservePageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u => u.OrderNo.Contains(input.Keyword))
            .WhereIF(input.Type != null, u => u.Type == input.Type)
            .WhereIF(input.MerchantId > 0, u => u.MerchantId == input.MerchantId)
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>
    /// 分页排序：优先级高的排前面（WmsPriorityEnum 1高/2中/3低，数值越小越优先 → 升序），
    /// 同优先级按创建时间倒序；同优先级且同创建时间再用 Id 倒序兜底，保证分页结果稳定。
    /// 基类默认只按创建时间倒序，这里单独重写以落实预约单的优先级排队口径。
    /// </summary>
    public override async Task<SqlSugarPagedList<WmsInboundReservePageVo>> GetPage([FromQuery] WmsInboundReservePageInput input)
    {
        return (await ApplyFilter(Rep.AsQueryable(), input)
            .OrderBy(u => u.Priority, OrderByType.Asc)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .OrderBy(u => u.Id, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsInboundReserve, WmsInboundReservePageVo>();
    }

    /// <summary>详情：额外加载明细行</summary>
    public override async Task<WmsInboundReservePageVo> GetDetail([FromQuery] long id) => (await LoadWithDetailsAsync(id)).Adapt<WmsInboundReservePageVo>();

    /// <summary>业务内部复用：加载带明细的实体（写操作直接操作实体，不走 Vo）</summary>
    private async Task<WmsInboundReserve> LoadWithDetailsAsync(long id)
    {
        var order = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("入库预约单不存在");
        order.Details = await _detailRep.AsQueryable().Where(d => d.ReserveId == id).Includes(d => d.Sku).ToListAsync();
        return order;
    }

    /// <summary>入库预约单号取号：唯一索引连软删行一起占号，查重需 ClearFilter。</summary>
    private Task<string> GenerateInboundReserveNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.InboundReserve,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(o => o.OrderNo == code));

    /// <summary>预约转入库单号取号：与手工建单同口径，避免转单撞 RK 唯一索引。</summary>
    private Task<string> GenerateInboundOrderNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.InboundOrder,
            code => _orderRep.AsQueryable().ClearFilter().AnyAsync(o => o.OrderNo == code));

    /// <summary>新增预约单 + 明细（先建单头再建明细，明细回填 ReserveId）</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增入库预约单")]
    public override async Task<long> Add(WmsInboundReserve entity)
    {
        CheckDetails(entity.Details);

        // 单号新建默认不填（前端无单号输入框），留空时按编码规则自动生成；手工传入的保留
        if (string.IsNullOrWhiteSpace(entity.OrderNo))
            entity.OrderNo = await GenerateInboundReserveNoAsync();
        entity.Status = WmsInboundReserveStatusEnum.Pending;
        await Rep.InsertAsync(entity);

        await InsertDetailsAsync(entity);
        return entity.Id;
    }

    /// <summary>编辑预约单：仅「待审核 / 已驳回」状态可改，明细整单重写</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑入库预约单")]
    public override async Task<bool> Update(WmsInboundReserve entity)
    {
        var old = await Rep.GetByIdAsync(entity.Id) ?? throw Oops.Oh("入库预约单不存在");
        if (old.Status != WmsInboundReserveStatusEnum.Pending && old.Status != WmsInboundReserveStatusEnum.Rejected)
            throw Oops.Oh("当前状态不允许编辑");

        CheckDetails(entity.Details);
        entity.OrderNo = old.OrderNo; // 单号不可改
        entity.Status = old.Status;   // 状态不可经编辑接口篡改

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            await Rep.AsUpdateable(entity).IgnoreColumns(true).ExecuteCommandAsync();

            await _detailRep.DeleteAsync(d => d.ReserveId == entity.Id);
            await InsertDetailsAsync(entity);

            db.Ado.CommitTran();
            return true;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    /// <summary>审核通过：待审核 → 已通过</summary>
    [ApiDescriptionSettings(Name = "Approve"), HttpPost]
    [DisplayName("审核通过")]
    public async Task<bool> Approve([FromQuery] long id)
    {
        return await ChangeStatusAsync(id, WmsInboundReserveStatusEnum.Pending, WmsInboundReserveStatusEnum.Approved, "已通过审核");
    }

    /// <summary>驳回：待审核 → 已驳回，并记录原因</summary>
    [ApiDescriptionSettings(Name = "Reject"), HttpPost]
    [DisplayName("驳回")]
    public async Task<bool> Reject(RejectInput input)
    {
        if (string.IsNullOrWhiteSpace(input.Reason)) throw Oops.Oh("请填写驳回原因");
        return await ChangeStatusAsync(input.Id, WmsInboundReserveStatusEnum.Pending, WmsInboundReserveStatusEnum.Rejected, input.Reason);
    }

    /// <summary>取消：仅待审核 / 已驳回可取消</summary>
    [ApiDescriptionSettings(Name = "Cancel"), HttpPost]
    [DisplayName("取消")]
    public async Task<bool> Cancel(CancelInput input)
    {
        var old = await Rep.GetByIdAsync(input.Id) ?? throw Oops.Oh("入库预约单不存在");
        if (old.Status is not (WmsInboundReserveStatusEnum.Pending or WmsInboundReserveStatusEnum.Rejected))
            throw Oops.Oh("当前状态不允许取消");

        await ChangeStatusAsync(input.Id, old.Status, WmsInboundReserveStatusEnum.Canceled, input.Reason);
        return true;
    }

    /// <summary>
    /// 开始入库：审核通过的预约单生成入库单，预约单自身置为「已转入库单」。
    /// 这是入库链路从「预约」进入「执行」的关键一步，两张单据在这里建立关联。
    /// 【防重复转单】条件更新抢占预约单（仅「已通过」可转），并发重复点击时后到者
    /// 受影响 0 行 → 整体回滚，不会生成两张入库单。
    /// </summary>
    [ApiDescriptionSettings(Name = "StartInbound"), HttpPost]
    [DisplayName("开始入库")]
    public async Task<long> StartInbound([FromQuery] long id)
    {
        var reserve = await LoadWithDetailsAsync(id);
        if (reserve.Status != WmsInboundReserveStatusEnum.Approved) throw Oops.Oh("只有审核通过的预约单才能开始入库");

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            // ① 条件抢占预约单，并发重复转单在此被拦
            var affected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsInboundReserve { Status = WmsInboundReserveStatusEnum.Converted })
                .Where(u => u.Id == reserve.Id && u.Status == WmsInboundReserveStatusEnum.Approved)
                .ExecuteCommandAsync();
            if (affected == 0) throw Oops.Oh("预约单状态已变化（可能已转入库单），请刷新重试");

            // ② 生成入库单（实收数量先置 0，收货作业时再录入；质检开关随预约单传递——「可选质检」在预约路径同样生效）
            //    单号走编码规则通用方法（流程内部派单，无用户输入，直接生成）
            var inbound = new WmsInboundOrder
            {
                OrderNo = await GenerateInboundOrderNoAsync(),
                ReserveId = reserve.Id,
                ReserveNo = reserve.OrderNo,
                Type = reserve.Type,
                MerchantName = reserve.MerchantName,
                WarehouseId = reserve.WarehouseId,
                NeedQc = reserve.NeedQc,
                Status = WmsInboundOrderStatusEnum.WaitingReceive
            };
            await _orderRep.InsertAsync(inbound);

            // ③ 预约明细平移到入库单明细（Id 丢弃重发，收货进度清零）
            //    预约阶段不录批次，在此按物料批次开关解析：启用批次生成批次号并建档；未启用允许空批次（方案 A）
            var details = new List<WmsInboundOrderDetail>();
            var batchFlags = await _batchService.GetBatchManageMapAsync(reserve.Details.Select(d => d.SkuId));
            foreach (var d in reserve.Details)
            {
                details.Add(new WmsInboundOrderDetail
                {
                    OrderId = inbound.Id,
                    SkuId = d.SkuId,
                    ExpectQty = d.ExpectQty,
                    RecvQty = 0,
                    BatchNo = await _batchService.ResolveInboundBatchNoAsync(
                        reserve.WarehouseId, d.SkuId, "", batchFlags.GetValueOrDefault(d.SkuId, true)),
                    Remark = d.Remark
                });
            }
            await _orderDetailRep.Context.Insertable(details).ExecuteCommandAsync();

            db.Ado.CommitTran();
            return inbound.Id;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    #region 内部实现

    /// <summary>校验明细：至少一行、数量大于 0、同物料不允许重复添加（一单一种物料一行，重复会破坏后续收货/上架的行粒度）</summary>
    private static void CheckDetails(List<WmsInboundReserveDetail> details)
    {
        if (details == null || details.Count == 0) throw Oops.Oh("请至少添加一行物料明细");
        if (details.Any(d => d.SkuId <= 0 || d.ExpectQty <= 0)) throw Oops.Oh("明细中物料与预期数量必须填写且大于 0");
        if (details.GroupBy(d => d.SkuId).Any(g => g.Count() > 1)) throw Oops.Oh("明细中存在重复物料，请合并为一行后再保存");
    }

    /// <summary>批量写入明细，并回填主键到内存对象（前端编辑时要能看到 Id）。
    /// 预约阶段不录批次：批次号在「开始入库」转入库单时统一生成并关联批次主数据</summary>
    private async Task InsertDetailsAsync(WmsInboundReserve entity)
    {
        var details = entity.Details;
        foreach (var d in details)
        {
            d.ReserveId = entity.Id;
        }
        await _detailRep.Context.Insertable(details).ExecuteCommandAsync();
    }

    /// <summary>
    /// 【状态机】状态流转的统一校验：只有 from 状态才允许流转到 to 状态
    /// </summary>
    private async Task<bool> ChangeStatusAsync(long id, WmsInboundReserveStatusEnum from, WmsInboundReserveStatusEnum to, string remark)
    {
        var affected = await Rep.AsUpdateable()
            .SetColumns(u => new WmsInboundReserve { Status = to, CancelReason = remark })
            .Where(u => u.Id == id && u.Status == from)
            .ExecuteCommandAsync();

        if (affected == 0) throw Oops.Oh($"入库预约单不存在或当前状态不允许该操作（需为{from.GetDescription()}）");
        return true;
    }

    #endregion 内部实现
}
