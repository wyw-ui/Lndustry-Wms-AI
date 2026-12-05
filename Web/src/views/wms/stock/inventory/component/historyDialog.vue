<template>
	<el-dialog v-model="isShowDialog" draggable :close-on-click-modal="false" width="1180px" top="6vh">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Document /> </el-icon>
				<span> {{ title }} </span>
			</div>
		</template>

		<!-- 查询区：仅全量模式展示（单条库存流水无需再过滤） -->
		<el-form v-if="!inventoryId" :inline="true">
			<el-form-item label="仓库">
				<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" placeholder="全部仓库" width="160px" />
			</el-form-item>
			<el-form-item label="物料">
				<WmsRefSelect v-model="queryParams.skuId" :api="wmsItemSkuApi" label-field="name" placeholder="全部物料" width="160px" />
			</el-form-item>
			<el-form-item label="操作类型">
				<g-sys-dict v-model="queryParams.operType" code="WmsStockOperTypeEnum" render-as="select" clearable placeholder="全部" style="width: 140px" />
			</el-form-item>
			<el-form-item label="方向">
				<g-sys-dict v-model="queryParams.direction" code="WmsDirectionEnum" render-as="select" clearable placeholder="全部" style="width: 120px" />
			</el-form-item>
			<el-form-item label="来源单号">
				<el-input v-model="queryParams.bizNo" placeholder="来源单号" clearable @keyup.enter="handleQuery" style="width: 160px" />
			</el-form-item>
			<el-form-item label="时间范围">
				<el-date-picker
					v-model="queryParams.timeRange"
					type="datetimerange"
					range-separator="至"
					start-placeholder="开始时间"
					end-placeholder="结束时间"
					value-format="YYYY-MM-DD HH:mm:ss"
					style="width: 340px"
				/>
			</el-form-item>
			<el-form-item>
				<el-button-group>
					<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsInventory:history'">查询</el-button>
					<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
				</el-button-group>
			</el-form-item>
		</el-form>

		<!-- 出入库记录列表：每一次库存变动追加一条，只增不改 -->
		<el-table :data="listRows" style="width: 100%" v-loading="listLoading" border size="small">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<!-- 仓库名称：全量/单条两种模式共用同一个 Vo，均带 warehouseName（流水→仓库 LeftJoin） -->
			<el-table-column prop="warehouseName" label="仓库" width="120" align="center" show-overflow-tooltip />
			<el-table-column prop="bizNo" label="来源单号" width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="bizType" label="来源单据类型" width="110" align="center" show-overflow-tooltip />
			<el-table-column label="操作类型" width="100" align="center">
				<template #default="scope"><g-sys-dict v-model="scope.row.operType" code="WmsStockOperTypeEnum" /></template>
			</el-table-column>
			<el-table-column label="方向" width="80" align="center">
				<template #default="scope"><g-sys-dict v-model="scope.row.direction" code="WmsDirectionEnum" /></template>
			</el-table-column>
			<el-table-column prop="locationCode" label="库位编码" width="110" align="center" show-overflow-tooltip />
			<el-table-column prop="changeQty" label="变化数量" width="95" align="center" />
			<el-table-column prop="beforeQty" label="变动前总数" width="100" align="center" />
			<el-table-column prop="afterQty" label="变动后总数" width="100" align="center" />
			<el-table-column prop="afterFrozenQty" label="变动后冻结数" width="110" align="center" />
			<el-table-column label="时间" width="160" align="center">
				<template #default="scope">{{ formatDateString(scope.row.createTime) }}</template>
			</el-table-column>
			<el-table-column prop="remark" label="备注" min-width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="createUserName" label="操作人" width="90" align="center" show-overflow-tooltip />
		</el-table>

		<!-- 分页：仅全量模式 -->
		<el-pagination
			v-if="!inventoryId"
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
	</el-dialog>
</template>

<script lang="ts" setup name="wmsInventoryHistoryDialog">
// ============================================================================
// 出入库记录弹窗（原型：库存总台账的「出入库记录」页签 + 行内「流水」按钮）
// 两种模式共用一个组件：
//   openDialog(row)   → 单条库存的变动历史（historyByInventory，不分页）
//   openDialog()      → 全量记录（history，带查询条件 + 分页）
// ============================================================================
import { computed, reactive, ref } from 'vue';
import WmsRefSelect from '../../../common/wmsRefSelect.vue';
import { useWmsTable } from '../../../common/useWmsTable';
import { formatDateString } from '/@/utils/formatTime';
import { wmsInventoryApi, wmsInventoryHistoryApi, wmsWarehouseApi, wmsItemSkuApi } from '/@/api/wms';

const isShowDialog = ref(false);
const title = ref('');
// 大于 0 表示「单条库存流水」模式
const inventoryId = ref(0);

// 全量记录：分页查询（timeRange 是 el-date-picker 的数组值，提交前拆成开始/结束时间）
// 接口已随「库存流水」独立模块迁移到 wmsInventoryHistoryApi（原 wmsInventoryApi.getHistory）
const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange } = useWmsTable((p) => {
	const { timeRange, ...rest } = p;
	return wmsInventoryHistoryApi.getPage({ ...rest, startTime: timeRange?.[0], endTime: timeRange?.[1] });
});

// 单条库存流水（不分页，直接展示全部）
const invRows = ref<any[]>([]);
const invLoading = ref(false);

const isFull = computed(() => !inventoryId.value);
const listRows = computed(() => (isFull.value ? rows.value : invRows.value));
const listLoading = computed(() => (isFull.value ? loading.value : invLoading.value));

// 单条库存的变动历史
const loadInventoryHistory = async (invId: number) => {
	invLoading.value = true;
	try {
		const res = await wmsInventoryApi.getHistoryByInventory(invId);
		invRows.value = res.data?.result ?? [];
	} finally {
		invLoading.value = false;
	}
};

// 打开弹窗：有 row 看单条流水，无 row 看全量记录
const openDialog = (row?: any) => {
	if (row) {
		inventoryId.value = row.id;
		// 库存行没有库位维度（wms_inventory 只管仓库+物料+批次+数量），标题按仓库+物料展示
		title.value = `库存流水 - ${row.sku?.name ?? ''} @ ${row.warehouse?.name ?? ''}`;
		isShowDialog.value = true;
		loadInventoryHistory(row.id);
	} else {
		inventoryId.value = 0;
		title.value = '出入库记录';
		isShowDialog.value = true;
		handleQuery();
	}
};

defineExpose({ openDialog });
</script>
