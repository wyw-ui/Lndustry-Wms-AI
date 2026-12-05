using System.Collections.Concurrent;

namespace Wms.Application;

/// <summary>
/// 库位服务（原型：系统设置 → 仓储信息 → 库位管理，含「新增库位 / 批量配置 / 编辑库位」）
/// 说明：批量配置用于建仓时一次性生成连续库位，按列层矩阵生成，编码如 1-2-1（排-列-层）。
///       本表 DDL 无 is_delete 软删列，基类为物理删除版 WmsHardCrudService；
///       删除前做引用校验（库位上还有库存则不允许删），避免产生孤儿库存。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsLocationService : WmsHardCrudService<WmsLocation, WmsLocationPageInput, WmsLocationPageVo>
{
    private readonly SqlSugarRepository<WmsAisle> _aisleRep;
    // 库区库位维护：校验库区存在并按库区所属仓库限定可加入的库位
    private readonly SqlSugarRepository<WmsZone> _zoneRep;
    private readonly SqlSugarRepository<WmsItemSku> _skuRep;
    private readonly SqlSugarRepository<WmsContainer> _containerRep;
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    // 批次主数据：托盘装载明细按 BatchId 挂接，出入库/盘点同步装载行时用它把「批次号」翻译成 Id
    private readonly SqlSugarRepository<WmsBatch> _batchRep;
    // 【库位看板】本服务只做编排：出入库单、库存流水（log）、设备任务分别归口各自 service 创建，
    // 这里拿返回值组装结果——单、账、任务三条路径可独立复用与测试（见下方 region「库位看板」）。
    private readonly WmsStockService _stock;
    private readonly WmsTaskService _taskCenter;
    private readonly WmsInboundOrderService _inboundService;
    private readonly WmsOutboundOrderService _outboundService;
    // 库位看板移库：单号/明细快照归口库存操作单服务，设备任务仍由任务中心创建
    private readonly WmsMovementService _movementService;
    // 看板只读依赖：任务/明细直读做卡片状态，出入库单直读取单号（业务写操作仍归口各自 service）
    // 库位预占：移库目标查询阶段统一排除被未完成任务预占的库位（与上架/出库候选查询同一口径）
    private readonly WmsLocationReservationService _reservation;
    private readonly SqlSugarRepository<WmsTask> _taskRep;
    private readonly SqlSugarRepository<WmsTaskDetail> _taskDetailRep;
    private readonly SqlSugarRepository<WmsInboundOrder> _inboundRep;
    private readonly SqlSugarRepository<WmsOutboundOrder> _outboundRep;
    // 库位托盘状态实时读取（OPC UA 优先，离线回退台账）
    private readonly OpcUaService _opcUa;

    public WmsLocationService(SqlSugarRepository<WmsLocation> rep,
       
        SqlSugarRepository<WmsAisle> aisleRep,
        SqlSugarRepository<WmsZone> zoneRep,
        SqlSugarRepository<WmsItemSku> skuRep,
        SqlSugarRepository<WmsContainer> containerRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        SqlSugarRepository<WmsBatch> batchRep,
        WmsLocationReservationService reservation,
        SqlSugarRepository<WmsTask> taskRep,
        SqlSugarRepository<WmsTaskDetail> taskDetailRep,
        SqlSugarRepository<WmsInboundOrder> inboundRep,
        SqlSugarRepository<WmsOutboundOrder> outboundRep,
        WmsStockService stock,
        WmsTaskService taskCenter,
        WmsInboundOrderService inboundService,
        WmsOutboundOrderService outboundService,
        WmsMovementService movementService,
        OpcUaService opcUa) : base(rep)
    {
        _aisleRep = aisleRep;
        _zoneRep = zoneRep;
        _skuRep = skuRep;
        _containerRep = containerRep;
        _contentRep = contentRep;
        _batchRep = batchRep;
        _reservation = reservation;
        _taskRep = taskRep;
        _taskDetailRep = taskDetailRep;
        _inboundRep = inboundRep;
        _outboundRep = outboundRep;
        _stock = stock;
        _taskCenter = taskCenter;
        _inboundService = inboundService;
        _outboundService = outboundService;
        _movementService = movementService;
        _opcUa = opcUa;
    }

    /// <summary>
    /// 列表查询：① 按下推条件分页取库位 → ② 映射扩展 Vo → ③ 当前页批量回填托盘状态/编码。
    /// 仓库名/巷道名/库区名由 Includes 带出，避免前端逐行二次查询。
    /// </summary>
    public override async Task<SqlSugarPagedList<WmsLocationPageVo>> GetPage([FromQuery] WmsLocationPageInput input)
    {
        // ① 按下推条件分页取库位
        var page = (await ApplyFilter(Rep.AsQueryable()
                .Includes(u => u.Warehouse).Includes(u => u.Aisle).Includes(u => u.Zone), input)
            .OrderBy(u => u.WarehouseId)
            .OrderBy(u => u.RowNo)
            .OrderBy(u => u.ColNo)
            .OrderBy(u => u.LayerNo)
            .OrderBy(u => u.DepthNo)
            .OrderBy(u => u.Code)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsLocation, WmsLocationPageVo>();

        // ②③ 当前页批量回填托盘状态（固定一条 SQL，与页大小无关）
        await FillPalletStateAsync(page.Items);
        return page;
    }

    /// <summary>
    /// 查询条件：① 仓库/巷道/库区 → ② 关键字 → ③ 类型/状态 → ④ 可选「仅无托盘」。
    /// 有无托盘以 wms_container.current_location_id 为唯一口径，用 EXISTS 子查询下推数据库，
    /// onlyNoPallet=false/不传时保持原分页结果，不影响库位管理页既有查询。
    /// </summary>
    protected override ISugarQueryable<WmsLocation> ApplyFilter(ISugarQueryable<WmsLocation> query, WmsLocationPageInput input)
    {
        return query
            // ① 归属范围
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.AisleId > 0, u => u.AisleId == input.AisleId)
            .WhereIF(input.ZoneId > 0, u => u.ZoneId == input.ZoneId)
            // ② 关键字
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.Code.Contains(input.Keyword) || (u.Name != null && u.Name.Contains(input.Keyword)) || (u.Remark != null && u.Remark.Contains(input.Keyword)))
            // ③ 类型/状态
            .WhereIF(!string.IsNullOrWhiteSpace(input.LocationType), u => u.LocationType == input.LocationType)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Status), u => u.Status == input.Status)
            // ④ 仅无托盘：排除当前有容器占用的库位；不勾时不加条件
            .WhereIF(input.OnlyNoPallet, u => !SqlFunc.Subqueryable<WmsContainer>()
                .Where(c => c.CurrentLocationId == u.Id)
                .Any());
    }

    #region 库区库位维护（库区管理 →「查看」弹框内 添加/移除）

    /// <summary>
    /// 【库区库位 · 添加弹框】查询可加入指定库区的候选库位：
    /// 只列该库区所属仓库下的库位，并排除已属于本库区的行（ZoneId 为 NULL 或属于其它库区的都可选）；
    /// 支持关键字（编码/名称/备注），排序与库位管理页一致（排→列→层→深度→编码），分页返回避免全量。
    /// </summary>
    [DisplayName("查询可加入库区的库位")]
    public async Task<SqlSugarPagedList<WmsLocationPageVo>> GetZoneCandidates([FromQuery] ZoneLocationCandidateInput input)
    {
        var zone = await _zoneRep.GetByIdAsync(input.ZoneId) ?? throw Oops.Oh("库区不存在");

        return (await Rep.AsQueryable()
            .Includes(u => u.Warehouse).Includes(u => u.Aisle).Includes(u => u.Zone)
            .Where(u => u.WarehouseId == zone.WarehouseId && (u.ZoneId == null || u.ZoneId != zone.Id))
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.Code.Contains(input.Keyword!) || (u.Name != null && u.Name.Contains(input.Keyword!)) || (u.Remark != null && u.Remark.Contains(input.Keyword!)))
            .OrderBy(u => u.RowNo)
            .OrderBy(u => u.ColNo)
            .OrderBy(u => u.LayerNo)
            .OrderBy(u => u.DepthNo)
            .OrderBy(u => u.Code)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsLocation, WmsLocationPageVo>();
    }

    /// <summary>
    /// 【库区库位 · 添加】把一批库位归入指定库区（只改 zone_id，不动库位其他信息）：
    /// 库区必须存在；所选库位必须全部存在且属于库区所属仓库（防止把别仓库的库位挂进来）；
    /// 已属于本库区的行自动跳过（幂等，重复提交不报错）。
    /// </summary>
    [ApiDescriptionSettings(Name = "AssignZone"), HttpPost]
    [DisplayName("添加库位到库区")]
    public async Task<int> AssignZone(AssignZoneInput input)
    {
        if (input.LocationIds == null || input.LocationIds.Count == 0) throw Oops.Oh("请选择要添加的库位");
        var zone = await _zoneRep.GetByIdAsync(input.ZoneId) ?? throw Oops.Oh("库区不存在");

        var ids = input.LocationIds.Distinct().ToList();
        var locs = await Rep.GetListAsync(u => ids.Contains(u.Id));
        if (locs.Count != ids.Count) throw Oops.Oh("部分库位不存在，请刷新后重试");

        var otherWarehouse = locs.FirstOrDefault(u => u.WarehouseId != zone.WarehouseId);
        if (otherWarehouse != null) throw Oops.Oh($"库位【{otherWarehouse.Code}】不属于该库区所属仓库，不能加入");

        var changed = locs.Where(u => u.ZoneId != zone.Id).ToList();
        if (changed.Count == 0) return 0;
        foreach (var loc in changed) loc.ZoneId = zone.Id;
        // 只更新 zone_id：batch UpdateColumns 显式列出列，null/非 null 都能正确落库
        return await Rep.AsUpdateable(changed).UpdateColumns(u => new { u.ZoneId }).ExecuteCommandAsync();
    }

    /// <summary>
    /// 【库区库位 · 移除】把一批库位从指定库区移出（zone_id 置 NULL，库位本身保留）：
    /// 仅处理当前确实属于该库区的行，避免误改其它库区的归属；移除后库位回到「未划分库区」。
    /// </summary>
    [ApiDescriptionSettings(Name = "RemoveFromZone"), HttpPost]
    [DisplayName("从库区移除库位")]
    public async Task<int> RemoveFromZone(RemoveZoneInput input)
    {
        if (input.LocationIds == null || input.LocationIds.Count == 0) throw Oops.Oh("请选择要移除的库位");
        var zone = await _zoneRep.GetByIdAsync(input.ZoneId) ?? throw Oops.Oh("库区不存在");

        var ids = input.LocationIds.Distinct().ToList();
        var locs = await Rep.GetListAsync(u => ids.Contains(u.Id) && u.ZoneId == zone.Id);
        if (locs.Count == 0) return 0;
        foreach (var loc in locs) loc.ZoneId = null;
        return await Rep.AsUpdateable(locs).UpdateColumns(u => new { u.ZoneId }).ExecuteCommandAsync();
    }

    #endregion

    /// <summary>
    /// 批量生成库位（原型：批量配置）
    /// 【多巷道】同一批可选多个巷道（须同属所选仓库），公共参数（列/层/深度/类型/承重等）只填一份，
    ///          逐巷道各自生成一套库位。
    /// 【列层矩阵】编码 = 排号-列-层（行号取巷道表 row_no，须已设置且所选巷道间不重复），
    ///          如 1-2-1；双深时同一行列层生成前后两个库位，
    ///          编码尾缀深度 = 排号-列-层-1（前位/内侧）~ -2（后位/外侧），对应 depth_no=1/2。
    ///          （原 seq 序号模式已按需求移除，入参中不再有 Mode/前缀/起止序号）
    /// </summary>
    [ApiDescriptionSettings(Name = "BatchAdd"), HttpPost]
    [DisplayName("批量生成库位")]
    public async Task<int> BatchAdd(BatchLocationInput input)
    {
        if (input.WarehouseId <= 0) throw Oops.Oh("请选择所属仓库");
        if (input.Aisles == null || input.Aisles.Count == 0) throw Oops.Oh("请至少选择一个巷道");
        if (input.Aisles.Any(a => a.AisleId <= 0)) throw Oops.Oh("每行都必须选择巷道");
        // 添加巷道总数量不能超过该仓库下巷道总数（每行需选不同巷道，行数上限 = 仓库巷道数，前端添加按钮同口径拦截）
        var warehouseAisleCount = await _aisleRep.CountAsync(a => a.WarehouseId == input.WarehouseId);
        if (input.Aisles.Count > warehouseAisleCount)
            throw Oops.Oh($"添加巷道总数量（{input.Aisles.Count}）不能超过该仓库下巷道总数（{warehouseAisleCount}）");
        // 校验巷道是否重复
        CheckAisle(input);

        var isDouble = input.DepthType == "1";

        // ===== 矩阵公共校验（错误提示与界面上的输入框一一对应） =====
        if (input.ColCount <= 0 || input.LayerCount <= 0) throw Oops.Oh("列数与层数都必须大于 0");
        if (input.ColCount > 100 || input.LayerCount > 100) throw Oops.Oh("列数/层数单次最多 100");
        if (input.DepthType != "1" && input.DepthType != "2") throw Oops.Oh("深度类型只能是单深或双深");

        // 批量上限：所有巷道生成数合计不超过 5000（双深每个位置生成 2 个库位）
        var depthCount = isDouble ? 2 : 1;
        var perCount = (long)input.ColCount * input.LayerCount * depthCount;
        if (perCount * input.Aisles.Count > 5000) throw Oops.Oh("本批合计最多生成 5000 个库位");

        await CheckPositionAsync(input, depthCount);

        // ===== 一次取回全部所选巷道：校验同仓库 + 矩阵模式带出行号（库位 row_no 唯一来源） =====
        var aisleIds = input.Aisles.Select(a => a.AisleId).Distinct().ToList();
        var aisleDict = (await _aisleRep.AsQueryable()
                .Where(a => aisleIds.Contains(a.Id) && a.WarehouseId == input.WarehouseId)
                .ToListAsync())
            .ToDictionary(a => a.Id);
        if (aisleDict.Count != aisleIds.Count) throw Oops.Oh("存在不属于所选仓库的巷道，请检查巷道选择");

        // 巷道 row_no 是库位行号与编码首段，必须已设置，且所选巷道间不能重复（否则位置撞唯一索引）
        var rowNoSet = new HashSet<int>();
        foreach (var id in aisleIds)
        {
            var a = aisleDict[id];
            if (a.RowNo == null || a.RowNo <= 0) throw Oops.Oh($"巷道 [{a.Code}] 未设置排号 row_no，请先在巷道管理维护");
            if (!rowNoSet.Add(a.RowNo.Value)) throw Oops.Oh($"所选巷道存在重复的排号 row_no={a.RowNo}，同一仓库的巷道排号不能重复");
        }

        var locationType = string.IsNullOrWhiteSpace(input.LocationType) ? WmsLocationType.Pallet : input.LocationType;
        var list = new List<WmsLocation>();

        foreach (var row in input.Aisles)
        {
            var rowNo = aisleDict[row.AisleId].RowNo!.Value;
            for (var col = 1; col <= input.ColCount; col++)
            {
                for (var layer = 1; layer <= input.LayerCount; layer++)
                {
                    for (var depth = 1; depth <= depthCount; depth++)
                    {
                        var code = isDouble ? $"{rowNo}-{col}-{layer}-{depth}" : $"{rowNo}-{col}-{layer}";
                        var name = $"{rowNo} 列{col} 层{layer}"
                                   + (isDouble ? (depth == 1 ? " 内侧" : " 外侧") : "");
                        list.Add(NewLocation(input, row.AisleId, locationType, code, name,
                            rowNo, col, layer, depth, isDouble ? "1" : "2"));
                    }
                }
            }
        }

        // 编码唯一，重复生成会由数据库唯一索引直接拦截
        await Rep.Context.Insertable(list).ExecuteCommandAsync();
        return list.Count;

        // 统一构造库位实体（带排/列/层/深度与名称）
        static WmsLocation NewLocation(BatchLocationInput input, long aisleId, string locationType,
            string code, string name, int rowNo, int col, int layer, int depthNo, string depthType) => new()
        {
            WarehouseId = input.WarehouseId,
            AisleId = aisleId,
            ZoneId = input.ZoneId,
            Code = code,
            Name = name,
            RowNo = rowNo,
            ColNo = col,
            LayerNo = layer,
            DepthNo = depthNo,
            DepthType = depthType,
            LocationType = locationType,
            MaxWeight = input.MaxWeight,
            MaxVolume = input.MaxVolume,
            Remark = input.Remark
        };
    }


    #region 库位看板（WMS工作台：库位 → 托盘 → 物料，含快捷出入库/移库/盘点/设备任务）

    /// <summary>
    /// 看板查询：一次取回「库位 + 托盘 + 库位库存物料行」，支持按库位 Id 直查；
    /// 关键字同时匹配库位编码/名称与物料编码/名称（命中物料时返回其所在库位）。
    /// 返回对象为看板专用 Vo（只声明卡片/抽屉消费的字段，不复用共享 Vo，见 WmsLocationBoardVo.cs 头注释）。
    /// </summary>
    public async Task<List<WmsLocationBoardVo>> GetBoard([FromQuery] WmsLocationBoardInput input)
    {
        // ① 查库位（关键字先命中物料再反查库位的依赖链，见 QueryBoardLocationsAsync）
        var locs = await QueryBoardLocationsAsync(input);
        if (locs.Count == 0) return new();

        var locIds = locs.Select(l => l.Id).ToList();
        List<long?> locIdRef = locIds.Select(id => (long?)id).ToList();

        // ② 库存/托盘/装载明细三份分组字典（串行约束与索引说明见该方法）
        var (invByLoc, contByLoc, contentByContainer) = await LoadBoardMaterialDictsAsync(locIds, locIdRef);

        // ③ 托盘状态：OPC UA 按约定节点批量实时读（未启用/离线回退台账，看板不因设备离线而不可用）
        var opcMap = await ReadPalletFromOpcAsync(locs.Select(l => l.Code).ToList());

        // ④ 进行中任务（库位过滤下推与索引说明见 QueryBoardRunningTasksAsync）
        var taskDict = await MapRunningTasksAsync(await QueryBoardRunningTasksAsync(locIdRef), locIds);

        // ⑤ 组装卡片 VO（纯内存投影，见 BuildBoardVos）
        return BuildBoardVos(locs, invByLoc, contByLoc, contentByContainer, opcMap, taskDict);
    }

    /// <summary>
    /// 【查库位】看板第一步：先按关键字命中物料、再反查有这些物料库存的库位（依赖链），
    /// 最后与「库位编码/名称」命中取并集查回库位。
    /// 用 Select 投影只取看板/抽屉消费的列与「仓库/巷道/库区」显示名——
    /// 审计列、承重容积、备注等无关字段不查不映射；字段增减只改这里与前端 BoardLocation 定义。
    /// 导航名一律用扁平别名（WarehouseName…）下推 SQL，再在内存组装 Vo：
    /// 带点别名（Warehouse.Name）会与嵌套 Vo 属性后缀串扰，且未划分库区时要保持 zone=null 契约。
    /// </summary>
    private async Task<List<WmsLocationBoardVo>> QueryBoardLocationsAsync(WmsLocationBoardInput input)
    {
        List<long> skuHitLocIds = new();
        if (!string.IsNullOrWhiteSpace(input.Keyword))
        {
            var k = input.Keyword;
            var skuIds = await _skuRep.AsQueryable()
                .Where(s => s.Code.Contains(k) || s.Name.Contains(k))
                .Select(s => s.Id).ToListAsync();
            var containerIds = new List<long>();
            if (skuIds.Count > 0)
            {
                containerIds = await _contentRep.AsQueryable()
                    .Where(i => skuIds.Contains(i.SkuId) && i.Quantity > 0)
                    .Select(i => i.ContainerId).Distinct().ToListAsync();
            }
                    
            // 关键词命中物料 → 反查装载该物料的托盘所在库位（containerIds 是容器 Id，按容器 Id 查、取其当前库位）
            var locIds = new List<long>();
            if (containerIds.Count > 0)
            {
                var cons = await _containerRep.AsQueryable()
                    .Where(c => containerIds.Contains(c.Id) && c.CurrentLocationId != null)
                    .Select(c => new { c.CurrentLocationId }).ToListAsync();
                locIds = cons.Where(x => x.CurrentLocationId != null)
                    .Select(x => x.CurrentLocationId!.Value).ToList();
            }
            skuHitLocIds.AddRange(locIds);
            
        }

        var rows = await Rep.AsQueryable()
            .WhereIF(input.LocationId > 0, l => l.Id == input.LocationId)
            .WhereIF(input.WarehouseId > 0, l => l.WarehouseId == input.WarehouseId)
            // 巷道级联过滤：前端选中仓库→筛其下巷道，选中巷道→只看该巷道库位（巷道本身已带仓库归属，仓库未选也安全）
            .WhereIF(input.AisleId > 0, l => l.AisleId == input.AisleId)
            .WhereIF(input.ZoneId > 0, l => l.ZoneId == input.ZoneId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                l => l.Code.Contains(input.Keyword) || (l.Name != null && l.Name.Contains(input.Keyword)) || skuHitLocIds.Contains(l.Id))
            .OrderBy(l => l.WarehouseId).OrderBy(l => l.RowNo).OrderBy(l => l.ColNo)
            .OrderBy(l => l.LayerNo).OrderBy(l => l.DepthNo).OrderBy(l => l.Code)
            // 库位列直取；仓库/巷道/库区只带出显示名（导航属性投影 → 标量子查询，不丢行）
            .Select(l => new
            {
                l.Id,
                l.WarehouseId,
                l.AisleId,
                l.ZoneId,
                l.Code,
                l.Name,
                l.LocationType,
                l.RowNo,
                l.ColNo,
                l.LayerNo,
                l.Status,
                WarehouseName = l.Warehouse.Name,
                AisleCode = l.Aisle.Code,
                AisleName = l.Aisle.Name,
                ZoneName = l.Zone.Name
            })
            .ToListAsync();

        // 内存组装看板 Vo：导航名可能为 NULL（库区未划分时 ZoneId 为 NULL → zone 置 null，与原 Includes 契约一致）
        return rows.Select(x => new WmsLocationBoardVo
        {
            Id = x.Id,
            WarehouseId = x.WarehouseId,
            AisleId = x.AisleId,
            ZoneId = x.ZoneId,
            Code = x.Code,
            Name = x.Name,
            LocationType = x.LocationType,
            RowNo = x.RowNo,
            ColNo = x.ColNo,
            LayerNo = x.LayerNo,
            Status = x.Status,
            // 仓库/巷道/库区用看板专用精简 Vo（只声明显示用到的字段，不复用共享 Vo）
            Warehouse = new WmsLocationBoardRefVo { Name = x.WarehouseName ?? "" },
            Aisle = new WmsLocationBoardAisleRefVo { Code = x.AisleCode ?? "", Name = x.AisleName ?? "" },
            Zone = x.ZoneId is null ? null : new WmsLocationBoardRefVo { Name = x.ZoneName ?? "" }
        }).ToList();
    }

    /// <summary>
    /// 【取物料数据】看板第二步：批量取库存行/托盘/装载明细，SQL 内只 Select 看板消费的列并直接投影成
    /// 看板 Vo（不取整实体、不带无关字段），内存侧只做「按库位/按托盘分组」与 NULL 兜底。
    /// 装载明细是盘点选项兜底：托盘上有货但台账无库存行（账实不符/刚清账）时由它补齐卡片物料行。
    /// 【注意】以下各查询必须串行：SqlSugarScope 的连接上下文在同一请求的 async 流内共享，
    ///        并行发起会报「MySqlConnection is already in use」；查询提速改由实体索引承担。
    /// </summary>
    private async Task<(Dictionary<long, List<WmsLocationBoardItemVo>> InvByLoc,
        Dictionary<long, WmsLocationBoardContainerVo> ContByLoc,
        Dictionary<long, List<WmsLocationBoardItemVo>> ContentByContainer)> LoadBoardMaterialDictsAsync(List<long> locIds, List<long?> locIdRef)
    {
        // ① 库位物料行（看板卡片数据源）：【新库存模型】库存行只是全仓规格汇总、不带库位，
        //    库位级「装了什么」的唯一来源=托盘装载明细——按库位查装载行，投影成看板物料行结构；
        //    物料编码/名称/单位、批次号、容器码经导航投影带出（BatchId 可空 → 批次号可能为 NULL，组包处兜底）
        var invs = await _contentRep.AsQueryable()
            .Where(i => locIdRef.Contains(i.LocationId) && i.Quantity > 0
                     && i.Status != WmsContainerContentStatusEnum.Cleared)
            .Select(i => new
            {
                LocationId = i.LocationId ?? 0,
                i.SkuId,
                SkuCode = i.Sku.Code,
                SkuName = i.Sku.Name,
                SkuUnit = i.Sku.Unit,
                BatchNo = i.Batch.BatchNo,
                ContainerCode = i.Container.Code,
                Qty = i.Quantity,
                FrozenQty = i.LockedQuantity
            })
            .ToListAsync();

        // ② 托盘（容器表 current_location_id 命中这些库位）：卡片/抽屉只用 6 列，
        //    载重/尺寸/状态等其余字段不查不映射
        var containers = await _containerRep.AsQueryable()
            .Where(c => locIdRef.Contains(c.CurrentLocationId))
            .Select(c => new
            {
                c.Id,
                LocationId = c.CurrentLocationId,
                c.Code,
                c.Name,
                c.LocationCode,
                c.CurrentUnitQty,
                c.MaxUnitQty,
                c.PreLocationId // 上一库位（移库来源）→ 批量翻译成编码给抽屉备注
            })
            .ToListAsync();
        var preIds = containers.Select(x => x.PreLocationId).Where(id => id > 0).Select(id => id!.Value).Distinct().ToList();
        var preCodes = preIds.Count == 0
            ? new Dictionary<long, string>()
            : (await Rep.AsQueryable().Where(l => preIds.Contains(l.Id)).Select(l => new { l.Id, l.Code }).ToListAsync())
                .ToDictionary(x => x.Id, x => x.Code);

        // ③ 装载明细（仅在有托盘时才查）：只排除已清空行——锁定/待检的装载明细同样是可盘点对象
        var contentByContainer = new Dictionary<long, List<WmsLocationBoardItemVo>>();
        var containerIds = containers.Select(x => x.Id).ToList();
        if (containerIds.Count > 0)
        {
            var contents = await _contentRep.AsQueryable()
                .Where(c => containerIds.Contains(c.ContainerId)
                         && c.Status != WmsContainerContentStatusEnum.Cleared && c.Quantity > 0)
                .Select(c => new
                {
                    c.ContainerId,
                    c.SkuId,
                    SkuCode = c.Sku.Code,
                    SkuName = c.Sku.Name,
                    // 单位：优先装载行快照，历史行没写时回退物料当前单位（快照/导航都可能为 NULL）
                    SnapshotUnit = c.Unit,
                    SkuUnit = c.Sku.Unit,
                    // 批次号经 Batch 导航带出；BatchId 可空（混装不区分批次），为 NULL 时兜底空串
                    BatchNo = c.Batch.BatchNo,
                    c.Quantity,
                    c.LockedQuantity
                })
                .ToListAsync();

            contentByContainer = contents.GroupBy(x => x.ContainerId)
                .ToDictionary(g => g.Key, g => g.Select(x => new WmsLocationBoardItemVo
                {
                    SkuId = x.SkuId,
                    SkuCode = x.SkuCode ?? "",
                    SkuName = x.SkuName ?? "",
                    Unit = x.SnapshotUnit ?? x.SkuUnit ?? "",
                    BatchNo = x.BatchNo ?? "",
                    Qty = x.Quantity,
                    FrozenQty = x.LockedQuantity
                }).ToList());
        }

        return (
            invs.GroupBy(x => x.LocationId).ToDictionary(g => g.Key, g => g.Select(x => new WmsLocationBoardItemVo
            {
                SkuId = x.SkuId,
                SkuCode = x.SkuCode ?? "",
                SkuName = x.SkuName ?? "",
                Unit = x.SkuUnit ?? "",
                BatchNo = x.BatchNo ?? "",
                ContainerCode = x.ContainerCode ?? "",
                Qty = x.Qty,
                FrozenQty = x.FrozenQty
            }).ToList()),
            containers.GroupBy(x => x.LocationId ?? 0).ToDictionary(g => g.Key, g => g.Select(x => new WmsLocationBoardContainerVo
            {
                Id = x.Id,
                Code = x.Code,
                Name = x.Name,
                LocationCode = x.LocationCode,
                PreLocationCode = x.PreLocationId > 0 && preCodes.TryGetValue(x.PreLocationId.Value, out var pc) ? pc : "",
                CurrentUnitQty = x.CurrentUnitQty,
                MaxUnitQty = x.MaxUnitQty
            }).First()),
            contentByContainer);
    }

    /// <summary>
    /// 【查进行中任务】只取看板需要的 7 个列（不带 task_data 等大字段）；库位过滤下推 SQL，
    /// 源/目标库位 IN 走实体 idx_task_src_status / idx_task_tgt_status 复合索引。
    /// Done/Failed/DeviceFailed 已终结的不返回 →「任务完成后卡片状态消失」。
    /// </summary>
    private async Task<List<WmsTask>> QueryBoardRunningTasksAsync(List<long?> locIdRef)
    {
        return await _taskRep.AsQueryable()
            .Where(t => t.OrderType == WmsTaskOrderTypeEnum.InboundTask
                     || t.OrderType == WmsTaskOrderTypeEnum.OutboundTask
                     || t.OrderType == WmsTaskOrderTypeEnum.MoveTask)
            .Where(t => t.Status != WmsTaskStatusEnum.Done
                     && t.Status != WmsTaskStatusEnum.Failed
                     && t.Status != WmsTaskStatusEnum.DeviceFailed)
            .Where(t => locIdRef.Contains(t.SourceLocationId) || locIdRef.Contains(t.TargetLocationId))
            .OrderByDescending(t => t.CreateTime)
            .Select(t => new WmsTask
            {
                Id = t.Id,
                TaskNo = t.TaskNo,
                OrderType = t.OrderType,
                Status = t.Status,
                OrderId = t.OrderId,
                RelatedTaskId = t.RelatedTaskId,
                SourceLocationId = t.SourceLocationId,
                TargetLocationId = t.TargetLocationId
            })
            .ToListAsync();
    }

    /// <summary>
    /// 【组装卡片】看板最后一步（纯内存合并，无数据库访问）：库位行已是投影好的看板 Vo，
    /// 这里补托盘、合并物料行（装载明细按「物料+批次」去重兜底）、托盘状态（OPC 优先/台账回退）、
    /// 进行中任务角标与可点标记。字段增减只需改各查询的 Select 与本方法，互不牵连。
    /// </summary>
    private List<WmsLocationBoardVo> BuildBoardVos(List<WmsLocationBoardVo> locs,
        Dictionary<long, List<WmsLocationBoardItemVo>> invByLoc,
        Dictionary<long, WmsLocationBoardContainerVo> contByLoc,
        Dictionary<long, List<WmsLocationBoardItemVo>> contentByContainer,
        Dictionary<string, bool>? opcMap,
        Dictionary<long, WmsLocationTaskVo> taskDict)
    {
        foreach (var vo in locs)
        {
            vo.Container = contByLoc.TryGetValue(vo.Id, out var c) ? c : null;
            // 复制一份台账物料行再合并，避免装载明细兜底行写回查询结果字典
            var items = invByLoc.TryGetValue(vo.Id, out var rows)
                ? new List<WmsLocationBoardItemVo>(rows)
                : new List<WmsLocationBoardItemVo>();

            // 装载明细补齐（仅台账没有同一「物料+批次」行时）：有托盘就有可盘点/可选的物料行，
            // 按 物料+批次 去重（同物料不同批次的装载行也要能单独盘点，不能按 SkuId 一刀切）
            if (vo.Container != null && contentByContainer.TryGetValue(vo.Container.Id, out var cs))
            {
                var invKeys = new HashSet<string>(items.Select(x => $"{x.SkuId}|{x.BatchNo}"));
                foreach (var ct in cs.Where(x => !invKeys.Contains($"{x.SkuId}|{x.BatchNo}")))
                {
                    // 装载行挂上所在托盘码（容器只归属一个库位，不会跨卡片串写）
                    ct.ContainerCode = vo.Container.Code;
                    items.Add(ct);
                }
            }
            vo.Items = items;
            vo.TotalQty = vo.Items.Sum(x => x.Qty);

            // 托盘状态唯一口径：容器表 current_location_id 命中该库位（contByLoc 即该查询结果）。
            // OPC 只作为"现场核对"字段单独返回，不再覆盖业务判定：
            //   否则 OPC 读到有托盘而台账无容器时，接口 HasPallet=true、Container=null，
            //   前端就出现"空托但没有托盘信息"，且出入库校验（以台账为准）与看板显示互相打架。
            vo.HasPallet = contByLoc.ContainsKey(vo.Id);
            bool? opcHas = null;
            if (opcMap != null && opcMap.TryGetValue(vo.Code, out var read)) opcHas = read;
            vo.PalletFromOpc = opcHas.HasValue;
            vo.OpcHasPallet = opcHas;

            // 进行中任务角标；可点标记 = 库位可用（非禁用/锁定）且任务状态未缓存在卡片上
            vo.RunningTask = taskDict.TryGetValue(vo.Id, out var rt) ? rt : null;
            vo.Clickable = vo.Status == WmsLocationStatus.Available && vo.RunningTask == null;
        }
        return locs;
    }

    /// <summary>
    /// 进行中任务映射到库位卡片：入库任务挂目标库位；出库任务挂源库位；
    /// 移库任务源、目标都挂（两侧都能看到货在动）。同库位多任务取最早一个（可点标记会阻止新任务，正常最多 1 个）。
    /// </summary>
    private async Task<Dictionary<long, WmsLocationTaskVo>> MapRunningTasksAsync(List<WmsTask> tasks, List<long> locIds)
    {
        var dict = new Dictionary<long, WmsLocationTaskVo>();
        if (tasks.Count == 0) return dict;

        // 任务明细（数量/批次/容器）与物料名：批量查内存映射，避免 N+1；明细只取分组与聚合用到的 3 列
        var taskIds = tasks.Select(t => t.Id).ToList();
        var details = await _taskDetailRep.AsQueryable()
            .Where(d => taskIds.Contains(d.TaskId))
            .Select(d => new WmsTaskDetail { TaskId = d.TaskId, SkuId = d.SkuId, Quantity = d.Quantity })
            .ToListAsync();
        // 多规格任务按任务聚合全部明细行（角标显示合计数量与物料名）
        var detailByTask = details.GroupBy(d => d.TaskId)
            .ToDictionary(g => g.Key, g => g.ToList());
        var skuIds = details.Select(d => d.SkuId).Distinct().ToList();
        var skuNames = (await _skuRep.AsQueryable().Where(s => skuIds.Contains(s.Id))
                .Select(s => new { s.Id, s.Name }).ToListAsync())
            .ToDictionary(s => s.Id, s => s.Name);

        foreach (var t in tasks)
        {
            detailByTask.TryGetValue(t.Id, out var ds);
            ds ??= new List<WmsTaskDetail>();
            // 物料名拼接（SkuId=0 为纯托盘设备任务占位行，跳过；多行取前两个 + 等N种）
            var names = ds.Where(x => x.SkuId > 0 && skuNames.ContainsKey(x.SkuId))
                .Select(x => skuNames[x.SkuId]).Distinct().ToList();
            var skuName = names.Count == 0 ? ""
                : names.Count <= 2 ? string.Join("、", names)
                : $"{names[0]}、{names[1]} 等{names.Count}种";
            var vo = new WmsLocationTaskVo
            {
                TaskId = t.Id,
                TaskNo = t.TaskNo,
                Direction = t.OrderType == WmsTaskOrderTypeEnum.InboundTask ? "In"
                    : t.OrderType == WmsTaskOrderTypeEnum.OutboundTask ? "Out" : "Move",
                Status = (int)t.Status,
                StatusText = t.Status switch
                {
                    WmsTaskStatusEnum.Undefined => "待定",
                    WmsTaskStatusEnum.Waiting => "待处理",
                    WmsTaskStatusEnum.Running => "执行中",
                    WmsTaskStatusEnum.DeviceDone => "设备完成",
                    WmsTaskStatusEnum.Retry => "重新执行",
                    _ => ""
                },
                Qty = ds.Sum(x => x.Quantity),
                SkuName = skuName,
                // 标识「看板快捷出入库」自建单据：上架任务下发的库位设备任务带 RelatedTaskId，排除在外。
                // 看板已改为一步发起，本字段只作任务来源标识，不再驱动任何二次确认入口
                HasOrder = (t.OrderId ?? 0) > 0 && t.RelatedTaskId == null
            };

            foreach (var lid in new long?[] { t.TargetLocationId, t.SourceLocationId }
                         .Where(x => x.HasValue && locIds.Contains(x!.Value))
                         .Select(x => x!.Value))
            {
                if (!dict.ContainsKey(lid)) { dict[lid] = vo; continue; }
                // 【多任务口径】同库位多托盘会各有 1 个设备任务，卡片只有一条角标 → 聚合成摘要，
                // 数量累加避免漏报在途货量；TaskId/状态保留首条（看板快捷入库仍是单任务，不受影响）。
                var acc = dict[lid];
                acc.Qty += vo.Qty;
                if (string.IsNullOrEmpty(acc.SkuName)) acc.SkuName = vo.SkuName;
            }
        }
        return dict;
    }

    /// <summary>
    /// 库位出入库 · 第一步「发起」（事务）：
    ///   ① 托盘状态校验——入库要求库位无托盘（空托上货除外，只能继续用该托盘）；出库要求库位有托盘（OPC UA 实时优先，回退台账）；
    ///   ② 多规格逐行校验——出库逐行 ≤ 托盘装载明细内该物料（批次）可出量；入库合计 ≤ 容器剩余装载量（入库须指定托盘码）；
    ///   ③ 建出入库单（一张单挂多行明细）+ 建设备任务（多明细，待执行）。
    /// 【出入库均一步到位】发起只建单 + 建「待执行」设备任务，不确认执行、不改库存：
    ///   出库发起时按明细锁装载行 locked_quantity，入库发起时不锁不动账；
    ///   两者都由「设备任务」页下发执行，任务完成时由 WmsTaskService 统一结算（扣/加库存、写流水与装载明细、生成拣货任务）。
    /// 【兼容】ConfirmInOut 接口保留，但库位看板前端已不再调用。
    /// </summary>
    [ApiDescriptionSettings(Name = "StartInOut"), HttpPost]
    [DisplayName("库位出入库发起")]
    public async Task<WmsLocationStartVo> StartInOut(LocationInOutInput input)
    {
        var loc = await ValidLocationAsync(input.LocationId);
        var rows = NormalizeInOutRows(input); // 单行兼容字段与多规格明细归一化 + 逐行基础校验
        var isIn = IsInDirection(input.Direction);
        
        // ① 托盘状态 + 容量/可出量校验（入/出库各自独立方法，便于单独调整规则）
        var (hasPallet, _) = await GetPalletStateAsync(loc);
        List<decimal> rowCaps;
        decimal maxQty, currentQty;
        string? outPalletCode = null;
        if (isIn)
        {
            var (palletCode, inMax, inCur, caps) = await ValidateInboundAsync(input, loc, rows, hasPallet);
            input.ContainerCode = palletCode; // 统一按台账编码写单据/任务，避免大小写或空格导致后续对不上
            (maxQty, currentQty, rowCaps) = (inMax, inCur, caps);
        }
        else
        {
            var (palletCode, outMax, outCur, caps) = await ValidateOutboundAsync(loc, rows, hasPallet);
            (outPalletCode, maxQty, currentQty, rowCaps) = (palletCode, outMax, outCur, caps);
        }

        // 建单 + 建任务 + 锁量同事务：任一步失败整体回滚，不留半成品单据/任务。
        var (task, orderNo) = await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            // ① 并发护栏必须在事务内、建单前再校验一次：并发双击同库位发起时，
            //    事务外检查通过后到事务内建单之间仍有窗口，后到者在这里被拦，
            //    避免两张请求各自通过「无在途任务」检查后重复建单、重复入账。
            await EnsureNoRunningTaskAsync(loc.Id);

            // ② 双深前置清库位：仅深位浅位有托盘时创建待执行整托移库任务，原任务随后登记等待关系
            var clearTaskId = await CreateFrontMoveTaskIfNeededAsync(loc, input.MoveTargetLocationId,
                isIn ? "入库" : "出库");

            // ③ 业务单据：入库=「待上架」入库单 +「上架中」上架任务；出库=「出库任务已创建」出库单 +「待出库」拣货任务
            string orderNo;
            long orderId;
            long? relatedTaskId = null; // 入库设备任务关联上架任务，设备完成后回写上架任务/入库单
            List<long>? putawayDetailIds = null; // 看板入库明细Id：写入设备任务明细 OrderDetailId
            string taskRemark;
            if (isIn)
            {
                var (order, putawayId, detailIds) = await _inboundService.CreateBoardInboundAsync(
                    loc.WarehouseId, loc.Id, loc.Code, rows,
                    input.ContainerCode ?? "", input.Remark ?? "库位看板快捷入库");
                // 生成的批次号回填明细行（任务明细与后续确认执行都按它记账）
                for (var i = 0; i < rows.Count; i++) rows[i].BatchNo = order.Details[i].BatchNo;
                (orderNo, orderId, relatedTaskId, taskRemark) =
                    (order.OrderNo, order.Id, putawayId, WmsTaskService.BoardInboundDeviceRemark);
                putawayDetailIds = detailIds;
            }
            else
            {
                var outOrder = await _outboundService.CreateBoardOutboundAsync(
                    loc.WarehouseId, loc.Id, loc.Code, outPalletCode ?? "", rows,
                    input.Remark ?? "库位看板快捷出库");
                (orderNo, orderId, taskRemark) = (outOrder.OrderNo, outOrder.Id, "库位看板快捷出库任务");
            }

            // ④ 设备任务 = 待执行；入库关联上架任务，设备完成后统一结算入账并闭环单据
            var task = await _taskCenter.CreateInOutTaskAsync(loc.WarehouseId, loc.Id, rows,
                isIn ? input.ContainerCode ?? "" : outPalletCode ?? "", isIn, orderId, finished: false,
                relatedTaskId, taskRemark, putawayDetailIds);
            if (clearTaskId.HasValue && clearTaskId.Value > 0)
                await _taskCenter.MarkWaitForClearTaskAsync(task.Id, clearTaskId.Value);

            // 【出库一步到位 · 创建即锁量】看板出库没有审核环节，统一为：
            //   发起 → 锁装载行 locked_quantity，并由任务中心补一笔台账锁定（可用 = 库存 - 锁定 - 冻结）
            //   任务完成 → 结算装载数量（实物 Qty 随刷新收敛）+ 释放台账锁定 + 激活拣货任务
            // 与建单/建任务同事务：锁不上（可出量不足）整体回滚，不会留下没锁住的任务。
            if (!isIn) await _taskCenter.LockOutboundContentAsync(task.Id);

            return (task, orderNo);
        });

        // ④ 逐行回显（名称/上限/当前量），多规格时前端表格展示（只读，不占事务）
        return await BuildStartVoAsync(rows, rowCaps, isIn, currentQty, maxQty, task, orderNo);
    }

    /// <summary>入库发起校验：托盘归属与压货拦截 + 容量上限（返回台账托盘码与各行可入上限）</summary>
    private async Task<(string PalletCode, decimal MaxQty, decimal CurrentQty, List<decimal> RowCaps)> ValidateInboundAsync(
        LocationInOutInput input, WmsLocation loc, List<LocationInOutDetailInput> rows, bool hasPallet)
    {
        WmsContainer con;
        if (hasPallet)
        {
            // 【空托上货】库位上已有托盘：只能用这个托盘继续装货（前端会把托盘码锁定为它）；
            // 托盘上已有货则拦下（补货请先出库/移库），避免两个托盘压同一库位。
            con = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == loc.Id)
                  ?? throw Oops.Oh("该库位已有托盘，不能入库");
            if (!string.Equals(con.Code, input.ContainerCode, StringComparison.OrdinalIgnoreCase))
                throw Oops.Oh($"该库位已有托盘 {con.Code}，请使用该托盘入库或先移库");
            if (await HasStockAsync(loc.Id, null))
                throw Oops.Oh("该库位托盘已有货，不能入库（补货请先出库或移库）");
        }
        else
        {
            if (string.IsNullOrWhiteSpace(input.ContainerCode)) throw Oops.Oh("请填写要入库的托盘/容器编码");
            con = await _containerRep.GetFirstAsync(c => c.Code == input.ContainerCode)
                  ?? throw Oops.Oh($"托盘不存在（{input.ContainerCode}）");
            // 托盘不能"一托两处"：已停在别的库位且还压着货时，先把原库位清空/移库再入库
            if (con.CurrentLocationId != null && con.CurrentLocationId != loc.Id && await HasStockAsync(null, con.Id))
                throw Oops.Oh($"托盘 {con.Code} 当前在库位 {con.LocationCode} 上且有库存，请先移库或清空后再入库");
        }

        var current = con.CurrentUnitQty ?? 0;
        var cap = con.MaxUnitQty ?? 0; // 0/null=未配上限，不校验
        var total = rows.Sum(r => r.Qty);
        if (cap > 0 && current + total > cap)
            throw Oops.Oh($"入库数量超出容器装载上限（当前 {current}，上限 {cap}，合计最多可入 {cap - current}）");

        // 【通用规则】物料总重不得超过托盘额定载重（LoadWeight>0 才校验；本入口要求库位托盘无货，故现有重量按 0 计）。
        // 单库位单托盘无法在此拆分，超重直接拦截并提示改走上架任务按承载分散到多个托盘。
        if (con.LoadWeight > 0)
        {
            var skuIds = rows.Select(r => r.SkuId).Distinct().ToList();
            var weights = (await _skuRep.AsQueryable().Where(s => skuIds.Contains(s.Id))
                .Select(s => new { s.Id, s.Weight }).ToListAsync()).ToDictionary(s => s.Id, s => s.Weight);
            var addWeight = rows.Sum(r => r.Qty * weights.GetValueOrDefault(r.SkuId));
            if (addWeight > con.LoadWeight)
                throw Oops.Oh($"本次入库总重 {addWeight}kg 超过托盘 {con.Code} 额定载重 {con.LoadWeight}kg，请分批入库或改用上架任务拆分到多个托盘");
        }

        var maxQty = cap > 0 ? cap - current : 0;
        return (con.Code, maxQty, current, rows.Select(_ => maxQty).ToList());
    }

    /// <summary>出库发起校验：托盘必须在位 + 逐行可出上限（台账可用与托盘可出取小），批次按装载行回填</summary>
    private async Task<(string? PalletCode, decimal MaxQty, decimal CurrentQty, List<decimal> RowCaps)> ValidateOutboundAsync(
        WmsLocation loc, List<LocationInOutDetailInput> rows, bool hasPallet)
    {
        if (!hasPallet) throw Oops.Oh("该库位无托盘，无法出库");
        // 【库位操作只认装载明细】wms_inventory 只是规格汇总，库位内具体物料在 wms_container_content 上：
        // 出库上限 = 托盘内该物料（批次）可出量；账面可用由任务完成结算的 OutAsync 统一拦截
        var pallet = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == loc.Id);
        var contents = pallet == null
            ? new List<WmsContainerContent>()
            : await _contentRep.AsQueryable().Includes(c => c.Batch)
                .Where(c => c.ContainerId == pallet.Id && c.Status != WmsContainerContentStatusEnum.Cleared)
                .ToListAsync();

        var rowCaps = new List<decimal>();
        foreach (var r in rows)
        {
            var inv = await FindInvAsync(loc.Id, r.SkuId, r.BatchNo);
            var avail = inv.Quantity - inv.LockedQuantity;
            var loaded = LoadedQty(contents, r.SkuId, inv.Batch?.BatchNo ?? "");
            var capQty = loaded.HasValue ? Math.Min(avail, loaded.Value) : avail;
            if (r.Qty > capQty)
                throw Oops.Oh(loaded.HasValue
                    ? $"「{inv.Sku?.Name}」出库数量不能大于托盘内可出数量（账面可用 {avail}，托盘可出 {loaded.Value}）"
                    : $"「{inv.Sku?.Name}」出库数量不能大于可用数量（可用 {avail}）");
            // 批次按装载明细行回填：出库扣的就是这一行
            r.BatchNo = inv.Batch?.BatchNo ?? "";
            rowCaps.Add(capQty);
        }

        // 出库当前量 = 首行可出装载量
        return (pallet?.Code, rowCaps[0], rowCaps[0], rowCaps);
    }

    /// <summary>托盘/库位是否还压着货（按装载明细判定，库存行已无容器维度）</summary>
    private async Task<bool> HasStockAsync(long? locationId, long? containerId)
        => await _contentRep.AsQueryable().AnyAsync(i =>
            (locationId == null || i.LocationId == locationId)
            && (containerId == null || i.ContainerId == containerId)
            && i.Quantity > 0 && i.Status != WmsContainerContentStatusEnum.Cleared);

    /// <summary>发起回显：逐行名称/上限/当前量 + 头部汇总</summary>
    private async Task<WmsLocationStartVo> BuildStartVoAsync(List<LocationInOutDetailInput> rows, List<decimal> rowCaps,
        bool isIn, decimal currentQty, decimal maxQty, WmsTask task, string orderNo)
    {
        var skuIds = rows.Select(r => r.SkuId).Distinct().ToList();
        var skuDict = (await _skuRep.AsQueryable()
                .Where(s => skuIds.Contains(s.Id))
                .Select(s => new { s.Id, s.Name }).ToListAsync())
            .ToDictionary(s => s.Id, s => s.Name);
        var startRows = new List<WmsLocationStartRowVo>();
        for (var i = 0; i < rows.Count; i++)
        {
            var r = rows[i];
            startRows.Add(new WmsLocationStartRowVo
            {
                SkuId = r.SkuId,
                SkuName = skuDict.TryGetValue(r.SkuId, out var n) ? n : "",
                Qty = r.Qty,
                MaxQty = rowCaps[i],
                CurrentQty = isIn ? currentQty : rowCaps[i]
            });
        }

        return new WmsLocationStartVo
        {
            TaskId = task.Id,
            OrderNo = orderNo,
            TaskNo = task.TaskNo,
            SkuName = string.Join("、", startRows.Select(x => x.SkuName)),
            Qty = rows.Sum(r => r.Qty),
            MaxQty = maxQty,
            CurrentQty = currentQty,
            Rows = startRows,
            Message = isIn
                ? $"已创建入库单 {orderNo}（待上架）与上架任务、设备任务 {task.TaskNo}（待执行），共 {rows.Count} 行物料；请在任务中心执行，完成后统一入账并回写单据"
                : $"已创建出库单 {orderNo}（出库任务已创建）与拣货任务（待出库）、设备任务 {task.TaskNo}，已锁定 {rows.Sum(r => r.Qty)} 件；请在任务中心执行，完成后自动扣减装载数量与整体库存并激活拣货任务"
        };
    }

    /// <summary>
    /// 库位出入库 · 兼容入口「确认执行」【只服务入库】（事务）：校验后只做任务收口，
    /// 库存台账 + 流水 + 装载明细统一由 WmsTaskService.SettleInboundTaskAsync 在任务完成时结算。
    /// 【看板已改为一步发起】库位看板前端不再调用本接口：发起只建待执行设备任务，执行统一在「设备任务」页；
    /// 本入口保留供外部/兼容调用，不再由看板触发，避免看板上出现「确认任务执行」把任务直接推到已完成。
    /// 【入口唯一】改账只走任务完成收口，避免二次确认与任务中心执行两条链路「一处入账、一处不入账」或重复入账。
    /// 【出库不需要二次确认】出库在发起时锁装载量并补记台账锁定，任务完成时结算装载明细并释放锁定；
    /// 这里若再走一次 OutAsync / 扣装载明细，就会把锁定量与账面重复扣掉，故直接拦截。
    /// </summary>
    [ApiDescriptionSettings(Name = "ConfirmInOut"), HttpPost]
    [DisplayName("库位出入库二次确认执行")]
    public async Task<WmsLocationOpResultVo> ConfirmInOut(LocationConfirmInput input)
    {
        await ValidLocationAsync(input.LocationId);
        if (input.TaskId <= 0) throw Oops.Oh("请先发起出入库任务");
        var task = await _taskRep.GetByIdAsync(input.TaskId) ?? throw Oops.Oh("出入库任务不存在");
        if (task.Status != WmsTaskStatusEnum.Waiting) throw Oops.Oh("任务不是待执行状态，无法确认执行");
        if (task.OrderType != WmsTaskOrderTypeEnum.InboundTask && task.OrderType != WmsTaskOrderTypeEnum.OutboundTask)
            throw Oops.Oh("仅出入库任务支持确认执行");

        // 【跨流程隔离 · P0】波次下发 / 拣货镜像生成的也是 InboundTask|OutboundTask + Waiting，
        // 若被本入口确认，会在「出库单审核已扣总账」之外再执行一次 OutAsync（重复扣账）。
        // 这两类任务由任务中心 Start/Finish 收口，库位看板只允许确认自己第一步创建的快捷单据任务。
        // 注意：须在 OrderId 校验之前拦截——波次链任务 OrderId 恒 0，先校验会误报「未关联单据」。
        if (task.WaveId > 0 || task.RelatedTaskId != null)
            throw Oops.Oh("该任务由波次/拣货链路生成，请在任务中心执行，不能在库位看板二次确认");

        if (task.OrderId == null || task.OrderId <= 0) throw Oops.Oh("任务未关联出入库单据");

        var isIn = task.OrderType == WmsTaskOrderTypeEnum.InboundTask;
        // 出库改为「发起锁量 → 任务完成结算」，二次确认会重复扣账，直接引导到任务中心
        if (!isIn)
            throw Oops.Oh("出库任务无需二次确认：发起时已锁定装载数量，请在任务中心执行，完成后自动结算库存并生成拣货任务");

        // 关联入库单必须真实存在（OrderId 指向入库单，查不到则无法确认）
        var bizNo = (await _inboundRep.GetByIdAsync(task.OrderId.Value))?.OrderNo ?? "";
        if (bizNo.Length == 0) throw Oops.Oh("任务未关联库位看板快捷入库单，无法确认执行");

        // 多规格：任务明细由 WmsTaskService 统一结算（单行任务即 1 行）
        var details = await _taskDetailRep.AsQueryable().Where(d => d.TaskId == task.Id).ToListAsync();
        if (details.Count == 0) throw Oops.Oh("任务明细缺失");

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            // 任务收口：状态、库存台账、流水、装载明细统一由 WmsTaskService 结算（同一事务，失败整体回滚）
            await _taskCenter.FinishTaskAsync(task.Id);

            db.Ado.CommitTran();
            return new WmsLocationOpResultVo
            {
                TaskId = task.Id,
                OrderNo = bizNo,
                TaskNo = task.TaskNo,
                Message = $"入库执行完成：{bizNo}，{details.Count} 行共 {details.Sum(d => d.Quantity)} 件"
            };
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    /// <summary>
    /// 移库目标库位查询（按源库位）：源库位所在仓库内、可作整托移入的库位（与 Move 执行共用同一套校验规则）；
    /// 已排除被未完成任务预占的库位，深位目标优先。
    /// </summary>
    [ApiDescriptionSettings(Name = "GetMoveTargets")]
    [DisplayName("移库目标库位查询")]
    public async Task<List<LocationMoveTargetVo>> GetMoveTargets([FromQuery] LocationMoveTargetInput input)
    {
        var from = await ValidLocationAsync(input.LocationId);
        var candidates = await LoadMoveTargetCandidatesAsync(from.WarehouseId);
        var targets = (await FilterMoveTargetsAsync(from, candidates)).Select(ToMoveOption).ToList();
        return OrderMoveTargets(targets);
    }

    /// <summary>
    /// 移库源库位下拉（按仓库）：本仓库「有托盘」的库位 —— 整托移动只能从托盘位出发。
    /// 库位状态只排除「锁定」，占用中的库位仍要能选（现场本来就要把它搬走）。
    /// </summary>
    [ApiDescriptionSettings(Name = "GetMoveSources"), HttpGet]
    [DisplayName("移库源库位下拉")]
    public async Task<List<LocationMoveTargetVo>> GetMoveSources([FromQuery] long warehouseId)
    {
        if (warehouseId <= 0) return new();
        var palletLocIds = await LoadPalletLocationIdsAsync(warehouseId);
        if (palletLocIds.Count == 0) return new();

        var locs = await Rep.AsQueryable()
            .Includes(l => l.Warehouse)
            .Includes(l => l.Aisle)
            .Includes(l => l.Zone)
            .Where(l => l.WarehouseId == warehouseId 
                        && palletLocIds.Contains(l.Id)
                        && l.Status != WmsLocationStatus.Locked
                        && l.LocationType != WmsLocationType.Cache)
            .OrderBy(l => l.Code)
            .ToListAsync();
        return locs.Select(ToMoveOption).ToList();
    }

    /// <summary>
    /// 盘点「指定库位」下拉（按仓库）：本仓库「有托盘」的库位都能选。
    /// 盘点以托盘为单位，空托盘（有托盘无装载行）也能盘，故只按容器 current_location_id 过滤，
    /// 不再按库存、库位状态或类型收窄——能选到 ≠ 一定有库存。
    /// </summary>
    [ApiDescriptionSettings(Name = "GetCheckOrderLocations"), HttpGet]
    [DisplayName("盘点库位下拉")]
    public async Task<List<WmsLocationVo>> GetCheckOrderLocations([FromQuery] long warehouseId)
    {
        if (warehouseId <= 0) return new();
        var palletLocIds = await LoadPalletLocationIdsAsync(warehouseId);
        if (palletLocIds.Count == 0) return new();

        return await Rep.AsQueryable()
            .Where(l => l.WarehouseId == warehouseId && palletLocIds.Contains(l.Id))
            .OrderBy(l => l.Code)
            .Select(l => new WmsLocationVo { Id = l.Id, Code = l.Code, Name = l.Name })
            .ToListAsync();
    }

    /// <summary>
    /// 移库目标库位下拉（按仓库）：本仓库可作整托移入的库位。
    /// 与 <see cref="GetMoveTargets"/> 共用规则：可用、无托盘、无散货、无未完成任务预占；双深深位（DepthType=1，DepthNo=2）
    /// 还要求按「仓库+行+列+层+DepthNo=1」定位的浅位无托盘，否则取放会被前位挡住。
    /// </summary>
    [ApiDescriptionSettings(Name = "GetMoveTargetsByWarehouse"), HttpGet]
    [DisplayName("移库目标库位下拉")]
    public async Task<List<LocationMoveTargetVo>> GetMoveTargetsByWarehouse([FromQuery] long warehouseId)
    {
        if (warehouseId <= 0) return new();
        var candidates = await LoadMoveTargetCandidatesAsync(warehouseId, excludeCache: true);
        var targets = (await FilterMoveTargetsAsync(warehouseId, 0, candidates)).Select(ToMoveOption).ToList();
        return OrderMoveTargets(targets);
    }

    /// <summary>
    /// ① 候选库位统一预取：目标查询与前置移库共用，避免各处重复组装查询条件；
    /// ② 看板移库允许缓存位作目标（与既有 GetMoveTargets 口径一致），仓库下拉单独排除缓存位。
    /// </summary>
    private async Task<List<WmsLocation>> LoadMoveTargetCandidatesAsync(long warehouseId, bool excludeCache = false)
        => await Rep.AsQueryable()
            .Includes(l => l.Warehouse)
            .Includes(l => l.Aisle)
            .Includes(l => l.Zone)
            .Where(l => l.WarehouseId == warehouseId
                        && l.Status == WmsLocationStatus.Available)
            .WhereIF(excludeCache, l => l.LocationType != WmsLocationType.Cache)
            .OrderBy(l => l.Code)
            .ToListAsync();

    /// <summary>按源库位查目标（Move 执行/看板用）：排除源库位自身及额外指定的库位（如当前操作深位）</summary>
    private async Task<List<WmsLocation>> FilterMoveTargetsAsync(WmsLocation from, List<WmsLocation> candidates,
        params long[] extraExcludeIds)
    {
        var excludes = new HashSet<long> { from.Id };
        foreach (var id in extraExcludeIds)
            if (id > 0) excludes.Add(id);
        return await FilterMoveTargetsAsync(from.WarehouseId, excludes, candidates);
    }

    /// <summary>
    /// 单排除入口：按源库位查询传源库位Id，按仓库查询传 0；实际过滤委托给多排除重载。
    /// </summary>
    /// <param name="warehouseId">目标所在仓库</param>
    /// <param name="excludeLocationId">要排除的库位（按源库位查询传源库位Id；按仓库查询传 0）</param>
    /// <param name="candidates">候选库位（已按仓库/状态收窄，避免重复查库）</param>
    private async Task<List<WmsLocation>> FilterMoveTargetsAsync(long warehouseId, long excludeLocationId, List<WmsLocation> candidates)
        => await FilterMoveTargetsAsync(warehouseId,
            excludeLocationId > 0 ? new HashSet<long> { excludeLocationId } : new HashSet<long>(), candidates);

    /// <summary>
    /// 移库目标共用校验（目标查询 / Move 执行 / 两个下拉共用）：
    /// 排除指定库位、跨仓、非可用、未完成任务预占、有托盘/有散货的库位；
    /// 双深深位（DepthType=1 且 DepthNo=2）还要求按「仓库+行+列+层+DepthNo=1」定位的浅位无托盘。
    /// </summary>
    private async Task<List<WmsLocation>> FilterMoveTargetsAsync(long warehouseId, HashSet<long> excludeLocationIds,
        List<WmsLocation> candidates)
    {
        var locs = candidates.Where(l => !excludeLocationIds.Contains(l.Id) && l.WarehouseId == warehouseId
                                         && l.Status == WmsLocationStatus.Available).ToList();
        if (locs.Count == 0) return locs;

        // ① 未完成任务预占：入库/出库/移库/盘点任一有效预占都视为在途占用，不能作为移库目标
        var reservedIds = await _reservation.GetActiveLocationIdsAsync(warehouseId);
        if (reservedIds.Count > 0) locs.RemoveAll(l => reservedIds.Contains(l.Id));
        if (locs.Count == 0) return locs;

        var palletLocIds = await LoadPalletLocationIdsAsync(warehouseId); // 托盘占用：current_location_id
        var stockLocIds = await LoadStockLocationIdsAsync();              // 散货占用：有未清空装载明细

        // ② 双深深位目标：被占用浅位所在「仓库+行列层」集合，命中则该深位不可作目标（巷道不参与配对）
        if (locs.Any(l => l.DepthType == "1" && l.DepthNo == 2))
        {
            var blockedFront = new HashSet<(long, int?, int?, int?)>();
            foreach (var f in await Rep.AsQueryable()
                         .Where(l => l.WarehouseId == warehouseId && l.DepthNo == 1).ToListAsync())
                if (palletLocIds.Contains(f.Id)) blockedFront.Add((f.WarehouseId, f.RowNo, f.ColNo, f.LayerNo));
            locs.RemoveAll(l => l.DepthType == "1" && l.DepthNo == 2
                                && blockedFront.Contains((l.WarehouseId, l.RowNo, l.ColNo, l.LayerNo)));
        }

        // ③ 托盘/散货占用：目标必须无托盘且无未清空装载明细
        return locs.Where(l => !palletLocIds.Contains(l.Id) && !stockLocIds.Contains(l.Id)).ToList();
    }

    /// <summary>移库目标排序：深位优先（尽量先补深库位），同档按编码；过滤仍集中在查询阶段完成</summary>
    private static List<LocationMoveTargetVo> OrderMoveTargets(List<LocationMoveTargetVo> targets)
        => targets.OrderByDescending(t => t.DepthNo == 2).ThenBy(t => t.Code).ToList();

    /// <summary>
    /// 库位出入库预检（看板出入库/托盘设备弹窗共用）：
    /// ① 库位与方向校验；② 仅双深深位定位浅位并判断是否有托盘；③ 有托盘则返回移库目标，前端可默认/改选。
    /// </summary>
    [ApiDescriptionSettings(Name = "InOutPreflight"), HttpPost]
    [DisplayName("库位出入库双深预检")]
    public async Task<LocationInOutPreflightVo> InOutPreflight(LocationInOutPreflightInput input)
    {
        // ① 统一入口校验库位与方向，避免看板各弹窗各自解释方向值
        var loc = await ValidLocationAsync(input.LocationId);
        IsInDirection(input.Direction);

        // ②③ 只有双深深位且浅位有托盘才需要前置移库
        return await BuildPreflightVoAsync(loc);
    }

    /// <summary>预检装配：① 定位浅位 → ② 判断浅位托盘 → ③ 组装推荐目标与提示文案</summary>
    private async Task<LocationInOutPreflightVo> BuildPreflightVoAsync(WmsLocation loc)
    {
        var vo = new LocationInOutPreflightVo();
        var front = await GetDoubleDepthFrontAsync(loc);
        if (front == null || !await HasPalletAsync(front.Id)) return vo;

        vo.NeedMoveFrontPallet = true;
        vo.FrontLocationId = front.Id;
        vo.FrontLocationCode = front.Code;
        vo.FrontPalletCode = (await _containerRep.GetFirstAsync(c => c.CurrentLocationId == front.Id))?.Code;
        // 排除当前操作深位，避免浅位托盘又被移回深位挡住本次出入库
        vo.MoveTargets = await GetMoveTargetOptionsAsync(front, loc.Id);
        vo.RecommendedMoveTargetId = vo.MoveTargets.FirstOrDefault()?.Id;
        // ③ 没有可选目标时给出明确原因，前端据此拦截提交，避免点到服务端才报错
        vo.Reason = vo.MoveTargets.Count == 0
            ? $"双深深位【{loc.Code}】的浅位【{front.Code}】有托盘【{vo.FrontPalletCode}】，但当前没有可用的空库位承接浅位托盘（被未完成任务预占的库位也不可用），无法发起出入库；请先腾出空库位"
            : $"浅位【{front.Code}】有托盘，发起任务时将同时创建浅位整托移库任务，本任务将等待移库完成后再下发执行";
        return vo;
    }

    /// <summary>
    /// 双深深位定位浅位：只认「仓库 + 行 + 列 + 层 + DepthNo=1」，巷道不参与配对（与现有双深判断同一口径）。
    /// 非双深库位、非深位或找不到浅位都返回 null，调用方直接走普通出入库。
    /// </summary>
    internal async Task<WmsLocation?> GetDoubleDepthFrontAsync(WmsLocation deep)
    {
        if (deep.DepthType != "1" || deep.DepthNo != 2) return null;
        return await Rep.AsQueryable()
            .Where(l => l.WarehouseId == deep.WarehouseId
                        && l.RowNo == deep.RowNo
                        && l.ColNo == deep.ColNo
                        && l.LayerNo == deep.LayerNo
                        && l.DepthNo == 1)
            .FirstAsync();
    }

    /// <summary>按源库位取可移入目标：与查询接口共用过滤规则，并支持排除当前操作深位</summary>
    private async Task<List<LocationMoveTargetVo>> GetMoveTargetOptionsAsync(WmsLocation from,
        params long[] extraExcludeIds)
    {
        var candidates = await LoadMoveTargetCandidatesAsync(from.WarehouseId);
        var targets = (await FilterMoveTargetsAsync(from, candidates, extraExcludeIds))
            .Select(ToMoveOption).ToList();
        return OrderMoveTargets(targets);
    }

    /// <summary>
    /// 前置移库目标解析：① 用户已选则按同一过滤规则复验；② 未选则取深位优先的推荐目标；
    /// ③ 无可选目标直接拦截，避免建出入库任务后浅位托盘无处置。
    /// </summary>
    private async Task<long> ResolveMoveTargetAsync(WmsLocation front, long excludeLocationId, long selectedId)
    {
        if (selectedId > 0)
        {
            var candidates = await LoadMoveTargetCandidatesAsync(front.WarehouseId);
            var valid = await FilterMoveTargetsAsync(front, candidates, excludeLocationId);
            if (!valid.Any(l => l.Id == selectedId))
                throw Oops.Oh("所选移库目标不可用：仅限当前仓库无托盘、无散货、未被未完成任务占用且深位浅位无托盘的库位");
            return selectedId;
        }
        return (await GetMoveTargetOptionsAsync(front, excludeLocationId)).FirstOrDefault()?.Id
               ?? throw Oops.Oh("没有可用的无托盘库位用于移出浅位托盘");
    }

    /// <summary>
    /// 双深前置移库建单：① 判断浅位是否有托盘；② 解析目标；③ 复用 Move 创建待执行整托移库任务并回查任务Id。
    /// 只在双深库位且浅位有托盘时创建，原任务通过 WaitForTaskId 等待本任务完成。
    /// </summary>
    private async Task<long?> CreateFrontMoveTaskIfNeededAsync(WmsLocation loc, long moveTargetId, string bizName)
    {
        var (hasPallet, _) = await HasDoubleDepthFrontPalletAsync(loc.Id);
        if (!hasPallet) return null;

        var front = await GetDoubleDepthFrontAsync(loc)
                    ?? throw Oops.Oh($"双深深位【{loc.Code}】未找到对应浅位，无法创建前置移库任务");
        var targetId = await ResolveMoveTargetAsync(front, loc.Id, moveTargetId);
        var result = await Move(new LocationMoveInput
        {
            LocationId = front.Id,
            TargetLocationId = targetId,
            Remark = $"{bizName}前置清库位：浅位【{front.Code}】整托移库"
        });
        var clearTask = await _taskRep.GetFirstAsync(t => t.TaskNo == result.TaskNo)
                        ?? throw Oops.Oh($"前置移库任务【{result.TaskNo}】创建失败");
        return clearTask.Id;
    }

    /// <summary>有托盘的库位Id集合（托盘占用唯一口径 wms_container.current_location_id），按仓库收窄</summary>
    private async Task<HashSet<long>> LoadPalletLocationIdsAsync(long warehouseId)
    {
        var ids = (await _containerRep.AsQueryable()
                .Where(c => c.CurrentLocationId != null)
                .Select(c => c.CurrentLocationId).ToListAsync())
            .Where(id => id != null)
            .Select(id => id!.Value).ToHashSet();
        if (ids.Count == 0) return ids;

        // 容器表没有仓库列 → 经库位表收窄到本仓库
        return (await Rep.AsQueryable()
            .Where(l => l.WarehouseId == warehouseId && ids.Contains(l.Id))
            .Select(l => l.Id).ToListAsync()).ToHashSet();
    }

    /// <summary>
    /// 【分页托盘状态回填】按当前页库位Id一次批量取托盘，避免逐行查库：
    /// ① 空页直接返回 → ② 容器按 current_location_id 命中当前页 → ③ 按库位分组回填是否带托盘与托盘编码。
    /// 与「仅无托盘」筛选共用同一口径：wms_container.current_location_id。
    /// </summary>
    private async Task FillPalletStateAsync(IEnumerable<WmsLocationPageVo> rows)
    {
        // ① 空页直接返回
        var list = rows?.ToList() ?? new List<WmsLocationPageVo>();
        if (list.Count == 0) return;

        // ② 当前页命中容器一次取回
        var locationIds = list.Select(r => r.Id).Distinct().ToList();
        var containers = await _containerRep.AsQueryable()
            .Where(c => c.CurrentLocationId != null && locationIds.Contains(c.CurrentLocationId!.Value))
            .Select(c => new { c.CurrentLocationId, c.Code })
            .ToListAsync();
        var palletMap = containers
            .GroupBy(c => c.CurrentLocationId!.Value)
            .ToDictionary(g => g.Key, g => g.First().Code ?? "");

        // ③ 分组回填（同库位多托盘只展示首个编码，状态以是否存在托盘为准）
        foreach (var row in list)
        {
            row.HasPallet = palletMap.TryGetValue(row.Id, out var code);
            row.PalletCode = row.HasPallet ? code : "";
        }
    }

    /// <summary>有散货（有未清空装载明细）的库位Id集合：无托盘也占位，不能直接压托盘上去</summary>
    private async Task<HashSet<long>> LoadStockLocationIdsAsync()
        => (await _contentRep.AsQueryable()
                .Where(c => c.Quantity > 0 && c.Status != WmsContainerContentStatusEnum.Cleared)
                .Select(c => c.LocationId).ToListAsync())
            .Where(id => id != null).Select(id => id!.Value).ToHashSet();

    /// <summary>库位 → 移库下拉项（带仓库/巷道/库区展示名与类型/深度，避免下拉只显示编码）</summary>
    private static LocationMoveTargetVo ToMoveOption(WmsLocation l) => new()
    {
        Id = l.Id,
        Code = l.Code,
        Name = l.Name,
        WarehouseName = l.Warehouse?.Name,
        AisleName = l.Aisle?.Name,
        ZoneName = l.Zone?.Name,
        LocationType = l.LocationType,
        DepthNo = l.DepthNo
    };

    /// <summary>
    /// 库位移库（任务制）：不直接改数据——按待搬装载行（SkuId 传 0 = 整托全部物料）创建「待处理」移库任务，
    /// 任务中心 Start/Finish 完成时才搬行 + 写 delta=0 移库流水 + 托盘跟随（pre_location_id=源库位）；
    /// 任务进行中源/目标库位在看板显示移动状态且不可点。
    /// 目标合法性走 FilterMoveTargetsAsync（与目标查询接口同一套规则：同仓库/可用/无托盘/深位前位无托盘）。
    /// 【事务】一个按钮动作 = 一个事务：校验、托盘归属回填、移库单/明细/设备任务同生共死；
    ///   被双深前置清位链路调用时由 WmsDbScope 复用外层看板事务，不另开事务。
    /// </summary>
    [ApiDescriptionSettings(Name = "Move"), HttpPost]
    [DisplayName("库位移库")]
    public Task<WmsLocationOpResultVo> Move(LocationMoveInput input)
        => WmsDbScope.RunAsync(Rep.Context, () => MoveCoreAsync(input));

    /// <summary>移库按钮核心：校验 → 托盘归属回填 → 装载行收集 → 建单/建任务，全部在调用方事务内。</summary>
    private async Task<WmsLocationOpResultVo> MoveCoreAsync(LocationMoveInput input)
    {
        var from = await ValidLocationAsync(input.LocationId);
        if (input.TargetLocationId <= 0) throw Oops.Oh("请选择目标库位");
        if (input.TargetLocationId == input.LocationId) throw Oops.Oh("目标库位与源库位不能相同");
        var to = await Rep.GetByIdAsync(input.TargetLocationId) ?? throw Oops.Oh("目标库位不存在");

        // 【托盘级移库】起始必须有托盘容器（移库对象是托盘，空托盘也能移）；目标按共用规则校验
        var pallet = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == from.Id);
        if (pallet == null)
            throw Oops.Oh("起始库位上没有托盘容器，不能移库");
        if ((await FilterMoveTargetsAsync(from, new List<WmsLocation> { to })).Count == 0)
            throw Oops.Oh("目标库位不可用：仅限当前仓库可用、无托盘、无散货且未被未完成任务占用的库位（双深深位要求对应浅位无托盘）");
        // 源、目标任一有未完成任务（状态缓存中）都不允许发起
        await EnsureNoRunningTaskAsync(from.Id);
        await EnsureNoRunningTaskAsync(to.Id);

        // 待搬装载行：未传物料=整托全搬，传了=只搬该物料（可再按批次收窄）
        // 【库位操作只认装载明细】wms_inventory 只是规格汇总，库位内具体物料在 wms_container_content 上
        var contentRows = await _contentRep.AsQueryable()
            .Includes(c => c.Batch).Includes(c => c.Container)
            .Where(c => c.LocationId == from.Id && c.Quantity > 0
                     && c.Status != WmsContainerContentStatusEnum.Cleared)
            .WhereIF(input.SkuId > 0, c => c.SkuId == input.SkuId)
            .ToListAsync();
        // 批次在关联批次表上，内存收口（批次主数据缺失时不因 join 丢行）
        if (!string.IsNullOrWhiteSpace(input.BatchNo))
            contentRows = contentRows.Where(c => (c.Batch?.BatchNo ?? "") == input.BatchNo).ToList();

        // 托盘归属回填：warehouse_id 为空的托盘会让按仓库汇总的统计口径漏掉这托盘的货
        // （统计缺行 → 任务完成写移库流水时报「账实不符」），发起移库时顺手按所在库位补齐
        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer { WarehouseId = from.WarehouseId })
            .Where(c => c.CurrentLocationId == from.Id && c.WarehouseId == null)
            .ExecuteCommandAsync();

        // 【任务制】不直接改数据：创建「待处理」移库任务，任务中心 Start/Finish 完成时
        // 由 SyncContainerByTaskAsync 才搬托盘 + 搬行 + 写流水；任务进行中库位在看板显示移动状态且不可点。
        List<WmsTaskDetail> taskRows;
        if (contentRows.Count == 0)
        {
            // 指定了物料/批次却没有对应装载行 → 是「搬错东西」而不是空托盘，直接拦掉
            if (input.SkuId > 0 || !string.IsNullOrWhiteSpace(input.BatchNo))
                throw Oops.Oh("该库位上没有指定物料/批次的可搬运库存");
            // 空托盘移库：只搬托盘、不动库存 → 1 行 SkuId=0/Qty=0 占位明细承载托盘编码
            taskRows = new() { new() { SkuId = 0, Quantity = 0, BatchNo = "", ContainerCode = pallet.Code } };
        }
        else
        {
            // 统计先行：历史数据缺统计行时补建（不覆盖账面），保证任务完成时移库流水能落账
            foreach (var g in contentRows.GroupBy(c => new { c.SkuId, c.BatchId }))
                await _stock.EnsureInventoryRowFromContentAsync(from.WarehouseId, g.Key.SkuId, g.Key.BatchId,
                    g.First().Batch?.BatchNo ?? "");

            taskRows = contentRows.Select(r => new WmsTaskDetail
            {
                SkuId = r.SkuId,
                Quantity = r.Quantity,
                BatchNo = r.Batch?.BatchNo ?? "",
                ContainerCode = r.Container?.Code ?? pallet.Code
            }).ToList();
        }
        // 移库单 + 明细（待执行）+ 设备任务一次落库：任务完成时 FinishMovementOrderAsync 回写单据为已完成
        var (movement, taskNo) = await _movementService.CreateBoardMoveAsync(from.WarehouseId, from.Id, to.Id,
            pallet.Code, taskRows, input.Remark ?? "库位看板移库");

        return new WmsLocationOpResultVo
        {
            OrderNo = movement.OrderNo,
            TaskNo = taskNo,
            Message = $"移库单 {movement.OrderNo}（待执行）与移库任务 {taskNo} 已创建（任务完成前库位不可操作）"
        };
    }

    /// <summary>
    /// 库位盘点（事务）：账面基准 = 该库位托盘装载明细汇总，不读 wms_inventory——
    ///   ① 差异入账（盘盈 InAsync / 盘亏 OutAsync）；② 同步装载明细（改数/补建/置清空）；
    ///   ③ EnsureInventoryRowFromContentAsync 补建缺失统计行，再按装载明细汇总刷新账面（与台账刷新同一门面）。
    /// 【账实不符也能盘】无该物料装载行但库位有托盘 → 放行（盘盈补建，盘零无需建行）；两者皆无 → 拦截。
    /// </summary>
    [ApiDescriptionSettings(Name = "Check"), HttpPost]
    [DisplayName("库位盘点")]
    public async Task<WmsLocationOpResultVo> Check(LocationCheckInput input)
    {
        var loc = await ValidLocationAsync(input.LocationId);
        if (input.SkuId <= 0) throw Oops.Oh("请选择物料");
        if (input.RealQty < 0) throw Oops.Oh("实盘数量不能为负数");

        var sku = await _skuRep.GetByIdAsync(input.SkuId);
        var skuName = sku?.Name ?? input.SkuId.ToString();

        // 【库位操作只认装载明细】账面 = 该库位 wms_container_content 汇总
        var (contents, bookQty) = await LoadCheckContentsAsync(loc, input);
        var con = await EnsureCheckableAsync(loc, input, contents);
        var delta = input.RealQty - bookQty;

        var db = Rep.Context;
        db.Ado.BeginTran();
        try
        {
            if (delta != 0) await PostCheckDeltaAsync(loc, input, delta);

            // 同步装载明细（改数 / 盘盈补建 / 实盘0置清空）
            var containerId = contents.Count > 0 ? contents[0].ContainerId : con!.Id;
            await SyncContentQtyAsync(containerId, loc, input.SkuId, input.BatchNo, input.RealQty, sku?.Unit);

            // 库位盘点执行完成 → 刷新统计总库存（与台账按钮同一门面，沿用本方法事务）。
            // 统计行的补缺由下方 RefreshTotalFromContentAsync 统一收口（装载有货但台账缺行会按汇总建行），
            // 故不再单独调 EnsureInventoryRowFromContentAsync——同一链路曾重复补缺两次全表汇总。
            // 静默模式：差异已由 PostCheckDeltaAsync 按「点击的库位」写进流水，
            // 这里只对齐汇总账，不再额外产生一条无库位的「库存刷新统计」流水。
            await _stock.RefreshTotalFromContentAsync(loc.WarehouseId, manageTran: false, writeHistory: false);

            db.Ado.CommitTran();
            var diffText = delta > 0 ? $"，盘盈 {delta}" : delta < 0 ? $"，盘亏 {-delta}" : "，账实相符";
            return new WmsLocationOpResultVo
            {
                Message = $"盘点完成：{skuName} 实盘 {input.RealQty}（账面 {bookQty}{diffText}）"
            };
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    /// <summary>
    /// 取账面基准：该库位该物料在库装载行 + 数量汇总。
    /// 【批次口径】未指定批次且多批次 → 拦截（避免盘错批次）；唯一批次自动回填给差异入账与统计刷新。
    /// </summary>
    private async Task<(List<WmsContainerContent> Contents, decimal BookQty)> LoadCheckContentsAsync(
        WmsLocation loc, LocationCheckInput input)
    {
        var contents = await _contentRep.AsQueryable().Includes(c => c.Batch)
            .Where(c => c.LocationId == loc.Id && c.SkuId == input.SkuId
                     && c.Quantity > 0 && c.Status != WmsContainerContentStatusEnum.Cleared)
            .ToListAsync();
        if (!string.IsNullOrWhiteSpace(input.BatchNo))
            contents = contents.Where(c => (c.Batch?.BatchNo ?? "") == input.BatchNo).ToList();
        else if (contents.Count > 1)
            throw Oops.Oh("该库位此物料存在多个批次，请指定批次后再盘点");

        if (contents.Count == 1 && string.IsNullOrWhiteSpace(input.BatchNo))
            input.BatchNo = contents[0].Batch?.BatchNo ?? "";

        return (contents, contents.Sum(c => c.Quantity));
    }

    /// <summary>无货校验：装载明细与托盘都没有 → 无货可盘；有托盘时回填容器码（盘盈建档场景放行）</summary>
    private async Task<WmsContainer?> EnsureCheckableAsync(WmsLocation loc, LocationCheckInput input,
        List<WmsContainerContent> contents)
    {
        var con = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == loc.Id);
        if (contents.Count == 0 && con == null)
            throw Oops.Oh("该库位上没有此物料的装载明细，且库位无托盘容器，无法盘点");
        if (con != null && string.IsNullOrWhiteSpace(input.ContainerCode))
            input.ContainerCode = con.Code;
        return con;
    }

    /// <summary>差异入账：先对齐统计行（保证可用量校验口径），再按盘盈/盘亏方向走库存门面落流水</summary>
    private async Task PostCheckDeltaAsync(WmsLocation loc, LocationCheckInput input, decimal delta)
    {
        var preBatchId = await GetBatchIdAsync(loc.WarehouseId, input.SkuId, input.BatchNo);
        await _stock.EnsureInventoryRowFromContentAsync(loc.WarehouseId, input.SkuId, preBatchId, input.BatchNo);

        var change = new WmsStockChangeInput
        {
            WarehouseId = loc.WarehouseId,
            LocationId = loc.Id,
            SkuId = input.SkuId,
            BatchNo = input.BatchNo ?? "",
            ContainerCode = input.ContainerCode ?? "",
            Qty = Math.Abs(delta),
            OperType = delta > 0 ? WmsStockOperTypeEnum.CheckGain : WmsStockOperTypeEnum.CheckLoss,
            BizType = "库位盘点",
            BizId = null,
            // 库位盘点没有单据号；用「库位编码 + 时间戳」生成可检索的业务号，避免流水 BizNo 全为空
            BizNo = $"LOC-CHECK-{loc.Code}-{DateTime.Now:yyyyMMddHHmmss}",
            Remark = input.Remark ?? "库位看板盘点"
        };
        if (delta > 0) await _stock.InAsync(change);
        else await _stock.OutAsync(change);
    }

    /// <summary>
    /// 托盘直接出入库（只建设备任务）：不建单、不动库存账，任务落「待处理」等设备执行——
    /// 供设备调度直接消费 task_data 执行搬运，业务账待设备回报后再另行入/扣。
    /// 【纯托盘操作】不涉及物料/数量/批次：校验只看托盘状态——入=库位无托盘（空托可换托，旧空托解绑回空闲池）、出=库位有托盘。
    /// 【双深前置】深位对应浅位有托盘时，不再拒绝：同事务创建浅位整托移库任务，原托盘任务等待其完成。
    /// 【允许任务期间腾挪】库位挂着上架/出库的业务任务时，现场仍可能需要把占位托盘出库到缓存位，
    ///   故不用 EnsureNoRunningTaskAsync 全量拦截，只防「同方向纯托盘任务」重复发起（见 EnsureNoSameDeviceTaskAsync）。
    /// </summary>
    [ApiDescriptionSettings(Name = "DeviceInOut"), HttpPost]
    [DisplayName("托盘直接出入库任务")]
    public async Task<WmsLocationOpResultVo> DeviceInOut(LocationDeviceInOutInput input)
    {
        // ① 统一入口校验库位与方向
        var loc = await ValidLocationAsync(input.LocationId);
        var isIn = IsInDirection(input.Direction);

        // ②③④ 并发护栏 + 双深前置移库 + 托盘校验建单，同事务保证不留半成品
        return await WmsDbScope.RunAsync(Rep.Context, async () =>
        {
            await EnsureNoSameDeviceTaskAsync(loc.Id, isIn);
            var clearTaskId = await CreateFrontMoveTaskIfNeededAsync(loc, input.MoveTargetLocationId,
                $"托盘{(isIn ? "入库" : "出库")}");
            var containerCode = await ValidateDeviceContainerAsync(loc, input, isIn);

            // 只创建设备任务（不建单、不动库存账）：SkuId=0/Qty=0 占位行只承载托盘码
            var task = await _taskCenter.CreateInOutTaskAsync(loc.WarehouseId, loc.Id,
                new List<LocationInOutDetailInput> { new() { SkuId = 0, Qty = 0 } },
                containerCode, isInbound: isIn, orderId: null, finished: false);
            if (clearTaskId.HasValue && clearTaskId.Value > 0)
                await _taskCenter.MarkWaitForClearTaskAsync(task.Id, clearTaskId.Value);

            return new WmsLocationOpResultVo
            {
                TaskNo = task.TaskNo,
                Message = $"{(isIn ? "入库" : "出库")}托盘设备任务已创建：{task.TaskNo}（{containerCode}，待设备执行）"
            };
        });
    }

    /// <summary>
    /// 托盘设备出入库的托盘校验：① 读取托盘状态；② 入库校验/换托；③ 出库取该库位托盘码。
    /// </summary>
    private async Task<string> ValidateDeviceContainerAsync(WmsLocation loc, LocationDeviceInOutInput input, bool isIn)
    {
        var (hasPallet, _) = await GetPalletStateAsync(loc);
        if (isIn) return await ResolveDeviceInboundPalletAsync(loc, input, hasPallet);
        if (!hasPallet) throw Oops.Oh("该库位无托盘，无法出库");

        // 出库对象就是该库位上的托盘，缺省取台账上的托盘码
        var atLoc = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == loc.Id);
        return string.IsNullOrWhiteSpace(input.ContainerCode) ? atLoc?.Code ?? "" : input.ContainerCode!;
    }

    /// <summary>
    /// 入库托盘解析：① 托盘码必填；② 已有托盘只允许空托换托；③ 托盘主数据必须存在。
    /// </summary>
    private async Task<string> ResolveDeviceInboundPalletAsync(WmsLocation loc, LocationDeviceInOutInput input,
        bool hasPallet)
    {
        if (string.IsNullOrWhiteSpace(input.ContainerCode)) throw Oops.Oh("请填写要入库的托盘/容器编码");
        if (hasPallet)
        {
            // 【空托不挡位】库位上只有空托盘时允许换新托盘入库：旧空托解绑回空闲池；有货托盘仍拒绝
            var atLoc = await _containerRep.GetFirstAsync(c => c.CurrentLocationId == loc.Id)
                        ?? throw Oops.Oh("该库位已有托盘，不能入库");
            var hasStock = await _contentRep.AsQueryable()
                .AnyAsync(i => i.LocationId == loc.Id && i.Quantity > 0
                            && i.Status != WmsContainerContentStatusEnum.Cleared);
            if (hasStock) throw Oops.Oh("该库位托盘已有货，不能入库；请先出库或移库");
            if (!string.Equals(atLoc.Code, input.ContainerCode, StringComparison.OrdinalIgnoreCase))
                await UnbindIdlePalletAsync(atLoc, loc.Id);
        }
        if (!await _containerRep.IsAnyAsync(c => c.Code == input.ContainerCode))
            throw Oops.Oh($"托盘不存在（{input.ContainerCode}）");
        return input.ContainerCode!;
    }

    /// <summary>旧空托解绑回空闲池：仅在库位上的托盘确认为空托后调用</summary>
    private async Task UnbindIdlePalletAsync(WmsContainer pallet, long locationId)
        => await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer
            {
                PreLocationId = locationId,
                CurrentLocationId = null,
                LocationCode = "",
                Status = WmsContainerStatusEnum.Idle
            })
            .Where(c => c.Id == pallet.Id)
            .ExecuteCommandAsync();

    /// <summary>
    /// 通用校验：当前库位是否有托盘。
    /// 口径：只认 wms_container.current_location_id，与看板/出入库「有无托盘」判定一致；OPC 信号不参与业务判定。
    /// </summary>
    internal async Task<bool> HasPalletAsync(long locationId)
    {
        if (locationId <= 0) return false;
        return await _containerRep.AsQueryable().AnyAsync(c => c.CurrentLocationId == locationId);
    }

    /// <summary>
    /// 通用校验：双深库位选中深位（DepthNo=2）时，对应浅位（DepthNo=1）是否有托盘。
    /// ① 非双深/非深位直接返回 false → ② 委托 GetDoubleDepthFrontAsync 按仓库+行列层定位浅位 → ③ 判断浅位是否有托盘。
    /// true=浅位有托盘（会挡住深位取放），false=无浅位托盘、找不到浅位或不是双深深位。
    /// </summary>
    internal async Task<(bool HasPallet, string? LocationCode)> HasDoubleDepthFrontPalletAsync(long locationId)
    {
        if (locationId <= 0) return (false, null);

        var deep = await Rep.GetByIdAsync(locationId);
        if (deep == null) return (false, null);

        // ① 浅位定位与前置移库、目标过滤共用同一入口，巷道不参与配对
        var front = await GetDoubleDepthFrontAsync(deep);
        if (front == null) return (false, null);

        // ②③ 托盘口径统一取容器台账 current_location_id
        return (await HasPalletAsync(front.Id), front.Code);
    }

    /// <summary>库位存在性公共校验：看板所有操作入口统一走这里（防幽灵操作）</summary>
    private async Task<WmsLocation> ValidLocationAsync(long locationId)
    {
        if (locationId <= 0) throw Oops.Oh("请选择库位");
        return await Rep.GetByIdAsync(locationId) ?? throw Oops.Oh($"库位不存在（Id={locationId}）");
    }

    /// <summary>方向解析：In/入库 → true，Out/出库 → false，其余值直接拦截</summary>
    private static bool IsInDirection(string direction) => direction?.Trim().ToLower() switch
    {
        "in" or "入库" => true,
        "out" or "出库" => false,
        _ => throw Oops.Oh("方向只能是入库（In）或出库（Out）")
    };

    /// <summary>
    /// 出入库明细行归一化：多规格（Details）与旧单行字段（SkuId/Qty/BatchNo）统一成一套行列表——
    /// 过滤无效行、同物料同批次合并（避免分两行各校验可用量、合计却超量的漏洞），并逐行基础校验。
    /// </summary>
    private static List<LocationInOutDetailInput> NormalizeInOutRows(LocationInOutInput input)
    {
        var raw = input.Details is { Count: > 0 }
            ? input.Details
            : new List<LocationInOutDetailInput>
            {
                new() { SkuId = input.SkuId, Qty = input.Qty, BatchNo = input.BatchNo }
            };

        // 同物料同批次合并为一行（数量相加），保证可用量/容量按合计校验
        var rows = raw
            .Where(r => r != null && r.SkuId > 0)
            .GroupBy(r => (r.SkuId, BatchNo: r.BatchNo ?? ""))
            .Select(g => new LocationInOutDetailInput
            {
                SkuId = g.Key.SkuId,
                BatchNo = string.IsNullOrEmpty(g.Key.BatchNo) ? null : g.Key.BatchNo,
                Qty = g.Sum(x => x.Qty)
            })
            .ToList();

        if (rows.Count == 0) throw Oops.Oh("请至少填写一行物料明细");
        if (rows.Count > 100) throw Oops.Oh("单次最多操作 100 行物料明细");
        foreach (var r in rows)
            if (r.Qty <= 0)
                throw Oops.Oh("每行操作数量必须大于 0");
        return rows;
    }

    /// <summary>按「库位+物料(+批次)」定位唯一装载明细行：不指定批次且命中多批次时拦截，避免拣错批次</summary>
    private async Task<WmsContainerContent> FindInvAsync(long locationId, long skuId, string? batchNo) =>
        await FindInvOrNullAsync(locationId, skuId, batchNo)
        ?? throw Oops.Oh("该库位上没有此物料的装载明细，无法操作");

    /// <summary>同 FindInvAsync，但无行时返回 null（调用方按场景决定报错还是走托盘盘盈建账）</summary>
    private async Task<WmsContainerContent?> FindInvOrNullAsync(long locationId, long skuId, string? batchNo)
    {
        var rows = await _contentRep.AsQueryable()
            .Includes(i => i.Sku).Includes(i => i.Batch)
            .Where(i => i.LocationId == locationId && i.SkuId == skuId
                     && i.Quantity > 0 && i.Status != WmsContainerContentStatusEnum.Cleared)
            .ToListAsync();
        // 批次在关联批次表上，内存收口（指定批次必须对上，批次主数据缺失按空串口径）
        if (!string.IsNullOrWhiteSpace(batchNo))
            rows = rows.Where(i => (i.Batch?.BatchNo ?? "") == batchNo).ToList();
        if (rows.Count > 1) throw Oops.Oh("该库位此物料存在多个批次，请指定批次后再操作");
        return rows.Count == 0 ? null : rows[0];
    }

    /// <summary>库位存在未完成任务时禁止发起物料类新操作（StartInOut / Move）——任务状态缓存期间的后端防线</summary>
    private async Task EnsureNoRunningTaskAsync(long locationId)
    {
        var busy = await _taskRep.AsQueryable()
            .Where(t => t.SourceLocationId == locationId || t.TargetLocationId == locationId)
            .Where(t => t.Status == WmsTaskStatusEnum.Undefined
                     || t.Status == WmsTaskStatusEnum.Waiting
                     || t.Status == WmsTaskStatusEnum.Running
                     || t.Status == WmsTaskStatusEnum.DeviceDone
                     || t.Status == WmsTaskStatusEnum.Retry)
            .AnyAsync();
        if (busy) throw Oops.Oh("该库位存在未完成任务，请等待任务完成后再操作");
    }

    /// <summary>
    /// 托盘出入库的防重复：只拦「同库位 + 同方向 + 未完成的纯托盘设备任务」。
    /// 【为什么不用 EnsureNoRunningTaskAsync】库位上可能挂着上架/出库/移库的业务任务，
    ///   此时现场仍需要把占位托盘出库到缓存位（或换一个空托）才能继续作业；
    ///   纯托盘任务以 OrderId/RelatedTaskId 均为空识别，不动物料账，可与业务任务并存。
    /// </summary>
    private async Task EnsureNoSameDeviceTaskAsync(long locationId, bool isInbound)
    {
        var orderType = isInbound ? WmsTaskOrderTypeEnum.InboundTask : WmsTaskOrderTypeEnum.OutboundTask;
        var busy = await _taskRep.AsQueryable()
            .Where(t => t.OrderType == orderType && t.OrderId == null && t.RelatedTaskId == null)
            .Where(t => t.SourceLocationId == locationId || t.TargetLocationId == locationId)
            .Where(t => t.Status == WmsTaskStatusEnum.Undefined
                     || t.Status == WmsTaskStatusEnum.Waiting
                     || t.Status == WmsTaskStatusEnum.Running
                     || t.Status == WmsTaskStatusEnum.DeviceDone
                     || t.Status == WmsTaskStatusEnum.Retry)
            .AnyAsync();
        if (busy) throw Oops.Oh("该库位已有同方向的待执行托盘任务，请勿重复发起");
    }

    /// <summary>
    /// 单库位托盘状态：业务判定只看容器表（current_location_id = 库位Id），与看板 HasPallet 完全同口径；
    /// OPC 读到的值只回传给调用方做现场核对，不参与放行/拦截——设备信号与台账不一致时不应误挡业务。
    /// </summary>
    private async Task<(bool HasPallet, bool? OpcHasPallet)> GetPalletStateAsync(WmsLocation loc)
    {
        var ledger = await HasPalletAsync(loc.Id);
        var opc = await ReadPalletFromOpcAsync(new List<string> { loc.Code });
        return (ledger, opc != null && opc.TryGetValue(loc.Code, out var has) ? has : null);
    }

    /// <summary>OPC 托盘状态短缓存：看板 8 秒轮询、批量点选都会重复读同一批节点，3 秒内复用结果既保实时又不打爆设备连接</summary>
    private static readonly ConcurrentDictionary<string, (bool HasPallet, DateTime At)> OpcPalletCache = new();

    /// <summary>缓存有效期（秒）：大于一次看板交互、小于轮询间隔，任务状态变化仍能即时反映</summary>
    private static readonly TimeSpan OpcCacheTtl = TimeSpan.FromSeconds(3);

    /// <summary>
    /// OPC 连接失败熔断时刻：设备离线时 ConnectAsync 的端点发现要空耗约 4 秒，
    /// 看板 8 秒轮询每次都撞一次会把接口拖到 4s+。失败后记时刻，窗口内直接跳过设备读取回退台账（0ms），
    /// 窗口过后自动重试一次——设备恢复后无需重启即回到实时读取。
    /// </summary>
    private static DateTime? OpcFailAt;

    /// <summary>熔断窗口：失败后该时长内不发起设备连接（60 秒 = 离线时每分钟才探测一次，其余请求全走台账 0 耗时）</summary>
    private static readonly TimeSpan OpcBreakerTtl = TimeSpan.FromSeconds(60);

    /// <summary>
    /// OPC UA 批量读库位托盘状态：约定节点 Id = WMS/{库位编码}/HasPallet（true/1 = 有托盘，现场按此约定布点）。
    /// OPC 未启用、连接异常、节点状态非 Good → 返回 null 由调用方回退台账，看板不因设备离线而不可用。
    /// 【性能】命中 3 秒短缓存直接复用，只对未命中的节点发起读请求（按 200 个一批，OPC 单次读上限）；
    ///         连接失败进入 60 秒熔断窗口，窗口内不再撞设备（失败路径 4s → 0ms）。
    /// </summary>
    private async Task<Dictionary<string, bool>?> ReadPalletFromOpcAsync(List<string> codes)
    {
        if (codes.Count == 0) return new Dictionary<string, bool>();
        try
        {
            if (!_opcUa.GetConfig().Enabled) return null; // 未启用 OPC UA 服务

            // 熔断窗口内直接回退台账：设备离线时每次连接尝试约 4 秒，会拖慢整个看板查询
            if (OpcFailAt != null && DateTime.Now - OpcFailAt.Value < OpcBreakerTtl) return null;

            var map = new Dictionary<string, bool>();
            var now = DateTime.Now;
            var miss = new List<string>();
            foreach (var code in codes.Distinct())
            {
                if (OpcPalletCache.TryGetValue(code, out var hit) && now - hit.At < OpcCacheTtl) map[code] = hit.HasPallet;
                else miss.Add(code);
            }
            if (miss.Count == 0) return map;

            foreach (var chunk in miss.Chunk(200)) // OpcUaReadInput 单次上限 200 节点
            {
                var nodes = chunk.Select(c => $"WMS/{c}/HasPallet").ToList();
                var reads = await _opcUa.Read(new OpcUaReadInput { NodeIds = nodes });
                for (var i = 0; i < chunk.Length; i++)
                {
                    var r = reads.FirstOrDefault(x => x.NodeId == nodes[i] && x.IsGood);
                    if (r == null) continue; // 读失败的库位留给调用方回退台账
                    var has = r.Value.Equals("True", StringComparison.OrdinalIgnoreCase) || r.Value == "1";
                    map[chunk[i]] = has;
                    OpcPalletCache[chunk[i]] = (has, now);
                }
            }
            OpcFailAt = null; // 走到这里说明连接成功（含节点状态非 Good），解除熔断
            return map;
        }
        catch
        {
            OpcFailAt = DateTime.Now; // 进入熔断窗口：窗口内看板不再撞设备连接
            return null; // 设备离线/超时：整体回退台账
        }
    }

    /// <summary>盘点后同步托盘内物料数量：按「容器 + 物料 + 批次」定位装载行改为实盘数，再重算装载合计</summary>
    private async Task SyncContentQtyAsync(long containerId, WmsLocation loc, long skuId, string? batchNo, decimal realQty, string? unit)
    {
        var content = await FindContentAsync(loc.WarehouseId, containerId, skuId, batchNo);
        if (content == null)
        {
            // 盘盈建档：托盘上原本没有这批货时，装载明细也要补一行，否则托盘上仍然看不到物料
            if (realQty > 0)
                await _contentRep.InsertAsync(new WmsContainerContent
                {
                    ContainerId = containerId,
                    LocationId = loc.Id,
                    SkuId = skuId,
                    BatchId = await GetBatchIdAsync(loc.WarehouseId, skuId, batchNo),
                    Quantity = realQty,
                    Unit = unit,
                    Status = WmsContainerContentStatusEnum.InStock
                });
        }
        else
        {
            await _contentRep.AsUpdateable()
                .SetColumns(c => new WmsContainerContent
                {
                    Quantity = realQty,
                    LocationId = loc.Id,
                    Status = realQty > 0 ? WmsContainerContentStatusEnum.InStock : WmsContainerContentStatusEnum.Cleared
                })
                .Where(c => c.Id == content.Id)
                .ExecuteCommandAsync();
        }

        await RefreshContainerQtyAsync(containerId);
    }

    /// <summary>按 容器+物料+批次 定位装载明细：优先批次Id精确匹配，唯一行兜底仅限批次一致</summary>
    private async Task<WmsContainerContent?> FindContentAsync(long warehouseId, long containerId, long skuId, string? batchNo)
    {
        var rows = await _contentRep.AsQueryable()
            .Where(c => c.ContainerId == containerId && c.SkuId == skuId).ToListAsync();
        if (rows.Count == 0) return null;

        var batchId = await GetBatchIdAsync(warehouseId, skuId, batchNo);
        var hit = rows.FirstOrDefault(c => c.BatchId == batchId);
        // 唯一行兜底只在批次也一致时复用（历史行未挂批次 → 双方都是 null，照常复用）：
        // 批次不一致还复用会把新批次的货加进旧行，统计按批次刷却对不上该行 → 账实不符
        return hit ?? (rows.Count == 1 && rows[0].BatchId == batchId ? rows[0] : null);
    }

    /// <summary>批次号 → 批次Id（无批次号/无主数据返回 null，装载明细允许 BatchId 为空）</summary>
    private async Task<long?> GetBatchIdAsync(long warehouseId, long skuId, string? batchNo)
    {
        if (string.IsNullOrWhiteSpace(batchNo)) return null;
        var query = _batchRep.AsQueryable().Where(b => b.SkuId == skuId && b.BatchNo == batchNo);
        if (warehouseId > 0) query = query.Where(b => b.WarehouseId == warehouseId);
        var batch = await query.FirstAsync();
        return batch?.Id;
    }

    /// <summary>容器装载合计 = 装载明细数量之和（入库上限校验与看板装载进度都用它）</summary>
    private async Task RefreshContainerQtyAsync(long containerId)
    {
        var total = await _contentRep.AsQueryable().Where(c => c.ContainerId == containerId).SumAsync(c => c.Quantity);
        await _containerRep.AsUpdateable()
            .SetColumns(c => new WmsContainer { CurrentUnitQty = total })
            .Where(c => c.Id == containerId)
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 托盘内某物料的可出数量：优先同批次装载行，找不到同批次则退化为该物料全部装载行合计；
    /// 完全没有装载明细返回 null（不做装载量限制，只按账面可用校验）。
    /// </summary>
    private static decimal? LoadedQty(List<WmsContainerContent> contents, long skuId, string? batchNo)
    {
        var sameSku = contents.Where(c => c.SkuId == skuId).ToList();
        if (sameSku.Count == 0) return null;
        var sameBatch = sameSku.Where(c => (c.Batch?.BatchNo ?? "") == (batchNo ?? "")).ToList();
        return (sameBatch.Count > 0 ? sameBatch : sameSku).Sum(c => c.Quantity - c.LockedQuantity);
    }

    #endregion 库位看板

    /// <summary>
    /// 推算本批将要生成的库位编码（列层矩阵口径）。
    /// 共享给 CheckPositionAsync 做预查、后续其他需要预知编码的逻辑也可复用。
    /// </summary>
    private async Task<HashSet<string>> BuildCodesAsync(BatchLocationInput input, int depthCount)
    {
        var codes = new HashSet<string>();
        var isDouble = depthCount == 2; // 双深每个行列层多生成一个后位（编码带深度尾缀）

        var aisleIds = input.Aisles.Select(a => a.AisleId).Distinct().ToList();
        var rowNoDict = (await _aisleRep.AsQueryable()
                .Where(a => aisleIds.Contains(a.Id))
                .Select(a => new { a.Id, a.RowNo })
                .ToListAsync())
            .ToDictionary(a => a.Id, a => a.RowNo);

        foreach (var row in input.Aisles)
        {
            if (rowNoDict.TryGetValue(row.AisleId, out var rowNo) && rowNo.HasValue)
            {
                for (var col = 1; col <= input.ColCount; col++)
                    for (var layer = 1; layer <= input.LayerCount; layer++)
                        for (var depth = 1; depth <= depthCount; depth++)
                            codes.Add(isDouble ? $"{rowNo.Value}-{col}-{layer}-{depth}" : $"{rowNo.Value}-{col}-{layer}");
            }
        }

        return codes;
    }

    /// <summary>校验本批生成的库位编码是否已存在于数据库（uk_location_wh_code 提前拦截）</summary>
    private async Task CheckPositionAsync(BatchLocationInput input, int depthCount)
    {
        var codes = await BuildCodesAsync(input, depthCount);

        var existCodes = await Rep.AsQueryable()
            .Where(u => u.WarehouseId == input.WarehouseId && codes.Contains(u.Code))
            .Select(u => u.Code)
            .ToListAsync();

        if (existCodes.Count > 0)
            throw Oops.Oh($"以下库位编码已存在：{string.Join(", ", existCodes)}");
    }

    /// <summary>校验所选巷道是否有重复（同一 AisleId 不应在 Aisles 列表中出现多次）</summary>
    private static void CheckAisle(BatchLocationInput input)
    {
        var dupGroups = input.Aisles
            .GroupBy(a => a.AisleId)
            .Where(g => g.Count() > 1)
            .Select(g => g.Key)
            .ToList();

        if (dupGroups.Count > 0)
            throw Oops.Oh($"所选巷道存在重复，重复的巷道Id：{string.Join(", ", dupGroups)}");
    }
}