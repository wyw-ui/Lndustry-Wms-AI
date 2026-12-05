namespace Wms.Application;

/// <summary>设备任务下发入参：Id 必填；入库托盘必须用户输入/选择，后端强校验</summary>
public class WmsTaskStartInput
{
    /// <summary>设备任务Id</summary>
    public long Id { get; set; }

    /// <summary>入库最终使用的托盘编码，用户输入/选择；后端强校验并写回任务明细</summary>
    public string? ContainerCode { get; set; }

    /// <summary>双深深位前置移库目标库位Id（空=取推荐首位）</summary>
    public long? MoveTargetLocationId { get; set; }
}

/// <summary>设备任务下发预检结果（弹框展示的唯一数据源）</summary>
public class WmsTaskStartPreflightVo
{
    public long TaskId { get; set; }
    public string TaskNo { get; set; } = "";

    /// <summary>任务配置仓库Id（下发弹框的托盘筛选范围）</summary>
    public long WarehouseId { get; set; }

    public WmsTaskOrderTypeEnum? OrderType { get; set; }
    public WmsTaskOptTypeEnum? OptType { get; set; }
    public WmsTaskStatusEnum? Status { get; set; }

    /// <summary>是否可直接下发</summary>
    public bool CanStart { get; set; }

    /// <summary>不可下发原因（等待前置任务、库位有托盘等）</summary>
    public string Reason { get; set; } = "";

    /// <summary>需要先处理当前托盘（托盘出库或双深深位前置移库）</summary>
    public bool NeedClearPallet { get; set; }

    /// <summary>需要整托移库（双深深位前位有托盘）</summary>
    public bool NeedMovePallet { get; set; }

    /// <summary>任务明细配置的托盘编码；前端默认带入，用户可修改/重新选择；明细为空时保持空</summary>
    public string DefaultContainerCode { get; set; } = "";

    /// <summary>目标库位编码（入库目标库位/移库移入库位/出库零点库位）</summary>
    public string? TargetLocationCode { get; set; }

    /// <summary>目标库位名称（出库为缓存库位/零点库位）</summary>
    public string? TargetLocationName { get; set; }

    /// <summary>目标库位深度（1浅位/2深位）</summary>
    public int? TargetDepthNo { get; set; }

    /// <summary>目标库位是否双深</summary>
    public bool IsDoubleDepth { get; set; }

    /// <summary>当前需要处理的托盘（出库托盘 / 目标库位当前托盘 / 双深前位托盘）</summary>
    public WmsTaskPalletVo? Pallet { get; set; }

    /// <summary>托盘内物料</summary>
    public List<WmsTaskMaterialVo> PalletMaterials { get; set; } = new();

    /// <summary>任务要作业物料（出库/入库明细）</summary>
    public List<WmsTaskMaterialVo> Materials { get; set; } = new();

    /// <summary>双深深位前置移库的推荐目标库位（深位优先）</summary>
    public List<WmsTaskMoveTargetVo> MoveTargets { get; set; } = new();
}

/// <summary>下发弹框托盘信息</summary>
public class WmsTaskPalletVo
{
    public long Id { get; set; }
    public string Code { get; set; } = "";
    public string? LocationCode { get; set; }
    public bool InLocation { get; set; }
    public WmsContainerStatusEnum Status { get; set; }
    public WmsContainerTypeEnum ContainerType { get; set; }
    public decimal? CurrentUnitQty { get; set; }
    public decimal? MaxUnitQty { get; set; }
}

/// <summary>下发弹框物料行（托盘物料 / 任务物料共用）</summary>
public class WmsTaskMaterialVo
{
    public long SkuId { get; set; }
    public string SkuCode { get; set; } = "";
    public string SkuName { get; set; } = "";
    public string SpecDesc { get; set; } = "";
    public string BatchNo { get; set; } = "";
    public decimal Qty { get; set; }
    public decimal LockedQty { get; set; }
    public decimal AvailableQty { get; set; }
}

/// <summary>前置移库目标库位</summary>
public class WmsTaskMoveTargetVo
{
    public long LocationId { get; set; }
    public string Code { get; set; } = "";
    public string Name { get; set; } = "";
    public int? DepthNo { get; set; }
}

/// <summary>创建前置托盘出库/移库任务结果</summary>
public class WmsTaskClearPalletResultVo
{
    public long ClearTaskId { get; set; }
    public string TaskNo { get; set; } = "";
    public string Message { get; set; } = "";
}
