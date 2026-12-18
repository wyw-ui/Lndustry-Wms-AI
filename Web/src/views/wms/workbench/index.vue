<template>
	<div class="wms-container wb-page">
		<!-- 顶部工具栏：仓库筛选 + 刷新（切换仓库后统计/图表/列表全部重新拉取） -->
		<el-card shadow="hover" class="card-tight">
			<div class="wb-toolbar">
				<span class="wb-toolbar-label">仓库：</span>
				<WmsRefSelect v-model="warehouseId" :api="wmsWarehouseApi" placeholder="全部仓库" width="220px" />
				<el-button type="primary" icon="ele-Refresh" @click="reload" v-auth="'wmsWorkbench:page'">刷新</el-button>
				<el-button type="success" plain icon="ele-DataLine" @click="go('/wms/workbench/rack3d')">立体库 3D 演示</el-button>
				<el-button type="warning" plain icon="ele-Monitor" @click="go('/wms/digitalTwin')">数字孪生调度台</el-button>
			</div>
		</el-card>

		<!-- ① 顶部统计卡：8 张带图标卡片，数值均来自 overview / charts 真实统计 -->
		<el-row :gutter="10" style="margin-top: 5px">
			<el-col v-for="card in statCards" :key="card.title" :xs="12" :sm="12" :md="8" :lg="6" :xl="6" style="margin-bottom: 10px">
				<el-card shadow="hover" class="wb-stat-card" @click="go(card.path)">
					<div class="wb-stat-main">
						<div class="wb-stat-text">
							<div class="wb-stat-value">
								{{ card.value }}<span class="wb-stat-unit">{{ card.unit }}</span>
							</div>
							<div class="wb-stat-title">{{ card.title }}</div>
							<div class="wb-stat-sub">{{ card.sub }}</div>
						</div>
						<div class="wb-stat-icon" :style="{ background: card.bg, color: card.color }">
							<el-icon :size="24"><component :is="card.icon" /></el-icon>
						</div>
					</div>
				</el-card>
			</el-col>
		</el-row>

		<!-- ② 快捷入口：常用单据/作业页一键跳转 -->
		<el-card shadow="hover" class="card-tight" style="margin-top: 5px">
			<template #header><span class="wb-card-title">快捷入口</span></template>
			<el-row :gutter="10">
				<el-col v-for="item in shortcuts" :key="item.title" :xs="6" :sm="6" :md="4" :lg="3" :xl="3" style="margin-bottom: 10px">
					<div class="wb-shortcut" @click="go(item.path)">
						<div class="wb-shortcut-icon" :style="{ background: item.bg, color: item.color }">
							<el-icon :size="24"><component :is="item.icon" /></el-icon>
						</div>
						<div class="wb-shortcut-title">{{ item.title }}</div>
					</div>
				</el-col>
			</el-row>
		</el-card>

		<!-- ③ 待审批 / 待执行任务：两个页签，列表只读，「查看」跳对应列表页处理（首页不跨模块写库） -->
		<el-card shadow="hover" class="card-tight" style="margin-top: 5px">
			<div class="wb-tabs-head">
				<el-tabs v-model="taskTab" @tab-change="loadTaskList">
					<el-tab-pane :label="`待处理业务单据 (${approveCount})`" name="approve" />
					<el-tab-pane :label="`待执行作业任务 (${taskTodoCount})`" name="todo" />
				</el-tabs>
			</div>
			<el-table :data="taskList" v-loading="taskLoading" border size="small" height="200">
				<el-table-column prop="orderNo" label="单号" min-width="180" align="center" show-overflow-tooltip />
				<el-table-column prop="title" label="类型 / 摘要" min-width="180" align="center" show-overflow-tooltip />
				<el-table-column prop="statusName" label="状态" width="120" align="center" show-overflow-tooltip />
				<el-table-column label="时间" width="160" align="center">
					<template #default="scope">{{ formatDateString(scope.row.time) }}</template>
				</el-table-column>
				<el-table-column label="操作" width="90" align="center" fixed="right">
					<template #default="scope">
						<el-button type="info" link size="small" @click="go(scope.row.path)">查看</el-button>
					</template>
				</el-table-column>
			</el-table>
		</el-card>

		<!-- ④ 图表区：月度出入库 / 库存占比 / 作业频次 / 上架拣货 -->
		<el-row :gutter="10" style="margin-top: 5px">
			<el-col :xs="24" :sm="24" :md="16" :lg="16" :xl="16" style="margin-bottom: 10px">
				<el-card shadow="hover" class="card-tight">
					<template #header><span class="wb-card-title">月度每日入库 / 出库单据量</span></template>
					<div class="wb-chart-legend"><span class="dot" style="background:#e6a23c" />出库<span class="dot" style="background:#409eff;margin-left:14px" />入库</div>
					<scEcharts height="260px" :option="inOutOption" />
				</el-card>
			</el-col>
			<el-col :xs="24" :sm="24" :md="8" :lg="8" :xl="8" style="margin-bottom: 10px">
				<el-card shadow="hover" class="card-tight">
					<template #header><span class="wb-card-title">库存状态占比</span></template>
					<scEcharts height="260px" :option="stockPieOption" />
				</el-card>
			</el-col>
		</el-row>
		<el-row :gutter="10">
			<el-col :xs="24" :sm="24" :md="12" :lg="12" :xl="12" style="margin-bottom: 10px">
				<el-card shadow="hover" class="card-tight">
					<template #header><span class="wb-card-title">月度作业类型频次</span></template>
					<scEcharts height="260px" :option="taskTypeOption" />
				</el-card>
			</el-col>
			<el-col :xs="24" :sm="24" :md="12" :lg="12" :xl="12" style="margin-bottom: 10px">
				<el-card shadow="hover" class="card-tight">
					<template #header><span class="wb-card-title">月度上架 / 拣货任务统计</span></template>
					<div class="wb-chart-legend"><span class="dot" style="background:#67c23a" />上架<span class="dot" style="background:#9b59b6;margin-left:14px" />拣货</div>
					<scEcharts height="260px" :option="taskDailyOption" />
				</el-card>
			</el-col>
		</el-row>
	</div>
