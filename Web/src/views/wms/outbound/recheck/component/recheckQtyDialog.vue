<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="520px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> 录入复核数量 </span>
			</div>
		</template>

		<!-- 先把该行的应收/已拣数摆出来，手工核对时不用来回切 -->
		<el-descriptions :column="1" border size="small" class="mb20">
			<el-descriptions-item label="物料">{{ skuText }}</el-descriptions-item>
			<el-descriptions-item label="应收数量">{{ state.row.expectQty ?? '-' }}</el-descriptions-item>
			<el-descriptions-item label="已拣数量">{{ state.row.pickedQty ?? '-' }}</el-descriptions-item>
		</el-descriptions>

		<el-form :model="state" ref="formRef" label-width="auto">
			<el-form-item label="复核数量" prop="recheckQty" :rules="[{ required: true, message: '复核数量不能为空', trigger: 'blur' }]">
				<!-- 不限小数位：数量字段是 decimal(18,4)，称重/散料物料需按小数复核 -->
				<el-input-number
					v-model="state.recheckQty"
					:min="0.0001"
					:max="state.row.pickedQty || undefined"
					class="w100"
					placeholder="实际核对数量"
				/>
			</el-form-item>
			<div class="form-tip">复核数量不能超过已拣数量；现场缺货/破损请先在上游走异常或作废流程。</div>
		</el-form>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" :loading="state.submitting" @click="submit">确 定</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsRecheckQtyDialog">
	// ============================================================================
	// 复核包装 → 明细行「录入复核」弹框
	// 复核中（status=2）逐条明细手工核对实际数量，保存到出库订单明细的 recheck_qty。
	// 默认值：已录入过就带回原值，没录过默认等于已拣数（多数场景整行复核通过，只需确认）。
	// 数量口径：>0 且 ≤ 已拣数量，后端会再次校验并限定只有复核中可录。
	// ============================================================================
	import { computed, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsRecheckOrderApi } from '/@/api/wms';

	const emits = defineEmits(['saved']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		submitting: false,
		/** 复核单Id（后端校验明细归属用） */
		recheckOrderId: 0,
		/** 当前出库订单明细行 */
		row: {} as any,
		/** 复核数量 */
		recheckQty: 1,
	});

	// 物料展示：编码 + 名称，历史数据没有 sku 导航时退回 skuId
	const skuText = computed(() => {
		const sku = state.row?.sku;
		if (!sku) return state.row?.skuId ?? '-';
		return [sku.code, sku.name].filter(Boolean).join(' ') || '-';
	});

	// 打开弹窗：默认带回已录入的复核数，没录过则默认等于已拣数
	const openDialog = (recheckOrderId: number, row: any) => {
		state.recheckOrderId = recheckOrderId;
		state.row = { ...row };
		state.recheckQty = Number(row.recheckQty) > 0 ? Number(row.recheckQty) : Number(row.pickedQty ?? 0);
		state.isShowDialog = true;
		// 先赋值再清校验：避免上一次打开时的必填提示残留
		formRef.value?.clearValidate();
	};

	// 提交：保存后由父组件重拉详情刷新「已复核数量」
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			const qty = Number(state.recheckQty ?? 0);
			if (qty <= 0) return ElMessage.warning('复核数量必须大于 0');
			if (qty > Number(state.row.pickedQty ?? 0)) return ElMessage.warning(`复核数量不能大于已拣数量 ${state.row.pickedQty}`);

			state.submitting = true;
			try {
				await wmsRecheckOrderApi.saveRecheckQty({
					recheckOrderId: state.recheckOrderId,
					detailId: state.row.id,
					recheckQty: qty,
				});
				state.isShowDialog = false;
				ElMessage.success('复核数量已保存');
				emits('saved');
			} finally {
				state.submitting = false;
			}
		});
	};

	defineExpose({ openDialog });
</script>

<style lang="scss" scoped>
	.form-tip {
		padding-left: 8px;
		font-size: 12px;
		line-height: 1.6;
		color: var(--el-text-color-secondary);
	}
</style>
