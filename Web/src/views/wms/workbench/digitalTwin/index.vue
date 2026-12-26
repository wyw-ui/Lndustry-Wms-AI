<template>
	<div class="screen">
		<!-- 顶部标题栏 -->
		<header class="screen-head">
			<div class="screen-head__side">
				<span class="screen-head__chip">WMS · AI</span>
				<span class="screen-head__tag">数字孪生 · 真实快照驱动</span>
			</div>
			<div class="screen-head__title">
				<span class="screen-head__glow"></span>
				数字孪生智慧仓储管理平台
			</div>
			<div class="screen-head__side screen-head__side--right">
				<span class="screen-head__mode" :class="{ 'is-replay': schedule.length > 0 }">{{ schedule.length ? '仿真回放' : '实时快照' }}</span>
				<span class="screen-head__time">{{ clock }}</span>
			</div>
		</header>

		<div class="screen-body">
			<!-- 左侧 HUD -->
			<aside class="hud hud--left">
				<div class="hud-panel hud-panel--gauge hud-panel--hero">
					<div class="hud-panel__head">
						<div>
							<div class="hud-panel__title">仓库容量</div>
							<div class="hud-panel__sub">真实快照 · 共 {{ totalCells }} 个库位</div>
						</div>
						<span class="hud-badge">LIVE</span>
					</div>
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
						<div class="gauge__stat"><span>有货</span><b>{{ cargoCells }}</b></div>
						<div class="gauge__stat"><span>空托</span><b>{{ palletOnlyCells }}</b></div>
						<div class="gauge__stat"><span>空闲</span><b>{{ emptyCells }}</b></div>
					</div>
				</div>

				<div class="hud-panel">
					<div class="hud-panel__head">
						<div>
							<div class="hud-panel__title">在途任务概况</div>
							<div class="hud-panel__sub">真实快照 · 当前未完工任务</div>
						</div>
						<span class="hud-badge">{{ taskStats.total }} 项</span>
					</div>
					<div class="device-grid">
						<div class="device-item"><span class="device-item__ico">执</span><div class="device-item__meta"><b>{{ taskStats.running }}</b><small>执行中</small></div></div>
						<div class="device-item"><span class="device-item__ico">待</span><div class="device-item__meta"><b>{{ taskStats.waiting }}</b><small>待处理</small></div></div>
						<div class="device-item"><span class="device-item__ico">完</span><div class="device-item__meta"><b>{{ taskStats.deviceDone }}</b><small>设备完成</small></div></div>
						<div class="device-item"><span class="device-item__ico">异</span><div class="device-item__meta"><b>{{ taskStats.failed }}</b><small>异常</small></div></div>
					</div>
					<div class="task-type-row">
						<span>入库 <b>{{ taskStats.inbound }}</b></span>
						<span>出库 <b>{{ taskStats.outbound }}</b></span>
						<span>移库 <b>{{ taskStats.move }}</b></span>
					</div>
				</div>

				<div class="hud-panel hud-panel--chart">
					<div class="hud-panel__head">
						<div>
							<div class="hud-panel__title">{{ chartTitles.line }}</div>
							<div class="hud-panel__sub">{{ chartTitles.lineSub }}</div>
						</div>
					</div>
					<div ref="lineChartDom" class="chart"></div>
				</div>

				<div class="hud-panel">
					<div class="hud-panel__head">
						<div>
							<div class="hud-panel__title">巷道库位占用</div>
							<div class="hud-panel__sub">真实快照 · 按堆垛机巷道统计</div>
						</div>
					</div>
					<div class="mini-bars">
						<div v-for="a in aisleLoads" :key="a.id" class="mini-bar">
							<span class="mini-bar__label" :title="`${a.name}${a.stacker ? ' · ' + a.stacker : ''}`">{{ a.name }}</span>
							<div class="mini-bar__track"><div class="mini-bar__fill" :style="{ width: a.pct + '%' }"></div></div>
							<span class="mini-bar__num">{{ a.used }}/{{ a.total }}<em>{{ a.pct }}%</em></span>
						</div>
					</div>
					<div v-if="!aisleLoads.length" class="hud-hint">加载真实库位后显示</div>
				</div>
			</aside>

			<!-- 中间 3D 场景 -->
			<main class="screen-center">
				<div ref="sceneHost" class="twin-scene"></div>

				<!-- 场景内浮动标签 -->
				<div class="scene-float scene-float--tl">
					<span class="scene-float__dot"></span>
					实时 3D · {{ snapshot?.warehouseName || '全部仓库' }}
					<span class="scene-float__src">布局/库位/任务=真实快照</span>
				</div>
				<div class="scene-float scene-float--tr">
					<span class="scene-float__dot" :class="{ 'scene-float__dot--amber': schedule.length > 0 }"></span>
					{{ schedule.length ? '软件仿真回放' : '实时快照 · 设备演示动画' }}
					<span class="scene-float__src">{{ signals ? sourceText(signals.source) : '读取中' }}</span>
				</div>

				<!-- 选中库位信息卡 -->
				<!-- 回放解说：当前时刻每台 AGV 在做什么，让"放了什么"看得懂 -->
				<div v-if="schedule.length" class="replay-caption">
					<div class="replay-caption__head">
						<span class="replay-caption__dot" :class="{ 'is-live': playing }"></span>
						<b>{{ playing ? '正在回放' : replayEnded ? '回放结束' : '回放暂停' }}</b>
						<span class="replay-caption__progress">第 {{ currentMinute.toFixed(1) }} 分钟 · 已完成 {{ replayProgress.done }}/{{ replayProgress.total }} 单</span>
					</div>
					<div class="replay-caption__list">
						<div v-for="line in replayCaption" :key="line.key" class="replay-caption__line" :class="'is-' + line.phase">
							<span class="replay-caption__tag">{{ line.tag }}</span>
							<span class="replay-caption__text">{{ line.text }}</span>
						</div>
						<div v-if="!replayCaption.length" class="replay-caption__idle">此刻无执行中的搬运动作，拖动时间轴查看其它时刻</div>
					</div>
					<div class="replay-caption__foot">软件仿真 · 不写入 WMS · 速度 {{ playSpeed }}×</div>
				</div>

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

				<!-- 底部：仿真回放时间轴（仅回放模式）+ 视角切换 -->
				<div class="screen-bottom">
					<div v-if="schedule.length" class="twin-timeline">
						<el-button size="small" type="primary" @click="toggleReplay">{{ playing ? '暂停' : replayEnded ? '重播' : '继续' }}</el-button>
						<el-slider v-model="currentMinute" :min="0" :max="maxMinute" :step="0.1" :show-tooltip="false" class="twin-slider" @input="onScrubReplay" />
						<span class="twin-timeline-value">{{ currentMinute.toFixed(1) }} / {{ maxMinute.toFixed(1) }} 分钟</span>
						<span class="twin-speed" title="回放速度">
							<button v-for="sp in speedOptions" :key="sp" :class="{ 'is-active': playSpeed === sp }" @click="playSpeed = sp">{{ sp }}×</button>
						</span>
						<el-button size="small" @click="stepNextEvent">下一事件 ›</el-button>
						<el-button size="small" @click="restoreLive">退出回放</el-button>
					</div>
					<div class="screen-nav">
						<button v-for="v in screenViews" :key="v.key" :class="['screen-nav__btn', { 'is-active': screenView === v.key }]" @click="switchView(v.key)">
							<span class="screen-nav__ico">{{ v.icon }}</span>{{ v.label }}
						</button>
					</div>
				</div>
			</main>

			<!-- 右侧 HUD -->
			<aside class="hud hud--right">
				<div class="hud-panel hud-panel--console-entry">
					<button class="console-entry" @click="ctrlOpen = true">
						<span class="console-entry__icon">控</span>
						<span class="console-entry__main">
							<b>仿真控制台</b>
							<small>{{ consoleSummary }}</small>
						</span>
						<span class="console-entry__arrow">›</span>
					</button>
				</div>

				<div class="hud-panel hud-panel--signal">
					<div class="hud-panel__head">
						<div>
							<div class="hud-panel__title">设备信号</div>
							<div class="hud-panel__sub">后台 OPC UA · 自动刷新</div>
						</div>
						<span class="signal-dot" :class="signalClass"></span>
					</div>
					<div class="signal-row"><span>来源</span><b>{{ signals ? sourceText(signals.source) : '读取中' }}</b></div>
					<div class="signal-row"><span>连接</span><b>{{ signals?.connected ? '已连接' : '未连接' }}</b></div>
					<div class="signal-note">{{ signals?.note || '正在读取后台设备信号…' }}</div>
				</div>

				<div class="hud-panel">
					<div class="hud-panel__head">
						<div>
							<div class="hud-panel__title">{{ schedule.length ? '仿真任务列表' : '实时任务列表' }}</div>
							<div class="hud-panel__sub">{{ schedule.length ? `软件仿真 · 共 ${schedule.length} 条` : `真实快照 · 在途 ${taskRows.length} 条` }}</div>
						</div>
					</div>
					<div class="info-table">
						<div class="info-table__head"><span>任务号</span><span>设备</span><span>类型</span><span>状态</span></div>
						<div v-for="(row, i) in taskRows" :key="i" class="info-table__row">
							<span class="info-table__no" :title="row.no">{{ row.no }}</span>
							<span :title="row.device">{{ row.device }}</span>
							<span>{{ row.type }}</span>
							<span><em :class="['info-table__pill', row.cls]">{{ row.status }}</em></span>
						</div>
						<div v-if="!taskRows.length" class="hud-hint">当前没有在途任务</div>
					</div>
				</div>

				<div class="hud-panel hud-panel--chart">
					<div class="hud-panel__head">
						<div>
							<div class="hud-panel__title">{{ chartTitles.bar }}</div>
							<div class="hud-panel__sub">{{ chartTitles.barSub }}</div>
						</div>
					</div>
					<div ref="barChartDom" class="chart"></div>
				</div>

				<div class="hud-panel hud-panel--note">
					<div class="hud-panel__title">数据说明</div>
					<p>布局/库位/托盘/巷道/在途任务全部来自 WMS 真实快照，每 15 秒增量刷新（占用变化只重绘托盘货箱层，不重置动画）；场景内任务连线只画执行中（蓝）/设备完成（绿）/异常（红）任务，待处理积压见右侧任务列表与左侧概况；设备动作动画为程序化演示（未接现场 PLC/AGV 实时点位）；仿真结果为软件计算，不写入 WMS；视觉、单据为样例验证。</p>
				</div>
			</aside>
		</div>

		<!-- 仿真控制台：点击右侧入口后弹出，不改变 3D 场景本身 -->
		<el-dialog v-model="ctrlOpen" class="twin-console-dialog" modal-class="twin-console-overlay" width="min(560px, 92vw)" top="0" append-to-body :close-on-click-modal="false">
			<template #header>
				<div class="console-head">
					<div>
						<div class="console-head__title">仿真控制台</div>
						<div class="console-head__sub">软件仿真 · 不写入 WMS · 结果用于演示与方案比较</div>
					</div>
					<span class="console-head__badge">先看这里</span>
				</div>
			</template>

			<div class="console-intro">
				<b>怎么用：</b>先选下面的仿真条件 → 点「运行仿真并回到 3D 回放」看效果 → 再看「方案对比」了解换策略后的差异。其他页签是设备、视觉、单据和收益的接入验证，不影响 WMS 数据。
			</div>

			<section class="console-section">
				<div class="console-section__head"><span>01</span><b>本次仿真条件</b><small>不确定就保持默认</small></div>
				<div class="console-fields">
					<div class="console-field">
						<label>波次策略</label>
						<el-select v-model="cfg.wave_strategy" size="large" popper-class="twin-popper">
							<el-option v-for="s in visibleWaveStrategies" :key="s" :label="waveText(s)" :value="s" />
						</el-select>
						<label class="console-field__check">
							<input type="checkbox" v-model="showExperimentalStrategies" /> 显示高级实验策略（SAVINGS 仅诊断）
						</label>
						<small v-if="showExperimentalStrategies">SAVINGS 已自动降级为实验/仅诊断（与 SEED 同等待遇，不参与默认推荐）：连续 ≥2 批劣于 AUTO 超过 10%，是否仅适用「节约步行优先、允许拆单/延迟」须业务签字。</small>
						<small>决定哪些订单合成一个波次。先看整体效果选「自动推荐」。合成数据只证明框架弹性，不是客户精度承诺。</small>
					</div>
					<div class="console-field">
						<label>路径策略</label>
						<el-select v-model="cfg.routing_strategy" size="large" popper-class="twin-popper">
							<el-option v-for="s in routingStrategies" :key="s" :label="routeText(s)" :value="s" />
						</el-select>
						<small>决定 AGV 在巷道里怎么走。默认「就近路径」最直观。</small>
					</div>
					<div class="console-field console-field--slider">
						<label>参与仿真的 AGV：<b>{{ cfg.virtual_agv_count }} 台</b></label>
						<el-slider v-model="cfg.virtual_agv_count" :min="0" :max="10" :step="1" />
						<small>只影响仿真画面，不会真的调度现场 AGV。</small>
					</div>
				</div>
				<div class="console-actions">
					<el-button type="primary" size="large" :loading="running" @click="startSimulationFromConsole">运行仿真并回到 3D 回放</el-button>
					<el-button size="large" @click="restoreLive">恢复实时联动</el-button>
					<el-button size="large" @click="ctrlOpen = false">关闭</el-button>
				</div>
			</section>

			<el-tabs v-model="activeTab" class="console-tabs">
				<el-tab-pane label="方案对比" name="compare">
					<div class="console-tip">同一批订单换一种策略再跑一遍，看耗时和距离差多少。纯软件计算，不写入 WMS。</div>
					<el-button :loading="compareRunning" @click="runCompare">运行方案对比</el-button>
					<div v-for="(r, i) in compareRows" :key="i" class="ctrl-kv">
						<span>{{ r.label }}</span><b>{{ r.baseline }} → {{ r.candidate }} <em :class="r.delta.startsWith('-') ? 'good' : ''">{{ r.delta }}</em></b>
					</div>
					<div v-if="simCompare?.comparison?.data_source" class="ctrl-source">来源：{{ sourceText(simCompare.comparison.data_source) }}</div>
					<div class="ctrl-sub">历史回放 <span>进程内 · 重启清空</span></div>
					<el-button @click="loadSimHistory">刷新历史</el-button>
					<div v-for="h in simHistory" :key="h.run_id" class="ctrl-hist" @click="replaySimulation(h.run_id)">
						<span>{{ h.kind === 'compare' ? '方案对比' : '单场景仿真' }} · {{ h.run_id }}</span>
						<em>回放 ›</em>
					</div>
					<div v-if="!simHistory.length" class="ctrl-hint">运行仿真或对比后，这里会出现可回放记录</div>
				</el-tab-pane>

				<el-tab-pane label="无冲突路径" name="mapf">
					<div class="console-tip">给 AGV 规划不走同一格的路径，用来看拥堵。只适用于同层平面，多层立库跨层需现场评估。</div>
					<el-button :loading="mapfRunning" @click="runMapf">规划无冲突路径</el-button>
					<div v-if="mapf?.ok" class="ctrl-kv"><span>全部走完所需步数</span><b>{{ mapf.makespan }}</b></div>
					<div v-if="mapf?.ok" class="ctrl-kv"><span>拥堵格数量</span><b>{{ mapf.congested_cells }}</b></div>
					<div v-if="mapf" class="ctrl-source">来源：{{ sourceText(mapf.data_source) }}</div>
				</el-tab-pane>

				<el-tab-pane label="批次与路径联调" name="jobasrp">
					<div class="console-tip">同时决定订单分批和 AGV 路径，结果是启发式仿真，不保证最优，仅用于看改善方向。</div>
					<el-button :loading="jobasrpRunning" @click="runJobasrp">运行联合优化</el-button>
					<div v-if="jobasrp?.ok" class="ctrl-kv"><span>生成批次数</span><b>{{ jobasrp.batch_count }}</b></div>
					<div v-if="jobasrp?.ok" class="ctrl-kv"><span>改善幅度</span><b>{{ jobasrp.improvement_pct }}%</b></div>
				</el-tab-pane>

				<el-tab-pane label="设备信号" name="hardware">
					<div class="console-tip">这里验证硬件接入链路。当前读到的可能是仿真或样例数据，界面会标明来源。</div>
					<el-button @click="loadSignals">读取设备信号</el-button>
					<div v-if="signals" class="ctrl-kv"><span>当前来源</span><b>{{ sourceText(signals.source) }}</b></div>
					<div class="ctrl-row"><label>OPC UA 节点（逗号分隔，留空只读连接状态）</label><el-input v-model="realNodeIds" size="small" placeholder="WMS/STK-01/HasPallet" /></div>
					<el-button size="small" @click="loadSignals(false)">按节点读取真实状态</el-button>
					<div v-for="(n, i) in signalNodes" :key="i" class="ctrl-kv"><span>{{ n.node_id }}</span><b>{{ n.status }} · {{ n.value }}</b></div>
					<div class="ctrl-row"><el-input v-model="agvCmd.agv_id" size="small" placeholder="AGV-1" /></div>
					<div class="ctrl-row ctrl-row--pair">
						<el-button size="small" @click="agvAction('assign')">下发仿真任务</el-button>
						<el-button size="small" @click="agvAction('status')">查询仿真状态</el-button>
					</div>
					<div class="ctrl-sub">设备动作演示 <span>仿真映射 · 后期对接 PLC</span></div>
					<div class="ctrl-actions">
						<el-button size="small" :class="{ 'is-on': simAct.robotHeld }" @click="deviceAction('robot')">{{ simAct.robotHeld ? '机械手恢复' : '机械手暂停' }}</el-button>
						<el-button size="small" :class="{ 'is-on': simAct.inboundStopped }" @click="deviceAction('inbound')">{{ simAct.inboundStopped ? '入库线运行' : '入库线停止' }}</el-button>
						<el-button size="small" :class="{ 'is-on': simAct.outboundStopped }" @click="deviceAction('outbound')">{{ simAct.outboundStopped ? '出库线运行' : '出库线停止' }}</el-button>
						<el-button size="small" :class="{ 'is-on': simAct.agvPaused }" @click="deviceAction('agv')">{{ simAct.agvPaused ? 'AGV 恢复' : 'AGV 暂停' }}</el-button>
						<el-button size="small" @click="deviceAction('inspect')">检验台放行</el-button>
					</div>
				</el-tab-pane>

				<el-tab-pane label="视觉样例" name="vision">
					<div class="console-tip">用样例图验证识别链路，不是现场摄像头。接真实相机后替换图片来源即可。</div>
					<div class="ctrl-row"><label>识别场景</label><el-select v-model="visionScene" size="small" popper-class="twin-popper">
						<el-option label="拣选作业" value="picking" />
						<el-option label="码垛作业" value="palletizing" />
						<el-option label="盘点作业" value="inventory" />
					</el-select></div>
					<div class="ctrl-row"><label>样例图片</label><el-select v-model="visionImage" size="small" popper-class="twin-popper">
						<el-option label="收货单样例" value="samples/twin/receipt.png" />
						<el-option label="发货单样例" value="samples/twin/shipment.png" />
						<el-option label="发票样例" value="samples/twin/invoice.png" />
					</el-select></div>
					<el-button :loading="visionRunning" @click="runVision">识别样例图</el-button>
					<div v-if="visionResult" class="ctrl-source">来源：{{ sourceText(visionResult.source) }} · {{ visionResult.recognized ? '已识别' : '链路验证' }}</div>
					<div v-if="visionResult?.note" class="ctrl-hint">{{ visionResult.note }}</div>
					<div v-if="visionOcrText" class="ctrl-code">{{ visionOcrText }}</div>
					<div v-for="(v, k) in visionFields" :key="k" class="ctrl-kv"><span>{{ k }}</span><b>{{ Array.isArray(v) ? v.join('、') || '—' : v }}</b></div>
				</el-tab-pane>

				<el-tab-pane label="三单核对" name="ocr">
					<div class="console-tip">用 OCR 核对收货单、发货单、发票样例。差异只进审计建议，不自动写 WMS。</div>
					<div class="ctrl-kv"><span>OCR 引擎</span><b>{{ ocrStatus?.engine || '未读取' }}</b></div>
					<el-button @click="loadOcrStatus">检查引擎</el-button>
					<el-button :loading="ocrRunning" @click="runOcrReconcile">核对样例三单</el-button>
					<div v-if="ocrResult?.summary" class="ctrl-kv"><span>阻断差异数</span><b>{{ ocrResult.summary.blocking_count ?? '—' }}</b></div>
					<div v-for="(r, i) in ocrRows" :key="i" class="ctrl-kv"><span>{{ r.field }}</span><b>{{ r.level }} · {{ r.detail }}</b></div>
					<div v-if="ocrResult" class="ctrl-hint">差异只入审计建议供人工审批，不自动写 WMS 业务表</div>
				</el-tab-pane>

				<el-tab-pane label="收益看板" name="roi">
					<div class="console-tip">只统计真实审计库。没有执行前后成对基线时，收益指标明确显示为空，不用 0 冒充。</div>
					<el-button :loading="roiRunning" @click="loadRoi">加载收益看板</el-button>
					<div v-for="(r, i) in roiMetrics" :key="i" class="ctrl-kv"><span>{{ r.label }}</span><b>{{ r.value }}</b></div>
					<div class="ctrl-sub">拿不到的数据 <span>无基线则明确为空</span></div>
					<div v-for="(u, i) in roiUnavailable" :key="i" class="ctrl-hint" :title="u.reason">{{ u.metric }}：暂无数据</div>
					<div class="ctrl-source">成对基线 {{ roi?.data_source?.baseline_pair_count ?? 0 }} 条 · 仅真实执行计入真实收益</div>
				</el-tab-pane>
			</el-tabs>
		</el-dialog>

		<div v-if="error" class="screen-error">{{ error }}</div>
	</div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import * as echarts from 'echarts';
