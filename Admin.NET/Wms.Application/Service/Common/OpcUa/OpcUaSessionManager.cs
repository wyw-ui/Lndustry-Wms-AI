using System.Collections.Concurrent;
using System.Text;
using Opc.Ua;
using Opc.Ua.Client;

namespace Wms.Application;

/// <summary>
/// OPC UA 会话管理器 —— 多连接「会话池」（内部组件，非 Service 后缀不对外暴露）。
///
/// 【为什么单独一个类】
///   OPC UA 会话是带证书握手的长连接，建一次要 端点发现 → 证书校验 → 会话创建，
///   每次请求都重建代价太高；而 OpcUaService 是 ITransient（每请求新实例），缓存放不住。
///   因此用 ISingleton 持有一个按连接 Id 分桶的会话池，同一台设备的读/写/浏览共用一条会话。
///
/// 【企业级资源策略（全部零后台线程/零定时器）】
///   1. 实例复用：会话按 connectionId 缓存，只有首次调用或失效后才重建；
///   2. 并发隔离：每条连接一把 SemaphoreSlim，A 设备阻塞不影响 B 设备；
///   3. 空闲回收：拿到锁后检查「距上次使用超过 IdleTimeoutMs」→ 关闭会话，下次用时再建（惰性触发）；
///   4. 掉线感知：订阅库自带的 KeepAlive 事件，服务器心跳非 Good 时只置 Dead 标记，
///      下次调用进锁后重建——事件回调里不做任何阻塞操作，无死锁风险；
///   5. 证书就绪：应用证书只在首次连接生成/加载一次（_certReady），多连接共享，受 _certLock 保护。
///
/// 【断线重连】执行动作抛异常（掉线/超时/服务器重启）→ 关旧会话 → 重连 → 重试一次，仍失败原样抛出。
///
/// 【连接链路】（每步均有 OPC UA 2.0.1 反射实测支撑，harness Y3~Y11）
///   1）按 OpcUa.json 构建 ApplicationConfiguration（客户端证书目录 pki/own，SubjectName=CN={ApplicationName}）；
///   2）ValidateAsync(Client) 校验配置（三个信任库 StorePath 必填）；
///   3）ApplicationInstance.CheckApplicationInstanceCertificatesAsync 自动生成/加载应用证书（仅首次）；
///   4）CoreClientUtils.SelectEndpointAsync 发现端点（telemetry 必传非空）；
///   5）DefaultSessionFactory.CreateAsync 建会话（匿名或用户名身份）。
/// </summary>
public class OpcUaSessionManager : ISingleton
{
    /// <summary>单条连接的池条目：一把锁 + 一个会话 + 空闲/失活标记</summary>
    private sealed class ConnEntry
    {
        public readonly SemaphoreSlim Lock = new(1, 1);
        public ISession? Session;
        /// <summary>最近一次成功调用时间（空闲回收判据，进锁后才读写，无需原子操作）</summary>
        public DateTime LastUsed = DateTime.MinValue;
        /// <summary>连接失活标记（KeepAlive 心跳非 Good 时置位；进锁后消费并重建）</summary>
        public volatile bool Dead;
    }

    /// <summary>会话池：key = connectionId（不区分大小写），条目按需创建</summary>
    private readonly ConcurrentDictionary<string, ConnEntry> _pool = new(StringComparer.OrdinalIgnoreCase);
    private readonly IServiceProvider _serviceProvider;
    private readonly SemaphoreSlim _certLock = new(1, 1);
    /// <summary>应用证书已生成/加载（SaveConfig 后置回 false，下次连接按新配置重查）</summary>
    private volatile bool _certReady;

    public OpcUaSessionManager(IServiceProvider serviceProvider) => _serviceProvider = serviceProvider;

    #region 配置解析

