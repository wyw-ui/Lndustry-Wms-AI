﻿namespace Wms.Application;

/// <summary>
/// 仓库服务（原型：系统设置 → 仓储信息 → 仓库管理）
/// 继承 <see cref="WmsCrudService{TEntity,TPageInput,TOutVo}"/> 获得标准增删改查，这里只写查询差异。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsWarehouseService : WmsHardCrudService<WmsWarehouse, WmsWarehousePageInput, WmsWarehouseVo>
{
    public WmsWarehouseService(SqlSugarRepository<WmsWarehouse> rep) : base(rep) { }

    /// <summary>查询条件：关键字 / 类型 / 状态</summary>
    protected override ISugarQueryable<WmsWarehouse> ApplyFilter(ISugarQueryable<WmsWarehouse> query, WmsWarehousePageInput input)
    {
        return query
            .WhereIF(!string.IsNullOrWhiteSpace(input.Keyword),
                u => u.Name.Contains(input.Keyword) || u.Code.Contains(input.Keyword))
            .WhereIF(input.Type != null, u => u.Type == input.Type)
            .WhereIF(input.Status != null, u => u.Status == input.Status);
    }

    /// <summary>
    /// 新增仓库：① 编码留空则按仓库名称自动生成 → ② 复用基类统一新增入口。
    /// 与批次号「留空自动生成」口径一致；用户手工填了编码则原样保留。
    /// </summary>
    [ApiDescriptionSettings(Name = "Add"), HttpPost]
    [DisplayName("新增仓库")]
    public override async Task<long> Add(WmsWarehouse entity)
    {
        await EnsureCodeAsync(entity);
        return await base.Add(entity);
    }

    /// <summary>
    /// 确保仓库编码有值：① 已填直接保留（允许手工覆盖）；② 未填但名称为空则拦截；
    /// ③ 以仓库名为入参调用 EnglishCodeGenerator 生成「拼音/英文 + 随机码」，查重后写入（最多重试 3 次防唯一键冲突）。
    /// </summary>
    private async Task EnsureCodeAsync(WmsWarehouse entity)
    {
        // ① 用户手工填写了编码 → 保留，不覆盖
        if (!string.IsNullOrWhiteSpace(entity.Code)) return;

        // ② 自动生成依赖仓库名称
        if (string.IsNullOrWhiteSpace(entity.Name)) throw Oops.Oh("仓库名称不能为空");

        // ③ 随机码极小概率撞车：重试 3 次并查库校验，仍冲突则提示手工填写
        for (var i = 0; i < 3; i++)
        {
            var code = EnglishCodeGenerator.Generate(entity.Name);
            if (!await Rep.IsAnyAsync(u => u.Code == code))
            {
                entity.Code = code;
                return;
            }
        }
        throw Oops.Oh("自动生成的仓库编码重复，请手工填写仓库编码");
    }
}
