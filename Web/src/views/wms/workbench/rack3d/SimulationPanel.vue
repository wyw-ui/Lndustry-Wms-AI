<template>
	<Teleport to="body">
		<div v-if="visible" class="sim-panel__mask" @click.self="close">
			<div class="sim-panel">
				<header class="sim-panel__head">
					<div class="sim-panel__brand">
						<span class="sim-panel__logo">SIM</span>
						<div>
							<strong>数字孪生仿真测试台</strong>
							<small>对真实快照做离散事件推演 · 结果不写入 WMS · 仅供内部测试</small>
						</div>
					</div>
					<button class="sim-panel__close" type="button" @click="close">✕</button>
				</header>

				<div class="sim-panel__body">
					<!-- 左侧：场景配置 -->
					<aside class="sim-panel__config">
						<div class="sim-panel__section-title">场景配置</div>

						<label class="sim-panel__label">波次策略</label>
						<select v-model="cfg.wave_strategy" class="sim-panel__select">
							<option v-for="s in waveStrategies" :key="s" :value="s">{{ strategyLabel(s) }}</option>
						</select>
						<label class="sim-panel__label sim-panel__label--muted">
							<input type="checkbox" v-model="showExperimentalStrategies" /> 显示高级实验策略
						</label>
						<div v-if="showExperimentalStrategies" class="sim-panel__hint">
							已开启实验策略：SAVINGS 已自动降级为「实验/仅诊断」（与 SEED 同等待遇，不参与默认推荐）。
							连续 ≥2 批劣于 AUTO 超过 10% 触发降级：150 单 +18.1% / 300 单 +14.4% / 500 单 +6.0%；
							其仅优化物理距离、牺牲 SKU/品类聚合。是否仅适用于「节约步行优先、允许拆单/延迟」场景须业务签字，不得由算法默认替客户做价值判断。
						</div>
						<div class="sim-panel__hint">
							合成数据只证明框架弹性，不是客户精度承诺；站台/出入库口零排队、AGV 台数不敏感须现场采集队列与节拍后再标定。
						</div>

						<label class="sim-panel__label">路径策略</label>
						<select v-model="cfg.routing_strategy" class="sim-panel__select">
							<option v-for="s in routingStrategies" :key="s" :value="s">{{ s }}</option>
						</select>

						<label class="sim-panel__label">订单量倍率：{{ cfg.order_multiplier }}x</label>
						<input v-model.number="cfg.order_multiplier" class="sim-panel__range" type="range" min="1" max="5" step="1" />

						<label class="sim-panel__label">启用堆垛机：{{ cfg.device_limit || '真实全部' }}</label>
						<input v-model.number="cfg.device_limit" class="sim-panel__range" type="range" min="0" max="8" step="1" />
						<div class="sim-panel__hint">0 = 用真实设备数；调小可测试拥堵</div>

						<label class="sim-panel__label">虚拟 AGV：{{ cfg.virtual_agv_count || '不注入' }}</label>
						<input v-model.number="cfg.virtual_agv_count" class="sim-panel__range" type="range" min="0" max="10" step="1" />
						<div class="sim-panel__hint">真实设备库无 AGV；此处仅做软件仿真，不接真实硬件</div>

						<label class="sim-panel__label">停机注入（分钟）</label>
						<div class="sim-panel__row">
							<input v-model.number="cfg.breakdown_at_minute" class="sim-panel__input" type="number" min="0" placeholder="时刻" />
							<input v-model.number="cfg.breakdown_duration_minutes" class="sim-panel__input" type="number" min="0" placeholder="时长" />
						</div>
						<label class="sim-panel__label">停机设备编码</label>
						<input v-model="cfg.breakdown_device" class="sim-panel__input" type="text" placeholder="如 STACKER-2，留空=首台" />
						<div class="sim-panel__hint">按设备编码停机：该设备期间不分配新任务，其他设备照常作业</div>

						<div class="sim-panel__section-title sim-panel__section-title--sub">现场标定（物理口径）</div>
						<label class="sim-panel__label">每格米数：{{ cfg.meters_per_grid || '未标定' }}</label>
						<input v-model.number="cfg.meters_per_grid" class="sim-panel__input" type="number" min="0" step="0.1" placeholder="0 = 相对值" />
						<label class="sim-panel__label">行走速度（米/分钟）</label>
						<input v-model.number="cfg.walk_speed_m_per_min" class="sim-panel__input" type="number" min="0" step="1" placeholder="0 = 用配置值" />
						<label class="sim-panel__label">每点拣选（分钟）</label>
						<input v-model.number="cfg.pick_minutes_per_stop" class="sim-panel__input" type="number" min="0" step="0.5" placeholder="0 = 用配置值" />
						<div class="sim-panel__hint">填好格距后，米数与完工时间才对应现场物理口径；不写入配置文件，仅本次运行生效</div>

						<button class="sim-panel__run" type="button" :disabled="running" @click="run">
							{{ running ? '仿真中…' : '▶ 运行仿真' }}
						</button>
					<button class="sim-panel__compare" type="button" :disabled="running" @click="runCompare">
						⇄ 策略对比（当前 vs 基线）
					</button>

					<div class="sim-panel__section-title sim-panel__section-title--sub">历史回放</div>
					<select v-model="selectedRunId" class="sim-panel__select" @change="replay">
						<option value="">选择历史仿真…</option>
						<option v-for="h in history" :key="h.run_id" :value="h.run_id">
							{{ h.run_id }} · {{ h.kind === 'compare' ? '策略对比' : '单场景' }}
						</option>
					</select>
					<div class="sim-panel__hint">{{ history.length ? '进程内记录，重启服务后清空' : '暂无历史，运行一次仿真后自动生成' }}</div>
				</aside>

					<!-- 右侧：结果 -->
					<section class="sim-panel__result">
						<div class="sim-panel__section-title">运行指标</div>
						<div v-if="!result && !comparison" class="sim-panel__empty">
							点击左侧「运行仿真」查看结果
						</div>

						<template v-if="result">
							<div class="sim-panel__metrics">
								<div class="sim-panel__metric"><i>{{ result.metrics.wave_count }}</i><span>波次数</span></div>
								<div class="sim-panel__metric"><i>{{ result.metrics.task_count }}</i><span>任务数</span></div>
								<div class="sim-panel__metric"><i>{{ result.metrics.makespan_minutes }}</i><span>完工(分钟)</span></div>
								<div class="sim-panel__metric"><i>{{ result.metrics.total_wait_minutes }}</i><span>排队等待(分钟)</span></div>
								<div class="sim-panel__metric"><i>{{ (result.metrics.device_utilization * 100).toFixed(1) }}%</i><span>设备利用率</span></div>
								<div class="sim-panel__metric"><i>{{ result.metrics.device_capacity }}</i><span>启用设备</span></div>
								<div class="sim-panel__metric"><i>{{ fmtDistance(result.metrics.total_distance_grids) }}</i><span>总距离(坐标格)</span></div>
								<div class="sim-panel__metric"><i>{{ fmtDistance(result.metrics.total_distance_meters) }}</i><span>总距离(米)</span></div>
								<div class="sim-panel__metric"><i>{{ result.metrics.time_basis || '相对估算' }}</i><span>时间口径</span></div>
								<div class="sim-panel__metric"><i>{{ result.metrics.virtual_agv_count || 0 }}</i><span>虚拟AGV</span></div>
								<div class="sim-panel__metric"><i>{{ result.metrics.total_agv_wait_minutes ?? 0 }}</i><span>AGV排队(分钟)</span></div>
							</div>

							<div v-if="result.warnings.length" class="sim-panel__warnings">
								<div v-for="(w, i) in result.warnings" :key="i" class="sim-panel__warn">⚠ {{ w }}</div>
							</div>

							<div class="sim-panel__section-title sim-panel__section-title--sub">事件回放时间线</div>
							<div class="sim-panel__timeline">
								<div v-for="(t, i) in result.timeline" :key="i" class="sim-panel__tl-row">
									<span class="sim-panel__tl-time">{{ t.minute }}′</span>
									<span class="sim-panel__tl-event" :data-kind="t.event">{{ t.event }}</span>
									<span class="sim-panel__tl-obj">{{ t.object }}</span>
									<span class="sim-panel__tl-detail">{{ t.detail }}</span>
								</div>
								<div v-if="!result.timeline.length" class="sim-panel__hint">无任务事件</div>
							</div>

							<div class="sim-panel__source">
								数据来源：订单 {{ result.data_source.orders }} · 库位 {{ result.data_source.locations }} ·
								设备 {{ result.data_source.devices }} · 距离可信 {{ result.data_source.distance_reliable ? '是' : '否' }}
								<br />库位来源：拣货任务 {{ result.data_source.location_source_counts?.pick_task_detail ?? 0 }} 条 ·
								真实库存补位 {{ result.data_source.location_source_counts?.container_content ?? 0 }} 条 ·
								标定 {{ result.data_source.calibration?.calibrated ? '已标定（物理口径）' : '未标定（相对口径）' }}
								<br />启用设备 {{ (result.data_source.active_device_codes || []).join('、') || '无' }} ·
								停机设备 {{ result.data_source.breakdown_device_resolved || '未注入' }} ·
								AGV {{ result.data_source.agv_is_virtual ? '虚拟仿真（不接硬件）' : '未注入' }}
							</div>
						</template>

						<template v-if="comparison">
							<div class="sim-panel__section-title sim-panel__section-title--sub">反事实策略对比</div>
							<table class="sim-panel__table">
								<thead>
									<tr><th>指标</th><th>基线</th><th>候选</th><th>差异</th></tr>
								</thead>
								<tbody>
									<tr v-for="(v, k) in comparison.diff" :key="k">
										<td>{{ metricLabel(k) }}</td>
										<td>{{ fmtVal(v.baseline) }}</td>
										<td>{{ fmtVal(v.candidate) }}</td>
										<td :class="deltaClass(v.delta)">{{ fmtDelta(v) }}</td>
									</tr>
								</tbody>
							</table>
							<div class="sim-panel__source">
								基线：{{ comparison.baseline_scenario.wave_strategy }} / {{ comparison.baseline_scenario.routing_strategy }} ·
								候选：{{ comparison.candidate_scenario.wave_strategy }} / {{ comparison.candidate_scenario.routing_strategy }}
							</div>
						</template>
					</section>
				</div>

				<div v-if="error" class="sim-panel__error">{{ error }}</div>
			</div>
		</div>
	</Teleport>
