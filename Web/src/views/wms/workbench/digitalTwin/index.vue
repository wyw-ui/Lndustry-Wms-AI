<template>
	<div class="screen">
		<!-- 顶部标题栏 -->
		<header class="screen-head">
			<div class="screen-head__side">
				<span class="screen-head__chip">WMS · AI</span>
				<span class="screen-head__tag">数字孪生 · 软件仿真</span>
			</div>
			<div class="screen-head__title">
				<span class="screen-head__glow"></span>
				数字孪生智慧仓储管理平台
			</div>
			<div class="screen-head__side screen-head__side--right">
				<span class="screen-head__mode" :class="{ 'is-replay': schedule.length > 0 }">{{ schedule.length ? '仿真回放' : '实时联动' }}</span>
				<span class="screen-head__time">{{ clock }}</span>
			</div>
		</header>

		<div class="screen-body">
			<!-- 左侧 HUD -->
			<aside class="hud hud--left">
				<div class="hud-panel hud-panel--gauge">
					<div class="hud-panel__title">库容总览</div>
					<div class="gauge">
						<svg viewBox="0 0 120 120" class="gauge__svg">
							<defs>
								<linearGradient id="twinGauge" x1="0" y1="0" x2="1" y2="1">
									<stop offset="0%" stop-color="#2a9fe6" />
									<stop offset="55%" stop-color="#4fd6ff" />
									<stop offset="100%" stop-color="#9df5d0" />
								</linearGradient>
							</defs>
							<circle cx="60" cy="60" r="58" pathLength="60" stroke-dasharray="1 1.5" class="gauge__ticks" />
							<circle cx="60" cy="60" r="50" class="gauge__track" />
							<circle cx="60" cy="60" r="50" class="gauge__value" :stroke-dasharray="`${occupancyPct * 3.14} 314`" />
						</svg>
						<div class="gauge__center">
							<b>{{ occupancyPct }}<small>%</small></b>
							<span>库位占用率</span>
						</div>
					</div>
					<div class="gauge__legend">
						<div class="gauge__stat"><span>已用</span><b>{{ usedCells }}</b></div>
						<div class="gauge__stat"><span>空闲</span><b>{{ totalCells - usedCells }}</b></div>
						<div class="gauge__stat"><span>总数</span><b>{{ totalCells }}</b></div>
					</div>
				</div>

				<div class="hud-panel">
					<div class="hud-panel__title">主要设备</div>
					<div class="device-grid">
						<div class="device-item"><span class="device-item__ico">▤</span><div class="device-item__meta"><b>{{ stackerCount }}</b><small>堆垛机</small></div></div>
						<div class="device-item"><span class="device-item__ico">▦</span><div class="device-item__meta"><b>{{ agvCount }}</b><small>AGV</small></div></div>
						<div class="device-item"><span class="device-item__ico">⇉</span><div class="device-item__meta"><b>{{ aisleCount }}</b><small>巷道</small></div></div>
						<div class="device-item"><span class="device-item__ico">▧</span><div class="device-item__meta"><b>{{ zoneCount }}</b><small>库区</small></div></div>
					</div>
				</div>

				<div class="hud-panel">
					<div class="hud-panel__title">库位类型分布</div>
					<div v-for="(c, i) in categories" :key="c.code" class="category-card">
						<span class="category-card__no">0{{ i + 1 }}</span>
						<div class="category-card__main">
							<div class="category-card__row">
								<b>{{ c.code }}</b>
								<span class="category-card__state" :class="c.stateClass">{{ c.state }}</span>
							</div>
							<small>{{ c.name }} · {{ c.count }} 库位</small>
							<div class="category-card__bar"><i :style="{ width: c.pct + '%' }"></i></div>
						</div>
					</div>
					<div v-if="!categories.length" class="hud-hint">加载真实库位后显示</div>
				</div>

				<div class="hud-panel hud-panel--chart">
					<div class="hud-panel__title">库位状态分布</div>
					<div class="mini-bars">
						<div v-for="s in cellStatusStats" :key="s.name" class="mini-bar">
							<span class="mini-bar__label" :title="s.name">{{ s.name }}</span>
							<div class="mini-bar__track"><div class="mini-bar__fill" :style="{ width: s.pct + '%' }"></div></div>
							<span class="mini-bar__num">{{ s.count }}<em>{{ s.pct }}%</em></span>
						</div>
					</div>
					<div v-if="!cellStatusStats.length" class="hud-hint">加载真实库位后显示</div>
				</div>
			</aside>

			<!-- 中间 3D 场景 -->
			<main class="screen-center">
				<div ref="sceneHost" class="twin-scene"></div>

				<!-- 场景内浮动标签 -->
				<div class="scene-float scene-float--tl">
					<span class="scene-float__dot"></span>
					实时 3D · {{ snapshot?.warehouseName || '全部仓库' }}
					<span class="scene-float__src">布局=真实快照</span>
				</div>
				<div class="scene-float scene-float--tr">
					<span class="scene-float__dot scene-float__dot--amber"></span>
					{{ schedule.length ? '软件仿真回放' : '实时联动' }} · 不写入 WMS
					<span class="scene-float__src">信号={{ signals ? sourceText(signals.source) : '未读取' }}</span>
				</div>

				<!-- 选中库位信息卡 -->
				<div v-if="activeCell" class="cell-card">
					<div class="cell-card__title">
						<span>库位 {{ activeCell.code }}</span>
						<button class="cell-card__close" @click="activeCell = null">✕</button>
					</div>
					<div class="cell-card__row"><span>所在巷道</span><b>{{ activeCell.aisleName }}</b></div>
					<div class="cell-card__row"><span>排/列/层</span><b>{{ activeCell.rowNo }} / {{ activeCell.colNo }} / {{ activeCell.layerNo }}</b></div>
					<div class="cell-card__row"><span>状态</span><b class="cell-card__status">{{ activeCell.status }}</b></div>
					<div class="cell-card__row"><span>托盘</span><b>{{ activeCell.hasPallet ? activeCell.palletCode : '空' }}</b></div>
				</div>

				<!-- 底部视角切换 + 时间轴 -->
				<div class="screen-bottom">
					<div class="screen-nav">
						<button v-for="v in screenViews" :key="v.key" :class="['screen-nav__btn', { 'is-active': screenView === v.key }]" @click="switchView(v.key)">
							<span class="screen-nav__ico">{{ v.icon }}</span>{{ v.label }}
						</button>
					</div>
					<div class="twin-timeline">
						<span class="twin-timeline-label">仿真时刻</span>
						<el-button size="small" @click="togglePlay">{{ playing ? '暂停' : '播放' }}</el-button>
						<el-slider v-model="currentMinute" :min="0" :max="maxMinute" :step="0.1" :show-tooltip="false" class="twin-slider" />
						<span class="twin-timeline-value">{{ currentMinute.toFixed(1) }}′ / {{ maxMinute.toFixed(1) }}′</span>
						<el-button size="small" type="primary" :loading="running" @click="runSimulation">运行调度仿真</el-button>
						<el-button size="small" :disabled="!schedule.length" @click="backToLive">实时联动</el-button>
					</div>
				</div>
			</main>

			<!-- 右侧 HUD -->
			<aside class="hud hud--right">
				<div class="hud-panel">
					<div class="hud-panel__title">出入库信息</div>
					<div class="info-table">
						<div class="info-table__head"><span>单号</span><span>设备</span><span>类型</span></div>
						<div v-for="(row, i) in infoRows" :key="i" class="info-table__row">
							<span class="info-table__no" :title="row.no">{{ row.no }}</span>
							<span>{{ row.device }}</span>
							<span><em :class="['info-table__pill', row.cls]">{{ row.type }}</em></span>
						</div>
						<div v-if="!infoRows.length" class="hud-hint">运行仿真后显示调度单</div>
					</div>
				</div>

				<div class="hud-panel hud-panel--chart">
					<div class="hud-panel__title">调度任务耗时</div>
					<div ref="barChartDom" class="chart"></div>
				</div>

				<div class="hud-panel hud-panel--chart">
					<div class="hud-panel__title">设备等待分布</div>
					<div ref="lineChartDom" class="chart"></div>
				</div>

				<!-- 仿真控制折叠 -->
				<div class="hud-panel hud-panel--ctrl">
					<div class="hud-panel__title hud-panel__title--click" @click="ctrlOpen = !ctrlOpen">
						<span>仿真控制台</span>
						<span class="hud-panel__toggle">{{ ctrlOpen ? '收起 ▴' : '展开 ▾' }}</span>
					</div>
					<div v-show="ctrlOpen" class="ctrl-body">
						<div class="ctrl-row"><label>波次策略</label><el-select v-model="cfg.wave_strategy" size="small" class="ctrl-full" popper-class="twin-popper"><el-option v-for="s in waveStrategies" :key="s" :label="s" :value="s" /></el-select></div>
						<div class="ctrl-row"><label>路径策略</label><el-select v-model="cfg.routing_strategy" size="small" class="ctrl-full" popper-class="twin-popper"><el-option v-for="s in routingStrategies" :key="s" :label="s" :value="s" /></el-select></div>
						<div class="ctrl-row"><label>虚拟 AGV：{{ cfg.virtual_agv_count }} 台</label><el-slider v-model="cfg.virtual_agv_count" :min="0" :max="10" :step="1" /></div>
						<el-tabs v-model="activeTab" class="ctrl-tabs">
							<el-tab-pane label="仿真对比" name="compare">
								<div class="ctrl-sub">反事实对比 <span>软件仿真 · 换策略看差异</span></div>
								<el-button size="small" class="ctrl-full" :loading="compareRunning" @click="runCompare">运行策略对比</el-button>
								<div v-for="(r, i) in compareRows" :key="i" class="ctrl-kv">
									<span>{{ r.label }}</span><b>{{ r.baseline }} → {{ r.candidate }} <em :class="r.delta.startsWith('-') ? 'good' : ''">{{ r.delta }}</em></b>
								</div>
								<div v-if="simCompare?.comparison?.data_source" class="ctrl-source">来源：{{ sourceText(simCompare.comparison.data_source) }}</div>
								<div class="ctrl-sub">历史回放 <span>进程内 · 重启清空</span></div>
								<el-button size="small" class="ctrl-full" @click="loadSimHistory">刷新历史</el-button>
								<div v-for="h in simHistory" :key="h.run_id" class="ctrl-hist" @click="replaySimulation(h.run_id)">
									<span>{{ h.kind === 'compare' ? '策略对比' : '单场景' }} · {{ h.run_id }}</span>
									<em>回放 ›</em>
								</div>
								<div v-if="!simHistory.length" class="ctrl-hint">运行仿真或对比后生成可回放记录</div>
							</el-tab-pane>
							<el-tab-pane label="MAPF" name="mapf">
								<el-button size="small" class="ctrl-full" :loading="mapfRunning" @click="runMapf">规划无冲突路径</el-button>
								<div class="ctrl-hint">适用边界：仅同层平面 AGV 调度；多层立库跨层（提升机接力）场景需现场评估投影冲突，平面去重可能合并不同层目标</div>
								<div v-if="mapf?.ok" class="ctrl-kv"><span>完工步数</span><b>{{ mapf.makespan }}</b></div>
								<div v-if="mapf?.ok" class="ctrl-kv"><span>拥堵格</span><b>{{ mapf.congested_cells }}</b></div>
								<div v-if="mapf" class="ctrl-source">来源：{{ sourceText(mapf.data_source) }}</div>
							</el-tab-pane>
							<el-tab-pane label="联合建模" name="jobasrp">
								<el-button size="small" class="ctrl-full" :loading="jobasrpRunning" @click="runJobasrp">运行联合优化</el-button>
								<div v-if="jobasrp?.ok" class="ctrl-kv"><span>批次</span><b>{{ jobasrp.batch_count }}</b></div>
								<div v-if="jobasrp?.ok" class="ctrl-kv"><span>改善</span><b>{{ jobasrp.improvement_pct }}%</b></div>
							</el-tab-pane>
							<el-tab-pane label="硬件接口" name="hardware">
								<el-button size="small" class="ctrl-full" @click="loadSignals">读取设备信号</el-button>
								<div v-if="signals" class="ctrl-kv"><span>来源</span><b>{{ sourceText(signals.source) }}</b></div>
								<div class="ctrl-row"><el-input v-model="agvCmd.agv_id" size="small" placeholder="AGV-1" /></div>
								<div class="ctrl-row ctrl-row--pair">
									<el-button size="small" @click="agvAction('assign')">下发任务</el-button>
									<el-button size="small" @click="agvAction('status')">查状态</el-button>
								</div>
								<div class="ctrl-sub">设备动作接口 <span>仿真映射 · 后期对接 PLC</span></div>
								<div class="ctrl-actions">
									<el-button size="small" :class="{ 'is-on': simAct.robotHeld }" @click="deviceAction('robot')">{{ simAct.robotHeld ? '机械手恢复' : '机械手暂停' }}</el-button>
									<el-button size="small" :class="{ 'is-on': simAct.inboundStopped }" @click="deviceAction('inbound')">{{ simAct.inboundStopped ? '入库线运行' : '入库线停止' }}</el-button>
									<el-button size="small" :class="{ 'is-on': simAct.outboundStopped }" @click="deviceAction('outbound')">{{ simAct.outboundStopped ? '出库线运行' : '出库线停止' }}</el-button>
									<el-button size="small" :class="{ 'is-on': simAct.agvPaused }" @click="deviceAction('agv')">{{ simAct.agvPaused ? 'AGV 恢复' : 'AGV 暂停' }}</el-button>
									<el-button size="small" @click="deviceAction('inspect')">检验台放行</el-button>
								</div>
							</el-tab-pane>
							<el-tab-pane label="视觉核验" name="vision">
								<div class="ctrl-sub">视觉识别 <span>样例验证 · 非现场摄像头</span></div>
								<div class="ctrl-row"><label>场景</label><el-select v-model="visionScene" size="small" class="ctrl-full" popper-class="twin-popper">
									<el-option label="拣选 picking" value="picking" />
									<el-option label="码垛 palletizing" value="palletizing" />
									<el-option label="盘点 inventory" value="inventory" />
								</el-select></div>
								<div class="ctrl-row"><label>样例图</label><el-select v-model="visionImage" size="small" class="ctrl-full" popper-class="twin-popper">
									<el-option label="收货单样例" value="samples/twin/receipt.png" />
									<el-option label="发货单样例" value="samples/twin/shipment.png" />
									<el-option label="发票样例" value="samples/twin/invoice.png" />
								</el-select></div>
								<el-button size="small" class="ctrl-full" :loading="visionRunning" @click="runVision">识别样例图</el-button>
								<div v-if="visionResult" class="ctrl-source">来源：{{ sourceText(visionResult.source) }} · {{ visionResult.recognized ? '已识别' : '链路验证' }}</div>
								<div v-if="visionResult?.note" class="ctrl-hint">{{ visionResult.note }}</div>
								<div v-if="visionOcrText" class="ctrl-code">{{ visionOcrText }}</div>
								<div v-for="(v, k) in visionFields" :key="k" class="ctrl-kv"><span>{{ k }}</span><b>{{ Array.isArray(v) ? v.join('、') || '—' : v }}</b></div>
							</el-tab-pane>
							<el-tab-pane label="单据核对" name="ocr">
								<div class="ctrl-sub">三单交叉校验 <span>OCR 样例 · 不写 WMS</span></div>
								<div class="ctrl-kv"><span>OCR 引擎</span><b>{{ ocrStatus?.engine || '未读取' }}</b></div>
								<el-button size="small" class="ctrl-full" @click="loadOcrStatus">检查引擎</el-button>
								<el-button size="small" class="ctrl-full" :loading="ocrRunning" @click="runOcrReconcile">核对样例三单</el-button>
								<div v-if="ocrResult?.summary" class="ctrl-kv"><span>阻断差异</span><b>{{ ocrResult.summary.blocking_count ?? '—' }}</b></div>
								<div v-for="(r, i) in ocrRows" :key="i" class="ctrl-kv"><span>{{ r.field }}</span><b>{{ r.level }} · {{ r.detail }}</b></div>
								<div v-if="ocrResult" class="ctrl-hint">差异只入审计建议供人工审批，不自动写 WMS 业务表</div>
							</el-tab-pane>
							<el-tab-pane label="ROI 看板" name="roi">
								<div class="ctrl-sub">收益分析 <span>真实审计库 · 基线分口径</span></div>
								<el-button size="small" class="ctrl-full" :loading="roiRunning" @click="loadRoi">加载 ROI 看板</el-button>
								<div v-for="(r, i) in roiMetrics" :key="i" class="ctrl-kv"><span>{{ r.label }}</span><b>{{ r.value }}</b></div>
								<div class="ctrl-sub">不可得指标 <span>无基线则明确为空</span></div>
								<div v-for="(u, i) in roiUnavailable" :key="i" class="ctrl-hint" :title="u.reason">{{ u.metric }}：暂无数据</div>
								<div class="ctrl-source">成对基线 {{ roi?.data_source?.baseline_pair_count ?? 0 }} 条 · 仅 real_execution 计入真实收益</div>
							</el-tab-pane>
						</el-tabs>
					</div>
				</div>
			</aside>
		</div>

		<div v-if="error" class="screen-error">{{ error }}</div>
	</div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import * as echarts from 'echarts';
