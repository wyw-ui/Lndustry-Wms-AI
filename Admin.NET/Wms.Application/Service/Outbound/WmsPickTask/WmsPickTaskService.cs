namespace Wms.Application;

/// <summary>
/// 拣货任务服务（原型：出库管理 → 拣货任务）
/// 说明：任务由「出库订单审核通过」创建（WmsOutboundOrderService.Approve，状态待出库），
///       「出库设备任务」全部完成时由 WmsTaskService 激活为待拣货；本服务只负责查询展示。
///       逐行拣货与确认生成复核包装由 WmsWaveService 门面提供（前端在拣货任务页调用），
///       库存扣减在「出库设备任务」硬件完成时由 WmsTaskService 落账，保证库存唯一入口不被绕过。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsPickTaskService : WmsCrudService<WmsPickTask, WmsPickTaskPageInput, WmsPickTaskPageVo>
{
    public WmsPickTaskService(SqlSugarRepository<WmsPickTask> rep) : base(rep) { }

    /// <summary>
    /// 分页查询：批量带出本页任务明细（列表展示用；「详细」弹框另行调 GetDetail 取最新明细）
    /// </summary>
    public override async Task<SqlSugarPagedList<WmsPickTaskPageVo>> GetPage([FromQuery] WmsPickTaskPageInput input)
    {
        var page = await ApplyFilter(Rep.AsQueryable().Includes(u => u.Warehouse), input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize);

        // 批量取出本页任务的明细并按任务Id归组，避免 N+1 查询
        var ids = page.Items.Select(u => u.Id).ToList();
        var details = await Rep.ChangeRepository<SqlSugarRepository<WmsPickTaskDetail>>()
            .AsQueryable()
            .Where(d => ids.Contains(d.TaskId))
            .Includes(d => d.Sku)
            .OrderBy(d => d.Id)
            .ToListAsync();

        foreach (var task in page.Items)
            task.Details = details.Where(d => d.TaskId == task.Id).ToList();

        var voPage = page.MapPageTo<WmsPickTask, WmsPickTaskPageVo>();

        // 批量带出「已生成复核包装」标记：列表据此隐藏已确认过的「确认复核包装」按钮。
        // 与 ConfirmPick 幂等口径一致：已取消的复核单不算有效，取消后可再次生成，按钮必须重新显示
        var orderIds = voPage.Items.Where(u => u.OutboundOrderId > 0).Select(u => u.OutboundOrderId).Distinct().ToList();
        if (orderIds.Count > 0)
        {
            var recheckOrderIds = await Rep.ChangeRepository<SqlSugarRepository<WmsRecheckOrder>>()
                .AsQueryable()
                .Where(r => orderIds.Contains(r.OutboundOrderId) && r.Status != WmsRecheckStatusEnum.Canceled)
                .Select(r => r.OutboundOrderId)
                .ToListAsync();
            foreach (var item in voPage.Items)
                item.HasRecheck = recheckOrderIds.Contains(item.OutboundOrderId);
        }

        return voPage;
    }

    /// <summary>查询条件：状态 / 波次 / 仓库 / 关键字（任务号、波次号）</summary>
    protected override ISugarQueryable<WmsPickTask> ApplyFilter(ISugarQueryable<WmsPickTask> query, WmsPickTaskPageInput input)
    {
        return query
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            .WhereIF(input.WaveId > 0, u => u.WaveId == input.WaveId)
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.OrderNo.Contains(input.Keyword) || u.WaveNo.Contains(input.Keyword));
    }

    /// <summary>详情：带出仓库与明细（含物料信息，供 PDA/页面展示物料名称条码）</summary>
    public override async Task<WmsPickTaskPageVo> GetDetail([FromQuery] long id)
    {
        var task = await Rep.AsQueryable().Includes(u => u.Warehouse).FirstAsync(u => u.Id == id)
            ?? throw Oops.Oh("拣货任务不存在");
        task.Details = await Rep.ChangeRepository<SqlSugarRepository<WmsPickTaskDetail>>()
            .AsQueryable()
            .Where(d => d.TaskId == id)
            .Includes(d => d.Sku)
            .OrderBy(d => d.Id)
            .ToListAsync();
        return task.Adapt<WmsPickTaskPageVo>();
    }
}
