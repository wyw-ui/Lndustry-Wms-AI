namespace Wms.Application;

// ============================================================================
// WMS 业务枚举（前后端唯一事实源）
//
// 【约定 · 必须遵守】
//   1. 枚举类名一律以 "Enum" 结尾 —— 框架启动时 EnumToDictJob 只转以 Enum 结尾的枚举
//   2. 每个枚举成员必须写 [Description("中文")] —— 它就是前端下拉/标签显示的文本
//   3. 可选 [Theme("success")] —— 前端 <g-sys-dict> 渲染 el-tag 时的颜色
//   4. 枚举值一经发布不得修改，只可新增（库存流水/单据状态里存的就是这些数字）
//
// 【前端用法 · 与后端一一对应】
//   只读展示：  <g-sys-dict v-model="row.status" code="WmsInboundOrderStatusEnum" />
//   下拉选择：  <g-sys-dict v-model="query.type" code="WmsInboundTypeEnum" render-as="select" clearable />
//   单选/多选： render-as="radio" / render-as="checkbox"
// ============================================================================

#region 1. 基础资料

/// <summary>仓库类型</summary>
[Description("仓库类型")]
public enum WmsWarehouseTypeEnum
{
    [Description("原料库"), Theme("primary")] RawMaterial = 1,
    [Description("半成品库"), Theme("warning")] SemiFinished = 2,
    [Description("成品库"), Theme("success")] Finished = 3,
    [Description("退货库"), Theme("danger")] Return = 4,
}

/// <summary>库区类型（原型：货区设置）</summary>
[Description("库区类型")]
public enum WmsZoneTypeEnum
{
    [Description("存储区"), Theme("primary")] Storage = 1,
    [Description("拣货区"), Theme("success")] Pick = 2,
    [Description("收货暂存区"), Theme("info")] Receiving = 3,
    [Description("发货暂存区"), Theme("info")] Shipping = 4,
    [Description("不良品区"), Theme("danger")] Defect = 5,
}

/// <summary>
/// 巷道状态（DDL 契约：wms_aisle.status 为 tinyint，1启用 0停用）
/// 注意：与框架 StatusEnum（1启用 2停用）取值不同，故单独定义；
/// 类名以 Enum 结尾 → EnumToDictJob 启动时自动同步字典，前端 g-sys-dict code="WmsAisleStatusEnum"。
/// 实体属性上加 [SugarColumn(ColumnDataType = "tinyint")] 保证 CodeFirst 生成的列类型与库内 tinyint 一致，不触发 ALTER。
/// </summary>
[Description("巷道状态")]
public enum WmsAisleStatusEnum
{
    [Description("启用"), Theme("success")] Enable = 1,
    [Description("停用"), Theme("danger")] Disable = 0,
}

/// <summary>
/// 库位类型字面量（DDL 契约：wms_location.location_type 为 varchar，值为 PALLET/BOX/FLOOR/PICK/CACHE）
/// 【为什么不建成枚举】库内列是字符串契约值而非整数枚举；EnumToDictJob 同步的字典值一律是枚举整数值的字符串
/// （如 "1"、"2"），无法表达 "PALLET" 这类值，故这里用常量类 + 手写字典种子（见 WmsLocationDictSeedData），
/// 前端 g-sys-dict code="wms_location_type" 渲染（字典值即库内字符串，松散匹配可用）。
/// </summary>
public static class WmsLocationType
{
    /// <summary>托盘位（库位默认值；上架候选池默认含 PALLET/BOX/FLOOR 三类可上架位）</summary>
    public const string Pallet = "PALLET";

    /// <summary>箱位</summary>
    public const string Box = "BOX";

    /// <summary>地堆位（收货暂存位取此类型）</summary>
    public const string Floor = "FLOOR";

    /// <summary>拣选位</summary>
    public const string Pick = "PICK";