</template>

<script lang="ts" setup name="wmsWorkbench">
// ============================================================================
// 工作台首页（参照原型仪表盘优化）
// 数据全部来自三个后端接口：overview（统计卡）+ charts（图表）+ recent（待审批/待执行列表）。
// 切换仓库后三块一起重载；图表用项目统一封装的 scEcharts（ECharts）。
// 注意：首页只读，待审批/待执行列表仅提供「查看」跳转到对应单据页处理，不在首页跨模块写库。
// ============================================================================
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import scEcharts from '/@/components/scEcharts/index.vue';
import WmsRefSelect from '../common/wmsRefSelect.vue';
import { formatDateString } from '/@/utils/formatTime';
import { wmsWorkbenchApi, wmsWarehouseApi, wmsTaskApi } from '/@/api/wms';

const router = useRouter();

// 仓库筛选：不选 = 全部仓库
const warehouseId = ref<number | undefined>();
const overview = ref<any>({});
const charts = ref<any>({});

// ---------- ① 顶部统计卡 ----------
// 指标口径：库位利用率=有货库位/总库位；待处理=待审核预约+待质检+待处理出库订单；
//          在途任务=待上架+进行中波次+待处理/执行中任务；本月出入库=月度每日出入库合计。
const approveCount = computed(
	() =>
		(overview.value.todo?.inboundReserve ?? 0) +
		(overview.value.todo?.outboundReserve ?? 0) +
		(overview.value.todo?.qcOrder ?? 0) +
		(overview.value.todo?.outboundOrder ?? 0)
);
const doingTaskCount = computed(
	() =>
		(overview.value.todo?.putawayTask ?? 0) +
		(overview.value.todo?.wave ?? 0) +
		(overview.value.todo?.taskWaiting ?? 0) +
		(overview.value.todo?.taskRunning ?? 0)
);
// 任务页签展示「待处理 + 执行中」（含设备已完成待回调），与下方列表过滤的状态集合一致
const taskTodoCount = computed(() => (overview.value.todo?.taskWaiting ?? 0) + (overview.value.todo?.taskRunning ?? 0));
const locationRate = computed(() => {
	const total = overview.value.stock?.locationTotal ?? 0;
	const used = overview.value.stock?.locationCount ?? 0;
	return total > 0 ? ((used / total) * 100).toFixed(1) : '0';
});
const monthIn = computed(() => (charts.value.dailyInOut ?? []).reduce((s: number, x: any) => s + (x.inCount ?? 0), 0));
const monthOut = computed(() => (charts.value.dailyInOut ?? []).reduce((s: number, x: any) => s + (x.outCount ?? 0), 0));

