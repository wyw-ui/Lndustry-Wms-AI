namespace Wms.Application;

/// <summary>
/// WMS通用策略表（wms_strategy：上架/拣货/复核/波次/分配等策略的配置载体）
///
/// 【软删除说明】表有 is_delete 列但没有 delete_time 列：
///   EntityBaseDel 会额外补出 delete_time 列（破坏库内契约），故不能用；
///   这里继承 EntityBase 并自行映射 IsDelete，由 WmsStrategyService 手工实现
///   「查询排除 / Delete 置软删 / Add 清理占用唯一键的死行」三件套。
///   库内 uk_wh_code(warehouse_id, strategy_code) 不含 is_delete，
///   同编码的软删行会挡住重建，因此 Add 前先物理清理同编码死行（见服务注释）。
/// 【审计列】库内 create_time/update_time 为 NOT NULL/可空（见各列行注释），
///   覆盖基类属性对齐可空性；6 个审计列的 ColumnDescription 填中文且与库内列注释逐字一致，
///   保证 CodeFirst 启动幂等、不触发列变更（历史：曾按「库内注释为空」留空，
///   后统一补齐为中文注释并与实体 ColumnDescription 对齐——以库内实际结构为准）。
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsStrategy", "WMS通用策略表")]
// 库内索引：uk_wh_code(warehouse_id, strategy_code) 唯一 + idx_wh_type_status 普通索引
[SugarIndex("uk_wh_code", nameof(WarehouseId), OrderByType.Asc, nameof(StrategyCode), OrderByType.Asc, IsUnique = true)]
public class WmsStrategy : EntityBase
{
    // ===== 主键与审计列覆盖（对齐库内契约：create_time NOT NULL、update_time 可空，见类注释） =====
    // 【列注释同步规则】ColumnDescription 非空 → 以它为列注释；为空 → 回退读取编译产物 XML <summary>。
    // 下列 6 个审计列的 ColumnDescription 填中文，与库内列注释逐字一致（CodeFirst 启动幂等、不触发列变更）。

    /// <summary>主键Id（库内注释为「主键」，覆盖基类注释逐字对齐）</summary>
    [SugarColumn(ColumnName = "Id", ColumnDescription = "主键", IsPrimaryKey = true, IsIdentity = false)]
    public override long Id { get; set; }

