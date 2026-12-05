namespace Wms.Application;

/// <summary>
/// 通用人员下拉返回项（脱敏，只供各业务表单选人，不返回角色/机构/密码等信息）
/// </summary>
public class WmsUserSelectVo
{
    /// <summary>系统用户 Id（业务表保存它用于关联与编辑回显）</summary>
    public long Id { get; set; }

    /// <summary>账号（同名用户靠它区分）</summary>
    public string Account { get; set; } = "";

    /// <summary>真实姓名（回填到业务表的「负责人/经办人/检验员」字段）</summary>
    public string RealName { get; set; } = "";

    /// <summary>手机号码（回填到业务表的「联系电话」字段）</summary>
    public string? Phone { get; set; }

    /// <summary>下拉展示文本：姓名（账号）</summary>
    public string DisplayName { get; set; } = "";
}
