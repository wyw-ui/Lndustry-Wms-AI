namespace Wms.Application;

/// <summary>
/// WmsWaveOrderVo —— 波次-订单关联的返回视图对象（Response VO：与表字段一一对应，由 Mapster Adapt 映射）
/// </summary>
public class WmsWaveOrderVo
{
    /// <summary>波次Id</summary>
    public long WaveId { get; set; }

    /// <summary>出库单Id（与 wms_outbound_order.id 同为 long）</summary>
    public long OutboundOrderId { get; set; }

    /// <summary>分播墙格口号（可空）</summary>
    public int? SortPosition { get; set; }

    /// <summary>状态：1已到货 2已拣选 3已分类 4已打包 5已取消</summary>
    public WmsWaveOrderStatusEnum Status { get; set; } = WmsWaveOrderStatusEnum.Arrived;

    // ===== 审计字段（与 EntityBase 对齐，保证前端既有字段不变） =====

    /// <summary>主键Id</summary>
    public long Id { get; set; }

    /// <summary>创建时间</summary>
    public DateTime CreateTime { get; set; }

    /// <summary>更新时间</summary>
    public DateTime? UpdateTime { get; set; }

    /// <summary>创建者Id</summary>
    public long? CreateUserId { get; set; }

    /// <summary>创建者姓名</summary>
    public string? CreateUserName { get; set; }

    /// <summary>修改者Id</summary>
    public long? UpdateUserId { get; set; }

    /// <summary>修改者姓名</summary>
    public string? UpdateUserName { get; set; }
}
