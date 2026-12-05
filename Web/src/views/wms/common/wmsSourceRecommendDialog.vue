<template>
	<el-dialog :model-value="modelValue" @update:model-value="onVisible" :title="title" width="980px" append-to-body destroy-on-close draggable>
		<!--
			策略切换区：数据来自 wmsStrategyApi.options（该仓库启用的出库策略，默认整托优先）。
			切换后 emit('strategy-change', code)，由父组件带新编码重新调 recommendSources；
			确认下发时父组件把同一编码传给 issue / issueByOrder —— 预览与执行必须同策略。
		-->
		<div class="mb10" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
			<span style="color: #606266">出库策略：</span>
			<WmsStrategySelect :model-value="strategyCode" :warehouse-id="warehouseId" :strategy-type="1" style="width: 300px" @change="onStrategyChange" />
			<el-button icon="ele-Refresh" :loading="loading" @click="onReload">重新推荐</el-button>
			<!-- 手动选库位：订单直发（orderId）或波次下发（waveId）入口都可用；选完回本弹框查看，不直接提交 -->
			<el-button v-if="orderId > 0 || waveId > 0" icon="ele-Location" @click="openManual">手动选择库位</el-button>
			<template v-if="manualRows.length">
				<el-tag type="warning" size="small">已手动选择 {{ manualRows.length }} 个库位</el-tag>
				<el-button link type="primary" @click="clearManual">清空手动选择</el-button>
			</template>
			<span v-if="rows[0]?.strategyName" style="color: #909399; font-size: 12px">
				当前策略：{{ rows[0].strategyName }}（{{ rows[0].allocationRule }}）
			</span>
			<span v-else style="color: #909399; font-size: 12px">当前策略：仓库默认（整托优先）</span>
		</div>

		<!-- 提交前数量守恒提示：按规格「Σ出库数量」必须等于单据明细剩余需求 -->
		<el-alert
			v-if="manualRows.length && manualMismatch.length"
			type="warning"
			:closable="false"
			show-icon
			class="mb10"
			title="手动选择数量与订单明细配置数量不一致，无法提交"
			:description="mismatchText"
		/>

		<!-- 手动选择明细：只查看并比对数量，点底部「确认创建出库任务」才提交 -->
		<el-table v-if="manualRows.length" :data="manualRows" border size="small" max-height="420">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column prop="skuCode" label="规格号码" width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="skuName" label="物料名称" min-width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="spec" label="规格" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="locationCode" label="货源库位" width="110" align="center" />
			<el-table-column prop="containerCode" label="托盘容器" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="batchNo" label="批次" width="110" align="center" show-overflow-tooltip />
			<el-table-column prop="expectQty" label="明细配置数量" width="110" align="right" />
			<el-table-column prop="needQty" label="剩余需求" width="90" align="right" />
			<el-table-column prop="availableQty" label="可用数量" width="90" align="right" />
			<el-table-column prop="qty" label="出库数量" width="90" align="right" />
		</el-table>

		<!-- 策略推荐明细：与真正创建任务同一分配算法的只读预览 -->
		<el-table v-else :data="rows" border size="small" max-height="420" v-loading="loading">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column prop="orderNo" label="出库单号" width="160" align="center" show-overflow-tooltip />
			<el-table-column label="物料" min-width="140" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.skuName || scope.row.skuId }}</template>
			</el-table-column>
			<el-table-column prop="skuSpec" label="规格" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="needQty" label="需求数量" width="95" align="right" />
			<el-table-column prop="locationCode" label="货源库位" width="110" align="center" />
			<el-table-column prop="containerCode" label="托盘容器" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="batchNo" label="批次" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="allocQty" label="出库数量" width="95" align="right" />
		</el-table>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="onVisible(false)">取 消</el-button>
				<el-button type="primary" :disabled="!canConfirm" @click="onConfirm">{{ confirmText }}</el-button>
			</span>
		</template>
	</el-dialog>

	<!-- 手动选库位子弹窗：选择结果回本弹框展示，统一由本弹框底部按钮确认提交 -->
	<WmsManualSourceDialog ref="manualRef" @confirm="onManualConfirm" />
</template>

