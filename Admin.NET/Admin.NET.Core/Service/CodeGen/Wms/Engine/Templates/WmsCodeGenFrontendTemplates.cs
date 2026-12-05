using System.Text;

namespace Admin.NET.Core.Service;

// ============================================================================
// 代码生成器 · 前端模板
//
// 生成结果对齐 WMS 现有页面：
//   api      -> 复用 createCrudApi，一行一个模块
//   index    -> useWmsTable + 查询区 + 列表区 + 分页
//   edit     -> el-dialog + 动态表单控件
// 查询/列表/表单字段都由字段配置里的 IsQuery/IsList/IsEdit 控制。
// ============================================================================

internal static class WmsCodeGenFrontendTemplates
{
    /// <summary>生成前端 API 文件</summary>
    public static string Api(WmsCodeGenTable table)
    {
        var camel = WmsCodeGenNaming.ToCamel(table.ClassName);
        var sb = new StringBuilder();
        sb.AppendLine("import { createCrudApi } from '/@/api/wms';");
        sb.AppendLine();
        sb.AppendLine($"// 代码生成器生成：{table.BusinessName}");
        sb.AppendLine($"export const {camel}Api = createCrudApi('/api/{camel}');");
        return sb.ToString();
    }

    /// <summary>生成列表页</summary>
    public static string Index(WmsCodeGenTable table)
    {
        var camel = WmsCodeGenNaming.ToCamel(table.ClassName);
        var sb = new StringBuilder();
        sb.AppendLine("<template>");
        sb.AppendLine("\t<div class=\"wms-container\">");
        sb.AppendLine("\t\t<!-- 查询区 -->");
        sb.AppendLine("\t\t<el-card shadow=\"hover\" class=\"card-tight\">");
        sb.AppendLine("\t\t\t<el-form :inline=\"true\">");
        sb.AppendLine("\t\t\t\t<el-form-item label=\"关键字\">");
        sb.AppendLine($"\t\t\t\t\t<el-input v-model=\"queryParams.keyword\" placeholder=\"{Escape(KeywordHint(table))}\" clearable @keyup.enter=\"handleQuery\" style=\"width: 200px\" />");
        sb.AppendLine("\t\t\t\t</el-form-item>");

        foreach (var column in QueryColumns(table))
            AppendQueryItem(sb, column);

        sb.AppendLine("\t\t\t\t<el-form-item>");
        sb.AppendLine("\t\t\t\t\t<el-button-group>");
        sb.AppendLine($"\t\t\t\t\t\t<el-button type=\"primary\" icon=\"ele-Search\" @click=\"handleQuery\" v-auth=\"'{camel}:page'\">查询</el-button>");
        sb.AppendLine("\t\t\t\t\t\t<el-button icon=\"ele-Refresh\" @click=\"resetQuery\">重置</el-button>");
        sb.AppendLine("\t\t\t\t\t</el-button-group>");
        sb.AppendLine("\t\t\t\t</el-form-item>");
        sb.AppendLine("\t\t\t\t<el-form-item>");
        sb.AppendLine($"\t\t\t\t\t<el-button type=\"primary\" icon=\"ele-Plus\" @click=\"openAdd\" v-auth=\"'{camel}:add'\">新增</el-button>");
        sb.AppendLine("\t\t\t\t</el-form-item>");
        sb.AppendLine("\t\t\t</el-form>");
        sb.AppendLine("\t\t</el-card>");
        sb.AppendLine();
        sb.AppendLine("\t\t<!-- 列表区 -->");
        sb.AppendLine("\t\t<el-card class=\"full-table\" shadow=\"hover\" style=\"margin-top: 5px\">");
        sb.AppendLine("\t\t\t<el-table :data=\"rows\" style=\"width: 100%\" v-loading=\"loading\" border>");
        sb.AppendLine("\t\t\t\t<el-table-column type=\"index\" label=\"序号\" width=\"60\" align=\"center\" />");

        foreach (var column in ListColumns(table))
            AppendTableColumn(sb, column);

        sb.AppendLine("\t\t\t\t<el-table-column label=\"操作\" width=\"160\" fixed=\"right\" align=\"center\">");
        sb.AppendLine("\t\t\t\t\t<template #default=\"scope\">");
        sb.AppendLine($"\t\t\t\t\t\t<el-button icon=\"ele-Edit\" text type=\"primary\" @click=\"openEdit(scope.row)\" v-auth=\"'{camel}:update'\">编辑</el-button>");
        sb.AppendLine($"\t\t\t\t\t\t<el-button icon=\"ele-Delete\" text type=\"danger\" @click=\"del(scope.row)\" v-auth=\"'{camel}:delete'\">删除</el-button>");
        sb.AppendLine("\t\t\t\t\t</template>");
        sb.AppendLine("\t\t\t\t</el-table-column>");
        sb.AppendLine("\t\t\t</el-table>");
        sb.AppendLine();
        sb.AppendLine("\t\t\t<el-pagination");
        sb.AppendLine("\t\t\t\tsize=\"small\"");
        sb.AppendLine("\t\t\t\tbackground");
        sb.AppendLine("\t\t\t\tv-model:currentPage=\"page\"");
        sb.AppendLine("\t\t\t\tv-model:page-size=\"pageSize\"");
        sb.AppendLine("\t\t\t\t:total=\"total\"");
        sb.AppendLine("\t\t\t\t:page-sizes=\"[10, 20, 50, 100]\"");
        sb.AppendLine("\t\t\t\t@size-change=\"handleSizeChange\"");
        sb.AppendLine("\t\t\t\t@current-change=\"handleCurrentChange\"");
        sb.AppendLine("\t\t\t\tlayout=\"total, sizes, prev, pager, next, jumper\"");
        sb.AppendLine("\t\t\t/>");
        sb.AppendLine("\t\t</el-card>");
        sb.AppendLine();
        sb.AppendLine($"\t\t<Edit{table.ClassName} ref=\"editRef\" :title=\"editTitle\" @handle-query=\"handleQuery\" />");
        sb.AppendLine("\t</div>");
        sb.AppendLine("</template>");
        sb.AppendLine();
        sb.AppendLine($"<script lang=\"ts\" setup name=\"{camel}\">");
        sb.AppendLine("\t// ============================================================================");
        sb.AppendLine($"\t// {table.BusinessName}（代码生成器生成）");
        sb.AppendLine("\t// 列表通用逻辑交给 useWmsTable，页面只关心查询条件和展示列。");
        sb.AppendLine("\t// ============================================================================");
        sb.AppendLine("\timport { onMounted, ref } from 'vue';");
        sb.AppendLine("\timport { ElMessage } from 'element-plus';");
        sb.AppendLine($"\timport Edit{table.ClassName} from './component/edit{table.ClassName}.vue';");
        sb.AppendLine("\timport { useWmsTable, confirmDelete } from '../../common/useWmsTable';");
        sb.AppendLine($"\timport {{ {camel}Api }} from '/@/api/wms/{camel}';");
        sb.AppendLine();
        sb.AppendLine($"\tconst {{ loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange }} = useWmsTable((p) => {camel}Api.getPage(p));");
        sb.AppendLine();
        sb.AppendLine("\tconst editRef = ref();");
        sb.AppendLine("\tconst editTitle = ref('');");
        sb.AppendLine();
        sb.AppendLine("\tonMounted(() => handleQuery());");
        sb.AppendLine();
        sb.AppendLine("\tconst openAdd = () => {");
        sb.AppendLine($"\t\teditTitle.value = '添加{table.BusinessName}';");
        sb.AppendLine($"\t\teditRef.value?.openDialog({DefaultForm(table)});");
        sb.AppendLine("\t};");
        sb.AppendLine();
        sb.AppendLine("\tconst openEdit = (row: any) => {");
        sb.AppendLine($"\t\teditTitle.value = '编辑{table.BusinessName}';");
        sb.AppendLine("\t\teditRef.value?.openDialog(row);");
        sb.AppendLine("\t};");
        sb.AppendLine();
        sb.AppendLine("\tconst del = async (row: any) => {");
        sb.AppendLine($"\t\tif (!(await confirmDelete('删除{table.BusinessName}', `确定删除【${{row.{DeleteLabelProperty(table)}}}】?`))) return;");
        sb.AppendLine($"\t\tawait {camel}Api.remove(row.id);");
        sb.AppendLine("\t\tElMessage.success('删除成功');");
        sb.AppendLine("\t\thandleQuery();");
        sb.AppendLine("\t};");
        sb.AppendLine("</script>");
        return sb.ToString();
    }

