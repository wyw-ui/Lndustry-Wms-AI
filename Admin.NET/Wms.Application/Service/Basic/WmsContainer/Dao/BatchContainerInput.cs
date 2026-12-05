namespace Wms.Application;

/// <summary>
/// 批量生成容器入参
/// 【数据源】以库位表现有数据为准：按下列条件过滤库位，逐库位生成一个对应容器。
///         容器编码 = CodePrefix + 库位编码；名称取库位名称（空则用库位编码）。
/// 【整批参数】类型 / 状态 / 载重 / 长宽高 / 备注应用到本批全部容器。
/// 【库位绑定】InLocation = true 时回写库位（LocationCode / CurrentLocationId），
///             false 时两者留空，容器不占用库位。
/// </summary>
public class BatchContainerInput
{
    /// <summary>仓库Id（可选，0=全部仓库的库位）</summary>
    public long WarehouseId { get; set; }

    /// <summary>巷道Id（可选，0=全部巷道）</summary>
    public long AisleId { get; set; }

    /// <summary>库区Id（可选，0=全部库区）</summary>
    public long ZoneId { get; set; }

    /// <summary>容器编码前缀（拼在库位编码前，如 TP_；可空=直接用库位编码）</summary>
    public string CodePrefix { get; set; } = "";

    /// <summary>容器类型（1托盘/2料箱/3周转箱/4铁笼，默认托盘）</summary>
    public WmsContainerTypeEnum ContainerType { get; set; } = WmsContainerTypeEnum.Pallet;

    /// <summary>额定载重（kg，应用到本批全部容器）</summary>
    public decimal LoadWeight { get; set; }

    /// <summary>容器状态（应用到本批全部容器，默认空闲）</summary>
    public WmsContainerStatusEnum Status { get; set; } = WmsContainerStatusEnum.Idle;

    /// <summary>容器长（mm，应用到本批全部容器；空=不设置）</summary>
    public decimal? ContainerLong { get; set; }

    /// <summary>容器宽（mm，应用到本批全部容器；空=不设置）</summary>
    public decimal? ContainerWide { get; set; }

    /// <summary>容器高（mm，应用到本批全部容器；空=不设置）</summary>
    public decimal? ContainerHeight { get; set; }

    /// <summary>
    /// 是否在对应库位：true=容器落在生成它的库位上（写 LocationCode + CurrentLocationId）；
    /// false=容器不占位，两者留空（与托盘出库解绑口径一致）。默认 true 兼容旧调用。
    /// </summary>
    public bool InLocation { get; set; } = true;

    /// <summary>备注（应用到本批全部容器）</summary>
    public string Remark { get; set; } = "";
}
