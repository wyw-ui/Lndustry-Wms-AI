namespace Wms.Application;

// ============================================================================
// WMS 常量
// 说明：集中放置「会被多处引用的魔法值」，避免业务代码里散落字符串/硬编码。
// ============================================================================

/// <summary>
/// WMS 公共常量
/// </summary>
public static class WmsConst
{
    /// <summary>
    /// WMS 业务库连接标识（对应 Database.json 第二个 ConnectionConfig.ConfigId）
    /// 系统表（Sys*）留在默认库 admin_wms，WMS 业务表（Wms*）全部贴 [Tenant(DbConfigId)] 路由到 admin_wms_biz，
    /// 该库开启了 EnableUnderLine，表名/字段名自动转 snake_case，符合 MySQL 通用设计规范
    /// 框架常量：MainConfigId=1300000000001（默认库）、LogConfigId=1300000000002（日志库），这里顺延取 3
    /// </summary>
    public const string DbConfigId = "admin_wms_biz";

    /// <summary>
    /// Swagger 文档分组名（WMS 模块独立分组）
    /// 与 Admin.NET.Application/Configuration/Swagger.json 的 GroupOpenApiInfos 中 "Group": "WMS" 对应，
    /// 各服务类标注 [ApiDescriptionSettings(GroupName)]（即本常量）后，
    /// 接口归入 /swagger/WMS 分组展示，与框架默认组（Default）分开；只影响文档，不影响接口 URL。
    /// </summary>
    public const string GroupName = "WMS";

    /// <summary>
    /// 单据号前缀：{前缀}{yyyyMMdd}{4位流水}
    /// 与 Common/WmsCodeHelper.cs 配合使用，改这里即可调整全部单号规则
    /// </summary>
    public static class OrderNo
    {
        /// <summary>入库预约单 RKYY</summary>
        public const string InboundReserve = "RKYY";

        /// <summary>入库单 RK</summary>
        public const string Inbound = "RK";

        /// <summary>质检单 ZJ</summary>
        public const string Qc = "ZJ";

        /// <summary>上架任务 SJ</summary>
        public const string Putaway = "SJ";

        /// <summary>出库预约单 CKYY</summary>
        public const string OutboundReserve = "CKYY";

        /// <summary>出库订单 CK</summary>
        public const string Outbound = "CK";

        /// <summary>波次 BC</summary>
        public const string Wave = "BC";

        /// <summary>拣货任务 JH</summary>
        public const string Pick = "JH";

        /// <summary>复核包装单 FH</summary>
        public const string Recheck = "FH";

        /// <summary>库存操作单 KZ</summary>
        public const string Movement = "KZ";

        /// <summary>盘点单 PD</summary>
        public const string Check = "PD";

        /// <summary>统一任务单 RW（wms_task：拣货/上架/移库共用，TaskNo 列）</summary>
        public const string Task = "RW";
    }

    /// <summary>
    /// 「可用库存」计算口径：可用 = 总数 - 锁定数 - 冻结数
    /// 统一在这里定义，避免各处公式不一致
    /// </summary>
    public const string StockAvailableFormula = "Qty - LockedQty - FrozenQty";

    /// <summary>
    /// 编码规则业务对象标识（wms_encoding_rule.biz_code）——
    /// 各业务调用编码规则通用方法 GenerateAsync/PreviewAsync 时统一从这里取标识，
    /// 与规则种子数据（WmsEncodingRuleSeedData）共用一处，改名只改这里。
    /// </summary>
    public static class EncodingBizCode
    {
        /// <summary>批次号（WmsBatchService 留空生成批次号时使用）</summary>
        public const string BatchNo = "BATCH_NO";

        /// <summary>序列号（SN 物料收货未录入时按此规则逐件自动生成，WmsInventorySnService 使用）</summary>
        public const string SerialNo = "SN_NO";

        // —— 出入库单据（新建默认不填单号，服务端调用 GenerateAsync 按编码规则自动赋值）——