    /// <summary>生成新增/编辑弹窗</summary>
    public static string EditDialog(WmsCodeGenTable table)
    {
        var camel = WmsCodeGenNaming.ToCamel(table.ClassName);
        var sb = new StringBuilder();
        sb.AppendLine("<template>");
        sb.AppendLine("\t<el-dialog v-model=\"state.isShowDialog\" draggable :close-on-click-modal=\"false\" width=\"700px\">");
        sb.AppendLine("\t\t<template #header>");
        sb.AppendLine("\t\t\t<div style=\"color: #fff\">");
        sb.AppendLine("\t\t\t\t<el-icon size=\"16\" style=\"margin-right: 3px; display: inline; vertical-align: middle\"> <ele-Edit /> </el-icon>");
        sb.AppendLine("\t\t\t\t<span> {{ props.title }} </span>");
        sb.AppendLine("\t\t\t</div>");
        sb.AppendLine("\t\t</template>");
        sb.AppendLine();
        sb.AppendLine("\t\t<el-form :model=\"state.ruleForm\" ref=\"formRef\" label-width=\"auto\">");
        sb.AppendLine("\t\t\t<el-row :gutter=\"35\">");

        foreach (var column in EditColumns(table))
            AppendFormItem(sb, column);

        sb.AppendLine("\t\t\t</el-row>");
        sb.AppendLine("\t\t</el-form>");
        sb.AppendLine();
        sb.AppendLine("\t\t<template #footer>");
        sb.AppendLine("\t\t\t<span class=\"dialog-footer\">");
        sb.AppendLine("\t\t\t\t<el-button @click=\"state.isShowDialog = false\">取 消</el-button>");
        sb.AppendLine("\t\t\t\t<el-button type=\"primary\" @click=\"submit\">确 定</el-button>");
        sb.AppendLine("\t\t\t</span>");
        sb.AppendLine("\t\t</template>");
        sb.AppendLine("\t</el-dialog>");
        sb.AppendLine("</template>");
        sb.AppendLine();
        sb.AppendLine($"<script lang=\"ts\" setup name=\"{camel}Edit\">");
        sb.AppendLine("\timport { reactive, ref } from 'vue';");
        sb.AppendLine("\timport { ElMessage } from 'element-plus';");
        sb.AppendLine($"\timport {{ {camel}Api }} from '/@/api/wms/{camel}';");
        sb.AppendLine();
        sb.AppendLine("\tconst props = defineProps({ title: String });");
        sb.AppendLine("\tconst emits = defineEmits(['handleQuery']);");
        sb.AppendLine();
        sb.AppendLine("\tconst formRef = ref();");
        sb.AppendLine("\tconst state = reactive({");
        sb.AppendLine("\t\tisShowDialog: false,");
        sb.AppendLine("\t\truleForm: {} as any,");
        sb.AppendLine("\t});");
        sb.AppendLine();
        sb.AppendLine("\tconst openDialog = (row: any) => {");
        sb.AppendLine("\t\tformRef.value?.resetFields();");
        sb.AppendLine("\t\tstate.ruleForm = JSON.parse(JSON.stringify(row));");
        sb.AppendLine("\t\tstate.isShowDialog = true;");
        sb.AppendLine("\t};");
        sb.AppendLine();
        sb.AppendLine("\tconst submit = () => {");
        sb.AppendLine("\t\tformRef.value?.validate(async (valid: boolean) => {");
        sb.AppendLine("\t\t\tif (!valid) return;");
        sb.AppendLine($"\t\t\tif (state.ruleForm.id > 0) await {camel}Api.update(state.ruleForm);");
        sb.AppendLine($"\t\t\telse await {camel}Api.add(state.ruleForm);");
        sb.AppendLine();
        sb.AppendLine("\t\t\tstate.isShowDialog = false;");
        sb.AppendLine("\t\t\tElMessage.success('保存成功');");
        sb.AppendLine("\t\t\temits('handleQuery');");
        sb.AppendLine("\t\t});");
        sb.AppendLine("\t};");
        sb.AppendLine();
        sb.AppendLine("\tdefineExpose({ openDialog });");
        sb.AppendLine("</script>");
        return sb.ToString();
    }

