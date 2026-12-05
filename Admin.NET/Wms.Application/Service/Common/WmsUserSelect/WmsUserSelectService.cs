namespace Wms.Application;

/// <summary>
/// WMS 通用人员下拉（路由 /api/wmsUserSelect/list）。
///
/// 【用途】仓库负责人、出入库经办人、质检员、盘点人等所有「从系统用户表选人」的场景统一复用，
///   各业务模块不要再自己调 SysUserApi 的分页接口，也不要各写一份用户下拉。
/// 【只读与脱敏】登录即可访问（不要求 sysUser:page 按钮权限），只返回 Id/账号/姓名/电话/展示名，
///   不含密码、角色、机构等敏感信息。
/// 【数据范围】与 SysUserService.Page 一致：排除超级管理员，非超管再排除系统管理员；
///   普通搜索只列启用用户；ids 查询用于历史数据回显，放宽状态（已停用负责人也要能显示）。
/// 【查询方式】keyword → 账号/姓名/电话模糊匹配，最多 200 条；ids → 逗号分隔的 Id 精确回显。
/// </summary>
[ApiDescriptionSettings(WmsConst.GroupName)]
public class WmsUserSelectService : IDynamicApiController, ITransient
{
    private readonly SqlSugarRepository<SysUser> _userRep;
    private readonly UserManager _userManager;

    public WmsUserSelectService(SqlSugarRepository<SysUser> userRep, UserManager userManager)
    {
        _userRep = userRep;
        _userManager = userManager;
    }

    [HttpGet]
    [DisplayName("WMS通用人员下拉")]
    public async Task<List<WmsUserSelectVo>> List([FromQuery] string? keyword = null, [FromQuery] string? ids = null)
    {
        var key = (keyword ?? "").Trim();
        var idList = (ids ?? "")
            .Split(',', StringSplitOptions.RemoveEmptyEntries)
            .Select(x => long.TryParse(x, out var v) ? v : 0)
            .Where(v => v > 0)
            .ToList();

        var rows = await _userRep.AsQueryable()
            .Where(u => u.AccountType != AccountTypeEnum.SuperAdmin)
            .WhereIF(!_userManager.SuperAdmin, u => u.AccountType != AccountTypeEnum.SysAdmin)
            // ids 是「回显已选项」专用：此时不能按启用状态过滤，否则历史负责人为空
            .WhereIF(idList.Count == 0, u => u.Status == StatusEnum.Enable)
            .WhereIF(idList.Count > 0, u => idList.Contains(u.Id))
            .WhereIF(idList.Count == 0 && key.Length > 0,
                u => u.Account.Contains(key) || u.RealName.Contains(key) || (u.Phone != null && u.Phone.Contains(key)))
            .OrderBy(u => u.RealName)
            .Take(200)
            .Select(u => new { u.Id, u.Account, u.RealName, u.Phone })
            .ToListAsync();

        // 展示名在内存里拼，避免表达式树里字符串拼接的兼容性问题
        return rows.Select(u => new WmsUserSelectVo
        {
            Id = u.Id,
            Account = u.Account ?? "",
            RealName = u.RealName ?? "",
            Phone = u.Phone,
            DisplayName = $"{(u.RealName ?? u.Account ?? "")}（{u.Account ?? ""}）"
        }).ToList();
    }
}
