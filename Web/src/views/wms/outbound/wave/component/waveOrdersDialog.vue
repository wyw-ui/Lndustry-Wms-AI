<template>
	<el-dialog v-model="visible" draggable align-center destroy-on-close :close-on-click-modal="false" width="900px" class="wave-orders-dialog">
		<template #header>
			<div class="wave-orders-dialog__header-title">
				<!-- 图标必须用 el-icon 包裹：裸 <ele-List/> 是没有宽高的裸 svg，会被拉成整块大面积色块遮挡弹窗 -->
				<el-icon class="wave-orders-dialog__title-icon" :size="18"><ele-List /></el-icon>
				<span>波次关联订单 {{ state.wave.orderNo ? `【${state.wave.orderNo}】` : '' }}</span>
			</div>
		</template>

		<div class="wave-orders-dialog__content">
			<!-- 波次单头摘要 -->
			<el-descriptions :column="4" border size="small" style="margin-bottom: 15px">
				<el-descriptions-item label="波次号">{{ state.wave.orderNo || '-' }}</el-descriptions-item>
				<el-descriptions-item label="波次名称">{{ state.wave.name || '-' }}</el-descriptions-item>
				<el-descriptions-item label="状态">
					<g-sys-dict v-model="state.wave.status" code="WmsWaveStatusEnum" />
				</el-descriptions-item>
				<el-descriptions-item label="订单数">{{ state.orders?.length || 0 }}</el-descriptions-item>
			</el-descriptions>

			<!-- 订单列表 -->
			<el-table :data="state.orders" border size="small" v-loading="state.loading" style="width: 100%">
				<el-table-column type="index" label="序号" width="55" align="center" />
				<el-table-column prop="orderNo" label="出库单号" width="160" align="center" show-overflow-tooltip />
				<el-table-column prop="merchantName" label="收货方" min-width="120" align="center" show-overflow-tooltip />
				<el-table-column label="出库类型" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.type" code="WmsOutboundTypeEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsOutboundOrderStatusEnum" /></template>
				</el-table-column>
				<el-table-column label="需求数量" width="90" align="center">
					<template #default="scope">{{ totalQty(scope.row, 'expectQty') }}</template>
				</el-table-column>
				<el-table-column label="已拣数量" width="90" align="center">
					<template #default="scope">{{ totalQty(scope.row, 'pickedQty') }}</template>
				</el-table-column>
				<el-table-column prop="planTime" label="计划出库时间" width="160" align="center" show-overflow-tooltip />

				<template #empty>
					<div style="padding: 20px 0; color: #909399; font-size: 13px">暂无数据</div>
				</template>
			</el-table>
		</div>

		<template #footer>
			<el-button @click="visible = false">关 闭</el-button>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsWaveOrdersDialog">
import { reactive, ref } from 'vue';
import { wmsWaveApi } from '/@/api/wms';

const visible = ref(false);
const state = reactive({
	loading: false,
	wave: {} as any,
	orders: [] as any[],
});

const totalQty = (order: any, field: string) => {
	if (!order.details || !Array.isArray(order.details)) return 0;
	return order.details.reduce((sum: number, d: any) => sum + (Number(d[field]) || 0), 0);
};

const openDialog = async (row: any) => {
	visible.value = true;
	state.wave = { ...row };
	state.orders = [];
	state.loading = true;
	try {
		const res = await wmsWaveApi.getDetail(row.id);
		state.wave = res.data?.result ?? { ...row };
		state.orders = state.wave.orders ?? [];
	} finally {
		state.loading = false;
	}
};

defineExpose({ openDialog });
</script>

<!--
	关键修复：el-dialog 默认 teleport 到 <body>，
	scoped 样式无法命中 teleport 出去的 DOM 节点。
	改为非 scoped 样式块，用 .wave-orders-dialog 做命名空间避免全局污染。
-->
<style lang="scss">
/* ===== 弹窗整体样式 ===== */
.wave-orders-dialog {
	background-color: var(--el-bg-color-overlay, #fff);

	.el-dialog__header {
		padding: 15px 20px;
		margin-right: 0;
		border-bottom: 1px solid var(--el-border-color-lighter);
	}

	.el-dialog__body {
		padding: 15px 20px;
		max-height: 60vh;
		overflow-y: auto;
		overflow-x: hidden;
	}

	.el-dialog__footer {
		padding: 10px 20px 15px;
		border-top: 1px solid var(--el-border-color-lighter);
	}
}

/* ===== 标题 ===== */
.wave-orders-dialog__header-title {
	display: flex;
	align-items: center;
	font-size: 16px;
	font-weight: 600;
	color: var(--el-text-color-primary);
}

.wave-orders-dialog__title-icon {
	flex: none;
	margin-right: 8px;
	font-size: 18px;
	line-height: 1;
	color: var(--el-color-primary);

	/* 双保险：即便图标被单独使用也不允许撑出容器 */
	svg {
		width: 1em;
		height: 1em;
	}
}

/* ===== 内容区 ===== */
.wave-orders-dialog__content {
	width: 100%;
}

/* ===== 表格修正 ===== */
.wave-orders-dialog .el-table {
	background-color: transparent;

	.el-table__empty-block {
		background-color: transparent !important;
		min-height: 60px !important;
		height: auto !important;
	}

	.el-table__inner-wrapper::before {
		display: none;
	}
}
</style>
