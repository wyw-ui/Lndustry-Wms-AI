using System.ComponentModel.DataAnnotations;

namespace Wms.Application;

/// <summary>AI 建议确认执行工单创建入参</summary>
public class WmsAiExecutionCreateDto
{
    /// <summary>
    /// 幂等键：suggestionId:executionType:业务键，重复提交返回原工单。
    /// 契约 1.0.6 起可用 header Idempotency-Key 代替；两者都为空时服务端拒绝。
    /// </summary>
    [MaxLength(128)]
    public string IdemKey { get; set; } = "";

    [Required(ErrorMessage = "AI建议ID不能为空")]
    public long SuggestionId { get; set; }

    [Required(ErrorMessage = "建议类型不能为空")]
    [MaxLength(64)]
    public string SuggestionType { get; set; } = "";

    [Required(ErrorMessage = "执行类型不能为空")]
    [MaxLength(64)]
    public string ExecutionType { get; set; } = "";

    public long? WarehouseId { get; set; }

    [MaxLength(64)]
    public string? SkuCode { get; set; }

    public decimal? Qty { get; set; }

    /// <summary>结构化内容（对象/数组均可，服务端序列化为 JSON 字符串）</summary>
    public object? Payload { get; set; }

    [MaxLength(64)]
    public string? CreatedBy { get; set; }

    [MaxLength(255)]
    public string? Remark { get; set; }
}

/// <summary>创建/查询返回的执行工单摘要</summary>
public class WmsAiExecutionVo
{
    public long Id { get; set; }
    public string OrderNo { get; set; } = "";
    public string IdemKey { get; set; } = "";
    public long SuggestionId { get; set; }
    public string SuggestionType { get; set; } = "";
    public string ExecutionType { get; set; } = "";
    public string Status { get; set; } = "";
    public long? WarehouseId { get; set; }
    public string? SkuCode { get; set; }
    public decimal? Qty { get; set; }
    public string? PayloadJson { get; set; }
    public string? CreatedBy { get; set; }
    public string? Remark { get; set; }
    public DateTime CreateTime { get; set; }
}
