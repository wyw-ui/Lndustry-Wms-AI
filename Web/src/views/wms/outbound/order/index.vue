<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="出库订单号/预约单号" clearable @keyup.enter="handleQuery" style="width: 220px" />
				</el-form-item>
				<el-form-item label="出库类型">
					<g-sys-dict v-model="queryParams.type" code="WmsOutboundTypeEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsOutboundOrderStatusEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsOutboundOrder:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsOutboundOrder:add'">新增</el-button>
					<el-button icon="ele-Plus" @click="openAddWave" v-auth="'wmsWave:add'">加入波次</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="出库订单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="reserveNo" label="来源预约单号" width="160" align="center" show-overflow-tooltip />
				<el-table-column label="出库类型" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.type" code="WmsOutboundTypeEnum" /></template>
				</el-table-column>
				<el-table-column prop="merchantName" label="收货方" min-width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="address" label="收货地址" min-width="150" align="center" show-overflow-tooltip />
				<el-table-column label="出库仓库" width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="优先级" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.priority" code="WmsPriorityEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsOutboundOrderStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="planTime" label="计划出库时间" width="160" align="center" show-overflow-tooltip />
				<el-table-column prop="shipTime" label="实际出库时间" width="160" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="270" fixed="right" align="center">
					<template #default="scope">
						<!-- 查看明细：任意状态均可查看详细出库数据（应收/已拣/已复核进度） -->
						<el-button icon="ele-View" text type="primary" @click="openDetail(scope.row)">查看明细</el-button>
						<!-- 待审核：审核（后端做可用库存预检）、编辑、作废 -->
						<template v-if="scope.row.status === 1">
							<el-button icon="ele-Check" text type="primary" @click="approve(scope.row)" v-auth="'wmsOutboundOrder:approve'">审核</el-button>
							<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsOutboundOrder:update'">编辑</el-button>
							<el-button icon="ele-Close" text type="danger" @click="voidOrder(scope.row)" v-auth="'wmsOutboundOrder:void'">作废</el-button>
						</template>
						<!-- 已审核：按策略推荐货源弹框确认后直接创建出库任务（订单直发，不创建波次），或作废 -->
						<template v-else-if="scope.row.status === 2">
							<el-button icon="ele-Send" text type="success" @click="createOutboundTask(scope.row)" v-auth="'wmsWave:issue'">出库任务</el-button>
							<el-button icon="ele-Close" text type="danger" @click="voidOrder(scope.row)" v-auth="'wmsOutboundOrder:void'">作废</el-button>
						</template>
						<!-- 已加波次/拣货中/待复核/出库任务已创建：后端 Void 支持这些状态，
						     其中「拣货中、待复核且实拣为 0」是波次卡住时的死锁出口；不显示按钮会让该能力 UI 不可达 -->
						<template v-else-if="[3, 4, 5, 6].includes(scope.row.status)">
							<el-button icon="ele-Close" text type="danger" @click="voidOrder(scope.row)" v-auth="'wmsOutboundOrder:void'">作废</el-button>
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

		<EditOrder ref="editRef" :title="editTitle" @handle-query="handleQuery" />
		<DetailOrder ref="detailRef" />
		<!-- 复用波次页的「加入波次」弹框；从本页进入时预选当前已审核订单 -->
		<AddWaveDialog ref="addWaveRef" @handle-query="handleQuery" />
		<!-- 出库货源推荐确认弹框：策略推荐 / 手动库位都在框内查看，统一点底部确认才下发 -->
		<WmsSourceRecommendDialog
			v-model="recommendVisible"
			v-model:strategyCode="strategyCode"
			:warehouse-id="pendingWarehouseId"
			:order-id="pendingOrderId"
			:rows="recommendRows"
			:loading="recommendLoading"
			@strategy-change="onStrategyChange"
			@reload="reloadRecommend"
			@confirm="confirmCreateTask"
		/>
	</div>
</template>