// 卡片配色：蓝/紫/橙/青/绿/粉/红/indigo
const statCards = computed(() => [
	{
		title: '总库位利用率', value: locationRate.value, unit: '%',
		sub: `总储位${overview.value.stock?.locationTotal ?? 0} | 已占用${overview.value.stock?.locationCount ?? 0} | 空闲${(overview.value.stock?.locationTotal ?? 0) - (overview.value.stock?.locationCount ?? 0)}`,
		icon: 'ele-OfficeBuilding', color: '#409eff', bg: '#ecf5ff', path: '/wms/basic/location',
	},
	{
		title: '待处理业务单据', value: approveCount.value, unit: '条',
		sub: `入库预约${overview.value.todo?.inboundReserve ?? 0} | 出库预约${overview.value.todo?.outboundReserve ?? 0} | 待质检${overview.value.todo?.qcOrder ?? 0} | 待处理出库${overview.value.todo?.outboundOrder ?? 0}`,
		icon: 'ele-Document', color: '#9b59b6', bg: '#f4ecff', path: '/wms/outbound/order',
	},
	{
		title: '在途 / 待下发作业任务', value: doingTaskCount.value, unit: '条',
		sub: `待上架${overview.value.todo?.putawayTask ?? 0} | 进行中波次${overview.value.todo?.wave ?? 0} | 待处理任务${overview.value.todo?.taskWaiting ?? 0} | 执行中${overview.value.todo?.taskRunning ?? 0}`,
		icon: 'ele-Van', color: '#e6a23c', bg: '#fdf6ec', path: '/wms/workbench/task',
	},
	{
		title: '今日入库', value: overview.value.today?.inCount ?? 0, unit: '单',
		sub: `入库数量 ${overview.value.today?.inQty ?? 0}`,
		icon: 'ele-Bottom', color: '#13ce66', bg: '#f0f9eb', path: '/wms/inbound/order',
	},
	{
		title: '今日出库', value: overview.value.today?.outCount ?? 0, unit: '单',
		sub: `出库数量 ${overview.value.today?.outQty ?? 0}`,
		icon: 'ele-Top', color: '#17a2b8', bg: '#ecf9fb', path: '/wms/outbound/order',
	},
	{
		title: '在库物料种类', value: overview.value.stock?.skuCount ?? 0, unit: '种',
		sub: `库存总数 ${overview.value.stock?.totalQty ?? 0}`,
		icon: 'ele-Box', color: '#f56c6c', bg: '#fef0f0', path: '/wms/stock/inventory',
	},
	{
		title: '本月出入库单据', value: monthIn.value + monthOut.value, unit: '张',
		sub: `入库 ${monthIn.value} | 出库 ${monthOut.value}`,
		icon: 'ele-TrendCharts', color: '#409eff', bg: '#ecf5ff', path: '/wms/stock/history',
	},
	{
		title: '冻结库存', value: overview.value.stock?.frozenQty ?? 0, unit: '件',
		sub: `可用库存 ${overview.value.stock?.availableQty ?? 0}`,
		icon: 'ele-Lock', color: '#e6a23c', bg: '#fdf6ec', path: '/wms/stock/inventory',
	},
]);

// ---------- ② 快捷入口 ----------
const shortcuts = [
	{ title: '入库预约', icon: 'ele-DocumentAdd', color: '#409eff', bg: '#ecf5ff', path: '/wms/inbound/reserve' },
	{ title: '入库单', icon: 'ele-Bottom', color: '#67c23a', bg: '#f0f9eb', path: '/wms/inbound/order' },
	{ title: '质检管理', icon: 'ele-Stamp', color: '#9b59b6', bg: '#f4ecff', path: '/wms/inbound/qc' },
	{ title: '上架任务', icon: 'ele-FolderAdd', color: '#e6a23c', bg: '#fdf6ec', path: '/wms/inbound/putaway' },
	{ title: '出库预约', icon: 'ele-Tickets', color: '#409eff', bg: '#ecf5ff', path: '/wms/outbound/reserve' },
	{ title: '出库订单', icon: 'ele-Top', color: '#f56c6c', bg: '#fef0f0', path: '/wms/outbound/order' },
	{ title: '库存盘点', icon: 'ele-List', color: '#17a2b8', bg: '#ecf9fb', path: '/wms/stock/check' },
	{ title: '任务中心', icon: 'ele-Monitor', color: '#e6a23c', bg: '#fdf6ec', path: '/wms/workbench/task' },
];

// ---------- ③ 待处理业务单据 / 待执行任务列表 ----------
const taskTab = ref('approve');
const taskList = ref<any[]>([]);
const taskLoading = ref(false);

