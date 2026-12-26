<template>
	<div class="recheck-detail">
		<el-divider content-position="left" style="margin: 4px 0 12px">复核单信息</el-divider>
		<el-descriptions :column="3" border size="small">
			<el-descriptions-item label="复核单号">{{ order.orderNo ?? '-' }}</el-descriptions-item>
			<el-descriptions-item label="出库订单号">{{ order.outboundOrderNo ?? '-' }}</el-descriptions-item>
			<el-descriptions-item label="状态"><g-sys-dict :model-value="order.status" code="WmsRecheckStatusEnum" /></el-descriptions-item>
			<el-descriptions-item label="仓库">{{ warehouseName }}</el-descriptions-item>
			<el-descriptions-item label="复核员">{{ order.checkerUserName || '-' }}</el-descriptions-item>
			<el-descriptions-item label="创建人">{{ order.createUserName || '-' }}</el-descriptions-item>
			<el-descriptions-item label="包裹数量">{{ order.packageCount ?? '-' }}</el-descriptions-item>
			<el-descriptions-item label="总重量(kg)">{{ order.totalWeight ?? '-' }}</el-descriptions-item>
			<el-descriptions-item label="物流方式">{{ order.expressType || '-' }}</el-descriptions-item>
			<el-descriptions-item label="物流单号">{{ order.expressNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="创建时间">{{ order.createTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="出库时间">{{ order.shipTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="备注" :span="3">{{ order.remark || '-' }}</el-descriptions-item>
		</el-descriptions>

		<!-- 关联出库订单概要：收货方/地址/来源单号等，核对时一并可查 -->
		<template v-if="order.outboundOrder">
			<el-divider content-position="left" style="margin: 16px 0 12px">关联出库订单</el-divider>
			<el-descriptions :column="3" border size="small">
				<el-descriptions-item label="来源预约单号">{{ order.outboundOrder.reserveNo || '-' }}</el-descriptions-item>
				<el-descriptions-item label="出库类型"><g-sys-dict :model-value="order.outboundOrder.type" code="WmsOutboundTypeEnum" /></el-descriptions-item>
				<el-descriptions-item label="订单状态"><g-sys-dict :model-value="order.outboundOrder.status" code="WmsOutboundOrderStatusEnum" /></el-descriptions-item>
				<el-descriptions-item label="收货方">{{ order.outboundOrder.merchantName || '-' }}</el-descriptions-item>
				<el-descriptions-item label="优先级"><g-sys-dict :model-value="order.outboundOrder.priority" code="WmsPriorityEnum" /></el-descriptions-item>
				<el-descriptions-item label="计划出库时间">{{ order.outboundOrder.planTime || '-' }}</el-descriptions-item>
				<el-descriptions-item label="收货地址" :span="3">{{ order.outboundOrder.address || '-' }}</el-descriptions-item>
			</el-descriptions>
		</template>

		<el-divider content-position="left" style="margin: 16px 0 12px">出库订单明细</el-divider>
		<!-- 复核中（editable）提示可逐行手工录入复核数量 -->
		<el-alert
			v-if="editable"
			style="margin-bottom: 8px"
			type="info"
			:closable="false"
			show-icon
			title="可逐行「录入复核」手工核对数量；未录入的行在确认出库时按已拣数量补齐"
		/>
		<el-table :data="details" border size="small" v-loading="loading" style="width: 100%">
			<el-table-column type="index" label="序号" width="50" align="center" />
			<el-table-column label="物料编码" width="120" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.code ?? '-' }}</template>
			</el-table-column>
			<el-table-column label="物料名称" min-width="130" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.name ?? '-' }}</template>
			</el-table-column>
			<el-table-column label="规格" width="100" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.spec || '-' }}</template>
			</el-table-column>
			<el-table-column prop="expectQty" label="应收数量" width="90" align="center" />
			<el-table-column prop="pickedQty" label="已拣数量" width="90" align="center" />
			<el-table-column label="已复核数量" width="100" align="center">
				<template #default="scope">
					<!-- 已录入且少于已拣数时标红，便于发现复核差异 -->
					<span :class="{ 'qty-warn': isShort(scope.row) }">{{ scope.row.recheckQty ?? 0 }}</span>
				</template>
			</el-table-column>
			<el-table-column prop="batchNo" label="批次号" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="remark" label="备注" min-width="100" align="center" show-overflow-tooltip />
			<!-- 仅复核中可编辑：逐行打开小弹框录入复核数量 -->
			<el-table-column v-if="editable" label="操作" width="90" align="center">
				<template #default="scope">
					<el-button icon="ele-Edit" text type="primary" @click="emit('recheck', scope.row)">录入复核</el-button>
				</template>
			</el-table-column>
		</el-table>
	</div>
</template>

<script lang="ts" setup name="wmsRecheckDetailContent">
	// ============================================================================
	// 复核单详情展示（纯展示组件，无请求、无副作用）
	// 给「查看明细」弹框与「确认出库」核对抽屉共用，避免两处重复维护单头与明细字段。
	// 数据源：getDetail 返回的复核单头 + outboundOrder（含 warehouse / details / sku 导航）；
	//   列表行可作单头兜底，仓库名按「订单导航 → 列表行导航」双兜底。
	// editable=true 时（确认出库抽屉）明细多出「录入复核」操作列，点击后由父组件弹框录入数量。
	// ============================================================================
	import { computed } from 'vue';

	const emit = defineEmits(['recheck']);

	const props = defineProps<{
		/** 复核单头（可含 outboundOrder 导航） */
		order: Record<string, any>;
		/** 出库订单明细 */
		details: any[];
		/** 详情加载中 */
		loading?: boolean;
		/** 是否可逐行录入复核数量（复核中 = true；只读查看 = false） */
		editable?: boolean;
	}>();

	const warehouseName = computed(() => props.order?.outboundOrder?.warehouse?.name ?? props.order?.warehouse?.name ?? '-');

	/** 已录入复核数且少于已拣数：标红提示差异（未录入的 0 不标红，避免整表飘红） */
	const isShort = (row: any) => {
		const recheck = Number(row.recheckQty ?? 0);
		return recheck > 0 && recheck < Number(row.pickedQty ?? 0);
	};
</script>

<style lang="scss" scoped>
	/* 详情整体留白：抽屉/弹框边缘不贴内容，表格宽度也更从容 */
	.recheck-detail {
		padding: 0 6px 6px;
	}

	.qty-warn {
		color: var(--el-color-danger);
		font-weight: 600;
	}
</style>
