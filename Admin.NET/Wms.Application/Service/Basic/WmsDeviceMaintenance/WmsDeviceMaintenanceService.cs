namespace Wms.Application;

/// <summary>
/// 设备维护记录服务（设备与配置 → 设备维护）
/// 说明：wms_device_maintenance_record 无 is_delete 列 → 继承 WmsHardCrudService 物理删除；
/// 库内 uk_record_no(record_no) 唯一：新增留空时按编码规则 DEVICE_MAINTENANCE 自动取号，手填或编辑时校验重复。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsDeviceMaintenanceService : WmsHardCrudService<WmsDeviceMaintenanceRecord, WmsDeviceMaintenanceRecordPageInput, WmsDeviceMaintenanceRecordPageVo>
{
    private readonly SqlSugarRepository<WmsDevice> _deviceRep;
    private readonly WmsEncodingRuleService _encodingRuleService;

    public WmsDeviceMaintenanceService(SqlSugarRepository<WmsDeviceMaintenanceRecord> rep,
        SqlSugarRepository<WmsDevice> deviceRep,
        WmsEncodingRuleService encodingRuleService) : base(rep)
    {
        _deviceRep = deviceRep;
        _encodingRuleService = encodingRuleService;
    }

    /// <summary>分页查询一次带出设备，避免前端逐行二次查询；按报修时间倒序（最近的维护在前）</summary>
    public override async Task<SqlSugarPagedList<WmsDeviceMaintenanceRecordPageVo>> GetPage([FromQuery] WmsDeviceMaintenanceRecordPageInput input)
    {
        return (await ApplyFilter(
                Rep.AsQueryable()
                    .Includes(u => u.Device),
                input)
            .OrderBy(u => u.ReportTime, OrderByType.Desc)
            .OrderBy(u => u.Id, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsDeviceMaintenanceRecord, WmsDeviceMaintenanceRecordPageVo>();
    }

    /// <summary>查询条件：设备 / 维护类型 / 状态 / 关键字（维护单号/标题）</summary>
    protected override ISugarQueryable<WmsDeviceMaintenanceRecord> ApplyFilter(ISugarQueryable<WmsDeviceMaintenanceRecord> query, WmsDeviceMaintenanceRecordPageInput input)
    {
        return query
            .WhereIF(input.DeviceId > 0, u => u.DeviceId == input.DeviceId)
            .WhereIF(input.MaintenanceType != null, u => u.MaintenanceType == input.MaintenanceType)
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.RecordNo.Contains(input.Keyword) || u.Title.Contains(input.Keyword));
    }

    /// <summary>设备维护单号取号：RecordNo 有唯一索引，查重需 ClearFilter。</summary>
    private Task<string> GenerateRecordNoAsync()
        => _encodingRuleService.GenerateUniqueAsync(WmsConst.EncodingBizCode.DeviceMaintenanceNo,
            code => Rep.AsQueryable().ClearFilter().AnyAsync(r => r.RecordNo == code));

    /// <summary>新增：校验设备/时间/金额，维护单号留空则按编码规则自动生成</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增")]
    public override async Task<long> Add(WmsDeviceMaintenanceRecord entity)
    {
        await ValidateAsync(entity);

        if (string.IsNullOrWhiteSpace(entity.RecordNo))
        {
            // 编码规则未配置时 GenerateAsync 会抛出中文提示，避免落库空单号撞唯一键
            entity.RecordNo = await GenerateRecordNoAsync();
        }
        else if (await Rep.IsAnyAsync(u => u.RecordNo == entity.RecordNo))
        {
            throw Oops.Oh("维护单号已存在");
        }

        // 报修时间库内 NOT NULL：未填时用当前时间兜底
        if (entity.ReportTime == default) entity.ReportTime = DateTime.Now;

        var id = await base.Add(entity);

        // 新增维护记录后同步设备台账的「上次维保时间」= 本记录报修时间，
        // 设备列表据此按「上次维保 + 维保周期 ≤ 今天 + 提醒天数」标记待维护
        var reportTime = entity.ReportTime;
        await _deviceRep.AsUpdateable()
            .SetColumns(u => new WmsDevice { LastMaintainTime = reportTime })
            .Where(u => u.Id == entity.DeviceId)
            .ExecuteCommandAsync();

        return id;
    }

    /// <summary>编辑：校验设备/时间/金额，维护单号不与其他行重复（排除自己）</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑")]
    public override async Task<bool> Update(WmsDeviceMaintenanceRecord entity)
    {
        if (entity.Id <= 0) throw Oops.Oh("维护记录Id无效");

        // 已完成的维护记录进入归档状态：后端兜底拒绝修改，防止绕过前端只读限制
        var existing = await Rep.GetByIdAsync(entity.Id) ?? throw Oops.Oh("维护记录不存在");
        if (existing.Status == WmsDeviceMaintenanceStatusEnum.Done) throw Oops.Oh("已完成的维护记录不能编辑");

        await ValidateAsync(entity);

        if (string.IsNullOrWhiteSpace(entity.RecordNo)) throw Oops.Oh("维护单号不能为空");
        if (await Rep.IsAnyAsync(u => u.Id != entity.Id && u.RecordNo == entity.RecordNo))
            throw Oops.Oh("维护单号已存在");

        return await base.Update(entity);
    }

    /// <summary>开始处理：待处理 → 处理中，未填开始时间则记为当前时间</summary>
    [ApiDescriptionSettings(Name = "Start"), HttpPost]
    [DisplayName("开始处理")]
    public async Task<bool> Start([FromQuery] long id)
    {
        var entity = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("维护记录不存在");
        if (entity.Status == WmsDeviceMaintenanceStatusEnum.Processing) return true;
        if (entity.Status != WmsDeviceMaintenanceStatusEnum.Pending) throw Oops.Oh("只有待处理记录可以开始处理");

        var startTime = entity.StartTime ?? DateTime.Now;
        return await Rep.AsUpdateable()
            .SetColumns(u => new WmsDeviceMaintenanceRecord
            {
                Status = WmsDeviceMaintenanceStatusEnum.Processing,
                StartTime = startTime
            })
            .Where(u => u.Id == id)
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>完成：待处理/处理中 → 完成，自动补开始时间并记录完成时间</summary>
    [ApiDescriptionSettings(Name = "Finish"), HttpPost]
    [DisplayName("完成")]
    public async Task<bool> Finish([FromQuery] long id)
    {
        var entity = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("维护记录不存在");
        if (entity.Status == WmsDeviceMaintenanceStatusEnum.Done) return true;
        if (entity.Status == WmsDeviceMaintenanceStatusEnum.Cancelled) throw Oops.Oh("已取消的记录不能完成");

        var now = DateTime.Now;
        var startTime = entity.StartTime ?? now;
        // 工时 = 完成时间 - 开始时间（分钟），与表单口径一致；四舍五入到整分钟
        var laborMinutes = Math.Max(0, (int)Math.Round((now - startTime).TotalMinutes));
        return await Rep.AsUpdateable()
            .SetColumns(u => new WmsDeviceMaintenanceRecord
            {
                Status = WmsDeviceMaintenanceStatusEnum.Done,
                StartTime = startTime,
                EndTime = now,
                LaborMinutes = laborMinutes
            })
            .Where(u => u.Id == id)
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>取消：待处理/处理中 → 取消（已完成的记录不可取消）</summary>
    [ApiDescriptionSettings(Name = "Cancel"), HttpPost]
    [DisplayName("取消")]
    public async Task<bool> Cancel([FromQuery] long id)
    {
        var entity = await Rep.GetByIdAsync(id) ?? throw Oops.Oh("维护记录不存在");
        if (entity.Status == WmsDeviceMaintenanceStatusEnum.Cancelled) return true;
        if (entity.Status == WmsDeviceMaintenanceStatusEnum.Done) throw Oops.Oh("已完成的记录不能取消");

        return await Rep.AsUpdateable()
            .SetColumns(u => new WmsDeviceMaintenanceRecord { Status = WmsDeviceMaintenanceStatusEnum.Cancelled })
            .Where(u => u.Id == id)
            .ExecuteCommandAsync() > 0;
    }

    /// <summary>新增/编辑共用的业务校验（设备存在、时间先后、工时/成本非负、JSON 合法）</summary>
    private async Task ValidateAsync(WmsDeviceMaintenanceRecord entity)
    {
        if (entity.DeviceId <= 0 || !await _deviceRep.IsAnyAsync(u => u.Id == entity.DeviceId))
            throw Oops.Oh("设备不存在");

        if (string.IsNullOrWhiteSpace(entity.Title)) throw Oops.Oh("标题/故障简述不能为空");

        if (entity.StartTime != null && entity.EndTime != null && entity.StartTime > entity.EndTime)
            throw Oops.Oh("开始处理时间不能晚于处理完成时间");

        if (entity.LaborMinutes < 0) throw Oops.Oh("工时不能为负数");
        if (entity.TotalCost < 0) throw Oops.Oh("总成本不能为负数");

        // json 列：非法 JSON 会被 MySQL 直接拒绝，这里先给出可读提示
        ValidateJson(entity.PartsJson, "备件");
        ValidateJson(entity.AttachmentsJson, "附件");
    }

    /// <summary>校验 JSON 列内容（空值跳过）</summary>
    private static void ValidateJson(string? json, string label)
    {
        if (string.IsNullOrWhiteSpace(json)) return;
        try
        {
            using var _ = System.Text.Json.JsonDocument.Parse(json);
        }
        catch
        {
            throw Oops.Oh($"{label}数据不是合法的 JSON");
        }
    }
}