// 待办单据类型 → 列表路由（后端返回 type 与概览待办计数四类口径一致）
const todoPath: Record<string, string> = {
	inboundReserve: '/wms/inbound/reserve',
	outboundReserve: '/wms/outbound/reserve',
	qcOrder: '/wms/inbound/qc',
	outboundOrder: '/wms/outbound/order',
};
// 任务状态文案（与任务中心 WmsTaskStatusEnum 一致：0待定 1待处理 2执行中 3设备已完成 5设备失败 6操作失败待处理 7重新执行）
const taskStatusName: Record<number, string> = {
	0: '待定', 1: '待处理', 2: '执行中', 3: '设备已完成', 5: '设备失败', 6: '操作失败待处理', 7: '重新执行',
};
// 任务类型文案（5入库上架 6出库拣货 7移库）
const taskTypeName: Record<number, string> = { 5: '入库上架', 6: '出库拣货', 7: '移库' };

// 加载页签列表：
// ①「待处理业务单据」与概览卡片同一口径：入库预约/出库预约/质检单/出库订单四类待处理单据；
// ②「待执行作业任务」显示任务中心真正待执行任务（待定/待处理/重新执行/执行中/设备已完成），
//    不再用出库单占位——页签名与内容一致，且走只读分页接口。
const loadTaskList = async () => {
	taskLoading.value = true;
	try {
		if (taskTab.value === 'approve') {
			const res = await wmsWorkbenchApi.getTodo({ warehouseId: warehouseId.value, size: 8 });
			const rows = res.data?.result ?? [];
			taskList.value = rows.map((r: any) => ({ ...r, path: todoPath[r.type] ?? '/wms/inbound/reserve' }));
			return;
		}

		const res = await wmsTaskApi.getPage({
			page: 1,
			pageSize: 100,
			warehouseId: warehouseId.value,
			orderType: undefined,
			keyword: '',
		});
		const items: any[] = res.data?.result?.items ?? [];
		// 后端仅支持单状态过滤，这里取最近 100 条后在前端筛出待执行状态，
		// 按「待处理优先」排序后取前 8 条展示（避免出现最近 8 条全是已完成任务导致列表空白）
		const pendingOrder: Record<number, number> = { 1: 0, 0: 1, 7: 2, 2: 3, 3: 4 };
		taskList.value = items
			.filter((r: any) => r.status in pendingOrder)
			.sort((a: any, b: any) => pendingOrder[a.status] - pendingOrder[b.status])
			.slice(0, 8)
			.map((r: any) => ({
				orderNo: r.taskNo,
				title: `${taskTypeName[r.orderType] ?? '作业任务'}${r.sourceLocationCode ? ' · ' + r.sourceLocationCode : ''}${r.targetLocationCode ? ' → ' + r.targetLocationCode : ''}`,
				statusName: taskStatusName[r.status] ?? String(r.status ?? ''),
				time: r.createTime ?? r.finishTime,
				path: '/wms/workbench/task',
			}));
	} finally {
		taskLoading.value = false;
	}
};

// ---------- ④ 图表配置 ----------
const inOutOption = computed(() => {
	const rows = charts.value.dailyInOut ?? [];
	return {
		tooltip: { trigger: 'axis' },
		legend: { show: false },
		grid: { left: 45, right: 12, top: 16, bottom: 28 },
		xAxis: { type: 'category', data: rows.map((x: any) => x.day) },
		yAxis: { type: 'value', minInterval: 1 },
		series: [
			{ name: '出库', type: 'bar', barMaxWidth: 14, itemStyle: { color: '#e6a23c', borderRadius: [3, 3, 0, 0] }, data: rows.map((x: any) => x.outCount) },
			{ name: '入库', type: 'bar', barMaxWidth: 14, itemStyle: { color: '#409eff', borderRadius: [3, 3, 0, 0] }, data: rows.map((x: any) => x.inCount) },
		],
	};
});

const stockPieOption = computed(() => {
	const p = charts.value.stockPie ?? {};
	const data = [
		{ name: '正常可用', value: Number(p.normal ?? 0), itemStyle: { color: '#67c23a' } },
		{ name: '订单锁定', value: Number(p.locked ?? 0), itemStyle: { color: '#409eff' } },
		{ name: '冻结库存', value: Number(p.frozen ?? 0), itemStyle: { color: '#e6a23c' } },
		{ name: '不良冻结', value: Number(p.defective ?? 0), itemStyle: { color: '#f56c6c' } },
	].filter((x) => x.value > 0);
	return {
		tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
		legend: { orient: 'vertical', right: 8, top: 'middle', textStyle: { fontSize: 12 } },
		series: [
			{
				name: '库存状态', type: 'pie', radius: ['45%', '68%'], center: ['36%', '50%'],
				avoidLabelOverlap: false, label: { show: false },
				itemStyle: { borderColor: '#fff', borderWidth: 2 },
				data: data.length ? data : [{ name: '暂无库存', value: 1, itemStyle: { color: '#dcdfe6' } }],
			},
		],
	};
});

