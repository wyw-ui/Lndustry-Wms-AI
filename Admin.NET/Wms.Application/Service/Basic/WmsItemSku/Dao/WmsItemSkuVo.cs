namespace Wms.Application;

/// <summary>
/// WmsItemSkuVo —— WmsItemSku 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsItemSkuVo
{

    /// <summary>物料编码（全局唯一，如 SKU-10001）</summary>
    public string Code { get; set; } = "";

    /// <summary>物料名称</summary>
    public string Name { get; set; } = "";

    /// <summary>物料类型Id（三级分类的末级节点）</summary>
    public long CategoryId { get; set; }

    /// <summary>品牌Id</summary>
    public long? BrandId { get; set; }

    /// <summary>条码（收货/拣货扫码识别用）</summary>
    public string Barcode { get; set; } = "";

    /// <summary>规格型号（对应原型「规格模版」录入的内容）</summary>
    public string Spec { get; set; } = "";

    /// <summary>基本单位（个/箱/托…）</summary>
    public string Unit { get; set; } = "个";

    /// <summary>是否启用批次管理</summary>
    public bool IsBatchManage { get; set; }

    /// <summary>是否启用SN序列号管理</summary>
    public bool IsSnManage { get; set; }

    /// <summary>保质期天数（仅启用批次管理时有效）</summary>
    public int? ShelfLifeDays { get; set; }

    /// <summary>参考单价</summary>
    public decimal Price { get; set; }

    /// <summary>单件重量(kg)，波次配重、运输计费用</summary>
    public decimal Weight { get; set; }

    /// <summary>长(mm)</summary>
    public decimal? Length { get; set; }

    /// <summary>宽(mm)</summary>
    public decimal? Width { get; set; }

    /// <summary>高(mm)</summary>
    public decimal? Height { get; set; }

    /// <summary>备注</summary>
    public string Remark { get; set; } = "";

    /// <summary>状态</summary>
    public StatusEnum Status { get; set; } = StatusEnum.Enable;

    // ===== 审计字段（与 EntityBase 对齐，保证前端既有字段不变） =====

    /// <summary>主键Id</summary>
    public long Id { get; set; }

    /// <summary>创建时间</summary>
    public DateTime CreateTime { get; set; }

    /// <summary>更新时间</summary>
    public DateTime? UpdateTime { get; set; }

    /// <summary>创建者Id</summary>
    public long? CreateUserId { get; set; }

    /// <summary>创建者姓名</summary>
    public string? CreateUserName { get; set; }

    /// <summary>修改者Id</summary>
    public long? UpdateUserId { get; set; }

    /// <summary>修改者姓名</summary>
    public string? UpdateUserName { get; set; }
}
