namespace Wms.Application;

// ============================================================================
// 统一任务主表实体（wms_task）
// 表列契约枚举（order_type / opt_type / status 取值）按项目惯例统一放在 Enum/WmsEnum.cs，
// 这里只放与库表一一对应的实体类——便于「Entity = 表结构」的对账与维护。
// 明细实体见 WmsTaskDetail.cs。
// ============================================================================

/// <summary>
/// 统一任务主表（wms_task）：拣货 / 上架 / 移库共用一张任务头 + 一张明细表。
/// 任务头 = 「类型(order_type 5/6/7) + 来源订单 + 源/目标仓/位 + 状态机(status 0~7)」，
///   设备协议只需对接一套。
///
/// 【契约点（实体逐一处理，防 CodeFirst 启动变更）】
///   1. id 无 auto_increment → 雪花 Id（继承 EntityBase 默认）；列注释「主键ID」需覆盖基类的「主键Id」；
///   2. 无 is_delete 列 → 继承 EntityBase（硬删），服务层用 WmsHardCrudService；
///   3. create_time NOT NULL DEFAULT CURRENT_TIMESTAMP → override CreateTime 标 IsNullable=false；
///   4. order_type / opt_type / status 库内为 tinyint → 属性标 ColumnDataType="tinyint"；
///   5. task_no 唯一键 uk_task_no → 实体同名声明（0 行表已 ALTER 补列时建好）。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsTask", "WMS统一任务")]
// 库内索引：uk_task_no(task_no) 唯一 + 源/目标库位×状态 复合索引
//（看板查「进行中任务」= 未终结状态 × 源/目标库位 IN，两条复合索引分别走源/目标方向）
[SugarIndex("uk_task_no", nameof(TaskNo), OrderByType.Asc, IsUnique = true)]
[SugarIndex("idx_task_src_status", nameof(SourceLocationId), OrderByType.Asc, nameof(Status), OrderByType.Asc)]
[SugarIndex("idx_task_tgt_status", nameof(TargetLocationId), OrderByType.Asc, nameof(Status), OrderByType.Asc)]
public class WmsTask : EntityBase
{
    /// <summary>主键ID（库内无 auto_increment，雪花 Id；覆盖基类列注释「主键Id」→「主键ID」）</summary>
    [SugarColumn(ColumnName = "Id", ColumnDescription = "主键ID", IsPrimaryKey = true, IsIdentity = false)]
    public override long Id { get; set; }

    /// <summary>创建时间（库内 NOT NULL DEFAULT CURRENT_TIMESTAMP，覆盖基类可空声明）</summary>
    [SugarColumn(ColumnDescription = "创建时间", IsNullable = false, IsOnlyIgnoreUpdate = true)]
    public override DateTime CreateTime { get; set; }

    /// <summary>任务单号（如 T20261026001，服务层按编码规则生成，全局唯一）</summary>
    [SugarColumn(ColumnDescription = "任务单号", Length = 32)]
    [MaxLength(32)]
    public string TaskNo { get; set; } = "";

    /// <summary>订单任务类型（5入库任务 6出库任务 7移库任务；tinyint 见类注释第 4 点）</summary>
    [SugarColumn(ColumnDescription = "订单任务类型 1-入库;2-出库;3-移库;4-盘库;5-入库任务；6-出库任务；7移库任务", IsNullable = true, ColumnDataType = "tinyint")]
    public WmsTaskOrderTypeEnum? OrderType { get; set; }

    /// <summary>
    /// 业务单据Id：入库任务=入库单Id、移库任务=移库单Id、订单直发=出库订单Id、看板快捷出库=快捷单Id。
    /// 波次链路恒 0（波次锚点只由 WaveId 承载，波次内多订单归属见拣货明细），不要用本字段反查波次。
    /// </summary>
    [SugarColumn(ColumnDescription = "业务单据Id(波次链路为0)", IsNullable = true)]
    public long? OrderId { get; set; }

