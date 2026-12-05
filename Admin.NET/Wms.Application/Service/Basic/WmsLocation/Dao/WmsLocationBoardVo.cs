namespace Wms.Application;

// ============================================================================
// 库位看板（WMS工作台）入参与返回对象
//   返回对象约定：看板专用 Vo，只声明卡片/抽屉实际消费的字段——
//   不复用 WmsLocationVo / WmsLocationPageVo / WmsContainerVo 等共享 Vo（它们被列表等其他接口共用，
//   既会把审计/承重/尺寸等无关字段带进看板返回，改动共享 Vo 又会波及看板）；
//   仓库/巷道/库区显示名也各自用看板专用精简 Vo（只含看板显示用到的字段）。
//   操作结果 WmsLocationOpResultVo 无既有 Vo 可继承，独立新建（单号/任务号回显）。
// ============================================================================

/// <summary>库位看板查询入参：按库位Id直查 或 按 仓库/巷道/库区/关键字 过滤（仓库→巷道→库位级联，关键字同时匹配库位与物料）</summary>
public class WmsLocationBoardInput
{
    /// <summary>库位Id（传入则只返回该库位）</summary>
    public long LocationId { get; set; }

    /// <summary>仓库过滤（前端选中仓库后联动筛选其下巷道）</summary>
    public long WarehouseId { get; set; }

    /// <summary>巷道过滤（前端选中仓库后联动筛选其下巷道，选中巷道再联动筛选库位）</summary>
    public long AisleId { get; set; }

    /// <summary>库区过滤</summary>
    public long ZoneId { get; set; }

    /// <summary>关键字：库位编码/名称 或 物料编码/名称（命中物料时返回其所在库位）</summary>
    public string? Keyword { get; set; }
}

/// <summary>
/// 库位看板行（看板专用 Vo，独立于 WmsLocationPageVo——只声明看板卡片/抽屉消费的字段）：
/// 库位基础 11 列 + 仓库/巷道/库区显示名 + 托盘/物料行/任务角标。
/// 字段增减只动本类与看板前端 BoardLocation 定义，不影响库位列表等其他接口。
/// 【不继承 WmsLocationVo】共享 Vo 有 22 个字段（含审计/承重/容积/备注/深位），
/// 看板投影只取下面 11 列，继承会让其余 11 个字段以 null/默认值原样序列化进返回
/// （键存在但恒为空，纯增肥且违背「审计等无关字段不进看板返回」的约定），
/// 前端 BoardLocation 也不消费它们——故按「一表一投影一 Vo」独立声明。
/// </summary>
public class WmsLocationBoardVo
{
    // ===== 库位基础 11 列（与 QueryBoardLocationsAsync 的 Select 一一对应，取不到的字段不要声明） =====

    /// <summary>主键Id</summary>
    public long Id { get; set; }

    /// <summary>所属仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>所属物理巷道Id</summary>
    public long AisleId { get; set; }

    /// <summary>所属库区Id（可空，NULL 表示未划分库区）</summary>
    public long? ZoneId { get; set; }

    /// <summary>库位编码（仓库内唯一）</summary>
    public string Code { get; set; } = "";

    /// <summary>库位名称（可空，批量生成时自动带出）</summary>
    public string? Name { get; set; }

    /// <summary>库位类型：PALLET托盘位/BOX箱位/FLOOR地堆/PICK拣选位</summary>
    public string LocationType { get; set; } = WmsLocationType.Pallet;

    /// <summary>巷道内排号（行号，可选）</summary>
    public int? RowNo { get; set; }

    /// <summary>巷道内列号（可选）</summary>
    public int? ColNo { get; set; }

    /// <summary>层号（可选）</summary>
    public int? LayerNo { get; set; }

    /// <summary>库位状态：AVAILABLE可用/DISABLED禁用/LOCKED锁定（占用与否由库存表体现）</summary>
    public string Status { get; set; } = WmsLocationStatus.Available;

    // ===== 看板扩展（托盘/物料行/任务角标） =====

    /// <summary>所属仓库（看板专用精简 Vo，只带出显示名）</summary>
    public WmsLocationBoardRefVo? Warehouse { get; set; }

