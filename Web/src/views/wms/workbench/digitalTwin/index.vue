<template>
	<div class="twin-page">
		<div class="twin-head">
			<div class="twin-title">
				<span class="twin-logo">DT</span>
				<div>
					<strong>数字孪生调度台</strong>
					<small>建筑级真实布局 · 软件仿真调度 · 全部能力带数据来源标注（不写入 WMS）</small>
				</div>
			</div>
			<div class="twin-head-actions">
				<el-select v-model="warehouseId" placeholder="全部仓库" clearable size="small" class="twin-select" @change="loadSnapshot">
					<el-option v-for="item in warehouses" :key="item.id" :label="item.name" :value="item.id" />
				</el-select>
				<el-button type="primary" size="small" :loading="running" @click="runSimulation">运行调度仿真</el-button>
			</div>
		</div>

		<div class="twin-body">
			<div class="twin-main">
				<div ref="sceneHost" class="twin-scene"></div>
				<div class="twin-timeline">
					<span class="twin-timeline-label">仿真时刻</span>
					<el-button size="small" :icon="playing ? 'ele-VideoPause' : 'ele-VideoPlay'" @click="togglePlay">{{ playing ? '暂停' : '播放' }}</el-button>
					<el-slider v-model="currentMinute" :min="0" :max="maxMinute" :step="0.1" :show-tooltip="false" class="twin-slider" />
					<span class="twin-timeline-value">{{ currentMinute.toFixed(1) }}′ / {{ maxMinute.toFixed(1) }}′</span>
					<el-select v-model="playSpeed" size="small" class="twin-speed">
						<el-option label="1×" :value="1" />
						<el-option label="2×" :value="2" />
						<el-option label="4×" :value="4" />
					</el-select>
				</div>
			</div>

			<aside class="twin-side">
				<el-tabs v-model="activeTab" class="twin-tabs">
					<el-tab-pane label="调度仿真" name="schedule">
						<div class="twin-section-title">调度场景</div>
						<label class="twin-label">波次策略</label>
						<el-select v-model="cfg.wave_strategy" size="small" class="twin-full">
							<el-option v-for="s in waveStrategies" :key="s" :label="s" :value="s" />
						</el-select>
						<label class="twin-label">路径策略</label>
						<el-select v-model="cfg.routing_strategy" size="small" class="twin-full">
							<el-option v-for="s in routingStrategies" :key="s" :label="s" :value="s" />
						</el-select>
						<label class="twin-label">虚拟 AGV：{{ cfg.virtual_agv_count }} 台</label>
						<el-slider v-model="cfg.virtual_agv_count" :min="0" :max="10" :step="1" />
						<label class="twin-label">每格米数：{{ cfg.meters_per_grid || '未标定' }}</label>
						<el-input-number v-model="cfg.meters_per_grid" :min="0" :step="0.5" size="small" class="twin-full" :controls="false" />
						<div class="twin-src twin-src--sim">软件仿真 · 不接真实硬件</div>
						<div class="twin-section-title twin-section-title--sub">运行指标</div>
						<div class="twin-metrics">
							<div class="twin-metric"><i>{{ result?.metrics?.task_count ?? 0 }}</i><span>调度任务</span></div>
							<div class="twin-metric"><i>{{ result?.metrics?.makespan_minutes ?? 0 }}</i><span>完工(分钟)</span></div>
							<div class="twin-metric"><i>{{ result?.metrics?.total_wait_minutes ?? 0 }}</i><span>堆垛机等待</span></div>
							<div class="twin-metric"><i>{{ result?.metrics?.total_agv_wait_minutes ?? 0 }}</i><span>AGV 等待</span></div>
						</div>
						<div v-if="result?.warnings?.length" class="twin-warnings">
							<div v-for="(w, i) in result.warnings" :key="i" class="twin-warn">⚠ {{ w }}</div>
						</div>
						<div class="twin-section-title twin-section-title--sub">调度明细</div>
						<div class="twin-task-list">
							<div v-for="(item, i) in schedule" :key="i" class="twin-task" :class="taskClass(item)" @click="seekTo(item)">
								<span class="twin-task-no">{{ item.wave_no }}</span>
								<span class="twin-task-device">{{ item.device_code }}{{ item.agv_id ? ' / ' + item.agv_id : '' }}</span>
								<span class="twin-task-time">{{ item.start_minute.toFixed(1) }}′ → {{ item.finish_minute.toFixed(1) }}′</span>
								<span class="twin-task-state">{{ taskText(item) }}</span>
							</div>
							<div v-if="!schedule.length" class="twin-hint">运行仿真后显示任务分配与设备占用</div>
						</div>
					</el-tab-pane>

					<el-tab-pane label="MAPF拥堵" name="mapf">
						<div class="twin-section-title">多智能体时序拥堵</div>
						<label class="twin-label">虚拟 AGV：{{ mapfCfg.agv_count }} 台</label>
						<el-slider v-model="mapfCfg.agv_count" :min="1" :max="12" :step="1" />
						<label class="twin-label">求解器</label>
						<el-select v-model="mapfCfg.algorithm" size="small" class="twin-full">
							<el-option v-for="s in ['prioritized','wcbs','cbs','lacam','lns','pibt']" :key="s" :label="s" :value="s" />
						</el-select>
						<el-button size="small" type="primary" class="twin-full twin-btn" :loading="mapfRunning" @click="runMapf">规划无冲突路径</el-button>
						<div class="twin-src twin-src--sim">软件仿真 · pymapf(MIT) · 非真实 AGV 遥测</div>
						<div v-if="mapf && mapf.ok" class="twin-metrics twin-metrics--mt">
							<div class="twin-metric"><i>{{ mapf.agent_count }}</i><span>规划 AGV</span></div>
							<div class="twin-metric"><i>{{ mapf.makespan }}</i><span>完工步数</span></div>
							<div class="twin-metric"><i>{{ mapf.wait_steps_total }}</i><span>避让等待</span></div>
							<div class="twin-metric"><i>{{ mapf.congested_cells }}</i><span>拥堵格数</span></div>
						</div>
						<div v-if="mapf && mapf.congestion_hotspots?.length" class="twin-sub-title">拥堵热区（场景红色柱）</div>
						<div v-for="(h, i) in mapf?.congestion_hotspots || []" :key="i" class="twin-kv">
							<span>格 {{ h.grid.join('-') }}</span><b>{{ h.pass_count }} 次经过</b>
						</div>
						<div v-if="mapf && !mapf.ok" class="twin-warn">⚠ {{ mapf.error }}</div>
						<div class="twin-hint">路径与红色拥堵柱已叠加到 3D 场景；真实库位多层/双深位映射到同一巷道平面格。</div>
					</el-tab-pane>

					<el-tab-pane label="联合建模" name="jobasrp">
						<div class="twin-section-title">JOBASRP 分批+路径联合优化</div>
						<label class="twin-label">单批最多订单：{{ jobasrpCfg.max_batch_size }}</label>
						<el-slider v-model="jobasrpCfg.max_batch_size" :min="1" :max="8" :step="1" />
						<label class="twin-label">批次切换成本：{{ jobasrpCfg.switch_cost }}</label>
						<el-input-number v-model="jobasrpCfg.switch_cost" :min="0" :step="0.5" size="small" class="twin-full" :controls="false" />
						<el-button size="small" type="primary" class="twin-full twin-btn" :loading="jobasrpRunning" @click="runJobasrp">运行联合优化</el-button>
						<div class="twin-src twin-src--sim">软件仿真 · 启发式(非精确最优)</div>
						<div v-if="jobasrp && jobasrp.ok" class="twin-metrics twin-metrics--mt">
							<div class="twin-metric"><i>{{ jobasrp.order_count }}</i><span>订单数</span></div>
							<div class="twin-metric"><i>{{ jobasrp.batch_count }}</i><span>批次数</span></div>
							<div class="twin-metric"><i>{{ jobasrp.improvement_pct }}%</i><span>较单独拣改善</span></div>
							<div class="twin-metric"><i>{{ jobasrp.accepted_swaps }}</i><span>改进交换</span></div>
						</div>
						<div v-for="(b, i) in jobasrp?.plan || []" :key="i" class="twin-batch">
							<div class="twin-batch-head">批次 {{ i + 1 }} · {{ b.order_count }} 单 · {{ b.batch_distance_grids }} 格</div>
							<div class="twin-batch-body">{{ b.order_numbers.join('、') }}</div>
						</div>
						<div v-if="jobasrp && !jobasrp.ok" class="twin-warn">⚠ {{ jobasrp.error }}</div>
					</el-tab-pane>

					<el-tab-pane label="硬件接口" name="hardware">
						<div class="twin-section-title">设备实时信号（OPC UA）</div>
						<el-button size="small" class="twin-full twin-btn" :loading="signalRunning" @click="loadSignals">读取设备信号</el-button>
						<div :class="['twin-src', sourceClass(signals?.source)]">{{ sourceText(signals?.source) }}</div>
						<div v-if="signals" class="twin-kv"><span>连接状态</span><b>{{ signals.connected ? '已连接' : '未连接' }}</b></div>
						<div v-if="signals" class="twin-kv"><span>端点</span><b>{{ signals.endpoint || '—' }}</b></div>
						<div v-if="signals" class="twin-hint">{{ signals.note }}</div>
						<div class="twin-section-title twin-section-title--sub">AGV 调度接口</div>
						<div class="twin-agv-row">
							<el-input v-model="agvCmd.agv_id" size="small" placeholder="AGV-1" class="twin-agv-input" />
							<el-input v-model="agvCmd.target" size="small" placeholder="目标库位" class="twin-agv-input" />
						</div>
						<div class="twin-agv-row">
							<el-button size="small" @click="agvAction('assign')">下发任务</el-button>
							<el-button size="small" @click="agvAction('status')">查询状态</el-button>
							<el-button size="small" @click="agvAction('cancel')">取消任务</el-button>
						</div>
						<div class="twin-src twin-src--sim">仿真适配器 · 只登记命令不接真实硬件</div>
						<div v-for="(a, i) in agvStatus?.agvs || []" :key="i" class="twin-kv">
							<span>{{ a.agv_id }}</span><b>{{ a.state }}{{ a.target ? ' → ' + a.target : '' }}</b>
						</div>
						<div class="twin-section-title twin-section-title--sub">视觉识别接口</div>
						<el-select v-model="visionScene" size="small" class="twin-full">
							<el-option label="拣选 picking" value="picking" />
							<el-option label="码垛 palletizing" value="palletizing" />
							<el-option label="盘点 inventory" value="inventory" />
						</el-select>
						<el-input v-model="visionPath" size="small" placeholder="图片路径（样例验证）" class="twin-full twin-btn" />
						<el-button size="small" class="twin-full twin-btn" :loading="visionRunning" @click="runVision">识别样例</el-button>
						<div class="twin-src twin-src--sample">样例验证 · 非现场摄像头</div>
						<div v-if="vision" class="twin-hint">{{ vision.note }}；{{ vision.recognized ? '已识别 ' + (vision.ocr?.text || '').length + ' 字符' : (vision.reason || '未识别') }}</div>
					</el-tab-pane>
				</el-tabs>
			</aside>
		</div>
		<div v-if="error" class="twin-error">{{ error }}</div>
	</div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import { wmsBoard3DApi } from '/@/api/wms';
