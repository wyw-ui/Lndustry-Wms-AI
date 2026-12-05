<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1000px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> 任务明细 - {{ state.task?.taskNo ?? '' }}</span>
			</div>
		</template>

		<!-- 任务头信息：列表页不再用表格展开行，点「明细」进弹框后才拉详情 -->
		<el-descriptions :column="3" border size="small" v-loading="state.loading">
			<el-descriptions-item label="任务单号">{{ state.task?.taskNo || '—' }}</el-descriptions-item>
			<el-descriptions-item label="任务类型"><g-sys-dict v-model="state.task.orderType" code="WmsTaskOrderTypeEnum" /></el-descriptions-item>
			<el-descriptions-item label="操作类型"><g-sys-dict v-model="state.task.optType" code="WmsTaskOptTypeEnum" /></el-descriptions-item>
			<el-descriptions-item label="状态"><g-sys-dict v-model="state.task.status" code="WmsTaskStatusEnum" /></el-descriptions-item>
			<el-descriptions-item label="波次号">{{ state.task?.waveNo || '—' }}</el-descriptions-item>
			<el-descriptions-item label="执行人">{{ state.task?.executorUserName || '—' }}</el-descriptions-item>
			<el-descriptions-item label="任务数量">{{ state.task?.quantity ?? 0 }}</el-descriptions-item>
			<el-descriptions-item label="前/后位">{{ depthText(state.task?.depthNo) }}</el-descriptions-item>
			<el-descriptions-item label="完成时间">{{ state.task?.finishTime || '—' }}</el-descriptions-item>
			<el-descriptions-item label="异常说明" :span="3">{{ state.task?.abnormalReason || '—' }}</el-descriptions-item>
		</el-descriptions>

		<div style="margin: 12px 0 8px; font-weight: 600">作业明细（{{ state.details.length }} 行）</div>
		<el-table :data="state.details" size="small" border max-height="420" v-loading="state.loading">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column label="物料编码·名称" min-width="180" align="center" show-overflow-tooltip>
				<template #default="s">{{ s.row.skuCode }} · {{ s.row.skuName }}</template>
			</el-table-column>
			<el-table-column prop="specDesc" label="规格" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="batchNo" label="批次号" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="containerCode" label="容器编码" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="locationCode" label="作业库位" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="toLocationCode" label="目标库位" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="quantity" label="应作业量" width="100" align="center" />
			<el-table-column prop="actualQty" label="实际量" width="100" align="center" />
		</el-table>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsTaskDetailDialog">
	// ============================================================================
	// 任务明细弹框（原型：任务中心 → 明细）
	// 【为什么独立弹框】列表页原来是 type="expand" 内嵌子表，明细列多、窄屏要横向滚动，
	//   且展开行的懒加载状态挂在列表 row 上，翻页/刷新容易串数据；改为弹框后一次只展示一张任务的明细。
	// 【数据源】列表分页接口返回的 details 恒为空数组，明细必须单独调 /wmsTask/detail?id=。
	// ============================================================================
	import { reactive } from 'vue';
	import { wmsTaskApi } from '/@/api/wms';

	const state = reactive({
		isShowDialog: false,
		loading: false,
		task: {} as any,
		details: [] as any[],
	});

	// 前后位（wms_task.depth_no：1=前位 2=后位，历史任务未回填显示「—」）
	const depthText = (depthNo: any) => (depthNo === 2 ? '后位' : depthNo === 1 ? '前位' : '—');

	// 拉任务明细
	const loadDetail = async (id: number) => {
		state.loading = true;
		try {
			const res = await wmsTaskApi.getDetail(id);
			state.details = res.data?.result?.details ?? [];
		} finally {
			state.loading = false;
		}
	};

	// 打开弹框：row = 列表行（头信息直接展示，明细异步补齐）
	const openDialog = (row: any) => {
		state.task = row ?? {};
		state.details = [];
		state.isShowDialog = true;
		loadDetail(row.id);
	};

	defineExpose({ openDialog });
</script>
