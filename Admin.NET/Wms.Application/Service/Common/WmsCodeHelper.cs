namespace Wms.Application;

/// <summary>
/// 单据号生成器
///
/// 规则：{前缀}{yyyyMMdd}{4位流水}，例如 RK202610200001
///
/// 并发说明：
///   取「当天最大单号 +1」在极高并发下可能撞号，但所有单号列都建了唯一索引，
///   真撞号时数据库会直接报错而不是产生重号脏数据（fail-fast）。
///   若后续单量上来，把本类实现换成「序号表 / Redis INCR」即可，调用方无感知。
/// </summary>
public static class WmsCodeHelper
{
    /// <summary>
    /// 为实体 T 生成下一个单号（T 必须有 OrderNo 字段）
    /// </summary>
    /// <param name="prefix">单号前缀，取 WmsConst.OrderNo 中的常量</param>
    /// <typeparam name="T">承载单号的实体，如 WmsInboundOrder</typeparam>
    public static Task<string> NextOrderNoAsync<T>(string prefix) where T : class, new()
        => NextNoAsync<T>(prefix, nameof(WmsInboundOrder.OrderNo));

    /// <summary>
    /// 为「单号列不叫 OrderNo」的实体生成下一个单号（如 wms_task 的 TaskNo）。
    /// 规则：{前缀}{yyyyMMdd}{4位流水}，唯一索引兜底防重号。
    ///
    /// 【流水取 MAX 的口径 · 必须 CAST 成数字】4 位流水到 9999 后会自然溢出成 5 位（如 10000），
    /// 若按字符串 MAX 字典序比较，"RK...10000" &lt; "RK...9999"，取到的永远是 9999，
    /// 生成器会从 10000 起无限重发重号。因此 MAX 的是 SUBSTRING 后 CAST 成 UNSIGNED 的流水值，
    /// 按数值取最大，序列才能自然突破 4 位继续递增。
    /// </summary>
    /// <param name="prefix">单号前缀，取 WmsConst.OrderNo 中的常量</param>
    /// <param name="noPropertyName">实体上承载单号的属性名，如 "TaskNo"</param>
    /// <typeparam name="T">承载单号的实体，如 WmsTask</typeparam>
    public static async Task<string> NextNoAsync<T>(string prefix, string noPropertyName) where T : class, new()
    {
        var rep = App.GetRequiredService<SqlSugarRepository<T>>();

        // 当天前缀，如 RW20261026
        var dayPrefix = prefix + DateTime.Now.ToString("yyyyMMdd");

        // 按实体映射取真实表名/列名（业务库开启 EnableUnderLine 驼峰转下划线，
        // 直接硬编码 SQL 会在下划线命名的库上报「列不存在」，所以统一按映射动态拼）
        var entityInfo = rep.Context.EntityMaintenance.GetEntityInfo<T>();
        var tableName = entityInfo.DbTableName;
        var noColumn = entityInfo.Columns.FirstOrDefault(c => c.PropertyName == noPropertyName)?.DbColumnName ?? noPropertyName;

        // 取当天最大流水号（数值口径，见方法注释；只允许前缀常量与日期参与拼接，无外部输入，无注入风险）
        var max = await rep.Context.Ado.GetScalarAsync(
            $"SELECT MAX(CAST(SUBSTRING(`{noColumn}`, {dayPrefix.Length + 1}) AS UNSIGNED)) FROM `{tableName}` WHERE `{noColumn}` LIKE '{dayPrefix}%'");

        var seq = 1L;
        if (max is not null and not DBNull && long.TryParse(max.ToString(), out var last) && last > 0)
            seq = last + 1;

        // D4 只保证「至少」4 位左补零，超过 4 位按实际位数输出（10000 就是 10000）
        return dayPrefix + seq.ToString("D4");
    }
}
