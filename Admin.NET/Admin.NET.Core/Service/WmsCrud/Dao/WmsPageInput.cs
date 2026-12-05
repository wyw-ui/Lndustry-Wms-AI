namespace Admin.NET.Core.Service;

/// <summary>
/// 基础资料分页入参基类：在框架 BasePageInput（Page/PageSize）与 BaseFilter（Keyword/Search/Filter）之上
/// 补充 WMS 常用筛选字段。子类按需继承扩展，保持前后端入参字段命名一致。
/// ⚠️ 这里不能再声明 Keyword / Status：
///   基类 BaseFilter 已有 Keyword，各业务入参又自带各自枚举的 Status——
///   同名成员在类型上并存会让 Swashbuckle 生成 Swagger 时 Type.GetProperty 抛
///   AmbiguousMatchException（/swagger 文档页直接打不开，加 new 隐藏也没用，反射不认）。
///   原则：与基类或自身扩展同名的属性一律只声明一份（Keyword 用基类的，Status 由各入参自带）。
/// </summary>
public class WmsPageInput : BasePageInput
{
    /// <summary>仓库Id（库区、库位等按仓库过滤）</summary>
    public long? WarehouseId { get; set; }
}