import { wmsBoard3DApi } from '/@/api/wms';
import aiApi from '/@/api/wms/ai';
import type { Board3DCell, Board3DState } from '../rack3d/types';
import { TwinScene, type TwinScheduleItem, type TwinMapfResult } from './twinScene';

const screenViews = [
	{ key: 'overview', label: '仓储总览', icon: '◎' },
	{ key: 'station', label: '码垛工位', icon: '◉' },
	{ key: 'manage', label: '智慧管理', icon: '▦' },
	{ key: 'safety', label: '安全运维', icon: '◈' },
];
const screenView = ref('overview');
const clock = ref('');
let clockTimer: number | undefined;

const waveStrategies = ref<string[]>(['AUTO', 'SKU', 'CATEGORY', 'PRIORITY', 'SAVINGS', 'SEED']);
const routingStrategies = ref<string[]>(['NEAREST', 'S_SHAPE', 'RETURN']);
const cfg = ref({ wave_strategy: 'AUTO', routing_strategy: 'NEAREST', virtual_agv_count: 4, meters_per_grid: 0 });
const mapfCfg = ref({ agv_count: 4, algorithm: 'prioritized' });
const jobasrpCfg = ref({ max_batch_size: 4, switch_cost: 2 });
const activeTab = ref('mapf');
const viewPreset = ref('overview');
const ctrlOpen = ref(false);
const simAct = ref({ robotHeld: false, inboundStopped: false, outboundStopped: false, agvPaused: false });

