namespace Wms.Application;

/// <summary>
/// WmsStrategyVo —— WMS 通用策略的返回视图对象（Response VO：接口不直接返回实体，由 Mapster Adapt 映射）
/// 注意：含 IsDelete 字段——编辑弹窗回传整行时要带上它，
/// 否则实体绑定后 IsDelete=false，IgnoreColumns(true) 会把软删行「复活」。
/// </summary>
public class WmsStrategyVo
{
    /// <summary>所属仓库Id</summary>
    public long WarehouseId { get; set; }

    /// <summary>仓库编码快照（服务端从仓库档案回填，前端不传）</summary>
    public string? WarehouseCode { get; set; }

    /// <summary>仓库名称快照</summary>
    public string? WarehouseName { get; set; }

    /// <summary>策略编码（仓库内唯一，如 PUTAWAY_NORMAL）</summary>
    public string StrategyCode { get; set; } = "";

    /// <summary>策略名称（如 上架策略-常规）</summary>
    public string StrategyName { get; set; } = "";

    /// <summary>策略类型（1出库/2入库/3复核/4波次/5分配/9兜底）</summary>
    public WmsStrategyTypeEnum StrategyType { get; set; } = WmsStrategyTypeEnum.Inbound;

    /// <summary>执行优先级（越小越优先）</summary>
    public int Priority { get; set; } = 100;

    /// <summary>禁止存放库区Id列表（json 字符串）；「允许库区」字段已下线删除</summary>
    public string? ForbidZoneIds { get; set; }

    /// <summary>库位类型限制（如 NORMAL，多个逗号分隔）</summary>
    public string? LocationTypeLimit { get; set; }

    /// <summary>库位规则（见 WmsAllocationRule，默认 EMPTY_LOCATION）</summary>
    public string AllocationRule { get; set; } = WmsAllocationRule.EmptyLocation;

    // 2026-11：enableSameItemCluster / assistantRule / enableLaneBalance / balanceDimension / loadDiffThreshold
    // 已随表字段一并删除（同品聚拢并入 allocation_rule 的 MERGE 规则，巷道均衡未落地）。

    /// <summary>前端展示排序</summary>
    public int SortOrder { get; set; }

    /// <summary>启用状态（0停用/1启用）</summary>
    public WmsStrategyStatusEnum Status { get; set; } = WmsStrategyStatusEnum.Enable;

    /// <summary>备注</summary>
    public string? Remark { get; set; }

    /// <summary>逻辑删除（回传整行时必须带上，见类注释）</summary>
    public bool IsDelete { get; set; }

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
