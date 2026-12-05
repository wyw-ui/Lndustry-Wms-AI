<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1000px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Check /> </el-icon>
				<span> {{ props.title }} {{ state.order.orderNo ? `【${state.order.orderNo}】` : '' }} </span>
			</div>
		</template>

		<el-alert
			class="mb20"
			type="warning"
			:closable="false"
			show-icon
			title="校验规则：每行「合格数量 + 不合格数量」必须等于送检数量；提交后合格数自动生成上架任务，不合格数按处理方式冻结在暂存位"
		/>

		<!-- 逐行录入质检结果 -->
		<el-table :data="state.lines" border size="small" v-loading="state.loading">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column label="物料" min-width="160" align="center" show-overflow-tooltip>
				<template #default="scope">
					<span>{{ scope.row.sku?.code ? `${scope.row.sku.code} ` : '' }}{{ scope.row.sku?.name ?? '-' }}</span>
				</template>
			</el-table-column>
			<el-table-column prop="batchNo" label="批次号" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="sendQty" label="送检数量" width="100" align="center" />
			<el-table-column label="合格数量" width="150" align="center">
				<template #default="scope">
					<el-input-number v-model="scope.row.passQty" :min="0" :max="scope.row.sendQty" class="w100" size="small" />
				</template>
			</el-table-column>
			<el-table-column label="不合格数量" width="150" align="center">
				<template #default="scope">
					<!-- 不合格数量 = 送检数量 - 合格数量，由合格数量自动带出，不允许单独修改 -->
					<span>{{ scope.row.failQty ?? 0 }}</span>
				</template>
			</el-table-column>
			<el-table-column label="备注" min-width="130" align="center">
				<template #default="scope">
					<el-input v-model="scope.row.remark" placeholder="质检备注" clearable size="small" />
				</template>
			</el-table-column>
		</el-table>

		<el-form :model="state" label-width="auto" style="margin-top: 15px">
			<el-form-item label="不合格处理方式">
				<!-- 有不合格数量时必选的处置动作（全部合格可不选），后端据此写冻结备注 -->
				<g-sys-dict
					v-model="state.defectHandle"
					code="WmsDefectHandleEnum"
					render-as="select"
					placeholder="全部合格可不选"
					style="width: 260px"
				/>
			</el-form-item>
		</el-form>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="fillAllPass">全部合格</el-button>
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="submit">提 交</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsQcSubmitDialog">
	// ============================================================================
	// 提交质检弹窗（原型：质检管理 → 提交质检）
	// 交互：打开时加载质检单详情，逐行录入 合格数量 / 不合格数量 / 备注，
	//       前端先校验「合格 + 不合格 = 送检」，与后端状态机的校验保持一致。
	// 流转：提交后合格数生成上架任务、不合格数冻结在暂存位，单据汇总为 已合格 / 已不合格。
	// ============================================================================
	import { reactive, ref, watch } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsQcOrderApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const state = reactive({
		isShowDialog: false,
		loading: false,
		order: {} as any,
		// 可编辑的质检行
		lines: [] as any[],
		// 不合格处理方式（WmsDefectHandleEnum，可空 = 全部合格）
		defectHandle: undefined as number | string | undefined,
	});

	// 打开弹窗：加载详情并把明细转换成可编辑的质检行（默认全部合格）
	const openDialog = async (row: any) => {
		state.order = { ...row };
		state.lines = [];
		state.defectHandle = undefined;
		state.isShowDialog = true;
		state.loading = true;
		try {
			const res = await wmsQcOrderApi.getDetail(row.id);
			const detail = res.data?.result ?? {};
			state.order = detail;
			state.defectHandle = detail.defectHandle ?? undefined;
			state.lines = (detail.details ?? []).map((d: any) => {
				// 默认按「全部合格」带出，有不合格时手工改小合格数
				const passQty = d.passQty > 0 ? d.passQty : d.sendQty;
				return {
					detailId: d.id,
					skuId: d.skuId,
					sku: d.sku,
					batchNo: d.batchNo ?? '',
					sendQty: d.sendQty,
					passQty,
					// 不合格数 = 送检数 - 合格数，由合格数自动带出
					failQty: Math.max(0, Number(d.sendQty ?? 0) - Number(passQty ?? 0)),
					remark: d.remark ?? '',
				};
			});
		} finally {
			state.loading = false;
		}
	};

	// 合格数量变化 → 不合格数量 = 送检数量 - 合格数量（不合格数只读，不单独录入）
	const syncFailQty = (line: any) => {
		line.failQty = Math.max(0, Number(line.sendQty ?? 0) - Number(line.passQty ?? 0));
	};

	// 监听每行合格数量（含打开弹窗回显、全部合格、手工输入）自动重算不合格数量
	watch(
		() => state.lines.map((l) => l.passQty),
		() => state.lines.forEach(syncFailQty)
	);

	// 一键全部合格（免检货/抽检全过的常见场景）
	const fillAllPass = () => {
		state.lines.forEach((l) => {
			l.passQty = l.sendQty;
			l.failQty = 0;
		});
	};

	// 逐行校验：合格 + 不合格 必须等于送检
	const validateLines = (): boolean => {
		for (const l of state.lines) {
			const pass = Number(l.passQty ?? 0);
			const fail = Number(l.failQty ?? 0);
			if (pass < 0 || fail < 0) {
				ElMessage.warning('合格数与不合格数不能为负');
				return false;
			}
			if (pass + fail !== Number(l.sendQty)) {
				ElMessage.warning(`【${l.sku?.name ?? l.skuId}】合格数 + 不合格数(${pass + fail})必须等于送检数(${l.sendQty})`);
				return false;
			}
		}
		return true;
	};

	// 提交质检结果
	const submit = async () => {
		if (!state.lines.length) return ElMessage.warning('该质检单没有可提交的明细');
		if (!validateLines()) return;

		// 有不合格数量却没选处理方式时提醒（不阻断，后端按「待定」记录）
		const hasFail = state.lines.some((l) => Number(l.failQty ?? 0) > 0);
		if (hasFail && !state.defectHandle) ElMessage.warning('存在不合格数量，建议选择不合格处理方式');

		await wmsQcOrderApi.submit({
			id: state.order.id,
			details: state.lines.map((l) => ({
				detailId: l.detailId,
				passQty: l.passQty ?? 0,
				failQty: l.failQty ?? 0,
				remark: l.remark,
			})),
			// 下拉清空时是空字符串，转成 undefined 避免后端枚举反序列化失败
			defectHandle: state.defectHandle === '' || state.defectHandle == null ? undefined : state.defectHandle,
		});

		state.isShowDialog = false;
		ElMessage.success('质检结果已提交');
		emits('handleQuery');
	};

	defineExpose({ openDialog });
</script>
