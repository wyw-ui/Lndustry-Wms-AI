<template>
	<!-- 物料选择弹窗：左侧分类树 + 右侧分页物料表，支持单选/多选，供各业务弹窗复用 -->
	<el-dialog v-model="visible" :title="props.title" draggable :close-on-click-modal="false" width="1150px" append-to-body class="wms-sku-dialog">
		<div class="sku-dialog-body">
			<!-- 左：物料分类树（与「物料分类」页同源，按分类分组挑选） -->
			<el-card shadow="never" class="left-panel" v-loading="treeLoading">
				<div class="panel-title">物料分类</div>
				<el-input v-model="treeKeyword" placeholder="分类名称/编码" clearable size="small" style="margin-bottom: 6px" @input="loadTree" />
				<el-tree
					:data="treeData"
					node-key="id"
					:props="{ label: 'name', children: 'children' }"
					highlight-current
					default-expand-all
					:expand-on-click-node="false"
					@node-click="onNodeClick"
				/>
			</el-card>

			<!-- 右：分页物料列表 -->
			<div class="right-panel">
				<div class="toolbar">
					<el-input v-model="queryParams.keyword" placeholder="编码/名称/条码" clearable size="small" style="width: 200px" @keyup.enter="handleQuery" />
					<el-button type="primary" icon="ele-Search" size="small" @click="handleQuery">查询</el-button>
					<el-button icon="ele-Refresh" size="small" @click="resetQuery">重置</el-button>
					<span v-if="props.multiple" class="selected-tip">已选 {{ selectedRows.length }} 项</span>
				</div>

				<el-table
					ref="tableRef"
					:data="rows"
					border
					size="small"
					height="430"
					row-key="id"
					v-loading="loading"
					highlight-current-row
					@selection-change="onSelectionChange"
					@row-click="onRowClick"
					@row-dblclick="onDblClick"
				>
					<el-table-column v-if="props.multiple" type="selection" reserve-selection width="45" align="center" :selectable="isSelectable" />
					<el-table-column type="index" label="序号" width="55" align="center" />
					<el-table-column prop="code" label="物料编码" width="130" align="center" show-overflow-tooltip />
					<el-table-column prop="name" label="物料名称" min-width="140" align="center" show-overflow-tooltip />
					<el-table-column prop="category.name" label="所属分类" width="120" align="center" show-overflow-tooltip />
					<el-table-column prop="barcode" label="条码" width="130" align="center" show-overflow-tooltip />
					<el-table-column prop="spec" label="规格" width="90" align="center" />
					<el-table-column prop="unit" label="单位" width="65" align="center" />
					<el-table-column prop="price" label="参考单价" width="90" align="center" :formatter="fmtDecimalColumn" />
					<el-table-column label="状态" width="75" align="center">
						<template #default="scope"><g-sys-dict v-model="scope.row.status" code="StatusEnum" /></template>
					</el-table-column>
					<el-table-column label="操作" width="80" fixed="right" align="center">
						<template #default="scope">
							<el-button text type="primary" size="small" @click="pickOne(scope.row)">选择</el-button>
						</template>
					</el-table-column>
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
			</div>
		</div>

		<template #footer>
			<el-button @click="visible = false">取 消</el-button>
			<el-button type="primary" :disabled="selectedRows.length === 0" @click="confirm">
				确 定{{ selectedRows.length > 0 ? `（${selectedRows.length}）` : '' }}
			</el-button>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsSkuDialog">
	// ============================================================================
	// 物料选择弹窗（通用）
	// 左侧分类树 + 右侧分页列表，与「物料分类」页一致的挑选体验，只是做成了弹窗。
	// 用法：
	//   <WmsSkuDialog ref="skuDialogRef" :multiple="true" :disabled-ids="已选中的skuId数组" @confirm="onPick" />
	//   skuDialogRef.value.open();                 // 打开
	//   const onPick = (list: any[]) => { ... };   // 确定回调，list 为物料行对象数组
	// multiple=true 时勾选多行（翻页保留勾选），multiple=false 时点行/点「选择」直接返回单个。
	// disabledIds 用于把「已选过的物料」置灰，避免重复加入明细（不传则不限制）。
	// ============================================================================
	import { ref } from 'vue';
	import { useWmsTable } from './useWmsTable';
	import { fmtDecimalColumn } from './format';
	import { putSkus } from './skuCache';
	import { wmsItemCategoryApi, wmsItemSkuApi } from '/@/api/wms';

	const props = withDefaults(
		defineProps<{
			/** 弹窗标题 */
			title?: string;
			/** 是否多选 */
			multiple?: boolean;
			/** 不可选的物料 id（已选过的置灰） */
			disabledIds?: number[];
		}>(),
		{ title: '选择物料', multiple: false, disabledIds: () => [] }
	);

	const emit = defineEmits(['confirm']);

	const visible = ref(false);

	// ===== 左：分类树 =====
	const treeLoading = ref(false);
	const treeKeyword = ref('');
	/** 根部虚拟「全部」节点（id=0 表示不按分类过滤） */
	const treeData = ref<any[]>([]);

	const loadTree = async () => {
		treeLoading.value = true;
		try {
			const res = await wmsItemCategoryApi.getTree(treeKeyword.value);
			treeData.value = [{ id: 0, name: '全部' }, ...(res.data?.result ?? [])];
		} finally {
			treeLoading.value = false;
		}
	};

	// 点分类节点：父分类连同子孙分类一起过滤（物料只挂末级，父分类可汇总；与物料档案页一致）
	const onNodeClick = (data: any) => {
		queryParams.categoryId = data.id > 0 ? data.id : undefined;
		page.value = 1;
		handleQuery();
	};

	// ===== 右：物料分页列表 =====
	// 选中分类时带 includeChildren=true，后端按该分类及其所有子孙分类一起过滤
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange } = useWmsTable((p) =>
		wmsItemSkuApi.getPage({ ...p, includeChildren: !!p.categoryId })
	);

	// ===== 选择 =====
	const tableRef = ref();
	/** 已选中的物料行（多选时随勾选变化；单选时只在点「选择」的一瞬间有值） */
	const selectedRows = ref<any[]>([]);

	// 后端分页返回的 category 是对象，直接取名（物料分类页同样做法）
	const onSelectionChange = (list: any[]) => {
		selectedRows.value = list ?? [];
	};

	const isSelectable = (row: any) => !props.disabledIds?.includes(row.id);

	// 单选：点行的「选择」按钮直接确定并关闭
	const pickOne = (row: any) => {
		emit('confirm', [row]);
		visible.value = false;
	};

	// 单选：点整行效果同「选择」；多选时点行只做勾选高亮，避免误操作
	const onRowClick = (row: any) => {
		if (props.multiple) tableRef.value?.toggleRowSelection(row);
		else pickOne(row);
	};

	// 双击行：单选直接确定；多选把该行勾上
	const onDblClick = (row: any) => {
		if (props.multiple) {
			if (isSelectable(row)) tableRef.value?.toggleRowSelection(row, true);
		} else {
			pickOne(row);
		}
	};

	// 确定：多选把勾中的行回抛给调用方
	const confirm = () => {
		if (!selectedRows.value.length) return;
		emit('confirm', selectedRows.value);
		visible.value = false;
	};

	// ===== 打开 =====
	const open = () => {
		visible.value = true;
		// 每次打开回到「全部」分类的第一页，并清空上一次的勾选
		tableRef.value?.clearSelection();
		selectedRows.value = [];
		queryParams.keyword = undefined;
		page.value = 1;
		if (!treeData.value.length) loadTree();
		handleQuery();
	};

	defineExpose({ open });
</script>

<style lang="scss" scoped>
	.sku-dialog-body {
		display: flex;
		gap: 8px;

		.left-panel {
			width: 230px;
			flex: none;

			:deep(.el-card__body) {
				padding: 8px;
			}

			:deep(.el-tree) {
				max-height: 430px;
				overflow: auto;
			}
		}

		.right-panel {
			flex: 1;
			min-width: 0;
			display: flex;
			flex-direction: column;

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
		}

		.panel-title {
			font-weight: 600;
			margin-bottom: 6px;
		}
	}
</style>
