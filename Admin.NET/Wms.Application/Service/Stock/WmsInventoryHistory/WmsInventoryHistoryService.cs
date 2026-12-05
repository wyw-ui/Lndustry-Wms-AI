namespace Wms.Application;

/// <summary>
/// 库存流水服务（出入库/移库/盘点/冻结解冻等库存变动记录）
/// 说明：
///   1. 流水只增不改不删 —— 每一次库存变动都追加一条，形成可审计的库存台账；
///   2. 写入统一走 <see cref="RecordAsync"/>：出入库/移库/盘点等业务先改账，
///      最后由 WmsStockService 门面调本方法留痕，业务服务不直接插本表（唯一写入口）；
///   3. 原挂在 WmsInventoryService.GetHistory 的全量查询已迁移到这里，
///      按「菜单 Name ↔ 前端组件 ↔ 后端服务类」一一对应的模块化约定独立成模块；
///   4. 关键字匹配 单号/库位编码直匹 + 物料编码/名称经显式 LeftJoin 后列引用直匹
///      （引用联表列的 Where lambda 必须带联表参数 (h, s, w)，见 README §5.3）。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsInventoryHistoryService : IDynamicApiController, ITransient
{
    private readonly SqlSugarRepository<WmsInventoryHistory> _hisRep;
    // 库位编码冗余到流水（LocationCode）：记录时按 Id 反查一次，避免查询时三表联查
    private readonly SqlSugarRepository<WmsLocation> _locRep;

    public WmsInventoryHistoryService(SqlSugarRepository<WmsInventoryHistory> hisRep,
        SqlSugarRepository<WmsLocation> locRep)
    {
        _hisRep = hisRep;
        _locRep = locRep;
    }

    /// <summary>
    /// 【统一记录历史接口】追加一条库存流水（只增不改不删）—— 出入库/移库/盘点等所有库存变动共用：
    ///   方向 Direction 由变化量自动判定（可用增加=入库，减少=出库，冻结使可用减少→出库）；
    ///   beforeQty/afterQty 记变动前后总数，审计时可直接对账；库位编码按 LocationId 冗余落库。
    /// 业务侧不直接调用——统一由 WmsStockService 门面在账目变更后转调，保证「改账必留痕」。
    /// internal 而非 public：只做服务间协作，不暴露为前端 API。
    /// </summary>
    internal async Task RecordAsync(WmsStockChangeInput input, decimal changeQty, decimal changeFrozen,
        decimal beforeQty, decimal afterQty, decimal afterFrozen)
    {
        // LocationId<=0 表示汇总类流水（如库存刷新统计），本就没有库位，跳过无效反查（原每次 GetById(0)）
        var locationCode = input.LocationId > 0 ? (await _locRep.GetByIdAsync(input.LocationId))?.Code ?? "" : "";
        await _hisRep.InsertAsync(new WmsInventoryHistory
        {
            WarehouseId = input.WarehouseId,
            LocationId = input.LocationId,
            LocationCode = locationCode,
            SkuId = input.SkuId,
            BatchNo = input.BatchNo ?? "",
            ContainerCode = input.ContainerCode ?? "",
            OperType = input.OperType,
            // 方向口径：可用库存增加=入库，可用库存减少=出库（冻结使可用减少 → 记为出库）
            Direction = changeQty - changeFrozen >= 0 ? WmsDirectionEnum.In : WmsDirectionEnum.Out,
            ChangeQty = changeQty,
            ChangeFrozenQty = changeFrozen,
            BeforeQty = beforeQty,
            AfterQty = afterQty,
            AfterFrozenQty = afterFrozen,
            BizType = input.BizType,
            BizId = input.BizId,
            BizNo = input.BizNo,
            Remark = input.Remark
        });
    }

    /// <summary>
    /// 流水分页查询：类型/方向/仓库/库位/物料/来源单号/关键字 + 操作时间范围
    /// 返回 <see cref="WmsInventoryHistoryPageVo"/>（实体同构基类 + 联表展示列，继承复用不复制字段）
    /// 联表说明：物料（商品信息、规格）与仓库（仓库名）用显式 LeftJoin 取数——
    ///          导航属性不能直接进 Select/Where（见 README §5.3），显式联表后列引用永远合法。
    /// </summary>
    [DisplayName("库存流水分页查询")]
    public async Task<SqlSugarPagedList<WmsInventoryHistoryPageVo>> GetPage([FromQuery] WmsInventoryHistoryPageInput input)
    {
        return await _hisRep.AsQueryable()
            // 流水 → 物料（商品信息/规格信息）→ 仓库（仓库名称）
            .LeftJoin<WmsItemSku>((h, s) => h.SkuId == s.Id)
            .LeftJoin<WmsWarehouse>((h, s, w) => h.WarehouseId == w.Id)
            .WhereIF(input.WarehouseId > 0, h => h.WarehouseId == input.WarehouseId)
            .WhereIF(input.LocationId > 0, h => h.LocationId == input.LocationId)
            .WhereIF(input.SkuId > 0, h => h.SkuId == input.SkuId)
            // 操作类型（采购入库/销售出库/移库/盘盈/盘亏…）与方向（入库/出库）精确匹配
            .WhereIF(input.OperType != null, h => h.OperType == input.OperType)
            .WhereIF(input.Direction != null, h => h.Direction == input.Direction)
            .WhereIF(!string.IsNullOrWhiteSpace(input.BizNo), h => h.BizNo.Contains(input.BizNo))
            // 操作时间范围：起、止各自独立生效（只选一侧也能过滤）
            .WhereIF(input.StartTime != null, h => h.CreateTime >= input.StartTime)
            .WhereIF(input.EndTime != null, h => h.CreateTime <= input.EndTime)
            // 关键字：单号 / 操作库位编码直匹；物料编码、名称直匹
            // 注意：引用联表列（s.Code/s.Name）时 lambda 必须带上联表参数 (h, s, w)——
            //       单参 h => 的作用域里没有 s，会编译报错（CS0103）
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), (h, s, w) =>
                h.BizNo.Contains(input.Keyword)
                || h.LocationCode.Contains(input.Keyword)
                || s.Code.Contains(input.Keyword)
                || s.Name.Contains(input.Keyword))
            // 操作时间倒序：最新变动排最前
            .OrderBy(h => h.CreateTime, OrderByType.Desc)
            // 投影成列表页 Vo：实体同构字段由基类承载，这里只补联表展示列
            .Select<WmsInventoryHistoryPageVo>((h, s, w) => new WmsInventoryHistoryPageVo
            {
                // —— 基类：实体同构字段 ——
                Id = h.Id,
                BizNo = h.BizNo,                                    // 作单号（来源单号：入库/出库/操作/盘点单号）
                BizType = h.BizType,                                // 订单类型（来源单据类型）
                BizId = h.BizId,
                SkuId = h.SkuId,
                WarehouseId = h.WarehouseId,
                LocationId = h.LocationId,
                LocationCode = h.LocationCode,                      // 库位编码（操作库位）
                BatchNo = h.BatchNo,
                ContainerCode = h.ContainerCode,
                OperType = h.OperType,
                Direction = h.Direction,
                ChangeQty = h.ChangeQty,                            // 数量变化
                ChangeFrozenQty = h.ChangeFrozenQty,
                BeforeQty = h.BeforeQty,                            // 操作前数量
                AfterQty = h.AfterQty,                              // 操作后数量
                AfterFrozenQty = h.AfterFrozenQty,
                Remark = h.Remark,
                CreateTime = h.CreateTime,                          // 操作时间
                CreateUserName = h.CreateUserName,
                // —— 扩展类：联表展示列 ——
                SkuCode = s.Code,                                   // 商品信息 · 编码
                SkuName = s.Name,                                   // 商品信息 · 名称
                Spec = s.Spec,                                      // 规格信息
                WarehouseName = w.Name                              // 仓库
            })
            .ToPagedListAsync(input.Page, input.PageSize);
    }
}
