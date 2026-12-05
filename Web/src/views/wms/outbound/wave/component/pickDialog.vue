<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1080px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> 拣货任务 {{ state.task?.orderNo ? `：${state.task.orderNo}` : '' }} </span>
			</div>
		</template>

		<!-- 任务基本信息 -->
		<el-descriptions :column="4" border size="small" style="margin-bottom: 10px">
			<el-descriptions-item label="波次号">{{ state.task?.waveNo ?? '-' }}</el-descriptions-item>
			<el-descriptions-item label="仓库">{{ state.task?.warehouse?.name ?? '-' }}</el-descriptions-item>
			<el-descriptions-item label="拣货员">{{ state.task?.pickerUserName ?? '-' }}</el-descriptions-item>
			<el-descriptions-item label="状态">
				<g-sys-dict v-model="state.task.status" code="WmsPickStatusEnum" />
			</el-descriptions-item>
		</el-descriptions>

		<!-- 拣货明细：每种物料一行，可逐行「拣货」提交（可分多趟），也可整单一起提交 -->
		<el-table :data="state.task?.details ?? []" border size="small" v-loading="state.loading">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column prop="locationCode" label="拣货库位" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="containerCode" label="容器编码" width="120" align="center" show-overflow-tooltip />
			<el-table-column label="物料编码·名称" min-width="170" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.code ?? '-' }} · {{ scope.row.sku?.name ?? '-' }}</template>
			</el-table-column>
			<el-table-column prop="batchNo" label="批次号" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="expectQty" label="应拣数量" width="90" align="center" />
			<el-table-column label="实拣数量" width="155" align="center">
				<template #default="scope">
					<el-input-number
						v-model="scope.row.actualQty"
						:min="0"
						:max="scope.row.expectQty"
						:precision="0"
						class="w100"
						size="small"
						:disabled="state.readonly"
					/>
				</template>
			</el-table-column>
			<el-table-column label="行进度" width="110" align="center">
				<template #default="scope">
					<el-tag v-if="(scope.row.actualQty ?? 0) >= scope.row.expectQty" type="success" size="small">已拣满</el-tag>
					<el-tag v-else-if="(scope.row.actualQty ?? 0) > 0" type="warning" size="small">拣货中</el-tag>
					<el-tag v-else type="info" size="small">待拣</el-tag>
				</template>
			</el-table-column>
			<el-table-column label="操作" width="90" align="center" fixed="right">
				<template #default="scope">
					<!-- 按物料逐行拣货：只提交本行实拣数量；全部行拣满后任务自动结案、订单转待复核 -->
					<el-button
						v-if="!state.readonly"
						icon="ele-Check"
						text
						type="primary"
						size="small"
						:disabled="(scope.row.actualQty ?? 0) <= 0 || (scope.row.actualQty ?? 0) > scope.row.expectQty"
						@click="pickRow(scope.row)"
					>
						拣货
					</el-button>
					<span v-else>-</span>
				</template>
			</el-table-column>
		</el-table>

		<!-- 短拣提示：存在未拣满的明细时，必须显式勾选「缺货短拣」才能结案，避免误把半成品当完成 -->
		<el-alert v-if="shortageQty > 0 && !state.readonly" type="warning" :closable="false" show-icon style="margin-top: 10px"
			:title="`还有 ${shortageQty} 件未拣：可逐行/整单继续录实拣提交；现场确认无货的勾选下方「缺货短拣」结案`" />

		<template #footer>
			<span class="dialog-footer">
				<el-button v-if="state.task?.status === 2" type="warning" text @click="reportAbnormal">异常上报</el-button>
				<el-button v-if="state.task?.status === 3" type="success" text @click="resumePick">恢复拣货</el-button>
				<el-checkbox v-if="!state.readonly" v-model="state.finish" style="margin-right: 12px">缺货短拣，剩余不再拣</el-checkbox>
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
				<!-- 整单提交：把当前编辑的所有行一起提交（逐行点「拣货」也可以） -->
				<el-button v-if="!state.readonly" type="primary" @click="submitAll">提交拣货</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsWavePickDialog">
	// ============================================================================
	// 拣货任务弹窗（出库任务执行完成、拣货任务自动生成后，在「拣货中」时打开查看/逐行拣货）
	// 核心动作：按物料逐行录实拣数量 → 单行「拣货」提交（可分多趟），或整单一起提交。
	// 扣账链路（重要）：库存已在出库设备任务硬件完成时扣掉（先出库、后拣货）；
	//   提交拣货只回写实拣数据、不动库存；全部拣满（或勾选缺货短拣）结案时，
	//   订单流转「待复核」并生成复核单（WmsWaveService.ClosePickTaskAsync）。
	// ============================================================================
	import { computed, reactive } from 'vue';
	import { ElMessage, ElMessageBox } from 'element-plus';
	import { wmsWaveApi } from '/@/api/wms';

	const emits = defineEmits(['handleQuery']);

	const state = reactive({
		isShowDialog: false,
		loading: false,
		/** 当前拣货任务（含 details 明细） */
		task: {} as any,
		/** 只读：任务不是「待拣货/拣货中」时不允许提交 */
		readonly: true,
		/** 缺货短拣：勾选后本次提交即结案，未拣满的部分按缺货处理 */
		finish: false,
	});

	/** 未拣数量合计（提示用） */
	const shortageQty = computed(() => {
		const details = state.task?.details ?? [];
		return details.reduce((sum: number, d: any) => sum + Math.max(0, (d.expectQty ?? 0) - (d.actualQty ?? 0)), 0);
	});

	// 打开弹窗：按波次查拣货任务（含明细）
	const openDialog = async (wave: any) => {
		state.finish = false;
		state.loading = true;
		try {
			const res = await wmsWaveApi.getPickTask(wave.id);
			state.task = res.data?.result;
			// 出库任务执行完成前还没有拣货任务：提示并保持弹窗关闭
			if (!state.task?.id) {
				ElMessage.info('出库任务执行中，拣货任务将在设备完成后自动生成');
				return;
			}
			state.isShowDialog = true;
			// 已拣完/短拣完成/异常/作废都属于结案态，只读查看
			state.readonly = [0, 3, 4, 9].includes(state.task?.status);
		} finally {
			state.loading = false;
		}
	};

	/** 重新拉取任务（逐行拣货/异常上报/恢复后刷新状态） */
	const reload = async () => state.task?.waveId && (await openDialog({ id: state.task.waveId }));

	/** 结案态 = 拣货任务已收口（短拣完成/已完成），订单已流转待复核并生成复核单 */
	const isClosed = () => [4, 9].includes(state.task?.status);

	/** 结案后的统一提示：订单已转待复核，等复核确认出库 */
	const closedTip = () => ElMessage.success('全部拣货完成，订单已转待复核');

	// 拣货异常上报：任务挂起，由主管处理后再恢复
	const reportAbnormal = async () => {
		const { value } = await ElMessageBox.prompt('请填写异常原因（如：库位无货 / 实物破损 / 库位不符）', '拣货异常上报', {
			inputPattern: /\S+/,
			inputErrorMessage: '异常原因不能为空',
		});
		await wmsWaveApi.reportAbnormal({ id: state.task.id, reason: value });
		ElMessage.success('已上报异常，任务已挂起');
		await reload();
	};

	// 恢复拣货：异常处理完毕后继续录实拣数量
	const resumePick = async () => {
		await wmsWaveApi.resume(state.task.id);
		ElMessage.success('已恢复拣货');
		await reload();
	};

	/** 校验单行实拣：必须 > 0 且不超过应拣数量（组件 max 已限制，这里兜底提示） */
	const checkRow = (row: any) => {
		const qty = row.actualQty ?? 0;
		if (qty <= 0) {
			ElMessage.warning('请先录入本行实拣数量');
			return false;
		}
		if (qty > (row.expectQty ?? 0)) {
			ElMessage.warning('实拣数量不能超过应拣数量');
			return false;
		}
		return true;
	};

	// 按物料逐行拣货：只提交本行实拣数量，后端按增量回写；行行拣满后任务自动结案
	const pickRow = async (row: any) => {
		if (!checkRow(row)) return;
		await wmsWaveApi.submitPick({ id: state.task.id, details: [{ detailId: row.id, actualQty: row.actualQty }], finish: false });

		await reload();
		if (isClosed()) closedTip();
		else ElMessage.success(`物料 ${row.sku?.code ?? ''} 拣货已提交`);
		emits('handleQuery');
	};

	// 整单提交：当前编辑的所有行一起提交（勾选缺货短拣则直接结案）
	const submitAll = async () => {
		const details = (state.task?.details ?? []).map((d: any) => ({ detailId: d.id, actualQty: d.actualQty ?? 0 }));
		if (details.some((d: any, i: number) => d.actualQty > (state.task.details[i].expectQty ?? 0))) return ElMessage.warning('实拣数量不能超过应拣数量');
		if (details.every((d: any) => d.actualQty <= 0)) return ElMessage.warning('请至少录入一行实拣数量');

		await wmsWaveApi.submitPick({ id: state.task.id, details, finish: state.finish });

		await reload();
		if (isClosed()) closedTip();
		else ElMessage.success('拣货数据已保存，可继续逐行拣货');
		emits('handleQuery');
	};

	defineExpose({ openDialog });
</script>
