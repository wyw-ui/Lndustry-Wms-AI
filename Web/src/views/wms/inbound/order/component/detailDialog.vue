<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1100px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> 入库单详情 - {{ state.order.orderNo ?? '' }}</span>
			</div>
		</template>

		<!-- 单据头：字段与 WmsInboundOrderVo / WmsInboundOrderPageVo 一一对应 -->
		<el-descriptions :column="4" border size="small" v-loading="state.loading">
			<el-descriptions-item label="入库单号">{{ state.order.orderNo || '—' }}</el-descriptions-item>
			<el-descriptions-item label="来源预约单号">{{ state.order.reserveNo || '—' }}</el-descriptions-item>
			<el-descriptions-item label="入库类型"><g-sys-dict v-model="state.order.type" code="WmsInboundTypeEnum" /></el-descriptions-item>
			<el-descriptions-item label="状态"><g-sys-dict v-model="state.order.status" code="WmsInboundOrderStatusEnum" /></el-descriptions-item>
			<el-descriptions-item label="来源方">{{ state.order.merchantName || '—' }}</el-descriptions-item>
			<el-descriptions-item label="收货仓库">{{ state.order.warehouse?.name || state.order.warehouseId || '—' }}</el-descriptions-item>
			<el-descriptions-item label="收货员">{{ state.order.receiverUserName || '—' }}</el-descriptions-item>
			<el-descriptions-item label="是否需质检">{{ state.order.needQc ? '是' : '否' }}</el-descriptions-item>
			<el-descriptions-item label="开始收货时间">{{ fmtTime(state.order.receiveTime) }}</el-descriptions-item>
			<el-descriptions-item label="完成时间">{{ fmtTime(state.order.finishTime) }}</el-descriptions-item>
			<el-descriptions-item label="明细行数">{{ state.details.length }}</el-descriptions-item>
			<el-descriptions-item label="创建时间">{{ fmtTime(state.order.createTime) }}</el-descriptions-item>
			<el-descriptions-item label="备注" :span="4">{{ state.order.remark || '—' }}</el-descriptions-item>
		</el-descriptions>

		<!-- 明细：后端 GetDetail 已带出物料导航与批次日期，无需逐行二次查询 -->
		<div style="margin: 12px 0 8px; font-weight: 600">入库明细（{{ state.details.length }} 行）</div>
		<el-table :data="state.details" size="small" border v-loading="state.loading" max-height="420">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column prop="sku.code" label="物料编码" width="130" align="center" show-overflow-tooltip />
			<el-table-column prop="sku.name" label="物料名称" min-width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="sku.spec" label="规格" width="100" align="center" show-overflow-tooltip />
			<el-table-column prop="sku.unit" label="单位" width="65" align="center" />
			<el-table-column prop="expectQty" label="应收数量" width="100" align="center" />
			<el-table-column prop="recvQty" label="实收数量" width="100" align="center" />
			<el-table-column prop="batchNo" label="批次号" width="130" align="center" show-overflow-tooltip />
			<el-table-column label="生产日期" width="110" align="center">
				<template #default="s">{{ fmtDate(s.row.productionDate) }}</template>
			</el-table-column>
			<el-table-column label="有效期至" width="110" align="center">
				<template #default="s">{{ fmtDate(s.row.expireDate) }}</template>
			</el-table-column>
			<el-table-column prop="containerCode" label="容器编码" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
		</el-table>
		<el-empty v-if="!state.loading && state.details.length === 0" description="暂无入库明细" :image-size="80" />

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsInboundOrderDetail">
	// ============================================================================
	// 入库单详情弹窗（只读）：列表页「详细」按钮打开，单据头 + 明细一次展示。
	// 复用后端既有 getDetail 接口（返回单头 + 明细含物料导航），不新增接口。
	// ============================================================================
	import { reactive } from 'vue';
	import { wmsInboundOrderApi } from '/@/api/wms';

	const state = reactive({
		isShowDialog: false,
		loading: false,
		order: {} as any,
		details: [] as any[],
	});

	// 后端时间统一为 yyyy-MM-dd HH:mm:ss：明细日期只取日期，单头时间展示到分钟
	const fmtDate = (v?: string) => (v ? v.substring(0, 10) : '—');
	const fmtTime = (v?: string) => (v ? v.substring(0, 16) : '—');

	/** 打开详情：先用列表行立即渲染单头，再拉详情补全明细（列表分页接口不带明细） */
	const openDialog = async (row: any) => {
		state.order = { ...row };
		state.details = [];
		state.isShowDialog = true;
		state.loading = true;
		try {
			const res: any = await wmsInboundOrderApi.getDetail(row.id);
			const data = res?.data?.result ?? {};
			state.order = { ...state.order, ...data };
			state.details = data.details ?? [];
		} finally {
			state.loading = false;
		}
	};

	defineExpose({ openDialog });
</script>
