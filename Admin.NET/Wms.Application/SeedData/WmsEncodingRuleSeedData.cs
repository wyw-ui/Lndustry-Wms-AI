namespace Wms.Application;

// ============================================================================
// 编码规则 种子数据（wms_encoding_rule 初始规则，2026-10-30）
//
// 【为什么需要】出入库单据新建时默认不填单号：各服务留空后调用编码规则通用方法
//   GenerateAsync(WmsConst.EncodingBizCode.Xxx) 生成，若库里没有启用的对应规则，
//   建单会直接报「业务对象【xxx】未配置启用的编码规则」，故随种子补齐出入库全链路启用规则。
// 【启动行为】[IgnoreUpdateSeed] 启动只增不改：库里已有行（接口上新增/改过的规则）
//   不会被刷回，Storageable 也只按主键 insert/update、不删表内其它行——用户数据绝对安全。
// 【与用户数据共存】用户在页面自建的规则（如 biz_code=入库）主键不同、biz_code 不同，
//   与本批互不影响（uk_object_active 只约束同 biz_code 一行）。
// 【Id 分配】取 130000000086x 段（避开字典种子 130000000081x/82x/83x/84x 段与波次种子 85x 段）：
//   861 批次号，862~870 出入库单据 9 条，871~873 库存/任务单据（移库/盘点/统一任务）3 条，
//   874 序列号（SN 物料收货未录入时逐件自动生成）。
// ============================================================================

/// <summary>
/// 编码规则种子：批次号 + 出入库单据单号（均为「固定前缀 + 日期 + 4 位流水，按日重置」）。
/// 分段 3 段，符合编码规则页「分段配置最少 2 项最多 3 项」的约束。
/// 前缀与 WmsConst.OrderNo 旧前缀保持一致（RKYY/RK/ZJ/SJ/CKYY/CK/BC/JH/FH），
/// 页面上可按 biz_code 对应单据自行调整前缀、位数、重置周期（种子只增不改）。
/// </summary>
//[IgnoreUpdateSeed] // 启动只增不改：接口上删掉/改过的种子行不被复活或刷回
public class WmsEncodingRuleSeedData : ISqlSugarEntitySeedData<WmsEncodingRule>
{
    private static readonly DateTime SeedTime = DateTime.Parse("2026-10-30 00:00:00");

