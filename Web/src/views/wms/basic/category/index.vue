<template>
	<div class="wms-container">
		<!-- 左右分栏：外层容器由全局 full-table 规则撑满高度，split-row 负责左右布局 -->
		<div class="split-row">
			<!-- 左：物料分类树（hover 节点显示操作，对应原型交互） -->
			<el-card shadow="hover" class="card-tight left-panel" v-loading="treeLoading">
				<div class="panel-hd">
					<span class="panel-title">物料分类</span>
					<el-button type="primary" icon="ele-Plus" size="small" @click="openAddCategory(0, 0)" v-auth="'wmsItemCategory:add'">新增分类</el-button>
				</div>
				<el-input v-model="treeKeyword" placeholder="分类名称/编码" clearable size="small" style="margin-bottom: 8px" @input="loadTree" />
				<el-tree
					ref="treeRef"
					:data="treeData"
					node-key="id"
					:props="{ label: 'name', children: 'children' }"
					highlight-current
					default-expand-all
					:expand-on-click-node="false"
					@node-click="onNodeClick"
				>
					<template #default="{ data }">
						<span class="tree-node">
							<span class="node-name">{{ data.name }}</span>
							<!-- 分类操作：hover 才显示；虚拟「全部」节点（id=0）不显示 -->
							<span v-if="data.id > 0" class="node-ops">
								<!-- 仅末级之前可继续加子分类（最多三级由后端兜底）；分类下已有商品则禁止再加子分类 -->
								<el-button
									v-if="data.level < 3"
									text
									type="primary"
									size="small"
									:disabled="data.skuCount > 0"
									:title="data.skuCount > 0 ? '该分类下已有商品，不能再添加子分类' : ''"
									@click.stop="openAddCategory(data.id, data.level, data.skuCount)"
									v-auth="'wmsItemCategory:add'"
								>
									新增子分类
								</el-button>
								<el-button text type="primary" size="small" @click.stop="openEditCategory(data)" v-auth="'wmsItemCategory:update'">修改</el-button>
								<el-button text type="danger" size="small" @click.stop="delCategory(data)" v-auth="'wmsItemCategory:delete'">删除</el-button>
							</span>
						</span>
					</template>
				</el-tree>
			</el-card>

			<!-- 右：选中分类下的物料列表（点父分类连同子分类一起显示） -->
			<el-card class="full-table" shadow="hover">
				<div class="panel-hd">
					<span class="panel-title">
						物料列表
						<span v-if="currentCat.id > 0" class="panel-sub">（{{ currentCat.name }}）</span>
					</span>
					<div>
						<el-input
							v-model="queryParams.keyword"
							placeholder="编码/名称/条码"
							clearable
							size="small"
							style="width: 180px; margin-right: 8px"
							@keyup.enter="handleQuery"
						/>
						<el-button type="primary" icon="ele-Search" size="small" @click="handleQuery" v-auth="'wmsItemSku:page'">查询</el-button>
						<el-button icon="ele-Refresh" size="small" @click="resetQuery">重置</el-button>
						<!-- 只有末级分类可新增物料（后端二次校验兜底） -->
						<el-button
							type="primary"
							icon="ele-Plus"
							size="small"
							:disabled="!isLeafCat"
							:title="isLeafCat ? '' : '请选择最末级分类后再新增物料'"
							@click="openAddSku"
							v-auth="'wmsItemSku:add'"
						>
							新增商品
						</el-button>
					</div>
				</div>
				<el-table :data="rows" style="width: 100%" v-loading="loading" border>
					<el-table-column type="index" label="序号" width="60" align="center" />
					<el-table-column prop="code" label="物料编码" width="130" align="center" show-overflow-tooltip />
					<el-table-column prop="name" label="物料名称" min-width="140" align="center" show-overflow-tooltip />
					<el-table-column prop="category.name" label="所属分类" width="120" align="center" show-overflow-tooltip />
					<el-table-column prop="brand.name" label="品牌" width="100" align="center" show-overflow-tooltip />
					<el-table-column prop="barcode" label="条码" width="130" align="center" show-overflow-tooltip />
					<el-table-column prop="spec" label="规格" width="100" align="center" show-overflow-tooltip />
					<el-table-column prop="unit" label="单位" width="65" align="center" />
					<el-table-column label="追溯" width="100" align="center">
						<template #default="scope">
							<el-tag v-if="scope.row.isBatchManage" size="small" type="success">批次</el-tag>
							<el-tag v-if="scope.row.isSnManage" size="small" type="warning" :style="scope.row.isBatchManage ? 'margin-left: 4px' : ''">SN</el-tag>
							<span v-if="!scope.row.isBatchManage && !scope.row.isSnManage">-</span>
						</template>
					</el-table-column>
					<el-table-column prop="price" label="参考单价" width="90" align="center" :formatter="fmtDecimalColumn" />
					<el-table-column prop="weight" label="单件重量" width="90" align="center" :formatter="fmtDecimalColumn" />
					<el-table-column label="尺寸(mm)" width="130" align="center" show-overflow-tooltip>
						<template #default="scope">{{ fmtSize(scope.row) }}</template>
					</el-table-column>
					<el-table-column label="保质期(天)" width="95" align="center">
						<template #default="scope">{{ scope.row.shelfLifeDays ?? '-' }}</template>
					</el-table-column>
					<el-table-column label="状态" width="75" align="center">
						<template #default="scope"><g-sys-dict v-model="scope.row.status" code="StatusEnum" /></template>
					</el-table-column>
					<el-table-column label="操作" width="150" fixed="right" align="center">
						<template #default="scope">
							<el-button icon="ele-Edit" text type="primary" @click="openEditSku(scope.row)" v-auth="'wmsItemSku:update'">编辑</el-button>
							<el-button icon="ele-Delete" text type="danger" @click="delSku(scope.row)" v-auth="'wmsItemSku:delete'">删除</el-button>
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
					layout="total, sizes, prev, pager, next, jumper"
				/>
			</el-card>
		</div>

		<!-- 分类编辑弹窗（复用原「物料类型」编辑组件） -->
		<EditCategory ref="categoryRef" :title="categoryTitle" @handle-query="onCategoryChanged" />
		<!-- 物料编辑弹窗（从原「物料管理」页迁入） -->
		<EditSku ref="skuRef" :title="skuTitle" @handle-query="onSkuChanged" />
	</div>