    /// <summary>缓存库位（立库出入库口/临时周转位；不作上架推荐目标，上架候选池默认只取 PALLET/BOX/FLOOR）</summary>
    public const string Cache = "CACHE";
}

/// <summary>
/// 库位状态字面量（DDL 契约：wms_location.status 为 varchar，值为 AVAILABLE/DISABLED/LOCKED）
/// 【语义变化】旧模型的「空闲/占用」已取消——占用与否由库存表 wms_inventory 体现，
/// 这里的状态只表达库位自身的运营状态（可用/禁用/锁定）。前端 g-sys-dict code="wms_location_status"。
/// </summary>
public static class WmsLocationStatus
{
    /// <summary>可用</summary>
    public const string Available = "AVAILABLE";

    /// <summary>禁用（不参与上架/拣选推荐）</summary>
    public const string Disabled = "DISABLED";

    /// <summary>锁定（盘点/维修等临时锁定，不参与任何推荐）</summary>
    public const string Locked = "LOCKED";
}

/// <summary>
/// 库位预占类型字面量（DDL 契约：wms_location_reservation.reserve_type 为 varchar，值为
/// Inbound/Outbound/Move/Count；与 WmsLocationType 同口径用常量类，不建整数枚举）
/// </summary>
public static class WmsLocationReserveType
{
    /// <summary>入库目标位预占（reserved_qty 为占用的库位容量）</summary>
    public const string Inbound = "Inbound";

    /// <summary>出库源位预占（reserved_qty 为预占件数）</summary>
    public const string Outbound = "Outbound";

    /// <summary>移库（源位/目标位按需各记一条）</summary>
    public const string Move = "Move";

    /// <summary>盘点冻结</summary>
    public const string Count = "Count";
}

/// <summary>
/// 库位预占状态（DDL 契约：wms_location_reservation.status 为 tinyint，0预占 1已消耗 2已释放 3已过期）
/// 类名以 Enum 结尾 → EnumToDictJob 启动时自动同步字典；数值一经发布不得修改，只可新增。
/// </summary>
[Description("库位预占状态")]
public enum WmsLocationReserveStatusEnum
{
    [Description("预占"), Theme("warning")] Reserved = 0,
    [Description("已消耗"), Theme("success")] Consumed = 1,
    [Description("已释放"), Theme("info")] Released = 2,
    [Description("已过期"), Theme("danger")] Expired = 3,
}

/// <summary>往来单位类型（供应商 / 客户）</summary>
[Description("往来单位类型")]
public enum WmsMerchantTypeEnum
{
    [Description("供应商"), Theme("primary")] Supplier = 1,
    [Description("客户"), Theme("success")] Customer = 2,
    [Description("供应商及客户"), Theme("info")] Both = 3,
}

/// <summary>容器类型（原型：容器管理）</summary>
[Description("容器类型")]
public enum WmsContainerTypeEnum
{
    [Description("托盘"), Theme("primary")] Pallet = 1,
    [Description("料箱"), Theme("success")] Box = 2,
    [Description("周转箱"), Theme("info")] Crate = 3,
    [Description("铁笼"), Theme("warning")] Cage = 4,
}

/// <summary>容器状态</summary>
[Description("容器状态")]
public enum WmsContainerStatusEnum
{
    [Description("空闲"), Theme("success")] Idle = 1,
    [Description("使用中"), Theme("primary")] Using = 2,
    [Description("维修中"), Theme("warning")] Repairing = 3,
    [Description("已报废"), Theme("danger")] Scrapped = 4,
}

#endregion 基础资料

#region 2. 单据状态（入库链）

/// <summary>入库预约单状态</summary>
[Description("入库预约状态")]
public enum WmsInboundReserveStatusEnum
{
    [Description("待审核"), Theme("warning")] Pending = 1,
    [Description("已通过"), Theme("success")] Approved = 2,
    [Description("已驳回"), Theme("danger")] Rejected = 3,
    [Description("已转入库单"), Theme("primary")] Converted = 4,
    [Description("已取消"), Theme("info")] Canceled = 5,
}