    /// <summary>所属巷道（看板专用精简 Vo，带出编码+名称，分组标题用）</summary>
    public WmsLocationBoardAisleRefVo? Aisle { get; set; }

    /// <summary>所属库区（看板专用精简 Vo；未划分库区时为 null）</summary>
    public WmsLocationBoardRefVo? Zone { get; set; }

    /// <summary>该库位上的托盘/容器（空表示无托盘，散货或空位）</summary>
    public WmsLocationBoardContainerVo? Container { get; set; }

    /// <summary>该库位上的库存物料行（看板「托盘对应物料信息」的数据源，以库存台账为准）</summary>
    public List<WmsLocationBoardItemVo> Items { get; set; } = new();

    /// <summary>库存合计数量（列表统计/卡片角标用）</summary>
    public decimal TotalQty { get; set; }

    /// <summary>占用状态：Empty空位 / Occupied占用（有库存即占用，与图例对应）</summary>
    public string OccupyState => Items.Count == 0 ? "Empty" : "Occupied";

    /// <summary>
    /// 库位上是否有托盘 —— 唯一口径：容器表 wms_container.current_location_id = 库位Id。
    /// 查得到容器=有托盘（Container 同时有值），查不到=无托盘。设备状态（OPC）不参与该判定，
    /// 避免「接口说有托盘、前端却没有托盘数据」的口径分裂；OPC 结果单独放在 OpcHasPallet。
    /// </summary>
    public bool HasPallet { get; set; }

    /// <summary>本次是否成功读到 OPC 托盘信号（false=设备未启用/离线/读失败，仅代表没读到，不代表没托盘）</summary>
    public bool PalletFromOpc { get; set; }

    /// <summary>
    /// OPC UA 实时读到的是否有托盘（null=没读到）。仅作现场核对提示：
    /// 与 HasPallet 不一致时前端标记「设备与台账不符」，不改变业务判定（出入库校验仍以台账为准）。
    /// </summary>
    public bool? OpcHasPallet { get; set; }

    /// <summary>
    /// 卡片是否可做「物料类操作」：库位可用（非禁用/锁定）且没有未完成任务。
    /// 有未完成任务时仍可打开详情抽屉做「托盘出入库」腾挪（前端按本字段只禁用物料操作），
    /// 任务完成后恢复全部物料操作。
    /// </summary>
    public bool Clickable { get; set; }

    /// <summary>该库位上未完成的出入库/移库任务（完成后不再返回，卡片状态随之消失）</summary>
    public WmsLocationTaskVo? RunningTask { get; set; }
}

/// <summary>
/// 看板导航显示名（仓库/库区共用）：抽屉只显示名称，故只声明 Name 一个字段——
/// 不复用 WmsWarehouseVo / WmsZonePageVo（它们是列表接口的共享 Vo，字段多且会随共享改动波及看板）。
/// </summary>
public class WmsLocationBoardRefVo
{
    /// <summary>名称（仓库名/库区名）</summary>
    public string Name { get; set; } = "";
}

/// <summary>看板巷道显示名：分组标题要「编码 + 名称」，故声明 Code + Name 两个字段（不复用 WmsAisleVo）</summary>
public class WmsLocationBoardAisleRefVo
{
    /// <summary>巷道编码（分组标题主键文本）</summary>
    public string Code { get; set; } = "";

    /// <summary>巷道名称（与编码相同时标题不重复拼接）</summary>
    public string Name { get; set; } = "";
}

/// <summary>
/// 看板托盘（容器）行：只声明卡片/抽屉/进度条消费的 6 个字段——
/// 不复用 WmsContainerVo（共享 Vo 含类型/载重/尺寸/状态等 22 个字段，看板既不显示也不需要）。
/// </summary>
public class WmsLocationBoardContainerVo
{
    /// <summary>容器Id（装载明细回填、发起结果核对用）</summary>
    public long Id { get; set; }

    /// <summary>托盘编码</summary>
    public string Code { get; set; } = "";

    /// <summary>容器名称</summary>
    public string Name { get; set; } = "";

