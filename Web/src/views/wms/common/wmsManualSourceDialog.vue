<template>
	<!-- 手动选库位弹窗：按「订单/波次仓库 + 单据明细的物料规格」列出已上架且有货的库位/托盘及需求数量。
	     逐行填写出库数量，这里只做「选」，点确定后把明细带回外层推荐弹框查看，由外层校验数量并统一确认下发 -->
	<el-dialog v-model="visible" title="手动选择出库库位" draggable :close-on-click-modal="false" width="1180px" append-to-body>
		<div class="toolbar">
			<el-input v-model="keyword" placeholder="规格号码/名称/库位/托盘" clearable size="small" style="width: 240px" @keyup.enter="load" />
			<el-button type="primary" icon="ele-Search" size="small" @click="load">查询</el-button>
			<span class="tip">仅显示本单/本波次规格在该仓库中已上架、可出的库位货源</span>
			<span class="selected-tip">已选 {{ selected.length }} 项</span>
		</div>
		<!-- 按规格汇总「已填出库数量 / 明细剩余需求」，提交时外层按同一口径强校验数量守恒 -->
		<div v-if="demandSummary" class="demand-bar">按规格汇总（已选 / 剩余需求）：{{ demandSummary }}</div>

		<!-- 推荐为空多半是「账面有量但未上架」：这里给出可执行的提示，不再笼统说没有明细 -->
		<el-alert
			v-if="!loading && !rows.length"
			type="warning"
			:closable="false"
			title="当前仓库没有该订单规格已上架的可拣库位"
			description="库存台账有量不等于可出库：需先完成上架任务，把货落到具体库位/托盘后才能创建出库设备任务。"
			show-icon
			class="mb10"
		/>

		<el-table ref="tableRef" :data="rows" border size="small" height="420" row-key="contentId" v-loading="loading" @selection-change="onSelectionChange">
			<el-table-column type="selection" width="45" align="center" />
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column prop="skuCode" label="规格号码" width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="skuName" label="物料名称" min-width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="spec" label="规格" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="locationCode" label="货源库位" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="containerCode" label="托盘容器" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="batchNo" label="批次" width="110" align="center" show-overflow-tooltip />
			<el-table-column prop="expectQty" label="明细配置数量" width="110" align="right" />
			<el-table-column prop="needQty" label="剩余需求" width="90" align="right" />
			<el-table-column prop="availableQty" label="可用数量" width="90" align="right" />
			<el-table-column label="出库数量" width="130" align="center">
				<template #default="scope">
					<!-- 行内上限 = 该装载行可出量；规格需求由汇总条提示，后端下发时按 Id 回查并按规格强校验 -->
					<el-input-number v-model="scope.row.pickQty" :min="0" :max="scope.row.maxQty" :controls="false" size="small" style="width: 100%" />
				</template>
			</el-table-column>
		</el-table>

		<template #footer>
			<el-button @click="visible = false">取 消</el-button>
			<el-button type="primary" :disabled="!selected.length" @click="confirm">确定选择（返回外层确认）</el-button>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsManualSourceDialog">
	// ============================================================================
	// 出库「手动选择库位」弹窗：出库订单列表 / 波次列表「出库任务」入口共用的备选路径。
	// 数据来源：wmsWaveApi.manualSources({ orderId | waveId }) —— 后端按单据仓库 + 明细规格，
	//   从托盘装载明细筛出「在库位上、未清空、可用量 > 0」的行，并带回该规格的明细配置数量与剩余需求。
	// 【手动输入数量】逐行可填出库数量（勾选时按剩余需求与可用量的较小值预填），按规格汇总实时显示已选/需求。
	// 【只选不提交】confirm 把展示字段 + 提交字段（contentId / qty / skuId / needQty）回抛外层推荐弹框，
	//   外层按「Σqty = 明细剩余需求」强校验后才下发；SKU/库位/托盘/批次/仓库仍由后端按 Id 回查校验。
	// ============================================================================
	import { computed, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsWaveApi } from '/@/api/wms';

	const emit = defineEmits(['confirm']);
	const visible = ref(false);
	const loading = ref(false);
	const rows = ref<any[]>([]);
	const selected = ref<any[]>([]);
	const keyword = ref('');
	// 手动货源锚点：订单直发传 orderId，波次下发传 waveId（后端二选一，按同一批明细算需求）
	const anchor = ref<{ orderId?: number; waveId?: number }>({});
	const tableRef = ref();

	/** 按规格汇总已填数量与明细剩余需求，便于边选边核对「提交数量 = 明细配置数量」 */
	const demandSummary = computed(() => {
		const bySku = new Map<number, { label: string; qty: number; need: number }>();
		selected.value.forEach((r) => {
			const key = Number(r.skuId ?? 0);
			const item = bySku.get(key) ?? { label: r.skuCode || r.skuName || String(key), qty: 0, need: Number(r.needQty ?? 0) };
			item.qty += Number(r.pickQty ?? 0);
			bySku.set(key, item);
		});
		return Array.from(bySku.values())
			.map((x) => `${x.label} ${x.qty}/${x.need}`)
			.join('；');
	});

	/** 按订单/波次加载可选库位：仓库、规格范围与需求数量都由后端按单据明细决定 */
	const load = async () => {
		loading.value = true;
		try {
			const res = await wmsWaveApi.manualSources({ ...anchor.value, keyword: keyword.value || undefined });
			rows.value = (res.data?.result ?? []).map((r: any) => ({ ...r, maxQty: Number(r.availableQty ?? 0), pickQty: undefined }));
		} finally {
			loading.value = false;
		}
	};

	/** 打开：每次重新拉数并清空上一次的勾选 */
	const open = (target: { orderId?: number; waveId?: number }) => {
		anchor.value = target ?? {};
		keyword.value = '';
		selected.value = [];
		tableRef.value?.clearSelection();
		visible.value = true;
		load();
	};

	/** 勾选变化：新勾选行按「该规格剩余需求 - 已分配」与可用量的较小值预填，操作员可随时手动改写 */
	const onSelectionChange = (list: any[]) => {
		selected.value = list ?? [];
		const used = new Map<number, number>();
		selected.value.forEach((r) => {
			if (r.pickQty != null) used.set(Number(r.skuId), (used.get(Number(r.skuId)) ?? 0) + Number(r.pickQty));
		});
		selected.value.forEach((r) => {
			if (r.pickQty != null) return;
			const skuId = Number(r.skuId);
			const remain = Number(r.needQty ?? 0) - (used.get(skuId) ?? 0);
			const qty = Math.max(0, Math.min(r.maxQty, remain));
			r.pickQty = qty;
			used.set(skuId, (used.get(skuId) ?? 0) + qty);
		});
	};

	/** 确定选择：校验逐行上限与「按规格不能超需求」，把明细带回外层查看；守恒由外层提交时强校验 */
	const confirm = () => {
		const picked = selected.value.filter((r) => Number(r.pickQty ?? 0) > 0).map((r) => ({ ...r, qty: Number(r.pickQty) }));
		if (!picked.length) {
			ElMessage.warning('请为选中的库位填写出库数量');
			return;
		}
		const over = picked.find((r) => r.qty > r.maxQty);
		if (over) {
			ElMessage.warning(`库位 ${over.locationCode} 出库数量不能大于可用数量 ${over.availableQty}`);
			return;
		}
		const bySku = new Map<number, { label: string; qty: number; need: number }>();
		picked.forEach((r) => {
			const key = Number(r.skuId);
			const item = bySku.get(key) ?? { label: r.skuCode || String(key), qty: 0, need: Number(r.needQty ?? 0) };
			item.qty += r.qty;
			bySku.set(key, item);
		});
		const overNeed = Array.from(bySku.values()).find((x) => x.qty > x.need);
		if (overNeed) {
			ElMessage.warning(`规格 ${overNeed.label} 已选 ${overNeed.qty} 超过明细剩余需求 ${overNeed.need}`);
			return;
		}
		emit(
			'confirm',
			picked.map((r) => ({
				contentId: r.contentId,
				qty: r.qty,
				skuId: r.skuId,
				skuCode: r.skuCode,
				skuName: r.skuName,
				spec: r.spec,
				expectQty: r.expectQty,
				needQty: r.needQty,
				locationCode: r.locationCode,
				containerCode: r.containerCode,
				batchNo: r.batchNo,
				availableQty: r.availableQty,
			}))
		);
		visible.value = false;
	};

	defineExpose({ open });
</script>

<style lang="scss" scoped>
	.demand-bar {
		margin-bottom: 6px;
		padding: 4px 8px;
		font-size: 12px;
		color: var(--el-text-color-regular);
		background: var(--el-fill-color-light);
		border-radius: 3px;
	}

	.toolbar {
		display: flex;
		align-items: center;
		gap: 6px;
		margin-bottom: 6px;

		.tip,
		.selected-tip {
			font-size: 12px;
			color: var(--el-text-color-secondary);
		}

		.selected-tip {
			margin-left: auto;
		}
	}
</style>