/// <summary>入库单状态（收货 → 质检 → 上架）</summary>
[Description("入库单状态")]
public enum WmsInboundOrderStatusEnum
{
    [Description("待收货"), Theme("warning")] WaitingReceive = 1,
    [Description("收货中"), Theme("primary")] Receiving = 2,
    [Description("待质检"), Theme("primary")] WaitingQc = 3,
    [Description("待上架"), Theme("primary")] WaitingPutaway = 4,
    [Description("已完成"), Theme("success")] Finished = 9,
    [Description("已取消"), Theme("info")] Canceled = 0,
}

/// <summary>质检单状态</summary>
[Description("质检单状态")]
public enum WmsQcStatusEnum
{
    [Description("待质检"), Theme("warning")] Waiting = 1,
    [Description("质检中"), Theme("primary")] Inspecting = 2,
    [Description("已合格"), Theme("success")] Passed = 3,
    [Description("已不合格"), Theme("danger")] Failed = 4,
    [Description("已取消"), Theme("info")] Canceled = 0,
}

/// <summary>质检结果（合格数 / 不合格数由明细录入）</summary>
[Description("质检结果")]
public enum WmsQcResultEnum
{
    [Description("合格"), Theme("success")] Pass = 1,
    [Description("不合格"), Theme("danger")] Fail = 2,
    [Description("部分合格"), Theme("warning")] Partial = 3,
}

/// <summary>不合格品处理方式</summary>
[Description("不合格处理方式")]
public enum WmsDefectHandleEnum
{
    [Description("冻结待处理"), Theme("warning")] Freeze = 1,
    [Description("报废"), Theme("danger")] Scrap = 2,
    [Description("退回供应商"), Theme("info")] Return = 3,
    [Description("让步接收"), Theme("primary")] Concession = 4,
}

/// <summary>上架任务状态</summary>
[Description("上架任务状态")]
public enum WmsPutawayStatusEnum
{
    [Description("待下发"), Theme("warning")] Waiting = 1,
    [Description("上架中"), Theme("primary")] Doing = 2,
    [Description("已完成"), Theme("success")] Finished = 9,
    [Description("已终止"), Theme("danger")] Terminated = 0,
}

#endregion 单据状态（入库链）

#region 3. 单据状态（出库链）

/// <summary>出库预约单状态</summary>
[Description("出库预约状态")]
public enum WmsOutboundReserveStatusEnum
{
    [Description("待审核"), Theme("warning")] Pending = 1,
    [Description("已通过"), Theme("success")] Approved = 2,
    [Description("已驳回"), Theme("danger")] Rejected = 3,
    [Description("已转订单"), Theme("primary")] Converted = 4,
    [Description("已取消"), Theme("info")] Canceled = 5,
}

/// <summary>出库订单状态</summary>
[Description("出库订单状态")]
public enum WmsOutboundOrderStatusEnum
{
    [Description("待审核"), Theme("warning")] Pending = 1,
    [Description("已审核"), Theme("primary")] Approved = 2,
    [Description("已加波次"), Theme("primary")] InWave = 3,
    [Description("拣货中"), Theme("primary")] Picking = 4,
    [Description("待复核"), Theme("warning")] WaitingRecheck = 5,
    [Description("出库任务已创建"), Theme("primary")] TaskCreated = 6,
    [Description("已出库"), Theme("success")] Shipped = 9,
    [Description("已作废"), Theme("info")] Voided = 0,
}

/// <summary>波次状态</summary>
[Description("波次状态")]
public enum WmsWaveStatusEnum
{
    [Description("待拣货"), Theme("warning")] Waiting = 1,
    [Description("拣货中"), Theme("primary")] Picking = 2,
    [Description("已完成"), Theme("success")] Finished = 9,
    [Description("已作废"), Theme("info")] Voided = 0,
}

