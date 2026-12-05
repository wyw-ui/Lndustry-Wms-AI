namespace Wms.Application;

/// <summary>
/// 地址空间浏览结果 VO（一层子节点）
/// </summary>
public class OpcUaNodeVo
{
    /// <summary>节点 Id（原样字符串，可作为下一层 Browse/Read 的入参）</summary>
    public string NodeId { get; set; } = "";

    /// <summary>浏览名（BrowseName，命名空间前缀形式 ns=0:Foo 略去 ns=0）</summary>
    public string BrowseName { get; set; } = "";

    /// <summary>显示名（DisplayName）</summary>
    public string DisplayName { get; set; } = "";

    /// <summary>节点类：Object / Variable / Method / ObjectType ...</summary>
    public string NodeClass { get; set; } = "";
}

/// <summary>
/// 节点读取结果 VO（顺序与入参 NodeIds 一一对应）
/// </summary>
public class OpcUaReadItemVo
{
    /// <summary>节点 Id（回显）</summary>
    public string NodeId { get; set; } = "";

    /// <summary>读到的值（统一格式化为字符串；数组以逗号拼接）</summary>
    public string Value { get; set; } = "";

    /// <summary>服务端状态码（Good / BadNodeIdUnknown / ...）</summary>
    public string StatusCode { get; set; } = "";

    /// <summary>状态码是否 Good</summary>
    public bool IsGood { get; set; }
}

/// <summary>
/// 节点写入结果 VO
/// </summary>
public class OpcUaWriteVo
{
    /// <summary>节点 Id（回显）</summary>
    public string NodeId { get; set; } = "";

    /// <summary>写入的原始字符串值（回显）</summary>
    public string Value { get; set; } = "";

    /// <summary>是否写入成功（服务端状态码 Good）</summary>
    public bool Success { get; set; }

    /// <summary>服务端返回的原始状态码（Good / BadTypeMismatch / BadNotWritable / BadNodeIdUnknown ...）</summary>
    public string StatusCode { get; set; } = "";

    /// <summary>失败原因提示（成功为空）。写失败最常见的原因是值类型与节点类型不符</summary>
    public string Message { get; set; } = "";
}

/// <summary>
/// 连接测试结果 VO
/// </summary>
public class OpcUaConnectionVo
{
    /// <summary>是否连接成功并建立了会话</summary>
    public bool Connected { get; set; }

    /// <summary>实际连接的端点地址</summary>
    public string EndpointUrl { get; set; } = "";

    /// <summary>会话名</summary>
    public string SessionName { get; set; } = "";

    /// <summary>本次连接耗时（毫秒）</summary>
    public long ElapsedMs { get; set; }

    /// <summary>失败时的错误信息（成功为空）</summary>
    public string Message { get; set; } = "";
}
