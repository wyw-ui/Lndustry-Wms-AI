using System.Text.Json;
using Opc.Ua;

namespace Wms.Application;

/// <summary>
/// OPC UA 通用客户端服务（需求1：通用 service，不绑定任何具体设备/PLC）
///
/// 【定位】WMS 与立库设备（堆垛机/AGV/输送线）之间的「设备数据通道」：
///   任何支持 OPC UA 的设备，只要在 Configuration\OpcUa.json → Connections 配一条连接，
///   就能通过本服务浏览地址空间、读节点值、写节点值——不用为每台设备写一套对接代码。
///
/// 【多连接约定】读写浏览入参均带 ConnectionId（留空=默认，配置仅一条连接时自动兜底），
///   会话由 OpcUaSessionManager（ISingleton 会话池）按连接复用，掉线自动重连重试一次。
///
/// 【接口清单】（路由前缀 /api/opcUa/）
///   GET  getConfig     读当前配置（各连接密码脱敏返回，不回传明文）
///   POST saveConfig    在线保存配置到 Configuration\OpcUa.json 并重置会话池（重启进程后证书等深层配置全量生效）
///   POST testConnection 连接测试：走完整五步链路建临时会话（测完即关），返回耗时与会话名（不通返回中文错误）
///   POST browse        浏览地址空间一层子节点（默认从 Objects 根 i=85 开始，逐层下钻）
///   POST read          批量读节点 Value（单次 ≤200 个，防一次性打爆服务器）
///   POST write         写节点 Value（值按 布尔→整数→浮点→字符串 尝试解析类型，解析不了按字符串写）
///
/// API 签名均由 OPC UA 2.0.1 反射实测确认（harness Y3~Y11）。
/// </summary>
[AllowAnonymous]
[ApiDescriptionSettings(WmsConst.GroupName)]
public class OpcUaService : IDynamicApiController, ITransient
{
    private readonly OpcUaSessionManager _session;

    public OpcUaService(OpcUaSessionManager session) => _session = session;

    #region 配置

    /// <summary>
    /// 读当前配置（各连接密码脱敏为固定占位符，避免明文经接口外泄；
    /// 前端保存时若密码仍为占位符则视为「未修改」，由 SaveConfig 保留原值）
    /// </summary>
    [DisplayName("读取OPC配置")]
    public OpcUaOptions GetConfig()
    {
        var options = App.GetConfig<OpcUaOptions>("OpcUa") ?? new OpcUaOptions();
        foreach (var conn in options.Connections)
            if (!string.IsNullOrEmpty(conn.Password)) conn.Password = "******";
        return options;
    }

    /// <summary>
    /// 在线保存配置：写回 输出目录\Configuration\OpcUa.json 并重置整个会话池。
    /// 说明：证书目录/应用名等深层配置在 ApplicationConfiguration 构建时读取，
    ///   已建立的连接栈不重建则不生效——所以保存后建议重启进程做全量生效（文件已是新值，重启即加载）。
    /// 密码占位符语义：某连接 Password=="******" 表示未修改，保留文件中该连接的原密码（按 Id 对齐）。
    /// </summary>
    [ApiDescriptionSettings(Name = "SaveConfig"), HttpPost]
    [DisplayName("保存OPC配置")]
    public bool SaveConfig(OpcUaOptions input)
    {
        if (input == null) throw Oops.Oh("配置内容不能为空");
        if (string.IsNullOrWhiteSpace(input.ApplicationName)) throw Oops.Oh("应用名称不能为空");
        if (input.Connections == null || input.Connections.Count == 0) throw Oops.Oh("至少要配置一条设备连接");
        if (input.Connections.Select(c => c.Id).Distinct(StringComparer.OrdinalIgnoreCase).Count() != input.Connections.Count)
            throw Oops.Oh("连接 Id 不允许重复");

        // 密码占位符 = 用户没改密码：按 Id 对齐保留旧值
        var old = App.GetConfig<OpcUaOptions>("OpcUa");
        foreach (var conn in input.Connections)
        {
            if (string.IsNullOrWhiteSpace(conn.Id)) throw Oops.Oh("连接 Id 不能为空");
            if (conn.Password == "******")
                conn.Password = old?.Connections.FirstOrDefault(c => string.Equals(c.Id, conn.Id, StringComparison.OrdinalIgnoreCase))?.Password ?? "";
        }

        // 写到程序输出目录（Furion 启动扫描的就是输出目录的 Configuration，源码目录由 csproj CopyToOutputDirectory 同步）
        var path = Path.Combine(AppContext.BaseDirectory, "Configuration", "OpcUa.json");
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);

        // 结构与 Configuration\OpcUa.json 一致：根对象下包一层 "OpcUa" 节
        var doc = new Dictionary<string, OpcUaOptions> { ["OpcUa"] = input };
        File.WriteAllText(path, JsonSerializer.Serialize(doc, new JsonSerializerOptions { WriteIndented = true }));