</template>

<script lang="ts" setup name="wmsItemCategory">
	// ============================================================================
	// 物料分类 + 物料管理 合并页（原型：商品分类 / 商品列表 左右布局）
	// 左侧：分类树增删改查（hover 节点显示操作按钮）；右侧：选中分类下的物料增删改查。
	// 联动与校验规则：
	//   1. 点任意分类 → 右侧只显示「直接挂在该分类下」的物料（精确过滤，不做子树包含），
	//      物料改挂到其他分类后，原分类立即不再显示该数据；
	//   2. 只有最末级分类可新增物料 —— 前端按钮禁用 + 后端保存时二次校验，防止绕过；
	//   3. 删除分类：有子分类前端直接拦截；分类下有物料由后端校验并提示具体数量。
	//   4. 分类下已有商品则不能再添加子分类 —— 树节点按钮禁用 + 后端保存时二次校验，防止绕过。
	// ============================================================================
	import { computed, onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditCategory from './component/editCategory.vue';
	import EditSku from './component/editSku.vue';
	import { confirmDelete, useWmsTable } from '../../common/useWmsTable';
	import { fmtDecimalColumn } from '../../common/format';
	import { wmsItemCategoryApi, wmsItemSkuApi } from '/@/api/wms';

	// ===== 左侧：分类树 =====
	const treeRef = ref();
	const treeLoading = ref(false);
	const treeKeyword = ref('');
	/** 树数据：根部拼一个虚拟「全部」节点（id=0，点击=不按分类过滤） */
	const treeData = ref<any[]>([]);
	/** 当前选中的分类节点（默认「全部」） */
	const currentCat = ref<any>({ id: 0, name: '全部', children: [] });

	/** 是否末级分类（无子分类才允许新增物料；「全部」不允许） */
	const isLeafCat = computed(() => currentCat.value.id > 0 && !(currentCat.value.children?.length > 0));

	const loadTree = async () => {
		treeLoading.value = true;
		try {
			const res = await wmsItemCategoryApi.getTree(treeKeyword.value);
			treeData.value = [{ id: 0, name: '全部' }, ...(res.data?.result ?? [])];
		} finally {
			treeLoading.value = false;
		}
	};

	// 点击树节点：右侧按「当前分类及其子分类」过滤（父分类可汇总下属所有末级分类的物料）
	const onNodeClick = (data: any) => {
		currentCat.value = data;
		queryParams.categoryId = data.id > 0 ? data.id : undefined;
		page.value = 1;
		handleQuery();
	};

	// 重置查询：清空关键字，分类回到「全部」（同步树的选中高亮，保持左右一致）
	const resetQuery = () => {
		queryParams.keyword = undefined;
		treeRef.value?.setCurrentKey(0);
		onNodeClick(treeData.value[0]);
	};

	// ===== 右侧：物料列表（加载/分页走列表通用逻辑）=====
	// 选中分类时带 includeChildren=true，后端按该分类及其所有子孙分类一起过滤（物料只挂末级，父分类可汇总）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, handleSizeChange, handleCurrentChange } = useWmsTable((p) =>
		wmsItemSkuApi.getPage({ ...p, includeChildren: !!p.categoryId })
	);

	// ===== 分类的增删改 =====
	const categoryRef = ref();
	const categoryTitle = ref('');

	// 新增分类：顶级 parentId=0；子分类 parentId=选中节点，层级=父级+1（后端也会重算并限制三级）
	// parentSkuCount：父分类下直接挂载的商品数（>0 禁止加子分类，与后端二次校验一致）
	const openAddCategory = (parentId: number, parentLevel: number, parentSkuCount = 0) => {
		if (parentSkuCount > 0) {
			ElMessage.warning('该分类下已有商品，不能再添加子分类');
			return;
		}
		categoryTitle.value = parentId > 0 ? '添加子分类' : '添加分类';
		categoryRef.value?.openDialog({ parentId, level: parentLevel + 1, orderNo: 100 });
	};

	const openEditCategory = (row: any) => {
		categoryTitle.value = '编辑分类';
		categoryRef.value?.openDialog(row);
	};

	// 删除分类：有子分类时前端先拦；分类下是否有物料由后端校验（提示带数量）
	const delCategory = async (row: any) => {
		if (row.children?.length > 0) {
			ElMessage.warning('该分类下还有子分类，请先删除子分类');
			return;
		}
		if (!(await confirmDelete('删除分类', `确定删除分类：【${row.name}】?`))) return;
		await wmsItemCategoryApi.remove(row.id);
		ElMessage.success('删除成功');
		await loadTree();
		// 删的正好是当前选中分类 → 自动回到「全部」并刷新右侧
		if (currentCat.value.id === row.id) onNodeClick(treeData.value[0]);
		else handleQuery();
	};

	// 分类弹窗保存后：刷新树（分类名/结构调整后左右两侧保持一致）
	const onCategoryChanged = async () => {
		await loadTree();
		handleQuery();
	};

	// ===== 物料的增删改 =====
	const skuRef = ref();
	const skuTitle = ref('新增商品');

	// 新增商品：默认带出当前选中的末级分类（按钮已保证是末级）
	const openAddSku = () => {
		skuTitle.value = '新增商品';
		skuRef.value?.openDialog({ categoryId: currentCat.value.id, status: 1, unit: '个' });
	};

	const openEditSku = (row: any) => {
		skuTitle.value = '编辑商品';
		skuRef.value?.openDialog(row);
	};

	const delSku = async (row: any) => {
		if (!(await confirmDelete('删除物料', `确定删除物料：【${row.name}】?`))) return;
		await wmsItemSkuApi.remove(row.id);
		ElMessage.success('删除成功');
		await onSkuChanged();
	};

	// 物料增删改后：刷新树（分类的 skuCount 变化，影响「新增子分类」按钮可用性）+ 右侧列表
	const onSkuChanged = async () => {
		await loadTree();
		handleQuery();
	};

	// 尺寸展示：长 × 宽 × 高，未维护的单项用 - 占位，三项都空则整列显示 -
	const fmtSize = (row: any) => {
		const parts = [row.length, row.width, row.height];
		if (parts.every((v) => v === null || v === undefined || v === '')) return '-';
		return parts.map((v) => (v === null || v === undefined || v === '' ? '-' : Number(v))).join(' × ');
	};

	onMounted(async () => {
		await loadTree();
		await handleQuery(); // 首次进入显示全部物料
	});