const taskTypeOption = computed(() => {
	const t = charts.value.taskTypes ?? {};
	return {
		tooltip: { trigger: 'item' },
		radar: {
			indicator: [
				{ name: '入库上架', max: Math.max(t.inbound ?? 0, 1) },
				{ name: '出库拣货', max: Math.max(t.outbound ?? 0, 1) },
				{ name: '移库', max: Math.max(t.move ?? 0, 1) },
				{ name: '盘库', max: Math.max(t.check ?? 0, 1) },
			],
		},
		series: [
			{
				type: 'radar', areaStyle: { color: 'rgba(155,89,182,0.25)' },
				lineStyle: { color: '#9b59b6' }, itemStyle: { color: '#9b59b6' },
				data: [{ value: [t.inbound ?? 0, t.outbound ?? 0, t.move ?? 0, t.check ?? 0], name: '作业次数' }],
			},
		],
	};
});

const taskDailyOption = computed(() => {
	const rows = charts.value.taskDaily ?? [];
	return {
		tooltip: { trigger: 'axis' },
		legend: { show: false },
		grid: { left: 45, right: 12, top: 16, bottom: 28 },
		xAxis: { type: 'category', data: rows.map((x: any) => x.day) },
		yAxis: { type: 'value', minInterval: 1 },
		series: [
			{ name: '上架', type: 'bar', barMaxWidth: 14, itemStyle: { color: '#67c23a', borderRadius: [3, 3, 0, 0] }, data: rows.map((x: any) => x.putaway) },
			{ name: '拣货', type: 'bar', barMaxWidth: 14, itemStyle: { color: '#9b59b6', borderRadius: [3, 3, 0, 0] }, data: rows.map((x: any) => x.pick) },
		],
	};
});

// ---------- 数据加载 ----------
const loadOverview = async () => {
	const res = await wmsWorkbenchApi.getOverview(warehouseId.value);
	overview.value = res.data?.result ?? {};
};
const loadCharts = async () => {
	const res = await wmsWorkbenchApi.getCharts(warehouseId.value);
	charts.value = res.data?.result ?? {};
};
const reload = () => {
	loadOverview();
	loadCharts();
	loadTaskList();
};
const go = (path: string) => router.push({ path });

watch(warehouseId, () => reload());
onMounted(() => reload());
</script>

<style scoped lang="scss">
.wb-page {
	padding-bottom: 10px;
}
.wb-toolbar {
	display: flex;
	align-items: center;
	gap: 8px;
}
.wb-toolbar-label {
	font-size: 13px;
	color: var(--el-text-color-secondary);
}
.wb-card-title {
	font-weight: 600;
	font-size: 14px;
}
.wb-stat-card {
	cursor: pointer;
	transition: transform 0.15s;
	&:hover {
		transform: translateY(-2px);
	}
}
.wb-stat-main {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.wb-stat-text {
	min-width: 0;
}
.wb-stat-value {
	font-size: 26px;
	font-weight: 700;
	line-height: 1.2;
	color: var(--el-text-color-primary);
}
.wb-stat-unit {
	font-size: 13px;
	font-weight: 500;
	margin-left: 2px;
	color: var(--el-text-color-regular);
}
.wb-stat-title {
	margin-top: 4px;
	font-size: 13px;
	font-weight: 600;
	color: var(--el-text-color-primary);
}
.wb-stat-sub {
	margin-top: 3px;
	font-size: 11px;
	color: var(--el-text-color-secondary);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.wb-stat-icon {
	flex: 0 0 auto;
	width: 48px;
	height: 48px;
	border-radius: 12px;
	display: flex;
	align-items: center;
	justify-content: center;
}
.wb-shortcut {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 6px;
	padding: 10px 0;
	border-radius: 8px;
	cursor: pointer;
	transition: background 0.15s;
	&:hover {
		background: var(--el-fill-color-light);
	}
}
.wb-shortcut-icon {
	width: 52px;
	height: 52px;
	border-radius: 14px;
	display: flex;
	align-items: center;
	justify-content: center;
}
.wb-shortcut-title {
	font-size: 12px;
	color: var(--el-text-color-regular);
}
.wb-tabs-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	:deep(.el-tabs) {
		flex: 1;
	}
	:deep(.el-tabs__header) {
		margin-bottom: 6px;
	}
}
.wb-chart-legend {
	text-align: center;
	font-size: 12px;
	color: var(--el-text-color-secondary);
	margin-bottom: 2px;
}
.dot {
	display: inline-block;
	width: 9px;
	height: 9px;
	border-radius: 50%;
	margin-right: 4px;
	vertical-align: middle;
}
</style>
