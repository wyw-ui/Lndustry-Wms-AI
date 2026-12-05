<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="任务单号/执行人" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="任务类型">
					<el-select v-model="queryParams.orderType" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange">
						<el-option v-for="item in orderTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
					</el-select>
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsTaskStatusEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsTask:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区：拣货/上架/移库三类任务合并视图，明细改为弹框展示 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column label="归属仓库" min-width="140" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouseName || '—' }}</template>
				</el-table-column>
				<el-table-column prop="taskNo" label="任务单号" width="180" align="center" show-overflow-tooltip />
				<el-table-column label="任务类型" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.orderType" code="WmsTaskOrderTypeEnum" /></template>
				</el-table-column>
				<el-table-column label="操作类型" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.optType" code="WmsTaskOptTypeEnum" /></template>
				</el-table-column>
				<!-- 前后位：取作业库位（入库=目标位、出库/移库=源位）的 depth_no，双深位才会有「后位」 -->
				<el-table-column label="前/后位" width="90" align="center">
					<template #default="scope">{{ depthText(scope.row.depthNo) }}</template>
				</el-table-column>
				<!-- 源/目标库位：后端按 Id 批量带出名称+编码；入库源位、出库目标位为设备零点时显示「零点库位」 -->
				<el-table-column label="源库位" min-width="160" align="center" show-overflow-tooltip>
					<template #default="scope">{{ locationText(scope.row.sourceLocationName, scope.row.sourceLocationCode) }}</template>
				</el-table-column>
				<el-table-column label="目标库位" min-width="160" align="center" show-overflow-tooltip>
					<template #default="scope">{{ locationText(scope.row.targetLocationName, scope.row.targetLocationCode) }}</template>
				</el-table-column>
				<el-table-column prop="waveNo" label="波次号" width="150" align="center" show-overflow-tooltip />
				<el-table-column label="状态" width="120" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsTaskStatusEnum" /></template>
				</el-table-column>
        <el-table-column prop="createTime" label="创建时间" width="160" align="center" show-overflow-tooltip />
				<el-table-column prop="finishTime" label="完成时间" width="160" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="220" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-View" text type="primary" @click="openDetail(scope.row)" v-auth="'wmsTask:page'">明细</el-button>
						<!-- 状态机按钮：待定/待处理/重新执行→下发；执行中/设备已完成→完成/失败；失败→重新执行 -->
						<template v-if="[0, 1, 7].includes(scope.row.status)">
							<el-button icon="ele-VideoPlay" text type="success" @click="handleStart(scope.row)" v-auth="'wmsTask:start'">下发</el-button>
							<el-button v-if="[0, 1].includes(scope.row.status)" icon="ele-Delete" text type="danger" @click="handleDelete(scope.row)" v-auth="'wmsTask:delete'">删除</el-button>
						</template>
						<template v-else-if="[2, 3].includes(scope.row.status)">
							<el-button icon="ele-Check" text type="success" @click="handleFinish(scope.row)" v-auth="'wmsTask:finish'">完成</el-button>
							<el-button icon="ele-Close" text type="danger" @click="handleFail(scope.row)" v-auth="'wmsTask:fail'">失败</el-button>
						</template>
						<template v-else-if="[5, 6].includes(scope.row.status)">
							<el-button icon="ele-RefreshLeft" text type="warning" @click="handleRetry(scope.row)" v-auth="'wmsTask:retry'">重新执行</el-button>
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

		<!-- 明细弹框：点「明细」才拉 /wmsTask/detail，列表接口不再需要懒加载展开行 -->
		<TaskDetailDialog ref="detailRef" />
		<!-- 下发弹框：预检后按出库/入库展示托盘与物料，入库可处理前置托盘 -->
		<TaskStartDialog ref="startRef" @done="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsTask">
	// ============================================================================
	// 任务中心（需求4：拣货 + 上架 + 移库合并为 wms_task / wms_task_detail）
	// 三类任务在一个页面统一查看与流转：下发 → 执行中 → 完成 / 失败 → 重新执行。
	// 旧的「拣货任务」「上架任务」页面保留（历史数据与旧流程不动），本页读写新统一任务表。
	// 状态机与后端 WmsTaskService.Start/Finish/Fail/Retry 一一对应（0待定 1待处理 2执行中
	// 3设备已完成 4回调完成 5设备失败 6操作失败 7重新执行）。
	// 明细从表格展开行改为弹框：一次只展示一张任务，避免多行展开挤占列表、明细列横向滚动。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import TaskDetailDialog from './component/taskDetailDialog.vue';
	import TaskStartDialog from './component/taskStartDialog.vue';
	import { useWmsTable, confirmDelete, promptReason } from '../../common/useWmsTable';
	import { wmsTaskApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsTaskApi.getPage(p));

	// 任务类型只展示当前建链路实际使用的 5/6/7；1~4 为历史兼容值，不在查询下拉暴露
	const orderTypeOptions = [
		{ label: '入库任务', value: 5 },
		{ label: '出库任务', value: 6 },
		{ label: '移库任务', value: 7 },
	];

	onMounted(() => handleQuery());

	// 前后位显示（wms_task.depth_no：1=前位 2=后位，单深库位恒为前位）；
	// 历史任务该列未回填时显示「—」，不误报成前位
	const depthText = (depthNo: any) => (depthNo === 2 ? '后位' : depthNo === 1 ? '前位' : '—');

	// 库位显示：名称为主、编码附注（现场按编码找位，两者都给出）；名称为空回退编码，均无则「—」
	const locationText = (name?: string, code?: string) => {
		const n = (name ?? '').trim();
		const c = (code ?? '').trim();
		if (!n && !c) return '—';
		if (!n) return c;
		return c && c !== n ? `${n}（${c}）` : n;
	};

	// 「明细」：打开弹框（明细接口由弹框自己按 id 拉取）
	const detailRef = ref();
	const openDetail = (row: any) => detailRef.value?.openDialog(row);

	// 下发：打开弹框预检，按出库/入库场景确认后再走下发接口
	const startRef = ref();
	const handleStart = (row: any) => startRef.value?.open(row);

	// 完成：执行中/设备已完成 → 回调执行完（写完成时间，明细实际量兜底为应作量）
	// 出库设备任务完成 = 结算装载/库存 + 生成「拣货任务」页的下一步业务任务，不会在任务中心新建设备任务；
	// 入库库位设备任务全部完成 = 回写上架任务「已完成」并闭环入库单（点「上架」后任务一直是「上架中」）
	const handleFinish = async (row: any) => {
		await wmsTaskApi.finish(row.id);
		ElMessage.success('任务已完成');
		handleQuery();
	};

	// 失败：弹窗必填失败原因（后端 Fail 接口同样强校验，双保险）
	const handleFail = async (row: any) => {
		const reason = await promptReason('标记任务失败', '请填写失败原因');
		if (!reason) return;
		await wmsTaskApi.fail(row.id, reason);
		ElMessage.success('已标记为失败待处理');
		handleQuery();
	};

	// 重新执行：失败 → 重新执行（再点「下发」回到执行中）
	const handleRetry = async (row: any) => {
		await wmsTaskApi.retry(row.id);
		ElMessage.success('已置为重新执行，请再次下发');
		handleQuery();
	};

	// 删除：仅待定/待处理可删（后端校验，进行中的任务要先失败/作废）
	const handleDelete = async (row: any) => {
		if (!(await confirmDelete('删除任务', `确定删除任务「${row.taskNo}」吗？`))) return;
		await wmsTaskApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