</template>

<script setup lang="ts">
import { ref, watch, computed } from 'vue';
import { ElMessage } from 'element-plus';
import aiApi from '/@/api/wms/ai';

const props = defineProps<{
	visible: boolean;
	warehouseCode?: string;
}>();
const emit = defineEmits<{ (e: 'update:visible', value: boolean): void }>();

// P0-3：SAVINGS 已被合成数据证伪（劣于 AUTO 6%-18%），从生产下拉移除，
// 仅保留诊断/实验用途；默认折叠，勾选「高级实验策略」后才可选，且必须二次确认。
const showExperimentalStrategies = ref(false);
const savedStrategies = ['AUTO', 'SKU', 'CATEGORY', 'PRIORITY'];
const remoteWaveStrategies = ref<string[]>([]);
const waveStrategies = computed<string[]>(() => {
	const base = remoteWaveStrategies.value.length
		? remoteWaveStrategies.value.filter((s) => s !== 'SAVINGS' && s !== 'SEED')
		: savedStrategies;
	return showExperimentalStrategies.value ? [...base, 'SAVINGS'] : [...base];
});
function strategyLabel(s: string): string {
	if (s === 'SAVINGS') return 'SAVINGS（实验/仅诊断）';
	if (s === 'SEED') return 'SEED（已废弃）';
	return s;
}
const routingStrategies = ref<string[]>(['NEAREST', 'S_SHAPE', 'RETURN']);
const cfg = ref({
	wave_strategy: 'AUTO',
	routing_strategy: 'NEAREST',
	order_multiplier: 1,
	device_limit: 0,
	virtual_agv_count: 0,
	breakdown_at_minute: 0,
	breakdown_duration_minutes: 0,
	breakdown_device: '',
	meters_per_grid: 0,
	walk_speed_m_per_min: 0,
	pick_minutes_per_stop: 0,
});
const running = ref(false);
const result = ref<any>(null);
const comparison = ref<any>(null);
const error = ref('');
const history = ref<Array<{ run_id: string; kind: string; scenario: any }>>([]);
const selectedRunId = ref('');