    /// <summary>当前所在库位编码（台账冗余字段，卡片展示用）</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>上一库位编码（移库来源 pre_location_id，抽屉「上一库位」备注名称）</summary>
    public string PreLocationCode { get; set; } = "";

    /// <summary>当前装载量（进度条分子）</summary>
    public decimal? CurrentUnitQty { get; set; }

    /// <summary>最大装载量（进度条分母，0/NULL=不限）</summary>
    public decimal? MaxUnitQty { get; set; }
}

/// <summary>库位卡片上的进行中任务（操作类型 + 任务状态，供看板角标显示）</summary>
public class WmsLocationTaskVo
{
    /// <summary>任务Id（发起结果回显，供前端定位新建的待执行任务）</summary>
    public long TaskId { get; set; }

    /// <summary>任务号</summary>
    public string TaskNo { get; set; } = "";

    /// <summary>操作类型：In入库 / Out出库 / Move移库</summary>
    public string Direction { get; set; } = "";

    /// <summary>任务状态（WmsTaskStatusEnum：待处理/执行中/重新执行…）</summary>
    public int Status { get; set; }

    /// <summary>任务状态描述（待处理/执行中…）</summary>
    public string StatusText { get; set; } = "";

    /// <summary>物料数量</summary>
    public decimal Qty { get; set; }

    /// <summary>物料名称（任务明细物料，取不到为空）</summary>
    public string SkuName { get; set; } = "";

    /// <summary>
    /// 是否为「看板快捷出入库」发起建的单（关联出入库单据）。
    /// 纯设备任务、以及上架任务下发的库位设备任务（RelatedTaskId>0）均为 false。
    /// 看板已改为一步发起，本字段只作任务来源标识，不再驱动任何二次确认入口。
    /// </summary>
    public bool HasOrder { get; set; }
}

/// <summary>库位看板物料行（结构对齐库存台账一行：仓库+库位+物料+批次+容器）</summary>
public class WmsLocationBoardItemVo
{
    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>物料编码</summary>
    public string SkuCode { get; set; } = "";

    /// <summary>物料名称</summary>
    public string SkuName { get; set; } = "";

    /// <summary>单位</summary>
    public string Unit { get; set; } = "";

    /// <summary>批次号（无批次为空串）</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>容器编码（空串表示散件存放）</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>库存总数</summary>
    public decimal Qty { get; set; }

    /// <summary>冻结数量</summary>
    public decimal FrozenQty { get; set; }

    /// <summary>可用数量 = 总数 - 冻结数（与全局口径一致）</summary>
    public decimal AvailableQty => Qty - FrozenQty;
}

/// <summary>库位操作结果（出入库/移库/盘点/设备任务统一回显：单号、任务号、提示语）</summary>
public class WmsLocationOpResultVo
{
    /// <summary>任务Id（本次发起创建的待执行设备任务Id，仅作结果回显）</summary>
    public long TaskId { get; set; }

    /// <summary>生成的出入库单号（移库/盘点/纯设备任务为空串）</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>创建的设备任务号（未建设备任务为空串）</summary>
    public string TaskNo { get; set; } = "";

    /// <summary>结果提示（如「已入库 10 件并生成任务 T-…」）</summary>
    public string Message { get; set; } = "";
}

/// <summary>
/// 出入库一步发起返回：校验通过后已建单 + 建「待执行」设备任务，账未动；
/// 逐行数量与上限作为本次发起结果的回显，任务由「设备任务」页下发执行并统一结算。
/// </summary>
public class WmsLocationStartVo : WmsLocationOpResultVo
{
    /// <summary>本次出入库物料名称（多行以「、」连接；单行时仅一个名称）</summary>
    public string SkuName { get; set; } = "";

    /// <summary>本次填写的出入库总数量（多行合计）</summary>
    public decimal Qty { get; set; }

    /// <summary>允许的最大数量（出库=首个物料可用数；入库=容器剩余装载量；0=不限）</summary>
    public decimal MaxQty { get; set; }

    /// <summary>出库时=首个物料账面数量；入库时=容器当前装载量</summary>
    public decimal CurrentQty { get; set; }

