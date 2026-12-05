<template>
	<el-dialog v-model="isShowDialog" draggable :close-on-click-modal="false" width="1150px" top="6vh">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Document /> </el-icon>
				<span> 查看出库明细 </span>
			</div>
		</template>

		<!-- 单头信息：出库订单概要（数据来自 getDetail，含仓库导航） -->
		<el-descriptions :column="3" border size="small">
			<el-descriptions-item label="出库订单号">{{ info.orderNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="来源预约单号">{{ info.reserveNo || '-' }}</el-descriptions-item>
			<el-descriptions-item label="出库类型"><g-sys-dict v-model="info.type" code="WmsOutboundTypeEnum" /></el-descriptions-item>
			<el-descriptions-item label="状态"><g-sys-dict v-model="info.status" code="WmsOutboundOrderStatusEnum" /></el-descriptions-item>
			<el-descriptions-item label="出库仓库">{{ info.warehouse?.name ?? '-' }}</el-descriptions-item>
			<el-descriptions-item label="优先级"><g-sys-dict v-model="info.priority" code="WmsPriorityEnum" /></el-descriptions-item>
			<el-descriptions-item label="收货方">{{ info.merchantName || '-' }}</el-descriptions-item>
			<el-descriptions-item label="计划出库时间">{{ info.planTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="实际出库时间">{{ info.shipTime || '-' }}</el-descriptions-item>
			<el-descriptions-item label="收货地址" :span="3">{{ info.address || '-' }}</el-descriptions-item>
			<el-descriptions-item label="备注" :span="3">{{ info.remark || '-' }}</el-descriptions-item>
		</el-descriptions>

		<!-- 详细出库数据：应收/已拣/已复核进度 + 批次，方便核对拣货复核进度 -->
		<el-table :data="info.details ?? []" border size="small" v-loading="loading" style="margin-top: 12px">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column label="物料编码" width="140" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.code ?? '-' }}</template>
			</el-table-column>
			<el-table-column label="物料名称" min-width="150" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.name ?? '-' }}</template>
			</el-table-column>
			<el-table-column label="规格" width="120" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.sku?.spec || '-' }}</template>
			</el-table-column>
			<el-table-column prop="expectQty" label="应收数量" width="100" align="center" />
			<el-table-column prop="pickedQty" label="已拣数量" width="100" align="center" />
			<el-table-column prop="recheckQty" label="已复核数量" width="110" align="center" />
			<el-table-column prop="batchNo" label="批次号" width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
		</el-table>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsOutboundOrderDetailDialog">
	// ============================================================================
	// 出库订单「查看详细出库数据」弹窗：单头概要 + 明细（应收/已拣/已复核进度）
	// 数据一次取自 getDetail（后端已带 Warehouse 导航与明细 Sku 导航），列表行字段仅作兜底
	// ============================================================================
	import { ref } from 'vue';
	import { wmsOutboundOrderApi } from '/@/api/wms';

	const isShowDialog = ref(false);
	const loading = ref(false);

  interface Info {
    orderNo?: string
    reserveNo?: string          // 来源预约单号
    type?: string | number      // 出库类型，配合 g-sys-dict 使用
    status?: string | number    // 状态
    warehouse?:{name?: string}       // 出库仓库（模板用了 warehouse?.name）
    priority?: string | number  // 优先级
    merchantName?: string       // 收货方
    planTime?: string           // 计划出库时间
    shipTime?: string           // 实际出库时间
    address?: string            // 收货地址
    remark?: string             // 备注
    details: any[] // 如果 details 也有明确结构，建议一并定义
  }
	const info = ref<Info>({ details: [] });

	// 打开弹窗：先用列表行渲染单头，再回查详情补明细与仓库
	const openDialog = async (row: any) => {
		info.value = { details: [], ...row };
		isShowDialog.value = true;
		loading.value = true;
		try {
			const res = await wmsOutboundOrderApi.getDetail(row.id);
			info.value = { ...info.value, ...(res.data?.result ?? {}) };
		} finally {
			loading.value = false;
		}
	};

	defineExpose({ openDialog });
</script>