watch(() => props.visible, (v) => {
	if (v) {
		result.value = null;
		comparison.value = null;
		error.value = '';
		selectedRunId.value = '';
		void loadScenarios();
		void loadHistory();
	}
});

// 关闭实验策略时，若当前选中 SAVINGS 则回落到 AUTO，避免隐藏状态下仍用被证伪策略。
watch(showExperimentalStrategies, (enabled) => {
	if (!enabled && cfg.value.wave_strategy === 'SAVINGS') {
		cfg.value.wave_strategy = 'AUTO';
		ElMessage.warning('已关闭实验策略，波次策略已回落到 AUTO。');
	}
});

async function loadScenarios(): Promise<void> {
	try {
		const res: any = await aiApi.simulationScenarios();
		const data = res?.data ?? res;
		if (data?.wave_strategies?.length) remoteWaveStrategies.value = data.wave_strategies;
		if (data?.routing_strategies?.length) routingStrategies.value = data.routing_strategies;
		const defaults = data?.calibration_defaults;
		if (defaults) {
			for (const key of ['meters_per_grid', 'walk_speed_m_per_min', 'pick_minutes_per_stop'] as const) {
				if (!cfg.value[key] && Number(defaults[key]) > 0) cfg.value[key] = Number(defaults[key]);
			}
		}
	} catch {
		// 端点不可用时用内置策略清单，不影响面板可用性
	}
}

