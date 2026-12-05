namespace Wms.Application;

/// <summary>拣货异常上报入参</summary>
public class PickAbnormalInput
{
    /// <summary>拣货任务Id</summary>
    public long Id { get; set; }

    /// <summary>异常原因（缺货 / 破损 / 库位不符 / 实物与账面不一致等）</summary>
    public string Reason { get; set; } = "";
}