        // 重置全部缓存会话，下次调用按新配置重建
        _session.Reset();
        return true;
    }

    #endregion 配置

    #region 连接与读写浏览

    /// <summary>
    /// 连接测试：未保存参数（传入带 EndpointUrl）先试连再保存的交互，按传入参数直连；
    /// 否则按已保存配置（传入 Id 或默认）测。走完整链路——配置校验 → 证书 → 端点发现 → 建会话 → 读状态节点。
    /// 通不通都返回 200 + Connected 标志与中文说明，前端直接展示（不通不算业务异常）。
    /// </summary>
    [ApiDescriptionSettings(Name = "TestConnection"), HttpPost]
    [DisplayName("连接测试")]
    public async Task<OpcUaConnectionVo> TestConnection(OpcUaConnectionOptions? input = null)
    {
        var sw = System.Diagnostics.Stopwatch.StartNew();
        OpcUaOptions global;
        OpcUaConnectionOptions conn;
        try
        {
            if (input != null && !string.IsNullOrWhiteSpace(input.EndpointUrl))
            {
                // 临时参数试连：全局参数仍取文件配置；密码若是脱敏占位符则借同 Id 已保存连接的密码
                global = App.GetConfig<OpcUaOptions>("OpcUa") ?? new OpcUaOptions();
                conn = input;
                if (conn.Password == "")
                    conn.Password = global.Connections.FirstOrDefault(c => string.Equals(c.Id, conn.Id, StringComparison.OrdinalIgnoreCase))?.Password ?? "";
            }
            else
            {
                // 按已保存配置测（Resolve 内含启用/端点校验与单连接兜底）
                (global, conn) = _session.Resolve(input?.Id);
            }

            // 建一条不入池的临时会话（测完即关，不占用会话池位）
            var s = await _session.ConnectAsync(global, conn, default);
            try
            {
                // 连上后读 Server 状态节点验证会话可用（i=2240=ServerStatus_State）
                var resp = await s.ReadAsync(null, 0, TimestampsToReturn.Neither,
                    new ReadValueId[] { new() { NodeId = NodeId.Parse("i=2240"), AttributeId = Attributes.Value } }, default);
                var ok = StatusCode.IsGood(resp.Results[0].StatusCode);
                return new OpcUaConnectionVo
                {
                    Connected = true,
                    EndpointUrl = conn.EndpointUrl,
                    SessionName = s.SessionName ?? "",
                    ElapsedMs = sw.ElapsedMilliseconds,
                    Message = ok ? "连接成功，会话读取验证通过" : "连接成功，但状态节点读取返回非 Good（服务器可能限流）"
                };
            }
            finally
            {
                try { await s.CloseAsync(CancellationToken.None); } catch { /* 测试会话关闭失败无所谓 */ }
                try { await s.DisposeAsync(); } catch { /* 同上 */ }
            }
        }
        catch (Exception ex)
        {
            return new OpcUaConnectionVo
            {
                Connected = false,
                EndpointUrl = input?.EndpointUrl ?? "",
                ElapsedMs = sw.ElapsedMilliseconds,
                Message = (ex.InnerException ?? ex).Message
            };
        }
    }

    /// <summary>
    /// 浏览地址空间：取 nodeId 下一层的子节点（对象/变量/方法…）。
    /// 默认根为 Objects（i=85）——所有设备实例都挂在它下面，前端从根逐层下钻即可画出设备树。
    /// 层次引用用 HierarchicalReferences（含子类型），覆盖绝大多数服务器的结构。
    /// </summary>
    [DisplayName("浏览地址空间")]
    public async Task<List<OpcUaNodeVo>> Browse(OpcUaBrowseInput input)
    {
        var nodeId = string.IsNullOrWhiteSpace(input?.NodeId) ? "i=85" : input.NodeId!;
        return await _session.ExecuteAsync(input?.ConnectionId, async s =>
        {
            var browse = new BrowseDescription
            {
                NodeId = NodeId.Parse(nodeId),
                BrowseDirection = BrowseDirection.Forward,
                // ReferenceTypeIds.HierarchicalReferences 本身就是 NodeId 常量（无需再 Parse）
                ReferenceTypeId = ReferenceTypeIds.HierarchicalReferences,
                IncludeSubtypes = true,
                NodeClassMask = 0, // 全部节点类
                ResultMask = (uint)BrowseResultMask.All
            };

            var resp = await s.BrowseAsync(null, null, 0, new BrowseDescription[] { browse }, default);
            var result = resp.Results[0];

            // StatusCode 非 Good 时直接抛业务异常（如 nodeId 不存在），带着服务器给的原因
            if (!StatusCode.IsGood(result.StatusCode))
                throw Oops.Oh($"浏览失败（节点 {nodeId}）：{result.StatusCode}");

            // ArrayOf<T> 是结构体（无 ?. 运算符），IsNull 判空后转数组（Y10 实测）
            var refs = result.References.IsNull ? Array.Empty<ReferenceDescription>() : result.References.ToArray();
            return refs.Select(r => new OpcUaNodeVo
            {
                NodeId = r.NodeId.ToString(),
                // BrowseName 为 QualifiedName 结构体（2.0.1）：ns=0 标准命名空间去前缀，其余显示 ns=x:Name
                BrowseName = r.BrowseName.NamespaceIndex == 0
                    ? r.BrowseName.Name ?? ""
                    : $"ns={r.BrowseName.NamespaceIndex}:{r.BrowseName.Name}",
                DisplayName = r.DisplayName.Text ?? "", // LocalizedText 结构体，Text 可能为 null
                NodeClass = r.NodeClass.ToString()
            }).ToList();
        });
    }

    /// <summary>批量读节点值（Value 属性）；单次上限 200，超出直接拒绝防止打爆设备服务器</summary>
    [DisplayName("读节点值")]
    public async Task<List<OpcUaReadItemVo>> Read(OpcUaReadInput input)
    {
        if (input?.NodeIds == null || input.NodeIds.Count == 0) throw Oops.Oh("请至少传入一个节点Id");
        if (input.NodeIds.Count > 200) throw Oops.Oh("单次最多读取 200 个节点，请分批调用");

        return await _session.ExecuteAsync(input.ConnectionId, async s =>
        {
            var reads = input.NodeIds.Select(id => new ReadValueId
            {
                NodeId = NodeId.Parse(id),
                AttributeId = Attributes.Value
            }).ToArray();

            var resp = await s.ReadAsync(null, 0, TimestampsToReturn.Neither, reads, default);

            // Results 与入参顺序一一对应；单个节点失败不影响其余（各自带状态码）
            // ArrayOf<T> 实现了 IEnumerable 但 LINQ Select 推断不稳，先 ToArray 再投影（Y10 实测）
            return resp.Results.ToArray().Select((dv, i) => new OpcUaReadItemVo
            {
                NodeId = input.NodeIds[i],
                Value = FormatValue(dv),
                StatusCode = dv.StatusCode.ToString(),
                IsGood = StatusCode.IsGood(dv.StatusCode)
            }).ToList();
        });
    }

    /// <summary>
    /// 写节点值（Value 属性）。值类型解析顺序：布尔 → 整数 → 浮点 → 字符串——
    /// 前端文本框传来的 "true"/"123"/"3.14" 都会被写成对应强类型，最后兜底按字符串写。
    /// </summary>
    [DisplayName("写节点值")]
    public async Task<List<OpcUaWriteVo>> Write(OpcUaWriteInput input)
    {
        if (input == null || string.IsNullOrWhiteSpace(input.NodeId)) throw Oops.Oh("目标节点Id不能为空");

        return await _session.ExecuteAsync(input.ConnectionId, async s =>
        {
            var write = new WriteValue
            {
                NodeId = NodeId.Parse(input.NodeId),
                AttributeId = Attributes.Value,
                // 2.0.1 起 Variant(object) 构造标记过时，ParseValue 直接产出带具体类型的 Variant
                Value = new DataValue(ParseValue(input.Value))
            };

            var resp = await s.WriteAsync(null, new WriteValue[] { write }, default);
            var status = resp.Results[0];
            var good = StatusCode.IsGood(status);

            return new List<OpcUaWriteVo>
            {
                new()
                {
                    NodeId = input.NodeId,
                    Value = input.Value,
                    Success = good,
                    // 透出服务器原始状态码：写失败时只回 success=false 无从排查（BadTypeMismatch/NotWritable 等）
                    StatusCode = status.ToString(),
                    Message = good
                        ? ""
                        : $"写入被服务器拒绝：{status}。常见原因：值类型与节点类型不符（先用读接口查节点 DataType 再按该类型传值）、节点不可写、或节点 Id 不存在"
                }
            };
        });
    }

    #endregion 连接与读写浏览

    #region 私有工具

    /// <summary>
    /// 字符串 → 强类型 Variant（写节点用）：true/false → bool；long → long；double → double；
    /// 都解析不了则原样按 string 写（OPC UA 服务器会按节点声明类型自行转换或拒绝）。
    /// 用具体类型构造函数而非 Variant(object)——后者在 2.0.1 已标记过时。
    /// </summary>
    private static Variant ParseValue(string value)
    {
        if (bool.TryParse(value, out var b)) return new Variant(b);
        if (long.TryParse(value, out var l)) return new Variant(l);
        if (double.TryParse(value, out var d)) return new Variant(d);
        if (int.TryParse(value,  out var i32)) return new Variant(i32);
        return new Variant(value);
    }

    /// <summary>DataValue → 展示字符串：标量直接 ToString，数组以逗号拼接，null 显示为空串</summary>
    private static string FormatValue(DataValue dv)
    {
        // 2.0.1 起 Variant.Value 过时，AsBoxedObject 取装箱实际值（标量/数组均适用）
        var v = dv.WrappedValue.AsBoxedObject();
        if (v == null) return "";
        if (v is Array arr) return string.Join(",", arr.Cast<object>().Select(x => x?.ToString() ?? ""));
        return v.ToString() ?? "";
    }

    #endregion 私有工具
}
