<template>
	<div class="wms-container">
		<!-- 查询区：SN 台账只读查询 + 手工出库核销 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="序列号/物料编码/名称" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" placeholder="全部仓库" width="160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="物料">
					<WmsRefSelect v-model="queryParams.skuId" :api="wmsItemSkuApi" label-field="name" placeholder="全部物料" width="160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="批次号">
					<el-input v-model="queryParams.batchNo" placeholder="批次号" clearable @keyup.enter="handleQuery" style="width: 150px" />
				</el-form-item>
				<el-form-item label="序列号">
					<el-input v-model="queryParams.snCode" placeholder="序列号" clearable @keyup.enter="handleQuery" style="width: 160px" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsInventorySnStatusEnum" render-as="select" clearable placeholder="全部" style="width: 120px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsInventorySn:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="warning" icon="ele-SoldOut" :disabled="!selectedRows.length" @click="openWriteOff" v-auth="'wmsInventorySn:writeOff'">
						出库核销{{ selectedRows.length ? `（${selectedRows.length}）` : '' }}
					</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区：一行 = 一个序列号；只有「在库」行可勾选核销 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border size="small" row-key="id" @selection-change="onSelectionChange">
				<el-table-column type="selection" width="45" align="center" :selectable="isSelectable" />
				<el-table-column type="index" label="序号" width="55" align="center" />
				<el-table-column prop="snCode" label="序列号" width="180" align="center" show-overflow-tooltip />
				<el-table-column prop="warehouse.name" label="仓库" width="110" align="center" show-overflow-tooltip />
				<el-table-column prop="sku.code" label="物料编码" width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="sku.name" label="物料名称" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="sku.spec" label="规格" width="100" align="center" show-overflow-tooltip />
				<el-table-column prop="batchNo" label="批次号" width="130" align="center" show-overflow-tooltip />
				<el-table-column label="状态" width="85" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsInventorySnStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="inboundOrderNo" label="入库单号" width="140" align="center" show-overflow-tooltip />
				<el-table-column label="入库时间" width="155" align="center">
					<template #default="scope">{{ formatDateString(scope.row.inboundTime) }}</template>
				</el-table-column>
				<el-table-column prop="outboundOrderNo" label="出库单号" width="140" align="center" show-overflow-tooltip />
				<el-table-column label="出库时间" width="155" align="center">
					<template #default="scope">{{ formatDateString(scope.row.outboundTime) }}</template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="110" align="center" show-overflow-tooltip />
			</el-table>

			<el-pagination
				size="small"
				background
				v-model:currentPage="page"
				v-model:page-size="pageSize"
				:total="total"
				:page-sizes="[10, 20, 50, 100]"
				@size-change="handleSizeChange"
				@current-change="handleCurrentChange"
				layout="total, sizes, prev, pager, next, jumper"
			/>
		</el-card>

		<!-- 出库核销弹框：只标记 SN 已出库并留单号/备注，不改库存数量 -->
		<el-dialog v-model="writeOff.visible" draggable :close-on-click-modal="false" width="480px">
			<template #header>
				<div style="color: #fff">
					<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Postcard /> </el-icon>
					<span>序列号出库核销</span>
				</div>
			</template>

			<el-alert
				class="mb10"
				type="warning"
				:closable="false"
				show-icon
				:title="`已选 ${selectedRows.length} 个在库序列号；核销只标记 SN 已出库，不重复扣减库存`"
			/>
			<el-form label-width="90px">
				<el-form-item label="出库单号">
					<el-input v-model="writeOff.outboundOrderNo" placeholder="可留空，便于与出库单据对账" clearable />
				</el-form-item>
				<el-form-item label="备注">
					<el-input v-model="writeOff.remark" type="textarea" :rows="3" placeholder="可填写核销原因/渠道" />
				</el-form-item>
			</el-form>

			<template #footer>
				<span class="dialog-footer">
					<el-button @click="writeOff.visible = false">取 消</el-button>
					<el-button type="primary" :loading="writeOff.submitting" @click="submitWriteOff">确认核销</el-button>
				</span>
			</template>
		</el-dialog>
	</div>
</template>

<script lang="ts" setup name="wmsInventorySn">
	// ============================================================================
	// 序列号台账（库存管理 → 序列号管理）
	// 数据来源：入库收货按 SN 逐件登记（wms_inventory_sn）；本页只做「查 + 手工出库核销」。
	// 手工核销只改 SN 状态/出库单号/时间，不扣库存 —— 库存扣减仍由出库审核、复核出库链路负责，
	// 避免同一件货被扣两次。P0 尚未接入拣货/复核自动核销。
	// ============================================================================
	import { onMounted, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { confirmAction, useWmsTable } from '../../common/useWmsTable';
	import { formatDateString } from '/@/utils/formatTime';
	import { wmsInventorySnApi, wmsWarehouseApi, wmsItemSkuApi } from '/@/api/wms';

	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsInventorySnApi.getPage(p));

	// ---------------- 选择与出库核销 ----------------
	const selectedRows = ref<any[]>([]);
	const onSelectionChange = (list: any[]) => (selectedRows.value = list);

	/** 只有「在库」序列号允许核销（已出库行置灰，防止重复操作） */
	const isSelectable = (row: any) => Number(row.status) === 1;

	const writeOff = reactive({ visible: false, outboundOrderNo: '', remark: '', submitting: false });

	const openWriteOff = () => {
		if (!selectedRows.value.length) return ElMessage.warning('请先勾选在库序列号');
		writeOff.outboundOrderNo = '';
		writeOff.remark = '';
		writeOff.visible = true;
	};

	const submitWriteOff = async () => {
		if (!(await confirmAction(`确认核销 ${selectedRows.value.length} 个序列号？核销后不可撤销。`))) return;

		writeOff.submitting = true;
		try {
			await wmsInventorySnApi.writeOff({
				ids: selectedRows.value.map((r) => r.id),
				outboundOrderNo: writeOff.outboundOrderNo,
				remark: writeOff.remark,
			});
			ElMessage.success('出库核销成功');
			writeOff.visible = false;
			selectedRows.value = [];
			handleQuery();
		} finally {
			writeOff.submitting = false;
		}
	};

	onMounted(() => handleQuery());
</script>
