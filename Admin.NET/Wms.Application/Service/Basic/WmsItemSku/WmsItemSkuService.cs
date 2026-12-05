namespace Wms.Application;

/// <summary>
/// 物料/SKU 服务（原型：系统设置 → 物料信息 → 物料管理，已与「物料类型」合并为左树右表页面）
/// 说明：SKU 是库存与所有单据的最小业务单元，查询频率最高，这里带出类型/品牌名称，
///       避免前端对每行再发一次请求。
/// 页面规则（前后端双重校验，防止绕过）：
///   1. 点分类树节点时右侧联动 —— 分页入参 IncludeChildren=true 表示「连同子孙分类一起查」；
///   2. 只有最末级分类下允许维护物料 —— 新增/编辑时校验，父分类直接拒绝。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsItemSkuService : WmsHardCrudService<WmsItemSku, WmsItemSkuPageInput, WmsItemSkuPageVo>
{
    private readonly WmsInventorySnService _snService; // 关闭 SN 前校验是否还有在库序列号

    public WmsItemSkuService(SqlSugarRepository<WmsItemSku> rep, WmsInventorySnService snService) : base(rep)
    {
        _snService = snService;
    }

    /// <summary>分页：带出物料类型名与品牌名；支持「点父分类连同子分类一起过滤」</summary>
    public override async Task<SqlSugarPagedList<WmsItemSkuPageVo>> GetPage([FromQuery] WmsItemSkuPageInput input)
    {
        var query = Rep.AsQueryable().Includes(u => u.Category).Includes(u => u.Brand);

        // 按子树取数（预留能力）：includeChildren=true 时把子孙分类一并纳入过滤。
        // 合并页默认不启用（只按当前分类精确过滤），子树 Id 收集走 WmsTreeHelper 公共方法（不限层级）。
        if (input.CategoryId > 0 && input.IncludeChildren)
        {
            var flat = await Rep.ChangeRepository<SqlSugarRepository<WmsItemCategory>>()
                .AsQueryable().Select(u => new { u.Id, u.ParentId }).ToListAsync();
            var ids = WmsTreeHelper.CollectSelfAndDescendantIds(flat, input.CategoryId.Value, u => u.Id, u => u.ParentId);

            query = query.Where(u => ids.Contains(u.CategoryId));
            input.CategoryId = null; // 已按 Id 集合过滤，置空避免 ApplyFilter 再按单个 Id 二次过滤
        }

        return (await ApplyFilter(query, input)
            .OrderBy(u => u.Code)
            .ToPagedListAsync(input.Page, input.PageSize))
            .MapPageTo<WmsItemSku, WmsItemSkuPageVo>();
    }

    /// <summary>查询条件：分类 / 品牌 / 关键字（编码、名称、条码）/ 状态</summary>
    protected override ISugarQueryable<WmsItemSku> ApplyFilter(ISugarQueryable<WmsItemSku> query, WmsItemSkuPageInput input)
    {
        return query
            .WhereIF(input.CategoryId > 0, u => u.CategoryId == input.CategoryId)
            .WhereIF(input.BrandId > 0, u => u.BrandId == input.BrandId)
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.Code.Contains(input.Keyword) || u.Name.Contains(input.Keyword) || u.Barcode.Contains(input.Keyword))
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>
    /// 按条码查询物料：收货、拣货、盘点扫码时用（PDA 场景也会调用这个接口）
    /// </summary>
    [DisplayName("按条码查询物料")]
    public async Task<WmsItemSkuPageVo?> GetByBarcode([FromQuery] string barcode)
    {
        return (await Rep.GetFirstAsync(u => u.Barcode == barcode && u.Status == StatusEnum.Enable))?.Adapt<WmsItemSkuPageVo>();
    }

    /// <summary>
    /// 新增：校验编码与条码不重复（唯一索引兜底，这里给出更友好的中文提示），且必须挂末级分类
    /// </summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增物料")]
    public override async Task<long> Add(WmsItemSku entity)
    {
        // 编码留空则按物料名称自动生成（须在下面的编码查重之前赋值）
        entity.Code = await WmsAutoCodeHelper.EnsureAsync(entity.Code, entity.Name, c => Rep.IsAnyAsync(u => u.Code == c));
        if (await Rep.IsAnyAsync(u => u.Code == entity.Code)) throw Oops.Oh("物料编码已存在");
        if (!string.IsNullOrWhiteSpace(entity.Barcode) && await Rep.IsAnyAsync(u => u.Barcode == entity.Barcode))
            throw Oops.Oh("物料条码已存在");
        await CheckLeafCategoryAsync(entity.CategoryId);
        CheckSkuExtFields(entity);

        await Rep.InsertAsync(entity);
        return entity.Id;
    }

    /// <summary>编辑：编码/条码唯一 + 必须挂末级分类（防止把物料挂到父分类上）；
    /// 打开/关闭批次、SN 开关前校验库存与台账，避免中途改变记账口径造成库存碎片或 SN 悬空</summary>
    [ApiDescriptionSettings(Name = "Update"), HttpPost]
    [DisplayName("编辑物料")]
    public override async Task<bool> Update(WmsItemSku entity)
    {
        if (await Rep.IsAnyAsync(u => u.Code == entity.Code && u.Id != entity.Id)) throw Oops.Oh("物料编码已存在");
        if (!string.IsNullOrWhiteSpace(entity.Barcode) && await Rep.IsAnyAsync(u => u.Barcode == entity.Barcode && u.Id != entity.Id))
            throw Oops.Oh("物料条码已存在");
        await CheckLeafCategoryAsync(entity.CategoryId);
        CheckSkuExtFields(entity);
        await CheckTraceSwitchChangeAsync(entity);

        var affected = await Rep.AsUpdateable(entity).IgnoreColumns(true).ExecuteCommandAsync() > 0;

        // IgnoreColumns(true) 只更新非 null 列：尺寸/保质期被清空（null）时要显式置空，否则旧值会残留
        if (entity.Length is null || entity.Width is null || entity.Height is null || entity.ShelfLifeDays is null)
        {
            await Rep.AsUpdateable()
                .SetColumns(u => new WmsItemSku
                {
                    Length = entity.Length,
                    Width = entity.Width,
                    Height = entity.Height,
                    ShelfLifeDays = entity.ShelfLifeDays,
                })
                .Where(u => u.Id == entity.Id)
                .ExecuteCommandAsync();
        }

        return affected;
    }

    /// <summary>
    /// 校验并规整物料扩展字段：
    ///   · 长/宽/高为 mm，不能填负数（空表示未维护）；
    ///   · 保质期只对批次管理有意义，未启用批次管理时清空，避免页面隐藏后残留旧值；
    ///   · 保质期非正数按「未填」处理，入库时不做临期计算。
    /// </summary>
    private static void CheckSkuExtFields(WmsItemSku entity)
    {
        if (entity.Length is < 0 || entity.Width is < 0 || entity.Height is < 0) throw Oops.Oh("物料尺寸不能为负数");
        if (!entity.IsBatchManage) entity.ShelfLifeDays = null;
        if (entity.ShelfLifeDays is <= 0) entity.ShelfLifeDays = null;
    }

    /// <summary>
    /// 追溯开关保护（只在「切换」时校验，普通编辑不额外查库）：
    ///   · 关闭批次管理：已有在库数量或批次档案 → 拒绝（新入库会落到空批次，历史库存被拆散）；
    ///   · 启用 SN 管理：已有在库数量 → 拒绝（存量货没有 SN 可登记，台账必然缺件）；
    ///   · 关闭 SN 管理：仍有在库序列号 → 拒绝（SN 台账悬空，无法继续核销）。
    /// 规则拆成独立方法，后续若要改成「允许但提示」只改这里。
    /// </summary>
    private async Task CheckTraceSwitchChangeAsync(WmsItemSku entity)
    {
        var old = await Rep.GetByIdAsync(entity.Id) ?? throw Oops.Oh("物料不存在");

        if (old.IsBatchManage && !entity.IsBatchManage && await HasBatchTraceAsync(entity.Id))
            throw Oops.Oh("该物料已有库存或批次记录，不能关闭批次管理");

        if (!old.IsSnManage && entity.IsSnManage && await HasStockAsync(entity.Id))
            throw Oops.Oh("该物料已有库存，不能启用 SN 序列号管理");

        if (old.IsSnManage && !entity.IsSnManage && await _snService.HasInStockAsync(entity.Id))
            throw Oops.Oh("该物料仍有在库序列号，不能关闭 SN 序列号管理");
    }

    /// <summary>是否已有库存/批次痕迹：库存数量 &gt; 0 或存在批次档案（二者任一都说明已按批次记账）</summary>
    private async Task<bool> HasBatchTraceAsync(long skuId)
    {
        if (await HasStockAsync(skuId)) return true;
        return await Rep.ChangeRepository<SqlSugarRepository<WmsBatch>>().IsAnyAsync(u => u.SkuId == skuId);
    }

    /// <summary>是否有在库数量（Qty &gt; 0，冻结量不影响判断）</summary>
    private async Task<bool> HasStockAsync(long skuId)
        => await Rep.ChangeRepository<SqlSugarRepository<WmsInventory>>().IsAnyAsync(u => u.SkuId == skuId && u.Qty > 0);

    /// <summary>
    /// 校验物料必须挂在「最末级分类」上：分类必须存在，且其下不能再有子分类
    /// （与前端「非末级分类禁用新增商品按钮」呼应，保证数据规则不被接口绕过）
    /// </summary>
    private async Task CheckLeafCategoryAsync(long categoryId)
    {
        if (categoryId <= 0) throw Oops.Oh("请选择物料分类");

        var categoryRepo = Rep.ChangeRepository<SqlSugarRepository<WmsItemCategory>>();
        if (!await categoryRepo.IsAnyAsync(u => u.Id == categoryId)) throw Oops.Oh("物料分类不存在");
        if (await categoryRepo.IsAnyAsync(u => u.ParentId == categoryId))
            throw Oops.Oh("该分类下还有子分类，请选择最末级分类");
    }
}
