namespace Wms.Application;

// ============================================================================
// WMS 菜单授权种子数据
//
// 【为什么需要这两个类】
//   框架的 SysTenantMenuSeedData / SysRoleMenuSeedData 是按「类名 == SysMenuSeedData」
//   去扫描菜单种子的（见 SysTenantService.GetSeedDataTypes），所以 Wms.Application 里的
//   WmsMenuSeedData 不会被它们自动收录，必须自己把菜单挂到租户和角色上，
//   否则新建租户或非超管角色登录时看不到 WMS 菜单。
// ============================================================================

/// <summary>WMS 租户菜单授权：把 WMS 菜单挂到默认租户</summary>
[IgnoreUpdateSeed] // 启动只增不改：手工调过的租户授权不被刷回；恢复种子覆盖时注释本行重启（详见 WmsMenuSeedData 文件头【启动行为开关】）
public class WmsTenantMenuSeedData : ISqlSugarEntitySeedData<SysTenantMenu>
{
    public IEnumerable<SysTenantMenu> HasData()
    {
        // 与框架 SysTenantMenuSeedData 保持同一套 Id 生成规则，避免主键冲突
        return new WmsMenuSeedData().HasData()
            .Select(u => new SysTenantMenu
            {
                Id = CommonUtil.GetFixedHashCode("" + SqlSugarConst.DefaultTenantId + u.Id, 1300000000000),
                TenantId = SqlSugarConst.DefaultTenantId,
                MenuId = u.Id
            });
    }
}

/// <summary>
/// WMS 角色菜单授权
/// 说明：超管账号本身可见全部菜单与全部按钮权限，这里只为「默认角色」补齐 WMS 菜单，
///       其他业务角色请在「系统管理 → 角色管理 → 授权菜单」中按需勾选。
/// </summary>
[IgnoreUpdateSeed] // 启动只增不改：手工调过的角色授权不被刷回；恢复种子覆盖时注释本行重启（详见 WmsMenuSeedData 文件头【启动行为开关】）
public class WmsRoleMenuSeedData : ISqlSugarEntitySeedData<SysRoleMenu>
{
    public IEnumerable<SysRoleMenu> HasData()
    {
        var roleList = new SysRoleSeedData().HasData().ToList();
        if (roleList.Count == 0) return Enumerable.Empty<SysRoleMenu>();

        var menuList = new WmsMenuSeedData().HasData().ToList();

        // 只授权给第一个角色（默认角色），Id 生成规则与框架一致
        return menuList.Select(u => new SysRoleMenu
        {
            Id = CommonUtil.GetFixedHashCode($"{roleList[0].Id}{u.Id}", 1300000000000),
            RoleId = roleList[0].Id,
            MenuId = u.Id
        });
    }
}
