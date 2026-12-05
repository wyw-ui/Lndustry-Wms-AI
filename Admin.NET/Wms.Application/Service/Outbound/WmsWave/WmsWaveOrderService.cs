namespace Wms.Application;

/// <summary>
/// 波次-订单关联服务（wms_wave_order：增删改查，无独立页面，供其它端/后续分播墙页面调用）
/// 代码放波次文件夹：与 WmsWaveService 同域（Service/Outbound/WmsWave/），出入参在同目录 Dao/ 下。
///
/// 基类 WmsHardCrudService：表无 is_delete → 物理删除。
/// 接口清单（路由前缀 /api/wmsWaveOrder/）：
///   GET  /page?waveId=&amp;status=&amp;keyword=&amp;page=&amp;pageSize=  分页（带波次导航 + 回填出库单号）
///   GET  /detail?id=123        详情（同上带回填）
///   GET  /list                 全部列表
///   POST /add    {json}        新增（波次/出库单存在性 + 唯一键 + 枚举/格口号校验）
///   POST /update {json}        编辑（同上，唯一键冲突排除自身）
///   POST /delete?id=123        物理删除
///
/// 【不破坏既有逻辑】主关系仍走 wms_outbound_order.wave_id；WmsWaveService 入波时已同步维护本表。
///   本服务只维护 wms_wave_order 自身，不反向回写 wave_id，也不改 WmsWaveService 的入波行为。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsWaveOrderService : WmsHardCrudService<WmsWaveOrder, WmsWaveOrderPageInput, WmsWaveOrderPageVo>
{
    private readonly SqlSugarRepository<WmsWave> _waveRep;
    private readonly SqlSugarRepository<WmsOutboundOrder> _orderRep;

    public WmsWaveOrderService(SqlSugarRepository<WmsWaveOrder> rep, SqlSugarRepository<WmsWave> waveRep, SqlSugarRepository<WmsOutboundOrder> orderRep)
        : base(rep)
    {
        _waveRep = waveRep;
        _orderRep = orderRep;
    }

    /// <summary>
    /// 分页查询：带出波次导航 + 回填出库单号
    /// 关键字 Keyword 要能同时命中「真实出库单号」——先把单号反查成出库单 Id 集合再 IN 过滤，
    /// 属于两步查询，无法下推到 ApplyFilter，故在本方法内联处理（关键字本身是纯数字时再按 Id 直配一次）。
    /// </summary>
    public override async Task<SqlSugarPagedList<WmsWaveOrderPageVo>> GetPage([FromQuery] WmsWaveOrderPageInput input)
    {
        var query = Rep.AsQueryable().Includes(u => u.Wave);

        if (!string.IsNullOrWhiteSpace(input.Keyword))
        {
            // 关键字命中的出库单 Id：单号反查 + 关键字本身是纯数字时按 Id 直配
            var hitIds = await _orderRep.AsQueryable()
                .Where(o => !o.IsDelete && o.OrderNo.Contains(input.Keyword))
                .Select(o => o.Id).ToListAsync();
            if (long.TryParse(input.Keyword, out var kwId)) hitIds.Add(kwId);
            hitIds = hitIds.Distinct().ToList();

            // 无命中时用恒假条件兜底，避免空集合 IN 生成非法 SQL
            query = hitIds.Count > 0
                ? query.Where(u => hitIds.Contains(u.OutboundOrderId))
                : query.Where("1=2");
        }

        var page = (await ApplyFilter(query, input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsWaveOrder, WmsWaveOrderPageVo>();

        await FillOrderNoAsync(page.Items);
        return page;
    }

    /// <summary>详情同样带波次导航 + 回填出库单号（基类只 Adapt 实体，拿不到导航与回填字段）</summary>
    public override async Task<WmsWaveOrderPageVo> GetDetail([FromQuery] long id)
    {
        var entity = await Rep.AsQueryable().Includes(u => u.Wave).FirstAsync(u => u.Id == id);
        if (entity == null) return null;

        var vo = entity.Adapt<WmsWaveOrderPageVo>();
        await FillOrderNoAsync(new List<WmsWaveOrderPageVo> { vo });
        return vo;
    }

    /// <summary>查询条件：波次 / 状态（Keyword 属两步查询，由 GetPage 内联处理，此处不承接）</summary>
    protected override ISugarQueryable<WmsWaveOrder> ApplyFilter(ISugarQueryable<WmsWaveOrder> query, WmsWaveOrderPageInput input)
    {
        return query
            .WhereIF(input.WaveId > 0, u => u.WaveId == input.WaveId)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>新增：先做业务校验（校验通过会把 OutboundOrderId 规范为出库单主键 Id）</summary>
    public override async Task<long> Add(WmsWaveOrder entity)
    {
        await CheckAndNormalizeAsync(entity);
        return await base.Add(entity);
    }

    /// <summary>编辑：同一套校验（唯一键冲突校验排除自身）</summary>
    public override async Task<bool> Update(WmsWaveOrder entity)
    {
        await CheckAndNormalizeAsync(entity);
        return await base.Update(entity);
    }

    /// <summary>
    /// 新增/编辑共用的业务校验：
    ///   1) 波次必须存在（未软删）；
    ///   2) 出库单必须真实存在（OutboundOrderId 为 long 主键，直接按 Id 校验）；
    ///   3) 状态必须是合法枚举值（JSON 传 99 这类越界值在此拦下）；
    ///   4) 格口号如填写必须为正整数；
    ///   5) (wave_id, outbound_order_id) 唯一键冲突给出友好提示（编辑时排除自身）。
    /// </summary>
    private async Task CheckAndNormalizeAsync(WmsWaveOrder entity)
    {
        // 1. 波次存在性（软删的不算，显式再判一次 IsDelete，不依赖全局过滤器是否开启）
        var wave = await _waveRep.AsQueryable().Where(w => w.Id == entity.WaveId && !w.IsDelete).FirstAsync();
        if (wave == null) throw Oops.Oh($"波次不存在（waveId={entity.WaveId}）");

        // 2. 出库单存在性（OutboundOrderId 已是 long 主键，按 Id 直查）
        if (entity.OutboundOrderId <= 0) throw Oops.Oh("出库单Id不能为空");
        var order = await _orderRep.AsQueryable()
            .Where(o => o.Id == entity.OutboundOrderId && !o.IsDelete).FirstAsync();
        if (order == null) throw Oops.Oh($"出库单不存在（outboundOrderId={entity.OutboundOrderId}）");

        // 3. 枚举越界值拦截（绑定阶段只做类型转换，不校验取值范围）
        if (!Enum.IsDefined(typeof(WmsWaveOrderStatusEnum), entity.Status))
            throw Oops.Oh($"状态取值非法（{Convert.ToInt32(entity.Status)}），允许 1~5");

        // 4. 格口号可空；填了必须是正整数（分播墙格口从 1 开始编号）
        if (entity.SortPosition != null && entity.SortPosition <= 0)
            throw Oops.Oh("分播墙格口号必须为正整数（从 1 开始）");

        // 5. 唯一键 (wave_id, outbound_order_id)：库内有索引兜底，这里提前给业务话术而不是抛数据库错误
        var dup = await Rep.AsQueryable()
            .Where(u => u.WaveId == entity.WaveId && u.OutboundOrderId == entity.OutboundOrderId && u.Id != entity.Id)
            .FirstAsync();
        if (dup != null) throw Oops.Oh($"该波次下出库单 [{entity.OutboundOrderId}] 已存在，不能重复关联");
    }

    /// <summary>
    /// 批量回填出库单号（列表/详情共用）：记录里存的是出库单 Id，展示需要单号。
    /// 一次查询取回本页所有命中 Id，查不到保持 null、前端降级显示 Id。
    /// </summary>
    private async Task FillOrderNoAsync(IEnumerable<WmsWaveOrderPageVo> items)
    {
        var rows = items?.ToList();
        if (rows == null || rows.Count == 0) return;

        var ids = rows.Select(i => i.OutboundOrderId).Where(id => id > 0).Distinct().ToList();
        if (ids.Count == 0) return;

        var orders = await _orderRep.AsQueryable()
            .Where(o => !o.IsDelete && ids.Contains(o.Id))
            .Select(o => new { o.Id, o.OrderNo })
            .ToListAsync();
        var noMap = orders.ToDictionary(o => o.Id, o => o.OrderNo);

        foreach (var item in rows)
            item.OutboundOrderNo = noMap.GetValueOrDefault(item.OutboundOrderId);
    }
}
