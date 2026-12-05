namespace Wms.Application;

/// <summary>提交拣货入参</summary>
public class SubmitPickInput
{
    /// <summary>拣货任务Id</summary>
    public long Id { get; set; }

    /// <summary>
    /// 是否结束拣货（缺货短拣）。
    /// 默认为 false：只有全部明细拣满才自动完成；
    /// 现场确认剩余货物找不到时传 true，未拣满的明细按实拣数结案，订单转「待复核」并记录短拣数量。
    /// </summary>
    public bool Finish { get; set; }

    /// <summary>拣货员用户Id（拣货页默认当前登录用户、可手选；不传则保留原拣货员）</summary>
    public long? PickerUserId { get; set; }

    /// <summary>拣货员姓名</summary>
    public string PickerUserName { get; set; } = "";

    /// <summary>逐行实拣数量</summary>
    public List<PickDetailInput> Details { get; set; } = new();
}
