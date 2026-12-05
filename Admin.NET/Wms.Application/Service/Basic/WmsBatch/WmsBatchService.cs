namespace Wms.Application;

/// <summary>
/// 批次主数据服务（批次绑定 SKU 和仓库，库存按「仓库 + SKU + 批次号」标识一批货）
/// 说明：wms_batch 无 is_delete 列 → 继承 WmsHardCrudService 物理删除；
/// 库内唯一键 uk_batch_wh_sku_no(warehouse_id, sku_id, batch_no)，重复由本服务 Add/Update 校验兜底并给出中文提示。
/// 批次号默认不手工填写：留空时走编码规则表通用方法生成（bizCode 见 WmsConst.EncodingBizCode.BatchNo）。
/// 下拉/回显直接用基类 GetList（返回 Vo 含 batchNo，WmsRefSelect 按 id 匹配展示）。
/// （原 qc_status 质检状态过滤已随列移除）
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsBatchService : WmsHardCrudService<WmsBatch, WmsBatchPageInput, WmsBatchPageVo>
{
    private readonly WmsEncodingRuleService _encodingRuleService;

    public WmsBatchService(SqlSugarRepository<WmsBatch> rep, WmsEncodingRuleService encodingRuleService) : base(rep)
    {
        _encodingRuleService = encodingRuleService;
    }

    /// <summary>分页查询一次带出仓库名/物料名，避免前端逐行二次查询</summary>
    public override async Task<SqlSugarPagedList<WmsBatchPageVo>> GetPage([FromQuery] WmsBatchPageInput input)
    {
        return (await ApplyFilter(
                Rep.AsQueryable()
                    .Includes(u => u.Warehouse)
                    .Includes(u => u.Sku),
                input)
            .OrderBy(u => u.CreateTime, OrderByType.Desc)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsBatch, WmsBatchPageVo>();
    }

    /// <summary>查询条件：仓库 / 物料 / 关键字（批次号）</summary>
    protected override ISugarQueryable<WmsBatch> ApplyFilter(ISugarQueryable<WmsBatch> query, WmsBatchPageInput input)
    {
        return query
            .WhereIF(input.WarehouseId > 0, u => u.WarehouseId == input.WarehouseId)
            .WhereIF(input.SkuId > 0, u => u.SkuId == input.SkuId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword), u => u.BatchNo.Contains(input.Keyword));
    }

    /// <summary>新增：批次号留空则按编码规则生成 → 校验（仓库 + SKU + 批次号）不重复</summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增")]
    public override async Task<long> Add(WmsBatch entity)
    {
        await EnsureBatchNoAsync(entity);
        if (await Rep.IsAnyAsync(u => u.WarehouseId == entity.WarehouseId && u.SkuId == entity.SkuId && u.BatchNo == entity.BatchNo))
            throw Oops.Oh("同仓库同物料下已存在相同批次号");

        return await base.Add(entity);
    }

    /// <summary>编辑：批次号留空同样按编码规则生成 → 校验不与其他行重复（排除自己）</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑")]
    public override async Task<bool> Update(WmsBatch entity)
    {
        await EnsureBatchNoAsync(entity);
        if (await Rep.IsAnyAsync(u => u.Id != entity.Id && u.WarehouseId == entity.WarehouseId && u.SkuId == entity.SkuId && u.BatchNo == entity.BatchNo))
            throw Oops.Oh("同仓库同物料下已存在相同批次号");

        return await base.Update(entity);
    }

    /// <summary>
    /// 【通用方法】批次号为空时按编码规则表配置生成（wms_encoding_rule，bizCode = WmsConst.EncodingBizCode.BatchNo）。
    /// 规则未配置/停用时 GenerateAsync 抛业务异常「未配置启用的编码规则」，由统一拦截提示。
    /// 手工填写的批次号原样保留（只在留空时生成）。
    /// </summary>
    private async Task EnsureBatchNoAsync(WmsBatch entity)
    {
        if (!string.IsNullOrWhiteSpace(entity.BatchNo)) return;
        entity.BatchNo = await _encodingRuleService.GenerateAsync(WmsConst.EncodingBizCode.BatchNo);
    }

    /// <summary>
    /// 【通用】批次号兜底 + 批次主数据关联（入库预约/入库单保存明细时调用）。
    /// 原理：明细行批次号留空 → 按编码规则生成；随后保证批次主数据存在——
    ///   同仓库+同物料+同批次号（库内 uk_batch_wh_sku_no）已有关联记录则直接复用，
    ///   没有则补建一条（批次管理页可见），从而「生成的批次号」与「批次档案」建立关联。
    /// 日期参数只在首次建档时写入，已存在批次的效期不会被覆盖；
    /// 并发建档撞唯一键时以库内已存在记录为准（关联同样成立，不报错）。
    /// </summary>
    /// <returns>生效的批次号（留空时为生成值，否则为原值）</returns>
    public async Task<string> EnsureBatchAsync(long warehouseId, long skuId, string? batchNo,
        DateTime? productionDate = null, DateTime? expiryDate = null, DateTime? inboundDate = null)
    {
        if (string.IsNullOrWhiteSpace(batchNo))
            batchNo = await _encodingRuleService.GenerateAsync(WmsConst.EncodingBizCode.BatchNo);

        var exists = () => Rep.IsAnyAsync(u => u.WarehouseId == warehouseId && u.SkuId == skuId && u.BatchNo == batchNo);
        if (await exists()) return batchNo;

        try
        {
            await Rep.InsertAsync(new WmsBatch
            {
                WarehouseId = warehouseId,
                SkuId = skuId,
                BatchNo = batchNo,
                ProductionDate = productionDate,
                ExpiryDate = expiryDate,
                InboundDate = inboundDate
            });
        }
        catch
        {
            // 并发下另一个请求刚插入同批次（撞 uk_batch_wh_sku_no）：查得到就说明关联已建立，放行；否则是真异常，重抛
            if (!await exists()) throw;
        }
        return batchNo;
    }

    /// <summary>
    /// 【P0 方案 A · 批次开关】按物料批次开关解析入库批次号，入库预约转单 / 入库单保存 / 收货 / 快捷入库统一走这里。
    /// 语义：
    ///   启用批次 → 批次号必填；留空按编码规则生成，并保证批次档案存在；
    ///   未启用批次 → 未填批次号时允许空批次（库存记 BatchNo=""），不建批次档案；
    ///                 手工填了批次号仍保留并建档（尊重现场实际到货批次，避免丢追溯信息）。
    /// 这样非批次物料不再凭空产生批次档案，库存也不会被自动生成的批次号拆成多行。
    /// </summary>
    /// <returns>最终写入单据/库存的批次号；非批次且未填时为空串</returns>
    public async Task<string> ResolveInboundBatchNoAsync(long warehouseId, long skuId, string? batchNo,
        bool isBatchManage, DateTime? productionDate = null, DateTime? expiryDate = null, DateTime? inboundDate = null)
    {
        if (!isBatchManage && string.IsNullOrWhiteSpace(batchNo)) return "";
        return await EnsureBatchAsync(warehouseId, skuId, batchNo, productionDate, expiryDate, inboundDate);
    }

    /// <summary>
    /// 【批量取物料批次开关】供明细逐行解析批次前一次查完，避免每行再查一次物料表（N+1）。
    /// 物料不存在时按启用批次处理，保持历史行为（宁可多建批次档案，也不静默丢批次号）。
    /// </summary>
    public async Task<Dictionary<long, bool>> GetBatchManageMapAsync(IEnumerable<long> skuIds)
    {
        var ids = skuIds?.Distinct().ToList() ?? new List<long>();
        if (ids.Count == 0) return new Dictionary<long, bool>();

        var rows = await Rep.ChangeRepository<SqlSugarRepository<WmsItemSku>>().AsQueryable()
            .Where(u => ids.Contains(u.Id))
            .Select(u => new { u.Id, u.IsBatchManage })
            .ToListAsync();
        return rows.ToDictionary(u => u.Id, u => u.IsBatchManage);
    }

    /// <summary>
    /// 【通用】同步批次效期（入库单编辑时调用）：按「仓库+物料+批次号」把生产日期/失效日期改为明细最新值。
    /// 与 EnsureBatchAsync 互补——后者只在首次建档写日期，编辑已存在批次时必须用本方法强制同步。
    /// 批次不存在时不建档（建档统一走 EnsureBatchAsync）；幂等，可重复调用。
    /// </summary>
    public async Task SyncDatesAsync(long warehouseId, long skuId, string batchNo,
        DateTime? productionDate, DateTime? expiryDate)
    {
        if (string.IsNullOrWhiteSpace(batchNo)) return;
        await Rep.AsUpdateable()
            .SetColumns(u => new WmsBatch { ProductionDate = productionDate, ExpiryDate = expiryDate })
            .Where(u => u.WarehouseId == warehouseId && u.SkuId == skuId && u.BatchNo == batchNo)
            .ExecuteCommandAsync();
    }

    /// <summary>
    /// 【通用】回写批次首次入库日期（上架完成闭环时调用）：仅在 InboundDate 为空时写入，
    /// 避免同一批次被后续入库单重复上架时覆盖「首次」语义；幂等，可重复调用。
    /// 批次不存在时不建档（建档统一走 EnsureBatchAsync）。
    /// </summary>
    public async Task MarkInboundDateAsync(long warehouseId, long skuId, string batchNo, DateTime inboundDate)
    {
        if (string.IsNullOrWhiteSpace(batchNo)) return;
        await Rep.AsUpdateable()
            .SetColumns(u => new WmsBatch { InboundDate = inboundDate })
            .Where(u => u.WarehouseId == warehouseId && u.SkuId == skuId && u.BatchNo == batchNo && u.InboundDate == null)
            .ExecuteCommandAsync();
    }
}
