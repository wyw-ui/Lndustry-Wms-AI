namespace Wms.Application;

/// <summary>
/// 容器装载明细服务（托盘/料箱里装了什么、装了多少）
/// 说明：wms_container_content 无 is_delete 列 → 继承 WmsHardCrudService 物理删除。
/// 库内 uk_container_sku_batch 使用 ifnull(batch_id,0) 表达式（批次为空的行按 0 参与唯一键），
/// SugarIndex 不支持表达式索引故实体未声明，唯一性由本服务 Add 校验兜底。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsContainerContentService : WmsHardCrudService<WmsContainerContent, WmsContainerContentPageInput, WmsContainerContentPageVo>
{
    /// <summary>仓库仓储：装载表无仓库字段，归属仓库取自容器，回填名称时批量查询</summary>
    private readonly SqlSugarRepository<WmsWarehouse> _warehouseRep;

    public WmsContainerContentService(SqlSugarRepository<WmsContainerContent> rep,
        SqlSugarRepository<WmsWarehouse> warehouseRep) : base(rep) => _warehouseRep = warehouseRep;

    /// <summary>分页查询一次带出容器/物料/批次/库位，并回填归属仓库，避免前端逐行二次查询</summary>
    public override async Task<SqlSugarPagedList<WmsContainerContentPageVo>> GetPage([FromQuery] WmsContainerContentPageInput input)
    {
        var page = (await ApplyFilter(
                Rep.AsQueryable()
                    .Includes(u => u.Container)
                    .Includes(u => u.Sku)
                    .Includes(u => u.Batch)
                    .Includes(u => u.Location),
                input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsContainerContent, WmsContainerContentPageVo>();

        await FillWarehouseAsync(page.Items);
        return page;
    }

    /// <summary>
    /// 回填归属仓库：仓库挂容器上（Container.WarehouseId），按本次结果集批量取名，避免逐行查询。
    /// </summary>
    private async Task FillWarehouseAsync(IEnumerable<WmsContainerContentPageVo> rows)
    {
        var list = rows as IList<WmsContainerContentPageVo> ?? rows.ToList();
        var warehouseIds = list
            .Select(u => u.Container?.WarehouseId)
            .Where(u => u is > 0)
            .Select(u => u!.Value)
            .Distinct()
            .ToList();
        if (warehouseIds.Count == 0) return;

        var names = await _warehouseRep.AsQueryable()
            .Where(u => warehouseIds.Contains(u.Id))
            .Select(u => new { u.Id, u.Name })
            .ToListAsync();
        var nameMap = names.ToDictionary(u => u.Id, u => u.Name);

        foreach (var row in list)
        {
            row.WarehouseId = row.Container?.WarehouseId;
            row.WarehouseName = row.WarehouseId is > 0 && nameMap.TryGetValue(row.WarehouseId.Value, out var name)
                ? name
                : null;
        }
    }

    /// <summary>查询条件：关键字（库位编码/物料）/ 仓库 / 物料 / 状态 / 质量状态</summary>
    protected override ISugarQueryable<WmsContainerContent> ApplyFilter(ISugarQueryable<WmsContainerContent> query, WmsContainerContentPageInput input)
    {
        return query
            // 关键字：库位编码 或 物料编码/名称，统一走 EXISTS 子查询。
            // 不能直接用 Include 进来的导航属性做 Where：SqlSugar 不会自动补 JOIN，会直译成列名报 Unknown column。
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u =>
                SqlFunc.Subqueryable<WmsLocation>()
                    .Where(l => u.LocationId != null && l.Id == u.LocationId && l.Code.Contains(input.Keyword))
                    .Any()
                || SqlFunc.Subqueryable<WmsItemSku>()
                    .Where(s => s.Id == u.SkuId
                                && (s.Code.Contains(input.Keyword) || s.Name.Contains(input.Keyword)))
                    .Any())
            .WhereIF(input.ContainerId > 0, u => u.ContainerId == input.ContainerId)
            .WhereIF(input.SkuId > 0, u => u.SkuId == input.SkuId)
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            .WhereIF(input.QualityStatus != null, u => u.QualityStatus == input.QualityStatus)
            // 仓库归属在容器上，用 EXISTS 子查询过滤（装载行即使已出库位仍能按容器仓归属）
            .WhereIF(input.WarehouseId > 0, u => SqlFunc.Subqueryable<WmsContainer>()
                .Where(con => con.Id == u.ContainerId && con.WarehouseId == input.WarehouseId)
                .Any());
    }

    /// <summary>
    /// 新增：校验同一容器下（容器 + 物料 + 批次）不重复（对齐库内 uk_container_sku_batch 的 ifnull 口径）。
    /// 【账实护栏】装载明细是库存的唯一实物口径，手工新增带数量的行等于凭空造货（不会写库存账/流水），
    /// 因此只允许建档 0 数量行，实际装载必须走收货/盘点/出入库业务。
    /// </summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增")]
    public override async Task<long> Add(WmsContainerContent entity)
    {
        if (entity.Quantity > 0 || entity.LockedQuantity > 0)
            throw Oops.Oh("不能手工新增带数量/锁定量的装载行，请通过收货、出库任务等业务流程装载（会同步库存账与流水）");
        // 批次为空与不为空分开比对：表达式树里写 null 三元判断翻译不稳定，按两种口径各查一次
        var exists = entity.BatchId == null
            ? await Rep.IsAnyAsync(u => u.ContainerId == entity.ContainerId && u.SkuId == entity.SkuId && u.BatchId == null)
            : await Rep.IsAnyAsync(u => u.ContainerId == entity.ContainerId && u.SkuId == entity.SkuId && u.BatchId == entity.BatchId);
        if (exists) throw Oops.Oh("该容器下已存在相同物料+批次的装载记录");

        return await base.Add(entity);
    }

    /// <summary>
    /// 编辑：基类按「非默认值字段」更新。数量 / 锁定量的变化会直接改变实物账或让在途出库锁失效，
    /// 因此只允许维护备注/状态等非数量字段；改数量必须走盘点差异入账等业务入口，
    /// 锁定量只能由 WmsTaskService.LockOutboundContentAsync / SettleOutboundTaskAsync 维护。
    /// </summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑")]
    public override async Task<bool> Update(WmsContainerContent entity)
    {
        var old = await Rep.GetByIdAsync(entity.Id) ?? throw Oops.Oh("装载明细不存在");
        if (entity.Quantity > 0 && entity.Quantity != old.Quantity)
            throw Oops.Oh("不能手工修改在库数量，请使用盘点/损益调整等业务单据变更（会同步库存账与流水）");
        if (entity.LockedQuantity > 0 && entity.LockedQuantity != old.LockedQuantity)
            throw Oops.Oh("锁定数量由出库任务自动维护，不能手工修改");
        return await base.Update(entity);
    }

    /// <summary>删除：还有在库数量或被出库任务锁定的装载行禁止物理删除，否则库存台账会凭空少货/任务结算失败</summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除")]
    public override async Task<bool> Delete([FromQuery] long id)
    {
        var row = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("装载明细不存在");
        if (row.Quantity > 0 || row.LockedQuantity > 0)
            throw Oops.Oh("该装载行还有在库数量或出库锁定量，不能删除；请先通过盘点清零或完成出库任务结算");
        return await base.Delete(id);
    }
}