    /// <summary>逐行回显（多规格：一行 = 一个物料的数量/上限），供发起结果核对</summary>
    public List<WmsLocationStartRowVo> Rows { get; set; } = new();
}

/// <summary>出入库发起结果明细行：多规格时每个物料一行，供发起结果逐行核对</summary>
public class WmsLocationStartRowVo
{
    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>物料名称</summary>
    public string SkuName { get; set; } = "";

    /// <summary>本行数量</summary>
    public decimal Qty { get; set; }

    /// <summary>本行允许上限（出库=该物料可用数；入库=容器剩余装载量；0=不限）</summary>
    public decimal MaxQty { get; set; }

    /// <summary>本行当前数量（出库=该物料账面数；入库=容器当前装载量）</summary>
    public decimal CurrentQty { get; set; }
}

/// <summary>兼容入口入参：按已创建的待执行任务收口（看板已改为一步发起，不再调用）</summary>
public class LocationConfirmInput
{
    /// <summary>库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>第一步创建的设备任务Id</summary>
    public long TaskId { get; set; }
}

/// <summary>库位快捷出入库入参：方向 + 明细行列表（多规格：一行一个物料）+ 托盘码/备注</summary>
public class LocationInOutInput
{
    /// <summary>库位Id（货入/出的库位）</summary>
    public long LocationId { get; set; }

    /// <summary>方向：In入库 / Out出库</summary>
    public string Direction { get; set; } = "In";

    /// <summary>
    /// 多规格明细行（优先取本列表）；为空时回退旧的单物料字段（SkuId/Qty/BatchNo），
    /// 服务层 NormalizeInOutRows 统一归一化，保证单行/多行一套校验逻辑。
    /// </summary>
    public List<LocationInOutDetailInput>? Details { get; set; }

    /// <summary>物料Id（单行兼容字段：Details 为空时生效）</summary>
    public long SkuId { get; set; }

    /// <summary>数量（单行兼容字段：Details 为空时生效，必须大于 0）</summary>
    public decimal Qty { get; set; }

    /// <summary>批次号（单行兼容字段：入库留空自动生成；出库留空取该物料库存的批次）</summary>
    public string? BatchNo { get; set; }

    /// <summary>容器编码（托盘码，入库时随账落库）</summary>
    public string? ContainerCode { get; set; }

    /// <summary>备注</summary>
    public string? Remark { get; set; }

    /// <summary>
    /// 双深前置移库目标库位Id：仅深位对应浅位有托盘时生效；
    /// 留空时由后端按「无托盘 + 深位对应浅位无托盘 + 深位优先」自动推荐。
    /// </summary>
    public long MoveTargetLocationId { get; set; }
}

/// <summary>快捷出入库明细行：多规格操作时一行 = 一个物料 + 数量 + 批次（单据/任务/确认三处共用）</summary>
public class LocationInOutDetailInput
{
    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>数量（必须大于 0）</summary>
    public decimal Qty { get; set; }

    /// <summary>批次号（入库留空自动生成；出库留空按库存唯一批次解析）</summary>
    public string? BatchNo { get; set; }
}

/// <summary>库位移库入参：把该库位上的库存（整托或指定物料）搬到目标库位</summary>
public class LocationMoveInput
{
    /// <summary>源库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>目标库位Id</summary>
    public long TargetLocationId { get; set; }

    /// <summary>物料Id（空=该库位/托盘上的全部库存行整体搬运）</summary>
    public long SkuId { get; set; }

    /// <summary>批次号（与 SkuId 同时传时只搬该批次；空=该物料全部批次）</summary>
    public string? BatchNo { get; set; }

    /// <summary>备注</summary>
    public string? Remark { get; set; }
}

/// <summary>库位盘点入参：按实盘数把该库位托盘上某物料的库存调整到位（同步总库存与容器装载量）</summary>
public class LocationCheckInput
{
    /// <summary>库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>实盘数量（调整目标值，不能为负）</summary>
    public decimal RealQty { get; set; }

    /// <summary>批次号（空=该物料在该库位上的唯一批次；多批次时必须指定）</summary>
    public string? BatchNo { get; set; }

