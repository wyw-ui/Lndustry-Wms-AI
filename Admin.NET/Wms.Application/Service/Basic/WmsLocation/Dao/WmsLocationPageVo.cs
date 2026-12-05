namespace Wms.Application;

/// <summary>
/// WmsLocation 扩展 Vo —— 继承实体同构的 <see cref="WmsLocationVo"/>，只补充【关联对象】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsLocationPageVo : WmsLocationVo
{
    /// <summary>所属仓库（导航，列表带出仓库名，不落库）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    /// <summary>所属巷道（导航，列表带出巷道编码/名称，不落库）</summary>
    public WmsAisleVo? Aisle { get; set; }

    /// <summary>所属库区（导航，列表带出库区名，不落库；未划分库区时为 null）</summary>
    public WmsZonePageVo? Zone { get; set; }

    /// <summary>库位上是否有托盘（口径：wms_container.current_location_id 指向该库位；分页列表按当前页批量回填）</summary>
    public bool HasPallet { get; set; }

    /// <summary>库位上的托盘编码（无托盘为空；分页列表按当前页批量回填）</summary>
    public string PalletCode { get; set; } = "";
}
