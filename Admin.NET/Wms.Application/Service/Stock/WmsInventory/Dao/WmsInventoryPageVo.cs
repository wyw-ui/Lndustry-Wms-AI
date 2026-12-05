namespace Wms.Application;

/// <summary>
/// WmsInventory 扩展 Vo —— 继承实体同构的 <see cref="WmsInventoryVo"/>，只补充【关联对象 / 库存预警】字段
/// 说明：Vo 与实体表字段一一对应；实体导航（单个关联对象 / 明细列表）不是表字段，
///       按「实体没有的字段用继承添加」约定提取到本扩展 Vo，基类字段全部复用、不重复声明。
/// </summary>
public class WmsInventoryPageVo : WmsInventoryVo
{
    /// <summary>物料（导航，台账带出编码/名称/单位）</summary>
    public WmsItemSkuPageVo? Sku { get; set; }

    /// <summary>所属仓库（导航，台账带出归属仓库名）</summary>
    public WmsWarehouseVo? Warehouse { get; set; }

    // ===== 库存预警（按「仓库 + 物料」合计后计算，运行期字段，非表列） =====

    /// <summary>该仓库该物料的最低库存预警值（未配置为空）</summary>
    public decimal? MinStock { get; set; }

    /// <summary>该仓库该物料的最高库存预警值（未配置为空）</summary>
    public decimal? MaxStock { get; set; }

    /// <summary>该仓库该物料各批次合计库存总数（实物 = SUM(Qty)，Qty 已是实物口径）</summary>
    public decimal SkuStockQty { get; set; }

    /// <summary>该仓库该物料各批次合计可用库存（Qty - 锁定 - 冻结）</summary>
    public decimal SkuAvailableQty { get; set; }

    /// <summary>预警配置是否启用（未配置或已停用均为 false）</summary>
    public bool WarningEnabled { get; set; }

    /// <summary>预警级别（0正常 1低于最低 2超过最高；未配置/停用为正常）</summary>
    public WmsStockWarningLevelEnum WarningLevel { get; set; } = WmsStockWarningLevelEnum.None;
}
