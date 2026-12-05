namespace Wms.Application;

/// <summary>
/// 分仓物料库存预警配置服务（设备与配置 → 库存预警配置）
///
/// 【职责】
///   1. 配置维护：按「仓库 + 物料」增删改查阈值（最低/最高库存），唯一键 uk_sku_warehouse；
///   2. 预警判断：统一提供 <see cref="GetSnapshotAsync"/>，库存台账与配置页共用同一口径，
///      避免两个页面各写一套「查配置 + 汇总库存 + 比较阈值」出现不一致。
/// 【口径】比较对象是「该仓库该物料各批次合计的可用库存」（账面 qty − frozen_qty，qty 已扣锁定）：
///   冻结/待处理货实际出不了库，按总数会漏报；展示的合计库存为实物总数 = qty + locked_qty。
/// 【边界】未配置或已停用的物料不预警；台账显示有装载数据的行（含全部锁定），零装载的低库存提示在配置页可见。
/// 表无 is_delete 列 → 继承 WmsHardCrudService（物理删除）。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsItemStockWarningService
    : WmsHardCrudService<WmsItemStockWarning, WmsItemStockWarningPageInput, WmsItemStockWarningPageVo>
{
    private readonly SqlSugarRepository<WmsInventory> _invRep;

    public WmsItemStockWarningService(SqlSugarRepository<WmsItemStockWarning> rep, SqlSugarRepository<WmsInventory> invRep)
        : base(rep) => _invRep = invRep;

    /// <summary>
    /// 分页查询：仓库 / 物料 / 状态 / 关键字过滤，按仓库→物料排序；
    /// 分页后再批量回填「当前合计库存 / 合计可用 / 预警级别」，避免逐行查库存。
    /// </summary>
    public override async Task<SqlSugarPagedList<WmsItemStockWarningPageVo>> GetPage([FromQuery] WmsItemStockWarningPageInput input)
    {
        var page = (await ApplyFilter(
                Rep.AsQueryable()
                    .Includes(u => u.Warehouse)
                    .Includes(u => u.Sku),
                input)
            .OrderBy(u => u.WarehouseId)
            .OrderBy(u => u.SkuId)
            .OrderBy(u => u.Id)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsItemStockWarning, WmsItemStockWarningPageVo>();

        await FillPageSnapshotsAsync(page.Items);
        return page;
    }

    /// <summary>查询条件：仓库 / 物料 / 状态 / 关键字（物料编码、名称走 EXISTS 子查询，导航不能直接进 Where）</summary>
    protected override ISugarQueryable<WmsItemStockWarning> ApplyFilter(ISugarQueryable<WmsItemStockWarning> query,
        WmsItemStockWarningPageInput input)
    {
        return query
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.SkuId > 0, u => u.SkuId == input.SkuId)
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u =>
                SqlFunc.Subqueryable<WmsItemSku>()
                    .Where(s => s.Id == u.SkuId
                                && (s.Code.Contains(input.Keyword) || s.Name.Contains(input.Keyword)))
                    .Any());
    }

    /// <summary>新增：校验仓库/物料/阈值合法性与「同仓库同物料」唯一后入库</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增")]
    public override async Task<long> Add(WmsItemStockWarning entity)
    {
        await EnsureValidAsync(entity);
        return await base.Add(entity);
    }

    /// <summary>
    /// 编辑：同样先做唯一与阈值校验；
    /// 使用 UpdateColumns 显式更新业务列——基类 IgnoreColumns(true) 会忽略空值，
    /// 导致「清空最高库存」保存不进去（MaxStock 永远是旧值）；
    /// 三个 Update* 审计列一并列出，由 AOP 赋值（与 WmsAisleService.Update 一致）。
    /// </summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑")]
    public override async Task<bool> Update(WmsItemStockWarning entity)
    {
        await EnsureValidAsync(entity);
        return await Rep.AsUpdateable(entity)
            .UpdateColumns(u => new { u.WarehouseId, u.SkuId, u.MinStock, u.MaxStock, u.Status, u.UpdateTime, u.UpdateUserId, u.UpdateUserName })
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>
    /// 【预警快照 · 台账与配置页共用】按一批「仓库 + 物料」返回阈值、合计库存与预警级别。
    /// 实现：一次取配置、一次按仓库+物料聚合库存（有装载数据即统计，含全部锁定的行），然后按键内存拼装。
    /// </summary>
    internal async Task<Dictionary<(long WarehouseId, long SkuId), WmsStockWarningSnapshot>> GetSnapshotAsync(
        IEnumerable<(long WarehouseId, long SkuId)> keys)
    {
        var pairs = keys?.Distinct().ToList() ?? new List<(long WarehouseId, long SkuId)>();
        if (pairs.Count == 0) return new Dictionary<(long, long), WmsStockWarningSnapshot>();

        var warehouseIds = pairs.Select(u => u.WarehouseId).Distinct().ToList();
        var skuIds = pairs.Select(u => u.SkuId).Distinct().ToList();

        var configs = (await Rep.AsQueryable()
                .Where(u => warehouseIds.Contains(u.WarehouseId) && skuIds.Contains(u.SkuId))
                .ToListAsync())
            .ToDictionary(u => (u.WarehouseId, u.SkuId));

        var stocks = await _invRep.AsQueryable()
            // 有实物就统计：Qty 已是实物口径（装载数量之和），出库清零后不再显示
            .Where(u => warehouseIds.Contains(u.WarehouseId) && skuIds.Contains(u.SkuId) && u.Qty > 0)
            .GroupBy(u => new { u.WarehouseId, u.SkuId })
            .Select(u => new
            {
                u.WarehouseId,
                u.SkuId,
                // 实物总数 = SUM(Qty)
                Qty = SqlFunc.AggregateSum(u.Qty),
                // 可用 = Qty - 锁定 - 冻结
                AvailableQty = SqlFunc.AggregateSum(u.Qty - u.LockedQty - u.FrozenQty)
            })
            .ToListAsync();
        var stockMap = stocks.ToDictionary(u => (u.WarehouseId, u.SkuId));

        var result = new Dictionary<(long, long), WmsStockWarningSnapshot>(pairs.Count);
        foreach (var pair in pairs)
        {
            var snapshot = WmsStockWarningSnapshot.Empty();
            if (stockMap.TryGetValue(pair, out var stock))
            {
                snapshot.StockQty = stock.Qty;
                snapshot.AvailableQty = stock.AvailableQty;
            }

            if (configs.TryGetValue(pair, out var config))
            {
                snapshot.HasConfig = true;
                snapshot.Enabled = config.Status == StatusEnum.Enable;
                snapshot.MinStock = config.MinStock;
                snapshot.MaxStock = config.MaxStock;
                snapshot.WarningLevel = Evaluate(snapshot.AvailableQty, config);
            }

            result[pair] = snapshot;
        }
        return result;
    }

    /// <summary>给配置页当前页回填实时库存与预警级别（分页后一次批量算，避免逐行查询）</summary>
    private async Task FillPageSnapshotsAsync(IEnumerable<WmsItemStockWarningPageVo>? items)
    {
        var rows = items?.ToList() ?? new List<WmsItemStockWarningPageVo>();
        if (rows.Count == 0) return;

        var map = await GetSnapshotAsync(rows.Select(u => (u.WarehouseId, u.SkuId)));
        foreach (var row in rows)
        {
            var snapshot = map.GetValueOrDefault((row.WarehouseId, row.SkuId)) ?? WmsStockWarningSnapshot.Empty();
            row.StockQty = snapshot.StockQty;
            row.AvailableQty = snapshot.AvailableQty;
            row.WarningLevel = snapshot.WarningLevel;
        }
    }

    /// <summary>
    /// 预警判断（唯一口径）：
    ///   • 配置停用 → 不预警；
    ///   • 可用库存 &lt; 最低库存 → 低库存（最低为 0 表示不设下限）；
    ///   • 最高库存有值且可用库存 &gt; 最高 → 超储；
    ///   • 其余正常。
    /// </summary>
    private static WmsStockWarningLevelEnum Evaluate(decimal availableQty, WmsItemStockWarning config)
    {
        if (config.Status != StatusEnum.Enable) return WmsStockWarningLevelEnum.None;
        if (availableQty < config.MinStock) return WmsStockWarningLevelEnum.BelowMin;
        if (config.MaxStock.HasValue && availableQty > config.MaxStock.Value) return WmsStockWarningLevelEnum.AboveMax;
        return WmsStockWarningLevelEnum.None;
    }

    /// <summary>保存前校验：仓库/物料必填、阈值合法、同仓库同物料不可重复配置</summary>
    private async Task EnsureValidAsync(WmsItemStockWarning entity)
    {
        if (entity.WarehouseId <= 0) throw Oops.Oh("请选择仓库");
        if (entity.SkuId <= 0) throw Oops.Oh("请选择物料");
        if (entity.MinStock < 0) throw Oops.Oh("最低库存不能小于 0");
        if (entity.MinStock != decimal.Truncate(entity.MinStock)) throw Oops.Oh("最低库存必须是整数");
        if (entity.MaxStock.HasValue && entity.MaxStock.Value != decimal.Truncate(entity.MaxStock.Value))
            throw Oops.Oh("最高库存必须是整数");
        if (entity.MaxStock.HasValue && entity.MaxStock.Value < entity.MinStock)
            throw Oops.Oh("最高库存不能小于最低库存");

        if (await Rep.IsAnyAsync(u => u.Id != entity.Id && u.WarehouseId == entity.WarehouseId && u.SkuId == entity.SkuId))
            throw Oops.Oh("同仓库同物料已配置库存预警，请直接编辑该记录");
    }
}
