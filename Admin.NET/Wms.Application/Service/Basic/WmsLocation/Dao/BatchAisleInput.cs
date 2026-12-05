namespace Wms.Application;

/// <summary>批量生成库位——单个巷道行（嵌套于 <see cref="BatchLocationInput.Aisles"/>，一类一文件抽离）</summary>
public class BatchAisleInput
{
    /// <summary>巷道Id（必填，须属于所选仓库；库位行号与编码首段自动取该巷道的 row_no）</summary>
    public long AisleId { get; set; }
}
