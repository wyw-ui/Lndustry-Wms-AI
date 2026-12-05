namespace Wms.Application;

// ============================================================================
// 立体库 3D 页面「库位看板」操作入参
//   与 WmsLocationBoardVo 的分工：
//   · 查询详情直接复用 WmsLocationBoardVo（库位 + 托盘 + 物料行 + 进行中任务）；
//   · 本文件声明「创建任务 / 修改完成 / 盘点」的统一入参，避免前端把
//     deviceInOut / move / check 三套不同结构的入参各拼一遍。
// ============================================================================

/// <summary>
/// 立体库 3D 页面统一操作入参：
///   OptType=In/Out → 走库位看板的「托盘直接出入库」（只建设备任务，不建单、不动库存账）；
///   OptType=Move   → 走库位看板移库（校验目标库位/双深阻挡，创建待处理移库任务）；
///   盘点不走 CreateTask，调用 CheckQuantity → 委托库位看板 Check（写盘盈/盘亏库存流水）。
/// 后端不重复实现业务规则，全部委托 WmsLocationService 的既有看板方法，
/// 保证 3D 页面与后台「库位看板」的任务、校验、台账与流水口径完全一致。
/// </summary>
public class WmsRack3DOperationInput
{
    /// <summary>操作库位Id（入库=目标位，出库/移库/盘点=源位）</summary>
    public long LocationId { get; set; }

    /// <summary>移库目标库位Id（仅 OptType=Move 使用）</summary>
    public long TargetLocationId { get; set; }

    /// <summary>操作类型：In入库 / Out出库 / Move移库（盘点走 CheckQuantity 独立入口）</summary>
    public string OptType { get; set; } = "In";

    /// <summary>托盘编码（入库必填；出库留空自动取库位上托盘）</summary>
    public string? ContainerCode { get; set; }

    /// <summary>盘点物料Id（仅 CheckQuantity 使用）</summary>
    public long SkuId { get; set; }

    /// <summary>盘点实盘数量（仅 CheckQuantity 使用）</summary>
    public decimal Qty { get; set; }

    /// <summary>批次号（盘点多批次时必填；移库可留空=整托）</summary>
    public string? BatchNo { get; set; }

    /// <summary>备注</summary>
    public string? Remark { get; set; }
}

/// <summary>
/// 登录只读：按容器编码返回外观与装载分档，供 3D 入库动画按真实托盘/料箱绘制。
/// 附带装载物料行：演示模式入库不写库，页面需要这份明细同步右侧看板，
/// 避免「3D 画了货箱、看板却显示空托盘」。不返回精确业务单据。
/// </summary>
public class WmsRack3DContainerVo
{
    public string Code { get; set; } = "";
    /// <summary>容器类型：1托盘 2料箱 3周转箱 4铁笼</summary>
    public int ContainerType { get; set; }
    /// <summary>长(mm)</summary>
    public decimal? ContainerLong { get; set; }
    /// <summary>宽(mm)</summary>
    public decimal? ContainerWide { get; set; }
    /// <summary>高(mm)</summary>
    public decimal? ContainerHeight { get; set; }
    /// <summary>装载分档：0空托盘 1少量 2半载 3满载</summary>
    public int LoadLevel { get; set; }
    public bool HasCargo { get; set; }
    /// <summary>托盘上的物料明细（排除已清空行、只含数量大于 0 的行）</summary>
    public List<WmsRack3DContainerItemVo> Items { get; set; } = new();
}

/// <summary>容器装载物料行（与库位看板 items 同口径，字段精简后供 3D 页面展示）</summary>
public class WmsRack3DContainerItemVo
{
    public long SkuId { get; set; }
    public string SkuCode { get; set; } = "";
    public string SkuName { get; set; } = "";
    public string Unit { get; set; } = "";
    public string BatchNo { get; set; } = "";
    public decimal Qty { get; set; }
    public string ContainerCode { get; set; } = "";
}
