<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1000px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> 质检单详情 - {{ state.order.orderNo ?? '' }}</span>
			</div>
		</template>

		<!-- 单据头：字段与 WmsQcOrderVo / WmsQcOrderPageVo 一一对应 -->
		<el-descriptions :column="4" border size="small" v-loading="state.loading">
			<el-descriptions-item label="质检单号">{{ state.order.orderNo || '—' }}</el-descriptions-item>
			<el-descriptions-item label="入库单号">{{ state.order.inboundOrderNo || '—' }}</el-descriptions-item>
			<el-descriptions-item label="收货仓库">{{ state.order.warehouse?.name || state.order.warehouseId || '—' }}</el-descriptions-item>
			<el-descriptions-item label="状态"><g-sys-dict v-model="state.order.status" code="WmsQcStatusEnum" /></el-descriptions-item>
			<el-descriptions-item label="质检员">{{ state.order.inspectorUserName || '—' }}</el-descriptions-item>
			<el-descriptions-item label="质检结果">
				<g-sys-dict v-if="state.order.result" v-model="state.order.result" code="WmsQcResultEnum" />
				<span v-else>-</span>
			</el-descriptions-item>
			<el-descriptions-item label="不合格处理方式">
				<g-sys-dict v-if="state.order.defectHandle" v-model="state.order.defectHandle" code="WmsDefectHandleEnum" />
				<span v-else>-</span>
			</el-descriptions-item>
			<el-descriptions-item label="质检时间">{{ fmtTime(state.order.qcTime) }}</el-descriptions-item>
			<el-descriptions-item label="明细行数">{{ state.details.length }}</el-descriptions-item>
			<el-descriptions-item label="创建时间">{{ fmtTime(state.order.createTime) }}</el-descriptions-item>
			<el-descriptions-item label="备注" :span="2">{{ state.order.remark || '—' }}</el-descriptions-item>
		</el-descriptions>

		<!-- 逐行质检明细（任务行）：送检 / 合格 / 不合格数量与备注 -->
		<div style="margin: 12px 0 8px; font-weight: 600">
			质检明细（{{ state.details.length }} 行） · 送检合计 {{ total('sendQty') }} / 合格合计 {{ total('passQty') }} / 不合格合计 {{ total('failQty') }}
		</div>
		<el-table :data="state.details" size="small" border v-loading="state.loading" max-height="420">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column prop="sku.code" label="物料编码" width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="sku.name" label="物料名称" min-width="160" align="center" show-overflow-tooltip />
			<el-table-column prop="batchNo" label="批次号" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="sendQty" label="送检数量" width="110" align="center" :formatter="fmtDecimalColumn" />
			<el-table-column prop="passQty" label="合格数量" width="110" align="center" :formatter="fmtDecimalColumn" />
			<el-table-column prop="failQty" label="不合格数量" width="120" align="center" :formatter="fmtDecimalColumn" />
			<el-table-column prop="remark" label="备注" min-width="130" align="center" show-overflow-tooltip />
		</el-table>
		<el-empty v-if="!state.loading && state.details.length === 0" description="暂无质检明细" :image-size="80" />

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsQcOrderDetail">
	// ============================================================================
	// 质检单详情弹窗（只读）：列表页「详细」按钮打开，单据头 + 逐行质检明细一次展示。
	// 复用后端既有 getDetail 接口（返回单头 + 明细含物料导航），不新增接口。
	// ============================================================================
	import { reactive } from 'vue';
	import { fmtDecimalColumn } from '../../../common/format';
	import { wmsQcOrderApi } from '/@/api/wms';

	const state = reactive({
		isShowDialog: false,
		loading: false,
		order: {} as any,
		details: [] as any[],
	});

	// 后端时间统一为 yyyy-MM-dd HH:mm:ss，展示到分钟即可
	const fmtTime = (v?: string) => (v ? v.substring(0, 16) : '—');

	/** 明细数量合计（去尾随 0，空值按 0 计） */
	const total = (field: string) =>
		state.details.reduce((sum: number, d: any) => sum + (Number(d[field]) || 0), 0).toString();

	/** 打开详情：先用列表行立即渲染单头，再拉详情补全明细（分页接口不带明细） */
	const openDialog = async (row: any) => {
		state.order = { ...row };
		state.details = [];
		state.isShowDialog = true;
		state.loading = true;
		try {
			const res: any = await wmsQcOrderApi.getDetail(row.id);
			const data = res?.data?.result ?? {};
			state.order = { ...state.order, ...data };
			state.details = data.details ?? [];
		} finally {
			state.loading = false;
		}
	};

	defineExpose({ openDialog });
</script>