    /// <summary>容器编码（默认取该库存行的容器）</summary>
    public string? ContainerCode { get; set; }

    /// <summary>备注</summary>
    public string? Remark { get; set; }
}

/// <summary>
/// 托盘直接出入库入参：只创建设备出入库任务（不建单、不动物货，等设备执行）。
/// 【纯托盘操作】不涉及物料/数量/批次——搬运对象是整托，物料账由设备回报后另行入/扣。
/// </summary>
public class LocationDeviceInOutInput
{
    /// <summary>库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>方向：In入库 / Out出库（入=托盘进该库位，出=托盘从该库位出）</summary>
    public string Direction { get; set; } = "In";

    /// <summary>容器编码（托盘码；入库必填=本次入位的托盘，出库留空自动取该库位上的托盘）</summary>
    public string? ContainerCode { get; set; }

    /// <summary>
    /// 双深前置移库目标库位Id：仅深位对应浅位有托盘时生效；
    /// 留空时由后端按「无托盘 + 深位对应浅位无托盘 + 深位优先」自动推荐。
    /// </summary>
    public long MoveTargetLocationId { get; set; }
}

/// <summary>移库目标库位查询入参：只传源库位，目标仓库范围由后端按源库位推导（保证只查当前仓库）</summary>
public class LocationMoveTargetInput
{
    /// <summary>源库位Id</summary>
    public long LocationId { get; set; }
}

/// <summary>
/// 移库库位下拉项（源/目标共用）：只放下拉展示需要的字段，
/// 目标库位规则与 Move 执行同一套校验（见 WmsLocationService.FilterMoveTargetsAsync）。
/// </summary>
public class LocationMoveTargetVo
{
    /// <summary>库位Id</summary>
    public long Id { get; set; }

    /// <summary>库位编码</summary>
    public string Code { get; set; } = "";

    /// <summary>库位名称</summary>
    public string? Name { get; set; }

    /// <summary>归属仓库名称（下拉展示，避免只显示编码看不出是哪个仓库）</summary>
    public string? WarehouseName { get; set; }

    /// <summary>巷道名称（下拉展示，现场按巷道找库位）</summary>
    public string? AisleName { get; set; }

    /// <summary>库区名称（下拉展示）</summary>
    public string? ZoneName { get; set; }

    /// <summary>库位类型（PALLET/BOX/FLOOR/PICK）</summary>
    public string? LocationType { get; set; }

    /// <summary>深度序号（1=前位/浅位，2=后位/深位；未设置为空）</summary>
    public int? DepthNo { get; set; }
}

/// <summary>库位出入库预检入参：看板在打开出入库/托盘设备弹窗时调用，只传库位与方向</summary>
public class LocationInOutPreflightInput
{
    /// <summary>库位Id（出入库操作的库位）</summary>
    public long LocationId { get; set; }

    /// <summary>方向：In入库 / Out出库（用于复用出入库方向统一校验）</summary>
    public string Direction { get; set; } = "In";
}

/// <summary>
/// 库位出入库预检结果：只有双深库位选中深位且对应浅位有托盘时才要求前置移库；
/// 前端据此展示浅位提示和可选移库目标，提交时把所选目标回传 MoveTargetLocationId。
/// </summary>
public class LocationInOutPreflightVo
{
    /// <summary>是否需要先整托移出浅位托盘</summary>
    public bool NeedMoveFrontPallet { get; set; }

    /// <summary>浅位库位Id（需要移库的源库位）</summary>
    public long? FrontLocationId { get; set; }

    /// <summary>浅位库位编码</summary>
    public string? FrontLocationCode { get; set; }

    /// <summary>浅位托盘编码</summary>
    public string? FrontPalletCode { get; set; }

    /// <summary>后端推荐移库目标（深位优先，前端可手动改选）</summary>
    public long? RecommendedMoveTargetId { get; set; }

    /// <summary>可选移库目标：无托盘、无散货；深位目标还要求对应浅位无托盘</summary>
    public List<LocationMoveTargetVo> MoveTargets { get; set; } = new();

    /// <summary>预检提示文案（无需前置移库时为空）</summary>
    public string Reason { get; set; } = "";
}
