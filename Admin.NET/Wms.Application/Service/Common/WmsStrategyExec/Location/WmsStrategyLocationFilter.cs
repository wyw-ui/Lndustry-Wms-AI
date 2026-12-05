namespace Wms.Application;

/// <summary>
/// 【库位资格口径 · 查询阶段与手动选位共用】把「哪些库位可选」收敛到一处：
///   ① 库位类型范围：策略 LocationTypeLimit 显式配置优先，未配置取 PALLET/BOX/FLOOR —— 只用于自动推荐收窄候选池；
///   ② 库区黑名单：策略 ForbidZoneIds（JSON 数组）命中的库区不可用；
///   ③ 库位状态：必须 AVAILABLE（禁用/锁定不参与上架）；CACHE 缓存位永不作上架目标。
/// 自动推荐在 SQL / 内存阶段按 ①②③ 收窄候选池；手动选位用 <see cref="DescribeViolation"/> 校验 ②③ 这类硬性约束
/// （类型范围是策略偏好，手动允许补货等场景人工指定，不强制）。
/// </summary>
public static class WmsStrategyLocationFilter
{
    /// <summary>可上架库位类型全集（不含 CACHE 缓存位：立库出入口/周转位不作上架目标）</summary>
    public static readonly IReadOnlyList<string> PutawayTypes = new List<string>
    {
        WmsLocationType.Pallet, WmsLocationType.Box, WmsLocationType.Floor, WmsLocationType.Pick
    };

    /// <summary>默认候选库位类型：未配置 LocationTypeLimit 时的最小收窄（排除 PICK 拣选位与 CACHE 缓存位）</summary>
    private static readonly IReadOnlyList<string> DefaultTypes = new List<string>
    {
        WmsLocationType.Pallet, WmsLocationType.Box, WmsLocationType.Floor
    };

    /// <summary>
    /// ① 解析候选库位类型：策略显式配了 LocationTypeLimit 就用配置值（逗号分隔，兼容中英文逗号）；
    /// 未配置时默认取「可上架」的 PALLET / BOX / FLOOR。
    /// 【注意】库位类型是策略的排序权重（见 PalletStackInboundStrategy），不是规则层的硬过滤条件：
    /// 旧实现未配置时只取 PALLET，把仓库里大量 BOX/FLOOR 空位整体挡在候选池外，
    /// 导致「库位明明很多，预览却一个推荐都没有」。此处只做「不可上架类型」的最小收窄。
    /// </summary>
    public static List<string> ResolveLocationTypes(string? locationTypeLimit)
    {
        var types = (locationTypeLimit ?? "")
            .Split(new[] { ',', '，' }, StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
            .Select(t => t.ToUpperInvariant())
            .Distinct()
            .ToList();
        return types.Count > 0 ? types : DefaultTypes.ToList();
    }

    /// <summary>② 解析策略的库区 Id JSON 数组；空白/解析失败返回 null 表示不限制（配置写坏不阻断业务）</summary>
    public static HashSet<long>? ParseForbidZoneIds(string? json)
    {
        if (string.IsNullOrWhiteSpace(json)) return null;
        try
        {
            using var doc = System.Text.Json.JsonDocument.Parse(json);
            if (doc.RootElement.ValueKind != System.Text.Json.JsonValueKind.Array) return null;
            var set = new HashSet<long>();
            foreach (var el in doc.RootElement.EnumerateArray())
            {
                if (el.ValueKind == System.Text.Json.JsonValueKind.Number && el.TryGetInt64(out var num)) set.Add(num);
                else if (el.ValueKind == System.Text.Json.JsonValueKind.String
                         && long.TryParse(el.GetString(), out var strId)) set.Add(strId);
            }
            return set;
        }
        catch
        {
            return null; // 配置写坏不阻断业务：按不限制处理
        }
    }

    /// <summary>
    /// ③ 手动选位资格校验：返回 null 表示通过，否则返回可直接展示的中文原因。
    /// 只判定「绝不允许」的硬性约束（状态 / 缓存位 / 策略禁止库区）；承载是否放得下由调用方按 WmsLocationCapacity 判定。
    /// 策略的库位类型范围是推荐偏好，手动选位不强制（允许补货等场景人工指定）。
    /// </summary>
    /// <param name="location">操作员手动指定的目标库位</param>
    /// <param name="strategy">当前命中的上架策略（null = 走默认口径）</param>
    public static string? DescribeViolation(WmsLocation location, WmsStrategy? strategy)
    {
        if (location == null) return "库位不存在";

        // ③-1 运营状态：锁定/禁用不参与任何上架
        if (location.Status == WmsLocationStatus.Locked) return "已锁定，不参与上架";
        if (location.Status != WmsLocationStatus.Available) return "已禁用，不参与上架";

        // ③-2 缓存位永不作上架目标（与候选池 SQL 条件一致）
        if (location.LocationType == WmsLocationType.Cache) return "是缓存位，不作上架目标";

        // ③-3 库区黑名单
        var forbid = ParseForbidZoneIds(strategy?.ForbidZoneIds);
        if (forbid != null && location.ZoneId != null && forbid.Contains(location.ZoneId.Value))
            return "所在库区被策略禁用";

        return null;
    }
}
