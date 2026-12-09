namespace Wms.Application;

/// <summary>
/// AI 建议确认后生成的执行工单。
///
/// 用途：预测/预警/异常/路径/维护等非“直接建波、建设备任务”类建议，
/// 确认后必须真实落库但不能冒充已经完成业务动作，因此统一生成待处理执行单，
/// 由业务人员按单执行；波次/货位/移库仍走各自真实 WMS API。
///
/// 【幂等】idem_key 唯一，前端用 suggestionId + executionType + 业务键生成；
/// 同一建议重复点确认只会返回原工单，不会产生重复任务。
/// </summary>
[Tenant(WmsConst.DbConfigId)]
[SugarTable("WmsAiExecutionOrder", "AI执行工单")]
[SugarIndex("uk_wms_ai_execution_idem", nameof(IdemKey), OrderByType.Asc, IsUnique = true)]
[SugarIndex("uk_wms_ai_execution_order_no", nameof(OrderNo), OrderByType.Asc, IsUnique = true)]
[SugarIndex("idx_wms_ai_execution_suggestion", nameof(SuggestionId), OrderByType.Asc)]
public class WmsAiExecutionOrder : EntityBase
{
    /// <summary>执行单号（AIE+时间戳+随机位，全局唯一）</summary>
    [SugarColumn(ColumnDescription = "执行单号", Length = 32)]
    [MaxLength(32)]
    public string OrderNo { get; set; } = "";

    /// <summary>幂等键：suggestionId:executionType:业务键</summary>
    [SugarColumn(ColumnDescription = "幂等键", Length = 128)]
    [MaxLength(128)]
    public string IdemKey { get; set; } = "";

    /// <summary>AI 建议 ID（审计库 ai_suggestion.id）</summary>
    [SugarColumn(ColumnDescription = "AI建议ID")]
    public long SuggestionId { get; set; }

    /// <summary>建议类型（suggest_replenishment 等）</summary>
    [SugarColumn(ColumnDescription = "建议类型", Length = 64)]
    [MaxLength(64)]
    public string SuggestionType { get; set; } = "";

    /// <summary>执行类型（replenishment_order / maintenance_order 等）</summary>
    [SugarColumn(ColumnDescription = "执行类型", Length = 64)]
    [MaxLength(64)]
    public string ExecutionType { get; set; } = "";

    /// <summary>工单状态：待处理/执行中/已完成/已取消</summary>
    [SugarColumn(ColumnDescription = "工单状态", Length = 20)]
    [MaxLength(20)]
    public string Status { get; set; } = "待处理";

    /// <summary>仓库 ID（无法从建议解析时为空）</summary>
    [SugarColumn(ColumnDescription = "仓库ID", IsNullable = true)]
    public long? WarehouseId { get; set; }

    /// <summary>物料编码（可为空）</summary>
    [SugarColumn(ColumnDescription = "物料编码", Length = 64, IsNullable = true)]
    [MaxLength(64)]
    public string? SkuCode { get; set; }

    /// <summary>建议数量（可为空）</summary>
    [SugarColumn(ColumnDescription = "建议数量", IsNullable = true, Length = 10, DecimalDigits = 2)]
    public decimal? Qty { get; set; }

    /// <summary>结构化建议内容（JSON 字符串）</summary>
    [SugarColumn(ColumnDescription = "结构化建议内容JSON", ColumnDataType = "text", IsNullable = true)]
    public string? PayloadJson { get; set; }

    /// <summary>创建人（前端登录人/AI Copilot 测评台）</summary>
    [SugarColumn(ColumnDescription = "创建人", Length = 64, IsNullable = true)]
    [MaxLength(64)]
    public string? CreatedBy { get; set; }

    /// <summary>备注</summary>
    [SugarColumn(ColumnDescription = "备注", Length = 255, IsNullable = true)]
    [MaxLength(255)]
    public string? Remark { get; set; }
}
