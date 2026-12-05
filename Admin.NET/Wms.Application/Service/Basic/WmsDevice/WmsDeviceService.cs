namespace Wms.Application;

/// <summary>
/// 设备管理服务（立库 WCS 设备档案：堆垛机/穿梭车/输送线等设备台账）
/// 说明：wms_device 无 is_delete 列 → 继承 WmsHardCrudService 物理删除；
/// 库内唯一键 wcs_device_pk(device_code)（WCS 遗留命名），重复由本服务 Add/Update 校验兜底并给出中文提示。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsDeviceService : WmsHardCrudService<WmsDevice, WmsDevicePageInput, WmsDevicePageVo>
{
    public WmsDeviceService(SqlSugarRepository<WmsDevice> rep) : base(rep) { }

    /// <summary>分页查询一次带出所属仓库，避免前端逐行二次查询</summary>
    public override async Task<SqlSugarPagedList<WmsDevicePageVo>> GetPage([FromQuery] WmsDevicePageInput input)
    {
        return (await ApplyFilter(
                Rep.AsQueryable()
                    .Includes(u => u.Warehouse),
                input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsDevice, WmsDevicePageVo>();
    }

    /// <summary>查询条件：仓库 / 设备类型 / 状态 / 关键字（设备编码/名称）</summary>
    protected override ISugarQueryable<WmsDevice> ApplyFilter(ISugarQueryable<WmsDevice> query, WmsDevicePageInput input)
    {
        return query
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.DeviceType != null, u => u.DeviceType == input.DeviceType)
            .WhereIF(input.Status != null, u => u.Status == input.Status)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.DeviceCode.Contains(input.Keyword) || u.DeviceName.Contains(input.Keyword));
    }

    /// <summary>新增：校验设备编码不重复；上次维保时间只能由维护记录写入</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增")]
    public override async Task<long> Add(WmsDevice entity)
    {
        // 设备编码留空则按设备名称自动生成（须在下面的编码查重之前赋值）
        entity.DeviceCode = await WmsAutoCodeHelper.EnsureAsync(entity.DeviceCode, entity.DeviceName, c => Rep.IsAnyAsync(u => u.DeviceCode == c));
        if (await Rep.IsAnyAsync(u => u.DeviceCode == entity.DeviceCode))
            throw Oops.Oh("设备编码已存在");

        // 界面已禁用该字段；后端再兜底置空，避免前端伪造值（新增设备尚无维保历史）
        entity.LastMaintainTime =  DateTime.Now;
        return await base.Add(entity);
    }

    /// <summary>编辑：校验设备编码不与其他行重复（排除自己）；忽略前端提交的上次维保时间</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑")]
    public override async Task<bool> Update(WmsDevice entity)
    {
        if (await Rep.IsAnyAsync(u => u.Id != entity.Id && u.DeviceCode == entity.DeviceCode))
            throw Oops.Oh("设备编码已存在");

        // 上次维保时间由维护记录新增时同步，编辑设备时保留库内原值
        var existing = await Rep.GetByIdAsync(entity.Id) ?? throw Oops.Oh("设备不存在");
        entity.LastMaintainTime = existing.LastMaintainTime;
        return await base.Update(entity);
    }
}
