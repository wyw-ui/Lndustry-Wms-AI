<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="560px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Postcard /> </el-icon>
				<span>录入序列号{{ state.skuName ? `【${state.skuName}】` : '' }}</span>
			</div>
		</template>

		<el-alert
			class="mb10"
			type="info"
			:closable="false"
			show-icon
			:title="`本次实收 ${state.recvQty} 件，需登记 ${state.recvQty} 个序列号；不填则提交收货时按编码规则自动生成`"
		/>

		<div class="sn-bar mb10">
			<el-button type="primary" plain size="small" :loading="state.generating" :disabled="remainCount <= 0" @click="generate">
				自动生成剩余 {{ remainCount }} 个
			</el-button>
			<span class="sn-tip">每行一个，可整段粘贴；已录入的不会被覆盖</span>
		</div>

		<el-input
			v-model="state.text"
			type="textarea"
			:rows="10"
			placeholder="每行一个序列号，例如：&#10;SN20261117000001&#10;SN20261117000002&#10;留空则提交收货时自动生成"
			resize="vertical"
		/>
		<div class="sn-tip">
			已识别 <b>{{ codes.length }}</b> 个，重复 <b :class="{ 'is-error': duplicateCount > 0 }">{{ duplicateCount }}</b> 个
		</div>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="confirm">确 定</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsReceiveSnDialog">
	// ============================================================================
	// 收货序列号录入（入库单 → 提交收货 → 明细行「序列号」）
	// 只为 SN 物料使用：一行一个序列号，数量必须等于本次实收数量；
	// 支持「自动生成」按编码规则 SN_NO 取号补齐剩余数量（已录入的保留，不覆盖）；
	// 一行都不填也可以直接提交收货，后端会按同一规则自动生成并登记台账。
	// ============================================================================
	import { computed, reactive } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsInventorySnApi } from '/@/api/wms';

	const emits = defineEmits(['confirm']);

	const state = reactive({
		isShowDialog: false,
		detailId: 0,
		warehouseId: 0,
		skuId: 0,
		skuName: '',
		recvQty: 0,
		text: '',
		generating: false,
	});

	/** 支持换行 / 中英文逗号 / 分号分隔，兼容扫码枪连续录入 */
	const codes = computed(() =>
		state.text
			.split(/[\r\n,，;；]+/)
			.map((s) => s.trim())
			.filter(Boolean)
	);
	const duplicateCount = computed(() => codes.value.length - new Set(codes.value).size);

	/** 还差多少个：自动生成只补差额，避免把已录入的（可能是实物标签）冲掉 */
	const remainCount = computed(() => Math.max(Number(state.recvQty || 0) - codes.value.length, 0));

	/** 打开弹窗：带入该行当前实收数量与已录入的 SN；仓库/物料用于自动取号查重 */
	const openDialog = (line: any, warehouseId: number) => {
		state.detailId = line.detailId;
		state.warehouseId = warehouseId;
		state.skuId = line.sku?.id ?? 0;
		state.skuName = line.sku?.name ?? '';
		state.recvQty = Number(line.recvQty ?? 0);
		state.text = (line.snCodes ?? []).join('\n');
		state.isShowDialog = true;
	};

	/** 自动生成剩余序列号（按编码规则 SN_NO 连续取号，后端会避开已登记的号） */
	const generate = async () => {
		if (remainCount.value <= 0) return ElMessage.warning('已满足本次实收数量，无需再生成');
		if (!state.warehouseId || !state.skuId) return ElMessage.warning('缺少仓库或物料信息，请关闭弹框后重试');

		state.generating = true;
		try {
			const res = await wmsInventorySnApi.generateCodes({
				warehouseId: state.warehouseId,
				skuId: state.skuId,
				count: remainCount.value,
			});
			const list: string[] = res.data?.result ?? [];
			state.text = [...codes.value, ...list].join('\n');
		} finally {
			state.generating = false;
		}
	};

	const confirm = () => {
		if (duplicateCount.value > 0) return ElMessage.warning('序列号存在重复，请检查后再保存');
		// 允许为空：留空表示交给后端自动生成；填了就必须与实收数量一致
		if (codes.value.length > 0 && codes.value.length !== state.recvQty)
			return ElMessage.warning(`序列号数量（${codes.value.length}）必须等于实收数量（${state.recvQty}）`);
		emits('confirm', { detailId: state.detailId, codes: codes.value });
		state.isShowDialog = false;
	};

	defineExpose({ openDialog });
</script>

<style scoped lang="scss">
	.sn-bar {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.sn-tip {
		margin-top: 6px;
		font-size: 12px;
		color: var(--el-text-color-secondary);
		.is-error {
			color: var(--el-color-danger);
		}
	}
</style>
