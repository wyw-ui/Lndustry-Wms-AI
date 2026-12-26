<template>
	<!-- 库位选择器：只读输入框 + 点击弹出「多条件筛选 + 分页表格 + 单选回填」，供移库等场景替代普通下拉 -->
	<div class="wb-loc-picker">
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
			<template #suffix><el-icon class="wb-loc-arrow"><ele-ArrowDown /></el-icon></template>
		</el-input>

		<el-dialog v-model="visible" :title="title" draggable :close-on-click-modal="false" width="1000px" append-to-body>
			<!-- ① 查询筛选区：展示当前仓库 + 关键字 + 库区/巷道/类型下拉（选项从候选库位去重生成，随仓库切换自动更新） -->
			<div class="wb-loc-warehouse">
				<span class="wb-loc-warehouse-label">当前仓库：</span>
				<span class="wb-loc-warehouse-name">{{ warehouseName || '—' }}</span>
			</div>
			<div class="wb-loc-toolbar">
				<el-input v-model="filters.keyword" placeholder="库位编码 / 名称" clearable style="width: 200px" @keyup.enter="doSearch" />
				<el-select v-model="filters.zoneName" placeholder="全部库区" clearable style="width: 130px">
					<el-option v-for="v in zoneOptions" :key="v" :label="v" :value="v" />
				</el-select>
				<el-select v-model="filters.aisleName" placeholder="全部巷道" clearable style="width: 130px">
					<el-option v-for="v in aisleOptions" :key="v" :label="v" :value="v" />
				</el-select>
				<el-select v-model="filters.locationType" placeholder="全部类型" clearable style="width: 130px">
					<el-option v-for="opt in typeOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
				</el-select>
				<el-button type="primary" icon="ele-Search" @click="doSearch">查询</el-button>
				<el-button icon="ele-Refresh" @click="resetSearch">重置</el-button>
				<span class="wb-loc-tip">{{ filteredRows.length }} 个可选库位</span>
			</div>

			<!-- ② 分页表格：列与业务下拉展示口径一致（含归属仓库），单选整行回填 -->
			<el-table
				:data="pagedRows"
				border
				size="small"
				height="420"
				row-key="id"
				highlight-current-row
				@row-click="pickOne"
				@row-dblclick="pickOne"
			>
				<el-table-column type="index" label="序号" width="55" align="center" />
				<el-table-column prop="code" label="库位编码" width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="库位名称" min-width="120" align="center" show-overflow-tooltip />
				<el-table-column prop="warehouseName" label="归属仓库" width="120" align="center" show-overflow-tooltip />
				<el-table-column prop="zoneName" label="库区" width="100" align="center" show-overflow-tooltip />
				<el-table-column prop="aisleName" label="巷道" width="90" align="center" show-overflow-tooltip />
				<el-table-column label="类型" width="90" align="center">
					<template #default="scope">{{ typeText(scope.row.locationType) }}</template>
				</el-table-column>
				<el-table-column label="深度" width="70" align="center">
					<template #default="scope">{{ depthText(scope.row.depthNo) }}</template>
				</el-table-column>
				<el-table-column label="操作" width="70" align="center" fixed="right">
					<template #default="scope">
						<el-button type="primary" link size="small" @click.stop="pickOne(scope.row)">选择</el-button>
					</template>
				</el-table-column>
			</el-table>

			<el-pagination
				class="wb-loc-page"
				size="small"
				background
				v-model:current-page="page"
				v-model:page-size="pageSize"
				:total="filteredRows.length"
				:page-sizes="PAGE_SIZES"
				layout="total, sizes, prev, pager, next"
			/>

			<template #footer>
				<el-button @click="visible = false">取 消</el-button>
			</template>
		</el-dialog>
	</div>
</template>

<script lang="ts" setup name="wmsLocationPicker">
// ============================================================================
// 通用库位选择器（单选，弹框表格分页 + 多条件筛选）
//
// 用途：替代「库位太多、下拉不好找」的 el-select 场景（如移库源/目标库位）。
// 数据源：候选库位由调用方按业务规则加载后通过 options 传入（如源=有托盘库位、目标=空库位），
//         本组件只在本地做「多条件筛选 + 分页 + 单选回填」，不改后端、不丢业务过滤约束。
//
// 用法：
//   <WmsLocationPicker
//     v-model="form.locationId"
//     :options="sourceOptions"
//     title="选择源库位（有托盘）"
//     placeholder="请选择源库位"
//     :disabled="!warehouseId"
//     @change="onSourceChange"
//   />
// - v-model 绑库位 Id；选中整行通过 @change 抛出（可联动清空其它字段）。
// - displayText 用 Id 反查候选行，展示「编码（归属仓库 / 巷道）」，与业务下拉口径一致。
// - warehouseName 传入后，弹框顶部显示「当前仓库：XXX」，避免切换仓库后看不出弹框里库位的归属。
//
// 【筛选条件】关键字（编码/名称）+ 库区 + 巷道 + 库位类型；后三者选项从候选数据去重生成，
//             切换仓库（options 变化）后自动重建；点「查询」才应用，点「重置」清空。
// ============================================================================
import { computed, reactive, ref, watch } from 'vue';

