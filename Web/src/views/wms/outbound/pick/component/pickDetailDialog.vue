<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1080px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> 拣货任务详细 </span>
			</div>
		</template>

		<!-- 任务头信息 -->
		<el-descriptions :column="3" border size="small" class="mb20">
			<el-descriptions-item label="拣货任务单号">{{ state.task.orderNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="关联出库订单">{{ state.task.outboundOrderNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="波次号">{{ state.task.waveNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="仓库">{{ state.task.warehouse?.name || '-' }}</el-descriptions-item>
			<el-descriptions-item label="拣货员">{{ state.task.pickerUserName || '-' }}</el-descriptions-item>
			<el-descriptions-item label="状态"><g-sys-dict v-model="state.task.status" code="WmsPickStatusEnum" /></el-descriptions-item>
			<el-descriptions-item label="完成时间">{{ state.task.finishTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="异常说明">{{ state.task.abnormalReason || '-' }}</el-descriptions-item>
			<el-descriptions-item label="备注" :span="2">{{ state.task.remark || '-' }}</el-descriptions-item>
		</el-descriptions>

		<!-- 拣货明细：去向订单 / 库位 / 容器 / 物料批次 / 应拣实拣 -->
		<el-table :data="state.details" border size="small" v-loading="state.loading">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column prop="outboundOrderNo" label="出库订单号" width="170" align="center" show-overflow-tooltip />
			<el-table-column prop="locationCode" label="库位编码" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="containerCode" label="容器编码" width="130" align="center" show-overflow-tooltip />
			<el-table-column label="物料编码" width="130" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.code ?? '-' }}</template>
			</el-table-column>
			<el-table-column label="物料名称" min-width="150" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.name ?? '-' }}</template>
			</el-table-column>
			<el-table-column prop="batchNo" label="批次号" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="expectQty" label="应拣数量" width="100" align="center" />
			<el-table-column prop="actualQty" label="实拣数量" width="100" align="center" />
			<el-table-column label="明细状态" width="100" align="center">
				<template #default="scope">
					<el-tag :type="scope.row.status === 9 ? 'success' : 'warning'" size="small">
						{{ scope.row.status === 9 ? '已完成' : '待拣货' }}
					</el-tag>
				</template>
			</el-table-column>
		</el-table>
		<div class="mt10" style="color: #909399; font-size: 12px">共 {{ state.details.length }} 行拣货明细</div>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsPickDetailDialog">
	// ============================================================================
	// 拣货任务详细弹框（只读）：任务头 + 拣货明细，替代列表的展开行。
	// 打开时按任务Id拉详情接口取最新明细（含物料导航），避免把懒加载状态挂在列表行上串数据。
	// ============================================================================
	import { reactive } from 'vue';
	import { wmsPickTaskApi } from '/@/api/wms';

	const state = reactive({
		isShowDialog: false,
		loading: false,
		task: {} as any,
		details: [] as any[],
	});

	const openDialog = async (row: any) => {
		state.task = { ...row };
		state.details = [];
		state.isShowDialog = true;
		state.loading = true;
		try {
			const res = await wmsPickTaskApi.getDetail(row.id);
			const task = res.data?.result ?? {};
			state.task = task;
			state.details = task.details ?? [];
		} finally {
			state.loading = false;
		}
	};

	defineExpose({ openDialog });
</script>
