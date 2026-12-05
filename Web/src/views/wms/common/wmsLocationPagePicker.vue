<template>
	<!-- 库位分页选择器：只读输入框 + 点击弹出「后端分页 + 多条件筛选 + 单选回填」 -->
	<div class="wlp-picker" :style="{ width }">
		<el-input
			:model-value="displayText"
			:placeholder="placeholder"
			:disabled="disabled"
			readonly
			clearable
			@click="open"
			@clear="clear"
		>
			<template #prefix><el-icon><ele-Search /></el-icon></template>
			<template #suffix><el-icon class="wlp-arrow"><ele-ArrowDown /></el-icon></template>
		</el-input>

		<el-dialog v-model="visible" :title="title" draggable :close-on-click-modal="false" width="1080px" append-to-body>
			<!-- ① 查询条件：关键字/类型/状态由 wmsLocation/page 下推；有无托盘可勾选，取消即不筛选 -->
			<div class="wlp-toolbar">
				<el-input v-model="filters.keyword" placeholder="库位编码 / 名称 / 备注" clearable style="width: 220px" @keyup.enter="doSearch" />
				<el-select v-model="filters.locationType" placeholder="全部类型" clearable style="width: 130px">
					<el-option v-for="opt in typeOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
				</el-select>
				<el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 130px">
					<el-option v-for="opt in statusOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
				</el-select>
				<el-checkbox v-model="onlyNoPallet" @change="onPalletFilterChange">仅无托盘库位</el-checkbox>
				<el-button type="primary" icon="ele-Search" :loading="loading" @click="doSearch">查询</el-button>
				<el-button icon="ele-Refresh" @click="resetSearch">重置</el-button>
				<span class="wlp-tip">共 {{ total }} 个库位</span>
			</div>

			<!-- ② 后端分页表格：托盘状态由 page 接口当前页批量回填，选中整行回填库位Id -->
			<el-table
				:data="rows"
				border
				size="small"
				height="430"
				row-key="id"
				highlight-current-row
				v-loading="loading"
				@row-click="pickOne"
				@row-dblclick="pickOne"
			>
				<el-table-column type="index" label="序号" width="55" align="center" />
				<el-table-column prop="code" label="库位编码" width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="库位名称" min-width="120" align="center" show-overflow-tooltip />
				<el-table-column label="仓库" width="110" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="库区" width="100" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.zone?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="巷道" width="100" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.aisle?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="类型" width="95" align="center">
					<template #default="scope">{{ typeText(scope.row.locationType) }}</template>
				</el-table-column>
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope">
						<el-tag :type="scope.row.status === 'AVAILABLE' ? 'success' : 'info'" size="small">{{ statusText(scope.row.status) }}</el-tag>
					</template>
				</el-table-column>
				<el-table-column label="有无托盘" width="105" align="center">
					<template #default="scope">
						<el-tag :type="scope.row.hasPallet ? 'warning' : 'success'" size="small">{{ scope.row.hasPallet ? '有托盘' : '无托盘' }}</el-tag>
					</template>
				</el-table-column>
				<el-table-column label="托盘编码" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.palletCode || '-' }}</template>
				</el-table-column>
				<el-table-column label="深度" width="70" align="center">
					<template #default="scope">{{ scope.row.depthNo === 2 ? '深位' : scope.row.depthNo === 1 ? '浅位' : '-' }}</template>
				</el-table-column>
				<el-table-column label="操作" width="70" align="center" fixed="right">
					<template #default="scope">
						<el-button type="primary" link size="small" @click.stop="pickOne(scope.row)">选择</el-button>
					</template>
				</el-table-column>
			</el-table>

			<el-pagination
				class="wlp-page"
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

