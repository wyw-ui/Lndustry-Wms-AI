<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="所属仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" placeholder="全部仓库" width="150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="容器名称/编码" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="容器类型">
					<g-sys-dict v-model="queryParams.containerType" code="WmsContainerTypeEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="容器状态">
					<g-sys-dict v-model="queryParams.status" code="WmsContainerStatusEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsContainer:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsContainer:add'">新增</el-button>
					<el-button type="primary" icon="ele-CopyDocument" @click="openBatch" v-auth="'wmsContainer:batchAdd'">批量生成</el-button>
					<el-button type="danger" icon="ele-Delete" :disabled="!selectedRows.length" @click="batchDel" v-auth="'wmsContainer:delete'">批量删除</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table ref="tableRef" :data="rows" style="width: 100%" v-loading="loading" border @selection-change="onSelectionChange">
				<el-table-column type="selection" width="45" align="center" />
				<el-table-column type="index" label="序号" width="60" align="center" />
				<!-- 仓库名由分页接口带出（WmsContainerPageVo.Warehouse 导航），未指定仓库时显示空 -->
				<el-table-column prop="warehouse.name" label="所属仓库" width="110" align="center" show-overflow-tooltip />
				<el-table-column prop="code" label="容器编码" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="容器名称" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column label="容器类型" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.containerType" code="WmsContainerTypeEnum" /></template>
				</el-table-column>
				<el-table-column prop="loadWeight" label="额定载重" width="100" align="center" />
				<!-- 2026-10 补充列：当前装载单位数（与容器装载明细对应） -->
				<el-table-column prop="currentUnitQty" label="当前装载" width="100" align="center" />

				<!-- 前一个所在库位（移库轨迹：后端按 pre_location_id 回填库位名，名称空回退编码；无移库记录显示空） -->
				<el-table-column prop="preLocationName" label="前一个所在库位" width="150" align="center" show-overflow-tooltip />
				<el-table-column prop="locationCode" label="当前所在库位" width="150" align="center" show-overflow-tooltip />
				<el-table-column label="容器状态" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsContainerStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsContainer:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsContainer:delete'">删除</el-button>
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

		<EditContainer ref="editRef" :title="editTitle" @handle-query="handleQuery" />
		<BatchContainer ref="batchRef" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsContainer">
// ============================================================================
// 容器管理（原型：系统设置 → 基础资料 → 容器管理）
// 维护托盘/料箱/周转箱/铁笼等容器档案，容器在库内流转时记录其所在库位。
// ============================================================================
import { onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import EditContainer from './component/editContainer.vue';
import BatchContainer from './component/batchContainer.vue';
import { useWmsTable, confirmDelete, removeBatch } from '../../common/useWmsTable';
import WmsRefSelect from '../../common/wmsRefSelect.vue';
import { wmsContainerApi, wmsWarehouseApi } from '/@/api/wms';

// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsContainerApi.getPage(p));

const editRef = ref();
const editTitle = ref('');
const batchRef = ref();
/** 表格多选：批量删除用 */
const tableRef = ref();
const selectedRows = ref<any[]>([]);

onMounted(() => handleQuery());

// 打开新增弹窗：给一个符合后端枚举默认值的初始对象（containerType 默认 1=托盘，status 默认 1=空闲）
// 带上列表当前筛选的仓库，弹窗内母容器/当前库位下拉即可按该仓库过滤
const openAdd = () => {
	editTitle.value = '添加容器';
	editRef.value?.openDialog({ status: 1, containerType: 1, warehouseId: queryParams.warehouseId || undefined });
};

// 打开编辑弹窗
const openEdit = (row: any) => {
	editTitle.value = '编辑容器';
	editRef.value?.openDialog(row);
};

// 打开批量生成弹窗（按库位表批量生成对应容器）
const openBatch = () => batchRef.value?.openDialog();

// 删除
const del = async (row: any) => {
	if (!(await confirmDelete('删除容器', `确定删除容器：【${row.name}】?`))) return;
	await wmsContainerApi.remove(row.id);
	ElMessage.success('删除成功');
	handleQuery();
};

// 表格多选变化
const onSelectionChange = (list: any[]) => {
	selectedRows.value = list;
};

// 批量删除：逐条调用单删接口；某条失败立即停止并提示，列表照常刷新
const batchDel = async () => {
	const list = selectedRows.value;
	if (!list.length) return;
	if (!(await confirmDelete('批量删除容器', `确定删除选中的 ${list.length} 个容器？`))) return;
	try {
		await removeBatch((id) => wmsContainerApi.remove(id), list.map((r) => r.id));
		ElMessage.success(`已删除 ${list.length} 个容器`);
	} catch {
		// 请求拦截器已提示失败原因
	} finally {
		tableRef.value?.clearSelection();
		selectedRows.value = [];
		await handleQuery();
	}
};
</script>
