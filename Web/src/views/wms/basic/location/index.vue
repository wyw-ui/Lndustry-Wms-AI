<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="全部仓库" style="width: 180px" @change="onWarehouseChange" />
				</el-form-item>
				<el-form-item label="巷道">
					<!-- 级联：选了仓库只列该仓库的巷道（与库区同款写法，未选返回全部） -->
					<WmsRefSelect v-model="queryParams.aisleId" :api="wmsAisleApi" :params="{ warehouseId: queryParams.warehouseId }" label-field="name" placeholder="全部巷道" style="width: 180px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="库区">
					<!-- 级联：选了仓库只列该仓库的库区（未选返回全部） -->
					<WmsRefSelect v-model="queryParams.zoneId" :api="wmsZoneApi" :params="{ warehouseId: queryParams.warehouseId }" label-field="name" placeholder="全部库区" style="width: 180px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="库位编码/名称/备注" clearable @keyup.enter="handleQuery" style="width: 180px" />
				</el-form-item>
				<el-form-item label="库位类型">
					<g-sys-dict v-model="queryParams.locationType" code="wms_location_type" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="库位状态">
					<g-sys-dict v-model="queryParams.status" code="wms_location_status" render-as="select" clearable placeholder="全部" style="width: 140px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsLocation:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsLocation:add'">新增</el-button>
					<el-button type="primary" icon="ele-CopyDocument" @click="openBatch" v-auth="'wmsLocation:batchAdd'">批量配置</el-button>
					<el-button type="danger" icon="ele-Delete" :disabled="!selectedRows.length" @click="batchDel" v-auth="'wmsLocation:delete'">批量删除</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table ref="tableRef" :data="rows" style="width: 100%" v-loading="loading" border @selection-change="onSelectionChange">
				<el-table-column type="selection" width="45" align="center" />
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="warehouse.name" label="所属仓库" width="120" align="center" show-overflow-tooltip />
				<el-table-column prop="aisle.name" label="所属巷道" width="120" align="center" show-overflow-tooltip />
				<el-table-column prop="zone.name" label="所属库区" width="120" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="库位名称" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="code" label="库位编码" width="140" align="center" show-overflow-tooltip />
				<el-table-column label="库位类型" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.locationType" code="wms_location_type" /></template>
				</el-table-column>
				<el-table-column prop="rowNo" label="排" width="60" align="center" />
				<el-table-column prop="colNo" label="列" width="60" align="center" />
				<el-table-column prop="layerNo" label="层" width="60" align="center" />
				<!-- 深度（前后位）：depth_no 1=前位,2=后位；单深库位恒为前位，未填显示空 -->
				<el-table-column label="深度" width="70" align="center">
					<template #default="scope">{{ scope.row.depthNo === 1 ? '前位' : scope.row.depthNo === 2 ? '后位' : '' }}</template>
				</el-table-column>
				<el-table-column prop="maxWeight" label="载重(kg)" width="90" align="center" />
				<el-table-column prop="maxVolume" label="容积(m³)" width="90" align="center" />
				<el-table-column label="库位状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="wms_location_status" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsLocation:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsLocation:delete'">删除</el-button>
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

		<EditLocation ref="editRef" :title="editTitle" @handle-query="handleQuery" />
		<BatchLocation ref="batchRef" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsLocation">
// ============================================================================
// 库位管理（原型：系统设置 → 仓储信息 → 库位管理）
// 库位是仓库中实际存放货物的最小单元，必属一个物理巷道（aisleId），库区为可选逻辑分组。
// 除了单个新增，还支持「批量配置」：按列层矩阵（排-列-层）一次性生成一批库位。
// 【新版模型】类型/状态为字符串契约值（手写字典 wms_location_type / wms_location_status），
// 占用与否由库存表体现，库位状态仅表示可用/禁用/锁定；删除为物理删除（有库存时后端拒绝）。
// ============================================================================
import { onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import EditLocation from './component/editLocation.vue';
import BatchLocation from './component/batchLocation.vue';
import WmsRefSelect from '../../common/wmsRefSelect.vue';
import { useWmsTable, confirmDelete, removeBatch } from '../../common/useWmsTable';
import { wmsLocationApi, wmsWarehouseApi, wmsZoneApi, wmsAisleApi } from '/@/api/wms';

// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsLocationApi.getPage(p));

const editRef = ref();
const editTitle = ref('');
const batchRef = ref();
/** 表格多选：批量删除用 */
const tableRef = ref();
const selectedRows = ref<any[]>([]);

onMounted(() => handleQuery());

// 打开新增弹窗：给一个符合后端默认值的初始对象（类型 PALLET、状态 AVAILABLE）
const openAdd = () => {
	editTitle.value = '添加库位';
	editRef.value?.openDialog({ status: 'AVAILABLE', locationType: 'PALLET' });
};

// 打开编辑弹窗
const openEdit = (row: any) => {
	editTitle.value = '编辑库位';
	editRef.value?.openDialog(row);
};

// 打开批量配置弹窗
const openBatch = () => {
	batchRef.value?.openDialog();
};

// 用户切换查询仓库 → 已选库区/巷道不属于新仓库，清掉重选后立即按新仓库查询
const onWarehouseChange = () => {
	queryParams.zoneId = undefined;
	queryParams.aisleId = undefined;
	handleFilterChange();
};

// 删除（后端物理删除；库位上还有库存时后端会拒绝并提示）
const del = async (row: any) => {
	if (!(await confirmDelete('删除库位', `确定删除库位：【${row.code}】?`))) return;
	await wmsLocationApi.remove(row.id);
	ElMessage.success('删除成功');
	handleQuery();
};

// 表格多选变化
const onSelectionChange = (list: any[]) => {
	selectedRows.value = list;
};

// 批量删除：逐条调用单删接口；某条失败（如有库存）立即停止并提示，列表照常刷新
const batchDel = async () => {
	const list = selectedRows.value;
	if (!list.length) return;
	if (!(await confirmDelete('批量删除库位', `确定删除选中的 ${list.length} 个库位？`))) return;
	try {
		await removeBatch((id) => wmsLocationApi.remove(id), list.map((r) => r.id));
		ElMessage.success(`已删除 ${list.length} 个库位`);
	} catch {
		// 请求拦截器已提示失败原因（如库位上仍有库存）
	} finally {
		tableRef.value?.clearSelection();
		selectedRows.value = [];
		await handleQuery();
	}
};
</script>
