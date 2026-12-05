namespace Wms.Application;

// ============================================================================
// WMS 基础资料「编码留空自动生成」通用助手
//
// 用途：仓库/库区/巷道/物料类型/物料/品牌/往来单位/设备等新增时，编码可留空，
//       由本助手按「名称」调用 EnglishCodeGenerator 生成「拼音/英文 + 随机码」并查重。
//
// 设计：① 已填编码原样保留（允许手工覆盖）；② 名称为空则拦截（无法生成）；
//       ③ 最多重试 3 次查重，仍冲突才提示手工填写，避免撞唯一索引。
// 各服务只在自己的 Add 里一行调用，查重委托由调用方按实体/字段传入，不耦合具体表。
// ============================================================================
public static class WmsAutoCodeHelper
{
    /// <summary>
    /// 确保编码有值：留空则按名称自动生成并查重。
    /// </summary>
    /// <param name="code">当前编码（留空时生成，已填则保留）</param>
    /// <param name="name">生成拼音用的名称（仓库名/物料名/设备名等）</param>
    /// <param name="exists">查重委托：传入候选编码，返回库中是否已存在</param>
    /// <returns>最终要写入的编码</returns>
    public static async Task<string> EnsureAsync(string? code, string? name, Func<string, Task<bool>> exists)
    {
        // ① 手工填了编码 → 保留，不覆盖
        if (!string.IsNullOrWhiteSpace(code)) return code!;

        // ② 自动生成依赖名称
        if (string.IsNullOrWhiteSpace(name)) throw Oops.Oh("名称不能为空，无法自动生成编码");

        // ③ 随机码极小概率撞车：重试 3 次 + 查库校验，仍冲突则提示手工填写
        for (var i = 0; i < 3; i++)
        {
            var candidate = EnglishCodeGenerator.Generate(name!);
            if (!await exists(candidate)) return candidate;
        }
        throw Oops.Oh("自动生成的编码重复，请手工填写编码");
    }
}
