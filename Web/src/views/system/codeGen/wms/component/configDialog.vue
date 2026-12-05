<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1100px" title="代码生成配置">
		<el-tabs v-model="state.activeTab">
			<el-tab-pane label="基础信息" name="basic">
				<el-form ref="formRef" :model="state.form" :rules="rules" label-width="110px">
					<el-row :gutter="20">
						<el-col :span="12">
							<el-form-item label="数据库表">
								<el-input v-model="state.form.tableName" disabled />
							</el-form-item>
						</el-col>
						<el-col :span="12">
							<el-form-item label="表注释">
								<el-input v-model="state.form.tableComment" disabled />
							</el-form-item>
						</el-col>
						<el-col :span="12">
							<el-form-item label="业务名" prop="businessName">
								<el-input v-model="state.form.businessName" placeholder="如：品牌管理" />
							</el-form-item>
						</el-col>
						<el-col :span="12">
							<el-form-item label="实体类名" prop="className">
								<el-input v-model="state.form.className" placeholder="如：WmsBrand" />
							</el-form-item>
						</el-col>
						<el-col :span="12">
							<el-form-item label="模块目录" prop="moduleName">
								<el-select v-model="state.form.moduleName" class="w100" filterable allow-create placeholder="选择模块目录">
									<el-option v-for="item in state.options.modules" :key="item.value" :label="item.label" :value="item.value" />
								</el-select>
							</el-form-item>
						</el-col>
						<el-col :span="12">
							<el-form-item label="作者">
								<el-input v-model="state.form.authorName" />
							</el-form-item>
						</el-col>
						<el-col :span="12">
							<el-form-item label="菜单上级Id">
								<el-input-number v-model="state.form.menuParentId" :min="0" class="w100" />
							</el-form-item>
						</el-col>
						<el-col :span="12">
							<el-form-item label="菜单图标">
								<el-input v-model="state.form.icon" placeholder="如：ele-Menu" />
							</el-form-item>
						</el-col>
						<el-col :span="24">
							<el-alert type="info" :closable="false" show-icon>
								<template #title>
									实体基类：{{ state.form.baseClass }}；服务基类：{{ state.form.serviceBase }}（由表内是否存在 is_delete 自动推断）
								</template>
							</el-alert>
						</el-col>
					</el-row>
				</el-form>
			</el-tab-pane>

			<el-tab-pane label="字段配置" name="fields">
				<el-alert type="info" :closable="false" show-icon style="margin-bottom: 10px">
					<template #title>列表 / 查询 / 表单 / 必填 决定生成代码里出现哪些字段；控件与查询方式决定前端用什么组件（查询方式随「查询」开关启用）。</template>
				</el-alert>
				<el-table :data="visibleColumns" border height="460px" size="small">
					<el-table-column prop="columnName" label="列名" width="150" show-overflow-tooltip />
					<el-table-column prop="propertyName" label="属性名" width="130" show-overflow-tooltip />
					<el-table-column label="标签" width="150">
						<template #default="scope"><el-input v-model="scope.row.label" size="small" /></template>
					</el-table-column>
					<el-table-column prop="cSharpType" label="类型" width="100" show-overflow-tooltip />
					<el-table-column label="列表" width="55" align="center">
						<template #default="scope"><el-checkbox v-model="scope.row.isList" /></template>
					</el-table-column>
					<el-table-column label="查询" width="55" align="center">
						<template #default="scope"><el-checkbox v-model="scope.row.isQuery" /></template>
					</el-table-column>
					<el-table-column label="表单" width="55" align="center">
						<template #default="scope"><el-checkbox v-model="scope.row.isEdit" /></template>
					</el-table-column>
					<el-table-column label="必填" width="55" align="center">
						<template #default="scope"><el-checkbox v-model="scope.row.isRequired" /></template>
					</el-table-column>
					<el-table-column label="控件" width="120">
						<template #default="scope">
							<el-select v-model="scope.row.htmlType" size="small">
								<el-option v-for="item in state.options.htmlTypes" :key="item.value" :label="item.label" :value="item.value" />
							</el-select>
						</template>
					</el-table-column>
					<el-table-column label="查询方式" width="105">
						<template #default="scope">
							<!-- 联动置灰：未勾选「查询」的字段不生成查询条件，查询方式自然无意义 -->
							<el-select v-model="scope.row.queryType" size="small" :disabled="!scope.row.isQuery">
								<el-option v-for="item in state.options.queryTypes" :key="item.value" :label="item.label" :value="item.value" />
							</el-select>
						</template>
					</el-table-column>
					<el-table-column label="字典编码" width="140">
						<template #default="scope"><el-input v-model="scope.row.dictType" size="small" placeholder="如 StatusEnum" /></template>
					</el-table-column>
				</el-table>
			</el-tab-pane>
		</el-tabs>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="save">保 存</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsCodeGenConfig">
	import { computed, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsCodeGenApi, type WmsCodeGenColumn, type WmsCodeGenOptions, type WmsCodeGenTable } from '/@/api/system/wmsCodeGen';

	const emits = defineEmits(['saved']);
	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		activeTab: 'basic',
		form: {} as WmsCodeGenTable,
		// 下拉选项统一由后端 GetOptions 下发（单一来源），本地不再写死清单
		options: { modules: [], htmlTypes: [], queryTypes: [] } as WmsCodeGenOptions,
	});

	const rules = {
		businessName: [{ required: true, message: '业务名不能为空', trigger: 'blur' }],
		className: [
			{ required: true, message: '实体类名不能为空', trigger: 'blur' },
			{ pattern: /^[A-Za-z_][A-Za-z0-9_]*$/, message: '必须是合法的 C# 标识符', trigger: 'blur' },
		],
		moduleName: [
			{ required: true, message: '模块目录不能为空', trigger: 'blur' },
			{ pattern: /^[A-Za-z0-9_-]+$/, message: '只能包含字母、数字、下划线、中划线', trigger: 'blur' },
		],
	};

	// 审计字段和主键由框架基类提供，不参与字段配置
	const visibleColumns = computed<WmsCodeGenColumn[]>(() => state.form.columns?.filter((u) => !u.isAudit && !u.isPrimaryKey) ?? []);

	// 首次打开时拉取可选项，之后复用缓存（选项运行期不会变）
	const loadOptions = async () => {
		if (state.options.modules.length > 0) return;
		const res = await wmsCodeGenApi.getOptions();
		state.options = (res?.data?.result ?? state.options) as WmsCodeGenOptions;
	};

	const openDialog = async (row: WmsCodeGenTable) => {
		state.form = JSON.parse(JSON.stringify(row));
		state.activeTab = 'basic';
		state.isShowDialog = true;
		await loadOptions();
	};

	const save = () => {
		formRef.value?.validate((valid: boolean) => {
			if (!valid) return;
			emits('saved', JSON.parse(JSON.stringify(state.form)));
			state.isShowDialog = false;
			ElMessage.success('配置已保存');
		});
	};

	defineExpose({ openDialog });
</script>