const warehouseId = ref<number | undefined>(undefined);
const warehouses = ref<Array<{ id: number; name: string }>>([]);
const snapshot = ref<Board3DState | null>(null);
const result = ref<any>(null);
const schedule = computed<TwinScheduleItem[]>(() => result.value?.schedule ?? []);
const currentMinute = ref(0);
const maxMinute = computed(() => Math.max(1, ...schedule.value.map((item) => item.finish_minute)));
const playing = ref(false);
const playSpeed = ref(1);
const running = ref(false);
const error = ref('');
const activeCell = ref<any>(null);

const mapf = ref<TwinMapfResult | null>(null);
const mapfRunning = ref(false);
const jobasrp = ref<any>(null);
const jobasrpRunning = ref(false);
const signals = ref<any>(null);
const agvCmd = ref({ agv_id: 'AGV-1', target: '', task_no: '' });

// ===== 全量接入：仿真对比/历史回放、视觉样例、单据OCR核对、ROI 看板 =====
// 所有结果都带 data_source，明确区分「真实审计 / 软件仿真 / 样例验证」。
const simHistory = ref<any[]>([]);
const simCompare = ref<any>(null);
const compareRunning = ref(false);
const replayRunId = ref('');
const visionScene = ref('picking');
const visionImage = ref('samples/twin/receipt.png');
const visionResult = ref<any>(null);
const visionRunning = ref(false);
const ocrStatus = ref<any>(null);
const ocrResult = ref<any>(null);
const ocrRunning = ref(false);
const roi = ref<any>(null);
const roiBaselines = ref<any[]>([]);
const roiRunning = ref(false);

const sceneHost = ref<HTMLElement | null>(null);
const barChartDom = ref<HTMLElement | null>(null);
const lineChartDom = ref<HTMLElement | null>(null);
let scene: TwinScene | null = null;
let playTimer: number | undefined;
let barChart: echarts.ECharts | null = null;
let lineChart: echarts.ECharts | null = null;

// ===== 大屏 HUD 数据（全部来自真实快照 / 仿真，不编造） =====
const totalCells = computed(() => snapshot.value?.cells?.length ?? 0);
const usedCells = computed(() => snapshot.value?.cells?.filter((c) => c.hasPallet).length ?? 0);
const occupancyPct = computed(() => totalCells.value ? Math.round((usedCells.value / totalCells.value) * 100) : 0);
const stackerCount = computed(() => new Set(snapshot.value?.aisles?.map((a) => a.stackerCode || String(a.stackerDeviceId)).filter(Boolean)).size);
const agvCount = computed(() => new Set(schedule.value.map((s) => s.agv_id).filter(Boolean)).size || cfg.value.virtual_agv_count);
const aisleCount = computed(() => snapshot.value?.aisles?.length ?? 0);
const zoneCount = computed(() => warehouses.value.length || 1);
const categories = computed(() => {
	const cells = snapshot.value?.cells ?? [];
	const groups = new Map<string, { code: string; name: string; count: number }>();
	for (const cell of cells) {
		const code = cell.locationType || '库位';
		const g = groups.get(code) || { code, name: code, count: 0 };
		g.count++;
		groups.set(code, g);
	}
	return [...groups.values()].sort((a, b) => b.count - a.count).slice(0, 4).map((g) => ({
		...g,
		pct: totalCells.value ? Math.max(3, Math.round((g.count / totalCells.value) * 100)) : 0,
		state: g.count > 0 ? '正常' : '空闲',
		stateClass: 'ok',
	}));
});
const cellStatusStats = computed(() => {
	const cells = snapshot.value?.cells ?? [];
	const map = new Map<string, number>();
	for (const c of cells) map.set(c.status || '未知', (map.get(c.status || '未知') ?? 0) + 1);
	return [...map.entries()].slice(0, 5).map(([name, count]) => ({ name, count, pct: totalCells.value ? Math.round((count / totalCells.value) * 100) : 0 }));
});
const infoRows = computed(() => schedule.value.slice(0, 9).map((s) => ({
	no: s.wave_no,
	device: s.device_code || '—',
	type: currentMinute.value < s.finish_minute ? '出库' : '完成',
	cls: currentMinute.value < s.finish_minute ? 'is-run' : 'is-done',
})));

/** ROI 可用指标（真实审计 / 真实基线收益，值为 null 的不展示） */
const roiMetrics = computed(() => {
	const a = roi.value?.available ?? {};
	const rows: Array<{ label: string; value: string; source: string }> = [
		{ label: '建议总数', value: a.total_suggestions != null ? String(a.total_suggestions) : '—', source: '真实审计库' },
		{ label: '真实已执行', value: a.executed_count != null ? String(a.executed_count) : '—', source: '真实审计库' },
		{ label: '审计留痕(未写库)', value: roi.value?.data_source?.audit_only_executed_rows != null ? String(roi.value.data_source.audit_only_executed_rows) : '—', source: '审计状态，不计入真实执行' },
		{ label: '执行率', value: a.execution_rate != null ? `${(Number(a.execution_rate) * 100).toFixed(1)}%` : '—', source: '真实审计库' },
		{ label: '高风险缺货物料', value: a.high_risk_stockout_skus != null ? String(a.high_risk_stockout_skus) : '—', source: '真实审计库' },
	];
	// 只有 real_execution 成对基线才计入真实收益；仿真收益单独列出
	if (a.real_execution_saving_pct && Object.keys(a.real_execution_saving_pct).length) {
		for (const [k, v] of Object.entries(a.real_execution_saving_pct)) {
			rows.push({ label: `真实收益·${k}`, value: `${v}%`, source: '真实执行基线' });
		}
	}
	if (a.simulation_saving_pct && Object.keys(a.simulation_saving_pct).length) {
		for (const [k, v] of Object.entries(a.simulation_saving_pct)) {
			rows.push({ label: `仿真收益·${k}`, value: `${v}%`, source: '软件仿真（非真实）' });
		}
	}
	return rows;
});
/** ROI 不可得指标：明确写出原因，不用 0 冒充 */
const roiUnavailable = computed(() => roi.value?.unavailable ?? []);
/** 仿真对比差异项（中文标签 + 来源标注） */
const compareRows = computed(() => {
	const diff = simCompare.value?.comparison?.diff ?? {};
	const labels: Record<string, string> = {
		task_count: '任务数', makespan_minutes: '完工耗时(分)', total_wait_minutes: '总等待(分)',
		avg_wait_minutes: '平均等待(分)', total_distance_grids: '行走距离(格)',
		total_distance_meters: '行走距离(米)', device_utilization: '设备利用率',
	};
	return Object.entries(diff).map(([key, v]: [string, any]) => ({
		label: labels[key] || key,
		baseline: v?.baseline ?? '—', candidate: v?.candidate ?? '—',
		delta: v?.delta_pct != null ? `${v.delta_pct > 0 ? '+' : ''}${v.delta_pct}%` : '—',
	}));
});
/** OCR 核对差异（中文标签） */
const ocrRows = computed(() => {
	const d = ocrResult.value?.differences ?? ocrResult.value?.summary?.differences ?? [];
	if (!Array.isArray(d)) return [];
	return d.slice(0, 12).map((item: any) => ({
		field: item.field || item.type || '差异项',
		level: item.severity || item.level || item.status || '—',
		detail: item.detail || item.message || item.reason || '—',
	}));
});
const visionFields = computed(() => visionResult.value?.scene_fields ?? {});
const visionOcrText = computed(() => visionResult.value?.ocr?.text ?? '');