import { wmsBoard3DApi } from '/@/api/wms';
import aiApi from '/@/api/wms/ai';
import { OPT_TYPE_TEXT, TASK_STATUS_TEXT, type Board3DCell, type Board3DState, type Board3DTask } from '../rack3d/types';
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

const showExperimentalStrategies = ref(false);
const waveStrategies = ref<string[]>(['AUTO', 'SKU', 'CATEGORY', 'PRIORITY']);
const visibleWaveStrategies = computed<string[]>(() => (
	showExperimentalStrategies.value
		? [...waveStrategies.value.filter((s) => s !== 'SAVINGS'), 'SAVINGS']
		: waveStrategies.value.filter((s) => s !== 'SAVINGS' && s !== 'SEED')
));
watch(showExperimentalStrategies, (enabled) => {
	if (!enabled && cfg.value.wave_strategy === 'SAVINGS') {
		cfg.value.wave_strategy = 'AUTO';
	}
});
const routingStrategies = ref<string[]>(['NEAREST', 'S_SHAPE', 'RETURN']);
const cfg = ref({ wave_strategy: 'AUTO', routing_strategy: 'NEAREST', virtual_agv_count: 4, meters_per_grid: 0 });
const mapfCfg = ref({ agv_count: 4, algorithm: 'prioritized' });
const jobasrpCfg = ref({ max_batch_size: 4, switch_cost: 2 });
const activeTab = ref('compare');
const viewPreset = ref('overview');
const ctrlOpen = ref(false);
const simAct = ref({ robotHeld: false, inboundStopped: false, outboundStopped: false, agvPaused: false });

