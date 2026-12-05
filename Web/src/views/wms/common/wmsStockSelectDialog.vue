<template>
	<!-- 出库选库存弹窗（通用）：按「仓库 + 物料规格」分组统计托盘/库位装载明细，
	     同 SKU 的多批次/多托盘/多库位合并成一行；页面只选规格，不带批次，
	     具体出哪一批 / 哪个库位由出库策略推荐 -->
	<el-dialog v-model="visible" :title="props.title" draggable :close-on-click-modal="false" width="900px" append-to-body>
		<div class="toolbar">
			<el-input v-model="queryParams.keyword" placeholder="规格号码/物料名称" clearable size="small" style="width: 220px" @keyup.enter="handleQuery" />
			<el-button type="primary" icon="ele-Search" size="small" @click="handleQuery">查询</el-button>
			<el-button icon="ele-Refresh" size="small" @click="resetQuery">重置</el-button>
			<span class="selected-tip">已选 {{ selectedRows.length }} 项</span>
		</div>

		<el-table ref="tableRef" :data="rows" border size="small" height="420" row-key="skuId" v-loading="loading" @selection-change="onSelectionChange">
			<el-table-column type="selection" reserve-selection width="45" align="center" :selectable="isSelectable" />
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column prop="skuCode" label="规格号码" width="150" align="center" show-overflow-tooltip />
			<el-table-column prop="skuName" label="物料名称" min-width="150" align="center" show-overflow-tooltip />
			<el-table-column prop="spec" label="规格" min-width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="qty" label="库存数量" width="100" align="center" />
			<el-table-column prop="availableQty" label="可用数量" width="100" align="center" />
		</el-table>

		<el-pagination
			size="small"
			background
			v-model:currentPage="page"
			v-model:page-size="pageSize"
			:total="total"
			:page-sizes="[10, 20, 50, 100]"
			@size-change="handleSizeChange"
			@current-change="handleCurrentChange"
			layout="total, sizes, prev, pager, next"
		/>

		<template #footer>
			<el-button @click="visible = false">取 消</el-button>
			<el-button type="primary" :disabled="selectedRows.length === 0" @click="confirm">
				确 定{{ selectedRows.length > 0 ? `（${selectedRows.length}）` : '' }}
			</el-button>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsStockSelectDialog">
	// ============================================================================
	// 出库选库存弹窗（通用）：出库预约 / 出库订单新增页复用。
	// 口径：数据源是该仓库的托盘/库位装载明细（wms_container_content），按「仓库 + 物料规格」分组统计，
	//   同 SKU 的多批次/多托盘/多库位合并；不显示批次、单位、出库数量（数量在单据明细行里调整）。
	//   具体出哪一批 / 哪个库位由出库策略推荐，设备任务完成后按实际出库内容回写单据批次号。
	// 用法：
	//   <WmsStockSelectDialog ref="stockRef" :disabled-keys="已加入明细的 skuId" @confirm="onPick" />
	//   stockRef.value.open(warehouseId);  // 必须先选仓库
	//   onPick(list) → [{ skuId, skuCode, skuName, spec, availableQty, qty }]
	// disabledKeys / 行 key 统一用 String(skuId)，已加入明细的规格置灰防重复。
	// ============================================================================
	import { ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { useWmsTable } from './useWmsTable';
	import { wmsInventoryApi } from '/@/api/wms';

	const props = withDefaults(
		defineProps<{
			/** 弹窗标题 */
			title?: string;
			/** 已加入明细的物料规格 Id（String 形式），置灰不可再选 */
			disabledKeys?: string[];
		}>(),
		{ title: '从库存选物料', disabledKeys: () => [] }
	);

	const emit = defineEmits(['confirm']);
	const visible = ref(false);

	// ===== 分组库存分页（数据源：该仓库的装载明细；批次/托盘/库位已在后端合并） =====
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange } = useWmsTable((p) =>
		wmsInventoryApi.getSkuGroupPage(p)
	);

	/** 分组行唯一 key：只按物料规格，不含批次 */
	const keyOf = (row: any) => String(row.skuId);
	/** 可用数量直接取后端分组统计值（实物库存 - 台账锁定 - 冻结） */
	const availableOf = (row: any) => Number(row.availableQty ?? 0);
	/** 可选条件：未加入明细 + 可用数量大于 0（可用为 0 的规格置灰，不能勾选） */
	const isSelectable = (row: any) => !props.disabledKeys?.includes(keyOf(row)) && availableOf(row) > 0;

	// ===== 选择 =====
	const tableRef = ref();
	const selectedRows = ref<any[]>([]);

	const onSelectionChange = (list: any[]) => {
		selectedRows.value = list ?? [];
		// 弹窗不再展示「出库数量」列：勾选后默认数量 1，具体数量在单据明细行里调整
		selectedRows.value.forEach((r) => {
			if (!r.pickQty) r.pickQty = 1;
		});
	};

	/** 确定：逐行校验「数量 ≤ 分组可用量」后回抛（不带批次） */
	const confirm = () => {
		const picked = selectedRows.value.filter((r) => (r.pickQty ?? 0) > 0);
		if (picked.length === 0) {
			ElMessage.warning('请选择要出库的物料');
			return;
		}
		const invalid = picked.find((r) => r.pickQty > availableOf(r));
		if (invalid) {
			ElMessage.warning(`物料 ${invalid.skuCode ?? invalid.skuId} 出库数量不能大于可用数量 ${availableOf(invalid)}`);
			return;
		}
		emit(
			'confirm',
			picked.map((r) => ({
				skuId: r.skuId,
				skuCode: r.skuCode,
				skuName: r.skuName,
				spec: r.spec,
				availableQty: availableOf(r),
				qty: r.pickQty,
			}))
		);
		visible.value = false;
	};

	// ===== 打开 =====
	/** 打开弹窗并按出库仓库加载分组库存 */
	const open = (warehouseId: number) => {
		if (!warehouseId) {
			ElMessage.warning('请先选择出库仓库，再从该仓库的库存中挑选物料');
			return;
		}
		visible.value = true;
		// 每次打开回到第一页并清空上一次的勾选
		tableRef.value?.clearSelection();
		selectedRows.value = [];
		queryParams.warehouseId = warehouseId;
		queryParams.keyword = undefined;
		page.value = 1;
		handleQuery();
	};

	defineExpose({ open });
</script>

<style lang="scss" scoped>
	.toolbar {
		display: flex;
		align-items: center;
		gap: 6px;
		margin-bottom: 6px;

		.selected-tip {
			margin-left: auto;
			font-size: 12px;
			color: var(--el-text-color-secondary);
		}
	}

	:deep(.el-pagination) {
		margin-top: 6px;
		justify-content: flex-end;
	}
</style>
