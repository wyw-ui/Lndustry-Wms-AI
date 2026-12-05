namespace Wms.Application;

/// <summary>移库入参</summary>
public record WmsStockMoveInput
{
    /// <summary>仓库Id</summary>
    public long WarehouseId { get; init; }
    /// <summary>源库位Id</summary>
    public long FromLocationId { get; init; }
    /// <summary>源库位编码（写流水备注用）</summary>
    public string FromLocationCode { get; init; } = "";
    /// <summary>目标库位Id</summary>
    public long ToLocationId { get; init; }
    /// <summary>目标库位编码</summary>
    public string ToLocationCode { get; init; } = "";
    /// <summary>物料Id</summary>
    public long SkuId { get; init; }
    /// <summary>批次号</summary>
    public string BatchNo { get; init; } = "";
    /// <summary>容器编码</summary>
    public string ContainerCode { get; init; } = "";
    /// <summary>移动数量</summary>
    public decimal Qty { get; init; }
    /// <summary>来源单据类型</summary>
    public string BizType { get; init; }
    /// <summary>来源单据Id</summary>
    public long? BizId { get; init; }
    /// <summary>来源单号</summary>
    public string BizNo { get; init; }
}
