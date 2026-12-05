namespace Wms.Application;

/// <summary>
/// 浏览 OPC UA 地址空间入参（复杂 DTO 走 JSON 体）
/// </summary>
public class OpcUaBrowseInput
{
    /// <summary>目标设备连接Id（OpcUa.json → Connections；留空=默认，配置仅一条连接时自动兜底）</summary>
    public string ConnectionId { get; set; } = "";

    /// <summary>起始节点 Id（如 i=85 对象根、ns=2;s=Device1）；留空默认浏览 Objects 根（i=85）</summary>
    public string NodeId { get; set; } = "";
}

/// <summary>
/// 读取 OPC UA 节点值入参
/// </summary>
public class OpcUaReadInput
{
    /// <summary>目标设备连接Id（留空=默认）</summary>
    public string ConnectionId { get; set; } = "";

    /// <summary>要读取的节点 Id 列表（Value 属性），单次最多 200 个</summary>
    public List<string> NodeIds { get; set; } = new();
}

/// <summary>
/// 写入 OPC UA 节点值入参
/// </summary>
public class OpcUaWriteInput
{
    /// <summary>目标设备连接Id（留空=默认）</summary>
    public string ConnectionId { get; set; } = "";

    /// <summary>目标节点 Id（写其 Value 属性）</summary>
    public string NodeId { get; set; } = "";

    /// <summary>要写入的值（按 字符串→布尔→整数→浮点 顺序尝试解析类型，解析不了则按字符串写）</summary>
    public string Value { get; set; } = "";
}
