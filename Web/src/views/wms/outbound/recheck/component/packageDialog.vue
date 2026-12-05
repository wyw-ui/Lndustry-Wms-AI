<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="520px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Box /> </el-icon>
				<span> 录入打包信息 </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-form-item label="复核单号">
				<span style="line-height: 32px">{{ state.ruleForm.orderNo ?? '-' }}</span>
			</el-form-item>
			<el-form-item label="包裹数量" prop="packageCount" :rules="[{ required: true, message: '包裹数量不能为空', trigger: 'blur' }]">
				<el-input-number v-model="state.ruleForm.packageCount" :min="1" :precision="0" class="w100" placeholder="包裹数量" />
			</el-form-item>
			<el-form-item label="总重量(kg)">
				<div class="w100">
					<!-- 不固定小数位：现场称重可能是任意精度，强制 3 位会截断录入值 -->
					<el-input-number v-model="state.ruleForm.totalWeight" :min="0" class="w100" placeholder="总重量" />
					<!-- 自动带出后仍可手工修正（现场称重与理论重量可能有差异） -->
					<div class="form-tip">按出库明细自动估算：Σ 数量 × 物料单件重量（复核数量优先，未复核取已拣数量），可手工修正</div>
				</div>
			</el-form-item>
			<el-form-item label="物流方式">
				<el-input v-model="state.ruleForm.expressType" placeholder="如：顺丰速运" clearable />
			</el-form-item>
			<el-form-item label="物流单号">
				<el-input v-model="state.ruleForm.expressNo" placeholder="物流单号" clearable />
			</el-form-item>
		</el-form>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="submit">确 定</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsRecheckPackageDialog">
	// ============================================================================
	// 录入打包信息弹窗
	// 复核中录入包裹数量/总重量/物流信息，提交调 savePackage；
	// 打包信息是「确认正式出库」时生成出库记录与物流追踪的依据。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsRecheckOrderApi } from '/@/api/wms';

	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
	});

	// 打开弹窗（列表页传入整行数据，回显已有打包信息）
	const openDialog = async (row: any) => {
		// 先重置校验再赋值，避免 resetFields 把刚写入的值按首次打开时的初始值回滚
		formRef.value?.resetFields();
		state.ruleForm = JSON.parse(JSON.stringify(row));
		state.isShowDialog = true;
		// 未手工填过总重量时，按出库明细自动估算并回填
		await fillTotalWeight();
	};

	/** 按出库明细估算总重量：复核数量优先，未复核（0）时取已拣数量；单件重量来自物料档案 */
	const calcTotalWeight = (details: any[]) =>
		(details ?? []).reduce((sum: number, d: any) => {
			const qty = Number(d.recheckQty) > 0 ? Number(d.recheckQty) : Number(d.pickedQty ?? 0);
			return sum + qty * Number(d.sku?.weight ?? 0);
		}, 0);

	/** 自动回填总重量：已有值（现场称重/上次保存）不覆盖，只在为空或 0 时估算 */
	const fillTotalWeight = async () => {
		if (Number(state.ruleForm.totalWeight) > 0) return;
		try {
			const res = await wmsRecheckOrderApi.getDetail(state.ruleForm.id);
			const details = res.data?.result?.outboundOrder?.details ?? [];
			const total = calcTotalWeight(details);
			// 保留 3 位小数，与物料单件重量精度一致
			if (total > 0) state.ruleForm.totalWeight = Math.round(total * 1000) / 1000;
		} catch {
			// 详情拉取失败不阻断打包，但要给出提示，避免用户误以为自动估算已生效
			ElMessage.warning('自动估算总重量失败，请手工填写');
		}
	};

	// 提交：后端回写打包信息，单据仍在「复核中」
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			await wmsRecheckOrderApi.savePackage({
				id: state.ruleForm.id,
				packageCount: state.ruleForm.packageCount,
				totalWeight: state.ruleForm.totalWeight,
				expressType: state.ruleForm.expressType,
				expressNo: state.ruleForm.expressNo,
			});

			state.isShowDialog = false;
			ElMessage.success('打包信息已保存');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>

<style lang="scss" scoped>
	.form-tip {
		margin-top: 4px;
		font-size: 12px;
		line-height: 1.6;
		color: var(--el-text-color-secondary);
	}
</style>