/// <summary>
/// 拣货任务状态（一张出库订单对应一张拣货任务）：
/// 审核通过建单为「待出库」，出库设备任务全部完成转「待拣货」，逐行拣货结案后由人工确认生成复核包装单。
/// </summary>
[Description("拣货任务状态")]
public enum WmsPickStatusEnum
{
    [Description("待拣货"), Theme("warning")] Waiting = 1,
    [Description("拣货中"), Theme("primary")] Picking = 2,
    [Description("有异常"), Theme("danger")] Abnormal = 3,
    [Description("短拣完成"), Theme("warning")] ShortPick = 4,
    [Description("待出库"), Theme("info")] WaitingOutbound = 5,
    [Description("已完成"), Theme("success")] Finished = 9,
    [Description("已作废"), Theme("info")] Voided = 0,
}

/// <summary>拣货明细状态：逐行拣满即置「已完成」，全部明细完成才能结案并确认生成复核包装单</summary>
[Description("拣货明细状态")]
public enum WmsPickDetailStatusEnum
{
    [Description("待拣货"), Theme("warning")] Waiting = 1,
    [Description("已完成"), Theme("success")] Finished = 9,
}

/// <summary>复核包装状态</summary>
[Description("复核状态")]
public enum WmsRecheckStatusEnum
{
    [Description("待复核"), Theme("warning")] Waiting = 1,
    [Description("复核中"), Theme("primary")] Doing = 2,
    [Description("已出库"), Theme("success")] Shipped = 9,
    [Description("已取消"), Theme("info")] Canceled = 0,
}

#endregion 单据状态（出库链）

#region 4. 库存与盘点

/// <summary>出入库方向</summary>
[Description("出入库方向")]
public enum WmsDirectionEnum
{
    [Description("入库"), Theme("success")] In = 1,
    [Description("出库"), Theme("danger")] Out = 2,
}

/// <summary>库存流水类型（库存总台账里“操作类型”列的取值）</summary>
[Description("库存流水类型")]
public enum WmsStockOperTypeEnum
{
    [Description("采购入库"), Theme("success")] PurchaseIn = 1,
    [Description("退货入库"), Theme("success")] ReturnIn = 2,
    [Description("生产入库"), Theme("success")] ProduceIn = 3,
    [Description("其他入库"), Theme("success")] OtherIn = 4,
    [Description("销售出库"), Theme("danger")] SaleOut = 5,
    [Description("领料出库"), Theme("danger")] PickOut = 6,
    [Description("调拨出库"), Theme("danger")] TransferOut = 7,
    [Description("其他出库"), Theme("danger")] OtherOut = 8,
    [Description("移库"), Theme("primary")] Move = 9,
    [Description("盘盈"), Theme("success")] CheckGain = 10,
    [Description("盘亏"), Theme("danger")] CheckLoss = 11,
    [Description("损益调整"), Theme("warning")] Adjust = 12,
    [Description("冻结"), Theme("danger")] Freeze = 13,
    [Description("解冻"), Theme("success")] Unfreeze = 14,
    // 出库锁定/解锁：只动 LockedQty 不动实物，流水 Qty 变化为 0，靠操作类型区分方向
    [Description("锁定"), Theme("warning")] Lock = 15,
    [Description("解锁"), Theme("info")] Unlock = 16,
}

/// <summary>库存操作单类型（库存操作页面）</summary>
[Description("库存操作类型")]
public enum WmsMovementTypeEnum
{
    [Description("移库"), Theme("primary")] Move = 1,
    [Description("调拨"), Theme("primary")] Transfer = 2,
    [Description("冻结"), Theme("danger")] Freeze = 3,
    [Description("解冻"), Theme("success")] Unfreeze = 4,
    [Description("损益调整"), Theme("warning")] Adjust = 5,
}