    /// <summary>所属仓库Id（任务主体仓库，拣货/上架/移库都按它归仓）</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>波次Id（出库任务来源为波次时填；订单直发与入库/移库恒 0）</summary>
    [SugarColumn(ColumnDescription = "波次Id")]
    public long WaveId { get; set; }

    /// <summary>
    /// 来源链路：显式标记任务头锚点口径，判别出库结算方式与完成收口分支。
    /// 波次=按 WaveId 计数激活拣货；订单直发=按 OrderId 聚合并激活；看板快捷=建任务时已补记台账锁定，结算时随实物释放。
    /// </summary>
    [SugarColumn(ColumnDescription = "任务来源链路 0未知;1波次;2订单直发;3看板快捷;4入库单;5移库单", IsNullable = true, ColumnDataType = "tinyint")]
    public WmsTaskLinkTypeEnum? LinkType { get; set; }

    /// <summary>波次号（冗余，列表直接显示不用联表）</summary>
    [SugarColumn(ColumnDescription = "波次单号", Length = 32)]
    [MaxLength(32)]
    public string WaveNo { get; set; } = "";

    /// <summary>关联任务Id（移库场景：源任务→目标任务互相关联；拣货/上架镜像行：原任务Id，状态回写的定位锚点）</summary>
    [SugarColumn(ColumnDescription = "关联任务id 入库上架任务对应上架任务id", IsNullable = true)]
    public long? RelatedTaskId { get; set; }

    /// <summary>等待的前置任务Id（入库任务等待当前库位托盘出库/移库完成；前置任务完成后清空）</summary>
    [SugarColumn(ColumnDescription = "等待的前置任务Id", IsNullable = true)]
    public long? WaitForTaskId { get; set; }

    /// <summary>执行人Id（下发/认领任务后填；未分配为空）</summary>
    [SugarColumn(ColumnDescription = "执行人Id", IsNullable = true)]
    public long? ExecutorUserId { get; set; }

    /// <summary>执行人姓名（冗余）</summary>
    [SugarColumn(ColumnDescription = "执行人姓名", Length = 32)]
    [MaxLength(32)]
    public string ExecutorUserName { get; set; } = "";

    /// <summary>完成时间（状态到「回调执行完」时写入）</summary>
    [SugarColumn(ColumnDescription = "完成时间", IsNullable = true)]
    public DateTime? FinishTime { get; set; }

    /// <summary>异常说明（状态为 5/6 设备失败/操作失败时必填原因）</summary>
    [SugarColumn(ColumnDescription = "异常说明", Length = 256)]
    [MaxLength(256)]
    public string AbnormalReason { get; set; } = "";

    /// <summary>操作类型（0入库 1出库 3移库；与 OrderType 区间呼应，设备协议按它分流；tinyint）</summary>
    [SugarColumn(ColumnDescription = "操作类型 0-入库;1-出库; 3移库", IsNullable = true, ColumnDataType = "tinyint")]
    public WmsTaskOptTypeEnum? OptType { get; set; }

    /// <summary>源所属仓库（跨仓调拨时有值，同仓任务与 WarehouseId 相同）</summary>
    [SugarColumn(ColumnDescription = "源所属仓库", IsNullable = true)]
    public long? SourceWarehouseId { get; set; }

    /// <summary>源所属库位ID（拣货任务=拣货位；移库任务=搬出位）</summary>
    [SugarColumn(ColumnDescription = "源所属库位ID", IsNullable = true)]
    public long? SourceLocationId { get; set; }

    /// <summary>目标所属仓库（跨仓调拨时有值）</summary>
    [SugarColumn(ColumnDescription = "目标所属仓库", IsNullable = true)]
    public long? TargetWarehouseId { get; set; }

    /// <summary>目标所属库位ID（上架任务=推荐存储位；移库任务=搬入位）</summary>
    [SugarColumn(ColumnDescription = "目标所属库位ID", IsNullable = true)]
    public long? TargetLocationId { get; set; }

