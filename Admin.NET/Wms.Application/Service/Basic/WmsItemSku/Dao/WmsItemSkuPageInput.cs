namespace Wms.Application;

/// <summary>物料分页入参（Status 自带：框架 StatusEnum，勿放基类，见 WmsPageInput 注释）</summary>
public class WmsItemSkuPageInput : WmsPageInput
{
    /// <summary>物料分类Id（左树右表页面：点击的分类节点）</summary>
    public long? CategoryId { get; set; }

    /// <summary>
    /// 是否连同子分类一起查询（仅当 CategoryId > 0 时生效）
    /// 说明：合并页已改为「只显示当前分类自己的物料」（精确过滤，不传本参数）；
    ///       本参数作为按子树汇总的通用查询能力预留（如父分类汇总统计、子树导出等场景可直接启用）
    /// </summary>
    public bool IncludeChildren { get; set; }

    /// <summary>品牌Id</summary>
    public long? BrandId { get; set; }

    /// <summary>状态（启用/停用）</summary>
    public StatusEnum? Status { get; set; }
}
