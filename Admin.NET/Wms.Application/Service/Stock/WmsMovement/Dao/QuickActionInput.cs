namespace Wms.Application;

/// <summary>台账快捷操作入参</summary>
public class QuickActionInput
{
    /// <summary>库存记录Id（台账行）</summary>
    public long InventoryId { get; set; }
    /// <summary>操作类型（移库 / 冻结 / 解冻 / 损益调整）</summary>
    public WmsMovementTypeEnum Type { get; set; }
    /// <summary>数量（移库=移动数量；冻结/解冻=冻结数量；损益=调整后的目标数量）</summary>
    public decimal Qty { get; set; }
    /// <summary>目标库位Id（仅移库需要）</summary>
    public long? TargetLocationId { get; set; }
    /// <summary>操作说明</summary>
    public string Remark { get; set; } = "";
}