const waveStrategyLabels: Record<string, string> = {
	AUTO: '自动推荐',
	SKU: '同物料归并',
	CATEGORY: '同类目归并',
	PRIORITY: '按紧急度优先',
	SAVINGS: '最短总行走（实验/仅诊断·已自动降级·大样本劣于AUTO 6-18%）',
	SEED: '种子订单扩展（已废弃）',
};
const routingStrategyLabels: Record<string, string> = {
	NEAREST: '就近路径',
	S_SHAPE: 'S 形遍历',
	RETURN: '原路返回',
};
const roiMetricLabels: Record<string, string> = {
	pick_path_saving_pct: '拣货路径节省率',
	wave_distance_saving_pct: '波次行走节省率',
	slotting_gain: '库位优化收益',
	stockout_blocked_value: '缺货拦截金额',
	roi_amount: 'ROI 金额',
};
function waveText(value?: string): string {
	return (value && waveStrategyLabels[value]) || value || '自动推荐';
}
function routeText(value?: string): string {
	return (value && routingStrategyLabels[value]) || value || '就近路径';
}
function roiMetricText(value?: string): string {
	return (value && roiMetricLabels[value]) || value || '未命名指标';
}

const warehouseId = ref<number | undefined>(undefined);
const warehouses = ref<Array<{ id: number; name: string }>>([]);
const snapshot = ref<Board3DState | null>(null);
const result = ref<any>(null);
const schedule = computed<TwinScheduleItem[]>(() => result.value?.schedule ?? []);
const currentMinute = ref(0);
const maxMinute = computed(() => Math.max(1, ...schedule.value.map((item) => item.finish_minute)));
const playing = ref(false);
const playSpeed = ref(1);
/** 回放速度档位：数值=每秒推进的仿真分钟数，越小越慢越看得清 */
const speedOptions = [0.25, 0.5, 1, 2];
const running = ref(false);
const error = ref('');
const activeCell = ref<any>(null);

