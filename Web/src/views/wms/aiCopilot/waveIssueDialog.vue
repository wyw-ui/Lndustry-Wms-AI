<template>
	<!-- 与波次管理列表「出库任务」按钮完全相同的弹窗：策略推荐 / 手动库位 / 确认下发。 -->
	<WmsSourceRecommendDialog
		v-model="visible"
		v-model:strategyCode="strategyCode"
		:warehouse-id="warehouseId"
		:wave-id="waveId"
		:rows="recommendRows"
		:loading="loading"
		@strategy-change="onStrategyChange"
		@reload="reloadRecommend"
		@confirm="confirmIssue"
	/>
</template>

<script setup lang="ts" name="aiWaveIssueDialog">
import { ref } from 'vue';
import { ElMessage } from 'element-plus';
import WmsSourceRecommendDialog from '../common/wmsSourceRecommendDialog.vue';
import { wmsWaveApi } from '/@/api/wms';

const emits = defineEmits(['handle-query']);

const visible = ref(false);
const loading = ref(false);
const recommendRows = ref<any[]>([]);
const waveId = ref(0);
const warehouseId = ref(0);
const strategyCode = ref('');

const loadRecommend = async (code = '') => {
	loading.value = true;
	try {
		const res = await wmsWaveApi.recommendSources({ waveId: waveId.value, strategyCode: code || undefined });
		recommendRows.value = res.data?.result ?? [];
	} catch {
		// 与前端波次列表一致：推荐失败时弹窗仍保留，允许手动选择库位或取消。
		recommendRows.value = [];
	} finally {
		loading.value = false;
	}
};

const openDialog = async (row: any) => {
	waveId.value = Number(row?.id ?? row?.Id ?? 0);
	warehouseId.value = Number(row?.warehouseId ?? row?.warehouse_id ?? 0);
	strategyCode.value = '';
	recommendRows.value = [];
	visible.value = true;
	await loadRecommend();
	if (!recommendRows.value.length) ElMessage.warning('策略未推荐到可拣货源，可点击「手动选择库位」指定出库库位');
};

const onStrategyChange = async (code: string) => {
	strategyCode.value = code;
	await loadRecommend(code);
};

const reloadRecommend = () => loadRecommend(strategyCode.value);

const confirmIssue = async (manualSources?: { contentId: number; qty: number }[]) => {
	const useManual = !!manualSources?.length;
	await wmsWaveApi.issue(
		waveId.value,
		useManual ? undefined : strategyCode.value || undefined,
		useManual ? manualSources : undefined,
	);
	visible.value = false;
	emits('handle-query');
	ElMessage.success(useManual ? '出库任务已创建（手动指定库位），等待设备执行' : '出库任务已创建，等待设备执行');
};

defineExpose({ openDialog });
</script>