function switchView(key: string): void {
	screenView.value = key;
	const presets: Record<string, string> = { overview: 'overview', station: 'station', manage: 'aisle', safety: 'top' };
	viewPreset.value = presets[key] || 'overview';
	scene?.setViewPreset(viewPreset.value);
}

onMounted(async () => {
	if (sceneHost.value) {
		scene = new TwinScene(sceneHost.value);
		if (import.meta.env.DEV) (window as any).__twinScene = scene;
		scene.onCellClick = (cell: Board3DCell) => {
			const aisle = snapshot.value?.aisles?.find((a) => a.id === cell.aisleId);
			activeCell.value = { ...cell, aisleName: aisle?.name || aisle?.code || `巷道${cell.aisleId}` };
		};
		scene.onBlankClick = () => { activeCell.value = null; };
	}
	void loadSnapshot();
	void loadScenarios();
	void loadOcrStatus();
	void loadSimHistory();
	clock.value = new Date().toLocaleString('zh-CN', { hour12: false });
	clockTimer = window.setInterval(() => { clock.value = new Date().toLocaleString('zh-CN', { hour12: false }); }, 1000);
	await nextTick();
	initCharts();
	window.addEventListener('resize', handleResize);
});

function initCharts(): void {
	if (barChartDom.value && !barChart) barChart = echarts.init(barChartDom.value);
	if (lineChartDom.value && !lineChart) lineChart = echarts.init(lineChartDom.value);
	renderCharts();
}

function handleResize(): void {
	barChart?.resize();
	lineChart?.resize();
}

onBeforeUnmount(() => {
	stopPlay();
	if (clockTimer !== undefined) window.clearInterval(clockTimer);
	window.removeEventListener('resize', handleResize);
	barChart?.dispose();
	lineChart?.dispose();
	scene?.dispose();
	scene = null;
});

async function loadScenarios(): Promise<void> {
	try {
		const res: any = await aiApi.simulationScenarios();
		const data = res?.data ?? res;
		if (data?.wave_strategies?.length) waveStrategies.value = data.wave_strategies;
		if (data?.routing_strategies?.length) routingStrategies.value = data.routing_strategies;
	} catch { /* 端点不可用时保留内置策略 */ }
}

async function loadSnapshot(): Promise<void> {
	error.value = '';
	try {
		const res: any = await wmsBoard3DApi.getState(warehouseId.value ? { warehouseId: warehouseId.value } : {});
		const data = res?.data?.result ?? res?.result ?? res?.data ?? res;
		snapshot.value = data;
		warehouses.value = data?.warehouses ?? [];
		applyScene();
	} catch (e: any) {
		error.value = `真实布局加载失败：${e?.message || e}`;
	}
}

async function runSimulation(): Promise<void> {
	running.value = true;
	error.value = '';
	stopPlay();
	try {
		const res: any = await aiApi.simulationRun({
			warehouse_code: '', wave_strategy: cfg.value.wave_strategy, routing_strategy: cfg.value.routing_strategy,
			virtual_agv_count: cfg.value.virtual_agv_count, meters_per_grid: cfg.value.meters_per_grid,
			walk_speed_m_per_min: 0, pick_minutes_per_stop: 0, order_multiplier: 1, device_limit: 0,
			breakdown_device: '', breakdown_at_minute: 0, breakdown_duration_minutes: 0, seed: 42,
		});
		result.value = res?.data ?? res;
		currentMinute.value = 0;
		applyScene();
		await nextTick();
		renderCharts();
		if (!schedule.value.length) ElMessage.warning('本次仿真没有可回放的调度任务');
	} catch (e: any) {
		error.value = `仿真失败：${e?.response?.data?.detail || e?.message || e}`;
	} finally {
		running.value = false;
	}
}

function renderCharts(): void {
	const labels = schedule.value.map((_, i) => `${i + 1}`);
	const hasData = schedule.value.length > 0;
	const noData = (text: string) => [{ type: 'text', left: 'center', top: 'middle', silent: true, style: { text, fill: '#587592', fontSize: 10 } }];
	const axisLabel = { color: '#7e9ab4', fontSize: 9 };
	const axisLine = { lineStyle: { color: 'rgba(79,214,255,.22)' } };
	const tooltip = {
		trigger: 'axis' as const,
		backgroundColor: 'rgba(6,22,38,.94)',
		borderColor: 'rgba(79,214,255,.32)',
		borderWidth: 1,
		padding: [6, 9],
		textStyle: { color: '#dcebf8', fontSize: 10 },
		valueFormatter: (v: any) => `${v} 分钟`,
	};
	if (barChart && barChart.getDom()) {
		barChart.setOption({
			backgroundColor: 'transparent',
			grid: { left: 32, right: 8, top: 14, bottom: hasData ? 20 : 8 },
			tooltip: { ...tooltip, axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(79,214,255,.06)' } } },
			xAxis: { type: 'category', data: hasData ? labels : [], axisLabel, axisLine, axisTick: { show: false } },
			yAxis: {
				type: 'value',
				axisLabel: { ...axisLabel, margin: 4 },
				axisLine: { show: false },
				splitLine: { lineStyle: { color: 'rgba(79,214,255,.08)', type: 'dashed' } },
			},
			graphic: hasData ? [] : noData('运行调度仿真后显示'),
			series: [{
				type: 'bar',
				data: schedule.value.map((s) => Number(s.duration_minutes.toFixed(2))),
				barMaxWidth: 14,
				showBackground: true,
				backgroundStyle: { color: 'rgba(79,214,255,.06)', borderRadius: [4, 4, 0, 0] },
				itemStyle: {
					borderRadius: [4, 4, 0, 0],
					color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
						{ offset: 0, color: '#8be8ff' },
						{ offset: 0.5, color: '#3bb2ea' },
						{ offset: 1, color: '#1b6fa8' },
					]),
					shadowColor: 'rgba(79,214,255,.35)',
					shadowBlur: 8,
				},
				emphasis: { itemStyle: { color: '#7fe3ff' } },
			}],
		}, true);
	}
	if (lineChart && lineChart.getDom()) {
		lineChart.setOption({
			backgroundColor: 'transparent',
			grid: { left: 32, right: 10, top: 14, bottom: hasData ? 20 : 8 },
			tooltip,
			xAxis: { type: 'category', boundaryGap: false, data: hasData ? labels : [], axisLabel, axisLine, axisTick: { show: false } },
			yAxis: {
				type: 'value',
				axisLabel: { ...axisLabel, margin: 4 },
				axisLine: { show: false },
				splitLine: { lineStyle: { color: 'rgba(79,214,255,.08)', type: 'dashed' } },
			},
			graphic: hasData ? [] : noData('运行调度仿真后显示'),
			series: [{
				type: 'line',
				smooth: 0.4,
				symbol: 'circle',
				symbolSize: 5,
				data: schedule.value.map((s) => Number((s.wait_stacker_minutes + s.wait_agv_minutes).toFixed(2))),
				lineStyle: { width: 2, color: '#ffb648', shadowColor: 'rgba(255,182,72,.45)', shadowBlur: 8 },
				itemStyle: { color: '#ffd27f', borderColor: '#0a2033', borderWidth: 1.5 },
				areaStyle: {
					color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
						{ offset: 0, color: 'rgba(255,182,72,.32)' },
						{ offset: 1, color: 'rgba(255,182,72,.02)' },
					]),
				},
			}],
		}, true);
	}
}

async function runMapf(): Promise<void> {
	mapfRunning.value = true;
	try {
		const res: any = await aiApi.twinMapf(mapfCfg.value);
		mapf.value = res?.data ?? res;
		scene?.setMapf(mapf.value);
		if (!mapf.value?.ok) ElMessage.warning(mapf.value?.error || 'MAPF 未求出路径');
	} catch (e: any) {
		ElMessage.error(`MAPF 失败：${e?.message || e}`);
	} finally {
		mapfRunning.value = false;
	}
}

async function runJobasrp(): Promise<void> {
	jobasrpRunning.value = true;
	try {
		const res: any = await aiApi.twinJobasrp(jobasrpCfg.value);
		jobasrp.value = res?.data ?? res;
		if (!jobasrp.value?.ok) ElMessage.warning(jobasrp.value?.error || '联合优化无结果');
	} catch (e: any) {
		ElMessage.error(`联合优化失败：${e?.message || e}`);
	} finally {
		jobasrpRunning.value = false;
	}
}