    private static void AppendQueryItem(StringBuilder sb, WmsCodeGenColumn column)
    {
        var prop = WmsCodeGenNaming.ToCamel(column.PropertyName);
        sb.AppendLine($"\t\t\t\t<el-form-item label=\"{Escape(column.Label)}\">");

        switch (column.HtmlType)
        {
            case "dict":
                sb.AppendLine($"\t\t\t\t\t<g-sys-dict v-model=\"queryParams.{prop}\" code=\"{Escape(column.DictType)}\" render-as=\"select\" clearable placeholder=\"全部\" style=\"width: 130px\" />");
                break;

            case "date":
                sb.AppendLine($"\t\t\t\t\t<el-date-picker v-model=\"queryParams.{prop}\" type=\"date\" value-format=\"YYYY-MM-DD\" placeholder=\"选择日期\" clearable style=\"width: 150px\" />");
                break;

            case "datetime":
                sb.AppendLine($"\t\t\t\t\t<el-date-picker v-model=\"queryParams.{prop}\" type=\"datetime\" value-format=\"YYYY-MM-DD HH:mm:ss\" placeholder=\"选择时间\" clearable style=\"width: 180px\" />");
                break;

            case "number":
            case "decimal":
                sb.AppendLine($"\t\t\t\t\t<el-input-number v-model=\"queryParams.{prop}\" controls-position=\"right\" placeholder=\"{Escape(column.Label)}\" style=\"width: 150px\" />");
                break;

            case "switch":
                sb.AppendLine($"\t\t\t\t\t<el-select v-model=\"queryParams.{prop}\" clearable placeholder=\"全部\" style=\"width: 120px\">");
                sb.AppendLine("\t\t\t\t\t\t<el-option label=\"是\" :value=\"true\" />");
                sb.AppendLine("\t\t\t\t\t\t<el-option label=\"否\" :value=\"false\" />");
                sb.AppendLine("\t\t\t\t\t</el-select>");
                break;

            default:
                sb.AppendLine($"\t\t\t\t\t<el-input v-model=\"queryParams.{prop}\" placeholder=\"{Escape(column.Label)}\" clearable @keyup.enter=\"handleQuery\" style=\"width: 160px\" />");
                break;
        }

        sb.AppendLine("\t\t\t\t</el-form-item>");
    }

