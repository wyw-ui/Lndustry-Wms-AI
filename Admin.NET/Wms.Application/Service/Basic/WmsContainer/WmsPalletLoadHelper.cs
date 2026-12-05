namespace Wms.Application;

/// <summary>
/// 托盘承载通用规则（所有入库策略、所有入库入口共用）：
///   托盘额定载重取 WmsContainer.LoadWeight（kg），>0 才作为上限，0 = 主数据未维护、视为不限制；
///   入库物料总重 = 数量 × WmsItemSku.Weight（kg），超重时按承载切分到多个库位/托盘，单件即超重则拦截。
/// 【为什么有「标准载重」】上架分配时目标库位可能还没有托盘（托盘由上架设备任务下发时才建），
///   此时用同仓库已维护的托盘载重作为默认上限，且新建托盘写入同一数值，保证「推荐时」与「落托盘后」口径一致。
/// </summary>
public static class WmsPalletLoadHelper
{
    /// <summary>
    /// 仓库标准托盘额定载重：取已维护 LoadWeight 的托盘最大值，作为空库位上架后自动新建托盘的默认承载；
    /// 全部未维护返回 0（不限制），避免历史数据被新规则卡住。
    /// </summary>
    public static async Task<decimal> StandardLoadWeightAsync(SqlSugarRepository<WmsContainer> containerRep)
    {
        var loads = await containerRep.AsQueryable()
            .Where(c => c.LoadWeight > 0)
            .Select(c => c.LoadWeight)
            .ToListAsync();
        return loads.Count == 0 ? 0 : loads.Max();
    }
}