async function loadSignals(): Promise<void> {
	try {
		const res: any = await aiApi.twinDeviceSignals();
		signals.value = res?.data ?? res;
	} catch (e: any) {
		ElMessage.error(`读取设备信号失败：${e?.message || e}`);
	}
}

async function agvAction(command: string): Promise<void> {
	try {
		const res: any = await aiApi.twinAgv({ command, agv_id: agvCmd.value.agv_id, target: agvCmd.value.target, task_no: '' });
		const data = res?.data ?? res;
		if (!data?.ok) return ElMessage.warning(data?.error || 'AGV 命令未成功');
		ElMessage.success('已登记仿真命令（未下发真实硬件）');
	} catch (e: any) {
		ElMessage.error(`AGV 命令失败：${e?.message || e}`);
	}
}

/** 仿真历史（进程内）：列出可回放的 run_id */
async function loadSimHistory(): Promise<void> {
	try {
		const res: any = await aiApi.simulationHistory();
		const data = res?.data ?? res;
		simHistory.value = data?.items ?? [];
	} catch (e: any) {
		ElMessage.error(`读取仿真历史失败：${e?.message || e}`);
	}
}

/** 按 run_id 回放到 3D 场景：复用 /simulation/result 的真实 schedule，不重新仿真 */
async function replaySimulation(runId: string): Promise<void> {
	if (!runId) return;
	try {
		const res: any = await aiApi.simulationResult(runId);
		const data = res?.data ?? res;
		const payload = data?.result ?? data;
		result.value = payload;
		currentMinute.value = 0;
		applyScene();
		await nextTick();
		renderCharts();
		ElMessage.success(`已回放 ${runId}（软件仿真）`);
	} catch (e: any) {
		ElMessage.error(`回放失败：${e?.message || e}`);
	}
}

/** 反事实对比：同一快照下 baseline / candidate 两策略的距离与耗时差异 */
async function runCompare(): Promise<void> {
	compareRunning.value = true;
	try {
		const res: any = await aiApi.simulationCompare({
			warehouse_code: '', seed: 42,
			baseline: { wave_strategy: 'AUTO', routing_strategy: 'NEAREST', virtual_agv_count: cfg.value.virtual_agv_count },
			candidate: { wave_strategy: cfg.value.wave_strategy, routing_strategy: cfg.value.routing_strategy, virtual_agv_count: cfg.value.virtual_agv_count },
		});
		simCompare.value = res?.data ?? res;
		await loadSimHistory();
		if (!simCompare.value?.comparison?.diff) ElMessage.warning('对比未完成，请检查仿真数据');
	} catch (e: any) {
		ElMessage.error(`仿真对比失败：${e?.response?.data?.detail || e?.message || e}`);
	} finally {
		compareRunning.value = false;
	}
}

/** 视觉识别样例：图片→结构化结果，明确标注非现场摄像头 */
async function runVision(): Promise<void> {
	visionRunning.value = true;
	try {
		const res: any = await aiApi.twinVision({ image_path: visionImage.value, scene: visionScene.value });
		visionResult.value = res?.data ?? res;
		if (!visionResult.value?.ok) ElMessage.warning(visionResult.value?.error || '视觉识别未成功');
	} catch (e: any) {
		ElMessage.error(`视觉识别失败：${e?.response?.data?.detail || e?.message || e}`);
	} finally {
		visionRunning.value = false;
	}
}

/** OCR 引擎状态 */
async function loadOcrStatus(): Promise<void> {
	try {
		const res: any = await aiApi.ocrStatus();
		ocrStatus.value = res?.data ?? res;
	} catch (e: any) {
		ElMessage.error(`OCR 引擎状态读取失败：${e?.message || e}`);
	}
}

/** 单据 OCR 三单核对：用样例文本做校验，差异只入审计建议，不写 WMS */
async function runOcrReconcile(): Promise<void> {
	ocrRunning.value = true;
	try {
		const res: any = await aiApi.ocrReconcile({
			receipt: { image_path: 'samples/twin/receipt.png' },
			shipment: { image_path: 'samples/twin/shipment.png' },
			invoice: { image_path: 'samples/twin/invoice.png' },
			amount_tolerance_pct: 1,
			create_suggestion: false,
		});
		ocrResult.value = res?.data ?? res;
	} catch (e: any) {
		ElMessage.error(`单据核对失败：${e?.response?.data?.detail || e?.message || e}`);
	} finally {
		ocrRunning.value = false;
	}
}

/** ROI 看板：只统计真实审计库；仿真收益与真实收益分栏，收益类无基线时明确为空 */
async function loadRoi(): Promise<void> {
	roiRunning.value = true;
	try {
		const [roiRes, baseRes]: any[] = await Promise.all([aiApi.analyticsRoi(), aiApi.roiBaselines()]);
		roi.value = roiRes?.data ?? roiRes;
		roiBaselines.value = (baseRes?.data ?? baseRes)?.items ?? [];
	} catch (e: any) {
		ElMessage.error(`ROI 看板加载失败：${e?.message || e}`);
	} finally {
		roiRunning.value = false;
	}

}

/** 设备动作接口演示（实时联动模式）：后期接硬件时由 TwinFlow.dispatch 映射为 PLC/网关指令 */
function deviceAction(kind: 'robot' | 'inbound' | 'outbound' | 'agv' | 'inspect'): void {
	if (!scene) return;
	const cur = simAct.value;
	let ok = false;
	if (kind === 'inspect') {
		ok = scene.dispatchDeviceAction({ device: 'inspection', action: 'pass' });
		if (!ok) ElMessage.info('检验台当前没有待检货物');
		return;
	}
	if (kind === 'robot') {
		const next = !cur.robotHeld;
		ok = scene.dispatchDeviceAction({ device: 'robot', action: next ? 'hold' : 'resume' });
		if (ok) cur.robotHeld = next;
	} else if (kind === 'inbound') {
		const next = !cur.inboundStopped;
		ok = scene.dispatchDeviceAction({ device: 'conveyor', line: 'inbound', action: next ? 'stop' : 'run' });
		if (ok) cur.inboundStopped = next;
	} else if (kind === 'outbound') {
		const next = !cur.outboundStopped;
		ok = scene.dispatchDeviceAction({ device: 'conveyor', line: 'outbound', action: next ? 'stop' : 'run' });
		if (ok) cur.outboundStopped = next;
	} else {
		const next = !cur.agvPaused;
		ok = scene.dispatchDeviceAction({ device: 'agv', action: next ? 'pause' : 'resume' });
		if (ok) cur.agvPaused = next;
	}
	if (!ok) ElMessage.warning('当前为时间轴回放模式，实时设备动作仅在实时联动模式可用');
}

function sourceText(source?: string): string {
	return ({ real: '真实设备信号', simulation: '仿真/本地服务器', sample: '样例验证', unconnected: '未连接' } as Record<string, string>)[source || ''] || '未知来源';
}

function applyScene(): void {
	if (!scene || !snapshot.value) return;
	scene.setState(snapshot.value, schedule.value);
	scene.setTime(currentMinute.value);
	simAct.value = { robotHeld: false, inboundStopped: false, outboundStopped: false, agvPaused: false };
}

function applyView(): void {
	scene?.setViewPreset(viewPreset.value);
}

function togglePlay(): void {
	if (playing.value) stopPlay();
	else {
		playing.value = true;
		scene?.setPlaying(true);
		playTimer = window.setInterval(() => {
			currentMinute.value = Number((currentMinute.value + 0.1 * playSpeed.value).toFixed(2));
			if (currentMinute.value >= maxMinute.value) currentMinute.value = 0;
		}, 100);
	}
}

function stopPlay(): void {
	playing.value = false;
	scene?.setPlaying(false);
	if (playTimer !== undefined) window.clearInterval(playTimer);
	playTimer = undefined;
}

/** 退出时间轴回放，回到实时联动闭环（不重新请求快照） */
function backToLive(): void {
	stopPlay();
	result.value = null;
	currentMinute.value = 0;
	applyScene();
	renderCharts();
}

watch(currentMinute, (value) => scene?.setTime(value));
watch(ctrlOpen, async (open) => {
	if (open) {
		await nextTick();
		initCharts();
	}
});
</script>

