<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="900px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Box /> </el-icon>
				<span> {{ props.title }} {{ state.order.orderNo ? `【${state.order.orderNo}】` : '' }} </span>
			</div>
		</template>

		<!-- 单头摘要：收货员核对单据信息，避免录错单 -->
		<el-descriptions :column="4" border size="small" class="mb20">
			<el-descriptions-item label="入库单号">{{ state.order.orderNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="入库类型">
				<g-sys-dict v-model="state.order.type" code="WmsInboundTypeEnum" />
			</el-descriptions-item>
			<el-descriptions-item label="来源方">{{ state.order.merchantName || '-' }}</el-descriptions-item>
			<el-descriptions-item label="是否需质检">{{ state.order.needQc ? '是' : '否' }}</el-descriptions-item>
		</el-descriptions>

		<!-- 收货只录实收/批次/序列号：不校验库位，按是否需质检分流 -->
		<el-alert
			class="mb10"
			type="info"
			:closable="false"
			show-icon
			:title="
				state.order.needQc
					? '提交收货后生成质检单，请到「质检管理」录入质检结果；合格数量会自动生成上架任务'
					: '提交收货后直接生成上架任务；上架库位与数量分配请到「上架任务 → 上架策略」按策略推荐'
			"
		/>
		<div class="sn-tip mb10">批次：启用批次管理的物料必填或自动生成；未启用批次可留空。SN 物料可点「序列号」逐件登记或自动生成，未录入时提交将按编码规则自动生成。</div>

		<el-table :data="state.lines" border size="small" v-loading="state.loading">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column label="物料" min-width="180" align="center" show-overflow-tooltip>
				<template #default="scope">
					<span>{{ scope.row.sku?.code ? `${scope.row.sku.code} ` : '' }}{{ scope.row.sku?.name ?? '-' }}</span>
				</template>
			</el-table-column>
			<el-table-column label="规格" width="110" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.spec || '-' }}</template>
			</el-table-column>
			<el-table-column prop="expectQty" label="应收数量" width="100" align="center" />
			<el-table-column label="实收数量" width="150" align="center">
				<template #default="scope">
					<el-input-number v-model="scope.row.recvQty" :min="0" class="w100" size="small" />
				</template>
			</el-table-column>
			<el-table-column label="批次号" width="150" align="center">
				<template #default="scope">
					<el-input v-model="scope.row.batchNo" placeholder="非批次物料可留空" clearable size="small" />
				</template>
			</el-table-column>
			<!-- SN 物料：逐件登记序列号（点开小弹框录入/粘贴/自动生成）；未录入时提交由后端按编码规则取号 -->
			<el-table-column label="序列号" width="120" align="center">
				<template #default="scope">
					<el-button
						v-if="scope.row.sku?.isSnManage"
						link
						size="small"
						:type="snCount(scope.row) === 0 ? 'info' : snCount(scope.row) === Number(scope.row.recvQty) ? 'success' : 'warning'"
						@click="openSn(scope.row)"
					>
						{{ snCount(scope.row) }}/{{ Number(scope.row.recvQty) || 0 }}
					</el-button>
					<span v-else>-</span>
				</template>
			</el-table-column>
		</el-table>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="submit">提交收货</el-button>
			</span>
		</template>
	</el-dialog>

	<!-- SN 录入弹框：只服务 SN 物料，一行一个序列号 -->
	<ReceiveSnDialog ref="snDialogRef" @confirm="onSnConfirm" />
</template>

<script lang="ts" setup name="wmsReceiveDialog">
	// ============================================================================
	// 提交收货弹窗（入库单 → 提交收货）
	// 只录「实收数量 / 批次号 / 序列号」；提交不校验库位，按 NeedQc 生成质检单或上架任务。
	// 批次：按物料 is_batch_manage 解析，非批次物料留空即不建批次档案；
	// 序列号：SN 物料必须逐件登记，数量 = 本次实收数量，重复/已登记由后端兜底拦截。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsInboundOrderApi } from '/@/api/wms';
	import ReceiveSnDialog from './receiveSnDialog.vue';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const snDialogRef = ref();

	const state = reactive({
		isShowDialog: false,
		loading: false,
		order: {} as any,
		// 可编辑的收货行（由详情明细映射，只保留提交收货需要的字段）
		lines: [] as any[],
	});

	/** 已录入的序列号数量（SN 物料按实收件数逐件登记） */
	const snCount = (line: any) => (Array.isArray(line.snCodes) ? line.snCodes.length : 0);

	// 打开弹窗：加载详情，默认实收 = 应收（短少时手工改小）
	const openDialog = async (row: any) => {
		state.order = { ...row };
		state.lines = [];
		state.isShowDialog = true;
		state.loading = true;
		try {
			const res = await wmsInboundOrderApi.getDetail(row.id);
			const detail = res.data?.result ?? {};
			state.order = detail;
			state.lines = (detail.details ?? []).map((d: any) => ({
				detailId: d.id,
				sku: d.sku,
				expectQty: d.expectQty,
				recvQty: d.recvQty > 0 ? d.recvQty : d.expectQty,
				batchNo: d.batchNo ?? '',
				snCodes: [] as string[],
			}));
		} finally {
			state.loading = false;
		}
	};

	/** 打开 SN 录入弹框（只对 isSnManage 物料显示入口）；带仓库Id，自动取号按「仓库 + 物料」查重 */
	const openSn = (line: any) => snDialogRef.value?.openDialog(line, state.order.warehouseId);

	/** SN 弹框确认后回写当前行 */
	const onSnConfirm = ({ detailId, codes }: { detailId: number; codes: string[] }) => {
		const line = state.lines.find((l) => l.detailId === detailId);
		if (line) line.snCodes = codes;
	};

	// 提交收货：回传 明细Id / 实收数量 / 批次号 / 序列号
	const submit = async () => {
		if (!state.lines.length) return ElMessage.warning('该入库单没有可收货的明细');
		if (state.lines.every((l) => !l.recvQty || l.recvQty <= 0)) return ElMessage.warning('至少一行的实收数量要大于 0');

		// SN 物料：未录入（0）由后端按编码规则自动生成；已录入则必须等于实收数量，防止录错行/少录
		const snInvalid = state.lines.find(
			(l) => l.recvQty > 0 && l.sku?.isSnManage && snCount(l) > 0 && snCount(l) !== Number(l.recvQty)
		);
		if (snInvalid)
			return ElMessage.warning(`物料【${snInvalid.sku?.name ?? snInvalid.detailId}】的序列号数量必须等于实收数量`);

		// 未录入的 SN 物料在提交后由后端自动取号，这里记一下用于结果提示
		const autoSn = state.lines.some((l) => l.recvQty > 0 && l.sku?.isSnManage && snCount(l) === 0);

		await wmsInboundOrderApi.receive({
			id: state.order.id,
			details: state.lines.map((l) => ({
				detailId: l.detailId,
				recvQty: l.recvQty ?? 0,
				batchNo: l.batchNo,
				snCodes: l.sku?.isSnManage ? l.snCodes : [],
			})),
		});

		state.isShowDialog = false;
		ElMessage.success(state.order.needQc ? '收货提交成功，已生成质检单' : '收货提交成功，已生成上架任务');
		if (autoSn) ElMessage.info('SN 物料未录入序列号的部分已按编码规则自动生成并登记台账');
		emits('handleQuery');
	};

	defineExpose({ openDialog });
</script>

<style scoped lang="scss">
	.sn-tip {
		font-size: 12px;
		color: var(--el-text-color-secondary);
	}
</style>