    private static void AppendTableColumn(StringBuilder sb, WmsCodeGenColumn column)
    {
        var prop = WmsCodeGenNaming.ToCamel(column.PropertyName);
        switch (column.HtmlType)
        {
            case "dict":
                sb.AppendLine($"\t\t\t\t<el-table-column label=\"{Escape(column.Label)}\" width=\"100\" align=\"center\">");
                sb.AppendLine($"\t\t\t\t\t<template #default=\"scope\"><g-sys-dict v-model=\"scope.row.{prop}\" code=\"{Escape(column.DictType)}\" /></template>");
                sb.AppendLine("\t\t\t\t</el-table-column>");
                break;

            case "switch":
                sb.AppendLine($"\t\t\t\t<el-table-column label=\"{Escape(column.Label)}\" width=\"100\" align=\"center\">");
                sb.AppendLine($"\t\t\t\t\t<template #default=\"scope\">{{{{ scope.row.{prop} ? '是' : '否' }}}}</template>");
                sb.AppendLine("\t\t\t\t</el-table-column>");
                break;

            case "date":
                sb.AppendLine($"\t\t\t\t<el-table-column prop=\"{prop}\" label=\"{Escape(column.Label)}\" width=\"120\" align=\"center\" show-overflow-tooltip />");
                break;

            case "datetime":
                sb.AppendLine($"\t\t\t\t<el-table-column prop=\"{prop}\" label=\"{Escape(column.Label)}\" width=\"165\" align=\"center\" show-overflow-tooltip />");
                break;

            case "number":
            case "decimal":
                sb.AppendLine($"\t\t\t\t<el-table-column prop=\"{prop}\" label=\"{Escape(column.Label)}\" width=\"120\" align=\"center\" show-overflow-tooltip />");
                break;

            default:
                var width = column.PropertyName.Equals("Code", StringComparison.OrdinalIgnoreCase) ? "width=\"140\"" : "min-width=\"150\"";
                sb.AppendLine($"\t\t\t\t<el-table-column prop=\"{prop}\" label=\"{Escape(column.Label)}\" {width} align=\"center\" show-overflow-tooltip />");
                break;
        }
    }

