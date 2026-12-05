namespace Wms.Application;

/// <summary>
/// 立体库 3D 演示看板服务（路由 /api/wmsBoard3D/state，Furion 自动去掉 Get 前缀）
///
/// 【定位】给工作台 3D 动画页与外部免登录链接提供一次性的只读状态快照：
///   仓库 → 巷道 → 库位格子（含双深位）→ 托盘占位 → 未终结设备任务。
/// 【只读与脱敏】整个类 [AllowAnonymous]，仅暴露 GET（状态快照 / 配置体检）；不返回物料/批次/精确数量/单据/客户/执行人，
///   任务单号与托盘编码掩码，库位 Id/编码作为交互必需保留。写操作一律走既有鉴权接口，本服务不提供。
/// 【缓存】前端首次加载后自行缓存整仓快照，只有点「加载/刷新」或仓库无缓存时才请求；
///   因此后端不再做快照缓存——否则模拟出入库后立即刷新会读到 2 秒内的旧任务，动画和数据都会滞后。
/// 【复用】库位、容器、装载、任务均直读既有主数据，不新增表、不改既有结算链路。
/// </summary>
[AllowAnonymous]
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsBoard3DService : IDynamicApiController, ITransient
{
    private readonly SqlSugarRepository<WmsWarehouse> _warehouseRep;
    private readonly SqlSugarRepository<WmsAisle> _aisleRep;
    private readonly SqlSugarRepository<WmsDevice> _deviceRep;
    private readonly SqlSugarRepository<WmsLocation> _locationRep;
    private readonly SqlSugarRepository<WmsContainer> _containerRep;
    private readonly SqlSugarRepository<WmsContainerContent> _contentRep;
    private readonly SqlSugarRepository<WmsTask> _taskRep;
    private readonly SqlSugarRepository<WmsTaskDetail> _detailRep;

    public WmsBoard3DService(
        SqlSugarRepository<WmsWarehouse> warehouseRep,
        SqlSugarRepository<WmsAisle> aisleRep,
        SqlSugarRepository<WmsDevice> deviceRep,
        SqlSugarRepository<WmsLocation> locationRep,
        SqlSugarRepository<WmsContainer> containerRep,
        SqlSugarRepository<WmsContainerContent> contentRep,
        SqlSugarRepository<WmsTask> taskRep,
        SqlSugarRepository<WmsTaskDetail> detailRep)
    {
        _warehouseRep = warehouseRep;
        _aisleRep = aisleRep;
        _deviceRep = deviceRep;
        _locationRep = locationRep;
        _containerRep = containerRep;
        _contentRep = contentRep;
        _taskRep = taskRep;
        _detailRep = detailRep;
    }

    /// <summary>查询立体库状态快照（warehouseId=0 取第一个启用仓库，aisleId=0 显示全部巷道）</summary>
    [HttpGet]
    [DisplayName("查询立体库3D状态（匿名只读）")]
    public async Task<WmsBoard3DStateVo> GetState([FromQuery] long warehouseId = 0, [FromQuery] long aisleId = 0)
    {
        var warehouses = await LoadWarehousesAsync();
        var current = warehouses.FirstOrDefault(w => w.Id == warehouseId) ?? warehouses.FirstOrDefault();
        if (current == null) throw Oops.Oh("没有可展示的启用仓库");

        var aisleRows = await LoadAisleRowsAsync(current.Id);
        var stackers = await LoadStackersAsync(current.Id);
        var locations = await _locationRep.AsQueryable().Where(l => l.WarehouseId == current.Id).ToListAsync();
        var aisles = BuildAisles(aisleRows, stackers, locations, aisleId);
        var cells = await BuildCellsAsync(aisles, locations);
        var tasks = await BuildTasksAsync(current.Id, cells);

        var data = new WmsBoard3DStateVo
        {
            Warehouses = warehouses,
            WarehouseId = current.Id,
            WarehouseName = current.Name,
            Aisles = aisles,
            Cells = cells,
            Tasks = tasks,
            ServerTime = DateTime.Now
        };
        return data;
    }

    /// <summary>
    /// 配置体检（匿名只读）：只检查 3D 建模所需的仓库/巷道/库位坐标与设备绑定，
    /// 不读写业务数据。页面据此提示「配置完为什么画不出来 / 画歪了」。
    /// </summary>
    [HttpGet]
    [DisplayName("立体库配置体检（匿名只读）")]
    public async Task<WmsBoard3DConfigCheckVo> GetCheckConfig([FromQuery] long warehouseId = 0)
    {
        // ① 选仓：取指定仓库，否则取第一个启用仓库
        var warehouses = await LoadWarehousesAsync();
        var current = warehouses.FirstOrDefault(w => w.Id == warehouseId) ?? warehouses.FirstOrDefault()
            ?? throw Oops.Oh("没有可展示的启用仓库");
        var result = new WmsBoard3DConfigCheckVo { WarehouseId = current.Id, WarehouseName = current.Name };

        // ② 预取：巷道为空时无需再查堆垛机/库位，直接返回提示
        var aisleRows = await LoadAisleRowsAsync(current.Id);
        if (aisleRows.Count == 0)
        {
            result.Issues.Add(new WmsBoard3DConfigIssueVo
            {
                Level = "error",
                Title = "没有启用巷道",
                Detail = "请先在「巷道管理」新增并启用巷道，再批量生成库位。"
            });
            return result;
        }
        var stackers = await LoadStackersAsync(current.Id);
        var locations = await _locationRep.AsQueryable()
            .Where(l => l.WarehouseId == current.Id).ToListAsync();
        var aisles = BuildAisles(aisleRows, stackers, locations, 0);
        var ctx = new ConfigCheckContext(result, aisleRows, aisles, locations);

        // ③ 按固定顺序执行 8 类检查，保证问题列表顺序稳定
        CheckAisleRowAndStackerBinding(ctx);
        CheckStackerAisleCount(ctx);
        CheckMissingLocationCoordinates(ctx);
        CheckDuplicateCoordinates(ctx);
        CheckLocationRowMatch(ctx);
        CheckDoubleDepthConfig(ctx);
        CheckColumnLayerGaps(ctx);
        CheckAisleSize(ctx);

        // ④ 全部通过时补一条 ok，便于前端区分「已检查」与「未检查」
        if (result.Issues.Count == 0)
            ctx.Add("ok", "配置完整", "仓库、巷道、库位坐标与堆垛机绑定均满足 3D 建模要求。");
        return result;
    }

    /// <summary>配置体检上下文：一次预取，供 8 类检查复用，避免重复查询与重复过滤</summary>
    private sealed class ConfigCheckContext
    {
        public ConfigCheckContext(WmsBoard3DConfigCheckVo result, List<WmsAisle> aisleRows,
            List<WmsBoard3DAisleVo> aisles, List<WmsLocation> locations)
        {
            Result = result;
            AisleRows = aisleRows;
            Aisles = aisles;
            AisleIds = aisleRows.Select(a => a.Id).ToHashSet();
            Scoped = locations.Where(l => AisleIds.Contains(l.AisleId)).ToList();
            Renderable = Scoped.Where(IsRenderable).ToList();
        }

        public WmsBoard3DConfigCheckVo Result { get; }
        public List<WmsAisle> AisleRows { get; }
        public List<WmsBoard3DAisleVo> Aisles { get; }
        public HashSet<long> AisleIds { get; }
        public List<WmsLocation> Scoped { get; }
        public List<WmsLocation> Renderable { get; }

        public void Add(string level, string title, string detail) =>
            Result.Issues.Add(new WmsBoard3DConfigIssueVo { Level = level, Title = title, Detail = detail });
    }

    /// <summary>① 排号 / 设备绑定：排号是库位编码首段与自动配对依据；未绑定设备只画货架</summary>
    private static void CheckAisleRowAndStackerBinding(ConfigCheckContext ctx)
    {
        foreach (var a in ctx.AisleRows.Where(a => a.RowNo is not > 0))
            ctx.Add("error", $"巷道 {a.Code} 未设置排号", "排号是库位编码首段与堆垛机配对依据，批量生成库位会被拒绝。");
        foreach (var a in ctx.Aisles.Where(a => a.StackerDeviceId == null))
            ctx.Add("warn", $"巷道 {a.Code} 未绑定堆垛机", "3D 仍会展示货架与库位，但不播放设备动画。");
    }

    /// <summary>② 一台堆垛机正常服务 1~2 排；3 排以上 3D 会外扩显示，并提示检查关联排号</summary>
    private static void CheckStackerAisleCount(ConfigCheckContext ctx)
    {
        foreach (var group in ctx.Aisles.Where(a => a.StackerDeviceId != null).GroupBy(a => a.StackerDeviceId!.Value))
        {
            var rows = group.ToList();
            var stacker = rows[0].StackerName is { Length: > 0 } name ? name : rows[0].StackerCode;
            if (rows.Count > 2)
                ctx.Add("warn", $"堆垛机 {stacker} 关联了 {rows.Count} 排货架",
                    "3D 会把第 3 排起向外侧展开以避免重叠；现场一台堆垛机通常只服务 1~2 排，请检查关联排号。");
            if (rows.Select(a => a.ColNo ?? 0).Distinct().Count() > 1)
                ctx.Add("warn", $"堆垛机 {stacker} 的货架 ColNo 不一致",
                    "3D 会按平面图列号沿货架长度方向错开，请确认这是现场真实布局。");
        }
    }

    /// <summary>③ 库位坐标：缺列/层坐标的库位不会出现在 3D 货架上</summary>
    private static void CheckMissingLocationCoordinates(ConfigCheckContext ctx)
    {
        var unplaced = ctx.Scoped.Where(l => !IsRenderable(l)).ToList();
        if (unplaced.Count == 0) return;
        ctx.Add("error", $"{unplaced.Count} 个库位缺少列/层坐标",
            $"{string.Join("、", unplaced.Take(8).Select(l => l.Code))}{(unplaced.Count > 8 ? " 等" : "")} 不会出现在 3D 中，请补全 col_no/layer_no。");
    }

    /// <summary>④ 同一巷道内坐标重复：3D 会把多个库位叠在同一格</summary>
    private static void CheckDuplicateCoordinates(ConfigCheckContext ctx)
    {
        var duplicates = ctx.Renderable
            .GroupBy(l => $"{l.AisleId}-{l.ColNo}-{l.LayerNo}-{l.DepthNo}")
            .Where(g => g.Count() > 1).ToList();
        if (duplicates.Count == 0) return;
        ctx.Add("error", $"{duplicates.Count} 组库位坐标重复",
            string.Join("、", duplicates.Take(4).Select(g => $"{g.Count()} 个重叠于 {g.First().Code}")) + "，会导致 3D 格子互相遮挡。");
    }

    /// <summary>⑤ 库位排号应与所属巷道一致（批量生成按巷道排号写入）</summary>
    private static void CheckLocationRowMatch(ConfigCheckContext ctx)
    {
        var rowById = ctx.AisleRows.ToDictionary(a => a.Id, a => a.RowNo);
        var rowMismatch = ctx.Renderable
            .Where(l => rowById.TryGetValue(l.AisleId, out var row) && row is > 0 && l.RowNo != row).ToList();
        if (rowMismatch.Count == 0) return;
        ctx.Add("warn", $"{rowMismatch.Count} 个库位排号与巷道不一致",
            $"{string.Join("、", rowMismatch.Take(8).Select(l => l.Code))} 的 row_no 与所属巷道排号不同，任务坐标可能对不上。");
    }

    /// <summary>⑥ 双深配置：有深位时应覆盖每个「列-层」；depth_type 与 depth_no 不能矛盾</summary>
    private static void CheckDoubleDepthConfig(ConfigCheckContext ctx)
    {
        foreach (var aisle in ctx.Aisles.Where(a => a.HasDoubleDepth))
        {
            var mine = ctx.Renderable.Where(l => l.AisleId == aisle.Id).ToList();
            var deepKeys = mine.Where(l => l.DepthNo == 2).Select(l => $"{l.ColNo}-{l.LayerNo}").ToHashSet();
            var missing = mine.Where(l => l.DepthNo != 2 && !deepKeys.Contains($"{l.ColNo}-{l.LayerNo}")).ToList();
            if (missing.Count > 0)
                ctx.Add("warn", $"巷道 {aisle.Code} 双深缺深位",
                    $"{missing.Count} 个前位没有对应的 depth_no=2 深位（如 {missing[0].Code}），双深货架纵深会缺一格。");
        }
        var depthConflicts = ctx.Renderable.Where(l => l.DepthType == "2" && (l.DepthNo ?? 1) > 1).ToList();
        if (depthConflicts.Count == 0) return;
        ctx.Add("warn", $"{depthConflicts.Count} 个库位深度类型冲突",
            $"{string.Join("、", depthConflicts.Take(8).Select(l => l.Code))} 标为单深却配置了 depth_no=2，请改成双深或改回前位。");
    }

    /// <summary>⑦ 列/层断档：3D 按坐标定位，空列空层会留下缺口</summary>
    private static void CheckColumnLayerGaps(ConfigCheckContext ctx)
    {
        foreach (var aisle in ctx.Aisles)
        {
            var mine = ctx.Renderable.Where(l => l.AisleId == aisle.Id).ToList();
            if (mine.Count == 0) continue;
            var cols = mine.Select(l => l.ColNo).ToHashSet();
            var colHoles = Enumerable.Range(1, Math.Max(1, aisle.MaxCol)).Where(c => !cols.Contains(c)).ToList();
            if (colHoles.Count > 0)
                ctx.Add("warn", $"巷道 {aisle.Code} 列号不连续",
                    $"缺列 {string.Join("、", colHoles.Take(10))}{(colHoles.Count > 10 ? " 等" : "")}，3D 会保留对应空位。");
            var layers = mine.Select(l => l.LayerNo).ToHashSet();
            var layerHoles = Enumerable.Range(1, Math.Max(1, aisle.MaxLayer)).Where(l => !layers.Contains(l)).ToList();
            if (layerHoles.Count > 0)
                ctx.Add("warn", $"巷道 {aisle.Code} 层号不连续",
                    $"缺层 {string.Join("、", layerHoles.Take(10))}{(layerHoles.Count > 10 ? " 等" : "")}，3D 会保留对应空位。");
        }
    }

    /// <summary>⑧ 米级尺寸：未填长度/宽度的巷道按默认比例建模（不影响使用，只与现场尺寸有偏差）</summary>
    private static void CheckAisleSize(ConfigCheckContext ctx)
    {
        var noSize = ctx.AisleRows.Where(a => !(a.Length > 0) && !(a.Width > 0)).ToList();
        if (noSize.Count == 0) return;
        ctx.Add("info", $"{noSize.Count} 条巷道未填写长度/宽度",
            $"{string.Join("、", noSize.Take(8).Select(a => a.Code))}{(noSize.Count > 8 ? " 等" : "")} 的 3D 尺寸按默认比例显示；填写巷道长度/宽度后可更贴近现场。");
    }

    /// <summary>仓库白名单：只返回启用仓库，外部链接无法遍历停用/其它租户仓库</summary>
    private async Task<List<WmsBoard3DWarehouseVo>> LoadWarehousesAsync()
    {
        var rows = await _warehouseRep.AsQueryable()
            .Where(w => w.Status == StatusEnum.Enable)
            .OrderBy(w => w.Id, OrderByType.Asc)
            .Select(w => new { w.Id, w.Name }).ToListAsync();
        return rows.Select(r => new WmsBoard3DWarehouseVo { Id = r.Id, Name = r.Name }).ToList();
    }

    /// <summary>查启用巷道（巷道过滤放在内存做，避免把 3D 页面参数拼进 SQL 谓词）</summary>
    private async Task<List<WmsAisle>> LoadAisleRowsAsync(long warehouseId)
    {
        // 按仓库平面坐标排序：排(RowNo)→列(ColNo)→Id，保证 3D 里 Z 轴巷道顺序与配置一致
        return await _aisleRep.AsQueryable()
            .Where(a => a.WarehouseId == warehouseId && a.Status == WmsAisleStatusEnum.Enable)
            .OrderBy(a => new { a.RowNo, a.ColNo, a.Id })
            .ToListAsync();
    }

    /// <summary>
    /// 查询该仓库的堆垛机设备：只决定巷道是否画设备，未绑定设备的巷道仍会返回库位供展示。
    /// 绑定口径：统一取 wms_aisle.stacker_device_id，设备档案不再保存巷道。
    /// </summary>
    private async Task<List<WmsDevice>> LoadStackersAsync(long warehouseId)
    {
        return await _deviceRep.AsQueryable()
            .Where(d => d.WarehouseId == warehouseId && d.DeviceType == WmsDeviceTypeEnum.Stacker)
            .OrderBy(d => d.Id)
            .ToListAsync();
    }

    /// <summary>
    /// 巷道投影：返回仓库内全部启用巷道（含其库位），是否绑定堆垛机只决定「画不画设备」。
    /// 配对规则（决定 3D 里「两排货架 + 中间一条轨道」的物理格局）：
    ///   · 显式配置：巷道 A 自身绑定堆垛机 D，且 A.RelatedRowNo = B.RowNo → B 与 A 共享 D；
    ///   · 自动配对：A 没有配置 RelatedRowNo 时，默认与相邻排（RowNo+1，其次 RowNo-1）共享 D，
    ///     保证「相邻两排共用一台堆垛机、轨道停在两排中间」的开箱即用效果；
    ///   · 相邻排自己也绑定了堆垛机、或已被别的堆垛机占用时跳过，绝不让一条巷道挂两台设备；
    ///   · 没有设备可配对的巷道照常返回，StackerDeviceId/StackerName 留空，
    ///     前端只画货架与库位、不画堆垛机与巷道轨道（库位可点、可查看，只是没有设备动画）。
    /// </summary>
    private static List<WmsBoard3DAisleVo> BuildAisles(
        List<WmsAisle> rows,
        List<WmsDevice> stackers,
        List<WmsLocation> locations,
        long aisleId)
    {
        // ① 建索引：堆垛机按 Id、巷道按排号，供配对阶段 O(1) 查找
        var stackerById = stackers.ToDictionary(d => d.Id);
        var aisleByRow = rows
            .Where(a => a.RowNo is > 0)
            .GroupBy(a => a.RowNo!.Value)
            .ToDictionary(g => g.Key, g => g.First());

        // ② 自身绑定：新字段优先，其次兼容设备台账的 aisle_id 指向本巷道
        var ownStacker = BuildOwnStackerMap(rows, stackers, stackerById);

        // ③ 关联排号：把自身堆垛机共享给对面巷道（对面自己已绑定则保留自己的）
        var stackerByAisle = new Dictionary<long, WmsDevice>(ownStacker);
        ApplyRelatedRows(rows, aisleByRow, ownStacker, stackerByAisle);

        // ④ 自动配对：没有显式关联排号的堆垛机默认服务相邻排（RowNo+1，其次 RowNo-1）
        ApplyAutoPairing(rows, ownStacker, stackerByAisle);

        // ⑤ 投影：按 aisleId 过滤并组装 VO，按排/列/Id 排序
        return ProjectAisles(rows, stackerByAisle, ownStacker, locations, aisleId);
    }

    /// <summary>② 自身绑定：巷道 StackerDeviceId 优先，兼容设备台账 aisle_id 指向本巷道</summary>
    private static Dictionary<long, WmsDevice> BuildOwnStackerMap(
        List<WmsAisle> rows, List<WmsDevice> stackers, Dictionary<long, WmsDevice> stackerById)
    {
        var ownStacker = new Dictionary<long, WmsDevice>();
        foreach (var aisle in rows)
        {
            WmsDevice? device = null;
            if (aisle.StackerDeviceId is > 0 && stackerById.TryGetValue(aisle.StackerDeviceId.Value, out var byId)) device = byId;
            else device = stackers.FirstOrDefault(d => d.Id == aisle.StackerDeviceId);

            if (device != null) ownStacker[aisle.Id] = device;
        }
        return ownStacker;
    }

    /// <summary>③ 关联排号：把自身堆垛机共享给 RelatedRowNo 指定的对面巷道，已占用则保留</summary>
    private static void ApplyRelatedRows(
        List<WmsAisle> rows, Dictionary<int, WmsAisle> aisleByRow,
        Dictionary<long, WmsDevice> ownStacker, Dictionary<long, WmsDevice> stackerByAisle)
    {
        foreach (var aisle in rows)
        {
            if (aisle.RelatedRowNo is not > 0) continue;
            if (!ownStacker.TryGetValue(aisle.Id, out var stacker)) continue;
            if (!aisleByRow.TryGetValue(aisle.RelatedRowNo.Value, out var related)) continue;
            if (!stackerByAisle.ContainsKey(related.Id)) stackerByAisle[related.Id] = stacker;
        }
    }

    /// <summary>
    /// ④ 自动配对：没有显式关联排号的堆垛机默认服务相邻排（RowNo+1，其次 RowNo-1），
    /// 相邻排已绑定或已被占用时跳过，避免一条巷道挂两台设备。
    /// </summary>
    private static void ApplyAutoPairing(
        List<WmsAisle> rows, Dictionary<long, WmsDevice> ownStacker, Dictionary<long, WmsDevice> stackerByAisle)
    {
        foreach (var aisle in rows.Where(a => a.RowNo is > 0).OrderBy(a => a.RowNo))
        {
            if (aisle.RelatedRowNo is > 0) continue; // 显式配置优先，不再自动加排
            if (!ownStacker.TryGetValue(aisle.Id, out var stacker)) continue;
            var neighbor = rows.FirstOrDefault(a => a.RowNo == aisle.RowNo + 1 && !stackerByAisle.ContainsKey(a.Id))
                        ?? rows.FirstOrDefault(a => a.RowNo == aisle.RowNo - 1 && !stackerByAisle.ContainsKey(a.Id));
            if (neighbor == null) continue;
            stackerByAisle[neighbor.Id] = stacker;
        }
    }

    /// <summary>⑤ 巷道投影：未绑定设备的巷道仍返回库位，前端只跳过堆垛机/轨道建模</summary>
    private static List<WmsBoard3DAisleVo> ProjectAisles(
        List<WmsAisle> rows, Dictionary<long, WmsDevice> stackerByAisle,
        Dictionary<long, WmsDevice> ownStacker, List<WmsLocation> locations, long aisleId)
    {
        return rows
            // aisleId 过滤用于单巷道调试；正常页面传 0 展示整仓
            .Where(a => aisleId == 0 || a.Id == aisleId)
            .Select(a =>
            {
                stackerByAisle.TryGetValue(a.Id, out var stacker);
                var mine = locations.Where(l => l.AisleId == a.Id && IsRenderable(l)).ToList();
                return new WmsBoard3DAisleVo
                {
                    Id = a.Id,
                    Code = a.Code,
                    Name = a.Name,
                    RowNo = a.RowNo,
                    ColNo = a.ColNo,
                    RelatedRowNo = a.RelatedRowNo,
                    StackerDeviceId = stacker?.Id,
                    StackerCode = stacker?.DeviceCode ?? "",
                    StackerName = stacker?.DeviceName ?? "",
                    IsRelatedRow = stacker != null && !ownStacker.ContainsKey(a.Id),
                    MaxCol = mine.Count == 0 ? 0 : mine.Max(l => l.ColNo ?? 0),
                    MaxLayer = mine.Count == 0 ? 0 : mine.Max(l => l.LayerNo ?? 0),
                    MaxDepth = mine.Count == 0 ? 1 : Math.Max(1, mine.Max(l => l.DepthNo ?? 1)),
                    CellCount = mine.Count,
                    HasDoubleDepth = mine.Any(l => l.DepthType == "1" || (l.DepthNo ?? 1) > 1),
                    // 米级尺寸：前端据此还原真实列间距与巷道净宽；未填则用默认比例
                    Length = a.Length,
                    Width = a.Width
                };
            })
            .OrderBy(a => a.RowNo ?? 0).ThenBy(a => a.ColNo ?? 0).ThenBy(a => a.Id)
            .ToList();
    }

    /// <summary>
    /// 只有配置了列/层坐标的库位才能落到 3D 货架；缺坐标的库位（历史/临时库位）跳过，
    /// 否则会被压到 X=0/Y=0 的零点上，看起来像多出一个幽灵货位。
    /// </summary>
    private static bool IsRenderable(WmsLocation l) => (l.ColNo ?? 0) > 0 && (l.LayerNo ?? 0) > 0;

    /// <summary>库位格子：查托盘与装载量分档，组装成 3D 可直接渲染的坐标行</summary>
    private async Task<List<WmsBoard3DCellVo>> BuildCellsAsync(List<WmsBoard3DAisleVo> aisles, List<WmsLocation> locations)
    {
        var aisleIds = aisles.Select(a => a.Id).ToList();
        // 3D 坐标口径：X=列(ColNo)，Y=层(LayerNo)，Z=排(巷道顺序)+前后位(DepthNo)
        // 排序按「巷道 → 列 → 层 → 深度」：巷道顺序取 BuildAisles 已排好的下标，
        // 保证库位下拉、3D 建塔、任务日志三处顺序一致。
        var aisleOrder = aisles.Select((a, index) => (a.Id, index)).ToDictionary(x => x.Id, x => x.index);
        var mine = locations
            .Where(l => aisleIds.Contains(l.AisleId) && IsRenderable(l))
            .OrderBy(l => aisleOrder.TryGetValue(l.AisleId, out var order) ? order : int.MaxValue)
            .ThenBy(l => l.ColNo ?? 0)
            .ThenBy(l => l.LayerNo ?? 0)
            .ThenBy(l => l.DepthNo ?? 0)
            .ToList();
        if (mine.Count == 0) return new();

        var locIds = mine.Select(l => l.Id).ToList();
        var containers = await _containerRep.AsQueryable()
            .Where(c => c.CurrentLocationId != null && locIds.Contains(c.CurrentLocationId.Value))
            .ToListAsync();
        var byLoc = containers
            .GroupBy(c => c.CurrentLocationId!.Value)
            .ToDictionary(g => g.Key, g => g.First());
        var levels = await LoadLoadLevelsAsync(containers.Select(c => c.Id).ToList());
        return mine.Select(l => BuildCell(l, byLoc, levels)).ToList();
    }

    /// <summary>托盘装载分档（0空/1少量/2半载/3满载），不下发精确数量</summary>
    private async Task<Dictionary<long, int>> LoadLoadLevelsAsync(List<long> containerIds)
    {
        // 与库位看板 items / 容器查询同口径：排除已清空行，避免「看板显示空托盘、3D 却画了货箱」
        var quantities = await LoadContainerQuantitiesAsync(containerIds);
        return quantities.ToDictionary(x => x.Key, x => ToLoadLevel(x.Value));
    }

    /// <summary>批量查未清空的装载数量汇总（库位格子与任务托盘共用同一口径）</summary>
    private async Task<Dictionary<long, decimal>> LoadContainerQuantitiesAsync(List<long> containerIds)
    {
        var result = new Dictionary<long, decimal>();
        if (containerIds.Count == 0) return result;
        var rows = await _contentRep.AsQueryable()
            .Where(cc => containerIds.Contains(cc.ContainerId) && cc.Quantity > 0
                         && cc.Status != WmsContainerContentStatusEnum.Cleared)
            .Select(cc => new { cc.ContainerId, cc.Quantity }).ToListAsync();
        foreach (var g in rows.GroupBy(r => r.ContainerId))
            result[g.Key] = g.Sum(r => r.Quantity);
        return result;
    }

    /// <summary>装载分档：0空/1少量/2半载/3满载（与 GetContainer / 库位看板同口径）</summary>
    private static int ToLoadLevel(decimal total) => total switch
    {
        <= 0 => 0,
        < 10 => 1,
        < 50 => 2,
        _ => 3
    };

    /// <summary>容器外观投影（仅用于 3D 还原外观，不涉及物料与数量）</summary>
    private static (int Type, decimal? Long, decimal? Wide, decimal? Height) ContainerAppearance(WmsContainer? con)
    {
        if (con == null) return (0, null, null, null);
        return ((int)con.ContainerType, con.ContainerLong, con.ContainerWide, con.ContainerHeight);
    }

    /// <summary>单个格子投影：DepthNo=2 为深位（远离巷道），托盘编码掩码</summary>
    private static WmsBoard3DCellVo BuildCell(WmsLocation l, Dictionary<long, WmsContainer> byLoc, Dictionary<long, int> levels)
    {
        // ① 取托盘与装载分档，没装货的托盘只画托盘不画货箱
        byLoc.TryGetValue(l.Id, out var container);
        var hasCargo = container != null && levels.ContainsKey(container.Id);
        var appearance = ContainerAppearance(container);

        // ② 组装 3D 可直接渲染的坐标行（调用方已过滤缺坐标库位，此处仅做零点兜底）
        return new WmsBoard3DCellVo
        {
            Id = l.Id,
            AisleId = l.AisleId,
            Code = l.Code,
            RowNo = l.RowNo ?? 0,
            ColNo = l.ColNo ?? 0,
            LayerNo = l.LayerNo ?? 0,
            DepthNo = l.DepthNo ?? 1,
            DepthType = l.DepthType ?? "2",
            LocationType = l.LocationType,
            Status = l.Status,
            HasPallet = container != null,
            HasCargo = hasCargo,
            PalletCode = container == null ? "" : Mask(container.Code),
            LoadLevel = container == null || !hasCargo ? 0 : levels.GetValueOrDefault(container.Id, 1),
            ContainerType = appearance.Type,
            ContainerLong = appearance.Long,
            ContainerWide = appearance.Wide,
            ContainerHeight = appearance.Height
        };
    }


    /// <summary>未终结设备任务：动画数据源；同时把任务角标回填到格子上</summary>
    private async Task<List<WmsBoard3DTaskVo>> BuildTasksAsync(long warehouseId, List<WmsBoard3DCellVo> cells)
    {
        // 直接在 SQL 里筛在途状态，避免先 Take(200) 再过滤导致较早的在途任务漏播
        var active = await _taskRep.AsQueryable()
            .Where(t => t.WarehouseId == warehouseId
                && (t.Status == WmsTaskStatusEnum.Undefined || t.Status == WmsTaskStatusEnum.Waiting
                    || t.Status == WmsTaskStatusEnum.Running || t.Status == WmsTaskStatusEnum.DeviceDone
                    || t.Status == WmsTaskStatusEnum.Failed || t.Status == WmsTaskStatusEnum.Retry))
            .OrderBy(t => t.Id, OrderByType.Desc)
            .ToListAsync();

        // 任务自带托盘装载分档：按明细里的容器编码反查容器 + 聚合装载量。
        // 只下发 0/1/2/3 分档与容器外观（建模字段），不下发托盘码/物料/数量，匿名快照脱敏口径不变。
        // 真实在途任务 / 演示任务 / 轮询自动播放统一按这份数据画货箱，不再依赖页面是哪个入口发起的入库。
        var pallets = await LoadTaskPalletsAsync(active.Select(t => t.Id).ToList());

        var byId = cells.ToDictionary(c => c.Id, c => c);
        var tasks = active.Select(t => BuildTask(t, byId, pallets.GetValueOrDefault(t.Id))).ToList();
        foreach (var cell in cells)
        {
            var task = tasks.FirstOrDefault(t => t.SourceLocationId == cell.Id || t.TargetLocationId == cell.Id);
            cell.HasTask = task != null;
            cell.TaskId = task?.Id;
        }
        return tasks;
    }

    /// <summary>
    /// 批量算「任务搬运的托盘是否带物料」：明细容器码 → 容器 → 装载明细数量汇总 → 0/1/2/3 分档。
    /// 分档口径与 GetContainer / LoadLoadLevelsAsync / 库位看板一致（Quantity>0 且未清空）。
    /// 查不到容器或没有装载行时按空托盘处理，堆垛机只画托盘。
    /// </summary>
    private async Task<Dictionary<long, TaskPalletInfo>> LoadTaskPalletsAsync(List<long> taskIds)
    {
        var result = new Dictionary<long, TaskPalletInfo>();
        if (taskIds.Count == 0) return result;

        // ① 明细容器码：一个任务多行时取首个非空值（出入库/移库任务只搬一个托盘）
        var codeByTask = await LoadTaskContainerCodesAsync(taskIds);
        if (codeByTask.Count == 0) return result;

        // ② 批量预取容器与装载量，避免逐任务查库
        var (byCode, qtyByContainer) = await LoadTaskContainersAsync(codeByTask.Values.Distinct().ToList());

        // ③ 逐任务组装托盘信息，查不到容器直接跳过（堆垛机只画托盘）
        foreach (var (taskId, code) in codeByTask)
        {
            if (!byCode.TryGetValue(code, out var con)) continue;
            result[taskId] = BuildTaskPalletInfo(con, qtyByContainer.GetValueOrDefault(con.Id));
        }
        return result;
    }

    /// <summary>① 明细容器码：按任务取首个非空编码</summary>
    private async Task<Dictionary<long, string>> LoadTaskContainerCodesAsync(List<long> taskIds)
    {
        var details = await _detailRep.AsQueryable()
            .Where(d => taskIds.Contains(d.TaskId) && d.ContainerCode != "")
            .Select(d => new { d.TaskId, d.ContainerCode })
            .ToListAsync();

        var codeByTask = new Dictionary<long, string>();
        foreach (var d in details)
        {
            if (string.IsNullOrWhiteSpace(d.ContainerCode)) continue;
            if (!codeByTask.ContainsKey(d.TaskId)) codeByTask[d.TaskId] = d.ContainerCode.Trim();
        }
        return codeByTask;
    }

    /// <summary>② 容器档案与装载数量批量预取（编码去重，装载口径与库位格子一致）</summary>
    private async Task<(Dictionary<string, WmsContainer> ByCode, Dictionary<long, decimal> QtyByContainer)>
        LoadTaskContainersAsync(List<string> codes)
    {
        var containers = await _containerRep.AsQueryable()
            .Where(c => codes.Contains(c.Code))
            .ToListAsync();
        var byCode = new Dictionary<string, WmsContainer>();
        foreach (var c in containers)
            if (!byCode.ContainsKey(c.Code)) byCode[c.Code] = c;

        var qtyByContainer = await LoadContainerQuantitiesAsync(containers.Select(c => c.Id).Distinct().ToList());
        return (byCode, qtyByContainer);
    }

    /// <summary>③ 单个任务托盘投影：分档 + 容器外观，不下发物料与精确数量</summary>
    private static TaskPalletInfo BuildTaskPalletInfo(WmsContainer con, decimal total)
    {
        var level = ToLoadLevel(total);
        var appearance = ContainerAppearance(con);
        return new TaskPalletInfo
        {
            LoadLevel = level,
            HasCargo = level > 0,
            ContainerType = appearance.Type,
            ContainerLong = appearance.Long,
            ContainerWide = appearance.Wide,
            ContainerHeight = appearance.Height
        };
    }

    /// <summary>单个任务投影：入库看目标位、出库/移库看源位，零点侧保持 null</summary>
    private static WmsBoard3DTaskVo BuildTask(WmsTask t, Dictionary<long, WmsBoard3DCellVo> byId, TaskPalletInfo pallet)
    {
        var src = t.SourceLocationId.HasValue && byId.TryGetValue(t.SourceLocationId.Value, out var s) ? s : null;
        var tgt = t.TargetLocationId.HasValue && byId.TryGetValue(t.TargetLocationId.Value, out var g) ? g : null;
        var cell = t.OptType == WmsTaskOptTypeEnum.Inbound ? (tgt ?? src) : (src ?? tgt);
        return new WmsBoard3DTaskVo
        {
            Id = t.Id,
            TaskNo = Mask(t.TaskNo),
            OptType = t.OptType.HasValue ? (int)t.OptType.Value : 0,
            Status = (int)t.Status,
            StatusText = StatusText(t.Status),
            AisleId = cell?.AisleId ?? 0,
            SourceLocationId = t.SourceLocationId,
            TargetLocationId = t.TargetLocationId,
            DepthNo = t.DepthNo ?? cell?.DepthNo ?? 1,
            IsZeroPoint = !t.SourceLocationId.HasValue || !t.TargetLocationId.HasValue,
            SourceRowNo = t.SourceRowNo,
            SourceColNo = t.SourceColNo,
            SourceLayerNo = t.SourceLayerNo,
            TargetRowNo = t.TargetRowNo,
            TargetColNo = t.TargetColNo,
            TargetLayerNo = t.TargetLayerNo,
            LoadLevel = pallet?.LoadLevel ?? 0,
            HasCargo = pallet?.HasCargo ?? false,
            ContainerType = pallet?.ContainerType ?? 0,
            ContainerLong = pallet?.ContainerLong,
            ContainerWide = pallet?.ContainerWide,
            ContainerHeight = pallet?.ContainerHeight
        };
    }

    /// <summary>状态文案（不依赖字典反射，匿名接口可用）</summary>
    private static string StatusText(WmsTaskStatusEnum status) => status switch
    {
        WmsTaskStatusEnum.Undefined => "待定",
        WmsTaskStatusEnum.Waiting => "待处理",
        WmsTaskStatusEnum.Running => "执行中",
        WmsTaskStatusEnum.DeviceDone => "设备操作已完成",
        WmsTaskStatusEnum.Failed => "操作失败待处理",
        WmsTaskStatusEnum.Retry => "重新执行",
        _ => "已完成"
    };

    /// <summary>通用掩码：只留首尾各 2 位，短串全掩</summary>
    private static string Mask(string? text)
    {
        var value = text ?? "";
        return value.Length <= 4 ? "****" : value[..2] + "****" + value[^2..];
    }
}
