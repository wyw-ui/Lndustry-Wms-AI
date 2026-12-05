namespace Wms.Application;

// ============================================================================
// 波次-订单关联 种子数据（wms_wave_order 新表的初始演示数据，2026-10-28）
//
// 【启动行为】[IgnoreUpdateSeed] 启动只增不改：库里已有行（接口新增/手工改过的）不会被刷回，
//   Storageable 也只按主键 insert/update、不删表内其它行——用户数据绝对安全。
// 【引用基线】只引用库内既有的真实数据：波次 BC202610210001（861753808044101）
//   与出库单 CK202610210001（861752770015301），不制造孤儿关联；
//   出库单键形态 = 出库单主键 Id（2026-11 起列为 long，与 WmsWaveOrder 实体一致）。
// 【Id 分配】取 130000000085x 段（避开字典种子已用的 130000000081x/82x/83x/84x 段）。
// ============================================================================

/// <summary>波次-订单关联种子（wms_wave_order：波次 BC202610210001 ↔ 出库单 CK202610210001，格口号 1）</summary>
[IgnoreUpdateSeed] // 启动只增不改：接口上删掉/改过的种子行不被复活或刷回
public class WmsWaveOrderSeedData : ISqlSugarEntitySeedData<WmsWaveOrder>
{
    private static readonly DateTime SeedTime = DateTime.Parse("2026-10-28 00:00:00");

    public IEnumerable<WmsWaveOrder> HasData()
    {
        return new[]
        {
            new WmsWaveOrder
            {
                Id = 1300000000851,
                WaveId = 861753808044101,                 // 波次 BC202610210001
                OutboundOrderId = 861752770015301L,      // 出库单 CK202610210001（主键 Id）
                SortPosition = 1,                         // 分播墙 1 号格口
                Status = WmsWaveOrderStatusEnum.Arrived,  // 1 已到货
                CreateTime = SeedTime
            }
        };
    }
}
