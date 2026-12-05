﻿namespace Wms.Application;

/// <summary>
/// WmsInventoryVo —— WmsInventory 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsInventoryVo
{

    /// <summary>仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次号（无批次业务统一存空串，保证唯一索引可用）</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>库存总数（实物在库总数 = SUM(装载数量)，不扣锁定）</summary>
    public decimal Qty { get; set; }

    /// <summary>出库锁定量（出库单审核通过即锁定、作废释放、出库完成随实物结算扣减）</summary>
    public decimal LockedQty { get; set; }

    /// <summary>实物总数（= Qty，计算列，不落库；保留字段兼容既有前端展示）</summary>
    public decimal OnHandQty => Qty;

    /// <summary>冻结数量（质检不合格/待处理时占用，不参与拣货）</summary>
    public decimal FrozenQty { get; set; }

    /// <summary>最近入库时间</summary>
    public DateTime? LastInTime { get; set; }

    /// <summary>最近出库时间</summary>
    public DateTime? LastOutTime { get; set; }

    /// <summary>可用数量 = Qty - LockedQty - FrozenQty（计算列，不落库；前后端都用这个口径）</summary>
    public decimal AvailableQty => Qty - LockedQty - FrozenQty;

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