/// <summary>
/// 库存操作单状态
/// 【移库流程 · 2026-11】移库单改为「整托 + 审核」：待审核(2) → 审核通过生成设备任务 → 待执行(1) →
///   任务完成回写 → 已完成(9)；冻结/解冻/损益仍为创建即执行（直接 Finished）。
/// </summary>
[Description("库存操作单状态")]
public enum WmsMovementStatusEnum
{
    [Description("待执行"), Theme("warning")] Waiting = 1,
    [Description("待审核"), Theme("primary")] WaitingAudit = 2,
    [Description("已完成"), Theme("success")] Finished = 9,
    [Description("已取消"), Theme("info")] Canceled = 0,
}

/// <summary>盘点单状态</summary>
[Description("盘点单状态")]
public enum WmsCheckStatusEnum
{
    [Description("待盘点"), Theme("warning")] Waiting = 1,
    [Description("盘点中"), Theme("primary")] Counting = 2,
    [Description("待差异处理"), Theme("warning")] Diff = 3,
    [Description("已完成"), Theme("success")] Finished = 9,
    [Description("已取消"), Theme("info")] Canceled = 0,
}

/// <summary>盘点范围</summary>
[Description("盘点范围")]
public enum WmsCheckScopeEnum
{
    [Description("全仓盘点"), Theme("primary")] Whole = 1,
    [Description("指定库区"), Theme("primary")] Zone = 2,
    [Description("指定库位"), Theme("primary")] Location = 3,
}

/// <summary>库存预警级别（台账预警列 / 配置页预警状态展示用：0正常 1低于最低库存 2超过最高库存）</summary>
[Description("库存预警级别")]
public enum WmsStockWarningLevelEnum
{
    [Description("正常"), Theme("success")] None = 0,
    [Description("库存低于设定"), Theme("danger")] BelowMin = 1,
    [Description("库存高于设定"), Theme("warning")] AboveMax = 2,
}

#endregion 库存与盘点

#region 5. 通用

/// <summary>入库类型（原型：入库类型可新增可删除，此处先内置常用 6 种）</summary>
[Description("入库类型")]
public enum WmsInboundTypeEnum
{
    [Description("采购入库"), Theme("success")] Purchase = 1,
    [Description("退货入库"), Theme("success")] Return = 2,
    [Description("调拨入库"), Theme("primary")] Transfer = 3,
    [Description("归还入库"), Theme("primary")] LendBack = 4,
    [Description("生产入库"), Theme("primary")] Produce = 5,
    [Description("其他入库"), Theme("info")] Other = 6,
}

/// <summary>出库类型</summary>
[Description("出库类型")]
public enum WmsOutboundTypeEnum
{
    [Description("销售出库"), Theme("danger")] Sale = 1,
    [Description("退货出库"), Theme("danger")] Return = 2,
    [Description("调拨出库"), Theme("primary")] Transfer = 3,
    [Description("领料出库"), Theme("warning")] Pick = 4,
    [Description("其他出库"), Theme("info")] Other = 5,
}

/// <summary>单据优先级（原型：入库预约列表“优先级”列）</summary>
[Description("单据优先级")]
public enum WmsPriorityEnum
{
    [Description("高"), Theme("danger")] High = 1,
    [Description("中"), Theme("warning")] Medium = 2,
    [Description("低"), Theme("info")] Low = 3,
}

#endregion 通用

#region 6. 设备 / 容器装载 / 批次 / 策略 / 编码规则

// ============================================================================
// 本批枚举对应 DDL 契约表：wms_device、wms_container_content、
//   wms_strategy、wms_encoding_rule。
// 【tinyint 列对齐】下列枚举对应的库内列均为 tinyint（device 的两列为 tinyint(1)），
//   实体属性必须加 [SugarColumn(ColumnDataType = "tinyint")]（device 为 "tinyint(1)"），
//   否则 CodeFirst 按 int 生成列类型与库内不一致，启动时会触发 ALTER。
// ============================================================================