    /// <summary>
    /// 解析 connectionId → （全局参数, 设备连接）。
    /// 规则：空 id 视为 "default"；配置只有一条连接时兜底复用该条（免去调用方记 Id）；
    ///   多连接下既找不到也兜不了则报错并列出可用 Id。
    /// </summary>
    public (OpcUaOptions Global, OpcUaConnectionOptions Conn) Resolve(string? connectionId)
    {
        var global = App.GetConfig<OpcUaOptions>("OpcUa") ?? new OpcUaOptions();
        if (!global.Enabled) throw Oops.Oh("OPC UA 服务未启用（OpcUa.json 中 Enabled=false）");
        if (global.Connections.Count == 0) throw Oops.Oh("未配置任何设备连接（OpcUa.json → Connections）");

        var id = string.IsNullOrWhiteSpace(connectionId) ? "default" : connectionId!.Trim();
        var conn = global.Connections.FirstOrDefault(c => string.Equals(c.Id, id, StringComparison.OrdinalIgnoreCase));
        if (conn == null && global.Connections.Count == 1) conn = global.Connections[0]; // 单连接兜底
        if (conn == null)
            throw Oops.Oh($"连接 {id} 不存在，可用连接：{string.Join(" / ", global.Connections.Select(c => c.Id))}");
        if (string.IsNullOrWhiteSpace(conn.EndpointUrl))
            throw Oops.Oh($"连接 {conn.Id} 未配置端点地址（opc.tcp://…）");
        return (global, conn);
    }

    #endregion 配置解析

    #region 会话池

    /// <summary>
    /// 在指定连接的缓存会话上执行一次动作（自动建连；失败自动断线重连并重试一次）。
    /// 动作内直接使用传入的 ISession（继承 ReadAsync/WriteAsync/BrowseAsync/CloseAsync）。
    /// </summary>
    public async Task<T> ExecuteAsync<T>(string? connectionId, Func<ISession, Task<T>> action, CancellationToken ct = default)
    {
        var (global, conn) = Resolve(connectionId);
        var entry = _pool.GetOrAdd(conn.Id, _ => new ConnEntry());

        await entry.Lock.WaitAsync(ct);
        try
        {
            // 进锁后复检：失活（心跳挂了）或空闲超阈值 → 关旧会话按当前配置重建（惰性回收，无定时器）
            if (entry.Session != null && (entry.Dead || IsIdle(global, entry)))
                await CloseQuietAsync(entry);

            if (entry.Session == null)
            {
                entry.Session = await ConnectAsync(global, conn, ct);
                entry.Dead = false;
                AttachKeepAlive(entry, global);
            }

            try
            {
                var result = await action(entry.Session);
                entry.LastUsed = DateTime.Now;
                return result;
            }
            catch
            {
                // 执行失败视为连接失效：关旧 → 重连 → 重试一次（仍失败则原样上抛）
                await CloseQuietAsync(entry);
                entry.Session = await ConnectAsync(global, conn, ct);
                entry.Dead = false;
                AttachKeepAlive(entry, global);
                var result = await action(entry.Session);
                entry.LastUsed = DateTime.Now;
                return result;
            }
        }
        finally
        {
            entry.Lock.Release();
        }
    }

