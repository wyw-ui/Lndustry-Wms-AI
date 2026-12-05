namespace Wms.Application;

/// <summary>
/// OPC UA 节点链路测试入参（POST /api/opcUaTest/testNode，JSON 体）
/// </summary>
public class OpcUaTestInput
{
    /// <summary>目标设备连接Id（OpcUa.json → Connections；留空=默认，配置仅一条连接时自动兜底）</summary>
    public string ConnectionId { get; set; } = "";

    /// <summary>被测节点 Id（必填），如 i=85（对象根）、ns=2;s=Device1.Tag1</summary>
    public string NodeId { get; set; } = "";

    /// <summary>可选：传入则追加「写值」测试（写完自动回读校验）；留空只测 连接/浏览/读值</summary>
    public string? WriteValue { get; set; }
}