        /// <summary>入库预约单（原前缀 RKYY）</summary>
        public const string InboundReserve = "INBOUND_RESERVE";

        /// <summary>入库单（原前缀 RK）</summary>
        public const string InboundOrder = "INBOUND_ORDER";

        /// <summary>质检单（原前缀 ZJ）</summary>
        public const string QcOrder = "QC_ORDER";

        /// <summary>上架任务（原前缀 SJ）</summary>
        public const string PutawayTask = "PUTAWAY_TASK";

        /// <summary>出库预约单（原前缀 CKYY）</summary>
        public const string OutboundReserve = "OUTBOUND_RESERVE";

        /// <summary>出库订单（原前缀 CK）</summary>
        public const string OutboundOrder = "OUTBOUND_ORDER";

        /// <summary>波次（原前缀 BC）</summary>
        public const string Wave = "WAVE_NO";

        /// <summary>拣货任务（原前缀 JH）</summary>
        public const string PickTask = "PICK_TASK";

        /// <summary>复核单（原前缀 FH）</summary>
        public const string RecheckOrder = "RECHECK_ORDER";

        // —— 库存/任务单据 ——

        /// <summary>库存操作单-移库（原前缀 KZ）</summary>
        public const string MovementOrder = "MOVEMENT_ORDER";

        /// <summary>盘点单（原前缀 PD）</summary>
        public const string CheckOrder = "CHECK_ORDER";

        /// <summary>统一任务单号（原前缀 RW）</summary>
        public const string TaskNo = "TASK_NO";

        /// <summary>设备维护单号（原前缀 SB）</summary>
        public const string DeviceMaintenanceNo = "DEVICE_MAINTENANCE";
    }

    /// <summary>
    /// 上架任务一次最多同时下发的条数（原型备注：上架任务前方排队 5 个则可撤销）
    /// </summary>
    public const int PutawayQueueLimit = 5;

    /// <summary>
    /// 库位预占默认有效时长（小时）：设备任务异常中断/长期失败不重试时，预占超时自动失效，
    /// 避免库位被永久占用（查询侧按 expire_time 过滤，清理作业负责置「已过期」留痕）。
    /// </summary>
    public const int LocationReservationExpireHours = 72;

    /// <summary>
    /// 设备任务「零点坐标」（立库调度协议里的取放点）：
    ///   出库任务 → 目标坐标 = 零点（货从库位取出后送到零点/出仓口），源坐标 = 库位自身坐标；
    ///   入库任务 → 源坐标 = 零点（货从零点取出），目标坐标 = 要入库的库位坐标。
    /// 之前是散落在 WmsTaskService.CreateInOutTaskAsync 里的 0 字面量，
    /// 集中成常量后，现场零点定义变更（例如零点改到 1 排 0 列 0 层）只需改这里一处。
    /// </summary>
    public static class ZeroPointCoord
    {
        /// <summary>零点 X（货架行号）</summary>
        public const int Row = 0;

        /// <summary>零点 Y（货架列号）</summary>
        public const int Col = 0;

        /// <summary>零点 Z（货架层号）</summary>
        public const int Layer = 0;
    }

    /// <summary>
    /// 设备任务「零点库位」（立库取放点，不是库位主数据里的货位）：
    ///   入库任务 → 源库位默认零点；出库任务 → 目标库位默认零点。
    /// 这一侧没有真实库位Id（SourceLocationId/TargetLocationId 保持空/0，避免伪造 Id
    /// 让托盘落位、库位占用、库位筛选等逻辑把零点当成货位），
    /// 创建任务时把编码写进任务明细，查询时按 OptType 补出名称/编码，列表不再显示「—」。
    /// 与 ZeroPointCoord 配套：坐标给设备寻址，编码给人看；现场改零点命名只改这里一处。
    /// </summary>
    public static class ZeroPointLocation
    {
        /// <summary>零点库位编码（不与真实库位编码冲突）</summary>
        public const string Code = "ZERO";

        /// <summary>零点库位名称</summary>
        public const string Name = "缓存库位";
    }
}
