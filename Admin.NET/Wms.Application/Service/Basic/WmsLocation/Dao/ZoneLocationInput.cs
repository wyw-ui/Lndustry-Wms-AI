namespace Wms.Application;

/// <summary>
/// 库区库位候选查询入参（库区详情 →「添加库位」弹框）：
/// 只列该库区所属仓库下、尚未归入本库区的库位，支持关键字过滤与分页。
/// </summary>
public class ZoneLocationCandidateInput : WmsPageInput
{
    /// <summary>目标库区Id（必填：用于限定所属仓库，并排除已属于本库区的库位）</summary>
    public long ZoneId { get; set; }
}

/// <summary>添加库位到库区入参：只改 zone_id，不动库位其他信息</summary>
public class AssignZoneInput
{
    /// <summary>目标库区Id</summary>
    public long ZoneId { get; set; }

    /// <summary>要加入库区的库位Id集合</summary>
    public List<long> LocationIds { get; set; } = new();
}

/// <summary>从库区移除库位入参：zone_id 置空（库位本身保留）</summary>
public class RemoveZoneInput
{
    /// <summary>库区Id</summary>
    public long ZoneId { get; set; }

    /// <summary>要移出库区的库位Id集合</summary>
    public List<long> LocationIds { get; set; } = new();
}
