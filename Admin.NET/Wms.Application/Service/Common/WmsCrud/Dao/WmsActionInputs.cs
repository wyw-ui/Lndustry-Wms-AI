namespace Wms.Application;

// ============================================================================
// 通用动作入参
// 说明：多个单据页面的按钮动作（分配、驳回、取消）入参结构完全一致，
//       抽到这里统一定义，避免每个服务重复声明一模一样的类。
// ============================================================================

/// <summary>分配执行人入参（分配收货员 / 分配质检员 / 分配复核员）</summary>
public class AssignInput
{
    /// <summary>单据Id</summary>
    public long Id { get; set; }

    /// <summary>被分配的用户Id</summary>
    public long UserId { get; set; }

    /// <summary>被分配的用户名（冗余保存到单据，避免用户改名后历史单据显示变化）</summary>
    public string UserName { get; set; } = "";
}

/// <summary>驳回入参</summary>
public class RejectInput
{
    /// <summary>单据Id</summary>
    public long Id { get; set; }

    /// <summary>驳回原因（必填）</summary>
    public string Reason { get; set; } = "";
}

/// <summary>取消/作废入参</summary>
public class CancelInput
{
    /// <summary>单据Id</summary>
    public long Id { get; set; }

    /// <summary>取消原因</summary>
    public string Reason { get; set; } = "";
}

/// <summary>单条 Id 入参（下发任务、开始收货等只需要单据Id的场景）</summary>
public class IdInput
{
    /// <summary>单据Id</summary>
    public long Id { get; set; }
}