const mapf = ref<TwinMapfResult | null>(null);
const mapfRunning = ref(false);
const jobasrp = ref<any>(null);
const jobasrpRunning = ref(false);
const signals = ref<any>(null);
const realNodeIds = ref('');
const signalNodes = computed(() => {
	const nodes = signals.value?.nodes;
	return Array.isArray(nodes) ? nodes.slice(0, 20) : [];
});
const signalClass = computed(() => {
	const source = signals.value?.source;
	return source === 'real' ? 'is-real' : source === 'simulation' ? 'is-sim' : 'is-off';
});
const agvCmd = ref({ agv_id: 'AGV-1', target: '', task_no: '' });

// ===== 全量接入：仿真对比/历史回放、视觉样例、单据OCR核对、ROI 看板 =====
// 所有结果都带 data_source，明确区分「真实审计 / 软件仿真 / 样例验证」。
const simHistory = ref<any[]>([]);
const simCompare = ref<any>(null);
const compareRunning = ref(false);
const _replayRunId = ref('');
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
let snapshotTimer: number | undefined;
let signalTimer: number | undefined;
let barChart: echarts.ECharts | null = null;
let lineChart: echarts.ECharts | null = null;

// ===== 大屏 HUD 数据（全部来自真实快照 / 仿真，不编造） =====
type TaskGroup = 'running' | 'failed' | 'waiting' | 'deviceDone';
function taskStatusGroup(status: number): TaskGroup {
	if (status === 2) return 'running';
	if (status === 5 || status === 6) return 'failed';
	if (status === 3) return 'deviceDone';
	return 'waiting';
}
const totalCells = computed(() => snapshot.value?.cells?.length ?? 0);
const usedCells = computed(() => snapshot.value?.cells?.filter((c) => c.hasPallet).length ?? 0);
const cargoCells = computed(() => snapshot.value?.cells?.filter((c) => c.hasPallet && c.hasCargo).length ?? 0);
const palletOnlyCells = computed(() => usedCells.value - cargoCells.value);
const emptyCells = computed(() => totalCells.value - usedCells.value);
const occupancyPct = computed(() => (totalCells.value ? Math.round((usedCells.value / totalCells.value) * 100) : 0));
const taskStats = computed(() => {
	const stats = { total: 0, running: 0, waiting: 0, deviceDone: 0, failed: 0, inbound: 0, outbound: 0, move: 0 };
	for (const t of snapshot.value?.tasks ?? []) {
		stats.total++;
		stats[taskStatusGroup(t.status)]++;
		if (t.optType === 0) stats.inbound++;
		else if (t.optType === 1) stats.outbound++;
		else stats.move++;
	}
	return stats;
});
const aisleLoads = computed(() => {
	const byAisle = new Map<number, { total: number; used: number }>();
	for (const c of snapshot.value?.cells ?? []) {
		const g = byAisle.get(c.aisleId) ?? { total: 0, used: 0 };
		g.total++;
		if (c.hasPallet) g.used++;
		byAisle.set(c.aisleId, g);
	}
	return (snapshot.value?.aisles ?? [])
		.map((a) => {
			const g = byAisle.get(a.id) ?? { total: 0, used: 0 };
			return {
				id: a.id,
				name: a.name || a.code || `巷道${a.id}`,
				stacker: a.stackerCode || '',
				used: g.used,
				total: g.total,
				pct: g.total ? Math.round((g.used / g.total) * 100) : 0,
			};
		})
		.filter((a) => a.total > 0);
});
const loadLevelStats = computed(() => {
	// 装载分档口径：0 空托 1 少量 2 半载 3 满载
	const counts = [0, 0, 0, 0];
	for (const c of snapshot.value?.cells ?? []) {
		if (!c.hasPallet) continue;
		if (!c.hasCargo) {
			counts[0]++;
			continue;
		}
		counts[Math.max(1, Math.min(3, c.loadLevel || 2))]++;
	}
	return [
		{ name: '空托', count: counts[0] },
		{ name: '少量', count: counts[1] },
		{ name: '半载', count: counts[2] },
		{ name: '满载', count: counts[3] },
	];
});
interface TaskRow {
	no: string;
	device: string;
	type: string;
	status: string;
	cls: string;
}
const taskRows = computed<TaskRow[]>(() => {
	if (schedule.value.length) {
		return schedule.value.slice(0, 10).map((s) => {
			const running = currentMinute.value < s.finish_minute;
			return {
				no: s.wave_no,
				device: s.device_code || s.agv_id || '—',
				type: '仿真',
				status: running ? '进行中' : '已完成',
				cls: running ? 'is-run' : 'is-done',
			};
		});
	}
	const deviceByAisle = new Map<number, string>();
	for (const a of snapshot.value?.aisles ?? []) deviceByAisle.set(a.id, a.stackerCode || a.name || a.code || `巷道${a.id}`);
	const order: Record<TaskGroup, number> = { running: 0, failed: 1, waiting: 2, deviceDone: 3 };
	const tasks: Board3DTask[] = [...(snapshot.value?.tasks ?? [])].sort((a, b) => order[taskStatusGroup(a.status)] - order[taskStatusGroup(b.status)]);
	return tasks.slice(0, 10).map((t) => {
		const group = taskStatusGroup(t.status);
		return {
			no: t.taskNo,
			device: deviceByAisle.get(t.aisleId) || `巷道${t.aisleId ?? '-'}`,
			type: OPT_TYPE_TEXT[t.optType] ?? String(t.optType),
			status: t.statusText || TASK_STATUS_TEXT[t.status] || String(t.status),
			cls: group === 'running' ? 'is-run' : group === 'failed' ? 'is-err' : group === 'deviceDone' ? 'is-done' : 'is-wait',
		};
	});
});
const chartTitles = computed(() =>
	schedule.value.length
		? { bar: '任务耗时', barSub: '软件仿真 · 单位：分钟', line: '设备等待', lineSub: '软件仿真 · 堆垛机 + AGV · 单位：分钟' }
		: { bar: '库位装载分布', barSub: '真实快照 · 有托库位装载水平', line: '任务状态分布', lineSub: '真实快照 · 在途任务按状态' }
);
const replayEnded = computed(() => schedule.value.length > 0 && !playing.value && currentMinute.value >= maxMinute.value - 1e-6);

/** 回放进度：当前时刻已完成多少单 */
const replayProgress = computed(() => {
	const total = schedule.value.length;
	if (!total) return { total: 0, done: 0, running: 0, waiting: 0 };
	const t = currentMinute.value;
	let done = 0, running = 0, waiting = 0;
	for (const s of schedule.value) {
		if (t >= s.finish_minute) done++;
		else if (t >= s.arrive_minute) running++;
		else waiting++;
	}
	return { total, done, running, waiting };
});

/**
 * 回放解说：把当前分钟切成 4 个阶段，逐条说明"哪台设备在对哪个波次做什么"。
 * 阶段边界与 twinScene.setTime 的上色逻辑保持一致：
 *   arrive→start 等待AGV / start→stacker_finish 堆垛机作业 / stacker_finish→finish AGV搬运 / ≥finish 完成。
 */
const replayCaption = computed(() => {
	const t = currentMinute.value;
	const lines: Array<{ key: string; tag: string; text: string; phase: string }> = [];
	// 只解说"进行中"的任务（已完成的不占据画面），最多 6 条，按开始时间排序优先堆垛机/AGV 动作
	const active = schedule.value
		.filter((s) => t >= s.arrive_minute && t < s.finish_minute)
		.sort((a, b) => a.start_minute - b.start_minute)
		.slice(0, 6);
	for (const s of active) {
		const wave = s.wave_no || '未编号波次';
		const picks = (s.pick_codes || []).slice(0, 3).join('、');
		const pickMore = (s.pick_codes || []).length > 3 ? ` 等${(s.pick_codes || []).length}个库位` : '';
		const orders = (s.order_numbers || []).length;
		const scope = `${wave}${orders ? ` · ${orders}单` : ''}${picks ? ` · 拣 ${picks}${pickMore}` : ''}`;
		if (t < s.start_minute) {
			lines.push({
				key: `${s.wave_no}-wait`, tag: '等待AGV', phase: 'wait',
				text: `${s.device_code || s.agv_id || '设备'} 已到场，等待 AGV 接驳 —— ${scope}`,
			});
		} else if (t < s.stacker_finish_minute) {
			lines.push({
				key: `${s.wave_no}-stacker`, tag: '堆垛机取货', phase: 'stacker',
				text: `${s.device_code || '堆垛机'} 正在 ${scope} 执行取货（预计第 ${s.stacker_finish_minute.toFixed(1)} 分钟完成）`,
			});
		} else {
			lines.push({
				key: `${s.wave_no}-agv`, tag: 'AGV搬运', phase: 'agv',
				text: `${s.agv_id || 'AGV'} 正把 ${scope} 的货品搬往出库口（预计第 ${s.finish_minute.toFixed(1)} 分钟完成）`,
			});
		}
	}
	return lines;
});

