<template>
	<el-drawer v-model="state.isShowDrawer" :title="`复核核对：${state.order.orderNo ?? ''}`" size="86%" :close-on-click-modal="false">
		<!-- 核对内容：与列表「查看明细」弹框共用同一份展示组件（单头 + 关联出库订单 + 明细） -->
		<RecheckDetailContent :order="state.order" :details="state.outboundDetails" :loading="state.loading" editable @recheck="openQtyDialog" />

		<!-- 逐条明细录入复核数量 -->
		<RecheckQtyDialog ref="qtyDialogRef" @saved="reload" />

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDrawer = false">关 闭</el-button>
				<!-- 核对无误后确认正式出库：单据流转到「已出库」，出库链闭环 -->
				<el-button type="primary" @click="ship" v-auth="'wmsRecheckOrder:ship'">确认正式出库</el-button>
			</span>
		</template>
	</el-drawer>
</template>

<script lang="ts" setup name="wmsRecheckDetailDrawer">
	// ============================================================================
	// 复核明细核对抽屉
	// 「确认出库」的前置动作：调 getDetail(id) 拿到复核单及其出库订单明细（outboundOrder.details），
	// 展示应收/已拣/已复核数量供人工核对；核对无误后在抽屉里点「确认正式出库」调 ship(id)。
	// 展示部分复用 RecheckDetailContent，与列表「查看明细」弹框保持同一份字段口径。
	// 注意：拣货环节只记录实拣数据，库存由「出库设备任务」硬件完成时扣减，这里只做单据闭环，不再动库存。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage, ElMessageBox } from 'element-plus';
	import RecheckDetailContent from './recheckDetailContent.vue';
	import RecheckQtyDialog from './recheckQtyDialog.vue';
	import { confirmAction } from '../../../common/useWmsTable';
	import { wmsRecheckOrderApi } from '/@/api/wms';

	const emits = defineEmits(['handleQuery']);

	const state = reactive({
		isShowDrawer: false,
		loading: false,
		/** 复核单头（含出库订单与打包信息） */
		order: {} as any,
		/** 出库订单明细（getDetail 返回的 outboundOrder.details） */
		outboundDetails: [] as any[],
	});

	const qtyDialogRef = ref();

	// 打开抽屉：拉详情并取出库订单明细
	const openDrawer = async (row: any) => {
		state.isShowDrawer = true;
		state.order = { ...row };
		state.outboundDetails = [];
		await reload();
	};

	// 拉最新详情：抽屉打开与每次录入复核数量后都走这里，刷新「已复核数量」
	const reload = async () => {
		if (!state.order.id) return;
		state.loading = true;
		try {
			const res = await wmsRecheckOrderApi.getDetail(state.order.id);
			state.order = { ...state.order, ...(res.data?.result ?? {}) };
			state.outboundDetails = state.order?.outboundOrder?.details ?? [];
		} finally {
			state.loading = false;
		}
	};

	// 明细行「录入复核」：带上复核单Id，后端据此校验明细归属与单据状态
	const openQtyDialog = (row: any) => {
		qtyDialogRef.value?.openDialog(state.order.id, row);
	};

	// 确认正式出库：单据流转到「已出库」
	// 差异守卫：短拣缺口（应收>实拣）或复核差异（实拣>复核）时必须填写原因——
	// 后端会按差异类型分别处理（短拣回补账面、复核差异只留痕），原因写入复核单备注供追溯。
	const ship = async () => {
		const details = state.outboundDetails ?? [];
		const hasShort = details.some((d: any) => Number(d.expectQty ?? 0) - Number(d.pickedQty ?? 0) > 0);
		const hasDiff = details.some((d: any) => Number(d.recheckQty ?? 0) > 0 && Number(d.pickedQty ?? 0) - Number(d.recheckQty ?? 0) > 0);

		let reason = '';
		if (hasShort || hasDiff) {
			const tip = [hasShort ? '短拣缺口' : '', hasDiff ? '复核差异' : ''].filter(Boolean).join('、');
			try {
				const { value } = await ElMessageBox.prompt(`存在${tip}，请填写差异原因（将记录到复核单备注）`, '差异说明', {
					inputPattern: /\S+/,
					inputErrorMessage: '请填写差异原因',
					confirmButtonText: '确认出库',
					cancelButtonText: '取消',
				});
				reason = value;
			} catch {
				return; // 用户取消
			}
		}

		if (!(await confirmAction(`确定对复核单【${state.order.orderNo}】确认正式出库？`))) return;
		await wmsRecheckOrderApi.ship(state.order.id, reason);

		state.isShowDrawer = false;
		ElMessage.success('已确认出库');
		emits('handleQuery');
	};

	defineExpose({ openDrawer });
</script>
