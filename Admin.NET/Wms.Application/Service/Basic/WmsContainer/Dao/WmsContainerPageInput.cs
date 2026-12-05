﻿﻿﻿namespace Wms.Application;

/// <summary>容器分页入参</summary>
public class WmsContainerPageInput : WmsPageInput
{
    /// <summary>所属仓库（0/不传 = 全部）</summary>
    public long WarehouseId { get; set; }

    /// <summary>容器类型</summary>
    public WmsContainerTypeEnum? ContainerType { get; set; }

    /// <summary>容器状态（基类已不放 Status，此处为唯一声明，见 WmsPageInput 注释）</summary>
    public WmsContainerStatusEnum? Status { get; set; }

    /// <summary>只返回未绑定库位的可用容器（CurrentLocationId 为空且 LocationCode 为空）</summary>
    public bool OnlyUnlocated { get; set; }
}