async function loadHistory(): Promise<void> {
	try {
		const res: any = await aiApi.simulationHistory();
		const data = res?.data ?? res;
		history.value = data?.items ?? [];
	} catch {
		history.value = [];
	}
}

async function replay(): Promise<void> {
	const id = selectedRunId.value;
	if (!id) return;
	error.value = '';
	try {
		const res: any = await aiApi.simulationResult(id);
		const record = res?.data ?? res;
		const payload = record.payload ?? record;
		if (record.kind === 'compare' || payload.comparison) {
			comparison.value = payload.comparison;
			result.value = payload.candidate;
		} else {
			comparison.value = null;
			result.value = payload;
		}
	} catch (e: any) {
		error.value = `回放失败：${e?.response?.data?.detail || e?.message || e}`;
	}
}

function payload(extra: Record<string, any> = {}) {
	return {
		warehouse_code: props.warehouseCode || '',
		order_multiplier: cfg.value.order_multiplier,
		device_limit: cfg.value.device_limit,
		virtual_agv_count: cfg.value.virtual_agv_count,
		breakdown_at_minute: cfg.value.breakdown_at_minute,
		breakdown_duration_minutes: cfg.value.breakdown_duration_minutes,
		breakdown_device: cfg.value.breakdown_device,
		meters_per_grid: cfg.value.meters_per_grid,
		walk_speed_m_per_min: cfg.value.walk_speed_m_per_min,
		pick_minutes_per_stop: cfg.value.pick_minutes_per_stop,
		...extra,
	};
}

async function run(): Promise<void> {
	running.value = true;
	error.value = '';
	comparison.value = null;
	try {
		const res: any = await aiApi.simulationRun(payload({
			wave_strategy: cfg.value.wave_strategy,
			routing_strategy: cfg.value.routing_strategy,
		}));
		result.value = res?.data ?? res;
	} catch (e: any) {
		error.value = `仿真失败：${e?.response?.data?.detail || e?.message || e}`;
	} finally {
		running.value = false;
		void loadHistory();
		const runId = (result.value as any)?.run_id;
		if (runId) selectedRunId.value = runId;
	}
}

