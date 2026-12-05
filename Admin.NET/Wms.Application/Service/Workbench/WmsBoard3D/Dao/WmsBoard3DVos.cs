namespace Wms.Application;

// ============================================================================
// 立体库 3D 演示看板 Vo（/api/wmsBoard3D/state，匿名只读）
//
// 【脱敏约定】只返回建模与交互必需的结构坐标/状态码：
//   · 返回：仓库、巷道、库位编码与 Id（点击出入库要回传 Id）、行列层/前后深位、
//           托盘掩码、占位分档、任务方向/状态/坐标；
//   · 不返回：物料、批次、精确数量、订单号、客户、执行人、备注、TaskData、OPC 节点；
//   · 任务单号与托盘编码一律掩码，库位编码/Id 属交互必需不掩码。
// 【与库位看板 Vo 的关系】独立声明，不复用 WmsLocationBoardVo：
//   看板 Vo 含物料明细/数量/OPC 信号等敏感字段，且缺少双深位 DepthNo/DepthType。
// ============================================================================

/// <summary>立体库状态快照：一次请求返回仓库树 + 库位格子 + 在途任务，供 3D 页面建模与动画驱动</summary>
public class WmsBoard3DStateVo
{
    /// <summary>可切换的仓库列表（只含启用仓库）</summary>
    public List<WmsBoard3DWarehouseVo> Warehouses { get; set; } = new();

    /// <summary>当前仓库Id（未指定时取第一个启用仓库）</summary>
    public long WarehouseId { get; set; }

    /// <summary>当前仓库名称</summary>
    public string WarehouseName { get; set; } = "";

    /// <summary>当前仓库下的巷道（含平面坐标与货架尺寸）</summary>
    public List<WmsBoard3DAisleVo> Aisles { get; set; } = new();

    /// <summary>库位格子（含双深位深度、托盘、占位分档、任务角标）</summary>
    public List<WmsBoard3DCellVo> Cells { get; set; } = new();

    /// <summary>未终结的设备任务（动画数据源）</summary>
    public List<WmsBoard3DTaskVo> Tasks { get; set; } = new();

    /// <summary>服务端时间（前端校正轮询节奏用）</summary>
    public DateTime ServerTime { get; set; } = DateTime.Now;
}

/// <summary>仓库下拉项（不下发编码/联系人等主数据字段）</summary>
public class WmsBoard3DWarehouseVo
{
    public long Id { get; set; }
    public string Name { get; set; } = "";
}

/// <summary>巷道：平面坐标用于多巷道错位排布，MaxCol/MaxLayer 用于生成货架框架</summary>
public class WmsBoard3DAisleVo
{
    public long Id { get; set; }
    public string Code { get; set; } = "";
    public string Name { get; set; } = "";
    public int? RowNo { get; set; }
    public int? ColNo { get; set; }
    /// <summary>关联排号：该巷道可通过此排号找到同仓库另一条巷道，二者共享本巷道绑定的堆垛机</summary>
    public int? RelatedRowNo { get; set; }
    /// <summary>
    /// 绑定的堆垛机设备Id；null = 该巷道没有绑定设备。
    /// 未绑定设备的巷道仍然下发库位（3D 照常画货架/库位），只是不画堆垛机与巷道轨道。
    /// </summary>
    public long? StackerDeviceId { get; set; }
    public string StackerCode { get; set; } = "";
    public string StackerName { get; set; } = "";
    /// <summary>是否通过「关联排号」挂到该堆垛机（即隔壁巷道），前端可用于标注左右操作</summary>
    public bool IsRelatedRow { get; set; }
    public int MaxCol { get; set; }
    public int MaxLayer { get; set; }
    /// <summary>最大前后位：1=单深，2=含深位（3D 建模按它预留货架纵深）</summary>
    public int MaxDepth { get; set; } = 1;
    /// <summary>该巷道下已配置坐标的库位数量</summary>
    public int CellCount { get; set; }
    public bool HasDoubleDepth { get; set; }
    /// <summary>巷道长度（米，可选）：3D 按 Length/MaxCol 还原列间距，缺失回退默认值</summary>
    public decimal? Length { get; set; }
    /// <summary>巷道宽度（米，可选）：3D 用于还原两排货架之间的净宽，缺失回退默认值</summary>
    public decimal? Width { get; set; }
}

