namespace Wms.Application;

/// <summary>
/// 新增盘点单入参：按「盘点范围 + 物料规格」生成盘点明细（wms_check_order_detail）。
/// 范围三选一：全仓（仓库下全部库位）/ 库区（库区下库位）/ 库位（仓库下手工多选）；
/// 物料规格（SkuIds）为公共过滤条件，不传 = 范围内全部规格。
/// </summary>
public class WmsCheckOrderAddInput
{
    /// <summary>盘点名称</summary>
    public string Name { get; set; } = "";

    /// <summary>仓库Id（范围归属基准，所有范围都必须落在该仓库内）</summary>
    public long WarehouseId { get; set; }

    /// <summary>盘点范围（见 WmsCheckScopeEnum：1全仓 2库区 3库位）</summary>
    public WmsCheckScopeEnum Scope { get; set; } = WmsCheckScopeEnum.Whole;

    /// <summary>库区Id（Scope=Zone 必填）</summary>
    public long? ZoneId { get; set; }

    /// <summary>库位Id集合（Scope=Location 必填，仓库下手动多选）</summary>
    public List<long>? LocationIds { get; set; }

    /// <summary>物料规格（SkuId）集合，空 = 范围内全部规格</summary>
    public List<long>? SkuIds { get; set; }

    /// <summary>备注</summary>
    public string Remark { get; set; } = "";
}
