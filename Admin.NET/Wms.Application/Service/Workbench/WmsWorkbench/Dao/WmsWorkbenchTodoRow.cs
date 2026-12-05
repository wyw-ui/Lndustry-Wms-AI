namespace Wms.Application;

/// <summary>工作台待办单据条目（四类待处理单据的统一展示结构）</summary>
public class WmsWorkbenchTodoRow
{
    /// <summary>单据类型：inboundReserve / outboundReserve / qcOrder / outboundOrder（前端据此跳转）</summary>
    public string Type { get; set; } = "";
    /// <summary>单号</summary>
    public string OrderNo { get; set; } = "";
    /// <summary>类型 / 摘要</summary>
    public string Title { get; set; } = "";
    /// <summary>状态文本（后端已算好，前端直接展示）</summary>
    public string StatusName { get; set; } = "";
    /// <summary>创建时间</summary>
    public DateTime Time { get; set; }
}
