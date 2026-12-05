﻿﻿﻿﻿﻿﻿﻿﻿﻿namespace Wms.Application;

/// <summary>
/// WmsContainerVo —— WmsContainer 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsContainerVo
{

    /// <summary>容器编码（唯一，贴码后由 PDA 扫描识别）</summary>
    public string Code { get; set; } = "";

    /// <summary>容器名称（便于人工识别，如 1号托盘）</summary>
    public string Name { get; set; } = "";

    /// <summary>容器类型</summary>
    public WmsContainerTypeEnum ContainerType { get; set; } = WmsContainerTypeEnum.Pallet;

    /// <summary>额定载重(kg)</summary>
    public decimal LoadWeight { get; set; }

    /// <summary>当前所在仓库Id（空容器调拨用）</summary>
    public long? WarehouseId { get; set; }

    /// <summary>当前所在库位编码</summary>
    public string LocationCode { get; set; } = "";

    /// <summary>状态（空闲/使用中/维修中/已报废）</summary>
    public WmsContainerStatusEnum Status { get; set; } = WmsContainerStatusEnum.Idle;

    /// <summary>备注</summary>
    public string Remark { get; set; } = "";

    // ===== 【2026-10 DDL 扩展字段】与实体新增 7 列一一对应 =====

    /// <summary>父容器Id（组托/嵌套容器场景）</summary>
    public long? ParentContainerId { get; set; }

    /// <summary>当前所在库位Id</summary>
    public long? CurrentLocationId { get; set; }

    /// <summary>上一个所在库位Id（移库轨迹）</summary>
    public long? PreLocationId { get; set; }

    /// <summary>当前装载数量</summary>
    public decimal? CurrentUnitQty { get; set; }

    /// <summary>最大装载数量（件，0/空=不设上限）——库位看板「快捷入库」容量展示与校验</summary>
    public decimal? MaxUnitQty { get; set; }

    /// <summary>容器长</summary>
    public decimal? ContainerLong { get; set; }

    /// <summary>容器宽</summary>
    public decimal? ContainerWide { get; set; }

    /// <summary>容器高</summary>
    public decimal? ContainerHeight { get; set; }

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
