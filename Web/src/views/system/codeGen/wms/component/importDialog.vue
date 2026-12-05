<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="820px" title="从数据库导入表">
		<div class="import-toolbar">
			<el-select v-model="state.configId" style="width: 220px" @change="loadTables">
				<el-option v-for="item in state.dbList" :key="item.configId" :label="`${item.dbNickName}（${item.dbType}）`" :value="item.configId" />
			</el-select>
			<el-input v-model="state.keyword" placeholder="表名/表注释" clearable style="width: 240px" @keyup.enter="loadTables" />
			<el-button type="primary" icon="ele-Search" @click="loadTables">查询</el-button>
		</div>

		<el-table
			ref="tableRef"
			:data="state.rows"
			v-loading="state.loading"
			border
			height="420px"
			row-key="tableName"
			@selection-change="handleSelectionChange"
		>
			<el-table-column type="selection" width="48" align="center" :selectable="isSelectable" />
			<el-table-column prop="tableName" label="表名" min-width="220" show-overflow-tooltip />
			<el-table-column prop="tableComment" label="表注释" min-width="200" show-overflow-tooltip />
			<el-table-column prop="className" label="实体类名" width="180" show-overflow-tooltip />
		</el-table>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" :disabled="state.selected.length === 0" @click="confirm">导入（{{ state.selected.length }}）</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsCodeGenImport">
	import { computed, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsCodeGenApi, type WmsCodeGenDbOption, type WmsCodeGenTableOption } from '/@/api/system/wmsCodeGen';

	const emits = defineEmits(['confirm']);
	const props = defineProps<{ importedNames: string[] }>();

	const tableRef = ref();
	const state = reactive({
		isShowDialog: false,
		loading: false,
		configId: '',
		keyword: '',
		dbList: [] as WmsCodeGenDbOption[],
		rows: [] as WmsCodeGenTableOption[],
		selected: [] as WmsCodeGenTableOption[],
	});

	const importedSet = computed(() => new Set(props.importedNames));

	const isSelectable = (row: WmsCodeGenTableOption) => !importedSet.value.has(row.tableName);

	const loadTables = async () => {
		state.loading = true;
		try {
			const res = await wmsCodeGenApi.getTableList({ configId: state.configId, keyword: state.keyword });
			state.rows = (res?.data?.result ?? []) as WmsCodeGenTableOption[];
		} finally {
			state.loading = false;
		}
	};

	const openDialog = async () => {
		state.isShowDialog = true;
		state.keyword = '';
		state.selected = [];
		if (state.dbList.length === 0) {
			const res = await wmsCodeGenApi.getDbList();
			state.dbList = (res?.data?.result ?? []) as WmsCodeGenDbOption[];
			state.configId = state.configId || state.dbList[0]?.configId || '';
		}
		await loadTables();
	};

	const handleSelectionChange = (rows: WmsCodeGenTableOption[]) => {
		state.selected = rows;
	};

	const confirm = () => {
		if (state.selected.length === 0) {
			ElMessage.warning('请先选择要导入的表');
			return;
		}
		emits('confirm', {
			configId: state.configId,
			tableNames: state.selected.map((u) => u.tableName),
		});
		state.isShowDialog = false;
	};

	defineExpose({ openDialog });
</script>

<style scoped>
.import-toolbar {
	display: flex;
	gap: 10px;
	margin-bottom: 12px;
}
</style>