import aiApi from '/@/api/wms/ai';
import type { Board3DState } from '../rack3d/types';
import { TwinScene, type TwinScheduleItem, type TwinMapfResult } from './twinScene';

const waveStrategies = ref<string[]>(['AUTO', 'SKU', 'CATEGORY', 'PRIORITY', 'SAVINGS', 'SEED']);
const routingStrategies = ref<string[]>(['NEAREST', 'S_SHAPE', 'RETURN']);
const cfg = ref({ wave_strategy: 'AUTO', routing_strategy: 'NEAREST', virtual_agv_count: 2, meters_per_grid: 0 });
const mapfCfg = ref({ agv_count: 4, algorithm: 'prioritized' });
const jobasrpCfg = ref({ max_batch_size: 4, switch_cost: 2 });
const activeTab = ref('schedule');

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

const mapf = ref<TwinMapfResult | null>(null);
const mapfRunning = ref(false);
const jobasrp = ref<any>(null);
const jobasrpRunning = ref(false);
const signals = ref<any>(null);
const signalRunning = ref(false);
const agvCmd = ref({ agv_id: 'AGV-1', target: '', task_no: '' });
const agvStatus = ref<any>(null);
const visionScene = ref('picking');
const visionPath = ref('');
const vision = ref<any>(null);
const visionRunning = ref(false);

