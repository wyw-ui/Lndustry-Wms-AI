namespace Wms.Application;

/// <summary>
/// 复核包装单（原型：出库管理 → 复核包装）
/// 业务位置：拣货完成后的最后一道关卡，核对数量并录入打包信息，确认后订单置为已出库。
/// 一张拣货任务对应一张复核单（一订单 → 一拣货任务 → 一复核包装单，1:1:1），
/// 复核明细直接看 WmsOutboundOrderDetail，故不单独建明细表。
/// 流程：拣货任务完成后人工确认生成(待复核) →(开始复核) 复核中 →(录入打包 + 确认正式出库) 已出库
/// </summary>
[Tenant(WmsConst.DbConfigId)][SugarTable("WmsRecheckOrder", "WMS复核包装单")]
[SugarIndex("index_{table}_N", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
public class WmsRecheckOrder : EntityBaseDel
{
    /// <summary>复核单号</summary>
    [SugarColumn(ColumnDescription = "复核单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>出库订单Id</summary>
    [SugarColumn(ColumnDescription = "出库订单Id")]
    public long OutboundOrderId { get; set; }

    /// <summary>出库订单号（冗余）</summary>
    [SugarColumn(ColumnDescription = "出库订单", Length = 32)]
    [MaxLength(32)]
    public string OutboundOrderNo { get; set; } = "";

    /// <summary>仓库Id</summary>
    [SugarColumn(ColumnDescription = "仓库Id")]
    public long WarehouseId { get; set; }

    /// <summary>仓库（导航）</summary>
    [SugarColumn(IsIgnore = true)]
    [Navigate(NavigateType.ManyToOne, nameof(WarehouseId))]
    public virtual WmsWarehouse Warehouse { get; set; }

    /// <summary>复核员用户Id</summary>
    [SugarColumn(ColumnDescription = "复核员Id", IsNullable = true)]
    public long? CheckerUserId { get; set; }

    /// <summary>复核员姓名</summary>
    [SugarColumn(ColumnDescription = "复核员姓名T", Length = 32)]
    [MaxLength(32)]
    public string CheckerUserName { get; set; } = "";

    /// <summary>包裹数量（录入打包信息）</summary>
    [SugarColumn(ColumnDescription = "包裹数量")]
    public int PackageCount { get; set; }

    /// <summary>总重量(kg)</summary>
    [SugarColumn(ColumnDescription = "总重量T", Length = 18, DecimalDigits = 4)]
    public decimal TotalWeight { get; set; }

    /// <summary>物流方式（快递/自提/专线…自由文本，后续可抽成字典）</summary>
    [SugarColumn(ColumnDescription = "物流方式", Length = 64)]
    [MaxLength(64)]
    public string ExpressType { get; set; } = "";

    /// <summary>物流单号</summary>
    [SugarColumn(ColumnDescription = "物流单号", Length = 64)]
    [MaxLength(64)]
    public string ExpressNo { get; set; } = "";

    /// <summary>状态</summary>
    [SugarColumn(ColumnDescription = "状态：1待复核 2复核中 9已出库 0已取消")]
    public WmsRecheckStatusEnum Status { get; set; } = WmsRecheckStatusEnum.Waiting;

    /// <summary>出库时间（确认正式出库）</summary>
    [SugarColumn(ColumnDescription = "出库时间", IsNullable = true)]
    public DateTime? ShipTime { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 256)]
    [MaxLength(256)]
    public string Remark { get; set; } = "";

    /// <summary>所属出库订单（导航，复核详情页需要同时看到订单与明细，不落库）</summary>
    [SugarColumn(IsIgnore = true)]
    public virtual WmsOutboundOrder OutboundOrder { get; set; }
}
