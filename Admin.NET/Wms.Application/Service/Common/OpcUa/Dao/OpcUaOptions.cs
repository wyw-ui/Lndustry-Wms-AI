namespace Wms.Application;

/// <summary>
/// OPC UA 通用客户端配置（对应 Configuration\OpcUa.json 的 OpcUa 节）
/// 读取：App.GetConfig&lt;OpcUaOptions&gt;("OpcUa")；修改：OpcUaService.SaveConfig 在线保存，重启进程全量生效。
///
/// 【企业级多连接设计】
///   一个 WMS 通常对接多台设备（立库堆垛机、AGV 调度、产线 PLC 各自一个 OPC UA 端点），
///   所以配置层是「全局参数 + 连接列表」：全局参数（应用证书/超时/回收策略）所有连接共享，
///   每台设备一条 OpcUaConnectionOptions（端点/安全策略/账号），按 Id 引用。
///   新增设备 = 配置里加一条连接，代码零改动。
/// </summary>
public class OpcUaOptions
{
    /// <summary>是否启用 OPC UA 通用服务（false 时所有连接类接口直接报「未启用」）</summary>
    public bool Enabled { get; set; } = true;

    /// <summary>应用名称（生成本客户端应用证书的 Subject：CN={ApplicationName}，全部连接共用同一张应用证书）</summary>
    public string ApplicationName { get; set; } = "NET-WMS-OPCUA-Client";

    /// <summary>自动信任服务器证书（内网调试 true；生产建议 false 并把服务器证书导入 pki/trusted 信任库）</summary>
    public bool AutoAcceptServerCertificate { get; set; } = true;

    /// <summary>会话超时（毫秒）：空闲多久后服务器主动断开；客户端掉线自动重连</summary>
    public int SessionTimeoutMs { get; set; } = 60000;

    /// <summary>连接/发现超时（毫秒）：端点发现与建连的最长等待</summary>
    public int ConnectTimeoutMs { get; set; } = 10000;

    /// <summary>空闲会话回收阈值（毫秒）：超过该时长没有任何调用的缓存会话会被主动关闭，下次使用时重建。0=不回收</summary>
    public int IdleTimeoutMs { get; set; } = 300000;

    /// <summary>是否开启会话保活探测（服务器半开连接检测；默认开，探测间隔 = 会话超时的一半）</summary>
    public bool EnableKeepAlive { get; set; } = true;

    /// <summary>连接列表（每台设备一条；见 OpcUaConnectionOptions）</summary>
    public List<OpcUaConnectionOptions> Connections { get; set; } = new();
}

/// <summary>
/// 单条设备连接配置。Id 是连接的唯一引用键（接口传 connectionId 即指它）；
/// 匿名访问时 UserName/Password 留空。
/// </summary>
public class OpcUaConnectionOptions
{
    /// <summary>连接 Id（配置内唯一，如 "stacker-1"/"agv"；接口参数 connectionId）</summary>
    public string Id { get; set; } = "default";

    /// <summary>连接名称（给人看的，如「一号堆垛机」）</summary>
    public string Name { get; set; } = "";

    /// <summary>OPC UA 端点地址，形如 opc.tcp://127.0.0.1:4840</summary>
    public string EndpointUrl { get; set; } = "";

    /// <summary>是否要求安全策略（Sign/Encrypt）。内网调试通常 false（None）</summary>
    public bool UseSecurity { get; set; }

    /// <summary>访问账号（匿名留空）</summary>
    public string UserName { get; set; } = "";

    /// <summary>访问密码</summary>
    public string Password { get; set; } = "";
}