<style scoped>
.screen {
	--c-cyan: #4fd6ff;
	--c-amber: #ffb648;
	--c-text: #dcebf8;
	--c-muted: #7e9ab4;
	--c-faint: #587592;
	--line: rgba(86, 170, 235, .18);
	position: relative;
	height: calc(100vh - 96px);
	min-height: 640px;
	display: flex;
	flex-direction: column;
	background: radial-gradient(ellipse at 50% -10%, #0f3355 0%, #071b2e 48%, #030c16 100%);
	color: var(--c-text);
	font-family: "Microsoft YaHei", "PingFang SC", sans-serif;
}

/* ===== 顶部标题栏 ===== */
.screen-head { position: relative; height: 50px; flex-shrink: 0; display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; padding: 0 18px; border-bottom: 1px solid var(--line); background: linear-gradient(180deg, rgba(12, 45, 72, .92), rgba(6, 21, 33, .62)); box-shadow: 0 2px 18px rgba(0, 0, 0, .32); }
.screen-head::after { content: ''; position: absolute; left: 50%; bottom: -1px; width: 280px; height: 1px; transform: translateX(-50%); background: linear-gradient(90deg, transparent, rgba(79, 214, 255, .85), transparent); }
.screen-head__side { display: flex; align-items: center; gap: 8px; font-size: 11px; color: #8aa6c0; min-width: 0; }
.screen-head__side--right { justify-content: flex-end; }
.screen-head__chip { padding: 2px 9px; border: 1px solid rgba(97, 215, 255, .5); border-radius: 999px; color: #7fe3ff; background: rgba(79, 214, 255, .08); letter-spacing: 1px; box-shadow: inset 0 0 10px rgba(79, 214, 255, .12); }
.screen-head__tag { color: #6f8aa6; white-space: nowrap; }
.screen-head__title { position: relative; font-size: 19px; font-weight: 700; letter-spacing: 5px; white-space: nowrap; background: linear-gradient(180deg, #ffffff 25%, #9fe3ff 85%); -webkit-background-clip: text; background-clip: text; color: transparent; filter: drop-shadow(0 0 10px rgba(79, 214, 255, .45)); }
.screen-head__glow { position: absolute; left: -18px; top: 50%; width: 8px; height: 8px; margin-top: -4px; border-radius: 50%; background: #7fe3ff; box-shadow: 0 0 14px #4fd6ff; }
.screen-head__mode { display: inline-flex; align-items: center; gap: 5px; padding: 2px 9px; border-radius: 999px; font-size: 10px; color: #86efac; background: rgba(74, 222, 128, .1); border: 1px solid rgba(74, 222, 128, .32); white-space: nowrap; }
.screen-head__mode::before { content: ''; width: 5px; height: 5px; border-radius: 50%; background: currentColor; box-shadow: 0 0 6px currentColor; }
.screen-head__mode.is-replay { color: var(--c-amber); background: rgba(255, 182, 72, .1); border-color: rgba(255, 182, 72, .35); }
.screen-head__time { font-variant-numeric: tabular-nums; color: #b8d4ee; font-size: 12px; white-space: nowrap; }

/* ===== 主体三栏 ===== */
.screen-body { flex: 1; display: grid; grid-template-columns: 240px 1fr 262px; min-height: 0; gap: 10px; padding: 10px 12px; }
.hud { display: flex; flex-direction: column; gap: 9px; min-height: 0; overflow: auto; padding-right: 2px; scrollbar-width: thin; scrollbar-color: rgba(79, 214, 255, .28) transparent; }
.hud::-webkit-scrollbar { width: 5px; }
.hud::-webkit-scrollbar-thumb { background: rgba(79, 214, 255, .25); border-radius: 3px; }
.hud::-webkit-scrollbar-track { background: transparent; }
.hud-panel { position: relative; flex-shrink: 0; padding: 12px 13px; border-radius: 12px; background: linear-gradient(160deg, rgba(14, 44, 72, .72) 0%, rgba(7, 26, 44, .8) 55%, rgba(4, 17, 29, .88) 100%); border: 1px solid var(--line); box-shadow: 0 10px 26px rgba(0, 0, 0, .34), inset 0 1px 0 rgba(160, 220, 255, .08); backdrop-filter: blur(8px); transition: border-color .2s, box-shadow .2s; }
.hud-panel::before { content: ''; position: absolute; left: 16px; right: 16px; top: -1px; height: 1px; background: linear-gradient(90deg, transparent, rgba(130, 220, 255, .55), transparent); pointer-events: none; }
.hud-panel:hover { border-color: rgba(79, 214, 255, .34); box-shadow: 0 12px 30px rgba(0, 0, 0, .4), inset 0 1px 0 rgba(160, 220, 255, .1); }
.hud-panel__title { display: flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 700; color: #e2f3ff; letter-spacing: 1.5px; margin-bottom: 10px; }
.hud-panel__title::before { content: ''; width: 3px; height: 12px; flex-shrink: 0; border-radius: 2px; background: linear-gradient(180deg, #8be8ff, #2a8fd6); box-shadow: 0 0 8px rgba(79, 214, 255, .7); }
.hud-panel__title--click { cursor: pointer; justify-content: space-between; user-select: none; }
.hud-panel__toggle { font-size: 10px; color: var(--c-muted); font-weight: 400; letter-spacing: 0; }
.hud-hint { font-size: 10px; color: var(--c-faint); padding: 10px 0; text-align: center; }

/* ===== 库容仪表 ===== */
.gauge { position: relative; width: 138px; height: 138px; margin: 2px auto 4px; }
.gauge__svg { width: 100%; height: 100%; transform: rotate(-90deg); }
.gauge__ticks { fill: none; stroke: rgba(120, 205, 255, .22); stroke-width: 2; }
.gauge__track { fill: none; stroke: rgba(79, 214, 255, .1); stroke-width: 9; }
.gauge__value { fill: none; stroke: url(#twinGauge); stroke-width: 9; stroke-linecap: round; filter: drop-shadow(0 0 5px rgba(79, 214, 255, .65)); transition: stroke-dasharray .5s ease; }
.gauge__center { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; }
.gauge__center b { font-size: 32px; line-height: 1; color: #fff; text-shadow: 0 0 16px rgba(79, 214, 255, .65); font-variant-numeric: tabular-nums; letter-spacing: -0.5px; }
.gauge__center small { font-size: 13px; color: var(--c-cyan); margin-left: 1px; }
.gauge__center span { font-size: 10px; color: var(--c-muted); margin-top: 5px; letter-spacing: 1px; }
.gauge__legend { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin-top: 6px; }
.gauge__stat { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 0 5px; border-radius: 8px; background: rgba(79, 214, 255, .06); border: 1px solid rgba(79, 214, 255, .1); }
.gauge__stat span { font-size: 9px; color: var(--c-muted); }
.gauge__stat b { font-size: 13px; color: #e8f6ff; font-variant-numeric: tabular-nums; }
.gauge__stat:nth-child(1) b { color: #7fe3ff; }
.gauge__stat:nth-child(2) b { color: #9df5d0; }

/* ===== 设备卡 ===== */
.device-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.device-item { display: flex; align-items: center; gap: 9px; padding: 8px 9px; border-radius: 9px; background: linear-gradient(135deg, rgba(79, 214, 255, .08), rgba(79, 214, 255, .02)); border: 1px solid rgba(79, 214, 255, .12); transition: border-color .2s, background .2s; }
.device-item:hover { border-color: rgba(79, 214, 255, .3); background: linear-gradient(135deg, rgba(79, 214, 255, .14), rgba(79, 214, 255, .04)); }
.device-item__ico { width: 30px; height: 30px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; border-radius: 8px; font-size: 15px; color: #062033; background: linear-gradient(135deg, #8be8ff, #2fa3e0); box-shadow: 0 0 12px rgba(79, 214, 255, .3); }
.device-item:nth-child(2) .device-item__ico { background: linear-gradient(135deg, #9df5d0, #2bb673); box-shadow: 0 0 12px rgba(74, 222, 128, .28); }
.device-item:nth-child(3) .device-item__ico { background: linear-gradient(135deg, #ffd68a, #f2994a); box-shadow: 0 0 12px rgba(255, 182, 72, .28); }
.device-item:nth-child(4) .device-item__ico { background: linear-gradient(135deg, #c4b5fd, #8b7cf6); box-shadow: 0 0 12px rgba(139, 124, 246, .28); }
.device-item__meta { display: flex; flex-direction: column; line-height: 1.15; min-width: 0; }
.device-item__meta b { font-size: 17px; color: #fff; font-variant-numeric: tabular-nums; }
.device-item__meta small { font-size: 10px; color: var(--c-muted); }

/* ===== 库位类型分布（真实快照 locationType，非物料品类） ===== */
.category-card { display: flex; align-items: center; gap: 9px; padding: 8px 9px; margin-bottom: 6px; border-radius: 9px; background: rgba(79, 214, 255, .045); border: 1px solid rgba(79, 214, 255, .1); transition: border-color .2s, background .2s; }
.category-card:last-child { margin-bottom: 0; }
.category-card:hover { border-color: rgba(79, 214, 255, .28); background: rgba(79, 214, 255, .08); }
.category-card__no { width: 24px; height: 24px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; border-radius: 7px; font-size: 10px; font-weight: 700; color: #0a2338; background: linear-gradient(135deg, #8be8ff, #2f9fe0); font-variant-numeric: tabular-nums; }
.category-card__main { flex: 1; min-width: 0; }
.category-card__row { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.category-card__row b { font-size: 12px; color: #e8f6ff; }
.category-card__main small { display: block; font-size: 9px; color: var(--c-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; margin-top: 1px; }
.category-card__bar { height: 4px; margin-top: 5px; border-radius: 2px; background: rgba(79, 214, 255, .1); overflow: hidden; }
.category-card__bar i { display: block; height: 100%; border-radius: 2px; background: linear-gradient(90deg, #2f9fe0, #7fe3ff); box-shadow: 0 0 6px rgba(79, 214, 255, .5); transition: width .4s ease; }
.category-card__state { display: inline-flex; align-items: center; gap: 4px; flex-shrink: 0; font-size: 9px; padding: 2px 6px; border-radius: 999px; }
.category-card__state.ok { color: #86efac; background: rgba(74, 222, 128, .1); border: 1px solid rgba(74, 222, 128, .25); }
.category-card__state.ok::before { content: ''; width: 4px; height: 4px; border-radius: 50%; background: currentColor; box-shadow: 0 0 5px currentColor; }

/* ===== 库位状态分布 ===== */
.mini-bars { display: flex; flex-direction: column; gap: 8px; }
.mini-bar { display: flex; align-items: center; gap: 7px; font-size: 10px; }
.mini-bar__label { width: 52px; flex-shrink: 0; color: #9db8d0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mini-bar__track { flex: 1; height: 7px; background: rgba(79, 214, 255, .09); border-radius: 999px; overflow: hidden; }
.mini-bar__fill { height: 100%; min-width: 2px; border-radius: 999px; background: linear-gradient(90deg, #1f7fb8, #61d7ff); box-shadow: 0 0 6px rgba(79, 214, 255, .4); transition: width .4s ease; }
.mini-bar__num { width: 60px; flex-shrink: 0; text-align: right; color: #dcebf8; font-variant-numeric: tabular-nums; white-space: nowrap; }
.mini-bar__num em { font-style: normal; color: var(--c-faint); font-size: 9px; margin-left: 4px; }
.mini-bar:nth-child(2) .mini-bar__fill { background: linear-gradient(90deg, #1f8f6a, #6ee7b7); box-shadow: 0 0 6px rgba(110, 231, 183, .4); }
.mini-bar:nth-child(3) .mini-bar__fill { background: linear-gradient(90deg, #b37716, #ffcf70); box-shadow: 0 0 6px rgba(255, 182, 72, .4); }
.mini-bar:nth-child(4) .mini-bar__fill { background: linear-gradient(90deg, #6d5fd6, #b9a8ff); box-shadow: 0 0 6px rgba(150, 130, 255, .4); }
.mini-bar:nth-child(5) .mini-bar__fill { background: linear-gradient(90deg, #b84a5e, #fda4af); box-shadow: 0 0 6px rgba(253, 164, 175, .4); }

/* ===== 中间场景区 ===== */
.screen-center { position: relative; display: flex; flex-direction: column; min-width: 0; border: 1px solid var(--line); border-radius: 12px; overflow: hidden; background: #071b2e; box-shadow: 0 12px 34px rgba(0, 0, 0, .45), inset 0 0 0 1px rgba(160, 220, 255, .04); }
.twin-scene { flex: 1; min-height: 0; }
.scene-float { position: absolute; top: 12px; display: flex; align-items: center; gap: 6px; padding: 5px 11px; background: rgba(5, 19, 32, .68); border: 1px solid rgba(97, 215, 255, .24); border-radius: 999px; font-size: 10px; color: #cfe3f5; letter-spacing: .3px; backdrop-filter: blur(8px); box-shadow: 0 4px 14px rgba(0, 0, 0, .3); pointer-events: none; }
.scene-float--tl { left: 12px; }
.scene-float--tr { right: 12px; }
.scene-float__dot { width: 6px; height: 6px; border-radius: 50%; background: #4ade80; box-shadow: 0 0 8px #4ade80; animation: twinPulse 2.2s ease-in-out infinite; }
.scene-float__dot--amber { background: var(--c-amber); box-shadow: 0 0 8px var(--c-amber); animation-delay: -1s; }
@keyframes twinPulse { 0%, 100% { opacity: 1; } 50% { opacity: .35; } }

.cell-card { position: absolute; top: 48px; left: 12px; width: 224px; padding: 11px 13px; background: linear-gradient(160deg, rgba(10, 36, 60, .94), rgba(5, 20, 34, .95)); border: 1px solid rgba(97, 215, 255, .42); border-radius: 10px; box-shadow: 0 12px 34px rgba(0, 0, 0, .55), inset 0 1px 0 rgba(160, 220, 255, .1); backdrop-filter: blur(10px); font-size: 11px; }
.cell-card__title { display: flex; align-items: center; gap: 7px; color: #7fe3ff; font-weight: 700; letter-spacing: .5px; border-bottom: 1px solid rgba(97, 215, 255, .2); padding-bottom: 7px; margin-bottom: 6px; }
.cell-card__title::before { content: ''; width: 3px; height: 11px; flex-shrink: 0; border-radius: 2px; background: linear-gradient(180deg, #8be8ff, #2a8fd6); box-shadow: 0 0 8px rgba(79, 214, 255, .7); }
.cell-card__row { display: flex; justify-content: space-between; gap: 8px; padding: 4px 0; color: var(--c-muted); }
.cell-card__row b { color: var(--c-text); font-weight: 600; font-variant-numeric: tabular-nums; text-align: right; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cell-card__status { color: #86efac !important; }
.cell-card__close { margin-left: auto; width: 20px; height: 20px; display: flex; align-items: center; justify-content: center; background: rgba(79, 214, 255, .08); border: 1px solid rgba(79, 214, 255, .18); border-radius: 6px; color: var(--c-muted); cursor: pointer; font-size: 10px; line-height: 1; transition: all .15s; }
.cell-card__close:hover { color: #fff; background: rgba(248, 113, 113, .25); border-color: rgba(248, 113, 113, .5); }

/* ===== 底部导航 + 时间轴 ===== */
.screen-bottom { flex-shrink: 0; background: linear-gradient(180deg, rgba(6, 22, 38, .62), rgba(4, 16, 28, .94)); border-top: 1px solid var(--line); backdrop-filter: blur(10px); }
.screen-nav { display: flex; justify-content: center; flex-wrap: wrap; gap: 6px; padding: 9px 10px 2px; }
.screen-nav__btn { display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0; padding: 5px 14px; border-radius: 999px; background: rgba(79, 214, 255, .05); border: 1px solid rgba(79, 214, 255, .18); color: #8aa6c0; font-size: 12px; letter-spacing: .5px; white-space: nowrap; cursor: pointer; transition: all .2s; }
.screen-nav__btn:hover { background: rgba(79, 214, 255, .12); color: #dcebf8; border-color: rgba(79, 214, 255, .36); }
.screen-nav__btn.is-active { background: linear-gradient(135deg, rgba(79, 214, 255, .3), rgba(47, 159, 224, .16)); border-color: rgba(130, 224, 255, .75); color: #f2fbff; box-shadow: 0 0 16px rgba(79, 214, 255, .3), inset 0 1px 0 rgba(255, 255, 255, .16); }
.screen-nav__ico { font-size: 13px; color: var(--c-cyan); }
.twin-timeline { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 10px; padding: 6px 14px 9px; }
.twin-timeline-label { font-size: 11px; color: var(--c-muted); white-space: nowrap; letter-spacing: .5px; }
.twin-slider { flex: 1 1 140px; min-width: 90px; }
.twin-slider :deep(.el-slider__runway) { height: 5px; background: rgba(79, 214, 255, .14); border-radius: 999px; }
.twin-slider :deep(.el-slider__bar) { height: 5px; background: linear-gradient(90deg, #2f9fe0, #7fe3ff); border-radius: 999px; }
.twin-slider :deep(.el-slider__button) { width: 12px; height: 12px; border: 2px solid #9be7ff; background: #0a2338; box-shadow: 0 0 8px rgba(79, 214, 255, .7); }
.twin-timeline-value { min-width: 86px; text-align: right; font-size: 11px; color: #b8d4ee; white-space: nowrap; font-variant-numeric: tabular-nums; }
.twin-timeline :deep(.el-button) { --el-button-bg-color: rgba(79, 214, 255, .09); --el-button-border-color: rgba(79, 214, 255, .28); --el-button-text-color: #cfe8fa; --el-button-hover-bg-color: rgba(79, 214, 255, .2); --el-button-hover-border-color: rgba(79, 214, 255, .55); --el-button-hover-text-color: #ffffff; border-radius: 999px; padding: 5px 14px; }
.twin-timeline :deep(.el-button--primary) { background: linear-gradient(135deg, #2489c7, #38bdf8); border-color: rgba(130, 224, 255, .6); color: #03131f; font-weight: 700; box-shadow: 0 0 14px rgba(79, 214, 255, .35); --el-button-text-color: #03131f; --el-button-hover-text-color: #03131f; --el-button-hover-bg-color: #56c9ff; --el-button-hover-border-color: #9be7ff; }

/* ===== 右栏表格 ===== */
.info-table { font-size: 10px; }
.info-table__head, .info-table__row { display: grid; grid-template-columns: 1.5fr 1fr 0.7fr; gap: 4px; align-items: center; padding: 5px 6px; }
.info-table__head { color: var(--c-cyan); font-weight: 700; font-size: 9px; letter-spacing: 1px; border-radius: 6px; background: rgba(79, 214, 255, .08); margin-bottom: 2px; }
.info-table__row { border-bottom: 1px dashed rgba(122, 182, 232, .1); border-radius: 4px; transition: background .15s; }
.info-table__row:nth-child(odd) { background: rgba(79, 214, 255, .025); }
.info-table__row:hover { background: rgba(79, 214, 255, .08); }
.info-table__row span { color: #9db8d0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.info-table__no { font-variant-numeric: tabular-nums; color: #cfe3f5 !important; }
.info-table__pill { display: inline-flex; align-items: center; font-style: normal; font-size: 9px; padding: 1px 7px; border-radius: 999px; white-space: nowrap; }
.info-table__pill.is-run { color: #ffd27f; background: rgba(255, 182, 72, .12); border: 1px solid rgba(255, 182, 72, .3); }
.info-table__pill.is-done { color: #86efac; background: rgba(74, 222, 128, .1); border: 1px solid rgba(74, 222, 128, .26); }

/* ===== 图表 ===== */
.chart { height: 122px; width: 100%; }

/* ===== 仿真控制台 ===== */
.ctrl-full { width: 100%; }
.ctrl-row { margin-bottom: 8px; font-size: 10px; color: var(--c-muted); }
.ctrl-row label { display: block; margin-bottom: 4px; letter-spacing: .3px; }
.ctrl-row--pair { display: flex; gap: 7px; }
.ctrl-row--pair :deep(.el-button) { flex: 1; margin-left: 0; }
.ctrl-sub { display: flex; align-items: baseline; justify-content: space-between; margin: 10px 0 6px; padding-top: 9px; border-top: 1px dashed rgba(122, 182, 232, .14); font-size: 10px; font-weight: 700; color: #cfe3f5; letter-spacing: .5px; }
.ctrl-sub span { font-size: 9px; font-weight: 400; color: var(--c-faint); }
.ctrl-actions { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.ctrl-actions :deep(.el-button) { margin-left: 0; width: 100%; }
.ctrl-actions :deep(.el-button.is-on) { background: rgba(255, 182, 72, .18); border-color: rgba(255, 182, 72, .5); color: #ffd27f; }
.ctrl-body :deep(.el-button) { --el-button-bg-color: rgba(79, 214, 255, .08); --el-button-border-color: rgba(79, 214, 255, .24); --el-button-text-color: #cfe8fa; --el-button-hover-bg-color: rgba(79, 214, 255, .18); --el-button-hover-border-color: rgba(79, 214, 255, .5); --el-button-hover-text-color: #ffffff; border-radius: 7px; transition: all .18s; }
.ctrl-body :deep(.el-input__wrapper),
.ctrl-body :deep(.el-select__wrapper) { background: rgba(5, 20, 34, .7); box-shadow: 0 0 0 1px rgba(79, 214, 255, .18) inset; border-radius: 7px; min-height: 26px; }
.ctrl-body :deep(.el-input__wrapper.is-focus),
.ctrl-body :deep(.el-select__wrapper.is-focused) { box-shadow: 0 0 0 1px rgba(79, 214, 255, .6) inset; }
.ctrl-body :deep(.el-input__inner),
.ctrl-body :deep(.el-select__selected-item) { color: #dcebf8; font-size: 11px; }
.ctrl-body :deep(.el-select__placeholder) { color: #6f8aa6; }
.ctrl-body :deep(.el-select__caret) { color: #7e9ab4; }
.ctrl-body :deep(.el-slider__runway) { height: 4px; background: rgba(79, 214, 255, .14); }
.ctrl-body :deep(.el-slider__bar) { height: 4px; background: linear-gradient(90deg, #2f9fe0, #7fe3ff); }
.ctrl-body :deep(.el-slider__button) { width: 11px; height: 11px; border: 2px solid #9be7ff; background: #0a2338; }
.ctrl-tabs { margin-top: 2px; }
.ctrl-tabs :deep(.el-tabs__header) { margin-bottom: 8px; }
.ctrl-tabs :deep(.el-tabs__nav-wrap::after) { height: 1px; background: rgba(79, 214, 255, .14); }
.ctrl-tabs :deep(.el-tabs__item) { height: 30px; line-height: 30px; padding: 0 10px; color: var(--c-muted); font-size: 11px; }
.ctrl-tabs :deep(.el-tabs__item.is-active) { color: var(--c-cyan); }
.ctrl-tabs :deep(.el-tabs__active-bar) { height: 2px; border-radius: 2px; background: linear-gradient(90deg, #2f9fe0, #7fe3ff); }
.ctrl-kv { display: flex; justify-content: space-between; font-size: 10px; color: var(--c-muted); padding: 4px 0; }
.ctrl-kv b { color: #e2f3ff; font-variant-numeric: tabular-nums; }
.ctrl-kv b em { font-style: normal; color: var(--c-amber); }
.ctrl-kv b em.good { color: #5ce0a0; }
.ctrl-source { margin-top: 6px; padding: 4px 7px; border-radius: 4px; background: rgba(79, 214, 255, .08); border-left: 2px solid var(--c-cyan); color: #8fd0ef; font-size: 9px; }
.ctrl-hint { color: var(--c-faint); font-size: 9px; line-height: 1.5; padding: 3px 0; }
.ctrl-hist { display: flex; justify-content: space-between; align-items: center; padding: 5px 7px; margin-top: 4px; border-radius: 4px; background: rgba(79, 214, 255, .05); border: 1px solid var(--line); color: #a9c6de; font-size: 9px; cursor: pointer; transition: background .15s; }
.ctrl-hist:hover { background: rgba(79, 214, 255, .16); color: #e2f3ff; }
.ctrl-hist em { font-style: normal; color: var(--c-cyan); }
.ctrl-code { margin-top: 6px; padding: 6px 8px; border-radius: 4px; background: rgba(0, 0, 0, .25); color: #9fdcb8; font-size: 9px; line-height: 1.6; white-space: pre-wrap; word-break: break-all; max-height: 96px; overflow: auto; }
.scene-float__src { display: inline-block; margin-left: 6px; padding: 1px 5px; border-radius: 3px; background: rgba(79, 214, 255, .12); color: #8fd0ef; font-size: 9px; }

.screen-error { position: absolute; left: 50%; bottom: 70px; transform: translateX(-50%); padding: 8px 14px; border-radius: 8px; background: rgba(60, 16, 22, .85); border: 1px solid rgba(248, 113, 113, .5); color: #fca5a5; font-size: 11px; backdrop-filter: blur(8px); box-shadow: 0 8px 22px rgba(0, 0, 0, .45); }
</style>

<style>
/* Element Plus 下拉层挂载在 body 下，需全局作用域覆盖为暗色（仅作用于本页 popper-class） */
.twin-popper.el-popper { background: #071c2e !important; border: 1px solid rgba(79, 214, 255, .28) !important; box-shadow: 0 10px 26px rgba(0, 0, 0, .5) !important; }
.twin-popper .el-popper__arrow::before { background: #071c2e !important; border-color: rgba(79, 214, 255, .28) !important; }
.twin-popper .el-select-dropdown__item { color: #9db8d0; font-size: 11px; }
.twin-popper .el-select-dropdown__item.is-hovering,
.twin-popper .el-select-dropdown__item.hover { background: rgba(79, 214, 255, .12); color: #e8f6ff; }
.twin-popper .el-select-dropdown__item.is-selected,
.twin-popper .el-select-dropdown__item.selected { color: #7fe3ff; font-weight: 700; }
</style>