    private static void AppendFormItem(StringBuilder sb, WmsCodeGenColumn column)
    {
        var prop = WmsCodeGenNaming.ToCamel(column.PropertyName);
        var span = column.HtmlType == "textarea" ? "24" : "12";
        var rules = column.IsRequired
            ? $" :rules=\"[{{ required: true, message: '{Escape(column.Label)}不能为空', trigger: 'blur' }}]\""
            : "";

        sb.AppendLine($"\t\t\t\t<el-col :xs=\"24\" :sm=\"{span}\" :md=\"{span}\" :lg=\"{span}\" :xl=\"{span}\" class=\"mb20\">");
        sb.AppendLine($"\t\t\t\t\t<el-form-item label=\"{Escape(column.Label)}\" prop=\"{prop}\"{rules}>");

        switch (column.HtmlType)
        {
            case "dict":
                sb.AppendLine($"\t\t\t\t\t\t<g-sys-dict v-model=\"state.ruleForm.{prop}\" code=\"{Escape(column.DictType)}\" render-as=\"radio\" />");
                break;

            case "switch":
                sb.AppendLine($"\t\t\t\t\t\t<el-switch v-model=\"state.ruleForm.{prop}\" />");
                break;

            case "date":
                sb.AppendLine($"\t\t\t\t\t\t<el-date-picker v-model=\"state.ruleForm.{prop}\" type=\"date\" value-format=\"YYYY-MM-DD\" placeholder=\"选择{Escape(column.Label)}\" style=\"width: 100%\" />");
                break;

            case "datetime":
                sb.AppendLine($"\t\t\t\t\t\t<el-date-picker v-model=\"state.ruleForm.{prop}\" type=\"datetime\" value-format=\"YYYY-MM-DD HH:mm:ss\" placeholder=\"选择{Escape(column.Label)}\" style=\"width: 100%\" />");
                break;

            case "number":
                sb.AppendLine($"\t\t\t\t\t\t<el-input-number v-model=\"state.ruleForm.{prop}\" class=\"w100\" />");
                break;

            case "decimal":
                sb.AppendLine($"\t\t\t\t\t\t<el-input-number v-model=\"state.ruleForm.{prop}\" class=\"w100\" :precision=\"4\" />");
                break;

            case "textarea":
                sb.AppendLine($"\t\t\t\t\t\t<el-input v-model=\"state.ruleForm.{prop}\" type=\"textarea\" :rows=\"3\" placeholder=\"{Escape(column.Label)}\" clearable />");
                break;

            default:
                sb.AppendLine($"\t\t\t\t\t\t<el-input v-model=\"state.ruleForm.{prop}\" placeholder=\"{Escape(column.Label)}\" clearable />");
                break;
        }

        sb.AppendLine("\t\t\t\t\t</el-form-item>");
        sb.AppendLine("\t\t\t\t</el-col>");
    }