</script>

<style lang="scss" scoped>
	/* 左右分栏：左侧固定宽，右侧自适应；两卡片等高拉伸 */
	.split-row {
		display: flex;
		gap: 5px;
		flex: 1;
		min-height: 0;

		.left-panel {
			width: 320px;
			flex: none;
			display: flex;
			flex-direction: column;

			// 树区域占满卡片剩余高度，超出滚动
			:deep(.el-card__body) {
				flex: 1;
				display: flex;
				flex-direction: column;
				min-height: 0;
			}

			:deep(.el-tree) {
				flex: 1;
				overflow: auto;
			}
		}

		:deep(.full-table) {
			flex: 1;
			min-width: 0;
		}
	}

	/* 卡片标题行：标题居左、操作居右 */
	.panel-hd {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin-bottom: 8px;

		.panel-title {
			font-weight: 600;
		}

		.panel-sub {
			font-weight: 400;
			font-size: 12px;
			color: var(--el-text-color-secondary);
		}
	}

	/* 树节点：名称占满，hover 才显示操作按钮（对应原型交互） */
	.tree-node {
		display: flex;
		align-items: center;
		justify-content: space-between;
		width: 100%;
		padding-right: 4px;

		.node-ops {
			display: none;
		}

		&:hover .node-ops {
			display: inline-flex;
		}
	}
</style>
