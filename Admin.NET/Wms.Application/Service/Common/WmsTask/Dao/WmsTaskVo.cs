namespace Wms.Application;

// 说明：分页入参已按「Input 结尾放 Dao、一类一文件」约定抽离到 WmsTaskPageInput.cs，
//       本文件只保留输出侧 VO（明细 VO + 单头 VO）。

/// <summary>统一任务明细 VO（列表/详情行）</summary>
public class WmsTaskDetailVo
{
    /// <summary>明细Id</summary>
    public long Id { get; set; }

    /// <summary>所属任务Id</summary>
    public long TaskId { get; set; }

    /// <summary>物料Id</summary>
    public long SkuId { get; set; }

    /// <summary>物料编码</summary>
    public string SkuCode { get; set; } = "";

    /// <summary>物料名称</summary>
    public string SkuName { get; set; } = "";

    /// <summary>规格描述</summary>
    public string? SpecDesc { get; set; }

    /// <summary>批次号</summary>
    public string BatchNo { get; set; } = "";

    /// <summary>容器编码</summary>
    public string ContainerCode { get; set; } = "";

    /// <summary>作业库位Id</summary>
    public long? LocationId { get; set; }

    /// <summary>作业库位编码</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>目标库位Id</summary>
    public long ToLocationId { get; set; }

    /// <summary>目标库位编码</summary>
    public string ToLocationCode { get; set; } = "";

    /// <summary>来源订单明细Id</summary>
    public long OrderDetailId { get; set; }

    /// <summary>明细数量（应作业量）</summary>
    public decimal Quantity { get; set; }

    /// <summary>实际数量</summary>
    public decimal ActualQty { get; set; }

    /// <summary>备注</summary>
    public string? Remark { get; set; }
}

/// <summary>统一任务 VO（Vo 继承实体，列表直接带出全字段；详情再补 Details）</summary>
public class WmsTaskVo : WmsTask
{
    /// <summary>明细（仅详情接口填充；列表页不带）</summary>
    public new List<WmsTaskDetailVo> Details { get; set; } = new();

    /// <summary>归属仓库名称（按 WarehouseId 批量带出；列表/详情同口径）</summary>
    public string WarehouseName { get; set; } = "";

    /// <summary>源库位编码（按 SourceLocationId 批量带出；入库任务源位为设备零点时取 WmsConst.ZeroPointLocation）</summary>
    public string SourceLocationCode { get; set; } = "";

    /// <summary>源库位名称（可空主数据，空时前端回退显示编码）</summary>
    public string SourceLocationName { get; set; } = "";

    /// <summary>目标库位编码（按 TargetLocationId 批量带出；出库任务目标为设备零点时取 WmsConst.ZeroPointLocation）</summary>
    public string TargetLocationCode { get; set; } = "";

    /// <summary>目标库位名称（可空主数据，空时前端回退显示编码）</summary>
    public string TargetLocationName { get; set; } = "";
}
