<template>
	<!-- 托盘分页选择器：按钮触发弹框，后端分页 + 关键字搜索 + 单选回填托盘编码 -->
	<div class="wcp-picker">
		<el-button :disabled="disabled" icon="ele-Search" @click="open">选择托盘</el-button>

		<el-dialog v-model="visible" title="选择托盘" draggable :close-on-click-modal="false" width="960px" append-to-body>
			<div class="wcp-toolbar">
				<el-input v-model="filters.keyword" placeholder="托盘编码 / 名称" clearable style="width: 240px" @keyup.enter="doSearch" />
				<el-button type="primary" icon="ele-Search" :loading="loading" @click="doSearch">查询</el-button>
				<el-button icon="ele-Refresh" @click="resetSearch">重置</el-button>
				<span class="wcp-tip">共 {{ total }} 个托盘</span>
			</div>

			<el-table
				:data="rows"
				border
				size="small"
				height="420"
				row-key="id"
				highlight-current-row
				v-loading="loading"
				@row-click="pickOne"
				@row-dblclick="pickOne"
			>
				<el-table-column type="index" label="序号" width="55" align="center" />
				<el-table-column prop="code" label="托盘编码" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="托盘名称" min-width="130" align="center" show-overflow-tooltip />
				<el-table-column label="仓库" width="140" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? scope.row.warehouseName ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="类型" width="100" align="center">
					<template #default="scope">{{ containerTypeText(scope.row.containerType) }}</template>
				</el-table-column>
				<el-table-column label="状态" width="100" align="center">
					<template #default="scope">
						<el-tag :type="scope.row.status === 1 ? 'success' : 'info'" size="small">{{ statusText(scope.row.status) }}</el-tag>
					</template>
				</el-table-column>
				<el-table-column label="所在库位" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.locationCode || '-' }}</template>
				</el-table-column>
				<el-table-column label="当前数量" width="100" align="center">
					<template #default="scope">{{ scope.row.currentUnitQty ?? 0 }}</template>
				</el-table-column>
				<el-table-column label="额定载量" width="100" align="center">
					<template #default="scope">{{ scope.row.maxUnitQty ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="操作" width="80" align="center" fixed="right">
					<template #default="scope">
						<el-button type="primary" link size="small" @click.stop="pickOne(scope.row)">选择</el-button>
					</template>
				</el-table-column>
			</el-table>

			<el-pagination
				class="wcp-page"
				size="small"
				background
				v-model:current-page="page"
				v-model:page-size="pageSize"
				:total="total"
				:page-sizes="PAGE_SIZES"
				layout="total, sizes, prev, pager, next"
				@current-change="fetchRows"
				@size-change="onSizeChange"
			/>

			<template #footer>
				<el-button @click="visible = false">取 消</el-button>
			</template>
		</el-dialog>
	</div>
</template>

<script lang="ts" setup name="wmsContainerPagePicker">
// 托盘分页弹框：只按任务配置仓库 + 空闲托盘类型查询；最终合法性仍由后端下发接口强校验。
import { reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { wmsContainerApi } from '/@/api/wms';

const props = withDefaults(defineProps<{
	warehouseId?: number | string;
	disabled?: boolean;
}>(), {
	warehouseId: undefined,
	disabled: false,
});

const modelValue = defineModel<string>({ default: '' });
const visible = ref(false);
const loading = ref(false);
const rows = ref<any[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const PAGE_SIZES = [10, 20, 50, 100];
const filters = reactive({ keyword: '' });

const statusText = (status: any) => (status === 1 ? '空闲' : status === 2 ? '使用中' : status === 3 ? '维修' : status === 4 ? '报废' : '-');
const containerTypeText = (type: any) => (type === 1 ? '托盘' : type === 2 ? '料箱' : type === 3 ? '周转箱' : type === 4 ? '铁笼' : '-');

const fetchRows = async () => {
	const warehouseId = Number(props.warehouseId || 0);
	if (warehouseId <= 0) {
		rows.value = [];
		total.value = 0;
		return;
	}
	loading.value = true;
	try {
		const res = await wmsContainerApi.getPage({
			warehouseId,
			keyword: filters.keyword || undefined,
			status: 1,
			containerType: 1,
			onlyUnlocated: true,
			page: page.value,
			pageSize: pageSize.value,
		});
		rows.value = res.data?.result?.items ?? [];
		total.value = res.data?.result?.total ?? 0;
	} finally {
		loading.value = false;
	}
};

const doSearch = () => {
	page.value = 1;
	fetchRows();
};
const resetSearch = () => {
	filters.keyword = '';
	page.value = 1;
	fetchRows();
};
const onSizeChange = () => {
	page.value = 1;
	fetchRows();
};

const pickOne = (row: any) => {
	modelValue.value = row.code;
	visible.value = false;
};

const open = () => {
	if (props.disabled) return;
	if (!Number(props.warehouseId || 0)) {
		ElMessage.warning('当前任务未配置仓库，无法筛选托盘');
		return;
	}
	filters.keyword = '';
	page.value = 1;
	visible.value = true;
	fetchRows();
};

defineExpose({ open });
</script>

<style scoped lang="scss">
.wcp-toolbar { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; }
.wcp-tip { margin-left: auto; color: var(--el-text-color-secondary); font-size: 12px; }
.wcp-page { margin-top: 8px; justify-content: flex-end; }
</style>
