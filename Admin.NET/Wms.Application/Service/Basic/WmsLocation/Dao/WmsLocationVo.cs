﻿namespace Wms.Application;

/// <summary>
/// WmsLocationVo —— WmsLocation 的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// </summary>
public class WmsLocationVo
{
    /// <summary>所属仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>所属物理巷道Id</summary>
    public long AisleId { get; set; }

    /// <summary>所属库区Id（可空，NULL 表示未划分库区）</summary>
    public long? ZoneId { get; set; }

    /// <summary>库位编码（仓库内唯一）</summary>
    public string Code { get; set; } = "";

    /// <summary>库位名称（可空，批量生成时自动带出）</summary>
    public string? Name { get; set; }

    /// <summary>库位类型：PALLET托盘位/BOX箱位/FLOOR地堆/PICK拣选位</summary>
    public string LocationType { get; set; } = WmsLocationType.Pallet;

    /// <summary>巷道内排号（行号，可选）</summary>
    public int? RowNo { get; set; }

    /// <summary>巷道内列号（可选）</summary>
    public int? ColNo { get; set; }

    /// <summary>层号（可选）</summary>
    public int? LayerNo { get; set; }

    /// <summary>前后位：1=前位,2=后位（单深恒为1）</summary>
    public int? DepthNo { get; set; }

    /// <summary>是否双深位：1=双深,2=单深</summary>
    public string? DepthType { get; set; }

    /// <summary>最大承重（kg，可选）</summary>
    public decimal? MaxWeight { get; set; }

    /// <summary>最大容积（m³，可选）</summary>
    public decimal? MaxVolume { get; set; }

    /// <summary>库位状态：AVAILABLE可用/DISABLED禁用/LOCKED锁定（占用与否由库存表体现）</summary>
    public string Status { get; set; } = WmsLocationStatus.Available;

    /// <summary>备注</summary>
    public string? Remark { get; set; }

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