async function runCompare(): Promise<void> {
	running.value = true;
	error.value = '';
	let newRunId = '';
	try {
		const calibration = {
			meters_per_grid: cfg.value.meters_per_grid,
			walk_speed_m_per_min: cfg.value.walk_speed_m_per_min,
			pick_minutes_per_stop: cfg.value.pick_minutes_per_stop,
		};
		const res: any = await aiApi.simulationCompare({
			warehouse_code: props.warehouseCode || '',
			baseline: { wave_strategy: 'AUTO', routing_strategy: 'NEAREST', virtual_agv_count: cfg.value.virtual_agv_count, ...calibration },
			candidate: {
				wave_strategy: cfg.value.wave_strategy,
				routing_strategy: cfg.value.routing_strategy,
				device_limit: cfg.value.device_limit,
				virtual_agv_count: cfg.value.virtual_agv_count,
				breakdown_device: cfg.value.breakdown_device,
				breakdown_at_minute: cfg.value.breakdown_at_minute,
				breakdown_duration_minutes: cfg.value.breakdown_duration_minutes,
				...calibration,
			},
		});
		const data = res?.data ?? res;
		comparison.value = data.comparison;
		result.value = data.candidate;
		newRunId = data?.run_id || '';
	} catch (e: any) {
		error.value = `对比失败：${e?.response?.data?.detail || e?.message || e}`;
	} finally {
		running.value = false;
		void loadHistory();
		if (newRunId) selectedRunId.value = newRunId;
	}
}

function close(): void {
	emit('update:visible', false);
}

function fmtDistance(v: any): string {
	return v === null || v === undefined ? '不可用' : String(v);
}
function fmtVal(v: any): string {
	if (v === null || v === undefined) return '—';
	return typeof v === 'number' ? String(v) : String(v);
}
function fmtDelta(v: any): string {
	if (v.delta === null || v.delta === undefined) return '—';
	const sign = v.delta > 0 ? '+' : '';
	const pct = v.delta_pct === null || v.delta_pct === undefined ? '' : ` (${sign}${v.delta_pct}%)`;
	return `${sign}${v.delta}${pct}`;
}
function deltaClass(delta: any): string {
	if (typeof delta !== 'number') return '';
	return delta < 0 ? 'is-good' : (delta > 0 ? 'is-bad' : '');
}
function metricLabel(k: string): string {
	const labels: Record<string, string> = {
		task_count: '任务数', makespan_minutes: '完工(分钟)', total_wait_minutes: '排队等待(分钟)',
		avg_wait_minutes: '平均等待(分钟)', total_distance_grids: '总距离(坐标格)',
		total_distance_meters: '总距离(米)', device_utilization: '设备利用率',
	};
	return labels[k] || k;
}
</script>