/// <summary>
/// 设备类型（DDL 契约：wms_device.device_type 为 tinyint(1)，设备档案由 WCS 系统对接）
/// </summary>
[Description("设备类型")]
public enum WmsDeviceTypeEnum
{
    [Description("堆垛机"), Theme("primary")] Stacker = 1,
    [Description("穿梭车"), Theme("success")] Shuttle = 2,
    [Description("输送线"), Theme("info")] Conveyor = 3,
    [Description("升降机"), Theme("warning")] Lift = 4,
    [Description("扫码设备"), Theme("primary")] Scanner = 5,
}

/// <summary>设备状态（DDL 契约：wms_device.status tinyint(1)，0停用 1正常 2故障 3维护中）</summary>
[Description("设备状态")]
public enum WmsDeviceStatusEnum
{
    [Description("停用"), Theme("info")] Disable = 0,
    [Description("正常"), Theme("success")] Normal = 1,
    [Description("故障"), Theme("danger")] Fault = 2,
    [Description("维护中"), Theme("warning")] Maintaining = 3,
}

/// <summary>设备维护类型（DDL 契约：wms_device_maintenance_record.maintenance_type tinyint 1保养/2维修/3点检/4校准）</summary>
[Description("设备维护类型")]
public enum WmsDeviceMaintenanceTypeEnum
{
    [Description("保养"), Theme("success")] Maintain = 1,
    [Description("维修"), Theme("danger")] Repair = 2,
    [Description("点检"), Theme("primary")] Inspection = 3,
    [Description("校准"), Theme("warning")] Calibration = 4,
}

/// <summary>设备维护状态（DDL 契约：wms_device_maintenance_record.status tinyint 1待处理/2处理中/3完成/4取消）</summary>
[Description("设备维护状态")]
public enum WmsDeviceMaintenanceStatusEnum
{
    [Description("待处理"), Theme("warning")] Pending = 1,
    [Description("处理中"), Theme("primary")] Processing = 2,
    [Description("完成"), Theme("success")] Done = 3,
    [Description("取消"), Theme("info")] Cancelled = 4,
}

/// <summary>容器内容质量状态（DDL 契约：wms_container_content.quality_status tinyint 1合格/2待检/3不合格/4冻结）</summary>
[Description("容器质量状态")]
public enum WmsContainerQualityEnum
{
    [Description("合格"), Theme("success")] Qualified = 1,
    [Description("待检"), Theme("warning")] Pending = 2,
    [Description("不合格"), Theme("danger")] Unqualified = 3,
    [Description("冻结"), Theme("info")] Frozen = 4,
}

/// <summary>容器内容状态（DDL 契约：wms_container_content.status tinyint 1在库/2锁定/3已清空）</summary>
[Description("容器内容状态")]
public enum WmsContainerContentStatusEnum
{
    [Description("在库"), Theme("success")] InStock = 1,
    [Description("锁定"), Theme("warning")] Locked = 2,
    [Description("已清空"), Theme("info")] Cleared = 3,
}

/// <summary>序列号状态（库存 SN 台账：1在库 2已出库）</summary>
[Description("序列号状态")]
public enum WmsInventorySnStatusEnum
{
    [Description("在库"), Theme("success")] InStock = 1,
    [Description("已出库"), Theme("info")] Outbound = 2,
}

/// <summary>
/// 策略类型（DDL 契约：wms_strategy.strategy_type tinyint 1出库/2入库/3复核/4波次/5分配/9兜底）
/// 【2026-11 语义调整】1/2 的含义与旧版相反（旧：1上架 2拣货），现按业务口径统一定义为
///   1=出库策略（出库货源/拣货排序）、2=入库策略（上架目标库位推荐）。
///   存量数据若按旧语义录入，需要人工核对后交换 1/2（见 WmsStrategy 实体注释）。
/// </summary>
[Description("策略类型")]
public enum WmsStrategyTypeEnum
{
    [Description("出库策略"), Theme("success")] Outbound = 1,
    [Description("入库策略"), Theme("primary")] Inbound = 2,
}

