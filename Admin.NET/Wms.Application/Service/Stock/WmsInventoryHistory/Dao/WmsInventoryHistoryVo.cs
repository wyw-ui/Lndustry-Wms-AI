namespace Wms.Application;

/// <summary>
/// 库存流水 Vo —— 与实体 <see cref="WmsInventoryHistory"/> 一一对应（§5.6 Vo 约定：标量同构 + 审计字段 + 导航转嵌套）
/// 说明：Vo 与实体对应；列表页的联表展示列（物料编码/名称、规格、仓库名）实体上没有，
///       由继承本类的 <see cref="WmsInventoryHistoryPageVo"/> 扩展 —— 扩展靠继承，不复制字段。
/// </summary>
public class WmsInventoryHistoryVo
{
    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>库位Id</summary>
    public long LocationId { get; set; }

    /// <summary>库位编码（冗余）</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>容器编码</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>操作类型（采购入库/销售出库/移库/盘盈…）</summary>
    public WmsStockOperTypeEnum OperType { get; set; }

    /// <summary>方向（可用库存增加=入库，减少=出库）</summary>
    public WmsDirectionEnum Direction { get; set; }

    /// <summary>库存总数变化量</summary>
    public decimal ChangeQty { get; set; }

    /// <summary>冻结数变化量</summary>
    public decimal ChangeFrozenQty { get; set; }

    /// <summary>变动前总数</summary>
    public decimal BeforeQty { get; set; }

    /// <summary>变动后总数</summary>
    public decimal AfterQty { get; set; }

    /// <summary>变动后冻结数</summary>
    public decimal AfterFrozenQty { get; set; }

    /// <summary>来源单据类型（入库单/出库订单/操作单/盘点单…中文说明）</summary>
    public string BizType { get; set; } = "";

    /// <summary>来源单据Id</summary>
    public long? BizId { get; set; }

    /// <summary>来源单号</summary>
    public string BizNo { get; set; } = "";

    /// <summary>备注（移库时记录目标库位，便于追溯）</summary>
    public string Remark { get; set; } = "";

    // ===== 审计字段（框架 EntityBase 继承所得，Vo 按约定显式声明，不含 IsDelete/DeleteTime）=====

    /// <summary>主键Id</summary>
    public long Id { get; set; }

    /// <summary>创建时间</summary>
    public DateTime CreateTime { get; set; }

    /// <summary>更新时间</summary>
    public DateTime? UpdateTime { get; set; }

    /// <summary>创建人Id</summary>
    public long? CreateUserId { get; set; }

    /// <summary>创建人姓名</summary>
    public string? CreateUserName { get; set; }

    /// <summary>更新人Id</summary>
    public long? UpdateUserId { get; set; }

    /// <summary>更新人姓名</summary>
    public string? UpdateUserName { get; set; }

    // ===== 导航转嵌套 Vo =====
}
