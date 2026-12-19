using System.Text.Json;
using Microsoft.AspNetCore.Mvc;

namespace Wms.Application;

/// <summary>
/// AI 建议确认执行工单服务（路由 /api/wmsAiExecution/create）。
///
/// 【为什么需要这个接口】
///   AI 侧 12 类建议里，波次可落 wms_wave、货位/移库可落设备任务；
///   预测、缺货、补货、调拨、异常、履约风险、设备维护、拣货路径等没有
///   可直接“一键改库存”的业务单据。不能假装成功，也不能让前端直接写库，
///   因此用本接口把这些确认动作统一落为真实、可追溯、幂等的执行工单。
///
/// 【幂等】idem_key 唯一；重复确认返回同一张工单，且不产生新行。
/// 【契约 1.0.6】支持 header Idempotency-Key（优先）+ body idemKey；另提供按建议ID只读查单，
/// 供 AI 执行器在真实写库前读回，覆盖「写成功但响应超时」场景。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsAiExecutionService : IDynamicApiController, ITransient
{
    private readonly SqlSugarRepository<WmsAiExecutionOrder> _rep;

    public WmsAiExecutionService(SqlSugarRepository<WmsAiExecutionOrder> rep)
    {
        _rep = rep;
    }

    [HttpPost]
    [DisplayName("创建AI建议执行工单")]
    public async Task<WmsAiExecutionVo> CreateOrder(
        WmsAiExecutionCreateDto input,
        [FromHeader(Name = "Idempotency-Key")] string? idempotencyKey = null)
    {
        // 标准 header 优先；body 的 IdemKey 兼容既有前端调用。
        var idemKey = (idempotencyKey ?? input.IdemKey ?? "").Trim();
        if (idemKey.Length == 0) throw Oops.Oh("幂等键不能为空");
        if (input.SuggestionId <= 0) throw Oops.Oh("AI建议ID无效");

        var existing = await _rep.AsQueryable()
            .Where(x => x.IdemKey == idemKey)
            .FirstAsync();
        if (existing != null) return Map(existing);

        var entity = new WmsAiExecutionOrder
        {
            OrderNo = $"AIE{DateTime.Now:yyyyMMddHHmmssfff}{Random.Shared.Next(100, 1000)}",
            IdemKey = idemKey.Length > 128 ? idemKey[..128] : idemKey,
            SuggestionId = input.SuggestionId,
            SuggestionType = Trim(input.SuggestionType, 64),
            ExecutionType = Trim(input.ExecutionType, 64),
            Status = "待处理",
            WarehouseId = input.WarehouseId,
            SkuCode = string.IsNullOrWhiteSpace(input.SkuCode) ? null : Trim(input.SkuCode, 64),
            Qty = input.Qty,
            PayloadJson = input.Payload == null
                ? null
                : JsonSerializer.Serialize(input.Payload),
            CreatedBy = string.IsNullOrWhiteSpace(input.CreatedBy) ? null : Trim(input.CreatedBy, 64),
            Remark = string.IsNullOrWhiteSpace(input.Remark) ? null : Trim(input.Remark, 255),
        };

        try
        {
            await _rep.InsertAsync(entity);
        }
        catch
        {
            // 并发重复提交由唯一键兜底：再查一次，命中则幂等返回。
            existing = await _rep.AsQueryable().Where(x => x.IdemKey == idemKey).FirstAsync();
            if (existing != null) return Map(existing);
            throw;
        }
        return Map(entity);
    }

    /// <summary>
    /// 按 AI 建议ID只读查询已生成的执行工单（契约 1.0.6）。
    /// AI 执行器真实写库前调用：命中说明上一次写已成功，本次只回放原工单，不再重复写。
    /// </summary>
    [HttpGet]
    [DisplayName("按AI建议查询执行工单")]
    public async Task<List<WmsAiExecutionVo>> BySuggestion(
        [FromQuery] long suggestionId,
        [FromQuery] string? executionType = null)
    {
        if (suggestionId <= 0) throw Oops.Oh("AI建议ID无效");

        var query = _rep.AsQueryable().Where(x => x.SuggestionId == suggestionId);
        var type = (executionType ?? "").Trim();
        if (type.Length > 0) query = query.Where(x => x.ExecutionType == type);

        var rows = await query.OrderByDescending(x => x.Id).Take(50).ToListAsync();
        return rows.Select(Map).ToList();
    }

    private static string Trim(string? value, int max) =>
        value == null ? "" : value.Length > max ? value[..max] : value;

    private static WmsAiExecutionVo Map(WmsAiExecutionOrder x) => new()
    {
        Id = x.Id,
        OrderNo = x.OrderNo,
        IdemKey = x.IdemKey,
        SuggestionId = x.SuggestionId,
        SuggestionType = x.SuggestionType,
        ExecutionType = x.ExecutionType,
        Status = x.Status,
        WarehouseId = x.WarehouseId,
        SkuCode = x.SkuCode,
        Qty = x.Qty,
        PayloadJson = x.PayloadJson,
        CreatedBy = x.CreatedBy,
        Remark = x.Remark,
        CreateTime = x.CreateTime,
    };
}
