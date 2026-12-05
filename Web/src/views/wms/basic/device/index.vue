<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="全部仓库" style="width: 170px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="设备类型">
					<g-sys-dict v-model="queryParams.deviceType" code="WmsDeviceTypeEnum" render-as="select" clearable placeholder="全部" style="width: 130px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsDeviceStatusEnum" render-as="select" clearable placeholder="全部" style="width: 120px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="设备编码/名称" clearable @keyup.enter="handleQuery" style="width: 160px" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsDevice:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsDevice:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column label="所属仓库" width="110" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? scope.row.warehouseId }}</template>
				</el-table-column>
				<el-table-column prop="deviceName" label="设备名称" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="deviceCode" label="设备编码" width="130" align="center" show-overflow-tooltip />
				<el-table-column label="设备类型" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.deviceType" code="WmsDeviceTypeEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsDeviceStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="maintainCycle" label="维保周期(天)" width="105" align="center" />
				<el-table-column label="提醒天数(天)" width="105" align="center">
					<template #default="scope">{{ scope.row.nextMaintainTime ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="维保状态" width="95" align="center">
					<template #default="scope">
						<el-tag v-if="isDueMaintain(scope.row)" type="danger" size="small">待维护</el-tag>
						<span v-else>-</span>
					</template>
				</el-table-column>
				<el-table-column prop="deviceIp" label="通讯IP" width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="port" label="端口" width="70" align="center" />
				<!-- 坐标/优先级为内部调度参数，不在列表展示（2026-10 需求：界面去掉 X/Y/Z 坐标与优先级） -->
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsDevice:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsDevice:delete'">删除</el-button>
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

		<EditDevice ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsDevice">
// ============================================================================
// 设备管理（立库 WCS 设备档案）：堆垛机/穿梭车/输送线等设备台账。
// 列表用 PageVo 的导航对象（warehouse）直接显示仓库名称。
// 设备编码唯一（库内 wcs_device_pk），重复由后端校验兜底。
// ============================================================================
import { onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import EditDevice from './component/editDevice.vue';
import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
import WmsRefSelect from '../../common/wmsRefSelect.vue';
import { wmsDeviceApi, wmsWarehouseApi } from '/@/api/wms';

// 列表通用逻辑（加载/分页/重置由组合式函数处理）
const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsDeviceApi.getPage(p));

const editRef = ref();
const editTitle = ref('');

onMounted(() => handleQuery());

// 待维护判定：到期日 = 上次维保时间 + 维保周期(天)，到期日 ≤ 今天 + 提醒天数 时标记
// 上次维保时间/维保周期任一为空则不判定（无到期日）；提醒天数为空按 0 处理
const isDueMaintain = (row: any) => {
	if (!row.lastMaintainTime || row.maintainCycle == null) return false;
	const due = new Date(String(row.lastMaintainTime).replace('T', ' ').substring(0, 19).replace(/-/g, '/'));
	if (Number.isNaN(due.getTime())) return false;
	due.setDate(due.getDate() + Number(row.maintainCycle || 0));
	const threshold = new Date();
	threshold.setHours(0, 0, 0, 0);
	threshold.setDate(threshold.getDate() + Number(row.nextMaintainTime || 0));
	return due.getTime() <= threshold.getTime();
};

// 打开新增弹窗：给后端枚举默认值（状态=正常、类型=堆垛机）
// priority 已不在界面展示，但仍随表单提交默认值（后端调度需要该列，DB 默认值为 null）
const openAdd = () => {
	editTitle.value = '添加设备';
	editRef.value?.openDialog({ deviceType: 1, status: 1, priority: 100, maintainCycle: 180 });
};

// 打开编辑弹窗
const openEdit = (row: any) => {
	editTitle.value = '编辑设备';
	editRef.value?.openDialog(row);
};

// 删除（物理删除，表无软删列）
const del = async (row: any) => {
	if (!(await confirmDelete('删除设备', `确定删除设备【${row.deviceCode} ${row.deviceName}】？`))) return;
	await wmsDeviceApi.remove(row.id);
	ElMessage.success('删除成功');
	handleQuery();
};
</script>