<script lang="ts" setup name="wmsSourceRecommendDialog">
	// ============================================================================
	// 出库货源推荐确认弹框（共用：波次列表「出库任务」/ 出库订单列表「出库任务」两个入口）
	// 两条路径，统一在本弹框底部「确认创建出库任务」提交：
	//   ① 策略推荐 —— 后端 recommendOutboundSources（默认整托优先：同规格尽量同一库位、最少出库任务）；
	//   ② 手动选库位 —— 订单（orderId）/ 波次（waveId）入口都可用，逐行填写数量，选完只回本弹框展示明细，
	//      提交时按规格校验「Σ出库数量 = 单据明细剩余需求」后才带 manualSources 下发（后端再强校验一次）。
	// 父组件 confirm 事件参数：manualSources 有值 = 按手动库位下发；无值 = 按所选策略下发。
	// ============================================================================
	import { computed, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsStrategySelect from './wmsStrategySelect.vue';
	import WmsManualSourceDialog from './wmsManualSourceDialog.vue';

	const props = withDefaults(
		defineProps<{
			/** 弹框显隐（v-model） */
			modelValue: boolean;
			/** 策略推荐行（WmsOutboundRecommendVo[]） */
			rows: any[];
			/** 仓库Id（策略按仓库隔离，用于拉下拉选项） */
			warehouseId?: number;
			/** 出库订单Id（订单直发入口传，>0 时开放「手动选择库位」） */
			orderId?: number;
			/** 波次Id（波次下发入口传，>0 时开放「手动选择库位」；与 orderId 二选一） */
			waveId?: number;
			/** 当前选中的策略编码（v-model:strategyCode，空 = 仓库默认） */
			strategyCode?: string;
			/** 推荐请求中（防止切换策略瞬间点确认） */
			loading?: boolean;
			title?: string;
			confirmText?: string;
		}>(),
		{ rows: () => [], warehouseId: 0, orderId: 0, waveId: 0, strategyCode: '', loading: false, title: '出库货源推荐（WMS通用策略表）', confirmText: '确认创建出库任务' }
	);

	const emit = defineEmits<{
		(e: 'update:modelValue', v: boolean): void;
		(e: 'update:strategyCode', v: string): void;
		(e: 'strategy-change', v: string): void;
		(e: 'reload'): void;
		(e: 'confirm', manualSources?: { contentId: number; qty: number }[]): void;
	}>();

	// ===== 手动选择明细（只查看 + 数量守恒校验，不直接提交） =====
	const manualRows = ref<any[]>([]);
	const clearManual = () => (manualRows.value = []);
	const canConfirm = computed(() => props.rows.length > 0 || manualRows.value.length > 0);

	/** 按规格比对「Σ出库数量」与单据明细剩余需求，存在差异就阻止提交 */
	const manualMismatch = computed(() => {
		const bySku = new Map<number, { label: string; qty: number; need: number }>();
		manualRows.value.forEach((r) => {
			const key = Number(r.skuId ?? 0);
			const item = bySku.get(key) ?? { label: r.skuCode || r.skuName || String(key), qty: 0, need: Number(r.needQty ?? 0) };
			item.qty += Number(r.qty ?? 0);
			bySku.set(key, item);
		});
		return Array.from(bySku.values()).filter((x) => x.qty !== x.need);
	});
	const mismatchText = computed(() => manualMismatch.value.map((x) => `${x.label}：已选 ${x.qty} / 剩余需求 ${x.need}`).join('；'));

	const onVisible = (v: boolean) => {
		if (!v) clearManual();
		emit('update:modelValue', v);
	};

	// 切换策略：先同步 v-model，再通知父组件重新推荐；同时清空手动选择回到策略推荐
	const onStrategyChange = (v: string) => {
		clearManual();
		emit('update:strategyCode', v);
		emit('strategy-change', v);
	};

	const onReload = () => {
		clearManual();
		emit('reload');
	};

	const onConfirm = () => {
		// 手动选择优先：先按规格校验数量与单据明细配置数量一致，再只回抛「装载明细Id + 数量」
		if (manualRows.value.length && manualMismatch.value.length) {
			ElMessage.warning(`手动选择数量与订单明细配置数量不一致：${mismatchText.value}`);
			return;
		}
		const sources = manualRows.value.length ? manualRows.value.map((r) => ({ contentId: r.contentId, qty: r.qty })) : undefined;
		clearManual();
		emit('update:modelValue', false);
		emit('confirm', sources);
	};

	const manualRef = ref();
	const openManual = () => manualRef.value?.open({ orderId: props.orderId || undefined, waveId: props.waveId || undefined });
	const onManualConfirm = (rows: any[]) => (manualRows.value = rows ?? []);
</script>
