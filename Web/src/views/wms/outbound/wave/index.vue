<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="波次号/波次名称" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsWaveStatusEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsWave:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAddWave" v-auth="'wmsWave:add'">加入波次</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="波次号" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="波次名称" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column label="仓库" width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column prop="orderCount" label="订单数" width="80" align="center" />
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsWaveStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="issueTime" label="下发时间" width="160" align="center" show-overflow-tooltip />
				<el-table-column prop="finishTime" label="完成时间" width="160" align="center" show-overflow-tooltip />
				<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="330" fixed="right" align="center">
					<template #default="scope">
						<!-- 详细：查看本波次下的出库订单及物料明细 -->
						<el-button icon="ele-Document" text type="primary" @click="openOrders(scope.row)" v-auth="'wmsWave:page'">详细</el-button>
						<!-- 待拣货：可创建出库任务，或作废重新组波 -->
						<template v-if="scope.row.status === 1">
							<el-button icon="ele-Send" text type="success" @click="issue(scope.row)" v-auth="'wmsWave:issue'">出库任务</el-button>
							<el-button icon="ele-Close" text type="danger" @click="voidWave(scope.row)" v-auth="'wmsWave:void'">作废</el-button>
						</template>
						<!-- 拣货中：出库任务执行完成后已自动生成拣货任务，可查看/逐行拣货 -->
						<template v-else-if="scope.row.status === 2">
							<el-button icon="ele-View" text type="primary" @click="openPick(scope.row)" v-auth="'wmsWave:page'">查看拣货任务</el-button>
							<el-button icon="ele-Close" text type="danger" @click="voidWave(scope.row)" v-auth="'wmsWave:void'">作废</el-button>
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

		<!-- 加入波次：勾选若干「已审核」的出库订单合并成一个波次 -->
		<AddWaveDialog ref="addWaveRef" @handle-query="handleQuery" />
		<!-- 拣货任务：出库任务执行完成后自动生成，按物料逐行录入实拣并提交；全部拣完订单转待复核 -->
		<PickDialog ref="pickRef" @handle-query="handleQuery" />
		<!-- 关联订单：查看本波次下的简化出库订单信息（含物料明细） -->
		<WaveOrdersDialog ref="ordersRef" />
		<!-- 出库货源推荐确认弹框：策略推荐 / 手动库位都在框内查看并校验明细数量，统一点底部确认才下发 -->
		<WmsSourceRecommendDialog
			v-model="recommendVisible"
			v-model:strategyCode="strategyCode"
			:warehouse-id="pendingWarehouseId"
			:wave-id="pendingWaveId"
			:rows="recommendRows"
			:loading="recommendLoading"
			@strategy-change="onStrategyChange"
			@reload="reloadRecommend"
			@confirm="confirmIssue"
		/>
	</div>
</template>

<script lang="ts" setup name="wmsWave">
	// ============================================================================
	// 波次管理（原型：出库管理 → 波次管理）
	// 业务流转：已审核订单加入波次 --创建出库任务(先按策略推荐货源、弹框确认后下发)--> 订单「出库任务已创建」
	//          --设备执行完成、扣托盘/装载并自动生成拣货任务--> 订单「拣货中」、逐行拣货、全部完成--> 已完成
	//          --结案--> 订单「待复核」并生成复核单
	// 关键约定：整体库存在出库订单「审核通过」时锁定；设备任务完成时扣托盘/装载并释放对应锁定；
	//          出库设备任务执行被取消时托盘装载回滚、订单退回「已审核」，可重新创建任务。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import AddWaveDialog from './component/addWaveDialog.vue';
	import PickDialog from './component/pickDialog.vue';
	import WaveOrdersDialog from './component/waveOrdersDialog.vue';
	import WmsSourceRecommendDialog from '../../common/wmsSourceRecommendDialog.vue';
	import { useWmsTable, promptReason } from '../../common/useWmsTable';
	import { wmsWaveApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsWaveApi.getPage(p));

	const addWaveRef = ref();
	const pickRef = ref();
	const ordersRef = ref();

	onMounted(() => handleQuery());

	// 打开加入波次弹窗
	const openAddWave = () => {
		addWaveRef.value?.openDialog();
	};

	// 打开拣货任务弹窗
	const openPick = (row: any) => {
		pickRef.value?.openDialog(row);
	};

	// 打开关联订单弹窗（只读展示本波次下的简化订单信息）
	const openOrders = (row: any) => {
		ordersRef.value?.openDialog(row);
	};

	// 创建出库任务：先按「WMS通用策略表」推荐出库货源（只读预览）→ 弹框确认 → 再下发设备任务；
	// 推荐与创建用同一分配算法，弹框里看到的库位/托盘/批次/数量即实际下发内容
	const recommendVisible = ref(false);
	const recommendRows = ref<any[]>([]);
	const recommendLoading = ref(false);
	const pendingWaveId = ref(0);
	const pendingWarehouseId = ref(0);
	// 弹框内选中的拣货策略编码（空 = 后端取该仓库优先级最高的拣货策略）
	const strategyCode = ref('');

	// 拉取推荐：strategyCode 为空表示不指定编码，由后端按优先级解析
	const loadRecommend = async (code = '') => {
		recommendLoading.value = true;
		try {
			const res = await wmsWaveApi.recommendSources({ waveId: pendingWaveId.value, strategyCode: code || undefined });
			recommendRows.value = res.data?.result ?? [];
		} finally {
			recommendLoading.value = false;
		}
	};

	const issue = async (row: any) => {
		// 先记上下文再拉推荐：弹框内切换策略时需要用 waveId/warehouseId 重新请求
		pendingWaveId.value = row.id;
		pendingWarehouseId.value = row.warehouseId ?? 0;
		strategyCode.value = '';
		recommendRows.value = [];
		recommendVisible.value = true;
		await loadRecommend();
		// 推荐为空不等于「波次没有明细」：多半是账面有量但未上架到库位/托盘；保留弹窗可改用「手动选择库位」
		if (!recommendRows.value.length) ElMessage.warning('策略未推荐到可拣货源，可点击「手动选择库位」指定出库库位');
	};

	// 弹框内切换策略：带新编码重新推荐（预览与下发必须同一策略，见下方 confirmIssue）
	const onStrategyChange = async (code: string) => {
		strategyCode.value = code;
		await loadRecommend(code);
	};

	// 手动「重新推荐」（不换策略，重算一次，用于库存/策略刚被改动过的情况）
	const reloadRecommend = () => loadRecommend(strategyCode.value);

	// 弹框确认后真正创建出库任务：带同一策略编码；有手动库位明细则按手动货源下发（跳过策略）。
	// 手动数量守恒由弹框按明细需求校验，后端 BuildManualPickDetailsAsync 再强校验一次
	const confirmIssue = async (manualSources?: { contentId: number; qty: number }[]) => {
		const useManual = !!manualSources?.length;
		await wmsWaveApi.issue(pendingWaveId.value, useManual ? undefined : strategyCode.value || undefined, useManual ? manualSources : undefined);
		ElMessage.success(useManual ? '出库任务已创建（手动指定库位），等待设备执行' : '出库任务已创建，等待设备执行');
		handleQuery();
	};

	// 作废：需要填写作废原因
	const voidWave = async (row: any) => {
		const reason = await promptReason('作废波次', '请填写作废原因');
		if (!reason) return;
		await wmsWaveApi.void({ id: row.id, reason });
		ElMessage.success('作废成功');
		handleQuery();
	};
</script>