    /// <summary>目标货架行号（X 轴；立库调度坐标，无坐标任务为 0）</summary>
    [SugarColumn(ColumnDescription = "目标货架行号 （X轴）")]
    public int TargetRowNo { get; set; }

    /// <summary>目标货架列号（Y 轴）</summary>
    [SugarColumn(ColumnDescription = "目标货架列号 （Y轴）")]
    public int TargetColNo { get; set; }

    /// <summary>目标货架层号（Z 轴）</summary>
    [SugarColumn(ColumnDescription = "目标货架层号 （Z轴）")]
    public int TargetLayerNo { get; set; }

    /// <summary>源货架行号（X 轴）</summary>
    [SugarColumn(ColumnDescription = "源货架行号 （X轴）")]
    public int SourceRowNo { get; set; }

    /// <summary>源货架列号（Y 轴）</summary>
    [SugarColumn(ColumnDescription = "源货架列号 （Y轴）")]
    public int SourceColNo { get; set; }

    /// <summary>源货架层号（Z 轴）</summary>
    [SugarColumn(ColumnDescription = "源货架层号 （Z轴）")]
    public int SourceLayerNo { get; set; }

    /// <summary>
    /// 作业库位前后位（1=前位, 2=后位；单深库位恒为 1，双深库位同一行列层分前后两个位）。
    /// 取值口径：入库任务=目标库位、出库/移库任务=源库位（现场按这个位去取/放货）；
    /// 库内列为 int NULL，未回填时为 null（前端显示「—」）。
    /// </summary>
    [SugarColumn(ColumnDescription = "前后位：1=前位,2=后位", IsNullable = true)]
    public int? DepthNo { get; set; }

    /// <summary>搬运数量（头表汇总量；库内 decimal(10,0)，散数业务以明细为准）</summary>
    [SugarColumn(ColumnDescription = "搬运数量", IsNullable = true, Length = 10, DecimalDigits = 0)]
    public decimal? Quantity { get; set; }

    /// <summary>任务排序权重/序号（数值越小优先级越高；波次内多任务按它排队）</summary>
    [SugarColumn(ColumnDescription = "任务排序权重/序号，数值越小优先级越高")]
    public int SortOrder { get; set; }

    /// <summary>任务扩展数据（JSON 字符串：设备参数/原始分配快照等，业务自解释）</summary>
    [SugarColumn(ColumnDescription = "任务扩展数据(JSON字符串)", IsNullable = true, Length = 255)]
    [MaxLength(255)]
    public string? TaskData { get; set; }

    /// <summary>任务状态（设备语义 0~7，见 WmsTaskStatusEnum；tinyint NOT NULL）</summary>
    [SugarColumn(ColumnDescription = "任务状态：0待定,1-待处理;2-执行中;3-设备操作已完成; 4-回调执行完; 5-设备操作执行失败 ;6操作失败待处理;7重新执行;", ColumnDataType = "tinyint")]
    public WmsTaskStatusEnum Status { get; set; } = WmsTaskStatusEnum.Waiting;

    /// <summary>
    /// 业务台账是否已收口（幂等标记）：出库设备任务完成结算装载明细前以条件更新抢占，
    /// 防止同一任务被多条收口链路（看板二次确认、任务中心完成、任务镜像回写）重复扣账。
    /// 拣货任务的「一订单一任务」激活由 WmsWave.PickTaskCreated 单独抢占，不用本标记。
    /// </summary>
    [SugarColumn(ColumnDescription = "业务台账是否已收口", DefaultValue = "0")]
    public bool IsSettled { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", IsNullable = true, Length = 255)]
    [MaxLength(255)]
    public string? Remark { get; set; }

    /// <summary>明细（导航，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    public List<WmsTaskDetail> Details { get; set; } = new();
}