<script lang="ts" setup name="wmsLocationPagePicker">
// ============================================================================
// 库位分页选择器（上架弹框专用）
// 数据源：/api/wmsLocation/page?warehouseId=...&onlyNoPallet=...，与策略查询共用「有无托盘」口径。
// 交互：弹框内可按关键字/类型/状态筛选，可勾选或取消「仅无托盘库位」；分页由后端完成。
// 回填：单选库位Id给调用方，同时把「仅无托盘」条件同步回上层，保证预览、选位、提交口径一致。
// ============================================================================
import { computed, reactive, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import { wmsLocationApi } from '/@/api/wms';

const props = withDefaults(
	defineProps<{
		warehouseId?: number | string;
		title?: string;
		placeholder?: string;
		width?: string;
		disabled?: boolean;
		/** 外部已加载的库位展示文案（如预览返回的 locationCode），避免打开弹框前只显示 Id */
		displayLabel?: string;
	}>(),
	{
		warehouseId: undefined,
		title: '选择库位',
		placeholder: '请选择库位',
		width: '100%',
		disabled: false,
		displayLabel: '',
	}
);

const modelValue = defineModel<number | string | null>({ default: null });
const onlyNoPallet = defineModel<boolean>('onlyNoPallet', { default: false });
const emit = defineEmits<{ (e: 'change', row: any | null): void }>();

const PAGE_SIZES = [10, 20, 50, 100];
const TYPE_OPTIONS = [
	{ value: 'PALLET', label: '托盘位' },
	{ value: 'BOX', label: '箱位' },
	{ value: 'FLOOR', label: '地堆' },
	{ value: 'PICK', label: '拣货位' },
];
const STATUS_OPTIONS = [
	{ value: 'AVAILABLE', label: '可用' },
	{ value: 'DISABLED', label: '禁用' },
	{ value: 'LOCKED', label: '锁定' },
];
const typeOptions = TYPE_OPTIONS;
const statusOptions = STATUS_OPTIONS;

const visible = ref(false);
const loading = ref(false);
const rows = ref<any[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const selectedLabel = ref('');
const initialOnlyNoPallet = ref(false);

const defaultFilters = () => ({ keyword: '', locationType: '', status: 'AVAILABLE' as string });
const filters = reactive(defaultFilters());

const typeText = (type?: string) => TYPE_OPTIONS.find((o) => o.value === type)?.label ?? type ?? '-';
const statusText = (status?: string) => STATUS_OPTIONS.find((o) => o.value === status)?.label ?? status ?? '-';
// 展示口径统一为「库位编码（库位名称）」；名称为空时只显示编码，编码也为空时回退 Id
const labelOf = (row: any) => {
	const code = row.code ? String(row.code) : '';
	const name = row.name ? String(row.name) : '';
	return code && name ? `${code}（${name}）` : code || name || String(row.id ?? '');
};

/** 输入框展示：① 弹框内选中的整行 → ② 外部传入的预览库位编码 → ③ 最后才回退库位Id */
const displayText = computed(() => {
	if (modelValue.value === null || modelValue.value === undefined || modelValue.value === '') return '';
	return selectedLabel.value || props.displayLabel || String(modelValue.value);
});

const syncSelectedLabel = () => {
	if (modelValue.value === null || modelValue.value === undefined || modelValue.value === '') {
		selectedLabel.value = '';
		return;
	}
	const picked = rows.value.find((r) => String(r.id) === String(modelValue.value));
	if (picked) selectedLabel.value = labelOf(picked);
};

// 外部重新预览换了库位Id时清掉旧文案，避免沿用上一行的库位编码
watch(modelValue, () => {
	selectedLabel.value = '';
});

/** ① 分页查询：所有筛选条件下推到 /api/wmsLocation/page，未勾选有无托盘时不传 true */
const fetchRows = async () => {
	const warehouseId = Number(props.warehouseId || 0);
	if (warehouseId <= 0) {
		rows.value = [];
		total.value = 0;
		return;
	}
	loading.value = true;
	try {
		const res = await wmsLocationApi.getPage({
			warehouseId,
			keyword: filters.keyword || undefined,
			locationType: filters.locationType || undefined,
			status: filters.status || undefined,
			onlyNoPallet: onlyNoPallet.value,
			page: page.value,
			pageSize: pageSize.value,
		});
		rows.value = res.data?.result?.items ?? [];
		total.value = res.data?.result?.total ?? 0;
		syncSelectedLabel();
	} finally {
		loading.value = false;
	}
};

/** ② 查询/重置：回到第一页并重新拉分页；重置时恢复打开弹框时的有无托盘条件 */
const doSearch = () => {
	page.value = 1;
	fetchRows();
};
const resetSearch = () => {
	Object.assign(filters, defaultFilters());
	onlyNoPallet.value = initialOnlyNoPallet.value;
	page.value = 1;
	fetchRows();
};
const onPalletFilterChange = () => doSearch();
const onSizeChange = () => {
	page.value = 1;
	fetchRows();
};

/** ③ 单选回填：点行/双击/选择按钮均回填库位Id，并把整行抛给调用方做展示联动 */
const pickOne = (row: any) => {
	modelValue.value = row.id;
	selectedLabel.value = labelOf(row);
	emit('change', row);
	visible.value = false;
};
const clear = () => {
	modelValue.value = null;
	selectedLabel.value = '';
	emit('change', null);
};

/** ④ 打开弹框：记录本次初始有无托盘条件（用于重置），清空查询条件后拉第一页 */
const open = () => {
	if (props.disabled) return;
	if (!Number(props.warehouseId || 0)) {
		ElMessage.warning('请先选择仓库');
		return;
	}
	Object.assign(filters, defaultFilters());
	initialOnlyNoPallet.value = onlyNoPallet.value;
	page.value = 1;
	visible.value = true;
	fetchRows();
};

defineExpose({ open });
</script>

<style scoped lang="scss">
.wlp-picker {
	.wlp-arrow {
		color: var(--el-text-color-placeholder);
	}
}
.wlp-toolbar {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 10px;
	flex-wrap: wrap;
	.wlp-tip {
		margin-left: auto;
		font-size: 12px;
		color: var(--el-text-color-secondary);
	}
}
.wlp-page {
	margin-top: 8px;
	justify-content: flex-end;
}
</style>