/// <summary>
/// 库位格子：RowNo/ColNo/LayerNo 为货架坐标，DepthNo=1 前位（靠巷道）、2 后位（远离巷道=深位）。
/// </summary>
public class WmsBoard3DCellVo
{
    public long Id { get; set; }
    public long AisleId { get; set; }
    public string Code { get; set; } = "";
    public int RowNo { get; set; }
    public int ColNo { get; set; }
    public int LayerNo { get; set; }
    /// <summary>前后位：1=前位（靠巷道），2=后位（深位，画在远离巷道的一侧）</summary>
    public int DepthNo { get; set; } = 1;
    /// <summary>是否双深位：1=双深, 2=单深</summary>
    public string DepthType { get; set; } = "2";
    public string LocationType { get; set; } = "";
    public string Status { get; set; } = "";
    public bool HasPallet { get; set; }
    /// <summary>
    /// 托盘上是否压着物料（3D 托盘层据此决定是否画货箱）：
    /// 有托盘但无装载明细 = 空托盘，只画木质托盘；HasPallet+HasCargo = 托盘+货箱。
    /// </summary>
    public bool HasCargo { get; set; }
    /// <summary>托盘编码掩码（真实编码不下发）</summary>
    public string PalletCode { get; set; } = "";
    /// <summary>占位分档：0空托盘 1少量 2半载 3满载（不返回精确数量）</summary>
    public int LoadLevel { get; set; }
    /// <summary>容器类型：1托盘 2料箱 3周转箱 4铁笼（仅 3D 建模用）</summary>
    public int ContainerType { get; set; }
    /// <summary>容器长(mm)：与容器管理同口径，前端按比例还原尺寸</summary>
    public decimal? ContainerLong { get; set; }
    /// <summary>容器宽(mm)</summary>
    public decimal? ContainerWide { get; set; }
    /// <summary>容器高(mm)</summary>
    public decimal? ContainerHeight { get; set; }
    public bool HasTask { get; set; }
    public long? TaskId { get; set; }
}

/// <summary>
/// 设备任务：动画按 Source/TargetLocationId 找格子，零点侧为 null/0（设备出入库口）。
/// 任务单号掩码，不下发任何物料/数量/单据信息。
/// </summary>
public class WmsBoard3DTaskVo
{
    public long Id { get; set; }
    public string TaskNo { get; set; } = "";
    /// <summary>操作类型：0入库 1出库 3移库</summary>
    public int OptType { get; set; }
    /// <summary>任务状态 0~7（WmsTaskStatusEnum）</summary>
    public int Status { get; set; }
    public string StatusText { get; set; } = "";
    public long AisleId { get; set; }
    public long? SourceLocationId { get; set; }
    public long? TargetLocationId { get; set; }
    /// <summary>前后位（入库=目标位，出库/移库=源位）</summary>
    public int DepthNo { get; set; } = 1;
    /// <summary>是否含零点（入库源位/出库目标位为设备零点）</summary>
    public bool IsZeroPoint { get; set; }
    /// <summary>设备协议坐标，供动画面板显示（X行/Y列/Z层，非 3D 世界坐标）</summary>
    public int SourceRowNo { get; set; }
    public int SourceColNo { get; set; }
    public int SourceLayerNo { get; set; }
    public int TargetRowNo { get; set; }
    public int TargetColNo { get; set; }
    public int TargetLayerNo { get; set; }

    /// <summary>
    /// 任务搬运托盘的装载分档：0空托盘 1少量 2半载 3满载。
    /// 由任务明细里的容器编码反查容器并聚合装载数量得出，只下发分档不下发托盘码/物料/数量，保持匿名快照脱敏口径。
    /// 堆垛机动画（真实在途 / 演示 / 轮询自动播放）统一按这个字段决定画不画货箱。
    /// </summary>
    public int LoadLevel { get; set; }
    /// <summary>任务托盘是否带物料（= LoadLevel > 0）</summary>
    public bool HasCargo { get; set; }
    /// <summary>容器类型：1托盘 2料箱 3周转箱 4铁笼（按真实外观绘制，0=未知按标准托盘兜底）</summary>
    public int ContainerType { get; set; }
    public decimal? ContainerLong { get; set; }
    public decimal? ContainerWide { get; set; }
    public decimal? ContainerHeight { get; set; }
}

/// <summary>
/// 配置体检结果：只返回问题清单，不返回物料/数量等业务明细。
/// Level=error 表示配置会导致库位/巷道无法正确建模；warn 表示能画但可能与现场不一致。
/// </summary>
public class WmsBoard3DConfigCheckVo
{
    public long WarehouseId { get; set; }
    public string WarehouseName { get; set; } = "";
    public List<WmsBoard3DConfigIssueVo> Issues { get; set; } = new();
}

/// <summary>配置体检单条问题</summary>
public class WmsBoard3DConfigIssueVo
{
    /// <summary>error / warn / ok</summary>
    public string Level { get; set; } = "warn";
    public string Title { get; set; } = "";
    public string Detail { get; set; } = "";
}