/// <summary>策略启用状态（DDL 契约：wms_strategy.status tinyint 0停用 1启用）</summary>
[Description("策略状态")]
public enum WmsStrategyStatusEnum
{
    [Description("启用"), Theme("success")] Enable = 1,
    [Description("停用"), Theme("danger")] Disable = 0,
}

/// <summary>
/// 策略辅助规则【已废弃 · 2026-11】：
///   原字段 wms_strategy.assistant_rule 已随 enable_same_item_cluster 一并删除（语义重叠），
///   同品聚拢能力改由 allocation_rule = MERGE（合并/混放）策略类实现。
///   枚举暂时保留仅为兼容已生成的 sys_dict_data 记录（EnumToDictJob 只增改不删除），
///   代码中已无任何字段/接口引用，确认字典同步后可连同该字典一起清理。
/// </summary>
[Description("策略辅助规则(已废弃)")]
public enum WmsStrategyAssistantEnum
{
    [Description("同品聚拢"), Theme("primary")] Cluster = 1,
    [Description("周转等级匹配"), Theme("success")] Turnover = 2,
}

/// <summary>编码规则场景（DDL 契约：wms_encoding_rule.scene_type tinyint 1库位/2入库单/3出库单/4波次/9其他）</summary>
[Description("编码规则场景")]
public enum WmsEncodingRuleSceneEnum
{
    [Description("库位"), Theme("primary")] Location = 1,
    [Description("入库单"), Theme("success")] InboundOrder = 2,
    [Description("出库单"), Theme("danger")] OutboundOrder = 3,
    [Description("波次"), Theme("warning")] Wave = 4,
    [Description("其他"), Theme("info")] Other = 9,
}

/// <summary>编码规则启用状态（DDL 契约：wms_encoding_rule.status tinyint 1启用 0停用）</summary>
[Description("编码规则状态")]
public enum WmsEncodingRuleStatusEnum
{
    [Description("启用"), Theme("success")] Enable = 1,
    [Description("停用"), Theme("danger")] Disable = 0,
}

/// <summary>库位编码模板归属（DDL 契约：wms_encoding_rule.warehouse_type tinyint 1仓库模板 2库区模板，scene_type=1 时有效）</summary>
[Description("编码库位模板")]
public enum WmsEncodingWarehouseTypeEnum
{
    [Description("仓库模板"), Theme("primary")] Warehouse = 1,
    [Description("库区模板"), Theme("success")] Zone = 2,
}

/// <summary>流水重置周期（DDL 契约：wms_encoding_rule.seq_reset_type tinyint 0不重置/1按日/2按月/3按年）</summary>
[Description("流水重置周期")]
public enum WmsEncodingResetEnum
{
    [Description("不重置"), Theme("info")] Never = 0,
    [Description("按日"), Theme("primary")] Daily = 1,
    [Description("按月"), Theme("success")] Monthly = 2,
    [Description("按年"), Theme("warning")] Yearly = 3,
}

#endregion 设备 / 容器装载 / 批次 / 策略 / 编码规则

#region 统一任务（wms_task 契约列取值；2026-10 自 Entity/Common/WmsTask.cs 抽离至此，与其余枚举统一维护）

// 【与库内列注释的关系】order_type 列注释「订单任务类型 1-入库;2-出库;3-移库;4-盘库;
//   5-入库任务；6-出库任务；7移库任务」——1~4 是「单据类型」语义（历史遗留，与单据表枚举重叠），
//   5~7 才是「任务」语义；本系统建任务只写 5/6/7，1~4 仅作兼容保留。

