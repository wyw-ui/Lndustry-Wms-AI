namespace Wms.Application;

/// <summary>
/// 单个测试步骤结果（连接 / 浏览 / 读值 / 写值 各一步）
/// </summary>
public class OpcUaTestStepVo
{
    /// <summary>步骤名</summary>
    public string Step { get; set; } = "";

    /// <summary>该步骤是否成功</summary>
    public bool Success { get; set; }

    /// <summary>该步骤耗时（毫秒）</summary>
    public long ElapsedMs { get; set; }

    /// <summary>结果摘要（成功）或中文错误说明（失败）</summary>
    public string Message { get; set; } = "";
}

/// <summary>
/// OPC UA 节点链路测试报告（一次调用给完整体检结论）
/// </summary>
public class OpcUaNodeTestVo
{
    /// <summary>实际使用的连接Id（回显）</summary>
    public string ConnectionId { get; set; } = "";

    /// <summary>被测节点 Id（回显）</summary>
    public string NodeId { get; set; } = "";

    /// <summary>整体是否通过（所有已执行步骤均成功）</summary>
    public bool Success { get; set; }

    /// <summary>总耗时（毫秒）</summary>
    public long TotalMs { get; set; }

    /// <summary>分步结果（按执行顺序）</summary>
    public List<OpcUaTestStepVo> Steps { get; set; } = new();

    /// <summary>浏览到的子节点（浏览步骤成功时填充，可直接作为下一层测试的 nodeId）</summary>
    public List<OpcUaNodeVo> Children { get; set; } = new();

    /// <summary>读值明细（读值/写后回读时填充：值、状态码）</summary>
    public OpcUaReadItemVo? Read { get; set; }
}
