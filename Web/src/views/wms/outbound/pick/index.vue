<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="任务单号/波次号" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsPickStatusEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsPickTask:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区（只读：实际的下发/提交拣货操作都在波次管理页完成）；明细改由「详细」弹框展示 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="拣货任务单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="outboundOrderNo" label="关联出库订单" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="waveNo" label="波次号" width="170" align="center" show-overflow-tooltip />
				<el-table-column label="仓库" width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column prop="pickerUserName" label="拣货员" width="100" align="center" show-overflow-tooltip />
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsPickStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="abnormalReason" label="异常说明" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="finishTime" label="完成时间" width="160" align="center" show-overflow-tooltip />
				<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="240" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-View" text type="primary" @click="openDetail(scope.row)" v-auth="'wmsPickTask:page'">详细</el-button>
						<!-- 待拣货/拣货中：逐行录入实拣数量 -->
						<el-button v-if="scope.row.status === 1 || scope.row.status === 2" icon="ele-ShoppingCartFull" text type="primary" @click="openWork(scope.row)">拣货</el-button>
						<!-- 已完成/短拣完成：人工确认后按一任务一单生成复核包装；已确认生成过复核包装的行隐藏按钮 -->
						<el-button v-if="(scope.row.status === 9 || scope.row.status === 4) && scope.row.outboundOrderId > 0 && !scope.row.hasRecheck" icon="ele-Box" text type="success" @click="confirmPick(scope.row)">确认复核包装</el-button>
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

		<!-- 详细：任务头 + 拣货明细（去向订单/库位/容器/物料批次/应拣实拣/明细状态） -->
		<PickDetailDialog ref="detailRef" />
		<!-- 逐行拣货：待拣货任务按明细录入实拣数量 -->
		<PickWorkDialog ref="workRef" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsPickTask">
	// ============================================================================
	// 拣货任务（原型：出库管理 → 拣货任务）
	// 流程：审核通过建单(待出库) → 设备出库完成(待拣货) → 逐行拣货(明细逐条完成)
	//       → 全部明细完成后任务完成 → 人工确认生成复核包装单（一任务一单）。
	// 本页承担「待拣货任务列表」的拣货与确认动作；「详细」是只读明细弹框。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import PickDetailDialog from './component/pickDetailDialog.vue';
	import PickWorkDialog from './component/pickWorkDialog.vue';
	import { useWmsTable, confirmAction } from '../../common/useWmsTable';
	import { wmsPickTaskApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsPickTaskApi.getPage(p));

	const detailRef = ref();
	const workRef = ref();

	onMounted(() => handleQuery());

	// 打开只读拣货明细弹框
	const openDetail = (row: any) => detailRef.value?.openDialog(row);

	// 打开逐行拣货弹框（列表仅对待拣货/拣货中显示该按钮）
	const openWork = (row: any) => workRef.value?.openDialog(row);

	// 确认生成复核包装：任务完成后才创建，重复确认由后端按出库订单幂等
	const confirmPick = async (row: any) => {
		if (!(await confirmAction(`确定对拣货任务【${row.orderNo}】确认完成并生成复核包装单？`))) return;
		await wmsPickTaskApi.confirm(row.id);
		ElMessage.success('已生成复核包装单');
		handleQuery();
	};
</script>
