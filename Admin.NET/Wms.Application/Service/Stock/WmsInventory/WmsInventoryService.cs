namespace Wms.Application;

/// <summary>
/// 库存总台账服务（原型：库存管理 → 库存总台账）
///
/// 【职责边界】
///   主要负责「查」：库存余量与出入库流水的多条件查询。
///   所有「改」的动作（冻结/解冻/移位）统一跳转到库存操作服务，避免同一功能出现两套实现；
///   例外是「刷新统计总库存」——它不产生业务增减，只按实物装载明细重算统计值，
///   因此直接转调 WmsStockService 门面，仍然只有一个写 wms_inventory 的入口。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsInventoryService : IDynamicApiController, ITransient
{
    private readonly SqlSugarRepository<WmsInventory> _invRep;
    private readonly SqlSugarRepository<WmsInventoryHistory> _hisRep;
    private readonly SqlSugarRepository<WmsItemSku> _skuRep;
    // 出库选料的数据源：托盘/库位装载明细（不是整体库存台账 wms_inventory）
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    private readonly WmsStockService _stock;
    private readonly WmsItemStockWarningService _warningService;

    public WmsInventoryService(SqlSugarRepository<WmsInventory> invRep, SqlSugarRepository<WmsInventoryHistory> hisRep,
        SqlSugarRepository<WmsItemSku> skuRep, SqlSugarRepository<WmsContainerContent> contentRep, WmsStockService stock,
        WmsItemStockWarningService warningService)
    {
        _invRep = invRep;
        _hisRep = hisRep;
        _skuRep = skuRep;
        _contentRep = contentRep;
        _stock = stock;
        _warningService = warningService;
    }

    /// <summary>
    /// 库存分页查询：可按仓库/物料/批次过滤，关键字同时匹配物料编码与名称；
    /// 【新库存模型】库存只关心「规格和数量」（仓库+物料+批次维度），库位/容器信息在托盘装载明细上，此处不再按其过滤；
    /// 分页后回填库存预警（按「仓库 + 物料」合计比较阈值，见 WmsItemStockWarningService）。
    /// </summary>
    [DisplayName("库存分页查询")]
    public async Task<SqlSugarPagedList<WmsInventoryPageVo>> GetPage([FromQuery] WmsInventoryPageInput input)
    {
        var page = (await BuildPageQuery(input).ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsInventory, WmsInventoryPageVo>();

        await FillStockWarningsAsync(page.Items);
        return page;
    }

    /// <summary>
    /// 构造台账分页查询：仓库/物料/批次/关键字过滤 + 排序。
    /// 排序：仓库 → 物料 → 主键，同仓库的行连续排列——前端台账按此顺序做「同仓库合并单元格」
    /// （合并依赖行连续，排序一旦改动前端合并效果即失效，见 inventory/index.vue spanMethod）。
    /// </summary>
    private ISugarQueryable<WmsInventory> BuildPageQuery(WmsInventoryPageInput input)
        => _invRep.AsQueryable()
            .Includes(u => u.Sku)
            .Includes(u => u.Warehouse) // 台账带出归属仓库名（left join，不进 Where 安全）
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.SkuId > 0, u => u.SkuId == input.SkuId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.BatchNo), u => u.BatchNo == input.BatchNo)
            // 只要有实物就显示：Qty 是实物在库总数（装载数量之和），出库完成、装载清零后为 0，自动不再显示。
            .Where(u => u.Qty > 0)
            // 关键字：物料编码/名称 走子查询
            // ⚠️ 不能写成 u.Sku.Code.Contains(...)：SqlSugar 对「Include 进来的导航属性」不会自动
            //    在 WHERE 里生成 JOIN，会直译成 Sku.Code 列 → Unknown column 'Sku' 报 500。
            //    统一用 SqlFunc.Subqueryable 生成 EXISTS 子查询，任何查询形态下 SQL 都合法。
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u =>
                SqlFunc.Subqueryable<WmsItemSku>()
                    .Where(s => s.Id == u.SkuId
                                && (s.Code.Contains(input.Keyword) || s.Name.Contains(input.Keyword)))
                    .Any())
            .OrderBy(u => u.WarehouseId)
            .OrderBy(u => u.SkuId)
            .OrderBy(u => u.Id);

    /// <summary>
    /// 回填库存预警：台账一行是一个批次，而预警阈值配置在「仓库 + 物料」上，
    /// 所以按合计可用库存判断，同一物料的多批次行显示同一个级别；
    /// 未配置或停用的物料不预警（字段保持为空/正常），页面显示「未配置」。
    /// </summary>
    private async Task FillStockWarningsAsync(IEnumerable<WmsInventoryPageVo>? items)
    {
        var rows = items?.ToList() ?? new List<WmsInventoryPageVo>();
        if (rows.Count == 0) return;

        var map = await _warningService.GetSnapshotAsync(rows.Select(u => (u.WarehouseId, u.SkuId)));
        foreach (var row in rows)
        {
            if (!map.TryGetValue((row.WarehouseId, row.SkuId), out var snapshot)) continue;

            row.MinStock = snapshot.MinStock;
            row.MaxStock = snapshot.MaxStock;
            row.WarningEnabled = snapshot.Enabled;
            row.SkuStockQty = snapshot.StockQty;
            row.SkuAvailableQty = snapshot.AvailableQty;
            row.WarningLevel = snapshot.WarningLevel;
        }
    }

    /// <summary>
    /// 【出库选料】按「仓库 + 物料规格」分组统计实物库存分页。
    /// 【数据源】wms_container_content（托盘/库位装载明细），不是 wms_inventory 整体台账：
    ///   仓库归属挂在容器上，用 EXISTS 子查询按 Container.WarehouseId 过滤；
    ///   同一 SKU 的多批次 / 多托盘 / 多库位合并成一行，不额外限制是否已在库位上。
    /// 【口径】库存数量 = SUM(quantity)（实物）；可用数量 = 库存数量 - 台账(locked_qty + frozen_qty)，
    ///   锁定量与冻结量按当前页 SKU 从 wms_inventory 批量回查后合并（见 FillLedgerLockAsync）。
    ///   已清空(Status=Cleared)行不计入；只返回规格号码 / 名称 / 规格 / 库存量 / 可用量。
    /// 【性能】聚合与分页下推数据库，物料信息与台账锁定只按当前页 SkuId 批量回查。
    /// </summary>
    [DisplayName("出库选料分组库存（按托盘装载明细）")]
    public async Task<SqlSugarPagedList<WmsSkuStockGroupVo>> GetSkuGroupPage([FromQuery] WmsSkuStockGroupInput input)
    {
        var page = await BuildSkuStockGroupQuery(input).ToPagedListAsync(input.Page, input.PageSize);
        await FillSkuInfoAsync(page.Items);
        await FillLedgerLockAsync(input.WarehouseId, page.Items);
        return page;
    }

    /// <summary>构造分组查询：按 SkuId 聚合装载明细；仓库走容器子查询，关键字命中规格号码 / 物料名称</summary>
    private ISugarQueryable<WmsSkuStockGroupVo> BuildSkuStockGroupQuery(WmsSkuStockGroupInput input)
        => _contentRep.AsQueryable()
            .WhereIF(input.WarehouseId > 0, c => SqlFunc.Subqueryable<WmsContainer>()
                .Where(con => con.Id == c.ContainerId && con.WarehouseId == input.WarehouseId)
                .Any())
            .Where(c => c.Status != WmsContainerContentStatusEnum.Cleared)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), c =>
                SqlFunc.Subqueryable<WmsItemSku>()
                    .Where(s => s.Id == c.SkuId
                                && (s.Code.Contains(input.Keyword) || s.Name.Contains(input.Keyword)))
                    .Any())
            .GroupBy(c => c.SkuId)
            .OrderBy(c => c.SkuId)
            .Select(g => new WmsSkuStockGroupVo
            {
                SkuId = g.SkuId,
                Qty = SqlFunc.AggregateSum(g.Quantity)
            });

    /// <summary>
    /// 回填当前页 SKU 的台账锁定量：可用 = 实物 − (锁定 + 冻结)，分组求和下推数据库。
    /// 装载 locked_quantity 只是物理行在途占位，与台账锁定是同一笔占用，不再叠加扣减。
    /// </summary>
    private async Task FillLedgerLockAsync(long? warehouseId, IEnumerable<WmsSkuStockGroupVo>? items)
    {
        var rows = items?.ToList() ?? new List<WmsSkuStockGroupVo>();
        if (rows.Count == 0) return;

        var ids = rows.Select(u => u.SkuId).Distinct().ToList();
        var wh = warehouseId ?? 0;
        var lockMap = (await _invRep.AsQueryable()
                .Where(u => ids.Contains(u.SkuId))
                .WhereIF(wh > 0, u => u.WarehouseId == wh)
                .GroupBy(u => u.SkuId)
                .Select(g => new
                {
                    SkuId = g.SkuId,
                    Locked = SqlFunc.AggregateSum(g.LockedQty + g.FrozenQty)
                })
                .ToListAsync())
            .ToDictionary(g => g.SkuId, g => g.Locked);

        foreach (var row in rows)
            row.LockedQty = lockMap.GetValueOrDefault(row.SkuId);
    }

    /// <summary>回填当前页 SKU 的规格号码 / 名称 / 规格（一次 IN 查询，逐行按 Id 取值）</summary>
    private async Task FillSkuInfoAsync(IEnumerable<WmsSkuStockGroupVo>? items)
    {
        var rows = items?.ToList() ?? new List<WmsSkuStockGroupVo>();
        if (rows.Count == 0) return;

        var ids = rows.Select(u => u.SkuId).Distinct().ToList();
        var map = (await _skuRep.AsQueryable().Where(s => ids.Contains(s.Id)).ToListAsync())
            .ToDictionary(s => s.Id);
        foreach (var row in rows)
        {
            if (!map.TryGetValue(row.SkuId, out var sku)) continue;
            row.SkuCode = sku.Code;
            row.SkuName = sku.Name;
            row.Spec = sku.Spec;
        }
    }

    /// <summary>
    /// 库存汇总统计：按仓库统计库存总行数、实物总数、锁定数量、冻结数量，供工作台与台账页头展示。
    /// 【口径】实物总数 = SUM(Qty)（Qty 已是实物口径），可用 = 实物 − 锁定 − 冻结。
    /// 【性能】聚合下推数据库（GROUP BY SUM/COUNT），避免库存行多时把全表拉进内存。
    /// </summary>
    [DisplayName("库存汇总")]
    public async Task<List<WmsStockSummary>> GetSummary([FromQuery] long warehouseId)
    {
        return await _invRep.AsQueryable()
            .WhereIF(warehouseId > 0, u => u.WarehouseId == warehouseId)
            .GroupBy(u => u.WarehouseId)
            .Select(g => new WmsStockSummary
            {
                WarehouseId = g.WarehouseId,
                // SqlSugar 聚合列：COUNT(*) / SUM(qty) / SUM(locked_qty) / SUM(frozen_qty)，全部在数据库侧完成
                ItemCount = SqlFunc.AggregateCount(g.Id),
                TotalQty = SqlFunc.AggregateSum(g.Qty),
                LockedQty = SqlFunc.AggregateSum(g.LockedQty),
                FrozenQty = SqlFunc.AggregateSum(g.FrozenQty)
            })
            .ToListAsync();
    }

    /// <summary>
    /// 刷新统计当前总库存：按装载明细覆盖重算 wms_inventory.Qty（实物在库总数）。
    /// 【口径】Qty = SUM(Quantity)（装载数量之和）；LockedQty 是出库审核锁定、由业务直接维护，
    ///   本接口不覆盖；FrozenQty 同样单独处理。
    /// 【用途】台账与实物装载出现出入、或需要对齐历史脏账时手动触发；每个变化的库存行都写一条流水留痕。
    /// </summary>
    /// <param name="warehouseId">0/不传 = 全部仓库；按台账当前仓库筛选刷新时传该仓库Id</param>
    /// <returns>实际发生变化的库存行数</returns>
    [ApiDescriptionSettings(Name = "RefreshTotal"), HttpPost]
    [DisplayName("刷新统计总库存")]
    public async Task<int> RefreshTotal([FromQuery] long warehouseId = 0)
        => await _stock.RefreshTotalFromContentAsync(warehouseId);

    /// <summary>
    /// 单条库存的流水明细（点击台账行查看该货位的变动历史；与独立流水模块共用同一个列表页 Vo）
    /// </summary>
    [DisplayName("库存流水明细")]
    public async Task<List<WmsInventoryHistoryPageVo>> GetHistoryByInventory([FromQuery] long inventoryId)
    {
        var inv = await _invRep.GetByIdAsync(inventoryId) ?? throw Oops.Oh("库存记录不存在");
        return await _hisRep.AsQueryable()
            .LeftJoin<WmsItemSku>((h, s) => h.SkuId == s.Id)
            .LeftJoin<WmsWarehouse>((h, s, w) => h.WarehouseId == w.Id)
            // 【新库存模型】流水按「仓库+物料+批次」匹配库存行（库存行已无库位/容器维度，流水仍保留现场位置留痕）
            .Where(h => h.WarehouseId == inv.WarehouseId
                        && h.SkuId == inv.SkuId && h.BatchNo == inv.BatchNo)
            .OrderBy(h => h.CreateTime, OrderByType.Desc)
            .Select<WmsInventoryHistoryPageVo>((h, s, w) =>
                new WmsInventoryHistoryPageVo
            {
                // —— 基类：实体同构字段 ——
                Id = h.Id,
                BizNo = h.BizNo,
                BizType = h.BizType,
                BizId = h.BizId,
                SkuId = h.SkuId,
                WarehouseId = h.WarehouseId,
                LocationId = h.LocationId,
                LocationCode = h.LocationCode,
                BatchNo = h.BatchNo,
                ContainerCode = h.ContainerCode,
                OperType = h.OperType,
                Direction = h.Direction,
                ChangeQty = h.ChangeQty,
                ChangeFrozenQty = h.ChangeFrozenQty,
                BeforeQty = h.BeforeQty,
                AfterQty = h.AfterQty,
                AfterFrozenQty = h.AfterFrozenQty,
                Remark = h.Remark,
                CreateTime = h.CreateTime,
                CreateUserName = h.CreateUserName,
                // —— 扩展类：联表展示列 ——
                SkuCode = s.Code,
                SkuName = s.Name,
                Spec = s.Spec,
                WarehouseName = w.Name
            })
            .ToListAsync();
    }
}
