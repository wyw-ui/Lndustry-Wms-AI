using ToolGood.Words;

public static  class EnglishCodeGenerator
{
    private static readonly Random _random = new Random();
    private const string Chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";

    /// <summary>
    /// 根据输入中文或英文，生成英文+随机编码
    /// </summary>
    /// <param name="input">中文或英文输入</param>
    /// <param name="codeLength">随机编码长度，默认6位</param>
    /// <returns>例如：zhangsan_A1B2C3</returns>
    /// <summary>
    /// 根据输入中文或英文，生成英文+随机编码
    /// </summary>
    /// <param name="input">中文或英文输入</param>
    /// <param name="codeLength">随机编码长度，默认6位</param>
    /// <param name="useChineseInitials">是否优先使用汉字首字母，默认 true</param>
    /// <returns>
    /// 张三 -> zs_A1B2C3
    /// zhangsan -> zhangsan_A1B2C3
    /// </returns>
    public static string Generate(string input, int codeLength = 6, bool useChineseInitials = true)
    {
        if (string.IsNullOrWhiteSpace(input))
            throw new ArgumentException("输入不能为空", nameof(input));

        // 1. 提取英文和数字
        string english = ExtractEnglish(input);

        // 2. 提取汉字首字母
        string chineseInitials = ExtractChineseInitials(input);

        // 3. 优先使用汉字首字母
        if (useChineseInitials && !string.IsNullOrWhiteSpace(chineseInitials))
        {
            // 如果希望中文首字母在前，可改成：
            // english = chineseInitials + english;
            english = english + chineseInitials;
        }
        else if (string.IsNullOrWhiteSpace(english))
        {
            // 4. 不使用首字母，且没有英文时，转全拼
            english = WordsHelper.GetPinyin(input);
        }

        // 5. 清理成适合做编码的英文
        english = NormalizeEnglish(english);

        // 6. 如果还是空，给默认值
        if (string.IsNullOrWhiteSpace(english))
        {
            english = "item";
        }

        // 7. 生成随机编码
        string randomCode = GenerateRandomCode(codeLength).ToLowerInvariant();

        // 8. 拼接
        return $"{english}_{randomCode}";
    }
    /// <summary>
    /// 提取输入中的英文和数字
    /// </summary>
    private static string ExtractEnglish(string input)
    {
        var matches = Regex.Matches(input, "[a-zA-Z0-9]+");
        var sb = new StringBuilder();

        foreach (Match match in matches)
        {
            sb.Append(match.Value);
        }

        return sb.ToString();
    }

    /// <summary>
    /// 规范化英文：转小写、去空格、只保留字母数字下划线
    /// </summary>
    private static string NormalizeEnglish(string input)
    {
        if (string.IsNullOrWhiteSpace(input))
            return string.Empty;

        input = input.ToLowerInvariant();

        // 只保留字母、数字
        input = Regex.Replace(input, "[^a-z0-9]", "");

        return input;
    }
    /// <summary>
    /// 提取输入中的汉字首字母
    /// 例如：张三 -> zs，李四abc -> ls
    /// </summary>
    private static string ExtractChineseInitials(string input)
    {
        if (string.IsNullOrWhiteSpace(input))
            return string.Empty;

        var sb = new StringBuilder();

        foreach (Match match in Regex.Matches(input, @"[\u4e00-\u9fa5]+"))
        {
            string initials = WordsHelper.GetFirstPinyin(match.Value);

            if (!string.IsNullOrWhiteSpace(initials))
            {
                sb.Append(initials);
            }
        }

        return NormalizeEnglish(sb.ToString());
    }
    /// <summary>
    /// 生成随机编码
    /// </summary>
    private static string GenerateRandomCode(int length)
    {
        if (length <= 0)
            throw new ArgumentOutOfRangeException(nameof(length));

        var sb = new StringBuilder(length);

        for (int i = 0; i < length; i++)
        {
            sb.Append(Chars[_random.Next(Chars.Length)]);
        }

        return sb.ToString();
    }
}