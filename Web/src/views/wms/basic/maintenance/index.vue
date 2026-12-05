<template>
	<div class="wms-container">
		<!-- 查询区：设备 / 维护类型 / 状态 / 关键字，下拉选中即刷新 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="设备">
					<WmsRefSelect v-model="queryParams.deviceId" :api="wmsDeviceApi" label-field="deviceName" placeholder="全部设备" style="width: 170px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="维护类型">
					<g-sys-dict v-model="queryParams.maintenanceType" code="WmsDeviceMaintenanceTypeEnum" render-as="select" clearable placeholder="全部" style="width: 130px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsDeviceMaintenanceStatusEnum" render-as="select" clearable placeholder="全部" style="width: 120px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="维护单号/标题" clearable @keyup.enter="handleQuery" style="width: 170px" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsDeviceMaintenance:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsDeviceMaintenance:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="recordNo" label="维护单号" width="165" align="center" show-overflow-tooltip />
				<el-table-column label="设备" min-width="150" align="center" show-overflow-tooltip>
					<template #default="scope">
						{{ scope.row.device ? `${scope.row.device.deviceCode} ${scope.row.device.deviceName}` : scope.row.deviceId }}
					</template>
				</el-table-column>
				<el-table-column label="维护类型" width="95" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.maintenanceType" code="WmsDeviceMaintenanceTypeEnum" /></template>
				</el-table-column>
				<el-table-column prop="title" label="标题/故障简述" min-width="180" align="center" show-overflow-tooltip />
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsDeviceMaintenanceStatusEnum" /></template>
				</el-table-column>
				<el-table-column label="报修时间" width="165" align="center">
					<template #default="scope">{{ fmtTime(scope.row.reportTime) }}</template>
				</el-table-column>
				<el-table-column prop="laborMinutes" label="工时(分钟)" width="100" align="center" />
				<el-table-column label="总成本" width="100" align="center">
					<template #default="scope">{{ Number(scope.row.totalCost ?? 0).toFixed(2) }}</template>
				</el-table-column>
				<el-table-column label="操作" width="330" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-View" text type="primary" @click="openView(scope.row)" v-auth="'wmsDeviceMaintenance:page'">查看</el-button>
						<el-button v-if="scope.row.status === 1" text type="primary" @click="startRow(scope.row)" v-auth="'wmsDeviceMaintenance:start'">开始</el-button>
						<el-button v-if="scope.row.status === 2" text type="success" @click="finishRow(scope.row)" v-auth="'wmsDeviceMaintenance:finish'">完成</el-button>
						<el-button v-if="[1, 2].includes(scope.row.status)" text type="warning" @click="cancelRow(scope.row)" v-auth="'wmsDeviceMaintenance:cancel'">取消</el-button>
						<!-- 已完成的维护记录进入只读状态，不允许再编辑；需要改动请查看详情或新增记录 -->
						<el-button v-if="Number(scope.row.status) !== 3" icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsDeviceMaintenance:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsDeviceMaintenance:delete'">删除</el-button>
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

		<EditMaintenance ref="editRef" :title="editTitle" @handle-query="handleQuery" />
		<ViewMaintenance ref="viewRef" />
	</div>
</template>

<script lang="ts" setup name="wmsDeviceMaintenance">
// ============================================================================
// 设备维护记录（设备与配置 → 设备维护）：保养/维修/点检/校准
// 后端 wms_device_maintenance_record 无软删列 → 删除为物理删除；
// 维护单号留空时由后端按编码规则（SB-日期-流水）生成，手填则校验唯一。
// ============================================================================
import { onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import EditMaintenance from './component/editMaintenance.vue';
import ViewMaintenance from './component/viewMaintenance.vue';
import { useWmsTable, confirmDelete, confirmAction } from '../../common/useWmsTable';
import WmsRefSelect from '../../common/wmsRefSelect.vue';
import { wmsDeviceApi, wmsDeviceMaintenanceApi } from '/@/api/wms';

// 列表通用逻辑（加载/分页/重置由组合式函数处理）
const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) =>
	wmsDeviceMaintenanceApi.getPage(p)
);

const editRef = ref();
const editTitle = ref('');
const viewRef = ref();

onMounted(() => handleQuery());

// 时间列格式化：后端返回 ISO 串，表格显示为 yyyy-MM-dd HH:mm:ss；空值显示 -
const fmtTime = (value: any) => (value ? value.replace('T', ' ').substring(0, 19) : '-');

// 打开新增弹窗：默认保养 + 待处理 + 当前时间
const openAdd = () => {
	editTitle.value = '新增维护记录';
	const now = new Date();
	const pad = (n: number) => String(n).padStart(2, '0');
	const reportTime = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
	editRef.value?.openDialog({ maintenanceType: 1, status: 1, reportTime, laborMinutes: 0, totalCost: 0 });
};

// 打开编辑弹窗
const openEdit = (row: any) => {
	editTitle.value = '编辑维护记录';
	editRef.value?.openDialog(row);
};

// 打开查看弹窗（只读展示全部字段与备件明细）
const openView = (row: any) => {
	viewRef.value?.openDialog(row);
};

// 删除（物理删除，表无软删列）
const del = async (row: any) => {
	if (!(await confirmDelete('删除维护记录', `确定删除维护记录【${row.recordNo} ${row.title}】？`))) return;
	await wmsDeviceMaintenanceApi.remove(row.id);
	ElMessage.success('删除成功');
	handleQuery();
};

// ---------------- 状态流转（列表快捷操作，免进编辑弹窗改状态） ----------------
// 开始：待处理 → 处理中（后端自动补开始时间）
const startRow = async (row: any) => {
	await wmsDeviceMaintenanceApi.start(row.id);
	ElMessage.success('已开始处理');
	handleQuery();
};

// 完成：处理中 → 完成（后端补开始时间并记录完成时间）
const finishRow = async (row: any) => {
	if (!(await confirmAction(`确认完成维护记录【${row.recordNo} ${row.title}】？`))) return;
	await wmsDeviceMaintenanceApi.finish(row.id);
	ElMessage.success('已完成');
	handleQuery();
};

// 取消：待处理/处理中 → 取消（已完成的记录后端会拒绝）
const cancelRow = async (row: any) => {
	if (!(await confirmAction(`确认取消维护记录【${row.recordNo} ${row.title}】？`))) return;
	await wmsDeviceMaintenanceApi.cancel(row.id);
	ElMessage.success('已取消');
	handleQuery();
};
</script>
