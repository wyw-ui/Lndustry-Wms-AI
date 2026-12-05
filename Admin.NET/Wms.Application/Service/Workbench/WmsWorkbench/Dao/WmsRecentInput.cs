namespace Wms.Application;

/// <summary>最近单据查询入参</summary>
public class WmsRecentInput
{
    /// <summary>类型：inbound=入库单 / outbound=出库订单 / history=库存流水</summary>
    public string Type { get; set; } = "inbound";
    /// <summary>仓库Id</summary>
    public long? WarehouseId { get; set; }
    /// <summary>返回条数</summary>
    public int Size { get; set; } = 8;
}
