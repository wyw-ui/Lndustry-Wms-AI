using System.Diagnostics;

namespace Wms.Application;

/// <summary>
/// OPC UA 节点链路测试服务（Service\Hardware —— 设备联调自测入口）
///
/// 【定位】现场联调时，只给一个 nodeId 就能验证既有 OPC UA 能力全链路是否通：
///   连接 → 浏览 → 读值 →（可选写值+回读校验），分步执行、逐步记录成败/耗时/结果，一次调用出一份体检报告。
///
/// 【零重复实现】本服务不直接触碰 OpcUaSessionManager 和 Opc.Ua 类型，
///   全部委托 OpcUaService 的既有方法（TestConnection / Browse / Read / Write）编排——
///   证书、端点发现、会话池、断线重连、值类型解析仍只有 OpcUaService/SessionManager 一处实现。
///
/// 【用法】POST /api/opcUaTest/testNode，JSON 体：
///   {"connectionId":"","nodeId":"i=85"}                     // 连接+浏览+读（connectionId 留空=默认连接）
///   {"connectionId":"stacker-1","nodeId":"ns=2;s=Tag1"}     // 指定连接测某变量节点
///   {"nodeId":"ns=2;s=Device1.SetSpeed","writeValue":"123"} // 追加写值测试（写后回读校验，勿对只读节点传）
/// 返回 Steps 分步结论、Children 子节点（可继续下钻）、Read 读值明细；整体结论取 Success。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class OpcUaTestService : IDynamicApiController, ITransient
{
    private readonly OpcUaService _opc;

    public OpcUaTestService(OpcUaService opc) => _opc = opc;

    /// <summary>
    /// 按节点Id测试 OPC UA 链路：连接 → 浏览 → 读值 →（可选写值回读）。
    /// 连接失败则后续步骤不再执行（链路已断，后续必失败）；浏览/读值互不阻塞，各步结果独立记录。
    /// 任何一步失败都不抛异常——以 200 返回完整报告（Success=false + 中文原因），方便前端直出。
    /// </summary>
    [ApiDescriptionSettings(Name = "TestNode"), HttpPost]
    [DisplayName("按节点Id测试OPC UA链路")]
    public async Task<OpcUaNodeTestVo> TestNode(OpcUaTestInput input)
    {
        // ① 入参校验 + 规范化节点号/连接号，建报告与总计时器
        var (nodeId, connId, vo, sw) = PrepareTest(input);

        // ② 连接测试：走临时会话五步建连验证，测完即关；连接不通则后续步骤无意义，直接收尾
        if (!await RunStepAsync(vo, "连接", () => TestConnectionAsync(connId))) return Done(vo, sw);

        // ③ 浏览：取下一层子节点（设备树逐层下钻依据），与读值互不阻塞
        await RunStepAsync(vo, "浏览", () => BrowseAsync(connId, nodeId, vo));

        // ④ 读值：核心能力验证（值 + 服务端状态码）
        await RunStepAsync(vo, "读值", () => ReadValueAsync(connId, nodeId, vo));

        // ⑤ 写值（可选）：传了 WriteValue 才执行，写后回读比对是否落盘
        if (!string.IsNullOrWhiteSpace(input.WriteValue))
            await RunStepAsync(vo, "写值", () => WriteAndVerifyAsync(connId, nodeId, input.WriteValue.Trim(), vo));

        // ⑥ 收尾：记总耗时、汇总整体结论
        return Done(vo, sw);
    }

    /// <summary>① 入参校验与规范化，创建报告对象与总计时器</summary>
    private static (string NodeId, string ConnId, OpcUaNodeTestVo Vo, Stopwatch Sw) PrepareTest(OpcUaTestInput input)
    {
        if (input == null || string.IsNullOrWhiteSpace(input.NodeId)) throw Oops.Oh("nodeId 不能为空");
        var nodeId = input.NodeId.Trim();
        var connId = input.ConnectionId ?? "";
        return (nodeId, connId, new OpcUaNodeTestVo { ConnectionId = connId, NodeId = nodeId }, Stopwatch.StartNew());
    }

    /// <summary>② 连接测试：临时会话建连验证，未连通抛错由 RunStep 记账</summary>
    private async Task<string> TestConnectionAsync(string connId)
    {
        var r = await _opc.TestConnection(new OpcUaConnectionOptions { Id = connId });
        if (!r.Connected) throw Oops.Oh(string.IsNullOrWhiteSpace(r.Message) ? "连接失败" : r.Message);
        return $"{r.EndpointUrl}（会话 {r.SessionName}）";
    }

    /// <summary>③ 浏览：取 nodeId 下一层子节点并回填 Children（抛错则由 RunStep 记账、不回填）</summary>
    private async Task<string> BrowseAsync(string connId, string nodeId, OpcUaNodeTestVo vo)
    {
        var children = await _opc.Browse(new OpcUaBrowseInput { ConnectionId = connId, NodeId = nodeId });
        vo.Children = children;
        return $"子节点 {children.Count} 个";
    }

    /// <summary>④ 读值：读单节点并回填，状态码非 Good 抛错</summary>
    private async Task<string> ReadValueAsync(string connId, string nodeId, OpcUaNodeTestVo vo)
    {
        var item = await ReadOneAsync(connId, nodeId);
        vo.Read = item;
        if (!item.IsGood) throw Oops.Oh($"读取状态码 {item.StatusCode}");
        return $"值 = {item.Value}";
    }

    /// <summary>⑤ 写值并回读：写被拒抛错；回读值与写入值忽略大小写比对</summary>
    private async Task<string> WriteAndVerifyAsync(string connId, string nodeId, string expect, OpcUaNodeTestVo vo)
    {
        var w = (await _opc.Write(new OpcUaWriteInput { ConnectionId = connId, NodeId = nodeId, Value = expect })).FirstOrDefault();
        if (w == null) throw Oops.Oh("未返回写入结果");
        if (!w.Success) throw Oops.Oh("写入被服务器拒绝（状态码非 Good，节点可能只读）");

        var item = await ReadOneAsync(connId, nodeId);
        vo.Read = item;
        // 值类型转换后大小写可能不同（如 true → True），忽略大小写比对
        return string.Equals(item.Value, expect, StringComparison.OrdinalIgnoreCase)
            ? $"写入成功，回读值一致（{item.Value}）"
            : $"写入成功，回读值 {item.Value} 与写入值 {expect} 不一致（服务器可能做了类型转换）";
    }

    #region 私有工具

    /// <summary>
    /// 执行一步测试：计时 + 捕获异常转成步骤记录，返回是否成功。
    /// 约定 action 成功返回结果文案、失败抛业务异常——所有步骤共用同一套记账逻辑（可复用扩展新步骤）。
    /// </summary>
    private static async Task<bool> RunStepAsync(OpcUaNodeTestVo vo, string step, Func<Task<string>> action)
    {
        var sw = Stopwatch.StartNew();
        try
        {
            var message = await action();
            vo.Steps.Add(new OpcUaTestStepVo { Step = step, Success = true, ElapsedMs = sw.ElapsedMilliseconds, Message = message });
            return true;
        }
        catch (Exception ex)
        {
            vo.Steps.Add(new OpcUaTestStepVo { Step = step, Success = false, ElapsedMs = sw.ElapsedMilliseconds, Message = (ex.InnerException ?? ex).Message });
            return false;
        }
    }

    /// <summary>读单个节点值（复用 OpcUaService.Read，保证与业务读取同一实现）</summary>
    private async Task<OpcUaReadItemVo> ReadOneAsync(string connId, string nodeId)
    {
        var items = await _opc.Read(new OpcUaReadInput { ConnectionId = connId, NodeIds = new List<string> { nodeId } });
        return items.FirstOrDefault() ?? throw Oops.Oh("未返回读取结果");
    }

    /// <summary>收尾：记总耗时、汇总整体结论</summary>
    private static OpcUaNodeTestVo Done(OpcUaNodeTestVo vo, Stopwatch sw)
    {
        vo.TotalMs = sw.ElapsedMilliseconds;
        vo.Success = vo.Steps.Count > 0 && vo.Steps.All(s => s.Success);
        return vo;
    }

    #endregion 私有工具
}