const consoleSummary = computed(() => `${waveText(cfg.value.wave_strategy)} · ${routeText(cfg.value.routing_strategy)} · ${cfg.value.virtual_agv_count} 台 AGV`);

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
			rows.push({ label: `真实收益·${roiMetricText(k)}`, value: `${v}%`, source: '真实执行基线' });
		}
	}
	if (a.simulation_saving_pct && Object.keys(a.simulation_saving_pct).length) {
		for (const [k, v] of Object.entries(a.simulation_saving_pct)) {
			rows.push({ label: `仿真收益·${roiMetricText(k)}`, value: `${v}%`, source: '软件仿真（非真实）' });
		}
	}
	return rows;
});
/** ROI 不可得指标：明确写出原因，不用 0 冒充 */
const roiUnavailable = computed(() => (roi.value?.unavailable ?? []).map((item: any) => ({
	...item,
	metric: roiMetricText(item.metric),
})));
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
	void loadSignals(true);
	void loadScenarios();
	void loadOcrStatus();
	void loadSimHistory();
	snapshotTimer = window.setInterval(() => void loadSnapshot(true), 15000);
	signalTimer = window.setInterval(() => void loadSignals(true), 10000);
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
	stopAutoReplay();
	if (snapshotTimer !== undefined) window.clearInterval(snapshotTimer);
	if (signalTimer !== undefined) window.clearInterval(signalTimer);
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
		// P1-1：生产下拉仅取 production_wave_strategies；SAVINGS/SEED 仅显式勾选实验策略后出现。
		const allowed = Array.isArray(data?.production_wave_strategies) && data.production_wave_strategies.length
			? data.production_wave_strategies
			: ['AUTO', 'SKU', 'CATEGORY', 'PRIORITY'];
		if (data?.wave_strategies?.length) {
			waveStrategies.value = data.wave_strategies.filter((s: string) => allowed.includes(s));
		}
		if (data?.routing_strategies?.length) routingStrategies.value = data.routing_strategies;
	} catch { /* 端点不可用时保留内置策略 */ }
}

async function loadSnapshot(silent = false): Promise<void> {
	if (!silent) error.value = '';
	try {
		const res: any = await wmsBoard3DApi.getState(warehouseId.value ? { warehouseId: warehouseId.value } : {});
		const data = res?.data?.result ?? res?.result ?? res?.data ?? res;
		snapshot.value = data;
		warehouses.value = data?.warehouses ?? [];
		applyScene();
	} catch (e: any) {
		if (!silent) error.value = `真实布局加载失败：${e?.message || e}`;
	}
}

