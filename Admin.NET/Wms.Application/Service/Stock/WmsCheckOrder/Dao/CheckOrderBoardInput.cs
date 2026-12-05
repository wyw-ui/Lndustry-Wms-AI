namespace Wms.Application;

/// <summary>
/// 库位看板快捷盘点入参：一次提交该库位本次盘点的全部物料行，
/// 后端一次完成「建单 → 开始 → 录实盘 → 差异入账」，生成一张已完成的盘点单据留痕。
/// </summary>
public class CheckOrderBoardInput
{
    /// <summary>库位Id（看板当前卡片）</summary>
    public long LocationId { get; set; }

    /// <summary>盘点名称（留空自动生成：库位编码 + 盘点）</summary>
    public string? Name { get; set; }

    /// <summary>盘点行（物料 + 批次 + 实盘数；账面数由后端按当前装载明细快照）</summary>
    public List<CheckOrderBoardRow> Rows { get; set; } = new();
}

/// <summary>库位看板盘点单行</summary>
public class CheckOrderBoardRow
{
    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>批次号（空 = 该库位此物料唯一批次）</summary>
    public string? BatchNo { get; set; }

    /// <summary>容器编码（盘盈行用于定位/补建装载明细，空则取库位上当前托盘）</summary>
    public string? ContainerCode { get; set; }

    /// <summary>实盘数量（与账面一致 = 账实相符，不产生差异流水）</summary>
    public decimal RealQty { get; set; }
}
