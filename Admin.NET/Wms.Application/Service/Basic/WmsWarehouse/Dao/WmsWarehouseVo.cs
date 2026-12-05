namespace Wms.Application;

/// <summary>
/// WmsWarehouseVo —— WmsWarehouse 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsWarehouseVo
{

    /// <summary>仓库名称</summary>
    public string Name { get; set; } = "";

    /// <summary>仓库编码（唯一，如 CK_SH_0001，原型列「仓库1（ck_sh_0001）」）</summary>
    public string Code { get; set; } = "";

    /// <summary>仓库类型</summary>
    public WmsWarehouseTypeEnum Type { get; set; } = WmsWarehouseTypeEnum.RawMaterial;

    /// <summary>仓库地址</summary>
    public string Address { get; set; } = "";

    /// <summary>负责人</summary>
    public string ContactName { get; set; } = "";

    /// <summary>联系电话</summary>
    public string ContactPhone { get; set; } = "";

    /// <summary>负责人系统用户Id（用于编辑时人员下拉回显）</summary>
    public long? ContactUserId { get; set; }

    /// <summary>排序</summary>
    public int OrderNo { get; set; } = 100;

    /// <summary>备注</summary>
    public string Remark { get; set; } = "";

    /// <summary>状态（启用/停用，取框架 StatusEnum）</summary>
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