const sceneHost = ref<HTMLElement | null>(null);
let scene: TwinScene | null = null;
let playTimer: number | undefined;

onMounted(() => {
	if (sceneHost.value) scene = new TwinScene(sceneHost.value);
	void loadSnapshot();
	void loadScenarios();
});

onBeforeUnmount(() => {
	stopPlay();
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
		// 该项目 request 返回完整 axios response，业务数据在 res.data.result（与 rack3d 页同口径）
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
		if (!schedule.value.length) ElMessage.warning('本次仿真没有可回放的调度任务');
	} catch (e: any) {
		error.value = `仿真失败：${e?.response?.data?.detail || e?.message || e}`;
	} finally {
		running.value = false;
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
	signalRunning.value = true;
	try {
		const res: any = await aiApi.twinDeviceSignals();
		signals.value = res?.data ?? res;
	} catch (e: any) {
		ElMessage.error(`读取设备信号失败：${e?.message || e}`);
	} finally {
		signalRunning.value = false;
	}
}

async function agvAction(command: string): Promise<void> {
	try {
		const res: any = await aiApi.twinAgv({
			command, agv_id: agvCmd.value.agv_id, target: agvCmd.value.target, task_no: agvCmd.value.task_no,
		});
		const data = res?.data ?? res;
		if (!data?.ok) return ElMessage.warning(data?.error || 'AGV 命令未成功');
		ElMessage.success(command === 'status' ? '已查询仿真状态' : '已登记仿真命令（未下发真实硬件）');
		const s: any = await aiApi.twinAgv({ command: 'status' });
		agvStatus.value = s?.data ?? s;
	} catch (e: any) {
		ElMessage.error(`AGV 命令失败：${e?.message || e}`);
	}
}

async function runVision(): Promise<void> {
	if (!visionPath.value.trim()) return ElMessage.warning('请填写样例图片路径');
	visionRunning.value = true;
	try {
		const res: any = await aiApi.twinVision({ image_path: visionPath.value, scene: visionScene.value });
		vision.value = res?.data ?? res;
	} catch (e: any) {
		ElMessage.error(`视觉识别失败：${e?.message || e}`);
	} finally {
		visionRunning.value = false;
	}
}

function sourceClass(source?: string): string {
	if (source === 'real') return 'twin-src--real';
	if (source === 'simulation') return 'twin-src--sim';
	if (source === 'sample') return 'twin-src--sample';
	return 'twin-src--off';
}

function sourceText(source?: string): string {
	return ({ real: '真实设备信号', simulation: '仿真/本地服务器', sample: '样例验证', unconnected: '未连接' } as Record<string, string>)[source || ''] || '未知来源';
}

function applyScene(): void {
	if (!scene || !snapshot.value) return;
	scene.setState(snapshot.value, schedule.value);
	scene.setTime(currentMinute.value);
}

function togglePlay(): void {
	if (playing.value) stopPlay();
	else {
		playing.value = true;
		playTimer = window.setInterval(() => {
			currentMinute.value = Number((currentMinute.value + 0.1 * playSpeed.value).toFixed(2));
			if (currentMinute.value >= maxMinute.value) currentMinute.value = 0;
		}, 100);
	}
}

function stopPlay(): void {
	playing.value = false;
	if (playTimer !== undefined) window.clearInterval(playTimer);
	playTimer = undefined;
}

function seekTo(item: TwinScheduleItem): void {
	stopPlay();
	currentMinute.value = item.start_minute;
}

function taskText(item: TwinScheduleItem): string {
	if (currentMinute.value < item.arrive_minute) return '待到达';
	if (currentMinute.value < item.start_minute) return '排队';
	if (currentMinute.value < item.stacker_finish_minute) return '堆垛机作业';
	if (currentMinute.value < item.finish_minute) return 'AGV 搬运';
	return '完成';
}

function taskClass(item: TwinScheduleItem): string {
	const state = taskText(item);
	return state === '完成' ? 'is-done' : state === 'AGV 搬运' ? 'is-agv' : state === '排队' ? 'is-wait' : '';
}

watch(currentMinute, (value) => scene?.setTime(value));
</script>

<style scoped>
.twin-page { height: calc(100vh - 96px); min-height: 620px; display: flex; flex-direction: column; background: #061521; color: #d7e6f5; font-family: "Microsoft YaHei", sans-serif; }
.twin-head { display: flex; align-items: center; justify-content: space-between; padding: 10px 16px; border-bottom: 1px solid rgba(97,215,255,.22); background: rgba(97,215,255,.05); }
.twin-title { display: flex; align-items: center; gap: 10px; }
.twin-logo { padding: 4px 9px; border: 1px solid #61d7ff; border-radius: 4px; color: #61d7ff; font-weight: 700; letter-spacing: 1px; }
.twin-title strong { font-size: 15px; }
.twin-title small { display: block; font-size: 11px; color: #8aa6c0; margin-top: 2px; }
.twin-head-actions { display: flex; gap: 8px; }
.twin-select { width: 170px; }
.twin-body { flex: 1; display: flex; min-height: 0; }
.twin-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.twin-scene { flex: 1; min-height: 0; }
.twin-timeline { display: flex; align-items: center; gap: 10px; padding: 8px 14px; border-top: 1px solid rgba(97,215,255,.18); }
.twin-timeline-label, .twin-timeline-value { font-size: 11px; color: #8aa6c0; white-space: nowrap; }
.twin-slider { flex: 1; }
.twin-speed { width: 76px; }
.twin-side { width: 320px; flex-shrink: 0; overflow: auto; padding: 6px 12px 12px; border-left: 1px solid rgba(97,215,255,.18); background: rgba(6,21,33,.9); }
.twin-tabs :deep(.el-tabs__header) { margin-bottom: 8px; }
.twin-tabs :deep(.el-tabs__item) { color: #8aa6c0; font-size: 12px; }
.twin-tabs :deep(.el-tabs__item.is-active) { color: #61d7ff; }
.twin-tabs :deep(.el-tabs__active-bar) { background-color: #61d7ff; }
.twin-section-title { color: #61d7ff; font-size: 12px; font-weight: 700; padding-left: 7px; border-left: 3px solid #61d7ff; margin: 6px 0 8px; }
.twin-section-title--sub { margin-top: 14px; }
.twin-sub-title { color: #a9c1e0; font-size: 11px; margin: 10px 0 4px; }
.twin-label { display: block; font-size: 11px; color: #a9c1e0; margin: 9px 0 4px; }
.twin-full { width: 100%; }
.twin-btn { margin-top: 8px; }
.twin-src { font-size: 10px; padding: 5px 8px; border-left: 3px solid #6f8aa6; background: rgba(122,182,232,.08); margin-top: 8px; border-radius: 3px; }
.twin-src--sim { color: #f2c96b; border-color: #f2b21c; background: rgba(242,178,28,.08); }
.twin-src--real { color: #4ade80; border-color: #4ade80; background: rgba(74,222,128,.08); }
.twin-src--sample { color: #c4b5fd; border-color: #a78bfa; background: rgba(167,139,250,.08); }
.twin-src--off { color: #94a3b8; }
.twin-hint { font-size: 10px; color: #6f8aa6; margin-top: 6px; line-height: 1.5; }
.twin-metrics { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
.twin-metrics--mt { margin-top: 10px; }
.twin-metric { background: rgba(122,182,232,.08); border: 1px solid rgba(97,215,255,.18); border-radius: 5px; padding: 8px; text-align: center; }
.twin-metric i { display: block; font-style: normal; font-size: 17px; color: #61d7ff; font-weight: 700; }
.twin-metric span { display: block; font-size: 10px; color: #8aa6c0; margin-top: 2px; }
.twin-warnings { margin-top: 10px; }
.twin-warn { background: rgba(242,178,28,.1); border-left: 3px solid #f2b21c; color: #f2c96b; font-size: 10px; padding: 5px 7px; margin-bottom: 4px; line-height: 1.5; }
.twin-task-list { max-height: 220px; overflow: auto; border: 1px solid rgba(97,215,255,.14); border-radius: 5px; }
.twin-task { display: grid; grid-template-columns: 1fr auto; gap: 2px 6px; padding: 6px 8px; border-bottom: 1px solid rgba(122,182,232,.08); cursor: pointer; font-size: 10px; }
.twin-task:hover { background: rgba(97,215,255,.08); }
.twin-task-no { color: #b8d4ee; font-weight: 700; }
.twin-task-device, .twin-task-time { color: #8aa6c0; }
.twin-task-state { color: #61d7ff; text-align: right; }
.twin-task.is-wait .twin-task-state { color: #f2b21c; }
.twin-task.is-agv .twin-task-state { color: #4ade80; }
.twin-task.is-done .twin-task-state { color: #6f8aa6; }
.twin-kv { display: flex; justify-content: space-between; gap: 8px; font-size: 10px; color: #8aa6c0; padding: 4px 2px; border-bottom: 1px dashed rgba(122,182,232,.1); }
.twin-kv b { color: #b8d4ee; text-align: right; }
.twin-batch { border: 1px solid rgba(97,215,255,.14); border-radius: 4px; padding: 6px 8px; margin-top: 6px; }
.twin-batch-head { font-size: 10px; color: #61d7ff; font-weight: 700; }
.twin-batch-body { font-size: 10px; color: #8aa6c0; margin-top: 3px; line-height: 1.4; word-break: break-all; }
.twin-agv-row { display: flex; gap: 6px; margin-top: 6px; }
.twin-agv-row .el-button { flex: 1; margin: 0; }
.twin-agv-input { flex: 1; }
.twin-error { margin: 6px 14px 10px; padding: 7px 9px; background: rgba(248,113,113,.1); border-left: 3px solid #f87171; color: #fca5a5; font-size: 11px; }
</style>
