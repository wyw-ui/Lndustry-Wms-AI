namespace Wms.Application;

/// <summary>工作台待办单据查询入参</summary>
public class WmsTodoInput
{
    /// <summary>仓库Id（0 = 全部仓库）</summary>
    public long WarehouseId { get; set; }
    /// <summary>返回条数（默认 8，最大 50）</summary>
    public int Size { get; set; } = 8;
}