    /// <summary>
    /// 直连建一条不入池的新会话（仅供连接测试用：测完即关，不占池位）。
    /// 完整走五步链路，未启用/超时/证书失败均抛带中文说明的业务异常。
    /// </summary>
    public async Task<ISession> ConnectAsync(OpcUaOptions global, OpcUaConnectionOptions conn, CancellationToken ct = default)
    {
        if (!global.Enabled) throw Oops.Oh("OPC UA 服务未启用（OpcUa.json 中 Enabled=false）");
        if (string.IsNullOrWhiteSpace(conn.EndpointUrl)) throw Oops.Oh($"连接 {conn.Id} 未配置端点地址（opc.tcp://…）");

        // 连接超时：端点发现与会话创建共用一个可取消令牌
        using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeoutCts.CancelAfter(Math.Max(1000, global.ConnectTimeoutMs));
        var token = timeoutCts.Token;

        try
        {
            // 遥测上下文：2.0.1 的证书检查/端点发现内部强校验 telemetry 非空（Y9 实测 ArgumentNullException），
            // 生产用容器里的 ServiceProviderTelemetryContext（把遥测事件转进 ILogger）
            var telemetry = new ServiceProviderTelemetryContext(_serviceProvider);

            // ===== 1）应用配置（telemetry 必须进有参构造——无参构造的 config.Telemetry 为 null，
            //      下游任何取 config.Telemetry 的调用都会抛 ArgumentNullException("telemetry")，Y10/Y11 均为有参构造实测） =====
            var config = BuildConfiguration(global, telemetry);

            // ===== 2）配置校验（三信任库 StorePath 必填，Y9 实测缺失即 ValidateAsync 失败） =====
            await config.ValidateAsync(ApplicationType.Client, token);

            // ===== 3）应用证书：仅首次生成/加载一次，多连接共享（_certLock 防并发写同一证书目录） =====
            if (!_certReady)
            {
                await _certLock.WaitAsync(token);
                try
                {
                    if (!_certReady)
                    {
                        var app = new Opc.Ua.Configuration.ApplicationInstance(config, telemetry) { ApplicationType = ApplicationType.Client };
                        await app.CheckApplicationInstanceCertificatesAsync(silent: true, lifeTimeInMonths: null, ct: token);
                        _certReady = true;
                    }
                }
                finally { _certLock.Release(); }
            }

            // ===== 4）端点发现（useSecurity 取自该连接配置；telemetry 必传非空） =====
            var endpointDesc = await CoreClientUtils.SelectEndpointAsync(config, conn.EndpointUrl, conn.UseSecurity, Math.Max(1000, global.ConnectTimeoutMs), telemetry, token);
            var endpoint = new ConfiguredEndpoint(null, endpointDesc);

            // ===== 5）身份 + 会话创建（匿名：空用户名；否则用户名密码） =====
            IUserIdentity identity = string.IsNullOrWhiteSpace(conn.UserName)
                ? new UserIdentity()
                : new UserIdentity(conn.UserName, Encoding.UTF8.GetBytes(conn.Password ?? ""));

            var factory = new DefaultSessionFactory(telemetry);
            return await factory.CreateAsync(
                configuration: config,
                endpoint: endpoint,
                updateBeforeConnect: true,
                checkDomain: false,
                sessionName: $"WMS-{conn.Id}",
                sessionTimeout: (uint)Math.Max(5000, global.SessionTimeoutMs),
                identity: identity,
                preferredLocales: default,
                ct: token);
        }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested)
        {
            throw Oops.Oh($"OPC UA 连接超时（{Math.Max(1000, global.ConnectTimeoutMs)}ms，端点 {conn.EndpointUrl}）");
        }
        catch (Exception ex)
        {
            throw Oops.Oh($"OPC UA 连接失败（{conn.Id} @ {conn.EndpointUrl}）：{(ex.InnerException ?? ex).Message}");
        }
    }

    /// <summary>
    /// 重置池内会话（SaveConfig 后调用）：connectionId 为空=全部连接。
    /// 先置 Dead（无论锁是否被占，下次调用必重建）；锁空闲则顺手立即关闭释放服务器端会话配额。
    /// 同时清 _certReady，让证书按新配置重查。
    /// </summary>
    public void Reset(string? connectionId = null)
    {
        _certReady = false;
        foreach (var (id, entry) in _pool)
        {
            if (!string.IsNullOrWhiteSpace(connectionId) && !string.Equals(id, connectionId, StringComparison.OrdinalIgnoreCase)) continue;
            entry.Dead = true;
            if (entry.Lock.Wait(0)) // 不阻塞调用方；被业务占用的条目留给下次使用时重建
            {
                try { _ = CloseQuietAsync(entry); }
                finally { entry.Lock.Release(); }
            }
        }
    }

    #endregion 会话池

    #region 私有工具

    /// <summary>空闲超阈值判断（IdleTimeoutMs=0 表示不回收）</summary>
    private static bool IsIdle(OpcUaOptions global, ConnEntry entry)
        => global.IdleTimeoutMs > 0 && (DateTime.Now - entry.LastUsed).TotalMilliseconds > global.IdleTimeoutMs;

    /// <summary>
    /// 订阅库自带 KeepAlive 心跳事件（Session 内部按会话超时自动发心跳，无需自建定时器）：
    /// 心跳状态非 Good 只置 Dead 标记——回调不做阻塞操作，重建发生在下次调用进锁后。
    /// </summary>
    private static void AttachKeepAlive(ConnEntry entry, OpcUaOptions global)
    {
        if (!global.EnableKeepAlive) return;
        if (entry.Session is not Session session) return;
        try
        {
            // Status 是 ServiceResult（类）：为空或码值非 Good 都视为失活
            session.KeepAlive += (_, e) => { if (e.Status == null || e.Status.Code != StatusCodes.Good) entry.Dead = true; };
        }
        catch { /* 事件不可用时退化为「执行失败才重连」，不影响主流程 */ }
    }

    /// <summary>进锁后静默关闭当前会话（重连/回收前的清理，任何异常都不外抛）</summary>
    private static async Task CloseQuietAsync(ConnEntry entry)
    {
        var old = entry.Session;
        entry.Session = null;
        if (old == null) return;
        try { await old.CloseAsync(CancellationToken.None); } catch { /* 已断开的会话关闭失败无所谓 */ }
        try { await old.DisposeAsync(); } catch { /* 同上 */ }
    }

    /// <summary>
    /// 构建客户端 ApplicationConfiguration（与 Y10/Y11 实测代码一致，含 telemetry 有参构造）：
    /// 证书目录 pki 挂在程序基目录下（own/issuer/trusted/rejected 四库），
    /// AutoAccept 与安全策略均取自全局/连接配置。
    /// 【2.0.1 四个坑（Y9/Y10/Y11 + 运行时实测）】
    ///   1. 必须用 (ITelemetryContext) 有参构造——无参构造内部 telemetry 为 null，下游报 ArgumentNullException("telemetry")；
    ///   2. SubjectName 必须带 "CN=" 前缀——裸名字触发 X500 解析异常；
    ///   3. TrustedIssuerCertificates/TrustedPeerCertificates/RejectedCertificateStore 必须给 StorePath，
    ///      否则 ValidateAsync 直接报 "StorePath must be specified"；
    ///   4. TransportConfigurations 构造后为 null，赋空数组避免下游空引用。
    /// </summary>
    private static ApplicationConfiguration BuildConfiguration(OpcUaOptions global, ITelemetryContext telemetry)
    {
        var pki = Path.Combine(AppContext.BaseDirectory, "pki");
        return new ApplicationConfiguration(telemetry)
        {
            ApplicationName = global.ApplicationName,
            ApplicationUri = $"urn:{global.ApplicationName}",
            ProductUri = "urn:Admin.NET:WMS:OPCUA",
            ApplicationType = ApplicationType.Client,
            SecurityConfiguration = new SecurityConfiguration
            {
                // 坑1：CN= 前缀（自动生成的客户端应用证书挂在本 Subject 下）
                ApplicationCertificate = new CertificateIdentifier
                {
                    StoreType = "Directory",
                    StorePath = Path.Combine(pki, "own"),
                    SubjectName = $"CN={global.ApplicationName}"
                },
                // 坑2：三个信任库必须给 StorePath（Y11 实测 ValidateAsync OK）
                TrustedIssuerCertificates = new CertificateTrustList
                {
                    StoreType = "Directory",
                    StorePath = Path.Combine(pki, "issuer")
                },
                TrustedPeerCertificates = new CertificateTrustList
                {
                    StoreType = "Directory",
                    StorePath = Path.Combine(pki, "trusted")
                },
                RejectedCertificateStore = new CertificateStoreIdentifier
                {
                    StoreType = "Directory",
                    StorePath = Path.Combine(pki, "rejected")
                },
                // 内网调试：自动信任服务器证书（生产环境置 false 并导入服务器证书到 trusted 库）
                AutoAcceptUntrustedCertificates = global.AutoAcceptServerCertificate,
                // 兼容只支持 SHA1 签名的老服务器
                RejectSHA1SignedCertificates = false
            },
            // 坑3：构造后为 null，赋空数组（元素类型 Opc.Ua.TransportConfiguration）
            TransportConfigurations = Array.Empty<TransportConfiguration>(),
            TransportQuotas = new TransportQuotas { OperationTimeout = Math.Max(5000, global.ConnectTimeoutMs) },
            ClientConfiguration = new ClientConfiguration { DefaultSessionTimeout = global.SessionTimeoutMs }
        };
    }

    #endregion 私有工具
}
