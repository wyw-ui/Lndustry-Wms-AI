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
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="批次号" clearable @keyup.enter="handleQuery" style="width: 160px" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsBatch:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsBatch:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column label="仓库" width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? scope.row.warehouseId }}</template>
				</el-table-column>
				<el-table-column label="物料" min-width="150" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.sku?.name ?? scope.row.skuId }}</template>
				</el-table-column>
				<el-table-column prop="batchNo" label="批次号" width="150" align="center" show-overflow-tooltip />
				<!-- 日期列必须绑 prop：formatter 的 cellValue 取自 row[prop]，缺 prop 永远拿到 undefined 显示 '-' -->
				<el-table-column prop="productionDate" label="生产日期" width="110" align="center" :formatter="fmtDate" />
				<el-table-column prop="expiryDate" label="失效日期" width="110" align="center" :formatter="fmtDate" />
				<el-table-column prop="inboundDate" label="入库日期" width="110" align="center" :formatter="fmtDate" />
				<el-table-column prop="remark" label="备注" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column label="创建时间" width="165" align="center">
					<template #default="scope">{{ (scope.row.createTime || '').replace('T', ' ').substring(0, 19) }}</template>
				</el-table-column>
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsBatch:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsBatch:delete'">删除</el-button>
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

		<EditBatch ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsBatch">
// ============================================================================
// 批次管理：批次绑定 SKU 和仓库，库存按「仓库 + SKU + 批次号」标识一批货。
// 列表用 PageVo 的导航对象（warehouse.sku）直接显示名称，无需前端二次查询。
// 批次号默认不填：新增弹窗留空时后端按编码规则（BATCH_NO）自动生成。
// （原 qc_status 质检状态已随表列移除）
// ============================================================================
import { onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import EditBatch from './component/editBatch.vue';
import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
import WmsRefSelect from '../../common/wmsRefSelect.vue';
import { wmsBatchApi, wmsWarehouseApi, wmsItemSkuApi } from '/@/api/wms';

// 列表通用逻辑（加载/分页/重置由组合式函数处理）
const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsBatchApi.getPage(p));

const editRef = ref();
const editTitle = ref('');

onMounted(() => handleQuery());

// 日期列格式化：后端返回 ISO 串（2026-10-23T00:00:00），表格只显示日期部分
const fmtDate = (_row: any, _col: any, value: any) => (value || '').substring(0, 10) || '-';

// 打开新增弹窗（批次号留空，由后端按编码规则自动生成）
const openAdd = () => {
	editTitle.value = '添加批次';
	editRef.value?.openDialog({});
};

// 打开编辑弹窗
const openEdit = (row: any) => {
	editTitle.value = '编辑批次';
	editRef.value?.openDialog(row);
};

// 删除（物理删除，表无软删列）
const del = async (row: any) => {
	if (!(await confirmDelete('删除批次', `确定删除批次【${row.batchNo}】？删除后不可恢复。`))) return;
	await wmsBatchApi.remove(row.id);
	ElMessage.success('删除成功');
	handleQuery();
};
</script>