    private static List<WmsCodeGenColumn> QueryColumns(WmsCodeGenTable table)
    {
        // 与后端 PageInput 同源排除（WmsPageInput 已提供 WarehouseId、BaseFilter 已提供 Keyword），
        // 保证「前端渲染的查询项」与「后端接收的入参」一一对应
        return table.Columns
            .Where(u => u.IsQuery && !u.IsAudit && !u.IsPrimaryKey && u.HtmlType != "binary")
            .Where(u => !WmsCodeGenConst.ReservedInputProperties.Contains(u.PropertyName, StringComparer.OrdinalIgnoreCase))
            .ToList();
    }

    private static List<WmsCodeGenColumn> ListColumns(WmsCodeGenTable table)
    {
        return table.Columns.Where(u => u.IsList && !u.IsAudit && !u.IsPrimaryKey && u.HtmlType != "binary").ToList();
    }

    private static List<WmsCodeGenColumn> EditColumns(WmsCodeGenTable table)
    {
        return table.Columns.Where(u => u.IsEdit && !u.IsAudit && !u.IsPrimaryKey && u.HtmlType != "binary").ToList();
    }

    private static string KeywordHint(WmsCodeGenTable table)
    {
        // 名单与后端过滤一致（WmsCodeGenConst.KeywordColumns），避免前端提示与后端实际检索列不符
        var names = table.Columns
            .Where(u => !u.IsAudit && u.CSharpType == "string")
            .Where(u => WmsCodeGenConst.KeywordColumns.Contains(u.ColumnName, StringComparer.OrdinalIgnoreCase))
            .Select(u => u.Label)
            .ToList();

        return names.Count > 0 ? string.Join("/", names) : table.BusinessName;
    }

    /// <summary>新增表单的默认值（状态默认启用、排序号默认 100，取自 WmsCodeGenConst）</summary>
    private static string DefaultForm(WmsCodeGenTable table)
    {
        var defaults = new List<string>();
        var status = table.Columns.FirstOrDefault(u => u.DictType == WmsCodeGenConst.DefaultDictType && u.PropertyName.Equals("Status", StringComparison.OrdinalIgnoreCase));
        if (status != null) defaults.Add($"status: {WmsCodeGenConst.DefaultStatus}");

        var orderNo = table.Columns.FirstOrDefault(u => u.PropertyName.Equals("OrderNo", StringComparison.OrdinalIgnoreCase));
        if (orderNo != null) defaults.Add($"orderNo: {WmsCodeGenConst.DefaultOrderNo}");

        return defaults.Count > 0 ? "{ " + string.Join(", ", defaults) + " }" : "{}";
    }

    /// <summary>删除确认文案优先取 name，其次 code（名单与关键字检索列共用）</summary>
    private static string DeleteLabelProperty(WmsCodeGenTable table)
    {
        var name = table.Columns.FirstOrDefault(u => u.ColumnName.Equals("name", StringComparison.OrdinalIgnoreCase))
            ?? table.Columns.FirstOrDefault(u => u.ColumnName.Equals("code", StringComparison.OrdinalIgnoreCase));

        return name == null ? "id" : WmsCodeGenNaming.ToCamel(name.PropertyName);
    }

    private static string Escape(string value) => WmsCodeGenNaming.EscapeCSharp(value).Replace("`", "\\`");
}