    // 创建时间：库内 NOT NULL、列注释「创建时间」；IsOnlyIgnoreUpdate = 插入后不随实体更新被覆盖
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "创建时间", IsNullable = false, IsOnlyIgnoreUpdate = true)]
    public override DateTime CreateTime { get; set; }

    // 更新时间：库内列可空 DEFAULT NULL、列注释「更新时间」（以库内实际结构为准，C# 可空类型与框架空值性推导一致）；
    // 初始化器兜底插入值——框架插入 AOP 只回填 CreateTime，表达式 SetColumns 更新不触发 AOP 也需手填
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "更新时间", IsNullable = true)]
    public override DateTime? UpdateTime { get; set; } = DateTime.Now;

    // 创建者Id：库内列注释「创建者Id」
    /// <summary></summary>
    [OwnerUser]
    [SugarColumn(ColumnDescription = "创建者Id", IsOnlyIgnoreUpdate = true)]
    public override long? CreateUserId { get; set; }

    // 创建者姓名：库内列注释「创建者姓名」
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "创建者姓名", Length = 64, IsOnlyIgnoreUpdate = true)]
    public override string? CreateUserName { get; set; }

    // 修改者Id：库内列注释「修改者Id」
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "修改者Id")]
    public override long? UpdateUserId { get; set; }

    // 修改者姓名：库内列注释「修改者姓名」
    /// <summary></summary>
    [SugarColumn(ColumnDescription = "修改者姓名", Length = 64)]
    public override string? UpdateUserName { get; set; }

    // ===== 业务字段 =====

    /// <summary>所属仓库Id</summary>
    [SugarColumn(ColumnDescription = "所属仓库ID")]
    public long WarehouseId { get; set; }

    /// <summary>仓库编码快照（新增/编辑时由服务端从仓库档案回填，仓库改名后历史策略保留原编码）</summary>
    [SugarColumn(ColumnDescription = "仓库编码（快照）", Length = 20, IsNullable = true)]
    [MaxLength(20)]
    public string? WarehouseCode { get; set; }

    /// <summary>仓库名称快照</summary>
    [SugarColumn(ColumnDescription = "仓库名称（快照）", Length = 50, IsNullable = true)]
    [MaxLength(50)]
    public string? WarehouseName { get; set; }

    /// <summary>策略编码（仓库内唯一，如 PUTAWAY_NORMAL）</summary>
    [SugarColumn(ColumnDescription = "策略编码，如 PUTAWAY_NORMAL", Length = 50)]
    [Required, MaxLength(50)]
    public string StrategyCode { get; set; } = "";

    /// <summary>策略名称（如 上架策略-常规）</summary>
    [SugarColumn(ColumnDescription = "策略名称，如 上架策略-常规", Length = 100)]
    [Required, MaxLength(100)]
    public string StrategyName { get; set; } = "";

    /// <summary>策略类型（1出库 2入库 3复核 4波次 5分配 9兜底；库内 tinyint）</summary>
    /// <remarks>
    /// 【2026-11 语义调整】1/2 与旧版相反（旧 1上架 2拣货）。存量数据处理原则：
    ///   ① 若库里已有按旧语义录入的策略，先备份再执行 UPDATE 交换 1/2，避免出库策略被当入库用；
    ///   ② 新库直接用 SeedData 里的全局模板（warehouse_id=0）。
    /// </remarks>
    [SugarColumn(ColumnDescription = "策略类型：1出库 2入库 3复核 4波次 5分配 9兜底", ColumnDataType = "tinyint")]
    public WmsStrategyTypeEnum StrategyType { get; set; } = WmsStrategyTypeEnum.Inbound;

    /// <summary>执行优先级（越小越优先，默认 100）</summary>
    [SugarColumn(ColumnDescription = "执行优先级，越小越优先")]
    public int Priority { get; set; } = 100;

    /// <summary>禁止存放库区Id列表（库内 json 列）；「允许库区（allow_zone_ids）」2026-10 已下线：字段、实体、界面均删除</summary>
    [SugarColumn(ColumnDescription = "禁止存放库区ID列表", ColumnDataType = "json", IsNullable = true)]
    public string? ForbidZoneIds { get; set; }

    /// <summary>库位类型限制（PALLET/BOX/FLOOR/PICK，多个用逗号分隔；空表示默认三档可上架类型）</summary>
    [SugarColumn(ColumnDescription = "库位类型限制，如 PALLET,BOX,FLOOR", Length = 50, IsNullable = true)]
    [MaxLength(50)]
    public string? LocationTypeLimit { get; set; }

    /// <summary>
    /// 分配规则（字符串契约见 WmsAllocationRule，两套清单按策略类型隔离）：
    /// 入库 FIXED_LOCATION/EMPTY_LOCATION/NEAREST/MERGE/ATTRIBUTE_MATCH/PALLET_STACK（默认空库位）；
    /// 出库 PALLET_FIRST/FIFO/FEFO/LIFO/WAVE_BATCH/REPLENISH_FIRST。
    /// 保存时由 WmsStrategyService 按注册表白名单校验，运行时未命中回落 WmsAllocationRule.DefaultOf。
    /// </summary>
    [SugarColumn(ColumnDescription = "分配规则：入库 FIXED_LOCATION/EMPTY_LOCATION/NEAREST/MERGE/ATTRIBUTE_MATCH/PALLET_STACK；出库 PALLET_FIRST/FIFO/FEFO/LIFO/WAVE_BATCH/REPLENISH_FIRST", Length = 50)]
    [Required, MaxLength(50)]
    public string AllocationRule { get; set; } = WmsAllocationRule.EmptyLocation;

    // 2026-11 已删除 5 个冗余字段（DDL 同步删除，避免「页面上可配但算法不读」的假开关）：
    //   enable_same_item_cluster / assistant_rule（两者语义重叠，已合并进 allocation_rule 的 MERGE「合并/混放」规则）
    //   enable_lane_balance / balance_dimension / load_diff_threshold（巷道均衡未落地，需要时在对应策略类里实现）
    // 需要这些能力时，优先新增 allocation_rule 规则 + 策略类，而不是恢复散装开关字段。

    /// <summary>前端展示排序</summary>
    [SugarColumn(ColumnDescription = "前端展示排序")]
    public int SortOrder { get; set; }

    /// <summary>启用状态（0停用 1启用；库内裸 tinyint）</summary>
    [SugarColumn(ColumnDescription = "启用状态 0停用1启用", ColumnDataType = "tinyint")]
    public WmsStrategyStatusEnum Status { get; set; } = WmsStrategyStatusEnum.Enable;

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 255, IsNullable = true)]
    [MaxLength(255)]
    public string? Remark { get; set; }

    /// <summary>逻辑删除（表有 is_delete 无 delete_time，手工软删三件套见类注释；库内裸 tinyint）</summary>
    [SugarColumn(ColumnDescription = "逻辑删除", ColumnDataType = "tinyint")]
    public bool IsDelete { get; set; }
}
