<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="全部仓库" style="width: 170px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="物料">
					<WmsRefSelect v-model="queryParams.skuId" :api="wmsItemSkuApi" label-field="name" placeholder="全部物料" style="width: 170px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="StatusEnum" render-as="select" clearable placeholder="全部" style="width: 130px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="物料编码/名称" clearable @keyup.enter="handleQuery" style="width: 180px" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsItemStockWarning:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsItemStockWarning:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区：一行 = 某仓库某物料的阈值配置，库存与预警按「仓库 + 物料」合计后实时计算 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column label="仓库" width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? scope.row.warehouseId }}</template>
				</el-table-column>
				<el-table-column label="物料编码" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.sku?.code ?? scope.row.skuId }}</template>
				</el-table-column>
				<el-table-column label="物料名称" min-width="150" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.sku?.name ?? scope.row.skuId }}</template>
				</el-table-column>
				<el-table-column label="规格" min-width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.sku?.spec || '-' }}</template>
				</el-table-column>
				<el-table-column label="最低库存" width="100" align="center">
					<template #default="scope">{{ scope.row.minStock ?? 0 }}</template>
				</el-table-column>
				<el-table-column label="最高库存" width="100" align="center">
					<template #default="scope">{{ scope.row.maxStock ?? '不限' }}</template>
				</el-table-column>
				<el-table-column label="当前库存" width="100" align="center">
					<template #default="scope">{{ scope.row.stockQty ?? 0 }}</template>
				</el-table-column>
				<el-table-column label="合计可用" width="100" align="center">
					<template #default="scope">{{ scope.row.availableQty ?? 0 }}</template>
				</el-table-column>
				<el-table-column label="状态" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="StatusEnum" /></template>
				</el-table-column>
				<el-table-column label="预警" width="100" align="center">
					<template #default="scope">
						<el-tooltip effect="dark" :content="warningTip(scope.row)" placement="top">
							<el-tag :type="warningInfo(scope.row).type" size="small">{{ warningInfo(scope.row).text }}</el-tag>
						</el-tooltip>
					</template>
				</el-table-column>
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsItemStockWarning:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsItemStockWarning:delete'">删除</el-button>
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

		<EditStockWarning ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsItemStockWarning">
// ============================================================================
// 库存预警配置（设备与配置 → 库存预警配置）
// 一行配置 = 某仓库某物料的最低/最高库存阈值（同仓库同物料唯一）。
// 列表里的「当前库存 / 合计可用 / 预警」由后端按「仓库 + 物料」跨批次合计后实时回填，
// 不在本页计算，保证与库存台账使用同一口径（见 WmsItemStockWarningService.GetSnapshotAsync）。
// ============================================================================
import { onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import EditStockWarning from './component/editStockWarning.vue';
import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
import WmsRefSelect from '../../common/wmsRefSelect.vue';
import { wmsItemStockWarningApi, wmsWarehouseApi, wmsItemSkuApi } from '/@/api/wms';

// 列表通用逻辑（加载/分页/重置由组合式函数处理）
const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsItemStockWarningApi.getPage(p));

const editRef = ref();
const editTitle = ref('');

onMounted(() => handleQuery());

// 预警标签：停用优先显示「已停用」，否则按后端返回的预警级别着色
const warningInfo = (row: any): { type: 'danger' | 'warning' | 'success' | 'info'; text: string } => {
	if (row.status !== 1) return { type: 'info', text: '已停用' };
	if (row.warningLevel === 1) return { type: 'danger', text: '库存低' };
	if (row.warningLevel === 2) return { type: 'warning', text: '库存高' };
	return { type: 'success', text: '正常' };
};

// 标签提示：把判断依据（同仓合计可用 / 阈值）一起显示，避免只看到结论不知来源
const warningTip = (row: any) => `同仓合计可用 ${row.availableQty ?? 0} / 最低 ${row.minStock ?? 0} / 最高 ${row.maxStock ?? '不限'}`;

// 打开新增弹窗：默认启用、最低库存 0（0 表示不设下限）
const openAdd = () => {
	editTitle.value = '添加库存预警';
	editRef.value?.openDialog({ status: 1, minStock: 0 });
};

// 打开编辑弹窗
const openEdit = (row: any) => {
	editTitle.value = '编辑库存预警';
	editRef.value?.openDialog(row);
};

// 删除（物理删除，表无软删列）
const del = async (row: any) => {
	const skuName = row.sku?.name ?? row.skuId;
	if (!(await confirmDelete('删除库存预警', `确定删除【${row.warehouse?.name ?? row.warehouseId} / ${skuName}】的库存预警配置？删除后该物料不再预警。`))) return;
	await wmsItemStockWarningApi.remove(row.id);
	ElMessage.success('删除成功');
	handleQuery();
};
</script>
