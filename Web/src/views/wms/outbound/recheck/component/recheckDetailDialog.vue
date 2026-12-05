<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1150px" top="6vh">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> 复核明细：{{ state.order.orderNo ?? '' }} </span>
			</div>
		</template>

		<!-- 复核中（status=2）允许逐行录入复核数量；其他状态只读 -->
		<RecheckDetailContent :order="state.order" :details="state.details" :loading="state.loading" :editable="canEdit" @recheck="openQtyDialog" />

		<!-- 逐条明细录入复核数量 -->
		<RecheckQtyDialog ref="qtyDialogRef" @saved="reload" />

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsRecheckDetailDialog">
	// ============================================================================
	// 复核包装「查看明细」弹框
	// 列表行先兜底渲染单头，再调 getDetail 补关联出库订单概要与明细（含 sku 导航）。
	// 展示部分复用 RecheckDetailContent，与「确认出库」核对抽屉保持同一份字段口径。
	// 仅「复核中」允许逐行「录入复核」改已复核数量；待复核/已出库只读（与后端状态约束一致）。
	// ============================================================================
	import { computed, reactive, ref } from 'vue';
	import RecheckDetailContent from './recheckDetailContent.vue';
	import RecheckQtyDialog from './recheckQtyDialog.vue';
	import { wmsRecheckOrderApi } from '/@/api/wms';

	const state = reactive({
		isShowDialog: false,
		loading: false,
		/** 复核单头（含 outboundOrder 导航） */
		order: {} as any,
		/** 出库订单明细 */
		details: [] as any[],
	});

	const qtyDialogRef = ref();

	/** 复核中（2）才允许录入复核数量 */
	const canEdit = computed(() => Number(state.order.status) === 2);

	const openDialog = (row: any) => {
		// 列表行先上屏，避免详情请求期间弹框空白
		state.order = { ...row };
		state.details = [];
		state.isShowDialog = true;
		reload();
	};

	// 拉最新详情：打开弹框与每次录入复核数量后都走这里，刷新「已复核数量」
	const reload = async () => {
		if (!state.order.id) return;
		state.loading = true;
		try {
			const res = await wmsRecheckOrderApi.getDetail(state.order.id);
			const detail = res.data?.result ?? {};
			// getDetail 只回填 outboundOrder，未回填单头 warehouse 导航，保留列表行的仓库名
			state.order = { ...state.order, ...detail, warehouse: detail.warehouse ?? state.order.warehouse };
			state.details = state.order?.outboundOrder?.details ?? [];
		} finally {
			state.loading = false;
		}
	};

	// 明细行「录入复核」：带上复核单Id，后端据此校验明细归属与单据状态
	const openQtyDialog = (row: any) => {
		qtyDialogRef.value?.openDialog(state.order.id, row);
	};

	defineExpose({ openDialog });
</script>
