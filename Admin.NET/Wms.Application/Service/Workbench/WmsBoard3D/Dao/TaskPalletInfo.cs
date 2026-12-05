namespace Wms.Application;

/// <summary>
/// 任务托盘信息（3D 看板内部数据载体）：由任务明细容器码反查容器、聚合装载量得出。
/// 只承载建模所需的装载分档与容器外观，不含物料/批次/精确数量，保持匿名快照脱敏口径。
/// 分档与容器外观口径与 <see cref="WmsBoard3DCellVo"/> / <see cref="WmsBoard3DTaskVo"/> 一致。
/// </summary>
public sealed class TaskPalletInfo
{
    /// <summary>装载分档：0空托盘 1少量 2半载 3满载</summary>
    public int LoadLevel { get; set; }

    /// <summary>托盘是否带物料（= LoadLevel > 0）</summary>
    public bool HasCargo { get; set; }

    /// <summary>容器类型：1托盘 2料箱 3周转箱 4铁笼（0=未知）</summary>
    public int ContainerType { get; set; }

    /// <summary>容器长(mm)</summary>
    public decimal? ContainerLong { get; set; }

    /// <summary>容器宽(mm)</summary>
    public decimal? ContainerWide { get; set; }

    /// <summary>容器高(mm)</summary>
    public decimal? ContainerHeight { get; set; }
}