async function runSimulation(): Promise<void> {
	running.value = true;
	error.value = '';
	stopAutoReplay();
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

/** 控制台入口：运行成功后关闭弹窗，直接看 3D 回放 */
async function startSimulationFromConsole(): Promise<void> {
	await runSimulation();
	if (!error.value) ctrlOpen.value = false;
}

/** 清掉仿真 schedule，回到真实快照驱动的实时联动 */
function restoreLive(): void {
	stopAutoReplay();
	result.value = null;
	currentMinute.value = 0;
	applyScene();
	renderCharts();
	ElMessage.success('已恢复实时联动；3D 继续按真实快照刷新');
}

function renderCharts(): void {
	const hasData = schedule.value.length > 0;
	const noData = (text: string) => [{ type: 'text', left: 'center', top: 'middle', silent: true, style: { text, fill: '#587592', fontSize: 10 } }];
	const axisLabel = { color: '#7e9ab4', fontSize: 9 };
	const axisLine = { lineStyle: { color: 'rgba(79,214,255,.22)' } };
	const splitLine = { lineStyle: { color: 'rgba(79,214,255,.08)', type: 'dashed' as const } };
	const tooltipBase = {
		trigger: 'axis' as const,
		backgroundColor: 'rgba(6,22,38,.94)',
		borderColor: 'rgba(79,214,255,.32)',
		borderWidth: 1,
		padding: [6, 9],
		textStyle: { color: '#dcebf8', fontSize: 10 },
	};
	const barGradient = new echarts.graphic.LinearGradient(0, 0, 0, 1, [
		{ offset: 0, color: '#8be8ff' },
		{ offset: 0.5, color: '#3bb2ea' },
		{ offset: 1, color: '#1b6fa8' },
	]);
	const liveBarBase = (categories: string[], data: any[], unit: string) => ({
		backgroundColor: 'transparent',
		grid: { left: 30, right: 8, top: 14, bottom: 20 },
		tooltip: { ...tooltipBase, valueFormatter: (v: any) => `${v} ${unit}`, axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(79,214,255,.06)' } } },
		xAxis: { type: 'category', data: categories, axisLabel, axisLine, axisTick: { show: false } },
		yAxis: { type: 'value', minInterval: 1, axisLabel: { ...axisLabel, margin: 4 }, axisLine: { show: false }, splitLine },
		graphic: [],
		series: [{
			type: 'bar',
			data,
			barMaxWidth: 18,
			showBackground: true,
			backgroundStyle: { color: 'rgba(79,214,255,.06)', borderRadius: [4, 4, 0, 0] },
			itemStyle: { borderRadius: [4, 4, 0, 0] },
			label: { show: true, position: 'top', color: '#cfe3f5', fontSize: 9 },
		}],
	});

	if (barChart && barChart.getDom()) {
		if (hasData) {
			// 回放模式：每条仿真任务耗时（分钟）
			barChart.setOption({
				backgroundColor: 'transparent',
				grid: { left: 32, right: 8, top: 14, bottom: 20 },
				tooltip: { ...tooltipBase, valueFormatter: (v: any) => `${v} 分钟`, axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(79,214,255,.06)' } } },
				xAxis: { type: 'category', data: schedule.value.map((_, i) => `${i + 1}`), axisLabel, axisLine, axisTick: { show: false } },
				yAxis: { type: 'value', axisLabel: { ...axisLabel, margin: 4 }, axisLine: { show: false }, splitLine },
				graphic: [],
				series: [{
					type: 'bar',
					data: schedule.value.map((s) => Number(s.duration_minutes.toFixed(2))),
					barMaxWidth: 14,
					showBackground: true,
					backgroundStyle: { color: 'rgba(79,214,255,.06)', borderRadius: [4, 4, 0, 0] },
					itemStyle: {
						borderRadius: [4, 4, 0, 0],
						color: barGradient,
						shadowColor: 'rgba(79,214,255,.35)',
						shadowBlur: 8,
					},
					emphasis: { itemStyle: { color: '#7fe3ff' } },
				}],
			}, true);
		} else if (snapshot.value) {
			// 实时模式：真实快照有托库位装载分布（个）
			const stats = loadLevelStats.value;
			const colors = ['#7e9ab4', '#3bb2ea', '#38bdf8', '#9df5d0'];
			barChart.setOption(liveBarBase(stats.map((s) => s.name), stats.map((s, i) => ({ value: s.count, itemStyle: { color: colors[i] } })), '个库位'), true);
		} else {
			barChart.setOption({ backgroundColor: 'transparent', graphic: noData('正在读取真实快照…') }, true);
		}
	}
	if (lineChart && lineChart.getDom()) {
		if (hasData) {
			// 回放模式：设备等待（分钟）
			lineChart.setOption({
				backgroundColor: 'transparent',
				grid: { left: 32, right: 10, top: 14, bottom: 20 },
				tooltip: { ...tooltipBase, valueFormatter: (v: any) => `${v} 分钟` },
				xAxis: { type: 'category', boundaryGap: false, data: schedule.value.map((_, i) => `${i + 1}`), axisLabel, axisLine, axisTick: { show: false } },
				yAxis: { type: 'value', axisLabel: { ...axisLabel, margin: 4 }, axisLine: { show: false }, splitLine },
				graphic: [],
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
		} else if (snapshot.value) {
			// 实时模式：真实在途任务按状态分布（条）
			const s = taskStats.value;
			const rows = [
				{ name: '执行中', count: s.running, color: '#38bdf8' },
				{ name: '待处理', count: s.waiting, color: '#ffb648' },
				{ name: '设备完成', count: s.deviceDone, color: '#4ade80' },
				{ name: '异常', count: s.failed, color: '#f87171' },
			];
			lineChart.setOption(liveBarBase(rows.map((r) => r.name), rows.map((r) => ({ value: r.count, itemStyle: { color: r.color } })), '条任务'), true);
		} else {
			lineChart.setOption({ backgroundColor: 'transparent', graphic: noData('正在读取真实快照…') }, true);
		}
	}
}

async function runMapf(): Promise<void> {
	mapfRunning.value = true;
	try {
		const res: any = await aiApi.twinMapf(mapfCfg.value);
		mapf.value = res?.data ?? res;
		scene?.setMapf(mapf.value);
		if (!mapf.value?.ok) ElMessage.warning((mapf.value as { error?: string } | undefined)?.error || 'MAPF 未求出路径');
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

async function loadSignals(silent = false): Promise<void> {
	try {
		const nodeIds = realNodeIds.value.trim();
		const res: any = await aiApi.twinDeviceSignals(nodeIds || undefined);
		signals.value = res?.data ?? res;
		if (!silent && nodeIds && signals.value?.source === 'real') {
			ElMessage.success('已按节点读取真实设备状态；节点语义仍需现场标定');
		}
	} catch (e: any) {
		if (!silent) ElMessage.error(`读取设备信号失败：${e?.message || e}`);
	}
}

async function agvAction(command: string): Promise<void> {
	try {
		const res: any = await aiApi.twinAgv({ command, agv_id: agvCmd.value.agv_id, target: agvCmd.value.target, task_no: '' });
		const data = res?.data ?? res;
		if (!data?.ok) {
			ElMessage.warning(data?.error || 'AGV 命令未成功');
			return;
		}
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
	let ok: boolean;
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
	const rebuilt = scene.setState(snapshot.value, schedule.value);
	scene.setTime(currentMinute.value);
	// 实时模式设备演示动画持续运行；回放模式随播放状态驱动滚筒/皮带
	scene.setPlaying(!schedule.value.length || playing.value);
	// 仅结构级重建（换仓/换仿真方案）才重置设备动作按钮状态；15 秒增量刷新保持原状
	if (rebuilt) simAct.value = { robotHeld: false, inboundStopped: false, outboundStopped: false, agvPaused: false };
	renderCharts();
}

/** 推进仿真时间轴到 maxMinute 即停住（不再跳回 0 造成循环卡顿），由底部「重播」重新开始 */
function startAutoReplay(): void {
	stopAutoReplay();
	if (!schedule.value.length) return;
	if (currentMinute.value >= maxMinute.value - 1e-6) currentMinute.value = 0;
	playing.value = true;
	scene?.setPlaying(true);
	playTimer = window.setInterval(() => {
		// 每 100ms 推进 (playSpeed/10) 分钟：1× = 1 分钟/秒，0.25× = 0.25 分钟/秒（慢放看细节）
		const next = Number((currentMinute.value + playSpeed.value / 10).toFixed(2));
		if (next >= maxMinute.value) {
			currentMinute.value = maxMinute.value;
			stopAutoReplay();
			scene?.setPlaying(false);
		} else {
			currentMinute.value = next;
		}
	}, 100);
}

/** 跳到下一个"事件时刻"（任一任务的阶段边界），暂停播放，便于逐事件看清楚 */
function stepNextEvent(): void {
	if (!schedule.value.length) return;
	stopAutoReplay();
	scene?.setPlaying(false);
	const t = currentMinute.value;
	const marks = new Set<number>();
	for (const s of schedule.value) {
		for (const m of [s.arrive_minute, s.start_minute, s.stacker_finish_minute, s.finish_minute]) {
			if (m > t + 1e-6 && m <= maxMinute.value) marks.add(Number(m.toFixed(2)));
		}
	}
	const next = Math.min(...marks);
	currentMinute.value = Number.isFinite(next) ? next : maxMinute.value;
}

function stopAutoReplay(): void {
	playing.value = false;
	if (playTimer !== undefined) window.clearInterval(playTimer);
	playTimer = undefined;
}

function toggleReplay(): void {
	if (!schedule.value.length) return;
	if (playing.value) {
		stopAutoReplay();
		scene?.setPlaying(false);
		return;
	}
	startAutoReplay();
}

/** 手动拖动时间轴：先暂停自动推进，定位后按「继续 / 重播」 */
function onScrubReplay(): void {
	if (playing.value) {
		stopAutoReplay();
		scene?.setPlaying(false);
	}
}

watch(currentMinute, (value) => scene?.setTime(value));
watch(schedule, (items) => {
	if (items.length) startAutoReplay();
	else stopAutoReplay();
}, { immediate: true });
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
.gauge__stat:nth-child(2) b { color: #ffd27f; }
.gauge__stat:nth-child(3) b { color: #9df5d0; }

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
.mini-bar__num { width: 70px; flex-shrink: 0; text-align: right; color: #dcebf8; font-variant-numeric: tabular-nums; white-space: nowrap; }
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
.twin-speed { display: inline-flex; align-items: center; gap: 2px; padding: 2px; border-radius: 999px; background: rgba(4, 18, 30, .8); border: 1px solid rgba(79, 214, 255, .22); flex-shrink: 0; }
.twin-speed button { padding: 3px 9px; border: 0; border-radius: 999px; background: transparent; color: #8aa6c0; font-size: 11px; cursor: pointer; transition: all .15s; font-variant-numeric: tabular-nums; }
.twin-speed button:hover { color: #dcebf8; background: rgba(79, 214, 255, .12); }
.twin-speed button.is-active { color: #03131f; background: linear-gradient(135deg, #7fe3ff, #38bdf8); font-weight: 700; }

/* ===== 回放解说浮层：让"放了什么"看得懂 ===== */
.replay-caption { position: absolute; left: 14px; top: 48px; z-index: 6; width: 340px; max-width: calc(100% - 28px); padding: 10px 12px; border-radius: 12px; background: linear-gradient(180deg, rgba(7, 28, 46, .94), rgba(4, 16, 28, .9)); border: 1px solid rgba(79, 214, 255, .3); box-shadow: 0 12px 34px rgba(0, 0, 0, .5), inset 0 1px 0 rgba(160, 220, 255, .1); backdrop-filter: blur(8px); pointer-events: none; }
.replay-caption__head { display: flex; align-items: center; gap: 7px; padding-bottom: 7px; border-bottom: 1px solid rgba(101, 181, 231, .16); }
.replay-caption__dot { width: 8px; height: 8px; border-radius: 50%; background: #ffb648; box-shadow: 0 0 8px rgba(255, 182, 72, .7); flex-shrink: 0; }
.replay-caption__dot.is-live { background: #4ade80; box-shadow: 0 0 10px rgba(74, 222, 128, .8); animation: captionPulse 1.2s ease-in-out infinite; }
@keyframes captionPulse { 0%, 100% { opacity: 1; } 50% { opacity: .4; } }
.replay-caption__head b { font-size: 12px; color: #f2fbff; letter-spacing: .5px; }
.replay-caption__progress { margin-left: auto; font-size: 10px; color: #b8d4ee; font-variant-numeric: tabular-nums; white-space: nowrap; }
.replay-caption__list { display: flex; flex-direction: column; gap: 5px; padding: 8px 0 4px; }
.replay-caption__line { display: flex; gap: 7px; align-items: flex-start; font-size: 11px; line-height: 1.5; }
.replay-caption__tag { flex-shrink: 0; padding: 1px 6px; border-radius: 5px; font-size: 9px; font-weight: 700; white-space: nowrap; margin-top: 1px; }
.replay-caption__line.is-wait .replay-caption__tag { color: #ffd27f; background: rgba(255, 182, 72, .14); border: 1px solid rgba(255, 182, 72, .3); }
.replay-caption__line.is-stacker .replay-caption__tag { color: #7fe3ff; background: rgba(79, 214, 255, .14); border: 1px solid rgba(79, 214, 255, .3); }
.replay-caption__line.is-agv .replay-caption__tag { color: #9df5d0; background: rgba(74, 222, 128, .14); border: 1px solid rgba(74, 222, 128, .3); }
.replay-caption__text { color: #cfe3f5; word-break: break-all; }
.replay-caption__idle { font-size: 11px; color: #8aa6c0; line-height: 1.5; padding: 4px 0; }
.replay-caption__foot { margin-top: 5px; padding-top: 5px; border-top: 1px dashed rgba(101, 181, 231, .14); font-size: 9px; color: #7e9ab4; }
@media (max-width: 1100px) { .replay-caption { width: 300px; max-width: calc(100% - 24px); } }

/* ===== 右栏表格 ===== */
.info-table { font-size: 10px; }
.info-table__head, .info-table__row { display: grid; grid-template-columns: 1.3fr 0.8fr 0.55fr 1.05fr; gap: 4px; align-items: center; padding: 5px 6px; }
.info-table__head { color: var(--c-cyan); font-weight: 700; font-size: 9px; letter-spacing: 1px; border-radius: 6px; background: rgba(79, 214, 255, .08); margin-bottom: 2px; }
.info-table__row { border-bottom: 1px dashed rgba(122, 182, 232, .1); border-radius: 4px; transition: background .15s; }
.info-table__row:nth-child(odd) { background: rgba(79, 214, 255, .025); }
.info-table__row:hover { background: rgba(79, 214, 255, .08); }
.info-table__row span { color: #9db8d0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.info-table__no { font-variant-numeric: tabular-nums; color: #cfe3f5 !important; }
.info-table__pill { display: inline-flex; align-items: center; max-width: 100%; overflow: hidden; text-overflow: ellipsis; font-style: normal; font-size: 9px; padding: 1px 7px; border-radius: 999px; white-space: nowrap; }
.info-table__pill.is-run { color: #ffd27f; background: rgba(255, 182, 72, .12); border: 1px solid rgba(255, 182, 72, .3); }
.info-table__pill.is-done { color: #86efac; background: rgba(74, 222, 128, .1); border: 1px solid rgba(74, 222, 128, .26); }
.info-table__pill.is-wait { color: #7fe3ff; background: rgba(79, 214, 255, .1); border: 1px solid rgba(79, 214, 255, .28); }
.info-table__pill.is-err { color: #fca5a5; background: rgba(248, 113, 113, .12); border: 1px solid rgba(248, 113, 113, .34); }
.task-type-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin-top: 7px; }
.task-type-row span { display: flex; align-items: center; justify-content: center; gap: 5px; padding: 5px 0; border-radius: 7px; font-size: 9px; color: var(--c-muted); background: rgba(255, 255, 255, .025); border: 1px solid rgba(79, 214, 255, .1); }
.task-type-row b { font-size: 12px; color: #e8f6ff; font-variant-numeric: tabular-nums; }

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

/* ===== 侧栏视觉重构：与中央 3D 统一的深色工业玻璃风 ===== */
.screen-body { grid-template-columns: 226px 1fr 246px; gap: 10px; padding: 10px; }
.hud { gap: 8px; padding-right: 3px; }
.hud-panel { padding: 11px 12px; border-radius: 14px; background: linear-gradient(165deg, rgba(12, 39, 64, .78) 0%, rgba(6, 24, 41, .86) 58%, rgba(3, 15, 27, .92) 100%); border: 1px solid rgba(101, 181, 231, .15); box-shadow: 0 10px 26px rgba(0, 0, 0, .3), inset 0 1px 0 rgba(180, 230, 255, .06); backdrop-filter: blur(10px); }
.hud-panel::before { left: 14px; right: 14px; background: linear-gradient(90deg, transparent, rgba(130, 220, 255, .38), transparent); }
.hud-panel__head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; margin-bottom: 9px; }
.hud-panel__title { margin-bottom: 2px; font-size: 12px; letter-spacing: .8px; color: #eaf7ff; }
.hud-panel__title::before { width: 3px; height: 11px; }
.hud-panel__sub { font-size: 9px; color: var(--c-faint); letter-spacing: .2px; padding-left: 11px; }
.hud-badge { flex-shrink: 0; padding: 2px 7px; border-radius: 999px; font-size: 8px; letter-spacing: 1px; color: #7fe3ff; background: rgba(79, 214, 255, .1); border: 1px solid rgba(79, 214, 255, .26); }
/* P1-10/P2-1：仿真数据源视觉分层——橙色虚线框角标，明确"仿真·偏乐观"，禁止与真实快照做加减对比 */
.sim-caution-badge { flex-shrink: 0; align-self: flex-start; padding: 2px 7px; border-radius: 999px; font-size: 8px; letter-spacing: .5px; color: #ffb454; background: rgba(255, 180, 84, .1); border: 1px dashed rgba(255, 180, 84, .5); }
.hud-panel--hero { background: radial-gradient(circle at 50% 18%, rgba(30, 110, 160, .3), transparent 62%), linear-gradient(165deg, rgba(12, 39, 64, .82), rgba(3, 15, 27, .92)); }
.gauge { width: 124px; height: 124px; margin: 0 auto 2px; }
.gauge__center b { font-size: 29px; }
.gauge__center span { font-size: 9px; letter-spacing: .6px; }
.gauge__legend { gap: 5px; margin-top: 4px; }
.gauge__stat { padding: 5px 0 4px; border-radius: 7px; background: rgba(255, 255, 255, .025); border: 1px solid rgba(79, 214, 255, .1); }
.device-grid { gap: 6px; }
.device-item { gap: 8px; padding: 7px 8px; border-radius: 10px; background: rgba(255, 255, 255, .025); border: 1px solid rgba(101, 181, 231, .12); }
.device-item__ico { width: 28px; height: 28px; border-radius: 50%; font-size: 10px; font-weight: 700; color: #8be8ff; background: rgba(79, 214, 255, .13); border: 1px solid rgba(79, 214, 255, .28); box-shadow: none; }
.device-item:nth-child(2) .device-item__ico { color: #9df5d0; background: rgba(74, 222, 128, .12); border-color: rgba(74, 222, 128, .3); box-shadow: none; }
.device-item:nth-child(3) .device-item__ico { color: #ffd27f; background: rgba(255, 182, 72, .12); border-color: rgba(255, 182, 72, .3); box-shadow: none; }
.device-item:nth-child(4) .device-item__ico { color: #c4b5fd; background: rgba(139, 124, 246, .12); border-color: rgba(139, 124, 246, .3); box-shadow: none; }
.device-item__meta b { font-size: 16px; }
.category-card { gap: 8px; padding: 7px 9px; margin-bottom: 6px; border-radius: 8px; background: rgba(255, 255, 255, .022); border: 1px solid rgba(101, 181, 231, .1); border-left: 2px solid rgba(79, 214, 255, .5); }
.category-card:hover { background: rgba(79, 214, 255, .07); }
.category-card__row b { font-size: 11px; }
.category-card__count { font-size: 11px; color: #e8f6ff; font-variant-numeric: tabular-nums; }
.category-card__main small { color: var(--c-faint); }
.category-card__bar { height: 3px; margin-top: 4px; }
.mini-bars { gap: 7px; }
.mini-bar__label { width: 56px; }
.chart { height: 104px; }
.hud-panel--note p { margin: 0; font-size: 9px; line-height: 1.7; color: var(--c-muted); }

/* 控制台入口按钮 */
.hud-panel--console-entry { padding: 9px; background: linear-gradient(135deg, rgba(22, 88, 133, .5), rgba(5, 25, 43, .86)); border-color: rgba(79, 214, 255, .3); }
.console-entry { width: 100%; display: flex; align-items: center; gap: 10px; padding: 4px 2px; background: none; border: 0; color: inherit; cursor: pointer; text-align: left; }
.console-entry__icon { width: 32px; height: 32px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; border-radius: 9px; font-size: 12px; font-weight: 700; color: #041725; background: linear-gradient(135deg, #9be7ff, #38bdf8); box-shadow: 0 0 14px rgba(79, 214, 255, .34); }
.console-entry__main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.console-entry__main b { font-size: 12px; color: #f0fbff; letter-spacing: .5px; }
.console-entry__main small { font-size: 9px; color: #9fc1da; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.console-entry__arrow { font-size: 20px; color: #7fe3ff; line-height: 1; }
.console-entry:hover .console-entry__icon { box-shadow: 0 0 20px rgba(79, 214, 255, .6); }
.console-entry:hover .console-entry__arrow { transform: translateX(2px); }

/* 设备信号卡：真实 / 仿真 / 未连接三态一眼可见 */
.hud-panel--signal { padding: 10px 12px; }
.signal-dot { width: 8px; height: 8px; flex-shrink: 0; margin-top: 4px; border-radius: 50%; background: #5f7183; box-shadow: 0 0 6px rgba(95, 113, 131, .6); }
.signal-dot.is-real { background: #4ade80; box-shadow: 0 0 9px rgba(74, 222, 128, .8); }
.signal-dot.is-sim { background: #ffb648; box-shadow: 0 0 9px rgba(255, 182, 72, .8); }
.signal-row { display: flex; justify-content: space-between; gap: 8px; padding: 2px 0 3px 11px; font-size: 10px; color: var(--c-muted); }
.signal-row b { color: #dcebf8; font-weight: 600; }
.signal-note { margin: 5px 0 0 11px; padding-top: 5px; border-top: 1px dashed rgba(122, 182, 232, .12); font-size: 9px; line-height: 1.5; color: var(--c-faint); }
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

/* ===== 仿真控制台弹窗（全局，因为 el-dialog 挂载在 body） ===== */
.twin-console-dialog.el-dialog {
	--el-dialog-bg-color: #071c2e;
	--el-dialog-text-color: #dcebf8;
	/* el-dialog append-to-body 后被 teleport 到 body，脱离 .screen 的变量作用域。
	   必须在此重新声明，否则 var(--c-faint/--c-muted) 取不到值→继承默认黑色。 */
	--c-cyan: #4fd6ff;
	--c-amber: #ffb648;
	--c-text: #dcebf8;
	--c-muted: #a9c9df;
	--c-faint: #9db8d0;
	--line: rgba(86, 170, 235, .18);
	color: var(--c-text);
	/* 右侧停靠面板：不遮挡左侧 3D 画面，可边看画面边调参数 */
	position: absolute;
	right: 0;
	top: 0;
	margin: 0;
	height: 100vh;
	max-height: 100vh;
	display: flex;
	flex-direction: column;
	border: 0;
	border-left: 1px solid rgba(101, 181, 231, .3);
	border-radius: 0;
	box-shadow: -18px 0 60px rgba(0, 0, 0, .55), inset 1px 0 0 rgba(180, 230, 255, .08);
	overflow: hidden;
}
/* 遮罩淡化且点击穿透：左侧 3D 画面可见、可交互；面板本身仍可操作 */
.twin-console-overlay.el-overlay { background-color: rgba(2, 12, 24, .28); pointer-events: none; }
.twin-console-overlay .twin-console-dialog.el-dialog { pointer-events: auto; }
.twin-console-dialog .el-dialog__header { flex: 0 0 auto; margin-right: 0; padding: 16px 20px 12px; border-bottom: 1px solid rgba(101, 181, 231, .16); background: linear-gradient(180deg, rgba(18, 61, 95, .72), rgba(7, 28, 46, .4)); }
.twin-console-dialog .el-dialog__headerbtn { top: 16px; right: 16px; }
.twin-console-dialog .el-dialog__headerbtn .el-dialog__close { color: #8fb4d0; }
.twin-console-dialog .el-dialog__headerbtn:hover .el-dialog__close { color: #eaf7ff; }
.twin-console-dialog .el-dialog__body { flex: 1 1 auto; min-height: 0; padding: 14px 20px 20px; overflow: auto; }
.twin-console-dialog .el-dialog__body::-webkit-scrollbar { width: 6px; }
.twin-console-dialog .el-dialog__body::-webkit-scrollbar-thumb { background: rgba(79, 214, 255, .28); border-radius: 3px; }
.console-head { display: flex; align-items: center; justify-content: space-between; padding-right: 30px; }
.console-head__title { font-size: 16px; font-weight: 700; letter-spacing: 1px; color: #f2fbff; }
.console-head__sub { margin-top: 4px; font-size: 10px; color: #8fb4d0; }
.console-head__badge { padding: 3px 10px; border-radius: 999px; font-size: 10px; color: #7fe3ff; background: rgba(79, 214, 255, .1); border: 1px solid rgba(79, 214, 255, .3); }
.console-intro { padding: 11px 13px; border-radius: 10px; font-size: 11px; line-height: 1.7; color: #a9c9df; background: rgba(79, 214, 255, .07); border-left: 3px solid rgba(79, 214, 255, .65); }
.console-intro b { color: #eaf7ff; }
.console-section { margin-top: 14px; padding: 13px; border-radius: 12px; background: rgba(255, 255, 255, .022); border: 1px solid rgba(101, 181, 231, .14); }
.console-section__head { display: flex; align-items: center; gap: 8px; margin-bottom: 11px; }
.console-section__head span { display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px; border-radius: 7px; font-size: 10px; font-weight: 700; color: #041725; background: linear-gradient(135deg, #9be7ff, #38bdf8); }
.console-section__head b { font-size: 13px; color: #eaf7ff; }
.console-section__head small { font-size: 11px; color: #a9c9df; }
.console-fields { display: grid; grid-template-columns: 1fr; gap: 12px; }
.console-field { min-width: 0; }
.console-field label { display: block; margin-bottom: 6px; font-size: 12px; font-weight: 600; color: #dcebf8; }
.console-field__check { display: flex !important; align-items: center; gap: 6px; margin-top: 7px; margin-bottom: 0 !important; font-size: 11px !important; font-weight: 500 !important; color: #bcd8ec !important; }
.console-field label b { color: #7fe3ff; font-variant-numeric: tabular-nums; }
.console-field .el-select { width: 100%; }
.console-field small { display: block; margin-top: 5px; font-size: 11px; line-height: 1.5; color: #bcd8ec; }
.console-field--slider { padding: 4px 10px 8px; border-radius: 10px; background: rgba(79, 214, 255, .04); border: 1px solid rgba(79, 214, 255, .1); }
.console-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.console-tabs { margin-top: 14px; }
.twin-console-dialog .el-tabs__header { margin-bottom: 10px; }
.twin-console-dialog .el-tabs__nav-wrap::after { height: 1px; background: rgba(101, 181, 231, .14); }
.twin-console-dialog .el-tabs__item { height: 34px; line-height: 34px; padding: 0 14px; font-size: 11px; color: #8aa6c0; }
.twin-console-dialog .el-tabs__item.is-active { color: #7fe3ff; font-weight: 600; }
.twin-console-dialog .el-tabs__active-bar { height: 2px; border-radius: 2px; background: linear-gradient(90deg, #2f9fe0, #7fe3ff); }
.twin-console-dialog .el-tabs__content { min-height: 180px; }
.console-tip { padding: 8px 11px; margin-bottom: 10px; border-radius: 8px; font-size: 10px; line-height: 1.6; color: #9fc1da; background: rgba(79, 214, 255, .05); border: 1px dashed rgba(101, 181, 231, .18); }
.twin-console-dialog .el-button { --el-button-bg-color: rgba(79, 214, 255, .09); --el-button-border-color: rgba(79, 214, 255, .28); --el-button-text-color: #cfe8fa; --el-button-hover-bg-color: rgba(79, 214, 255, .18); --el-button-hover-border-color: rgba(130, 224, 255, .6); --el-button-hover-text-color: #ffffff; border-radius: 8px; }
.twin-console-dialog .el-button--primary { --el-button-bg-color: #2f9fe0; --el-button-border-color: #7fe3ff; --el-button-text-color: #041725; --el-button-hover-bg-color: #56c9ff; --el-button-hover-border-color: #9be7ff; --el-button-hover-text-color: #041725; font-weight: 700; box-shadow: 0 0 16px rgba(79, 214, 255, .32); }
.twin-console-dialog .el-input__wrapper,
.twin-console-dialog .el-select__wrapper { background: rgba(4, 18, 30, .75); box-shadow: 0 0 0 1px rgba(79, 214, 255, .2) inset; border-radius: 8px; }
.twin-console-dialog .el-input__inner,
.twin-console-dialog .el-select__selected-item { color: #eaf7ff; font-size: 12px; }
.twin-console-dialog .el-select__placeholder { color: #9db8d0; font-size: 12px; }
.twin-console-dialog .el-slider__runway { background: rgba(79, 214, 255, .16); }
.twin-console-dialog .el-slider__bar { background: linear-gradient(90deg, #2f9fe0, #7fe3ff); }
.twin-console-dialog .el-slider__button { border-color: #9be7ff; background: #0a2338; }
/* 弹窗结果区可读性：原 9-10px 在深色底上偏暗，统一提到 11-12px */
.twin-console-dialog .console-tip { font-size: 12px; color: #bcd8ec; }
.twin-console-dialog .ctrl-kv { font-size: 12px; color: #a9c9df; gap: 12px; border-bottom: 1px dashed rgba(101, 181, 231, .1); }
.twin-console-dialog .ctrl-kv b { color: #eaf7ff; text-align: right; word-break: break-word; }
.twin-console-dialog .ctrl-hint { font-size: 11px; color: #9fc1da; }
.twin-console-dialog .ctrl-source { font-size: 11px; color: #9fd8f5; }
.twin-console-dialog .ctrl-hist { font-size: 11px; color: #bcd8ec; }
.twin-console-dialog .ctrl-code { font-size: 11px; color: #b8ecc9; }
@media (max-width: 900px) {
	.console-fields { grid-template-columns: 1fr 1fr; }
	.console-field--slider { grid-column: 1 / -1; }
}
</style>