<script lang="ts" setup name="wmsOutboundOrder">
	// ============================================================================
	// 出库订单（原型：出库管理 → 出库订单）
	// 业务流转：待审核 --审核(事务内扣减整体库存)--> 已审核 --创建出库任务(推荐货源弹框确认、订单直发不建波次)
	//          --> 出库任务已创建 --设备执行完成、扣托盘/装载并激活该订单拣货任务--> 拣货中
	//          --拣货完成--> 待复核 --确认出库--> 已出库
	//          （任一未出库环节可作废；出库任务执行中/已完成的除外，作废按明细余量回补整体库存）
	// 本页负责「审核/出库任务/编辑/作废」；订单直发不生成波次记录，设备任务按订单锚点聚合，
	// 逐行拣货等操作在拣货任务页完成。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditOrder from './component/editOrder.vue';
	import DetailOrder from './component/detailDialog.vue';
	import AddWaveDialog from '../wave/component/addWaveDialog.vue';
	import WmsSourceRecommendDialog from '../../common/wmsSourceRecommendDialog.vue';
	import { useWmsTable, confirmAction, promptReason } from '../../common/useWmsTable';
	import { wmsOutboundOrderApi, wmsWaveApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsOutboundOrderApi.getPage(p));

	const editRef = ref();
	const editTitle = ref('');
	const detailRef = ref();
	const addWaveRef = ref();

	// 查看详细出库数据：单头概要 + 明细（应收/已拣/已复核进度）
	const openDetail = (row: any) => detailRef.value?.openDialog(row);

	// 复用波次页的「加入波次」弹框；在弹框内勾选已审核订单，创建成功后由弹框 emit 刷新本页列表
	const openAddWave = () => addWaveRef.value?.openDialog();

	onMounted(() => handleQuery());

	// 打开新增弹窗：给一个符合后端枚举默认值的初始对象（类型=销售出库、优先级=中、状态=待审核）
	const openAdd = () => {
		editTitle.value = '添加出库订单';
		editRef.value?.openDialog({ status: 1, type: 1, priority: 2, details: [] });
	};

	// 打开编辑弹窗
	const openEdit = (row: any) => {
		editTitle.value = '编辑出库订单';
		editRef.value?.openDialog(row);
	};

	// 审核：后端会做可用库存预检，库存不足会直接提示，不会流转到「已审核」
	const approve = async (row: any) => {
		if (!(await confirmAction(`确定审核出库订单：【${row.orderNo}】？审核会做可用库存预检`))) return;
		await wmsOutboundOrderApi.approve(row.id);
		ElMessage.success('审核通过');
		handleQuery();
	};

	// 一键创建出库任务：先按「WMS通用策略表」推荐货源（与创建任务同一分配算法的只读预览），
	// 弹框确认后订单直发生成出库设备任务（不创建波次、不经过「已加波次」），
	// 设备执行完成时后端按订单锚点激活该订单的拣货任务、订单转「拣货中」
	const recommendVisible = ref(false);
	const recommendRows = ref<any[]>([]);
	const recommendLoading = ref(false);
	const pendingOrderId = ref(0);
	const pendingWarehouseId = ref(0);
	// 弹框内选中的拣货策略编码（空 = 后端取该仓库优先级最高的拣货策略）
	const strategyCode = ref('');

	// 拉取推荐：strategyCode 为空表示不指定编码，由后端按优先级解析
	const loadRecommend = async (code = '') => {
		recommendLoading.value = true;
		try {
			const res = await wmsWaveApi.recommendSources({ orderId: pendingOrderId.value, strategyCode: code || undefined });
			recommendRows.value = res.data?.result ?? [];
		} finally {
			recommendLoading.value = false;
		}
	};

	const createOutboundTask = async (row: any) => {
		pendingOrderId.value = row.id;
		pendingWarehouseId.value = row.warehouseId ?? 0;
		strategyCode.value = '';
		recommendRows.value = [];
		recommendVisible.value = true;
		await loadRecommend();
		// 推荐为空不等于「订单没有明细」：多半是账面有量但该规格尚未上架到库位/托盘。
		// 保留弹窗让操作员改用「手动选择库位」，子弹窗内会给出更明确的提示。
		if (!recommendRows.value.length) ElMessage.warning('策略未推荐到可拣货源，可点击「手动选择库位」指定出库库位');
	};

	// 弹框内切换策略：带新编码重新推荐
	const onStrategyChange = async (code: string) => {
		strategyCode.value = code;
		await loadRecommend(code);
	};

	const reloadRecommend = () => loadRecommend(strategyCode.value);

	// 弹框底部统一确认下发：有手动库位明细就按手动货源下发（跳过策略），否则按所选策略下发。
	// 手动数量是否等于订单明细配置数量由弹框校验，后端 BuildManualPickDetailsAsync 再强校验一次
	const confirmCreateTask = async (manualSources?: { contentId: number; qty: number }[]) => {
		const useManual = !!manualSources?.length;
		await wmsWaveApi.issueByOrder(pendingOrderId.value, useManual ? undefined : strategyCode.value || undefined, useManual ? manualSources : undefined);
		ElMessage.success(useManual ? '出库任务已创建（手动指定库位），等待设备执行' : '出库任务已创建，等待设备执行');
		handleQuery();
	};

	// 作废：需要填写作废原因
	const voidOrder = async (row: any) => {
		const reason = await promptReason('作废出库订单', '请填写作废原因');
		if (!reason) return;
		await wmsOutboundOrderApi.void({ id: row.id, reason });
		ElMessage.success('作废成功');
		handleQuery();
	};
</script>