<style scoped>
.sim-panel__mask { position: fixed; inset: 0; z-index: 3000; background: rgba(0,0,0,0.6); display: flex; align-items: center; justify-content: center; }
.sim-panel { width: 1080px; max-width: 96vw; max-height: 90vh; display: flex; flex-direction: column; background: linear-gradient(160deg,#0d1b2a,#0a1420); border: 1px solid rgba(97,215,255,0.35); border-radius: 10px; box-shadow: 0 0 40px rgba(97,215,255,0.15); color: #d7e6f5; font-family: "Microsoft YaHei", sans-serif; }
.sim-panel__head { display: flex; align-items: center; justify-content: space-between; padding: 14px 20px; border-bottom: 1px solid rgba(97,215,255,0.2); background: rgba(97,215,255,0.05); }
.sim-panel__brand { display: flex; align-items: center; gap: 12px; }
.sim-panel__logo { padding: 4px 10px; border: 1px solid #61d7ff; border-radius: 4px; color: #61d7ff; font-weight: 700; letter-spacing: 1px; }
.sim-panel__brand strong { display: block; font-size: 16px; }
.sim-panel__brand small { display: block; color: #8aa6c0; font-size: 11px; margin-top: 2px; }
.sim-panel__close { background: transparent; border: none; color: #8aa6c0; font-size: 18px; cursor: pointer; }
.sim-panel__close:hover { color: #61d7ff; }
.sim-panel__body { display: flex; gap: 18px; padding: 18px 20px; overflow: auto; }
.sim-panel__config { width: 260px; flex-shrink: 0; display: flex; flex-direction: column; }
.sim-panel__result { flex: 1; min-width: 0; }
.sim-panel__section-title { color: #61d7ff; font-size: 13px; font-weight: 700; margin-bottom: 10px; padding-left: 8px; border-left: 3px solid #61d7ff; }
.sim-panel__section-title--sub { margin-top: 18px; }
.sim-panel__label { font-size: 12px; color: #a9c1e0; margin: 10px 0 4px; }
.sim-panel__select, .sim-panel__input { width: 100%; background: rgba(122,182,232,0.08); border: 1px solid rgba(97,215,255,0.25); border-radius: 4px; color: #d7e6f5; padding: 6px 8px; font-size: 12px; }
.sim-panel__range { width: 100%; accent-color: #61d7ff; }
.sim-panel__row { display: flex; gap: 8px; }
.sim-panel__hint { font-size: 11px; color: #6f8aa6; margin-top: 4px; }
.sim-panel__run, .sim-panel__compare { margin-top: 12px; padding: 9px; border-radius: 4px; border: 1px solid #61d7ff; cursor: pointer; font-size: 13px; font-weight: 700; }
.sim-panel__run { background: rgba(97,215,255,0.18); color: #61d7ff; }
.sim-panel__compare { background: transparent; color: #a9c1e0; border-color: rgba(97,215,255,0.35); }
.sim-panel__run:disabled, .sim-panel__compare:disabled { opacity: 0.5; cursor: not-allowed; }
.sim-panel__empty { color: #6f8aa6; font-size: 13px; padding: 40px 0; text-align: center; }
.sim-panel__metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.sim-panel__metric { background: rgba(122,182,232,0.08); border: 1px solid rgba(97,215,255,0.18); border-radius: 6px; padding: 10px; text-align: center; }
.sim-panel__metric i { display: block; font-style: normal; font-size: 20px; color: #61d7ff; font-weight: 700; }
.sim-panel__metric span { display: block; font-size: 11px; color: #8aa6c0; margin-top: 4px; }
.sim-panel__warnings { margin-top: 12px; }
.sim-panel__warn { background: rgba(242,178,28,0.1); border-left: 3px solid #f2b21c; color: #f2c96b; padding: 6px 10px; font-size: 11px; margin-bottom: 4px; }
.sim-panel__timeline { max-height: 220px; overflow: auto; border: 1px solid rgba(97,215,255,0.15); border-radius: 6px; }
.sim-panel__tl-row { display: flex; gap: 10px; padding: 5px 10px; font-size: 11px; border-bottom: 1px solid rgba(122,182,232,0.08); }
.sim-panel__tl-row:last-child { border-bottom: none; }
.sim-panel__tl-time { color: #61d7ff; width: 40px; flex-shrink: 0; }
.sim-panel__tl-event { width: 56px; flex-shrink: 0; color: #a9c1e0; }
.sim-panel__tl-event[data-kind="设备停机"] { color: #f2b21c; }
.sim-panel__tl-obj { width: 90px; flex-shrink: 0; color: #b8d4ee; }
.sim-panel__tl-detail { color: #8aa6c0; }
.sim-panel__source { margin-top: 10px; font-size: 11px; color: #6f8aa6; }
.sim-panel__table { width: 100%; border-collapse: collapse; font-size: 12px; }
.sim-panel__table th, .sim-panel__table td { border: 1px solid rgba(97,215,255,0.15); padding: 6px 8px; text-align: center; }
.sim-panel__table th { background: rgba(97,215,255,0.08); color: #61d7ff; }
.sim-panel__table td:first-child { text-align: left; color: #a9c1e0; }
.sim-panel__table .is-good { color: #4ade80; }
.sim-panel__table .is-bad { color: #f87171; }
.sim-panel__error { margin: 0 20px 16px; padding: 8px 10px; background: rgba(248,113,113,0.1); border-left: 3px solid #f87171; color: #fca5a5; font-size: 12px; }
</style>
