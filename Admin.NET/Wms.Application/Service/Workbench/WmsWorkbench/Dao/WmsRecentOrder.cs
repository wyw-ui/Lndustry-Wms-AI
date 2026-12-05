namespace Wms.Application;

/// <summary>最近单据条目（前端卡片/列表通用）</summary>
public class WmsRecentOrder
{
    /// <summary>单号</summary>
    public string OrderNo { get; set; } = "";
    /// <summary>摘要（往来单位 / 操作说明）</summary>
    public string Title { get; set; } = "";
    /// <summary>状态值（前端用 g-sys-dict 按 code 转文本）</summary>
    public string Status { get; set; } = "";
    /// <summary>状态文本（后端已算好，前端可直接展示）</summary>
    public string StatusName { get; set; } = "";
    /// <summary>时间</summary>
    public DateTime Time { get; set; }
}