// 库位类型文案（避免只显示 PALLET/FLOOR 机器值）与可选类型
const LOCATION_TYPE_TEXT: Record<string, string> = {
	PALLET: '托盘位',
	BOX: '箱位',
	FLOOR: '地堆',
	PICK: '拣货位',
	CACHE: '缓存库位',
};
const TYPE_OPTIONS = [
	{ value: 'PALLET', label: '托盘位' },
	{ value: 'BOX', label: '箱位' },
	{ value: 'FLOOR', label: '地堆' },
	{ value: 'PICK', label: '拣货位' },
];
const PAGE_SIZES = [10, 20, 50, 100];

const props = withDefaults(
	defineProps<{
		/** 选中的库位 Id */
		modelValue?: number | string | null;
		/** 候选库位（调用方按业务规则加载后的完整列表） */
		options?: any[];
		/** 当前选中的仓库名称（弹框顶部展示，便于确认库位归属） */
		warehouseName?: string;
		title?: string;
		placeholder?: string;
		disabled?: boolean;
	}>(),
	{ modelValue: null, options: () => [], warehouseName: '', title: '选择库位', placeholder: '请选择库位', disabled: false }
);

const emit = defineEmits(['update:modelValue', 'change']);

const visible = ref(false);
const page = ref(1);
const pageSize = ref(20);

/** 表单筛选条件；applied 系列是「点查询后真正生效」的快照，避免输入即过滤 */
const filters = reactive({ keyword: '', zoneName: '', aisleName: '', locationType: '' });
const applied = reactive({ keyword: '', zoneName: '', aisleName: '', locationType: '' });

/** 展示文案映射 */
const typeText = (type?: string) => LOCATION_TYPE_TEXT[type ?? ''] ?? type ?? '-';
const depthText = (depth?: number) => (depth === 2 ? '深位' : depth === 1 ? '浅位' : '-');

const typeOptions = TYPE_OPTIONS;

/** 从候选库位按字段去重、去空，用于库区/巷道筛选选项（随仓库切换自动更新） */
const uniqField = (field: string): string[] =>
	Array.from(new Set((props.options ?? []).map((o: any) => o[field]).filter((v: any) => !!v))).sort() as string[];

/** ① 库区/巷道下拉选项 */
const zoneOptions = computed(() => uniqField('zoneName'));
const aisleOptions = computed(() => uniqField('aisleName'));

/** ② 多条件筛选：关键字命中编码/名称，其余按选中值精确匹配 */
const filteredRows = computed(() => {
	const kw = applied.keyword.trim().toLowerCase();
	return (props.options ?? []).filter((o: any) => {
		if (kw && ![o.code, o.name].some((v) => String(v ?? '').toLowerCase().includes(kw))) return false;
		if (applied.zoneName && o.zoneName !== applied.zoneName) return false;
		if (applied.aisleName && o.aisleName !== applied.aisleName) return false;
		if (applied.locationType && o.locationType !== applied.locationType) return false;
		return true;
	});
});

/** ③ 本地分页切片 */
const pagedRows = computed(() => {
	const start = (page.value - 1) * pageSize.value;
	return filteredRows.value.slice(start, start + pageSize.value);
});

/** 输入框展示：编码（归属仓库 / 巷道），与业务下拉口径一致 */
const displayText = computed(() => {
	if (props.modelValue === null || props.modelValue === undefined || props.modelValue === '') return '';
	const row = (props.options ?? []).find((o: any) => String(o.id) === String(props.modelValue));
	if (!row) return String(props.modelValue);
	const place = [row.warehouseName, row.aisleName].filter(Boolean).join(' / ');
	return place ? `${row.code}（${place}）` : row.code;
});

/** ④ 查询/重置：把表单条件同步到生效快照并回到第一页 */
const doSearch = () => {
	Object.assign(applied, filters);
	page.value = 1;
};
const resetSearch = () => {
	Object.assign(filters, { keyword: '', zoneName: '', aisleName: '', locationType: '' });
	Object.assign(applied, { keyword: '', zoneName: '', aisleName: '', locationType: '' });
	page.value = 1;
};

/** ⑤ 单选：点行/双击/「选择」都直接回填并关闭 */
const pickOne = (row: any) => {
	emit('update:modelValue', row.id);
	emit('change', row);
	visible.value = false;
};

const clear = () => {
	emit('update:modelValue', null);
	emit('change', null);
};

const open = () => {
	if (props.disabled) return;
	resetSearch();
	visible.value = true;
};

// 候选列表变化（切换仓库重拉）后重建筛选选项，并让越界页码回到第一页
watch(
	() => props.options,
	() => {
		if ((page.value - 1) * pageSize.value >= filteredRows.value.length) page.value = 1;
	}
);

defineExpose({ open });
</script>

<style scoped lang="scss">
.wb-loc-picker {
	.wb-loc-arrow {
		color: var(--el-text-color-placeholder);
	}
}
.wb-loc-warehouse {
	margin-bottom: 10px;
	padding: 8px 12px;
	background: var(--el-fill-color-light);
	border-radius: 6px;
	font-size: 13px;
	.wb-loc-warehouse-label {
		color: var(--el-text-color-secondary);
	}
	.wb-loc-warehouse-name {
		font-weight: 600;
		color: var(--el-color-primary);
	}
}
.wb-loc-toolbar {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 10px;
	flex-wrap: wrap;
	.wb-loc-tip {
		margin-left: auto;
		font-size: 12px;
		color: var(--el-text-color-secondary);
	}
}
.wb-loc-page {
	margin-top: 8px;
	justify-content: flex-end;
}
</style>
