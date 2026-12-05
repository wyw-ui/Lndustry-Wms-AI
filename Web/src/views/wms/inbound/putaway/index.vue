<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="任务单号/入库单号" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsPutawayStatusEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsPutawayTask:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区：上架明细改由「详细」弹框展示（目标库位 + 上架物料数量） -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="任务单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="inboundOrderNo" label="入库单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column label="仓库" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ getWarehouseName(scope.row) }}</template>
				</el-table-column>
				<el-table-column prop="operatorUserName" label="执行人" width="90" align="center" show-overflow-tooltip />
				<el-table-column label="状态" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsPutawayStatusEnum" /></template>
				</el-table-column>
				<el-table-column label="完成时间" width="150" align="center">
					<template #default="scope">{{ fmtTime(scope.row.finishTime) }}</template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="140" align="center" show-overflow-tooltip />
				<!-- 操作列：按钮按状态显示，与后端状态机一一对应 -->
				<el-table-column label="操作" width="220" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-View" text type="primary" @click="openDetail(scope.row)">详细</el-button>
						<!-- 待下发：点「上架」按策略分配库位并创建设备任务；上架中只等设备执行，无确认按钮 -->
						<template v-if="scope.row.status === 1">
							<el-button icon="ele-Send" text type="primary" @click="openIssue(scope.row)" v-auth="'wmsPutawayTask:issue'">上架</el-button>
							<el-button icon="ele-Close" text type="danger" @click="cancelTask(scope.row)" v-auth="'wmsPutawayTask:cancel'">撤销任务</el-button>
						</template>
					</template>
				</el-table-column>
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

		<!-- 详细：只读展示上架明细；上架：切策略 / 看库位分布 / 确认后创建设备任务 -->
		<PutawayDetailDialog ref="detailRef" />
		<PutawayIssueDialog ref="issueRef" title="上架" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsPutawayTask">
	// ============================================================================
	// 上架任务（入库管理 → 上架任务）
	// 单据流转：收货只创建任务数据 → 待下发 --上架(策略分配库位+创建设备任务)--> 上架中
	//           --任务中心下发并执行完全部设备任务--> 已完成（入库单闭环）
	// 「上架」按钮：切换策略、按物料规格重量+数量+库位承重推荐库位，可手动改；确认即生成按库位的待执行设备任务。
	// 上架中不再有「上架确认」按钮：设备任务执行完成后由后端回写状态，上架任务与入库单才闭环。
	// 「详细」按钮展示上架明细：每行 = 一个目标库位 + 该库位的上架物料与数量。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import PutawayIssueDialog from './component/putawayIssueDialog.vue';
	import PutawayDetailDialog from './component/putawayDetailDialog.vue';
	import { useWmsTable, promptReason } from '../../common/useWmsTable';
	import { wmsPutawayTaskApi, wmsWarehouseApi } from '/@/api/wms';

	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsPutawayTaskApi.getPage(p));

	const detailRef = ref();
	const issueRef = ref();

	// 仓库名称映射：分页接口已带 warehouse 导航，本地列表仅作兜底；下拉接口异常也不影响列表
	const warehouseMap = ref<Record<string, any>>({});
	const loadRefs = async () => {
		try {
			const wRes: any = await wmsWarehouseApi.getList();
			const result = wRes?.data?.result ?? wRes?.data ?? wRes?.result ?? wRes;
			const warehouses = Array.isArray(result) ? result : (result?.items ?? []);
			warehouseMap.value = Object.fromEntries(warehouses.map((w: any) => [String(w.id), w.name]));
		} catch {
			warehouseMap.value = {};
		}
	};

	// 后端时间统一序列化为 yyyy-MM-dd HH:mm:ss，列表展示到分钟即可
	const fmtTime = (val?: string) => (val ? val.substring(0, 16) : '-');
	const getWarehouseName = (row: any) => row.warehouse?.name || row.warehouseName || warehouseMap.value[row.warehouseId] || '-';

	onMounted(() => {
		handleQuery();
		loadRefs();
	});

	// 详细：只读弹框展示本次上架的库位与物料数量
	const openDetail = (row: any) => detailRef.value?.openDialog(row);

	// 上架：切换策略 → 预览库位分布 → 确认后分配库位并创建设备任务（待下发 → 上架中）
	const openIssue = (row: any) => issueRef.value?.openDialog(row);

	// 撤销任务：需填原因；前方排队超过 5 个任务时后端会拒绝
	const cancelTask = async (row: any) => {
		const reason = await promptReason(`撤销上架任务【${row.orderNo}】（前方排队超过 5 个任务时不允许撤销）`, '请填写撤销原因');
		if (!reason) return;
		await wmsPutawayTaskApi.cancel({ id: row.id, reason });
		ElMessage.success('已撤销');
		handleQuery();
	};
</script>
