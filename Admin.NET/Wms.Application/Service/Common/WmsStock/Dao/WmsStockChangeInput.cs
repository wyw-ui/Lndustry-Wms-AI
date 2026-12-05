namespace Wms.Application;

/// <summary>库存变动入参（入库/出库/冻结/解冻/损益通用）</summary>
public record WmsStockChangeInput
{
    /// <summary>仓库Id</summary>
    public long WarehouseId { get; init; }
    /// <summary>库位Id</summary>
    public long LocationId { get; init; }
    /// <summary>物料Id</summary>
    public long SkuId { get; init; }
    /// <summary>批次号（无批次传空串）</summary>
    public string BatchNo { get; init; } = "";
    /// <summary>容器编码（散件传空串）</summary>
    public string ContainerCode { get; init; } = "";
    /// <summary>变动数量（正数）</summary>
    public decimal Qty { get; init; }
    /// <summary>库存流水类型</summary>
    public WmsStockOperTypeEnum OperType { get; init; }
    /// <summary>来源单据类型说明（如「入库单」）</summary>
    public string BizType { get; init; }
    /// <summary>来源单据Id</summary>
    public long? BizId { get; init; }
    /// <summary>来源单号</summary>
    public string BizNo { get; init; }
    /// <summary>备注</summary>
    public string Remark { get; init; }
}
