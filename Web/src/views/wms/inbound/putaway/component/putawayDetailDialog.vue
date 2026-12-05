<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="min(1400px, 96vw)" top="4vh" destroy-on-close>
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> 上架任务详细 </span>
			</div>
		</template>

		<!-- 任务头信息 -->
		<el-descriptions :column="3" border size="small" class="mb10">
			<el-descriptions-item label="任务单号">{{ state.task.orderNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="入库单号">{{ state.task.inboundOrderNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="状态"><g-sys-dict v-model="state.task.status" code="WmsPutawayStatusEnum" /></el-descriptions-item>
			<el-descriptions-item label="执行人">{{ state.task.operatorUserName || '-' }}</el-descriptions-item>
			<el-descriptions-item label="完成时间">{{ state.task.finishTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="备注">{{ state.task.remark || '-' }}</el-descriptions-item>
		</el-descriptions>

		<!-- 上架详细：一行 = 一个目标库位 + 该库位要上架的物料与数量；限高后表体滚动，长列表不撑破弹框 -->
		<el-table :data="state.details" border size="small" v-loading="state.loading" max-height="calc(100vh - 250px)" style="width: 100%">
			<el-table-column type="index" label="序号" width="50" align="center" />
			<el-table-column label="物料编码" width="120" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.code ?? '-' }}</template>
			</el-table-column>
			<el-table-column label="物料名称" min-width="130" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.name ?? '-' }}</template>
			</el-table-column>
			<el-table-column label="规格" width="90" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.spec || '-' }}</template>
			</el-table-column>
			<el-table-column prop="batchNo" label="批次号" width="110" align="center" show-overflow-tooltip />
			<el-table-column prop="qty" label="上架数量" width="90" align="center" />
			<el-table-column label="源库位" width="110" align="center" show-overflow-tooltip>
				<template #default="scope">{{ getLocationCode(scope.row.fromLocationId) }}</template>
			</el-table-column>
			<el-table-column label="目标库位" width="120" align="center">
				<template #default="scope">
					<el-tag v-if="scope.row.toLocationCode" size="small" type="success">{{ scope.row.toLocationCode }}</el-tag>
					<span v-else style="color: #909399">待上架分配</span>
				</template>
			</el-table-column>
			<el-table-column label="设备任务状态" width="130" align="center">
				<template #default="scope">
					<g-sys-dict
						v-if="scope.row.deviceTaskStatus !== null && scope.row.deviceTaskStatus !== undefined"
						v-model="scope.row.deviceTaskStatus"
						code="WmsTaskStatusEnum"
					/>
					<span v-else style="color: #909399">未下发</span>
				</template>
			</el-table-column>
			<el-table-column prop="remark" label="备注" min-width="130" align="center" show-overflow-tooltip />
		</el-table>
		<div class="mt10" style="color: #909399; font-size: 12px">合计上架数量：{{ totalQty }}；共 {{ state.details.length }} 行明细 / {{ locationCount }} 个目标库位</div>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsPutawayDetailDialog">
	// ============================================================================
	// 上架任务详细弹框（只读）
	// 明细是点「上架」后按库位承重分解后的落库结果：一行 = 一个目标库位 + 该库位的上架物料与数量，
	// 因此「要库位」和「上架物料数据」在同一行里，展开行不再需要。
	// ============================================================================
	import { computed, reactive } from 'vue';
	import { wmsPutawayTaskApi, wmsLocationApi } from '/@/api/wms';

	const state = reactive({
		isShowDialog: false,
		loading: false,
		task: {} as any,
		details: [] as any[],
		locationMap: {} as Record<string, string>,
	});

	const totalQty = computed(() => state.details.reduce((sum: number, d: any) => sum + Number(d.qty ?? 0), 0));
	const locationCount = computed(() => new Set(state.details.map((d: any) => d.toLocationCode).filter(Boolean)).size);

	const getLocationCode = (id: number) => state.locationMap[id] || '-';

	const openDialog = async (row: any) => {
		state.task = { ...row };
		state.details = [];
		state.isShowDialog = true;
		state.loading = true;
		try {
			const [detailRes, locRes] = await Promise.all([wmsPutawayTaskApi.getDetail(row.id), wmsLocationApi.getList()]);
			const task = detailRes.data?.result ?? {};
			state.task = task;
			// 后端已把设备任务状态回填到每条上架明细，前端直接渲染即可
			state.details = task.details ?? [];
			const locations = locRes.data?.result?.items ?? locRes.data?.result ?? [];
			state.locationMap = Object.fromEntries(locations.map((l: any) => [l.id, l.code]));
		} finally {
			state.loading = false;
		}
	};

	defineExpose({ openDialog });
</script>
