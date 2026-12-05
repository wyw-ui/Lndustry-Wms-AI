namespace Wms.Application;

/// <summary>
/// WMS 通用策略服务（上架/拣货/复核/波次/分配策略的配置载体）
///
/// 【手工软删三件套 · 为什么不用 WmsCrudService】
///   wms_strategy 有 is_delete 但没有 delete_time：EntityBaseDel 会额外补出 delete_time 列（破坏库内契约），
///   故实体继承 EntityBase 并自行映射 IsDelete（不实现 IDeletedFilter——框架没有全局过滤，声明了也不生效）。
///   三件套 = 查询排除（ApplyFilter/GetDetail/GetList 过滤 IsDelete）+ Delete 置软删 + Add 清理占用唯一键的死行：
///   库内 uk_wh_code(warehouse_id, strategy_code) 不含 is_delete，同编码的软删行会挡住重建，
///   所以 Add 前先物理清理同 (仓库, 编码) 的死行，让「删除后重新创建同名策略」可用。
///
/// 【仓库快照】WarehouseCode/WarehouseName 由本服务在 Add/Update 时从仓库档案回填，前端不传；
///   仓库改名后历史策略保留原编码，展示以快照为准。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsStrategyService : WmsHardCrudService<WmsStrategy, WmsStrategyPageInput, WmsStrategyVo>
{
    private readonly SqlSugarRepository<WmsWarehouse> _whRep;

    public WmsStrategyService(SqlSugarRepository<WmsStrategy> rep, SqlSugarRepository<WmsWarehouse> whRep) : base(rep)
    {
        _whRep = whRep;
    }

    /// <summary>查询条件：排除软删 + 仓库 / 策略类型 / 状态 / 关键字（编码/名称）</summary>
    protected override ISugarQueryable<WmsStrategy> ApplyFilter(ISugarQueryable<WmsStrategy> query, WmsStrategyPageInput input)
    {
        return query
            .Where(u => !u.IsDelete)
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.StrategyType != null, u => u.StrategyType == input.StrategyType)
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.StrategyCode.Contains(input.Keyword) || u.StrategyName.Contains(input.Keyword));
    }

    /// <summary>详情：排除软删行（编辑弹窗按 id 回显时不应拿到已删除策略）</summary>
    [DisplayName("详情")]
    public override async Task<WmsStrategyVo> GetDetail([FromQuery] long id)
    {
        var entity = await Rep.GetByIdAsync(id);
        return entity == null || entity.IsDelete ? null : entity.Adapt<WmsStrategyVo>();
    }

    /// <summary>列表：排除软删行</summary>
    [DisplayName("列表")]
    public override async Task<List<WmsStrategyVo>> GetList()
    {
        return (await Rep.GetListAsync(u => !u.IsDelete)).Select(u => u.Adapt<WmsStrategyVo>()).ToList();
    }

    /// <summary>
    /// 【策略下拉】返回该仓库该类型下「启用且未删除」的策略（只读、轻量），供业务弹框「切换策略」使用。
    /// 按 Priority/SortOrder 升序，同编码时仓库策略覆盖全局模板。
    /// 说明：前端需要独立取选项，所以在这里开 HTTP 接口；服务内部算分配请直接注入 Dispatcher，
    ///      不要再绕一层 HTTP，避免「自己调自己」。
    /// </summary>
    /// <param name="warehouseId">仓库（策略按仓库隔离）</param>
    /// <param name="strategyType">策略类型：1出库 2入库</param>
    [ApiDescriptionSettings(Name = "Options"), HttpGet]
    [DisplayName("策略下拉选项")]
    public async Task<List<WmsStrategyOptionVo>> Options(
        [FromQuery] long warehouseId, [FromQuery] WmsStrategyTypeEnum strategyType)
    {
        var list = await Rep.AsQueryable()
            .Where(u => !u.IsDelete
                // 本仓库的策略 + 全局模板（warehouse_id=0），否则新仓库下拉是空的
                && (u.WarehouseId == warehouseId || u.WarehouseId == 0)
                && u.Status == WmsStrategyStatusEnum.Enable
                && u.StrategyType == strategyType)
            .OrderBy(u => u.Priority)
            .OrderBy(u => u.SortOrder)
            .ToListAsync();

        // 去重：同编码时仓库策略覆盖全局模板（与 Dispatcher 解析策略时「仓库优先」同口径）
        return list
            .GroupBy(s => s.StrategyCode)
            .Select(g => g.OrderByDescending(s => s.WarehouseId == warehouseId).ThenBy(s => s.Priority).First())
            .OrderBy(s => s.Priority)
            .ThenBy(s => s.SortOrder)
            .Select(s => new WmsStrategyOptionVo
            {
                Id = s.Id,
                StrategyCode = s.StrategyCode,
                StrategyName = s.StrategyName,
                AllocationRule = s.AllocationRule,
                Priority = s.Priority
            }).ToList();
    }

    /// <summary>
    /// 【规则下拉】按策略类型返回可选分配规则（入库 6 条 / 出库 6 条）。
    /// 前端「选择策略类型 → 只显示该类型规则」的数据源；与后端算法实现同源（WmsAllocationRule 清单），
    /// 不要在前端另写一份规则数组，否则新增规则时两端会不一致。
    /// </summary>
    /// <param name="strategyType">策略类型：1出库（整托优先/FIFO/FEFO/LIFO/波次/清空优先） 2入库（固定/空位/就近/合并/属性/托盘散堆）</param>
    [ApiDescriptionSettings(Name = "RuleOptions"), HttpGet]
    [DisplayName("分配规则下拉")]
    public List<WmsAllocationRuleOptionVo> RuleOptions([FromQuery] WmsStrategyTypeEnum strategyType)
        => WmsAllocationRule.RulesOf(strategyType).ToList();

    /// <summary>新增：清死行 → 活行唯一校验 → 规则归属校验 → 仓库快照回填</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增")]
    public override async Task<long> Add(WmsStrategy entity)
    {
        // 三件套之三：uk_wh_code 不含 is_delete，先物理清理同 (仓库, 编码) 的软删死行，否则重建被挡
        await Rep.AsDeleteable()
            .Where(u => u.IsDelete && u.WarehouseId == entity.WarehouseId && u.StrategyCode == entity.StrategyCode)
            .ExecuteCommandAsync();

        if (await Rep.IsAnyAsync(u => !u.IsDelete && u.WarehouseId == entity.WarehouseId && u.StrategyCode == entity.StrategyCode))
            throw Oops.Oh("同仓库下已存在相同策略编码");

        ValidateAllocationRule(entity);
        ValidateLocationTypeLimit(entity);
        await FillWarehouseSnapshotAsync(entity);
        return await base.Add(entity);
    }

    /// <summary>编辑：活行唯一校验（排除自己）+ 规则归属校验 + 仓库快照刷新</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑")]
    public override async Task<bool> Update(WmsStrategy entity)
    {
        if (await Rep.IsAnyAsync(u => u.Id != entity.Id && !u.IsDelete && u.WarehouseId == entity.WarehouseId && u.StrategyCode == entity.StrategyCode))
            throw Oops.Oh("同仓库下已存在相同策略编码");

        ValidateAllocationRule(entity);
        ValidateLocationTypeLimit(entity);
        await FillWarehouseSnapshotAsync(entity);
        return await base.Update(entity);
    }

    /// <summary>
    /// 规则归属校验（Add/Update 入口统一走这里）：allocation_rule 必须命中
    /// 「该 type 对应分发表」注册的规则键，不匹配时抛出带可用清单的中文错误。
    ///
    /// 【设计约定 · 把运行时静默回退提前为配置时报错】分发表（WmsAllocationStrategyRegistry）查不到规则时，
    /// 运行时会静默回落该类型默认规则（入库 EMPTY_LOCATION / 出库 PALLET_FIRST）——页面显示与实际执行不一致且极难排查；
    /// 现在保存时就按分发表实际内容拦截并列出可用规则，配置事故在录入页当场发现。
    ///
    /// 【白名单与文案同源】白名单取分发表两张表（InboundRules / OutboundRules，与运行时
    /// GetInbound/GetOutbound 取数口径一致）；错误文案按规则下拉顺序列出分发表实际注册的规则键
    /// （与库内 allocation_rule 存值一致，可直接对照排查）。新增规则 = 加注册项（分发表自动收录），
    /// 保存校验与错误提示无需另改。
    /// </summary>
    private static void ValidateAllocationRule(WmsStrategy entity)
    {
        if (entity.StrategyType is not (WmsStrategyTypeEnum.Outbound or WmsStrategyTypeEnum.Inbound))
            return; // 复核/波次/分配/兜底策略不参与本校验

        var allowed = entity.StrategyType == WmsStrategyTypeEnum.Outbound
            ? WmsAllocationStrategyRegistry.OutboundRules
            : WmsAllocationStrategyRegistry.InboundRules;

        if (!allowed.Any(r => string.Equals(r, entity.AllocationRule, StringComparison.OrdinalIgnoreCase)))
        {
            var typeName = entity.StrategyType == WmsStrategyTypeEnum.Outbound ? "出库" : "入库";
            var allowedText = string.Join("/", WmsAllocationRule.RulesOf(entity.StrategyType)
                .Select(r => r.Value)
                .Where(v => allowed.Contains(v, StringComparer.OrdinalIgnoreCase)));
            throw Oops.Oh($"分配规则「{entity.AllocationRule}」不属于{typeName}策略可用规则，可用：{allowedText}");
        }
    }

    /// <summary>
    /// 库位类型限制校验（入库策略才生效）：只允许 WmsStrategyLocationFilter.PutawayTypes 里的类型，
    /// 写错类型会让候选池恒为空、页面只显示「没有可用的上架库位」，所以在保存时当场拦截。
    /// 空白表示走默认三档（PALLET/BOX/FLOOR），不报错。
    /// </summary>
    private static void ValidateLocationTypeLimit(WmsStrategy entity)
    {
        if (entity.StrategyType != WmsStrategyTypeEnum.Inbound) return;
        var types = WmsStrategyLocationFilter.ResolveLocationTypes(entity.LocationTypeLimit);
        if (string.IsNullOrWhiteSpace(entity.LocationTypeLimit)) return;

        var allowed = WmsStrategyLocationFilter.PutawayTypes;
        var invalid = types.Where(t => !allowed.Contains(t, StringComparer.OrdinalIgnoreCase)).ToList();
        if (invalid.Count > 0)
            throw Oops.Oh($"库位类型限制「{string.Join("/", invalid)}」不存在，可用：{string.Join("/", allowed)}");
    }

    /// <summary>
    /// 删除：置软删（IsDelete=true）。
    /// 用表达式更新而非实体更新——表达式形式不会触发框架 AOP 回填更新时间，这里显式带上 UpdateTime。
    /// </summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除")]
    public override async Task<bool> Delete([FromQuery] long id)
    {
        return await Rep.AsUpdateable()
            .SetColumns(u => new WmsStrategy { IsDelete = true, UpdateTime = DateTime.Now })
            .Where(u => u.Id == id)
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>仓库快照回填（仓库已删/不存在时置空，避免留脏引用）</summary>
    private async Task FillWarehouseSnapshotAsync(WmsStrategy entity)
    {
        var wh = await _whRep.GetByIdAsync(entity.WarehouseId);
        entity.WarehouseCode = wh?.Code;
        entity.WarehouseName = wh?.Name;
    }
}
