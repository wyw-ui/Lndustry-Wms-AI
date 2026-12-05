<template>
	<div class="wms-container">
		<!-- 查询区：只读模块，仅提供查询/重置；筛选项与库存总台账「出入库记录」弹窗保持一致 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" placeholder="全部仓库" width="160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="物料">
					<WmsRefSelect v-model="queryParams.skuId" :api="wmsItemSkuApi" label-field="name" placeholder="全部物料" width="160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="操作类型">
					<g-sys-dict v-model="queryParams.operType" code="WmsStockOperTypeEnum" render-as="select" clearable placeholder="全部" style="width: 140px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="方向">
					<g-sys-dict v-model="queryParams.direction" code="WmsDirectionEnum" render-as="select" clearable placeholder="全部" style="width: 120px" @change="handleFilterChange" />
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
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsInventoryHistory:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区：每行 = 一次库存变动，只增不改的流水日志；列与库存总台账「出入库记录」弹窗完全一致 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border size="small">
				<el-table-column type="index" label="序号" width="55" align="center" />
				<!-- 仓库名称：后端已按流水→仓库 LeftJoin 返回 warehouseName，筛选仓库后每行可见归属仓库 -->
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
	</div>
</template>

<script lang="ts" setup name="wmsInventoryHistory">
// ============================================================================
// 库存流水（独立只读模块：出入库/移库/盘点/冻结解冻等库存变动记录）
// 查询区与列表列均与「库存总台账 → 出入库记录」弹窗完全一致（同一接口 wmsInventoryHistoryApi.getPage），
// 仅以整页形式承载；只提供查询/筛选，页面不含任何新增/编辑/删除按钮（流水由各业务动作写入，只增不改不删）。
// ============================================================================
import { onMounted } from 'vue';
import WmsRefSelect from '../../common/wmsRefSelect.vue';
import { useWmsTable } from '../../common/useWmsTable';
import { formatDateString } from '/@/utils/formatTime';
import { wmsInventoryHistoryApi, wmsWarehouseApi, wmsItemSkuApi } from '/@/api/wms';

// 列表通用逻辑：timeRange 是日期选择器的数组值，提交前拆成 startTime/endTime 两个查询参数
const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => {
	const { timeRange, ...rest } = p;
	return wmsInventoryHistoryApi.getPage({ ...rest, startTime: timeRange?.[0], endTime: timeRange?.[1] });
});

onMounted(() => handleQuery());
</script>
