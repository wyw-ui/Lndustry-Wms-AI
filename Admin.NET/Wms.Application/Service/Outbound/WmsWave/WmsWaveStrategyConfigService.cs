namespace Wms.Application;

/// <summary>
/// 出库波次策略配置服务（wms_wave_strategy_config，不写 wms_strategy）。
/// ① 查询：仓库/策略码/状态/关键字；② 新增编辑：规则码白名单 + 同仓库同码唯一；
/// ③ 删除：基类软删；④ 规则下拉与注册表同源。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsWaveStrategyConfigService : WmsCrudService<WmsWaveStrategyConfig, WmsWaveStrategyConfigPageInput, WmsWaveStrategyConfigVo>
{
    private readonly SysConfigService _sysConfigService;

    public WmsWaveStrategyConfigService(
        SqlSugarRepository<WmsWaveStrategyConfig> rep,
        SysConfigService sysConfigService) : base(rep)
    {
        _sysConfigService = sysConfigService;
    }

    /// <summary>
    /// 读取自动波次平台参数开关：① 自动处理总开关 → ② 自动下发开关。
    /// 供波次配置页面快捷开关展示，配置码与自动服务运行时完全一致。
    /// </summary>
    [ApiDescriptionSettings(Name = "AutoSwitch"), HttpGet]
    [DisplayName("查询自动波次开关")]
    public async Task<WmsWaveAutoSwitchVo> GetAutoSwitch()
    {
        var autoEnabled = await GetSwitchAsync(ConfigConst.WmsWaveAutoEnabled);
        var autoIssueEnabled = await GetSwitchAsync(ConfigConst.WmsWaveAutoIssueEnabled);
        return new WmsWaveAutoSwitchVo
        {
            AutoEnabled = autoEnabled,
            AutoIssueEnabled = autoIssueEnabled
        };
    }

    /// <summary>
    /// 设置自动波次平台参数开关：① 写总开关 → ② 写自动下发开关 → ③ 返回最新值。
    /// 【兼容】参数不存在时由 SysConfigService 补建，避免老环境没有新配置码导致开关不生效。
    /// </summary>
    [ApiDescriptionSettings(Name = "SetAutoSwitch"), HttpPost]
    [DisplayName("设置自动波次开关")]
    public async Task<WmsWaveAutoSwitchVo> SetAutoSwitch(WmsWaveAutoSwitchInput input)
    {
        if (input == null) throw Oops.Oh("自动波次开关参数不能为空");

        await _sysConfigService.SetConfigValueAsync(
            ConfigConst.WmsWaveAutoEnabled,
            ToConfigValue(input.AutoEnabled),
            "出库波次自动处理",
            "关闭=现有人工流程；开启=按策略自动成波",
            160);
        await _sysConfigService.SetConfigValueAsync(
            ConfigConst.WmsWaveAutoIssueEnabled,
            ToConfigValue(input.AutoIssueEnabled),
            "出库波次自动下发",
            "总开关开启后，波次达标是否自动创建出库设备任务",
            161);

        return await GetAutoSwitch();
    }

    /// <summary>查询条件：仓库 / 策略码 / 状态 / 关键字</summary>
    protected override ISugarQueryable<WmsWaveStrategyConfig> ApplyFilter(
        ISugarQueryable<WmsWaveStrategyConfig> query, WmsWaveStrategyConfigPageInput input)
    {
        return query
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.StrategyCode), u => u.StrategyCode == input.StrategyCode)
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.StrategyCode.Contains(input.Keyword) || u.StrategyName.Contains(input.Keyword));
    }

    /// <summary>规则下拉：返回独立波次策略注册表里的规则码</summary>
    [ApiDescriptionSettings(Name = "RuleOptions"), HttpGet]
    [DisplayName("波次规则下拉")]
    public List<WmsWaveRuleOptionVo> RuleOptions()
        => WmsWaveRule.Rules.Select(c => new WmsWaveRuleOptionVo { Code = c, Name = RuleName(c) }).ToList();

    /// <summary>新增：① 规则码校验 → ② 同仓库同码唯一 → ③ 落库</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增")]
    public override async Task<long> Add(WmsWaveStrategyConfig entity)
    {
        ValidateRule(entity.StrategyCode);
        ValidateRuleParams(entity.RuleParamsJson);
        await EnsureUniqueAsync(entity);
        return await base.Add(entity);
    }

    /// <summary>编辑：① 规则码/参数校验 → ② 排除自身唯一校验 → ③ 复用基类更新</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑")]
    public override async Task<bool> Update(WmsWaveStrategyConfig entity)
    {
        ValidateRule(entity.StrategyCode);
        ValidateRuleParams(entity.RuleParamsJson);
        await EnsureUniqueAsync(entity);
        return await base.Update(entity);
    }

    private static void ValidateRule(string code)
    {
        if (!WmsWaveRule.Rules.Contains(code))
            throw Oops.Oh("波次策略码不在独立规则清单内，可选：" + string.Join("、", WmsWaveRule.Rules));
    }

    /// <summary>规则参数校验：JSON格式 + 排除项Id + 订单结构模式，失败给明确业务提示。</summary>
    private static void ValidateRuleParams(string? json)
    {
        try
        {
            WmsWaveRuleParamsParser.ParseStrict(json);
        }
        catch (ArgumentException ex)
        {
            throw Oops.Oh(ex.Message);
        }
    }

    private async Task EnsureUniqueAsync(WmsWaveStrategyConfig entity)
    {
        if (await Rep.IsAnyAsync(u => !u.IsDelete && u.Id != entity.Id
                                      && u.WarehouseId == entity.WarehouseId && u.StrategyCode == entity.StrategyCode))
            throw Oops.Oh("同仓库下已存在相同波次策略码");
    }

    /// <summary>读取配置开关：空值或非法值均按关闭处理，与自动服务运行时口径一致。</summary>
    private async Task<bool> GetSwitchAsync(string code)
    {
        var value = await _sysConfigService.GetConfigValue<string>(code);
        return bool.TryParse(value, out var enabled) && enabled;
    }

    /// <summary>布尔值写库格式：统一小写 true/false，平台参数展示和布尔解析均兼容。</summary>
    private static string ToConfigValue(bool value) => value ? "true" : "false";

    /// <summary>规则下拉中文名：与 WmsWaveRule 白名单逐项对应，避免新策略显示成默认名。</summary>
    private static string RuleName(string code) => code switch
    {
        WmsWaveRule.Customer => "客户聚合",
        WmsWaveRule.OrderStructure => "订单结构分层",
        WmsWaveRule.SkuOverlap => "SKU重合聚合",
        _ => "先进先出"
    };
}
