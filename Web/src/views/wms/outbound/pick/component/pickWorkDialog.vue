<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1080px" top="6vh">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-ShoppingCartFull /> </el-icon>
				<span> 拣货：{{ state.task.orderNo ?? '' }} </span>
			</div>
		</template>

		<el-descriptions :column="3" border size="small" class="mb20">
			<el-descriptions-item label="拣货任务单号">{{ state.task.orderNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="关联出库订单">{{ state.task.outboundOrderNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="波次号">{{ state.task.waveNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="状态"><g-sys-dict v-model="state.task.status" code="WmsPickStatusEnum" /></el-descriptions-item>
			<el-descriptions-item label="备注">{{ state.task.remark || '-' }}</el-descriptions-item>
		</el-descriptions>

		<!-- 拣货员：默认当前登录用户，可手选；提交拣货时回写任务 -->
		<div class="mb20" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
			<span style="color: #606266">拣货员：</span>
			<WmsUserSelect
				v-model="state.pickerUserId"
				v-model:name="state.pickerUserName"
				placeholder="选择拣货员（默认当前登录用户）"
				width="300px"
			/>
		</div>

		<!-- 逐行拣货：每行显示明细状态，拣满后该行置「已完成」且不可再录 -->
		<el-table :data="state.details" border size="small" v-loading="state.loading">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column label="物料编码" width="130" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.code ?? '-' }}</template>
			</el-table-column>
			<el-table-column label="物料名称" min-width="140" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.name ?? '-' }}</template>
			</el-table-column>
			<el-table-column prop="locationCode" label="库位" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="containerCode" label="容器" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="batchNo" label="批次号" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="expectQty" label="应拣数量" width="90" align="center" />
			<el-table-column label="明细状态" width="90" align="center">
				<template #default="scope">
					<el-tag :type="scope.row.status === 9 ? 'success' : 'warning'" size="small">
						{{ scope.row.status === 9 ? '已完成' : '待拣货' }}
					</el-tag>
				</template>
			</el-table-column>
			<el-table-column label="实拣数量" width="150" align="center">
				<template #default="scope">
					<el-input-number v-model="scope.row.actualQty" :min="0" :max="scope.row.expectQty" :precision="0" :step="1" size="small" :disabled="scope.row.status === 9" />
				</template>
			</el-table-column>
			<el-table-column label="操作" width="80" align="center" fixed="right">
				<template #default="scope">
					<el-button text type="primary" :disabled="scope.row.status === 9" @click="pickRow(scope.row)">拣货</el-button>
				</template>
			</el-table-column>
		</el-table>

		<div class="mt10">
			<el-checkbox v-model="state.finish">缺货短拣（勾选后直接结案，剩余数量记为短拣）</el-checkbox>
		</div>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
				<el-button type="primary" :loading="state.submitting" @click="submitAll">提交拣货</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsPickWorkDialog">
	// ============================================================================
	// 拣货任务「逐行拣货」弹框：只对「待拣货 / 拣货中」的任务开放。
	// 每行录实拣数量后提交，后端按增量回写并把拣满的明细置「已完成」；
	// 全部明细完成后任务自动结案（已完成/短拣完成），再到列表点「确认生成复核包装」。
	// 复用波次门面 SubmitPick，不另建一套拣货接口。
	// ============================================================================
	import { reactive } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsUserSelect from '../../../common/wmsUserSelect.vue';
	import { useWmsCurrentUser } from '../../../common/wmsCurrentUser';
	import { wmsPickTaskApi } from '/@/api/wms';

	const emits = defineEmits(['handleQuery']);

	const state = reactive({
		isShowDialog: false,
		loading: false,
		submitting: false,
		/** 缺货短拣：勾选后本次提交直接结案 */
		finish: false,
		task: {} as any,
		details: [] as any[],
		/** 拣货员（默认当前登录用户，可手选；Id 保留字符串避免雪花Id丢精度） */
		pickerUserId: '' as string,
		pickerUserName: '' as string,
	});
	const currentUser = useWmsCurrentUser();

	/** 打开弹框：拉最新任务明细（含物料导航与逐行状态） */
	const openDialog = async (row: any) => {
		state.task = { ...row };
		state.details = [];
		state.finish = false;
		state.pickerUserId = String(row.pickerUserId ?? currentUser.id ?? '');
		state.pickerUserName = row.pickerUserName || currentUser.name || '';
		state.isShowDialog = true;
		await reload();
	};

	/** 重新加载明细：每次提交后刷新，保证行状态/已拣数量是最新的 */
	const reload = async () => {
		state.loading = true;
		try {
			const res = await wmsPickTaskApi.getDetail(state.task.id);
			const task = res.data?.result ?? {};
			state.task = task;
			state.details = (task.details ?? []).map((d: any) => ({ ...d, actualQty: d.actualQty ?? 0 }));
		} finally {
			state.loading = false;
		}
	};

	/** 单行数量校验：实拣不能为 0、不能超应拣（后端另有乐观锁兜底） */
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

	/** 提交前校验拣货员已选择 */
	const checkPicker = () => {
		if (!state.pickerUserId) {
			ElMessage.warning('请选择拣货员');
			return false;
		}
		return true;
	};

	/** 提交单行：只回写本行实拣增量，后端拣满即把该明细置「已完成」 */
	const pickRow = async (row: any) => {
		if (!checkRow(row) || !checkPicker()) return;
		await wmsPickTaskApi.submitPick({
			id: state.task.id,
			pickerUserId: state.pickerUserId,
			pickerUserName: state.pickerUserName.trim(),
			details: [{ detailId: row.id, actualQty: row.actualQty }],
			finish: false,
		});
		await reload();
		ElMessage.success('本行拣货已提交');
		emits('handleQuery');
	};

	/** 整单提交：可一次录多行；勾选缺货短拣则直接结案 */
	const submitAll = async () => {
		const details = state.details.map((d: any) => ({ detailId: d.id, actualQty: d.actualQty ?? 0 }));
		if (details.some((d: any, i: number) => d.actualQty > (state.details[i].expectQty ?? 0))) return ElMessage.warning('实拣数量不能超过应拣数量');
		if (details.every((d: any) => d.actualQty <= 0) && !state.finish) return ElMessage.warning('请至少录入一行实拣数量');
		if (!checkPicker()) return;

		state.submitting = true;
		try {
			await wmsPickTaskApi.submitPick({
				id: state.task.id,
				pickerUserId: state.pickerUserId,
				pickerUserName: state.pickerUserName.trim(),
				details,
				finish: state.finish,
			});
			state.isShowDialog = false;
			ElMessage.success('拣货数据已提交');
			emits('handleQuery');
		} finally {
			state.submitting = false;
		}
	};

	defineExpose({ openDialog });
</script>
