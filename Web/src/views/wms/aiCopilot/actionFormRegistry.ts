import type { Component } from 'vue';

type Loader = () => Promise<{ default: Component }>;

export type ActionFormSpec = {
	title: string;
	/** dialog = 弹出原生作业弹窗；confirm = 前端就是确认框 + 接口，无表单 */
	mode: 'dialog' | 'confirm';
	loader?: Loader;
	/** confirm 模式下调用的真实前端 API */
	api?: string;
	confirmText?: (row: any) => string;
};

// AI 作业动作 → 前端原生作业弹窗。dialog 组件均 defineExpose({ openDialog })，按 row.id 回查详情。
// 映射严格对标前端：开始质检 / 开始盘点在前端就是确认框 + 接口，没有独立表单，不做伪表单。
const registry: Record<string, ActionFormSpec> = {
	inbound_receive: {
		title: '入库收货',
		mode: 'dialog',
		loader: () => import('/@/views/wms/inbound/order/component/receiveDialog.vue'),
	},
	qc_start: {
		title: '开始质检',
		mode: 'confirm',
		api: 'wmsQcOrder.start',
		confirmText: (row) => `确定开始质检【${row?.orderNo || row?.order_no || row?.id || ''}】?`,
	},
	qc_submit: {
		title: '提交质检',
		mode: 'dialog',
		loader: () => import('/@/views/wms/inbound/qc/component/qcSubmitDialog.vue'),
	},
	putaway_issue: {
		title: '上架',
		mode: 'dialog',
		loader: () => import('/@/views/wms/inbound/putaway/component/putawayIssueDialog.vue'),
	},
	wave_issue: {
		title: '出库任务',
		mode: 'dialog',
		loader: () => import('./waveIssueDialog.vue'),
	},
	check_start: {
		title: '开始盘点',
		mode: 'confirm',
		api: 'wmsCheckOrder.start',
		confirmText: (row) => `确认开始盘点单【${row?.orderNo || row?.order_no || row?.name || row?.id || ''}】?`,
	},
	check_input: {
		title: '录入实盘',
		mode: 'dialog',
		loader: () => import('/@/views/wms/stock/check/component/inputQtyDialog.vue'),
	},
};

export function getActionForm(key: string): ActionFormSpec | null {
	return registry[key] || null;
}
