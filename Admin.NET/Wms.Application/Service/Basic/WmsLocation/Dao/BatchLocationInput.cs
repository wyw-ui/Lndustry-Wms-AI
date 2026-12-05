namespace Wms.Application;

/// <summary>
/// 批量生成库位入参
/// 【交互】同一批可选多个巷道（同一仓库），公共参数（列数/层数/库位类型等）只填一份，
///         每个巷道各自生成一套库位，巷道行内需已设置排号 row_no。
/// 【生成方式】只保留「列层矩阵」（编码 = 排号-列-层，行号取巷道表 row_no）——
///         原 seq 序号模式（前缀 + 起止序号）已按需求从弹框与本入参中一并移除。
/// </summary>
public class BatchLocationInput
{
    /// <summary>仓库Id（所有巷道必须同属该仓库）</summary>
    public long WarehouseId { get; set; }

    /// <summary>库区Id（可选，NULL 表示未划分库区，应用到本批全部库位）</summary>
    public long? ZoneId { get; set; }

    /// <summary>要生成的巷道列表（至少一行，每行一个巷道，排号自动取该巷道 row_no）</summary>
    public List<BatchAisleInput> Aisles { get; set; } = new();

    // ===== 矩阵参数：编码 = 巷道排号-列-层（行号取巷道表 row_no） =====

    /// <summary>列数（1~100）</summary>
    public int ColCount { get; set; } = 3;

    /// <summary>层数（1~100）</summary>
    public int LayerCount { get; set; } = 2;

    /// <summary>深度类型：1=双深（每个行列层生成前/后两个库位，编码尾缀 -1/-2）/ 2=单深（默认）</summary>
    public string DepthType { get; set; } = "2";

    // ===== 本批库位公共属性 =====

    /// <summary>库位类型（PALLET/BOX/FLOOR/PICK 字符串契约值，默认托盘位）</summary>
    public string LocationType { get; set; } = WmsLocationType.Pallet;

    /// <summary>最大承重（kg，可选）</summary>
    public decimal? MaxWeight { get; set; }

    /// <summary>最大容积（m³，可选）</summary>
    public decimal? MaxVolume { get; set; }

    /// <summary>备注（应用到本批全部库位）</summary>
    public string Remark { get; set; } = "";
}
// 巷道行入参 BatchAisleInput 按「一类一文件」约定抽离到同目录 BatchAisleInput.cs