    public IEnumerable<WmsEncodingRule> HasData()
    {
        return new[]
        {
            Seed(1300000000861, WmsConst.EncodingBizCode.BatchNo, "批次号规则-日期流水", "B",
                WmsEncodingRuleSceneEnum.Other, "批次号默认生成规则（批次档案留空时自动生成）"),

            // —— 入库链：预约 → 入库 → 质检 → 上架 ——
            Seed(1300000000862, WmsConst.EncodingBizCode.InboundReserve, "入库预约单-日期流水", "RKYY",
                WmsEncodingRuleSceneEnum.InboundOrder, "入库预约单默认生成规则（新建不填单号时自动生成）"),
            Seed(1300000000863, WmsConst.EncodingBizCode.InboundOrder, "入库单-日期流水", "RK",
                WmsEncodingRuleSceneEnum.InboundOrder, "入库单默认生成规则（新建/预约转单时自动生成）"),
            Seed(1300000000864, WmsConst.EncodingBizCode.QcOrder, "质检单-日期流水", "ZJ",
                WmsEncodingRuleSceneEnum.InboundOrder, "质检单默认生成规则（收货质检时自动生成）"),
            Seed(1300000000865, WmsConst.EncodingBizCode.PutawayTask, "上架任务-日期流水", "SJ",
                WmsEncodingRuleSceneEnum.InboundOrder, "上架任务默认生成规则（免检/质检合格上架时自动生成）"),

            // —— 出库链：预约 → 出库订单 → 波次 → 拣货 → 复核 ——
            Seed(1300000000866, WmsConst.EncodingBizCode.OutboundReserve, "出库预约单-日期流水", "CKYY",
                WmsEncodingRuleSceneEnum.OutboundOrder, "出库预约单默认生成规则（新建不填单号时自动生成）"),
            Seed(1300000000867, WmsConst.EncodingBizCode.OutboundOrder, "出库订单-日期流水", "CK",
                WmsEncodingRuleSceneEnum.OutboundOrder, "出库订单默认生成规则（新建/预约转单时自动生成）"),
            Seed(1300000000868, WmsConst.EncodingBizCode.Wave, "波次-日期流水", "BC",
                WmsEncodingRuleSceneEnum.Wave, "波次默认生成规则（加入波次时自动生成）"),
            Seed(1300000000869, WmsConst.EncodingBizCode.PickTask, "拣货任务-日期流水", "JH",
                WmsEncodingRuleSceneEnum.OutboundOrder, "拣货任务默认生成规则（波次下发拣货时自动生成）"),
            Seed(1300000000870, WmsConst.EncodingBizCode.RecheckOrder, "复核单-日期流水", "FH",
                WmsEncodingRuleSceneEnum.OutboundOrder, "复核单默认生成规则（拣货任务确认后生成，一任务一单）"),

            // —— 库存/任务单据 ——
            Seed(1300000000871, WmsConst.EncodingBizCode.MovementOrder, "库存操作单-日期流水", "KZ",
                WmsEncodingRuleSceneEnum.Other, "库存操作单默认生成规则（移库/台账快捷操作时自动生成）"),
            Seed(1300000000872, WmsConst.EncodingBizCode.CheckOrder, "盘点单-日期流水", "PD",
                WmsEncodingRuleSceneEnum.Other, "盘点单默认生成规则（新建不填单号时自动生成）"),
            Seed(1300000000873, WmsConst.EncodingBizCode.TaskNo, "统一任务单号-日期流水", "RW",
                WmsEncodingRuleSceneEnum.Other, "统一任务单号默认生成规则（双写镜像任务时自动生成）"),

            // —— 序列号：SN 物料收货时未手工录入则按本规则逐件取号（一件一号，页面上可改前缀/位数）——
            Seed(1300000000874, WmsConst.EncodingBizCode.SerialNo, "序列号-日期流水", "SN",
                WmsEncodingRuleSceneEnum.Other, "序列号默认生成规则（SN 物料收货未录入时自动生成）", 6),

            // —— 设备维护：新增维护记录未填单号时按本规则取号 ——
            Seed(1300000000875, WmsConst.EncodingBizCode.DeviceMaintenanceNo, "设备维护单-日期流水", "DEV",
                WmsEncodingRuleSceneEnum.Other, "设备维护单默认生成规则（新增未填维护单号时自动生成）"),
        };
    }

    /// <summary>
    /// 统一构造：[固定前缀, 日期 yyyyMMdd, 流水，按日重置] → 如 RK-20261030-0001。
    /// 流水当前值 0（尚未生成过，首次取号从 seq_init_value=1 开始）、步长 1、位数默认 4
    /// （序列号一件一号、量级大，种子里传 6 位）。
    /// </summary>
    private static WmsEncodingRule Seed(long id, string bizCode, string ruleName, string prefix,
        WmsEncodingRuleSceneEnum scene, string remark, int seqLength = 4) => new()
    {
        Id = id,
        BizCode = bizCode,                       // 与各服务 GenerateAsync 入参同源（WmsConst.EncodingBizCode）
        RuleName = ruleName,
        SceneType = scene,
        SectionSymbol = "-",
        // [固定文本, 日期, 流水] → 前缀-20261030-0001（流水位数取 seq_length）
        SegmentConfig = $$"""[{"type":"FIXED","value":"{{prefix}}"},{"type":"DATE","format":"yyyyMMdd"},{"type":"SEQ"}]""",
        Status = WmsEncodingRuleStatusEnum.Enable,
        Remark = remark,
        SeqCurrentValue = 0,
        SeqStep = 1,
        SeqInitValue = 1,
        SeqLength = seqLength,
        SeqResetType = WmsEncodingResetEnum.Daily, // 日期段跨日不同，流水按日重置不会重号
        CreateTime = SeedTime
    };
}