/// <summary>
/// 任务订单类型（DDL 契约：wms_task.order_type tinyint 可空）
/// 建任务只用 5入库任务/6出库任务/7移库任务；1~4 为历史单据类型兼容值。
/// </summary>
[Description("任务订单类型")]
public enum WmsTaskOrderTypeEnum
{
    [Description("入库"), Theme("info")] Inbound = 1,
    [Description("出库"), Theme("info")] Outbound = 2,
    [Description("移库"), Theme("info")] Move = 3,
    [Description("盘库"), Theme("info")] Check = 4,
    [Description("入库任务"), Theme("primary")] InboundTask = 5,
    [Description("出库任务"), Theme("success")] OutboundTask = 6,
    [Description("移库任务"), Theme("warning")] MoveTask = 7,
}

/// <summary>
/// 任务操作类型（DDL 契约：wms_task.opt_type tinyint 可空，0-入库;1-出库; 3移库——无 2，历史断号）
/// </summary>
[Description("任务操作类型")]
public enum WmsTaskOptTypeEnum
{
    [Description("入库"), Theme("primary")] Inbound = 0,
    [Description("出库"), Theme("success")] Outbound = 1,
    [Description("移库"), Theme("warning")] Move = 3,
}

/// <summary>
/// 任务来源链路（DDL 契约：wms_task.link_type tinyint 可空）
/// 显式标记任务头锚点口径，用于判别出库结算方式与完成收口分支；判错会重复扣账或漏扣账，新增链路必须赋值。
/// </summary>
[Description("任务来源链路")]
public enum WmsTaskLinkTypeEnum
{
    [Description("未知"), Theme("info")] None = 0,
    [Description("波次出库"), Theme("primary")] Wave = 1,
    [Description("订单直发"), Theme("success")] DirectOrder = 2,
    [Description("看板快捷出库"), Theme("warning")] BoardQuick = 3,
    [Description("入库单"), Theme("primary")] Inbound = 4,
    [Description("移库单"), Theme("warning")] Movement = 5,
}

/// <summary>
/// 统一任务状态（DDL 契约：wms_task.status tinyint NOT NULL，设备语义：
/// 0待定,1-待处理;2-执行中;3-设备操作已完成; 4-回调执行完; 5-设备操作执行失败 ;6操作失败待处理;7重新执行）
/// 3/4 的区别：3=设备侧回报完成，4=业务回调（库存/单据）也处理完——立库设备对接的两段式确认。
/// 人工流程（拣货/上架）只用 0/1/2/4/5/6/7，3 由设备回调写入。
/// </summary>
[Description("统一任务状态")]
public enum WmsTaskStatusEnum
{
    [Description("待定"), Theme("info")] Undefined = 0,
    [Description("待处理"), Theme("primary")] Waiting = 1,
    [Description("执行中"), Theme("warning")] Running = 2,
    [Description("设备操作已完成"), Theme("success")] DeviceDone = 3,
    [Description("回调执行完"), Theme("success")] Done = 4,
    [Description("设备操作执行失败"), Theme("danger")] DeviceFailed = 5,
    [Description("操作失败待处理"), Theme("danger")] Failed = 6,
    [Description("重新执行"), Theme("warning")] Retry = 7,
}

#endregion 统一任务

#region 波次-订单关联（wms_wave_order，2026-10-28 新表；随表新增，值一经发布不得修改）

/// <summary>
/// 波次-订单状态（DDL 契约：wms_wave_order.status int NOT NULL DEFAULT 1）
/// 语义为「该出库单在本波次分播作业中的进度」，与出库单自身状态（WmsOutboundOrderStatusEnum）相互独立。
/// </summary>
[Description("波次-订单状态")]
public enum WmsWaveOrderStatusEnum
{
    [Description("已到货"), Theme("primary")] Arrived = 1,
    [Description("已拣选"), Theme("warning")] Picked = 2,
    [Description("已分类"), Theme("info")] Classified = 3,
    [Description("已打包"), Theme("success")] Packed = 4,
    [Description("已取消"), Theme("danger")] Canceled = 5,
}

#endregion 波次-订单关联
