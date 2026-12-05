using System.Text.Json;

namespace Wms.Application;

/// <summary>
/// WMS 编码规则服务（通用编码生成：按业务对象 bizCode 配置规则，生成如 RK-20261023-0001 的编码）
///
/// 【通用入口 · 其他服务注入即可用】
///   生成：await _encodingRuleService.GenerateAsync("INBOUND_ORDER")  —— 消耗流水取号（并发安全）
///   预览：await _encodingRuleService.PreviewAsync("INBOUND_ORDER")   —— 只算不取号（页面预览用）
///   对外 HTTP：GET /api/wmsEncodingRule/preview?bizCode=xxx（预览）、POST /api/wmsEncodingRule/generate?bizCode=xxx（生成）
///
/// 【编码怎么组成】segment_config（json 非空）存分段数组，逐段渲染再用 section_symbol 拼接：
///   [{"type":"FIXED","value":"RK"},{"type":"DATE","format":"yyyyMMdd"},{"type":"SEQ"}]  →  RK-20261023-0001
///   段类型：FIXED 固定文本 / DATE 日期（format 为 .NET 日期格式串）/ SEQ 流水（位数取 seq_length，左补 0）
///
/// 【并发取号原理】CAS（条件 UPDATE）+ 指数退避重试：
///   WHERE seq_current_value = 本次读到的旧值；受影响 0 行表示被抢先 → 等待带抖动的退避时间后重读最新行再算，
///   最多重试 3 次，全部失败抛业务异常。每次重读都会按最新行重新判断重置周期，天然正确。
///
/// 【手工软删三件套】同 WmsStrategyService：表有 is_delete 无 delete_time，实体自行映射，
///   查询排除 + Delete 置软删 + Add 清理占用 uk_object_active(biz_code, is_delete) 的死行。
/// 【编辑保护】流水进度（已生成到第几号）以库内为准锁死，防止客户端默认值覆盖重置发号。
/// （原 version 乐观锁已按需求移除：列删、字段删、Update 不再做版本条件更新）
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsEncodingRuleService : WmsHardCrudService<WmsEncodingRule, WmsEncodingRulePageInput, WmsEncodingRuleVo>
{
    /// <summary>分段配置示例（新增/编辑弹窗 placeholder 与此保持一致）</summary>
    public const string SegmentConfigSample = """[{"type":"FIXED","value":"RK"},{"type":"DATE","format":"yyyyMMdd"},{"type":"SEQ"}]""";

    /// <summary>分段数量下限（分段配置约束：最少 2 段，前端增删按钮与提交校验同口径）</summary>
    public const int SegmentMinCount = 2;

    /// <summary>分段数量上限（分段配置约束：最多 3 段，前端增删按钮与提交校验同口径）</summary>
    public const int SegmentMaxCount = 3;

    public WmsEncodingRuleService(SqlSugarRepository<WmsEncodingRule> rep) : base(rep) { }

    /// <summary>查询条件：排除软删 + 场景 / 状态 / 关键字（业务标识/规则名）</summary>
    protected override ISugarQueryable<WmsEncodingRule> ApplyFilter(ISugarQueryable<WmsEncodingRule> query, WmsEncodingRulePageInput input)
    {
        return query
            .Where(u => !u.IsDelete)
            .WhereIF(input.SceneType != null, u => u.SceneType == input.SceneType)
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.BizCode.Contains(input.Keyword) || u.RuleName.Contains(input.Keyword));
    }

    /// <summary>详情：排除软删行（编辑弹窗按 id 回显时不应拿到已删除规则）</summary>
    [DisplayName("详情")]
    public override async Task<WmsEncodingRuleVo> GetDetail([FromQuery] long id)
    {
        var entity = await Rep.GetByIdAsync(id);
        return entity == null || entity.IsDelete ? null : entity.Adapt<WmsEncodingRuleVo>();
    }

    /// <summary>列表：排除软删行</summary>
    [DisplayName("列表")]
    public override async Task<List<WmsEncodingRuleVo>> GetList()
    {
        return (await Rep.GetListAsync(u => !u.IsDelete)).Select(u => u.Adapt<WmsEncodingRuleVo>()).ToList();
    }

    /// <summary>新增：清死行 → 活行唯一校验 → 流水参数校验 → 分段配置合法性校验</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增")]
    public override async Task<long> Add(WmsEncodingRule entity)
    {
        // uk_object_active(biz_code, is_delete) 每个业务对象最多留一条死行，重建前先清理
        await Rep.AsDeleteable().Where(u => u.IsDelete && u.BizCode == entity.BizCode).ExecuteCommandAsync();

        if (await Rep.IsAnyAsync(u => !u.IsDelete && u.BizCode == entity.BizCode))
            throw Oops.Oh("该业务对象已存在编码规则");

        ValidateSeqSetting(entity);
        ValidateSegmentConfig(entity.SegmentConfig);
        return await base.Add(entity);
    }

    /// <summary>编辑：活行唯一校验 + 配置校验。
    /// 流水进度（已生成到第几号）以库内为准锁死：编辑只是调配置，不能把取号进度重置——
    /// 曾经编辑一次规则，SeqCurrentValue 就被客户端默认值覆盖成 0，流水从初始值重新发号导致重号。</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑")]
    public override async Task<bool> Update(WmsEncodingRule entity)
    {
        if (await Rep.IsAnyAsync(u => u.Id != entity.Id && !u.IsDelete && u.BizCode == entity.BizCode))
            throw Oops.Oh("该业务对象已存在编码规则");

        ValidateSeqSetting(entity);
        ValidateSegmentConfig(entity.SegmentConfig);

        var old = await Rep.GetByIdAsync(entity.Id) ?? throw Oops.Oh("编码规则不存在");

        // 流水进度以库内为准（客户端不传/传 0 一律忽略）
        entity.SeqCurrentValue = old.SeqCurrentValue;
        entity.SeqLastResetTime = old.SeqLastResetTime;

        // IgnoreColumns(true) = 忽略空值列（只更新传了值的字段），与基类 Update 同口径
        var rows = await Rep.AsUpdateable(entity)
            .IgnoreColumns(true)
            .Where(u => u.Id == entity.Id)
            .ExecuteCommandAsync();
        if (rows == 0) throw Oops.Oh("编码规则不存在或已被删除，请刷新后重试");
        return true;
    }

    /// <summary>删除：置软删（表达式更新不触发框架 AOP，显式带上 UpdateTime）</summary>
    [ApiDescriptionSettings(Name = "Delete"), HttpPost]
    [DisplayName("删除")]
    public override async Task<bool> Delete([FromQuery] long id)
    {
        return await Rep.AsUpdateable()
            .SetColumns(u => new WmsEncodingRule { IsDelete = true, UpdateTime = DateTime.Now })
            .Where(u => u.Id == id)
            .ExecuteCommandAsync() > 0;
    }

    // ============================================================================
    // 通用编码生成
    // ============================================================================

    /// <summary>
    /// 【通用方法】按业务对象标识生成一个编码并消耗流水（其他服务注入本服务调用）
    /// 并发安全：CAS 条件 UPDATE 取号，失败后带随机退避重试（最多 3 次），避免密集重试反复撞车。
    /// </summary>
    /// <param name="bizCode">业务对象标识，如 INBOUND_ORDER</param>
    /// <param name="now">生成时刻（默认当前时间；仅供测试/回溯指定）</param>
    /// <returns>生成的编码，如 RK-20261023-0001</returns>
    public async Task<string> GenerateAsync(string bizCode, DateTime? now = null)
    {
        const int maxAttempts = 3;
        for (var i = 0; i < maxAttempts; i++)
        {
            var rule = await GetEnabledRuleAsync(bizCode);
            var nowTime = now ?? DateTime.Now;
            var (next, needReset) = ComputeNext(rule, nowTime);
            var lastReset = needReset || rule.SeqLastResetTime == null ? nowTime : rule.SeqLastResetTime;
            var code = Render(rule, next, nowTime);

            var affected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsEncodingRule
                {
                    SeqCurrentValue = next,
                    SeqLastResetTime = lastReset,
                    UpdateTime = DateTime.Now,
                })
                .Where(u => u.Id == rule.Id && u.SeqCurrentValue == rule.SeqCurrentValue)
                .ExecuteCommandAsync();
            if (affected > 0) return code;

            if (i < maxAttempts - 1)
            {
                var backoff = (200 << i) + Random.Shared.Next(0, 100);
                await Task.Delay(backoff);
            }
        }
        throw Oops.Oh("编码规则取号冲突，请重试");
    }

    /// <summary>
    /// 【查重取号】生成编码后由调用方查重，命中已存在编码时强制推进流水再取下一个：
    /// ① 常规取号 → ② 查重通过直接返回 → ③ 重号则把流水推进一格后重试，避免业务事务回滚导致旧号回退后反复重号。
    /// 仅用于有业务唯一索引的单号（KZ/RK/CK/RW/拣货单等），普通编号仍走 GenerateAsync；
    /// 调用方查重须 ClearFilter，软删行同样占用唯一索引。
    /// </summary>
    internal async Task<string> GenerateUniqueAsync(string bizCode, Func<string, Task<bool>> existsAsync)
    {
        // 流水按日重置或业务数据被物理清理后，已有单号可能远领先于流水；
        // 5 次跳号不足以跨过历史占用，这里留足重试次数直到找到未占用号。
        const int maxAttempts = 64;
        for (var i = 0; i < maxAttempts; i++)
        {
            // ① 按编码规则取下一个号
            var code = await GenerateAsync(bizCode);

            // ② 调用方按业务表查重（含软删行），未占用直接返回
            if (existsAsync == null || !await existsAsync(code)) return code;

            // ③ 已占用：流水可能被业务事务回滚，强制推进后再取，避免同一号反复生成
            await AdvanceAsync(bizCode);
        }
        throw Oops.Oh("编码规则取号冲突，请重试");
    }

    /// <summary>强制把流水推进一格：仅用于查重命中后的跳号，CAS 保证并发下只推进一次</summary>
    private async Task AdvanceAsync(string bizCode)
    {
        var rule = await GetEnabledRuleAsync(bizCode);
        var now = DateTime.Now;
        var (next, needReset) = ComputeNext(rule, now);
        var lastReset = needReset || rule.SeqLastResetTime == null ? now : rule.SeqLastResetTime;
        await Rep.AsUpdateable()
            .SetColumns(u => new WmsEncodingRule
            {
                SeqCurrentValue = next,
                SeqLastResetTime = lastReset,
                UpdateTime = now
            })
            .Where(u => u.Id == rule.Id && u.SeqCurrentValue == rule.SeqCurrentValue)
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 【通用方法】预览下一个编码（不消耗流水，仅按当前配置推算）
    /// </summary>
    public async Task<string> PreviewAsync(string bizCode, DateTime? now = null)
    {
        var rule = await GetEnabledRuleAsync(bizCode);
        var nowTime = now ?? DateTime.Now;
        var (next, _) = ComputeNext(rule, nowTime);
        return Render(rule, next, nowTime);
    }

    /// <summary>
    /// 【通用方法】按业务对象标识批量生成连续编码（一次 CAS 取号，供 SN 这种「一件一号」场景使用）。
    /// 为什么需要：序列号收货时可能一次几百件，逐个调用 GenerateAsync 会做几百次读+CAS 更新；
    /// 这里按 seq_step 一次性算出一段号，只更新一次流水进度。
    /// 批次按起始周期取号：若这一批正好跨过重置点（如零点），流水仍在同一周期内递增，
    /// 下一批取号时再按新周期归零（编号里含日期段，不会重号）。
    /// </summary>
    /// <param name="bizCode">业务对象标识，如 SN_NO</param>
    /// <param name="count">生成数量（小于等于 0 返回空集合）</param>
    /// <param name="now">生成时刻（默认当前时间；仅供测试/回溯指定）</param>
    public async Task<List<string>> GenerateManyAsync(string bizCode, int count, DateTime? now = null)
    {
        if (count <= 0) return new List<string>();

        const int maxAttempts = 3;
        for (var i = 0; i < maxAttempts; i++)
        {
            var rule = await GetEnabledRuleAsync(bizCode);
            var nowTime = now ?? DateTime.Now;
            var (first, needReset) = ComputeNext(rule, nowTime);
            var last = first + rule.SeqStep * (count - 1);
            var lastReset = needReset || rule.SeqLastResetTime == null ? nowTime : rule.SeqLastResetTime;

            var codes = new List<string>(count);
            for (var n = 0; n < count; n++)
                codes.Add(Render(rule, first + rule.SeqStep * n, nowTime));

            var affected = await Rep.AsUpdateable()
                .SetColumns(u => new WmsEncodingRule
                {
                    SeqCurrentValue = last,
                    SeqLastResetTime = lastReset,
                    UpdateTime = DateTime.Now,
                })
                .Where(u => u.Id == rule.Id && u.SeqCurrentValue == rule.SeqCurrentValue)
                .ExecuteCommandAsync();
            if (affected > 0) return codes;

            if (i < maxAttempts - 1)
            {
                var backoff = (200 << i) + Random.Shared.Next(0, 100);
                await Task.Delay(backoff);
            }
        }
        throw Oops.Oh("编码规则取号冲突，请重试");
    }

    /// <summary>
    /// 【批量查重取号】批量生成后由调用方查重，任一重号则强制推进流水再取下一批：
    /// ① 批量取号 → ② 全批查重通过直接返回 → ③ 撞号推进一格后重试，避免事务回滚导致旧号回退后批量重号。
    /// </summary>
    internal async Task<List<string>> GenerateManyUniqueAsync(string bizCode, int count,
        Func<string, Task<bool>> existsAsync)
    {
        if (count <= 0) return new List<string>();

        // 同 GenerateUniqueAsync：流水落后于已占用号段时需要足够次数逐段跳过
        const int maxAttempts = 64;
        for (var i = 0; i < maxAttempts; i++)
        {
            // ① 一次取连续号段
            var codes = await GenerateManyAsync(bizCode, count);

            // ② 全批查重（业务表唯一索引可能残留已落库单号）
            var conflict = false;
            if (existsAsync != null)
                foreach (var code in codes)
                    if (await existsAsync(code)) { conflict = true; break; }
            if (!conflict) return codes;

            // ③ 有重号：流水推进后重新取整段
            await AdvanceAsync(bizCode);
        }
        throw Oops.Oh("编码规则取号冲突，请重试");
    }

    /// <summary>预览下一个编码（不消耗流水）：GET /api/wmsEncodingRule/preview?bizCode=xxx</summary>
    [DisplayName("预览编码")]
    public async Task<string> GetPreview([FromQuery] string bizCode) => await PreviewAsync(bizCode);

    /// <summary>生成编码（消耗流水，页面「生成测试」按钮）：POST /api/wmsEncodingRule/generate?bizCode=xxx</summary>
    [ApiDescriptionSettings(Name = "Generate"), HttpPost]
    [DisplayName("生成编码")]
    public async Task<string> Generate([FromQuery] string bizCode) => await GenerateAsync(bizCode);

    // ============================================================================
    // 私有辅助
    // ============================================================================

    /// <summary>取「启用且未删除」的规则，不存在直接抛业务异常</summary>
    private async Task<WmsEncodingRule> GetEnabledRuleAsync(string bizCode)
    {
        var rule = await Rep.GetFirstAsync(u => u.BizCode == bizCode
            && u.Status == WmsEncodingRuleStatusEnum.Enable
            && !u.IsDelete);
        return rule ?? throw Oops.Oh($"业务对象【{bizCode}】未配置启用的编码规则");
    }

    /// <summary>
    /// 计算下一个流水值与是否需要重置：
    ///   上次重置时间早于当前周期起点（按日/月/年）→ 归到初始值重新计数；
    ///   current 为 0（从未生成过）→ 从初始值开始；否则在当前值上加步长。
    /// </summary>
    private static (long Next, bool NeedReset) ComputeNext(WmsEncodingRule rule, DateTime now)
    {
        var needReset = rule.SeqResetType != WmsEncodingResetEnum.Never
            && rule.SeqLastResetTime != null
            && rule.SeqLastResetTime.Value < GetPeriodStart(now, rule.SeqResetType);
        var current = needReset ? 0 : rule.SeqCurrentValue;
        var next = current <= 0 ? rule.SeqInitValue : current + rule.SeqStep;
        return (next, needReset);
    }

    /// <summary>当前时刻所处重置周期的起点（Never 返回极小值，永不需要重置）</summary>
    private static DateTime GetPeriodStart(DateTime now, WmsEncodingResetEnum resetType) => resetType switch
    {
        WmsEncodingResetEnum.Daily => now.Date,
        WmsEncodingResetEnum.Monthly => new DateTime(now.Year, now.Month, 1),
        WmsEncodingResetEnum.Yearly => new DateTime(now.Year, 1, 1),
        _ => DateTime.MinValue,
    };

    /// <summary>按分段配置渲染编码：逐段计算再用 section_symbol 拼接</summary>
    private static string Render(WmsEncodingRule rule, long seqValue, DateTime now)
    {
        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(rule.SegmentConfig);
        }
        catch
        {
            throw Oops.Oh("分段配置不是合法 JSON，请检查 segment_config");
        }

        using (doc)
        {
            if (doc.RootElement.ValueKind != JsonValueKind.Array)
                throw Oops.Oh("分段配置必须是 JSON 数组");

            var parts = new List<string>();
            foreach (var seg in doc.RootElement.EnumerateArray())
            {
                if (!seg.TryGetProperty("type", out var typeEl))
                    throw Oops.Oh("分段配置中存在缺少 type 的分段");

                switch (typeEl.GetString()?.ToUpperInvariant())
                {
                    case "FIXED": // 固定文本段
                        parts.Add(seg.TryGetProperty("value", out var v) ? v.GetString() ?? "" : "");
                        break;

                    case "DATE": // 日期段（format 为 .NET 日期格式串，默认 yyyyMMdd）
                        var fmt = seg.TryGetProperty("format", out var f) ? f.GetString() : null;
                        parts.Add(now.ToString(string.IsNullOrWhiteSpace(fmt) ? "yyyyMMdd" : fmt));
                        break;

                    case "SEQ": // 流水段（位数取 seq_length，不足左补 0；超出位数按实际输出）
                        parts.Add(seqValue.ToString().PadLeft(rule.SeqLength, '0'));
                        break;

                    default:
                        throw Oops.Oh($"未知的分段类型：{typeEl.GetString()}");
                }
            }
            return string.Join(rule.SectionSymbol, parts);
        }
    }

    /// <summary>校验流水参数：初始值/步长/位数必须为正——初始值为 0 时每次取号都是 0（编号永远重复），
    /// 步长为 0 时所有编号相同，均属配置错误，保存前拦截。</summary>
    private static void ValidateSeqSetting(WmsEncodingRule entity)
    {
        if (entity.SeqInitValue <= 0) throw Oops.Oh("流水初始值必须大于 0");
        if (entity.SeqStep <= 0) throw Oops.Oh("流水步长必须大于 0");
        if (entity.SeqLength <= 0) throw Oops.Oh("流水位数必须大于 0");
    }

    /// <summary>校验分段配置：合法 JSON 数组 + 段数限制（最少 2 段、最多 3 段，保存前拦截，避免生成时才报错）。
    /// 段数上下限与前端 editEncodingRule 的增删按钮/提交校验同口径（SegmentMinCount/SegmentMaxCount）。</summary>
    private static void ValidateSegmentConfig(string segmentConfig)
    {
        int count;
        try
        {
            using var doc = JsonDocument.Parse(segmentConfig);
            // 根节点必须是数组；抛出带语义的异常，便于日志定位（由下方 catch 统一转中文提示）
            if (doc.RootElement.ValueKind != JsonValueKind.Array)
                throw new FormatException("分段配置根节点不是 JSON 数组");
            count = doc.RootElement.GetArrayLength();
        }
        catch
        {
            throw Oops.Oh($"分段配置必须是合法 JSON 数组，示例：{SegmentConfigSample}");
        }

        // 段数限制放在 JSON 解析之后单独抛，避免被上面的解析兜底吞掉中文提示
        if (count < SegmentMinCount) throw Oops.Oh($"分段配置最少 {SegmentMinCount} 项（当前 {count} 项），示例：{SegmentConfigSample}");
        if (count > SegmentMaxCount) throw Oops.Oh($"分段配置最多 {SegmentMaxCount} 项（当前 {count} 项），示例：{SegmentConfigSample}");
    }
}