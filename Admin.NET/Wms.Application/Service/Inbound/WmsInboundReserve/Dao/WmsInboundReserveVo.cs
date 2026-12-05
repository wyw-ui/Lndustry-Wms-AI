namespace Wms.Application;

/// <summary>
/// WmsInboundReserveVo —— WmsInboundReserve 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsInboundReserveVo
{

    /// <summary>入库预约单号（RKYY202610200001）</summary>
    public string OrderNo { get; set; } = "";

    /// <summary>入库类型（采购/退货/调拨/归还/生产/其他）</summary>
    public WmsInboundTypeEnum Type { get; set; } = WmsInboundTypeEnum.Purchase;

    /// <summary>来源方Id（采购=供应商、退货=客户、调拨=源仓库…统一落到往来单位）</summary>
    public long? MerchantId { get; set; }

    /// <summary>来源方名称（冗余保存，避免往来单位改名后历史单据显示变化）</summary>
    public string MerchantName { get; set; } = "";

    /// <summary>关联单据号（采购订单号/退货单号等，来自上游 ERP/MES）</summary>
    public string SourceOrderNo { get; set; } = "";

    /// <summary>预计到货时间</summary>
    public DateTime? ExpectTime { get; set; }

    /// <summary>收货仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>优先级（高/中/低）</summary>
    public WmsPriorityEnum Priority { get; set; } = WmsPriorityEnum.Medium;

    /// <summary>是否需要质检（转入库单时随单传递；默认需要质检）</summary>
    public bool NeedQc { get; set; } = true;

    /// <summary>状态（待审核→已通过→已转入库单 / 已驳回 / 已取消）</summary>
    public WmsInboundReserveStatusEnum Status { get; set; } = WmsInboundReserveStatusEnum.Pending;

    /// <summary>驳回/取消原因</summary>
    public string CancelReason { get; set; } = "";

    /// <summary>备注</summary>
    public string Remark { get; set; } = "";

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
