namespace Wms.Application;

// ============================================================================
// 库位类型 / 库位状态 字典种子数据（手写字典，不走 EnumToDictJob）
//
// 【为什么手写】
//   wms_location.location_type / status 在库内是 varchar 契约字符串
//   （PALLET/BOX/FLOOR/PICK/CACHE、AVAILABLE/DISABLED/LOCKED），不是整数枚举。
//   EnumToDictJob 同步的字典值一律是「枚举整数值的字符串」（如 "1"、"2"），
//   无法表达 "PALLET" 这类值；因此这里手工建 SysDictType + SysDictData，
//   前端继续用 <g-sys-dict code="wms_location_type" /> 渲染（g-sys-dict 对
//   字符串值做松散匹配，非数字值不会被强转，可用）。
//
// 【为什么不被 EnumToDictJob 误删】
//   Job 只处理「Code 以 Enum 结尾且对应到现有枚举」的字典类型，
//   这里 Code 取 wms_location_type / wms_location_status（不以 Enum 结尾、
//   也对不上任何枚举），Job 不会触碰它们。
//
// 【Id 分配】避开框架自带的 13000000001xx 段与 EnumToDictJob 的 9000xxxxxxxxx 段，
//   取 13000000008xx 段。
// ============================================================================

/// <summary>库位字典类型种子（SysDictType）</summary>
[IgnoreUpdateSeed] 
public class WmsLocationDictTypeSeedData : ISqlSugarEntitySeedData<SysDictType>
{
    /// <summary>库位类型字典类型Id</summary>
    public const long LocationTypeId = 1300000000811;

    /// <summary>库位状态字典类型Id</summary>
    public const long LocationStatusTypeId = 1300000000821;

    private static readonly DateTime SeedTime = DateTime.Parse("2026-10-23 00:00:00");

    public IEnumerable<SysDictType> HasData()
    {
        return new[]
        {
            new SysDictType
            {
                Id = LocationTypeId,
                Name = "库位类型",
                Code = "wms_location_type",
                SysFlag = YesNoEnum.Y,
                OrderNo = 200,
                Remark = "库位类型（wms_location.location_type 字符串契约值：PALLET/BOX/FLOOR/PICK/CACHE）",
                Status = StatusEnum.Enable,
                CreateTime = SeedTime
            },
            new SysDictType
            {
                Id = LocationStatusTypeId,
                Name = "库位状态",
                Code = "wms_location_status",
                SysFlag = YesNoEnum.Y,
                OrderNo = 201,
                Remark = "库位状态（wms_location.status 字符串契约值；占用由库存表体现，此处仅运营状态）",
                Status = StatusEnum.Enable,
                CreateTime = SeedTime
            }
        };
    }
}

/// <summary>库位字典值种子（SysDictData）</summary>
public class WmsLocationDictDataSeedData : ISqlSugarEntitySeedData<SysDictData>
{
    private static readonly DateTime SeedTime = DateTime.Parse("2026-10-23 00:00:00");

    public IEnumerable<SysDictData> HasData()
    {
        return new[]
        {
            // ===== 库位类型（Value 即库内 location_type 字面量） =====
            new SysDictData
            {
                Id = 1300000000812, DictTypeId = WmsLocationDictTypeSeedData.LocationTypeId,
                Label = "托盘位", Value = WmsLocationType.Pallet, OrderNo = 100, TagType = "primary",
                Remark = "存放整托货物，上架推荐位取此类型", Status = StatusEnum.Enable, CreateTime = SeedTime
            },
            new SysDictData
            {
                Id = 1300000000813, DictTypeId = WmsLocationDictTypeSeedData.LocationTypeId,
                Label = "箱位", Value = WmsLocationType.Box, OrderNo = 101, TagType = "success",
                Remark = "存放料箱/纸箱", Status = StatusEnum.Enable, CreateTime = SeedTime
            },
            new SysDictData
            {
                Id = 1300000000814, DictTypeId = WmsLocationDictTypeSeedData.LocationTypeId,
                Label = "地堆", Value = WmsLocationType.Floor, OrderNo = 102, TagType = "info",
                Remark = "地面堆存，收货暂存位取此类型", Status = StatusEnum.Enable, CreateTime = SeedTime
            },
            new SysDictData
            {
                Id = 1300000000815, DictTypeId = WmsLocationDictTypeSeedData.LocationTypeId,
                Label = "拣选位", Value = WmsLocationType.Pick, OrderNo = 103, TagType = "warning",
                Remark = "摘果式拣选货位", Status = StatusEnum.Enable, CreateTime = SeedTime
            },
            new SysDictData
            {
                Id = 1300000000816, DictTypeId = WmsLocationDictTypeSeedData.LocationTypeId,
                Label = "缓存库位", Value = WmsLocationType.Cache, OrderNo = 104, TagType = "info",
                Remark = "立库出入库口/临时周转位，不作为上架推荐目标；占位托盘可先出库到此类型库位",
                Status = StatusEnum.Enable, CreateTime = SeedTime
            },

            // ===== 库位状态（Value 即库内 status 字面量） =====
            new SysDictData
            {
                Id = 1300000000822, DictTypeId = WmsLocationDictTypeSeedData.LocationStatusTypeId,
                Label = "可用", Value = WmsLocationStatus.Available, OrderNo = 100, TagType = "success",
                Remark = "正常参与上架/拣选", Status = StatusEnum.Enable, CreateTime = SeedTime
            },
            new SysDictData
            {
                Id = 1300000000823, DictTypeId = WmsLocationDictTypeSeedData.LocationStatusTypeId,
                Label = "禁用", Value = WmsLocationStatus.Disabled, OrderNo = 101, TagType = "info",
                Remark = "不参与任何推荐", Status = StatusEnum.Enable, CreateTime = SeedTime
            },
            new SysDictData
            {
                Id = 1300000000824, DictTypeId = WmsLocationDictTypeSeedData.LocationStatusTypeId,
                Label = "锁定", Value = WmsLocationStatus.Locked, OrderNo = 102, TagType = "danger",
                Remark = "盘点/维修等临时锁定", Status = StatusEnum.Enable, CreateTime = SeedTime
            }
        };
    }
}
