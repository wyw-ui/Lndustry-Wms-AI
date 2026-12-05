<template>
	<div class="rack3d" :class="{ 'rack3d--public': isPublic }">
		<header class="rack3d__bar">
			<div class="rack3d__brand">
				<span class="rack3d__logo">WMS</span>
				<div class="rack3d__brand-text">
					<strong>立体仓库调度三维演示</strong>
					<small>{{ loaded ? `${warehouseName} · ${aisles.length} 排货架 · ${stackerCount} 台堆垛机 · ${cells.length} 库位` : '尚未加载' }}</small>
				</div>
			</div>
			<div class="rack3d__stats">
				<div class="rack3d__chip"><i class="rack3d__num">{{ cells.length }}</i><span>库位总数</span></div>
				<div class="rack3d__chip"><i class="rack3d__num rack3d__num--ok">{{ usedCount }}</i><span>已占用</span></div>
				<div class="rack3d__chip"><i class="rack3d__num rack3d__num--warn">{{ activeCount }}</i><span>待执行任务</span></div>
				<div class="rack3d__chip" :data-state="isPublic ? 'mock' : 'online'">
					<i class="rack3d__dot"></i><span>{{ isPublic ? '外部只读' : '在线演示' }}</span>
				</div>
				<span class="rack3d__clock">{{ clock }}</span>
				<el-tooltip :content="demoMode ? '演示模式：操作只改前端临时数据，刷新页面恢复数据库真实数据' : '真实模式：操作会写入数据库并同步硬件任务'" placement="bottom">
					<span class="rack3d__demo">
						<el-switch v-model="demoMode" size="small" :disabled="isPublic" @change="onDemoModeChange" />
						<span>{{ demoMode ? '演示' : '真实' }}</span>
					</span>
				</el-tooltip>
				<!-- 外部只读链接只镜像真实任务，不提供前端模拟入口（避免假任务混进现场演示） -->
				<el-button v-if="!isPublic" type="warning" size="small" :loading="busy" @click="simulateSelected">
					{{ demoMode ? '模拟执行' : '执行选中任务' }}
				</el-button>
				<el-button v-if="!isPublic" size="small" plain :loading="checkingConfig" @click="openConfigCheck">配置体检</el-button>
				<el-button v-if="!isPublic" type="primary" plain size="small" @click="copyPublicLink">复制外部链接</el-button>
			</div>
		</header>

		<main class="rack3d__main">
			<!-- 左侧作业面板 -->
			<aside class="rack3d__side rack3d__side--left">
				<div class="rack3d__block">
					<div class="rack3d__block-title">仓库</div>
					<el-select v-model="warehouseId" :disabled="loading" style="width: 100%" @change="onWarehouseChange">
						<el-option v-for="w in warehouses" :key="w.id" :label="w.name" :value="w.id" />
					</el-select>
					<el-button class="rack3d__load" type="primary" :loading="loading" @click="refresh()">加载 / 刷新</el-button>
					<div class="rack3d__hint rack3d__hint--mini">切换仓库优先用已缓存快照；点「加载 / 刷新」才重新拉取</div>
				</div>

				<div class="rack3d__block">
					<div class="rack3d__block-title">指定作业库位</div>
					<el-select
						v-model="cellSelectValue"
						class="rack3d__cell-select"
						size="small"
						filterable
						clearable
						:disabled="!cells.length"
						placeholder="按 X列 / Y层 / Z排 排序选择"
					>
						<el-option v-for="c in sortedCells" :key="c.id" :label="cellLabel(c)" :value="c.id" />
					</el-select>
					<template v-if="selectedCell">
						<div class="rack3d__cell-tag">{{ selectedCell.code }}</div>
						<div class="rack3d__cell-meta">
							X{{ selectedCell.colNo }} 列 / Y{{ selectedCell.layerNo }} 层 / Z{{ selectedCell.rowNo }} 排 ·
							{{ selectedCell.depthNo === 2 ? '深位' : '前位' }}
						</div>
						<div class="rack3d__cell-meta">
							状态：{{ statusText(selectedCell.status) }} ·
							{{ selectedCell.hasPallet ? (selectedCell.hasCargo === false || selectedCell.loadLevel === 0 ? '空托盘' : '托盘+物料') : '空库位' }}
						</div>
						<div class="rack3d__hint rack3d__hint--mini">库位信息、托盘内容与出入库/移库/盘点操作在右侧看板</div>
					</template>
					<div v-else class="rack3d__hint">点击 3D 场景中的库位格子，或在上方下拉中选择作业位</div>
				</div>

				<div class="rack3d__block">
					<div class="rack3d__block-title">图例</div>
					<div class="rack3d__legend"><i class="dot dot--empty"></i>空闲库位</div>
					<div class="rack3d__legend"><i class="dot dot--pallet"></i>托盘 + 物料</div>
					<div class="rack3d__legend"><i class="dot dot--pallet-empty"></i>空托盘（只占位）</div>
					<div class="rack3d__legend"><i class="dot dot--task"></i>任务中</div>
					<div class="rack3d__legend"><i class="dot dot--cache"></i>缓存位（零点库位）</div>
					<div class="rack3d__legend"><i class="dot dot--deep"></i>深位空槽（外侧）</div>
					<div class="rack3d__legend"><i class="dot dot--zero"></i>零点（出入库口）</div>
				</div>
			</aside>

			<!-- 3D 画布 -->
			<div ref="canvasRef" v-loading="loading" class="rack3d__canvas" element-loading-text="正在加载立体库…">
				<div v-if="!loaded && !loading" class="rack3d__placeholder">选择仓库后点击「加载 / 刷新」展示立体库</div>
				<div v-else-if="loaded && !cells.length && !loading" class="rack3d__placeholder">
					{{ !aisles.length ? '该仓库还没有启用巷道，请先在「巷道管理」新增巷道并绑定堆垛机' : '该仓库的巷道还没有配置坐标的库位，请先到「库位管理」批量生成或补全行列层坐标' }}
				</div>
				<!-- 点击库位弹出的详情卡：库位 / 托盘号 / 托盘上物料简略信息 / 任务 -->
				<div v-if="cellPopup" class="rack3d__pop" :style="popupStyle">
					<div class="rack3d__pop-head">
						<span class="rack3d__pop-code">{{ cellPopup.cell.code }}</span>
						<button class="rack3d__pop-close" type="button" @click="closePopup">×</button>
					</div>
					<div class="rack3d__pop-row">
            坐标：X{{ cellPopup.cell.rowNo  }} / Y{{ cellPopup.cell.colNo }} / Z{{ cellPopup.cell.layerNo }}
						· {{ cellPopup.cell.depthNo === 2 ? '深位' : '前位' }}
					</div>
					<div class="rack3d__pop-row">状态：{{ statusText(cellPopup.cell.status) }}</div>
					<div class="rack3d__pop-row">
						托盘：{{
							popupDetail?.hasPallet
								? popupDetail.container?.code || '已占用托盘'
								: '无'
						}}
					</div>
					<template v-if="popupDetail?.hasPallet">
						<div v-if="popupDetail.items.length" class="rack3d__pop-items">
							<div
								v-for="item in popupDetail.items"
								:key="`${item.skuId}-${item.batchNo}`"
								class="rack3d__pop-item"
							>
								<span class="rack3d__pop-item-name">{{ item.skuName || item.skuCode }}</span>
								<b class="rack3d__pop-item-qty">×{{ item.qty }}{{ item.unit ? ` ${item.unit}` : '' }}</b>
							</div>
							<div class="rack3d__pop-total">
								共 {{ popupDetail.items.length }} 种物料 · 合计 {{ popupDetail.totalQty }}
							</div>
						</div>
						<div v-else-if="detailLoading" class="rack3d__pop-row rack3d__pop-row--muted">正在读取物料明细…</div>
						<div v-else-if="isPublic" class="rack3d__pop-row rack3d__pop-row--muted">
							外部只读链接不展示物料明细
						</div>
						<div v-else class="rack3d__pop-row rack3d__pop-row--muted">空托盘，托盘上暂无物料</div>
					</template>
					<div class="rack3d__pop-row">任务：{{ cellPopup.cell.hasTask ? '有在途任务' : '无在途任务' }}</div>
				</div>
				<!-- 外部只读链接：设备动画期间的作业信息（入库/出库/移库 + 库位编码），播完自动隐藏 -->
				<div v-if="isPublic && animTask" class="rack3d__now">
					<div class="rack3d__now-head">
						<i class="rack3d__now-dot"></i>
						<span>{{ OPT_TYPE_TEXT[animTask.optType] ?? '任务' }}中</span>
						<em>{{ animTask.statusText }}</em>
					</div>
					<div class="rack3d__now-route">{{ taskRouteCodes(animTask) }}</div>
					<div class="rack3d__now-row">任务号 {{ animTask.taskNo }}</div>
				</div>
				<!-- 底部视角切换 -->
				<div class="rack3d__views">
					<div class="rack3d__view-group">
						<button
							v-for="v in VIEW_MODES"
							:key="v.value"
							type="button"
							class="rack3d__view-btn"
							:class="{ 'is-active': viewMode === v.value }"
							@click="switchView(v.value)"
						>
							{{ v.label }}
						</button>
					</div>
					<span class="rack3d__views-divider"></span>
					<span class="rack3d__views-label">库位名称</span>
					<el-switch v-model="labelsOn" size="small" @change="onLabelsChange" />
					<span class="rack3d__views-divider"></span>
					<span class="rack3d__views-label">自动环绕</span>
					<el-switch v-model="autoRotate" size="small" @change="onAutoRotate" />
					<span class="rack3d__views-divider"></span>
					<span class="rack3d__views-label" title="第1排＝绑定堆垛机的那排；默认第1排在右、关联排在左，轨道夹在两排中间">
						货架左右
					</span>
					<div class="rack3d__view-group" title="默认：第1排（绑定堆垛机）在右 → 货架2｜轨道｜货架1">
						<button
							type="button"
							class="rack3d__view-btn"
							:class="{ 'is-active': rowFirstRight }"
							@click="setRowFirstSide(true)"
						>
							第1排在右
						</button>
						<button
							type="button"
							class="rack3d__view-btn"
							:class="{ 'is-active': !rowFirstRight }"
							@click="setRowFirstSide(false)"
						>
							第1排在左
						</button>
					</div>
					<span class="rack3d__views-divider"></span>
					<div class="rack3d__progress-wrap">
						<span class="rack3d__progress-label">{{ progress.label }}</span>
						<div class="rack3d__progress"><i :style="{ width: `${progress.percent}%` }"></i></div>
					</div>
				</div>
			</div>

			<!-- 右侧：库位看板 + 当前操作 + 任务队列 + 执行日志 -->
			<aside v-if="!isPublic" class="rack3d__side rack3d__side--right">
				<!-- ① 库位看板：库位信息 / 托盘内容 / 操作按钮，全部围绕当前选中库位 -->
				<div v-loading="detailLoading" class="rack3d__board">
					<div class="rack3d__block-title">
						库位看板
						<span class="rack3d__mode-tag" :class="demoMode ? 'is-demo' : 'is-real'">{{ demoMode ? '演示' : '真实' }}</span>
					</div>

					<template v-if="selectedCell">
						<!-- 库位信息 -->
						<div class="rack3d__loc">
							<div class="rack3d__loc-head">
								<span class="rack3d__loc-code">{{ selectedCell.code }}</span>
								<el-tag
									size="small"
									:type="displayDetail?.hasPallet ? (displayDetail.items.length ? 'success' : 'warning') : 'info'"
								>
									{{ displayDetail?.hasPallet ? (displayDetail.items.length ? '托盘+物料' : '空托盘') : '空库位' }}
								</el-tag>
							</div>
							<div class="rack3d__loc-sub">
								{{ displayDetail?.name || selectedCell.code }}
								<span v-if="displayDetail?.aisle"> · {{ displayDetail.aisle.code || displayDetail.aisle.name }}</span>
								<span v-if="displayDetail?.zone"> · {{ displayDetail.zone.name }}</span>
							</div>
							<div class="rack3d__kv">
								<span>堆垛机</span>
								<b>{{ aisleStackerText(selectedCell.aisleId) }}</b>
							</div>
							<div class="rack3d__kv">
								<span>坐标</span>
								<b>
									X{{ selectedCell.rowNo }} / Y{{ selectedCell.colNo }} / Z{{ selectedCell.layerNo }} ·
									{{ selectedCell.depthNo === 2 ? '深位' : '前位' }}
								</b>
							</div>
							<div class="rack3d__kv"><span>库位状态</span><b>{{ statusText(selectedCell.status) }}</b></div>
							<div class="rack3d__kv">
								<span>占用</span>
								<b>
									{{
										displayDetail?.hasPallet
											? displayDetail.items.length
												? `有物料 ${displayDetail.totalQty}`
												: '空托盘占位'
											: '空闲'
									}}
								</b>
							</div>
							<div v-if="displayDetail?.opcHasPallet != null" class="rack3d__kv">
								<span>设备信号</span>
								<b :class="displayDetail.opcHasPallet === displayDetail.hasPallet ? 'is-ok' : 'is-bad'">
									{{ displayDetail.opcHasPallet ? '有托盘' : '无托盘' }} ·
									{{ displayDetail.opcHasPallet === displayDetail.hasPallet ? '与台账一致' : '与台账不符' }}
								</b>
							</div>
						</div>

						<!-- 未完成任务常驻提示：与库位看板同口径，仅限制移库/盘点等物料操作；托盘出入库仍可腾挪 -->
						<div v-if="selectedRunningTask" class="rack3d__warn">
							<template v-if="demoMode">
								数据库里该库位还有未完成任务 {{ selectedRunningTask.taskNo }}（{{ selectedRunningTask.statusText || '进行中' }}）。
								演示模式不受它影响，可以继续模拟；切到「真实」模式后需先在任务队列点「修改完成」收口，才能继续移库 / 盘点。
							</template>
							<template v-else>
								存在未完成任务 {{ selectedRunningTask.taskNo }}（{{ selectedRunningTask.statusText || '进行中' }}）：
								与库位看板一致，已限制移库 / 盘点；入库 / 出库（托盘出入库）仍可用于现场腾挪托盘，
								收口后再做物料操作。
							</template>
						</div>

						<!-- 托盘内容 -->
						<div class="rack3d__block-title">托盘内容</div>
						<div v-if="displayDetail?.hasPallet" class="rack3d__pallet">
							<div class="rack3d__kv"><span>托盘编码</span><b>{{ displayDetail.container?.code || '—' }}</b></div>
							<div v-if="displayDetail.container?.name" class="rack3d__kv">
								<span>托盘名称</span><b>{{ displayDetail.container.name }}</b>
							</div>
							<div v-if="displayDetail.container?.maxUnitQty" class="rack3d__kv">
								<span>装载量</span>
								<b>{{ displayDetail.container?.currentUnitQty ?? 0 }} / {{ displayDetail.container?.maxUnitQty }}</b>
							</div>
							<div v-if="loadPercent !== null" class="rack3d__loadbar"><i :style="{ width: `${loadPercent}%` }"></i></div>
							<div v-if="displayDetail.items.length" class="rack3d__items">
								<div v-for="item in displayDetail.items" :key="`${item.skuId}-${item.batchNo}`" class="rack3d__item">
									<div class="rack3d__item-head">
										<span class="rack3d__item-name">{{ item.skuName || item.skuCode }}</span>
										<span class="rack3d__item-qty">{{ item.qty }} {{ item.unit || '' }}</span>
									</div>
									<div class="rack3d__item-sub">
										<span>{{ item.skuCode }}</span>
										<span v-if="item.batchNo">批次 {{ item.batchNo }}</span>
										<el-button size="small" text type="warning" :disabled="busy" @click="handleCheck(item)">
											盘点
										</el-button>
									</div>
								</div>
							</div>
							<div v-else class="rack3d__hint">空托盘：托盘在位，托盘上暂无物料明细</div>
						</div>
						<div v-else class="rack3d__hint">该库位暂无托盘；可执行「入库」把托盘送入</div>

						<!-- 操作按钮：入库 / 出库 / 移库（盘点入口在托盘物料行内） -->
						<div class="rack3d__block-title">库位操作</div>
						<el-input
							v-model="operationCellCode"
							size="small"
							class="rack3d__input"
							clearable
							placeholder="操作库位号（点击 3D 或下拉选择后自动填入）"
							@keyup.enter="applyOperationCode"
							@blur="applyOperationCode"
						/>
						<div class="rack3d__ops">
							<el-button size="small" type="success" :loading="busy" @click="handleInbound">入库</el-button>
							<el-button size="small" type="danger" plain :loading="busy" @click="handleOutbound">出库</el-button>
							<el-button size="small" type="warning" :loading="busy" :disabled="!moveTargetId || materialLocked" @click="handleMove">移库</el-button>
						</div>
						<el-input
							v-model="containerCode"
							size="small"
							class="rack3d__input"
							:placeholder="demoMode ? '入库托盘编码（留空自动生成演示托盘）' : '入库托盘编码（真实模式必填）'"
						/>
						<el-select
							v-model="moveTargetId"
							size="small"
							filterable
							clearable
							class="rack3d__cell-select"
							:disabled="!moveTargetOptions.length || materialLocked"
							placeholder="移库目标库位（仅空位可选）"
						>
							<el-option v-for="o in moveTargetOptions" :key="o.id" :label="o.label" :value="o.id" />
						</el-select>
						<div class="rack3d__hint rack3d__hint--mini">
							入库/出库为明确的单方向操作；盘点入口在托盘物料行右侧。
							{{
								demoMode
									? '演示模式：任务只保存在页面内存，刷新恢复数据库数据'
									: '真实模式：任务写入数据库并同步硬件，动画播完后点任务上的「修改完成」'
							}}
						</div>
					</template>
					<div v-else class="rack3d__hint">点击 3D 场景中的库位，或在上方下拉选择作业位；这里展示库位信息、托盘内容与操作</div>
				</div>

				<!-- ② 当前操作：执行入库/出库/移库时，这里明确显示操作类型、任务号、路线、托盘与阶段 -->
				<div class="rack3d__op">
					<div class="rack3d__block-title">当前操作</div>
					<div v-if="currentTask || progress.percent > 0" class="rack3d__op-card">
						<div class="rack3d__op-head">
							<span class="rack3d__op-type">{{ currentOptText }}</span>
							<el-tag size="small" :type="currentTask ? statusTagType(currentTask.status) : 'warning'">
								{{ currentTask?.statusText ?? progress.label }}
							</el-tag>
						</div>
						<div class="rack3d__op-row">任务号：{{ currentTask?.taskNo ?? '—' }}</div>
						<div class="rack3d__op-row">操作内容：{{ currentTask ? taskRouteText(currentTask) : progress.label }}</div>
						<div class="rack3d__op-row">托盘：{{ taskPalletText(currentTask) }}</div>
						<div class="rack3d__op-step">{{ progress.label }}</div>
						<div class="rack3d__progress"><i :style="{ width: `${progress.percent}%` }"></i></div>
					</div>
					<div v-else class="rack3d__hint">点击库位执行入库 / 出库 / 移库 / 盘点，这里显示正在执行的操作内容</div>
				</div>

				<!-- ③ 任务队列：创建完在右侧展示，可执行、可「修改完成」 -->
				<div class="rack3d__block-title rack3d__queue-title">
					任务队列
					<el-tag size="small" type="info">{{ visibleTasks.length }}</el-tag>
				</div>
				<div v-if="!visibleTasks.length" class="rack3d__hint">暂无任务：在上方选择库位后执行入库 / 出库 / 移库 / 盘点</div>
				<div
					v-for="t in visibleTasks"
					:key="t.id"
					class="rack3d__task"
					:class="{ 'rack3d__task--active': currentTask?.id === t.id }"
					@click="currentTask = t"
				>
					<div class="rack3d__task-head">
						<span class="rack3d__task-no">{{ t.taskNo }}</span>
						<el-tag size="small" :type="statusTagType(t.status)">{{ t.statusText }}</el-tag>
					</div>
					<div class="rack3d__task-desc">
						{{ taskRouteText(t) }}<br />
						<span class="rack3d__task-pallet">托盘：{{ taskPalletText(t) }}</span>
					</div>
					<!-- 已完成任务只留状态标签，不再提供执行/修改按钮 -->
					<div v-if="t.status === 4" class="rack3d__task-done">该任务已完成，无需操作</div>
					<div v-else class="rack3d__task-actions" @click.stop>
						<el-button size="small" text type="primary" @click="playAnimation(t)">演示动画</el-button>
						<el-button size="small" text type="warning" :loading="busy" @click="runTask(t)">
							{{ demoMode ? '模拟执行' : '执行任务' }}
						</el-button>
						<el-button size="small" text type="success" :disabled="!canFinish(t)" @click="finishTask(t)">
							修改完成
						</el-button>
					</div>
				</div>

				<!-- ④ 执行日志 -->
				<div class="rack3d__block-title rack3d__log-title">执行日志</div>
				<div class="rack3d__logs">
					<div v-for="(l, i) in logs" :key="logs.length - i" class="rack3d__log" :class="`rack3d__log--${l.type}`">
						{{ l.time }} {{ l.text }}
					</div>
				</div>
			</aside>
		</main>

		<!-- 配置体检：只读弹窗，列出会导致 3D 画不出/画歪的配置问题 -->
		<el-dialog v-model="configDialog" title="立体库配置体检" width="640px" append-to-body>
			<div v-if="configCheck" class="rack3d__check">
				<div class="rack3d__check-head">
					{{ configCheck.warehouseName }} · 共 {{ configCheck.issues.length }} 条检查结果
				</div>
				<div
					v-for="(issue, i) in configCheck.issues"
					:key="i"
					class="rack3d__check-item"
					:class="`is-${issue.level}`"
				>
					<div class="rack3d__check-title">{{ issue.title }}</div>
					<div class="rack3d__check-detail">{{ issue.detail }}</div>
				</div>
			</div>
		</el-dialog>
	</div>
</template>

<script setup lang="ts" name="wmsRack3d">
// ============================================================================
// 立体库 3D 演示页：只做数据编排与按钮动作，建模/动画交给 threeScene.ts。
// 两种入口：
//   · 工作台菜单 /wms/workbench/rack3d（登录后，可读可操作）
//   · 静态免登录路由 /wms/rack3dDemo?warehouseId=（外部链接，只读，隐藏全部写按钮）
//
// 【演示开关】
//   开：所有出入库/移库/盘点都在前端生成临时任务并改本地占位（demoPatches /
//       demoDetails / demoTasks），不调用任何写接口；刷新页面 / 点「加载刷新」 /
//       切换仓库 / 切回真实模式都会丢弃演示数据，恢复数据库真实快照。
//       —— 即使轮询到数据库里的真实任务并自动播放，演示模式下点「修改完成」
//          也只改前端状态，绝不写库（finishTask 里的 demoMode 守卫）。
//   关：调用 3D 页面专用服务 /api/wmsRack3D/*（内部委托库位看板
//       deviceInOut / move / check，业务规则与后台库位看板完全一致），
//       任务状态写入数据库；设备动画播完后由用户点「修改完成」收口，
//       堆垛机随后执行「退回默认待机位」动画。
//
// 【库位看板（右侧）】点击 3D 库位或左侧下拉选中后：
//   ① 库位信息：编码/坐标/状态/占用/设备托盘信号；
//   ② 托盘内容：托盘编码、装载量进度、物料行（空托盘显示「无物料明细」）；
//   ③ 库位操作：入库 / 出库 / 移库 / 盘点，创建任务后进入下方任务队列；
//   ④ 任务队列：可「演示动画」「执行任务」「修改完成」，点击完成卡收口；
//   ⑤ 执行日志：真实操作打印 [真实]，演示操作打印 [模拟]，便于现场区分。
//
// 【巷道与堆垛机】加载仓库内全部启用巷道：库位照常渲染，是否绑定堆垛机只决定画不画设备。
//   绑定口径统一取 wms_aisle.stacker_device_id；
//   按 stackerDeviceId 分组，每组 1~2 排共享一台设备；未绑定设备的巷道单独成排，
//   只展示货架与库位（无堆垛机/轨道/零点，也不播设备动画）。
//   巷道「关联排号」指向隔壁巷道的 row_no，用于把对面货架挂到同一台堆垛机，实现左右作业。
//
// 【操作库位回填】点击 3D 库位 / 左侧下拉选择 / 手动输入库位编码，都会写入右侧
//   「操作库位号」输入框；有托盘时同时带出托盘编码。库位下拉只显示库位编码，不混入巷道信息。
//
// 【空托盘口径】hasPallet=true 且 hasCargo=false（或 loadLevel=0）= 空托盘，
//   3D 只画木质托盘、库位格显示琥珀色；有物料才在托盘上叠货箱并显示青绿色。
//
// 【实时同步】每 3 秒轮询匿名快照 /api/wmsBoard3D/state，只合并任务与库位占位；
//   有待定/执行中任务时自动播放设备动作动画，并打印对应模式的执行日志。
// ============================================================================
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage, ElMessageBox } from 'element-plus';
import { wmsBoard3DApi, wmsRack3DApi, wmsContainerApi, wmsTaskApi } from '/@/api/wms';
import { RackScene } from './threeScene';
import type { ViewMode } from './threeScene';
import type { PalletStyle } from './instanceLayers';
import { OPT_TYPE_TEXT, TASK_STATUS_TEXT } from './types';
import type { Board3DCell, Board3DState, Board3DTask } from './types';

const VIEW_MODES: { label: string; value: ViewMode }[] = [
	{ label: '透视', value: 'persp' },
	{ label: '正视', value: 'front' },
	{ label: '俯视', value: 'top' },
	{ label: '巷道', value: 'aisle' },
];

/** 演示模式下对库位占位的临时覆盖：只存在于当前页面内存，刷新即还原数据库 */
interface CellPatch {
	hasPallet: boolean;
	palletCode: string;
	status: string;
	hasTask: boolean;
	/** 空托盘/有货托盘：与 3D 托盘层的「只画托盘 / 托盘+货箱」口径对应 */
	hasCargo?: boolean;
	/** 装载分档 0空托盘 1少量 2半载 3满载 */
	loadLevel?: number;
}

/** 演示模式下的托盘物料明细覆盖：库位 Id → 托盘 + 物料行（只在页面内存） */
interface DemoDetail {
	containerCode: string;
	items: BoardItem[];
}

/** 托盘物料行（对应后端 WmsLocationBoardItemVo，字段精简后页面消费） */
interface BoardItem {
	skuId: number;
	skuCode: string;
	skuName: string;
	unit?: string;
	batchNo?: string;
	containerCode?: string;
	qty: number;
	frozenQty?: number;
	availableQty?: number;
}

/** 托盘（对应后端 WmsLocationBoardContainerVo） */
interface BoardContainer {
	id: number;
	code: string;
	name?: string;
	locationCode?: string;
	preLocationCode?: string;
	currentUnitQty?: number | null;
	maxUnitQty?: number | null;
}

/** 库位详情（对应后端 WmsLocationBoardVo；3D 页面只消费下面这些字段） */
interface BoardDetail {
	id: number;
	warehouseId: number;
	aisleId: number;
	code: string;
	name?: string | null;
	locationType: string;
	rowNo?: number | null;
	colNo?: number | null;
	layerNo?: number | null;
	status: string;
	warehouse?: { name: string } | null;
	aisle?: { code: string; name: string } | null;
	zone?: { name: string } | null;
	container?: BoardContainer | null;
	items: BoardItem[];
	totalQty: number;
	occupyState: string;
	hasPallet: boolean;
	palletFromOpc?: boolean;
	opcHasPallet?: boolean | null;
	clickable?: boolean;
	runningTask?: { taskId: number; taskNo: string; direction: string; status: number; statusText: string } | null;
}

/** 移库目标下拉项（真实模式来自后端，演示模式由快照本地过滤） */
interface MoveTargetOption {
	id: number;
	label: string;
}

type LogType = 'info' | 'ok' | 'warn' | 'err';

const route = useRoute();
const router = useRouter();
const isPublic = computed(() => route.meta.isPublic === true);

const canvasRef = ref<HTMLElement>();
/** 数据库真实快照（轮询会持续替换，不写入任何演示数据） */
const state = ref<Board3DState | null>(null);
const warehouseId = ref(Number(route.query.warehouseId) || 0);
const currentTask = ref<Board3DTask | null>(null);
const selectedCell = ref<Board3DCell | null>(null);
/** 右侧「库位操作」输入框：点击/下拉选中库位时自动写入库位编码，也可手动输入编码回车选中 */
const operationCellCode = ref('');
const containerCode = ref('');
/**
 * 本次入库托盘的真实装载信息（登录只读查询；快照托盘码是掩码，不能用来判断）。
 * 真实/演示模式共用：演示不写库，也用这份数据驱动 3D 货箱与右侧看板，保证两边一致。
 */
interface InboundContainerInfo {
	code: string;
	level: number;
	style: PalletStyle;
	items: BoardItem[];
}
const inboundInfo = ref<InboundContainerInfo | null>(null);
/** 本次入库托盘信息所属任务 Id：轮询自动播放的其它入库任务不复用上一次的装载分档 */
const inboundTaskId = ref<number | null>(null);
/** 容器查询缓存：同一托盘编码在一次页面会话里只查一次 */
const containerInfoCache = new Map<string, InboundContainerInfo>();
/** 配置体检结果与弹窗状态：只读，不写业务数据 */
const configCheck = ref<{ warehouseName: string; issues: { level: string; title: string; detail: string }[] } | null>(null);
const checkingConfig = ref(false);
const configDialog = ref(false);
const moveTargetId = ref<number | undefined>();
const loading = ref(false);
const busy = ref(false);
const loaded = ref(false);
const viewMode = ref<ViewMode>('persp');
const autoRotate = ref(false);
const labelsOn = ref(true);
/** 演示开关：默认开；关闭后才允许真实写库操作 */
const demoMode = ref(true);
/**
 * 左右排序：绑定堆垛机的巷道默认放在右侧，可整体互换。
 * 这里 true 对应「第 1 排（自身绑定设备的那排）在右」，与场景默认布局保持一致。
 */
const rowFirstRight = ref(true);
/** 点击 3D 库位弹出的详情卡：库位 + 画布内点击坐标 */
const cellPopup = ref<{ cell: Board3DCell; x: number; y: number } | null>(null);
/** 演示覆盖：库位 Id → 临时占位，刷新/切换仓库/切模式会清空 */
const demoPatches = ref<Record<number, CellPatch>>({});
/** 演示覆盖：库位 Id → 临时托盘/物料明细（只在前端展示，不写库） */
const demoDetails = ref<Record<number, DemoDetail>>({});
/** 演示任务：只保存在前端，不写任务表 */
const demoTasks = ref<Board3DTask[]>([]);
/** 当前选中库位的看板详情（库位 + 托盘 + 物料行 + 进行中任务） */
const detail = ref<BoardDetail | null>(null);
const detailLoading = ref(false);
/** 移库目标：真实模式由后端规则返回，演示模式由前端快照过滤 */
const remoteMoveTargets = ref<MoveTargetOption[]>([]);
/** 详情请求序号：快速连点库位时丢弃过期响应，避免右侧显示上一个库位的数据 */
let detailSeq = 0;
/** 手动建任务期间挂起轮询自动播放，避免同一条任务被自动播放和手动执行各播一遍 */
let holdAutoPlay = false;
/**
 * 外部只读链接的「作业信息」卡：仅在设备动画播放期间有值，播完立即清空。
 * 动画播放入口统一走 playSceneTask()，这里才有可靠的「有动画才显示」开关。
 */
const animTask = ref<Board3DTask | null>(null);
/** 队列「已完成」文案（区别于后端的「回调执行完」，现场看得更直白） */
const STATUS_DONE_TEXT = '已完成';

/**
 * 最近完成的真实任务：任务中心/后台完成是 2→4 一步写库，快照不再返回状态 4，
 * 队列行会直接消失；这里缓存到页面内存，让队列能显示「已完成」并可回看。
 * 只给任务队列用，不参与 3D 场景与库位锁定判断。
 */
const recentDone = ref<{ task: Board3DTask; at: number }[]>([]);
const logs = ref<{ time: string; text: string; type: LogType }[]>([]);
/** 顶栏时钟（参考页面右上角实时时间） */
const clock = ref('');
let clockTimer = 0;
/** 底部执行进度：由 3D 场景在设备动作各阶段回调更新 */
const progress = ref({ label: '就绪', percent: 0 });
/** 上一次阶段文案：阶段变化时才写日志，避免同一阶段刷屏 */
let lastStageLabel = '';

const warehouses = computed(() => state.value?.warehouses ?? []);
const warehouseName = computed(() => state.value?.warehouseName ?? '');
const aisles = computed(() => state.value?.aisles ?? []);
/** 堆垛机数量：按后端下发的 stackerDeviceId 去重（未绑定设备的巷道仍会下发库位，但不计入） */
const stackerCount = computed(() => new Set(aisles.value.map((a) => a.stackerDeviceId ?? 0).filter(Boolean)).size);
/** 数据库快照里的有效库位（缺列/层坐标的历史库位不落到货架上） */
const realCells = computed(() => (state.value?.cells ?? []).filter((c) => c.colNo > 0 && c.layerNo > 0));
/** 页面展示库位 = 数据库快照 + 演示覆盖（只改内存） */
const cells = computed(() =>
	realCells.value.map((cell) => {
		const patch = demoPatches.value[cell.id];
		return patch ? { ...cell, ...patch } : cell;
	})
);
/** 真实任务 + 前端演示任务 */
const tasks = computed(() => [...(state.value?.tasks ?? []), ...demoTasks.value]);
/** 交给 3D 场景的完整视图：真实数据叠加演示任务/占位，场景层无需感知模式 */
const viewState = computed<Board3DState | null>(() => {
	if (!state.value) return null;
	return { ...state.value, cells: cells.value, tasks: tasks.value };
});
const usedCount = computed(() => cells.value.filter((c) => c.hasPallet).length);
const activeCount = computed(() => tasks.value.length);

/**
 * 右侧库位看板最终展示的数据 = 后端详情（真实库位/托盘/物料行）+ 演示覆盖。
 * 演示入库/出库/移库/盘点只改 demoPatches / demoDetails，这里按当前选中库位合并，
 * 因此右侧和 3D 场景能同步变化，但数据库一份数据都没动。
 */
const displayDetail = computed<BoardDetail | null>(() => {
	const cell = selectedCell.value;
	if (!cell) return null;
	const base = detail.value?.id === cell.id ? detail.value : synthDetail(cell);
	const patch = demoPatches.value[cell.id];
	if (!patch) return base;
	if (!patch.hasPallet) {
		return { ...base, hasPallet: false, container: null, items: [], totalQty: 0, occupyState: 'Empty' };
	}
	const demo = demoDetails.value[cell.id];
	const items = demo?.items ?? base.items ?? [];
	return {
		...base,
		hasPallet: true,
		container:
			base.container ??
			({
				id: 0,
				code: demo?.containerCode || patch.palletCode,
				name: '演示托盘',
				locationCode: base.code,
				currentUnitQty: null,
				maxUnitQty: null,
			} as BoardContainer),
		items,
		totalQty: items.reduce((sum, item) => sum + Number(item.qty || 0), 0),
		occupyState: items.length ? 'Occupied' : 'Empty',
	};
});

/** 托盘装载进度（有最大装载量才显示进度条，避免 0/NULL 时画成空条） */
const loadPercent = computed<number | null>(() => {
	const container = displayDetail.value?.container;
	if (!container?.maxUnitQty || container.maxUnitQty <= 0) return null;
	return Math.min(100, Math.round(((container.currentUnitQty ?? 0) / container.maxUnitQty) * 100));
});

/**
 * 点击 3D 库位弹出的详情卡数据：必须是弹窗对应库位，
 * 防止快速连点时把上一个库位的托盘/物料串到当前弹窗。
 */
const popupDetail = computed<BoardDetail | null>(() => {
	const popup = cellPopup.value;
	const d = displayDetail.value;
	return popup && d && d.id === popup.cell.id ? d : null;
});

/**
 * 任务队列数据源 = 在途任务 + 演示任务 + 最近完成的真实任务。
 * 状态 4 不再从快照下发，靠 recentDone 留住这一行，现场才能看到「已完成」而不是任务凭空消失。
 * 注意：只给队列用；3D 场景与库位锁定仍只看 state.tasks，已完成任务不能把库位标成「任务中」
 */
const queueTasks = computed(() => {
	const live = new Set(tasks.value.map((t) => t.id));
	const done = recentDone.value.filter((d) => !live.has(d.task.id)).map((d) => d.task);
	return [...tasks.value, ...done];
});

/** 右侧任务队列：选中库位时只看与该库位相关的任务，未选中时看全仓在途任务 + 最近完成记录 */
const visibleTasks = computed(() => {
	const id = selectedCell.value?.id;
	if (!id) return queueTasks.value;
	return queueTasks.value.filter((t) => t.sourceLocationId === id || t.targetLocationId === id);
});
/**
 * 选中库位的未完成任务（与后台库位看板同一口径）。
 * 与库位看板一致：只限制移库/盘点等物料操作，托盘出入库（入库/出库）仍可腾挪托盘。
 * 页面用常驻提示告诉现场「先点修改完成」，而不是等点了按钮才弹一条容易被忽略的 toast。
 */
const selectedRunningTask = computed(() =>
	selectedCell.value ? runningTaskOf(selectedCell.value) : undefined
);
/** 物料类操作是否被未完成任务锁住（演示模式只提示、不锁；真实模式与看板一致禁用） */
const materialLocked = computed(() => !demoMode.value && !!selectedRunningTask.value);
/** 右侧「当前操作」标题：入库 / 出库 / 移库 / 待机 */
const currentOptText = computed(() => {
	const task = currentTask.value;
	if (task) return OPT_TYPE_TEXT[task.optType] ?? '任务';
	return progress.value.percent > 0 ? progress.value.label : '待机';
});

/** 当前操作涉及的托盘编码（入库看目标位/待分配，出库与移库看源位） */
function taskPalletText(task: Board3DTask | null): string {
	if (!task) return '—';
	if (task.optType === 0) {
		const target = cells.value.find((c) => c.id === task.targetLocationId);
		return target?.palletCode || containerCode.value.trim() || '待分配';
	}
	const source = cells.value.find((c) => c.id === task.sourceLocationId);
	return source?.palletCode || '—';
}

/** 装载分档收敛到 0~3 */
function clampLevel(v: number): number {
	return Math.max(0, Math.min(3, Math.round(Number(v) || 0)));
}

/**
 * 任务搬运托盘的装载分档（0=只画托盘，1/2/3=托盘+货箱）：
 *   · 入库统一按「任务中的托盘」判定 —— 真实快照任务（后端按明细容器码聚合）与演示本地任务都自带分档，
 *     页面发起 / 轮询自动播放 / 重播 / 执行已有在途任务四条入口结果一致；
 *   · 老快照无该字段时才退回本页本次入库查到的 inboundInfo；
 *   · 出库/移库按源库位快照判断。
 */
function taskPalletLevel(task: Board3DTask): number {
	if (task.optType === 0) {
		if (task.hasCargo === false) return 0;
		if (typeof task.loadLevel === 'number') return clampLevel(task.loadLevel);
		if (inboundInfo.value && inboundTaskId.value === task.id) return clampLevel(inboundInfo.value.level);
		return 0;
	}
	const source = cells.value.find((c) => c.id === task.sourceLocationId);
	return source?.hasPallet && source.hasCargo !== false ? clampLevel(Number(source.loadLevel) || 0) : 0;
}

/** 任务搬运容器外观：入库优先用任务自带的容器类型/尺寸；出库/移库用源库位快照 */
function taskPalletStyle(task: Board3DTask): PalletStyle | undefined {
	if (task.optType === 0) {
		if (task.containerType && task.containerType > 0) {
			return {
				type: task.containerType,
				long: task.containerLong,
				wide: task.containerWide,
				height: task.containerHeight,
			};
		}
		return inboundTaskId.value === task.id ? inboundInfo.value?.style : undefined;
	}
	const source = cells.value.find((c) => c.id === task.sourceLocationId);
	if (!source) return undefined;
	return {
		type: source.containerType ?? 1,
		long: source.containerLong,
		wide: source.containerWide,
		height: source.containerHeight,
	};
}

/** 巷道顺序：排(RowNo) → 列(ColNo) → Id，与 3D 场景 Z 轴一致 */
const aisleOrder = computed(() => {
	const sorted = [...aisles.value].sort(
		(a, b) => (a.rowNo ?? 0) - (b.rowNo ?? 0) || (a.colNo ?? 0) - (b.colNo ?? 0) || a.id - b.id
	);
	return new Map(sorted.map((a, index) => [a.id, index]));
});
/** 巷道 Id → 编码，用于库位下拉文案 */
const aisleCodeById = computed(() => new Map(aisles.value.map((a) => [a.id, a.code])));

/**
 * 库位排序：巷道 → 列(X) → 层(Y) → 前后位。
 * 后端按同口径输出，这里再兜底一次，保证下拉与 3D 场景的展示顺序一致。
 */
const sortedCells = computed(() =>
	[...cells.value].sort(
		(a, b) =>
			(aisleOrder.value.get(a.aisleId) ?? 0) - (aisleOrder.value.get(b.aisleId) ?? 0) ||
			a.colNo - b.colNo ||
			a.layerNo - b.layerNo ||
			a.depthNo - b.depthNo
	)
);

/**
 * 移库目标下拉：
 *   · 真实模式优先用后端 GetMoveTargets 的结果（同仓库/可用/无托盘/深位前位无托盘，
 *     与后台库位看板 Move 的校验完全一致）；
 *   · 演示模式（或真实接口暂不可用）按前端快照过滤空位，并排除「深位前位还有托盘」的阻挡位。
 */
const moveTargetOptions = computed<MoveTargetOption[]>(() => {
	if (!demoMode.value && !isPublic.value && remoteMoveTargets.value.length) {
		return remoteMoveTargets.value.map((t) => {
			const cell = cells.value.find((c) => c.id === t.id);
			return { id: t.id, label: cell ? cellLabel(cell) : t.label };
		});
	}
	return sortedCells.value
		.filter(
			(c) =>
				c.id !== selectedCell.value?.id &&
				!c.hasPallet &&
				!(c.depthNo === 2 && findPairCell(c)?.hasPallet)
		)
		.map((c) => ({ id: c.id, label: cellLabel(c) }));
});

/** 下拉选中值：与 3D 点击选择共用 selectedCell */
const cellSelectValue = computed<number | undefined>({
	get: () => selectedCell.value?.id,
	set: (id) => {
		const cell = sortedCells.value.find((c) => c.id === id);
		if (cell) selectCell(cell);
		else {
			selectedCell.value = null;
			operationCellCode.value = '';
			moveTargetId.value = undefined;
			scene?.setSelected(null);
		}
	},
});

/** 详情卡定位：跟随点击点，并夹在画布可视区域内 */
const popupStyle = computed(() => {
	const width = canvasRef.value?.clientWidth ?? 800;
	const height = canvasRef.value?.clientHeight ?? 600;
	const left = Math.min(Math.max(12, (cellPopup.value?.x ?? 0) + 16), Math.max(12, width - 250));
	const top = Math.min(Math.max(12, (cellPopup.value?.y ?? 0) + 16), Math.max(12, height - 280));
	return { left: `${left}px`, top: `${top}px` };
});

let scene: RackScene | null = null;
/** 仓库快照缓存：初次加载后按仓库 Id 缓存，切换仓库命中缓存不发请求；点「加载/刷新」强制重拉 */
const stateCache = new Map<number, Board3DState>();
/** 自动播放队列：加载/轮询发现待执行任务时依次播放，避免多条任务动画互相打断 */
/** 自动播放队列：状态 2 播执行动作，状态 3/4 播退回原点；避免多条任务动画互相打断 */
let playQueue: { task: Board3DTask; action: 'run' | 'home' }[] = [];
let playingTaskId = 0;
/** 已播放过的任务签名（任务 Id + 状态），避免轮询把同一条任务反复演示 */
const playedSignatures = new Set<string>();
/** 轮询定时器与并发锁 */
let pollTimer = 0;
let polling = false;
/** 播放中被跳过的渲染标记：动画结束后补一次重建，避免入库完成快照被动画挡住后画面不更新 */
let pendingRender = false;

/** 解包：request 返回完整 axios response，业务数据在 res.data.result（与本项目其他页面一致） */
function respData(res: any): any {
	return res?.data?.result ?? res?.data ?? res;
}
function respMsg(res: any): string | undefined {
	return res?.data?.result?.message ?? res?.data?.message ?? res?.message;
}

/** 追加执行日志（右侧面板，最新在前，最多 40 条） */
function log(text: string, type: LogType = 'info'): void {
	const time = new Date().toLocaleTimeString('zh-CN', { hour12: false });
	logs.value.unshift({ time, text, type });
	if (logs.value.length > 40) logs.value.pop();
}

function logPrefix(): string {
	return demoMode.value ? '[模拟]' : '[真实]';
}

/** 初始化 3D 场景；初次进入自动加载一次，之后靠加载按钮 / 切换仓库 / 3 秒轮询同步 */
onMounted(async () => {
	if (!canvasRef.value) return;
	clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false });
	clockTimer = window.setInterval(() => {
		clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false });
	}, 1000);
	// 点击空白（未命中库位）时只在弹框打开着才关，复用 × 按钮逻辑；拖拽旋转不会触发（场景内已按位移过滤）
	scene = new RackScene(canvasRef.value, onCellClick, () => {
		if (cellPopup.value) closePopup();
	});
	// 设备动作阶段 → 底部进度条（与参考页面的执行进度一致）
	scene.setStageHandler((label, percent) => {
		progress.value = { label, percent };
		// 阶段变化写一条执行日志：右侧能清楚看到「正在执行什么操作」
		if (label !== lastStageLabel) {
			lastStageLabel = label;
			log(`${logPrefix()} ${label}`, percent >= 100 ? 'ok' : 'info');
		}
		if (percent >= 100) {
			window.setTimeout(() => {
				progress.value = { label: '就绪', percent: 0 };
				lastStageLabel = '';
			}, 900);
		}
	});
	rowFirstRight.value = scene.isRowFirstRight;
	// 开发模式暴露场景，便于控制台排查实例/堆垛机是否构建（生产构建会被剔除）
	if (import.meta.env.DEV) (window as any).__rack3dScene = scene;
	await loadState();
	pollTimer = window.setInterval(() => void pollState(), 3000);

});

onBeforeUnmount(() => {

	if (clockTimer) window.clearInterval(clockTimer);
	if (pollTimer) window.clearInterval(pollTimer);
	playQueue = [];
	playingTaskId = 0;
	scene?.dispose();
	scene = null;
});

/**
 * 加载整仓快照：
 *   force=false → 命中缓存直接渲染，不发请求（切换仓库不重复拉数据）；
 *   force=true  → 点「加载/刷新」/切换模式/真实操作后强制重新拉取。
 * warehouseId=0 表示首次进入：后端回退到第一个启用仓库并回填 Id。
 */
async function loadState(force = false): Promise<void> {
	const wanted = warehouseId.value;
	if (!force && wanted && stateCache.has(wanted)) {
		applySnapshot(stateCache.get(wanted)!, true);
		return;
	}
	loading.value = true;
	try {
		const res: any = await wmsBoard3DApi.getState({ warehouseId: wanted });
		const data = respData(res) as Board3DState;
		if (!data?.warehouseId) {
			ElMessage.error('没有可展示的启用仓库');
			return;
		}
		stateCache.set(data.warehouseId, data);
		applySnapshot(data, false);
	} catch (e: any) {
		ElMessage.error(e?.message ?? '立体库状态加载失败');
		log(`[真实] 加载失败：${e?.message ?? '未知错误'}`, 'err');
	} finally {
		loading.value = false;
	}
}

/** 快照落到页面与 3D 场景；动画进行中时只更新面板，等收口后再重建 */
function applySnapshot(data: Board3DState, fromCache: boolean): void {
	const keepView = loaded.value;
	state.value = data;
	warehouseId.value = data.warehouseId;
	loaded.value = true;
	refreshSelection();
	renderView(keepView);
	log(`${fromCache ? '使用缓存' : '[真实] 加载'} ${data.warehouseName}：${data.aisles.length} 条巷道 / ${data.cells.length} 库位 / ${data.tasks.length} 任务`, fromCache ? 'info' : 'ok');
	// 巷道全部未绑定堆垛机时仍展示货架/库位，只是没有设备动画，明确提示去配置，避免误以为数据没加载
	if (data.aisles.length && !stackerCount.value) {
		log(`${logPrefix()} 当前仓库的巷道均未绑定堆垛机：只展示货架与库位，不播放设备动画（可在「巷道管理」绑定堆垛机）`, 'warn');
	}
	queueAutoPlay();
	// 快照更新后同步刷新当前库位详情（托盘/物料/进行中任务），右侧看板不显示旧数据
	if (selectedCell.value) void loadDetail();
}

/**
 * 把当前视图（真实 + 演示）交给场景；播放中不重建，避免堆垛机提前回位。
 * 播放中跳过时记 pendingRender，动画结束后由 flushPendingRender 补一次，
 * 避免「入库完成瞬间快照已更新、但被动画挡住后签名不再变化」导致画面停在空托盘。
 */
function renderView(keepView = true): void {
	if (!scene) return;
	if (scene.isPlaying) {
		pendingRender = true;
		return;
	}
	pendingRender = false;
	const data = viewState.value;
	if (!data) return;
	scene.render(data, keepView);
	scene.setSelected(selectedCell.value?.id ?? null);
	scene.setLabelsVisible(labelsOn.value);
}

/** 动画结束后补渲染：存在被播放挡掉的快照更新时，按最新视图重建一次 */
function flushPendingRender(): void {
	if (!pendingRender || !scene || scene.isPlaying) return;
	renderView(true);
}

/** 轮询数据库真实状态：只合并任务/占位，不打断动画；状态变化打印真实日志 */
async function pollState(): Promise<void> {
	if (polling || loading.value || !loaded.value) return;
	polling = true;
	try {
		const res: any = await wmsBoard3DApi.getState({ warehouseId: warehouseId.value });
		const data = respData(res) as Board3DState;
		if (!data?.warehouseId || data.warehouseId !== warehouseId.value) return;
		const prev = state.value;
		const changed = snapshotSignature(prev) !== snapshotSignature(data);
		state.value = data;
		stateCache.set(data.warehouseId, data);
		refreshSelection();
		// 队列里的「已完成」记录保留 10 分钟，过期自动清理，避免越堆越多
		const expireAt = Date.now() - 10 * 60 * 1000;
		if (recentDone.value.some((d) => d.at < expireAt))
			recentDone.value = recentDone.value.filter((d) => d.at >= expireAt);
		logRealChanges(prev, data);
		queueVanishedHomeTasks(prev, data);
		if (changed) renderView(true);
		queueAutoPlay();
	} catch {
		// 轮询失败静默，下一轮继续，避免日志刷屏
	} finally {
		polling = false;
	}
}

/** 快照指纹：只用任务状态 + 库位占位，避免每次对象重建都重绘 3D */
function snapshotSignature(data: Board3DState | null): string {
	if (!data) return '';
	const cellPart = data.cells.map((c) => `${c.id}:${c.hasPallet ? 1 : 0}:${c.hasCargo ? 1 : 0}:${c.loadLevel}:${c.hasTask ? 1 : 0}:${c.status}`).join('|');
	const taskPart = data.tasks.map((t) => `${t.id}:${t.status}`).join(',');
	return `${cellPart}#${taskPart}`;
}

/** 真实任务/库位变化日志（演示任务不参与，避免混在真实日志里） */
function logRealChanges(prev: Board3DState | null, next: Board3DState): void {
	if (!prev) return;
	const prevTasks = new Map(prev.tasks.map((t) => [t.id, t]));
	next.tasks.forEach((task) => {
		const old = prevTasks.get(task.id);
		if (!old) {
			log(`[真实] 新任务 ${task.taskNo} · ${OPT_TYPE_TEXT[task.optType] ?? '任务'} · ${task.statusText}`, 'warn');
			return;
		}
		if (old.status === task.status) return;
		log(`[真实] 任务 ${task.taskNo} 状态：${old.statusText} → ${task.statusText}`, task.status >= 5 ? 'err' : 'info');
	});
}

/** 点「加载 / 刷新」：丢弃前端演示数据，强制从数据库重新拉取当前仓库 */
function refresh(): void {
	clearDemoData();
	moveTargetId.value = undefined;
	playedSignatures.clear();
	if (warehouseId.value) stateCache.delete(warehouseId.value);
	log(`${logPrefix()} 手动刷新：已丢弃前端演示数据，重新读取数据库真实快照`, 'warn');
	void loadState(true).then(() => loadDetail());
}

/** 切换仓库：清掉选中、演示数据和播放游标，命中缓存则直接渲染，没有缓存才请求后端 */
function onWarehouseChange(): void {
	clearDemoData();
	playQueue = [];
	playingTaskId = 0;
	playedSignatures.clear();
	currentTask.value = null;
	selectedCell.value = null;
	cellPopup.value = null;
	moveTargetId.value = undefined;
	containerCode.value = '';
	operationCellCode.value = '';
	detail.value = null;
	remoteMoveTargets.value = [];
	void loadState();
}

/** 演示数据只存在当前页面内存：清空后下一次渲染就是数据库真实快照 */
function clearDemoData(): void {
	demoPatches.value = {};
	demoDetails.value = {};
	demoTasks.value = [];
	// 本次入库托盘信息一并清掉：刷新/切仓/切模式后自动播放的任务不能误用上一轮的装载分档
	inboundInfo.value = null;
	inboundTaskId.value = null;
	// 容器查询结果也失效：同一托盘在会话中途装载变化后必须重新查，否则带物料会被画成空托
	containerInfoCache.clear();
	// 队列里的「已完成」回看记录也一起清掉：刷新/切仓/切模式后只展示本轮真实在途任务
	recentDone.value = [];
}

/** 演示/真实模式切换：切换时丢弃演示覆盖并重新按真实数据渲染 */
function onDemoModeChange(): void {
	if (isPublic.value) {
		demoMode.value = true;
		return;
	}
	clearDemoData();
	currentTask.value = null;
	selectedCell.value = null;
	cellPopup.value = null;
	moveTargetId.value = undefined;
	containerCode.value = '';
	operationCellCode.value = '';
	detail.value = null;
	remoteMoveTargets.value = [];
	playedSignatures.clear();
	playQueue = [];
	if (warehouseId.value) stateCache.delete(warehouseId.value);
	log(
		demoMode.value
			? '[模拟] 已切换到演示模式：操作只改前端临时数据，刷新页面恢复数据库真实数据'
			: '[真实] 已切换到真实模式：出入库/移库会写入数据库并同步硬件任务',
		'warn'
	);
	void loadState(true).then(() => loadDetail());
}

/**
 * 加载/轮询后按设备任务状态播放动画（与任务状态含义严格对应）：
 *   2 执行中          → 播放取货/搬运/放货动作；
 *   3 设备操作已完成  → 播放退回操作台原点；
 *   4 回调执行完      → 确保已退回原点（幂等，已在原点不重播）。
 * 同一任务同一动作只播一次；0/1/7 只等待下发，不提前播动画。
 */
function queueAutoPlay(): void {
	if (holdAutoPlay) return;
	const pending = (state.value?.tasks ?? [])
		.filter((t) => t.id > 0 && [2, 3, 4].includes(t.status))
		.sort((a, b) => a.id - b.id);
	pending.forEach((task) => {
		const action: 'run' | 'home' = task.status === 2 ? 'run' : 'home';
		const signature = `${task.id}:${task.status}:${action}`;
		if (playedSignatures.has(signature)) return;
		playedSignatures.add(signature);
		playQueue.push({ task, action });
	});
	void drainPlayQueue();
}

async function drainPlayQueue(): Promise<void> {
	if (!scene || playingTaskId) return;
	const item = playQueue.shift();
	if (!item) return;
	const { task, action } = item;
	// 任务涉及的库位所在巷道若未绑定堆垛机，没有设备可动，跳过动画（任务照常在队列里处理）
	const cellId = task.optType === 0 ? task.targetLocationId : task.sourceLocationId;
	const taskCell = cellId ? cells.value.find((c) => c.id === cellId) : undefined;
	const taskAisle = taskCell ? aisles.value.find((a) => a.id === taskCell.aisleId) : undefined;
	if (taskAisle && !taskAisle.stackerDeviceId) {
		log(`${logPrefix()} 任务 ${task.taskNo} 所在巷道未绑定堆垛机，跳过设备动画`, 'warn');
		void drainPlayQueue();
		return;
	}
	playingTaskId = task.id;
	currentTask.value = task;
	try {
		if (action === 'run') {
			log(`${logPrefix()} 任务 ${task.taskNo} 执行中，播放设备动作动画`, 'warn');
			await playSceneTask(task);
			log(
				demoMode.value
					? `[模拟] 任务 ${task.taskNo} 动画播放完成（演示模式不改任务状态）`
					: `[真实] 任务 ${task.taskNo} 设备动作播放完成，可点「修改完成」收口`,
				'ok'
			);
		} else {
			log(
				`${logPrefix()} 任务 ${task.taskNo} ${task.statusText}，播放退回操作台原点动画`,
				'info'
			);
			// 完成动作同样点亮外部作业信息卡（状态 3/4），播完自动隐藏
			animTask.value = task;
			try {
				await scene.returnHome(task);
			} finally {
				animTask.value = null;
			}
			if (task.status === 4) log(`[真实] 任务 ${task.taskNo} 已完成，设备已在原点`, 'ok');
		}
	} catch {
		// 动画失败不影响任务状态，忽略并继续下一条
	} finally {
		playingTaskId = 0;
		void drainPlayQueue();
		// 队列已空时补渲染被播放挡掉的快照更新；若还有下一条动画，isPlaying 会挡住这里
		flushPendingRender();
	}
}

/**
 * 任务从快照里「消失」= 任务中心完成时把状态一步写成 4（回调执行完），
 * 而快照只下发未终结任务（0/1/2/3/5/7），状态 4 不再返回。
 * 这里做两件事：
 *   ① 队列留一条「已完成」记录，否则这一行会凭空消失；
 *   ② 对上一帧还在执行中/设备已完成的任务补一次退回原点动画，外部只读链接同样能看到完成动作。
 */
function queueVanishedHomeTasks(prev: Board3DState | null, next: Board3DState): void {
	if (!prev) return;
	const alive = new Set(next.tasks.map((t) => t.id));
	prev.tasks.forEach((task) => {
		if (task.id <= 0 || alive.has(task.id)) return;
		// 只有真正动过的任务才算完成；待处理阶段被取消的不留痕、不补播
		if (task.status !== 2 && task.status !== 3) return;
		const done = { ...task, status: 4, statusText: STATUS_DONE_TEXT };
		rememberDone(done);
		const signature = `${task.id}:done:home`;
		if (playedSignatures.has(signature)) return;
		playedSignatures.add(signature);
		playQueue.push({ task: done, action: 'home' });
	});
	void drainPlayQueue();
}

/** 记一条已完成的真实任务：队列可回看，最多 10 条（过期由轮询剔除） */
function rememberDone(task: Board3DTask): void {
	recentDone.value = [
		{ task, at: Date.now() },
		...recentDone.value.filter((d) => d.task.id !== task.id),
	].slice(0, 10);
}

/** 库位下拉文案：按需求只显示库位编码/名称，不混入巷道、行列层等信息 */
function cellLabel(cell: Board3DCell): string {
	return cell.code;
}

/** 库位所属堆垛机文案：设备名称/编码 + 关联排号，用于看板和弹窗 */
function aisleStackerText(aisleId: number): string {
	const aisle = aisles.value.find((a) => a.id === aisleId);
	if (!aisle) return '—';
	// 未绑定设备的巷道照样展示货架与库位，只是没有堆垛机可服务
	if (!aisle.stackerDeviceId) return '未绑定堆垛机（仅展示库位）';
	const name = aisle.stackerName || aisle.stackerCode || `设备 ${aisle.stackerDeviceId}`;
	const relation = aisle.relatedRowNo ? ` · 关联第${aisle.relatedRowNo}排` : '';
	const side = aisle.isRelatedRow ? '（关联排）' : '';
	return `${name}${relation}${side}`;
}

/** 库位状态文案（后端为契约字符串，这里只做展示映射） */
function statusText(status: string): string {
	const map: Record<string, string> = { AVAILABLE: '空闲', OCCUPIED: '已占用', LOCKED: '锁定', DISABLED: '禁用' };
	return map[status] ?? status;
}

/** 任务里的库位号：任务快照只带库位Id，用当前 cells 反查编码；零点侧写「零点」，查不到退回 #id */
function locationCodeText(locationId: number | null): string {
	if (!locationId) return '零点';
	return cells.value.find((c) => c.id === locationId)?.code ?? `#${locationId}`;
}

/** 任务路线文案（右侧「当前操作 / 任务队列」）：按库位号显示 零点 ↔ 库位，不再显示 X/Y/Z 坐标 */
function taskRouteText(task: Board3DTask): string {
	return `${OPT_TYPE_TEXT[task.optType] ?? '任务'} · ${locationCodeText(task.sourceLocationId)} → ${locationCodeText(task.targetLocationId)}`;
}

/**
 * 任务路线文案（按库位编码，给外部只读链接的作业信息卡用）：
 *   入库 → 目标库位；出库 ← 来源库位；移库 来源 → 目标；零点侧写「零点」。
 * 快照里只有库位 Id，编码从当前 cells 里反查，保证显示成现场能对上的 1-2-3。
 */
function taskRouteCodes(task: Board3DTask): string {
	if (task.optType === 0) return `目标库位 ${locationCodeText(task.targetLocationId)}`;
	if (task.optType === 3) return `${locationCodeText(task.sourceLocationId)} → ${locationCodeText(task.targetLocationId)}`;
	return `来源库位 ${locationCodeText(task.sourceLocationId)}`;
}

/** 点击 3D 库位/托盘：弹出库位详情；登录状态下同时选为作业位 */
function onCellClick(cell: Board3DCell, point: { x: number; y: number }): void {
	cellPopup.value = { cell, x: point.x, y: point.y };
	selectCell(cell);
}

/** 关闭详情卡（不清左侧选中，避免误关后无法继续作业） */
function closePopup(): void {
	cellPopup.value = null;
	scene?.setSelected(null);
}

/** 选中库位：同步 3D 高亮；真实/演示都拉取最新详情（演示只读，不写库） */
function selectCell(cell: Board3DCell): void {
	// 通过下拉/手输库位号切换时，旧弹窗还指向别的库位就关掉，避免坐标/托盘信息串台
	if (cellPopup.value && cellPopup.value.cell.id !== cell.id) cellPopup.value = null;
	selectedCell.value = cell;
	moveTargetId.value = undefined;
	// 点击/下拉选中库位时，把库位编码写入「操作库位号」输入框（执行任务和演示共用）
	operationCellCode.value = cell.code;
	scene?.setSelected(cell.id);
	// 快照里的托盘编码是掩码，不能回填到真实入库/出库输入框；
	// 真实容器编码由 loadDetail 用登录详情回填（外部只读链接不展示/不回填）
	containerCode.value = '';
	void loadDetail();
	void loadMoveTargets();
	if (!demoMode.value && !cell.hasPallet) void pickFreeContainer();
}

/** 手动输入库位编码：回车/失焦后按编码（或 Id）定位并选中对应库位 */
function applyOperationCode(): void {
	const raw = operationCellCode.value.trim();
	if (!raw) return;
	const cell = cells.value.find((c) => c.code === raw) ?? cells.value.find((c) => String(c.id) === raw);
	if (!cell) {
		ElMessage.warning(`未找到库位：${raw}`);
		return;
	}
	if (cell.id !== selectedCell.value?.id) selectCell(cell);
}

/** 拉取选中库位的看板详情；isPublic 外部链接无登录态，直接用快照兜底 */
async function loadDetail(): Promise<void> {
	const cell = selectedCell.value;
	if (!cell) {
		detail.value = null;
		return;
	}
	const seq = ++detailSeq;
	detail.value = null;
	if (isPublic.value) return;
	detailLoading.value = true;
	try {
		const res: any = await wmsRack3DApi.getLocation(cell.id);
		const data = respData(res) as BoardDetail;
		if (seq === detailSeq && data?.id) {
			detail.value = data;
			// 详情里的容器编码是真实值（快照已掩码），回填供出库/移库核对与入库复用
			if (data.container?.code) containerCode.value = data.container.code;
		}
	} catch {
		// 详情失败不阻塞 3D 演示：displayDetail 会用快照兜底
	} finally {
		if (seq === detailSeq) detailLoading.value = false;
	}
}

/** 拉取移库目标（真实模式走后端规则；演示模式由 moveTargetOptions 本地过滤） */
async function loadMoveTargets(): Promise<void> {
	remoteMoveTargets.value = [];
	const cell = selectedCell.value;
	if (!cell || demoMode.value || isPublic.value) return;
	const seq = detailSeq;
	try {
		const res: any = await wmsRack3DApi.getMoveTargets(cell.id);
		const list = respData(res) as any[];
		if (seq !== detailSeq) return;
		remoteMoveTargets.value = (Array.isArray(list) ? list : []).map((item) => ({
			id: Number(item.id),
			label: [item.aisleName, item.code].filter(Boolean).join(' · ') || String(item.code ?? item.id),
		}));
	} catch {
		remoteMoveTargets.value = [];
	}
}

/** 用 3D 快照兜底拼一个详情（外部只读/详情接口返回前，右侧也有内容可看） */
function synthDetail(cell: Board3DCell): BoardDetail {
	const demo = demoDetails.value[cell.id];
	const items = demo?.items ?? [];
	const hasPallet = cell.hasPallet;
	return {
		id: cell.id,
		warehouseId: state.value?.warehouseId ?? 0,
		aisleId: cell.aisleId,
		code: cell.code,
		name: cell.code,
		locationType: cell.locationType,
		rowNo: cell.rowNo,
		colNo: cell.colNo,
		layerNo: cell.layerNo,
		status: cell.status,
		warehouse: { name: warehouseName.value },
		aisle: { code: aisleCodeById.value.get(cell.aisleId) ?? '', name: '' },
		zone: null,
		container: hasPallet
			? {
					id: 0,
					code: demo?.containerCode || '已占用托盘',
					name: '托盘',
					locationCode: cell.code,
					currentUnitQty: null,
					maxUnitQty: null,
			  }
			: null,
		items,
		totalQty: items.reduce((sum, item) => sum + Number(item.qty || 0), 0),
		occupyState: items.length ? 'Occupied' : 'Empty',
		hasPallet,
		palletFromOpc: false,
		opcHasPallet: null,
		clickable: true,
		runningTask: null,
	};
}

/** 取一个空闲托盘编码（真实入库必须用台账里已存在的托盘） */
async function pickFreeContainer(): Promise<void> {
	try {
		const res: any = await wmsContainerApi.getList();
		const list = respData(res) ?? [];
		const idle = (Array.isArray(list) ? list : (list.items ?? [])).find(
			(c: any) => !c.currentLocationId && !c.locationCode
		);
		containerCode.value = idle?.code ?? '';
	} catch {
		containerCode.value = '';
	}
}

/** 选中库位刷新：快照/轮询/演示覆盖变化后，让详情卡与左侧面板指向最新对象 */
function refreshSelection(): void {
	const selectedId = selectedCell.value?.id;
	if (selectedId) {
		selectedCell.value = cells.value.find((c) => c.id === selectedId) ?? null;
		if (!selectedCell.value) {
			operationCellCode.value = '';
			moveTargetId.value = undefined;
			detail.value = null;
			scene?.setSelected(null);
		}
	}
	const popupId = cellPopup.value?.cell.id;
	if (popupId) {
		const fresh = cells.value.find((c) => c.id === popupId);
		if (fresh && cellPopup.value) cellPopup.value = { ...cellPopup.value, cell: fresh };
		else cellPopup.value = null;
	}
	if (moveTargetId.value && !moveTargetOptions.value.some((o) => o.id === moveTargetId.value)) {
		moveTargetId.value = undefined;
	}
}

/** 查找同一深位组合里的另一格：depthNo=1 前位 / depthNo=2 深位 */
function findPairCell(cell: Board3DCell): Board3DCell | undefined {
	if (cell.depthNo !== 1 && cell.depthNo !== 2) return undefined;
	const opposite = cell.depthNo === 2 ? 1 : 2;
	return cells.value.find(
		(c) =>
			c.aisleId === cell.aisleId &&
			c.rowNo === cell.rowNo &&
			c.colNo === cell.colNo &&
			c.layerNo === cell.layerNo &&
			c.depthNo === opposite
	);
}

/**
 * 该库位未终结的任务：与后台库位看板同一口径——
 * 除「回调执行完(4) / 设备失败(5) / 操作失败(6)」外都算进行中，
 * 包括动画已播完但还没点「修改完成」的「设备操作已完成(3)」。
 */
function runningTaskOf(cell: Board3DCell): Board3DTask | undefined {
	return (state.value?.tasks ?? [])
		.filter((t) => ![4, 5, 6].includes(t.status))
		.filter((t) => t.sourceLocationId === cell.id || t.targetLocationId === cell.id)
		.sort((a, b) => b.id - a.id)[0];
}

/**
 * 库位当前托盘/货物状态：优先用库位看板详情（与后台 GetBoard 完全同源），
 * 详情未返回时才退回 3D 快照。避免快照轮询延迟把「空库位」误判成「有托盘」。
 */
function boardStateOf(cell: Board3DCell): { hasPallet: boolean; hasCargo: boolean } {
	const d = selectedCell.value?.id === cell.id ? displayDetail.value : null;
	if (d) {
		// 与看板 isIdlePallet(loc) = hasPallet && totalQty <= 0 完全同口径：
		// 「空托盘」不算有货，允许换托入库；只有数量 > 0 才按「托盘已有货」拦截。
		const itemQty = d.items.reduce((sum, item) => sum + Number(item.qty || 0), 0);
		const totalQty = Number(d.totalQty ?? itemQty);
		return { hasPallet: d.hasPallet, hasCargo: totalQty > 0 };
	}
	return { hasPallet: cell.hasPallet, hasCargo: cell.hasCargo ?? cell.loadLevel > 0 };
}

/** 未完成任务拦截（仅物料类操作：移库/盘点）：与库位看板一致；演示模式只改前端临时数据，不受真实在途任务影响 */
function runningTaskBlock(cell: Board3DCell, action: string): string | null {
	// 演示模式不写数据库，也不应该被数据库里的遗留任务挡住；切回真实模式时再按看板口径拦截
	if (demoMode.value) return null;
	const task = runningTaskOf(cell);
	if (!task) return null;
	return `库位 ${cell.code} 存在未完成任务 ${task.taskNo}（${task.statusText || TASK_STATUS_TEXT[task.status] || '进行中'}），不能${action}；请先在任务队列点「修改完成」收口`;
}

/**
 * 库位运营状态拦截：后端契约只有 AVAILABLE / DISABLED / LOCKED，
 * 只有 DISABLED（禁用）和 LOCKED（盘点/维修锁定）才禁止操作。
 * OCCUPIED 是演示模式写进前端的「有托盘」标记（见 setDemoPatch），
 * 占用与否由托盘体现，不能当成锁定把入库/出库也拦掉。
 */
function cellStatusBlocked(cell: Board3DCell): boolean {
	return cell.status === 'DISABLED' || cell.status === 'LOCKED';
}

/**
 * 入库校验：
 *   · 库位未被禁用/锁定（有托盘不算锁定）；
 *   · 一个库位只放一个托盘：只要已有托盘（空托盘也算）就不能入库，换托请先出库再入库；
 *   · 深位（depthNo=2，远离巷道）入库时，前方 depthNo=1 不能有托盘阻挡。
 * 注意：不因「该库位有未完成任务」而拦截（现场可先腾挪托盘）；
 * 同方向重复任务由后端 EnsureNoSameDeviceTaskAsync 兜底提示。
 */
function validateInbound(cell: Board3DCell): string | null {
	if (cellStatusBlocked(cell)) return `库位 ${cell.code} 已禁用/锁定，不能入库`;
	const { hasPallet } = boardStateOf(cell);
	if (hasPallet) return `库位 ${cell.code} 已有托盘，不能入库（请先出库或移库）`;
	const pair = findPairCell(cell);
	if (cell.depthNo === 2 && pair?.hasPallet) {
		return `深位 ${cell.code} 前方 ${pair.code} 有托盘阻挡，不能入库`;
	}
	return null;
}

/**
 * 出库校验（与库位看板「托盘出入库」同口径）：库位未被禁用/锁定（有托盘不算锁定）；
 * 必须有托盘；深位出库时前方 depthNo=1 不能有托盘阻挡。同样不因未完成任务而拦截。
 */
function validateOutbound(cell: Board3DCell): string | null {
	if (cellStatusBlocked(cell)) return `库位 ${cell.code} 已禁用/锁定，不能出库`;
	const { hasPallet } = boardStateOf(cell);
	if (!hasPallet) return `库位 ${cell.code} 无托盘，无法出库`;
	const pair = findPairCell(cell);
	if (cell.depthNo === 2 && pair?.hasPallet) {
		return `深位 ${cell.code} 前方 ${pair.code} 有托盘阻挡，无法出库`;
	}
	return null;
}

/** 右侧「入库」按钮 */
async function handleInbound(): Promise<void> {
	const cell = selectedCell.value;
	if (!cell) {
		ElMessage.warning('请先点击 3D 场景或在下拉中选择作业库位');
		return;
	}
	if (demoMode.value) {
		await runDemoInOut('In', cell);
		return;
	}
	await runRealInOut('In', cell);
}

/** 右侧「出库」按钮 */
async function handleOutbound(): Promise<void> {
	const cell = selectedCell.value;
	if (!cell) {
		ElMessage.warning('请先点击 3D 场景或在下拉中选择作业库位');
		return;
	}
	if (demoMode.value) {
		await runDemoInOut('Out', cell);
		return;
	}
	await runRealInOut('Out', cell);
}

/**
 * 登录只读查询容器外观 / 装载分档 / 物料明细（真实与演示入库共用）。
 * 查询失败不阻塞任务创建：按空托盘兜底绘制，任务/库存口径仍由后端决定；
 * 演示模式不写库，物料明细直接用于 demoDetails，右侧看板才不会显示「空托盘」。
 */
async function resolveContainerInfo(code: string): Promise<InboundContainerInfo | null> {
	const key = code.trim().toUpperCase();
	if (!key) return null;
	const cached = containerInfoCache.get(key);
	if (cached) return cached;
	try {
		const res: any = await wmsRack3DApi.getContainer(code.trim());
		const data = respData(res) as any;
		if (!data?.code) return null;
		const items: BoardItem[] = Array.isArray(data.items)
			? data.items.map((it: any) => ({
					skuId: Number(it.skuId) || 0,
					skuCode: it.skuCode ?? '',
					skuName: it.skuName ?? '',
					unit: it.unit ?? '',
					batchNo: it.batchNo ?? '',
					containerCode: data.code,
					qty: Number(it.qty) || 0,
			  }))
			: [];
		const info: InboundContainerInfo = {
			code: data.code,
			level: Math.max(0, Math.min(3, Number(data.loadLevel) || 0)),
			style: {
				type: Number(data.containerType) || 1,
				long: data.containerLong,
				wide: data.containerWide,
				height: data.containerHeight,
			} as PalletStyle,
			items,
		};
		containerInfoCache.set(key, info);
		return info;
	} catch {
		return null;
	}
}

/**
 * 真实出入库：调用 3D 页面专用服务（内部委托库位看板 DeviceInOut 建设备任务）→
 * 重新拉快照找到任务 → 播放设备动画 → 设备回报 → 等右侧「修改完成」收口。
 * holdAutoPlay 防止「重新拉快照触发轮询自动播放」与这里的显式执行重复播两遍。
 */
async function runRealInOut(direction: 'In' | 'Out', cell: Board3DCell): Promise<void> {
	const label = direction === 'In' ? '入库' : '出库';
	const err = direction === 'In' ? validateInbound(cell) : validateOutbound(cell);
	if (err) {
		ElMessage.warning(err);
		log(`[真实] ${err}`, 'warn');
		return;
	}
	if (direction === 'In' && !containerCode.value.trim()) {
		ElMessage.warning('真实入库请填写托盘编码（可在左侧选择空闲托盘，或手动输入）');
		return;
	}
	busy.value = true;
	holdAutoPlay = true;
	try {
		// 真实入库先用登录只读接口查容器分档/尺寸，动画才分得清空托盘与托盘+货箱；
		// 快照里的托盘编码是掩码，不能用它匹配。
		inboundInfo.value = null;
		if (direction === 'In') {
			const code = containerCode.value.trim();
			const info = await resolveContainerInfo(code);
			// 查询失败也留一条空托 baseline，避免后续动画读到上一单残留的分档
			inboundInfo.value = info ?? { code, level: 0, style: {}, items: [] };
			if (!info) log('[真实] 未查到托盘信息，动画按空托盘绘制（不影响任务创建）', 'warn');
		}
		const res: any = await wmsRack3DApi.createTask({
			locationId: cell.id,
			optType: direction,
			containerCode: direction === 'In' ? containerCode.value.trim() : undefined,
		});
		log(`[真实] ${label} ${cell.code}：${respMsg(res) ?? '库位看板任务已创建'}`, 'ok');
		await loadState(true);
		const task = findTaskForCell(cell.id, direction === 'In' ? 0 : 1);
		if (!task) throw new Error('未找到刚创建的设备任务');
		if (direction === 'In') inboundTaskId.value = task.id;
		await executeRealTask(task);
	} catch (e: any) {
		ElMessage.error(e?.message ?? `${label}失败`);
		log(`[真实] ${label}失败：${e?.message ?? '未知错误'}`, 'err');
	} finally {
		busy.value = false;
		holdAutoPlay = false;
		void drainPlayQueue();
	}
}

/** 查找库位当前在途任务（优先最新一条） */
function findTaskForCell(cellId: number, optType?: number): Board3DTask | undefined {
	return (state.value?.tasks ?? [])
		.filter((t) => (!optType || t.optType === optType) && (t.sourceLocationId === cellId || t.targetLocationId === cellId))
		.sort((a, b) => b.id - a.id)[0];
}

/** 右侧「移库」按钮：源位已选中，目标位来自移库下拉 */
async function handleMove(): Promise<void> {
	const source = selectedCell.value;
	const target = cells.value.find((c) => c.id === moveTargetId.value);
	if (!source || !target) {
		ElMessage.warning('请先选择移库源库位和目标库位');
		return;
	}
	const srcErr = runningTaskBlock(source, '移库') ?? validateOutbound(source);
	const tgtErr = runningTaskBlock(target, '移库入库') ?? validateInbound(target);
	if (srcErr || tgtErr) {
		const message = srcErr ?? tgtErr!;
		ElMessage.warning(message);
		log(`${logPrefix()} 移库拦截：${message}`, 'warn');
		return;
	}
	if (demoMode.value) {
		await runDemoMove(source, target);
		return;
	}
	await runRealMove(source, target);
}

/** 真实移库：3D 服务委托库位看板 Move 创建待处理移库任务，再走真实的执行/回报流程 */
async function runRealMove(source: Board3DCell, target: Board3DCell): Promise<void> {
	busy.value = true;
	holdAutoPlay = true;
	try {
		const res: any = await wmsRack3DApi.createTask({
			locationId: source.id,
			optType: 'Move',
			targetLocationId: target.id,
		});
		log(`[真实] 移库 ${source.code} → ${target.code}：${respMsg(res) ?? '移库任务已创建'}`, 'ok');
		await loadState(true);
		const task = (state.value?.tasks ?? [])
			.filter((t) => t.optType === 3 && t.sourceLocationId === source.id && t.targetLocationId === target.id)
			.sort((a, b) => b.id - a.id)[0];
		if (!task) throw new Error('未找到刚创建的移库任务');
		await executeRealTask(task);
	} catch (e: any) {
		ElMessage.error(e?.message ?? '移库失败');
		log(`[真实] 移库失败：${e?.message ?? '未知错误'}`, 'err');
	} finally {
		busy.value = false;
		holdAutoPlay = false;
		void drainPlayQueue();
	}
}

/**
 * 执行真实任务：待定/待处理/重新执行 → 下发；播放设备动作；回报设备完成；
 * 随后播放「退回操作台原点」并弹出完成卡。用户点「修改完成」才写库收口。
 */
async function executeRealTask(task: Board3DTask): Promise<void> {
	if (task.status >= 4) {
		ElMessage.warning(`任务 ${task.taskNo} 已完成，无需重复执行`);
		return;
	}
	busy.value = true;
	try {
		const canStart = [0, 1, 7].includes(task.status);
		if (canStart) await wmsTaskApi.start(task.id);
		lastPlayedTask(task);
		await waitSceneIdle();
		if (!scene) return;
		await playSceneTask(task);
		if (canStart || task.status === 2 || task.status === 7) {
			await wmsTaskApi.deviceCallback(task.id, true);
			log(`[真实] 任务 ${task.taskNo} 设备操作已完成`, 'warn');
		}
		// 状态 3：播放退回操作台原点动画；收口统一在任务队列行点「修改完成」
		const doneTask = { ...task, status: 3, statusText: TASK_STATUS_TEXT[3] };
		await scene.returnHome(doneTask);
		await pollState();
		await loadDetail();
	} catch (e: any) {
		ElMessage.error(e?.message ?? '执行任务失败');
		log(`[真实] 执行任务失败：${e?.message ?? '未知错误'}`, 'err');
	} finally {
		busy.value = false;
	}
}

/** 演示入库/出库：只建前端任务、播动画，播完写本地占位；不调用接口 */
async function runDemoInOut(direction: 'In' | 'Out', cell: Board3DCell): Promise<void> {
	const label = direction === 'In' ? '入库' : '出库';
	const err = direction === 'In' ? validateInbound(cell) : validateOutbound(cell);
	if (err) {
		ElMessage.warning(err);
		log(`[模拟] ${label}拦截：${err}`, 'warn');
		return;
	}
	if (scene?.isPlaying) {
		ElMessage.warning('已有设备动画在播放，请稍候');
		return;
	}
	const task = buildLocalTask(cell, direction === 'In' ? 0 : 1);
	const palletCode =
		direction === 'In' ? containerCode.value.trim() || `DEMO-${cell.code}` : cell.palletCode || `DEMO-${cell.code}`;
	if (direction === 'In') inboundTaskId.value = task.id;
	demoTasks.value = [...demoTasks.value, task];
	busy.value = true;
	try {
		// 演示入库也按真实托盘装载绘制：查一次登录只读容器信息（不写库），
		// 带物料托盘动画/落位都画货箱；未填托盘码或查不到（DEMO- 占位）按空托盘兜底。
		const realCode = containerCode.value.trim();
		if (direction === 'In') {
			const info = realCode ? await resolveContainerInfo(realCode) : null;
			const pallet: InboundContainerInfo = info ?? { code: palletCode, level: 0, style: {}, items: [] };
			inboundInfo.value = pallet;
			// 把分档与容器外观写回任务对象（demoTasks 里是同一引用）：
			// 重播 / 自动播放这条演示任务时也按「任务中的托盘」绘制，不再依赖页面临时变量是否还有效
			task.loadLevel = pallet.level;
			task.hasCargo = pallet.level > 0;
			task.containerType = pallet.style?.type;
			task.containerLong = pallet.style?.long;
			task.containerWide = pallet.style?.wide;
			task.containerHeight = pallet.style?.height;
		} else {
			inboundInfo.value = null;
		}
		lastPlayedTask(task);
		log(
			`[模拟] ${label} ${cell.code}：${direction === 'In' ? '缓存位取托盘 → 目标库位' : '库位取托盘 → 缓存位'}`,
			'ok'
		);
		await waitSceneIdle();
		if (!scene) return;
		// 入库按托盘真实装载分档画货箱；出库按源库位快照（有货才带货箱）
		await playSceneTask(task);
		if (direction === 'In') {
			const inbound = inboundInfo.value;
			setDemoPatch(cell.id, {
				hasPallet: true,
				palletCode,
				status: 'OCCUPIED',
				hasTask: false,
				hasCargo: (inbound?.level ?? 0) > 0,
				loadLevel: inbound?.level ?? 0,
			});
			setDemoDetail(cell.id, { containerCode: palletCode, items: inbound?.items ?? [] });
		} else {
			setDemoPatch(cell.id, {
				hasPallet: false,
				palletCode: '',
				status: 'AVAILABLE',
				hasTask: false,
				hasCargo: false,
				loadLevel: 0,
			});
			clearDemoDetail(cell.id);
		}
		// 状态 3（设备操作已完成）：退回操作台原点，任务留在队列里等「修改完成」
		const done = markLocalTaskDone(task);
		if (done) await scene.returnHome(done);
		refreshSelection();
		log(`[模拟] ${label} ${cell.code} 动作完成并退回原点，托盘 ${palletCode}，可点「修改完成」`, 'ok');
	} catch (e: any) {
		demoTasks.value = demoTasks.value.filter((t) => t.id !== task.id);
		ElMessage.error(`${label}动画失败`);
		log(`[模拟] ${label}失败：${e?.message ?? '未知错误'}`, 'err');
	} finally {
		busy.value = false;
	}
}

/** 演示移库：源位取货 → 目标位放货，播完同步本地占位 */
async function runDemoMove(source: Board3DCell, target: Board3DCell): Promise<void> {
	if (scene?.isPlaying) {
		ElMessage.warning('已有设备动画在播放，请稍候');
		return;
	}
	const task = buildLocalTask(source, 3, target);
	const palletCode = source.palletCode || `DEMO-${source.code}`;
	demoTasks.value = [...demoTasks.value, task];
	busy.value = true;
	try {
		lastPlayedTask(task);
		log(`[模拟] 移库 ${source.code} → ${target.code}：源位取托盘 → 目标库位`, 'ok');
		await waitSceneIdle();
		if (!scene) return;
		await playSceneTask(task);
		// 演示移库：把源位的托盘/物料明细整体搬到目标位（只改前端内存）
		const sourceDetail = demoDetails.value[source.id] ?? {
			containerCode: palletCode,
			items: detail.value?.id === source.id ? detail.value.items : [],
		};
		const movedItems = sourceDetail.items.map((item) => ({ ...item, containerCode: sourceDetail.containerCode || palletCode }));
		setDemoPatch(source.id, {
			hasPallet: false,
			palletCode: '',
			status: 'AVAILABLE',
			hasTask: false,
			hasCargo: false,
			loadLevel: 0,
		});
		setDemoPatch(target.id, {
			hasPallet: true,
			palletCode,
			status: 'OCCUPIED',
			hasTask: false,
			hasCargo: movedItems.length > 0,
			loadLevel: demoLoadLevel(movedItems),
		});
		clearDemoDetail(source.id);
		setDemoDetail(target.id, { containerCode: sourceDetail.containerCode || palletCode, items: movedItems });
		// 状态 3（设备操作已完成）：退回操作台原点，任务留在队列里等「修改完成」
		const done = markLocalTaskDone(task);
		if (done) await scene.returnHome(done);
		refreshSelection();
		log(`[模拟] 移库 ${source.code} → ${target.code} 动作完成并退回原点，可点「修改完成」`, 'ok');
	} catch (e: any) {
		demoTasks.value = demoTasks.value.filter((t) => t.id !== task.id);
		ElMessage.error('移库动画失败');
		log(`[模拟] 移库失败：${e?.message ?? '未知错误'}`, 'err');
	} finally {
		busy.value = false;
	}
}

/** 构造前端演示任务：Id 为负数，避免与数据库任务冲突 */
let localTaskSeq = -1;
function buildLocalTask(cell: Board3DCell, optType: number, target?: Board3DCell): Board3DTask {
	localTaskSeq -= 1;
	const id = localTaskSeq;
	const src = optType === 0 ? null : cell;
	const tgt = optType === 0 ? cell : optType === 3 ? target ?? null : null;
	return {
		id,
		taskNo: `DEMO-${String(Math.abs(id)).padStart(4, '0')}`,
		optType,
		status: 2,
		statusText: TASK_STATUS_TEXT[2],
		aisleId: cell.aisleId,
		sourceLocationId: src?.id ?? null,
		targetLocationId: tgt?.id ?? null,
		depthNo: (tgt ?? cell).depthNo,
		isZeroPoint: true,
		sourceRowNo: src?.rowNo ?? 0,
		sourceColNo: src?.colNo ?? 0,
		sourceLayerNo: src?.layerNo ?? 0,
		targetRowNo: tgt?.rowNo ?? 0,
		targetColNo: tgt?.colNo ?? 0,
		targetLayerNo: tgt?.layerNo ?? 0,
		// 演示任务与真实快照任务同构：默认空托盘，查到真实装载后由 runDemoInOut 回写，
		// 这样重播 / 自动播放同一个演示任务也能按「任务中的托盘」画货箱
		loadLevel: 0,
		hasCargo: false,
	};
}

/** 写一条前端临时占位（页面刷新后自然消失） */
function setDemoPatch(id: number, patch: CellPatch): void {
	demoPatches.value = { ...demoPatches.value, [id]: patch };
}

/** 写一条前端临时托盘明细（演示入库/移库/盘点用，刷新后自然消失） */
function setDemoDetail(id: number, detailValue: DemoDetail): void {
	demoDetails.value = { ...demoDetails.value, [id]: detailValue };
}

function clearDemoDetail(id: number): void {
	if (!(id in demoDetails.value)) return;
	const next = { ...demoDetails.value };
	delete next[id];
	demoDetails.value = next;
}

/** 按物料合计数量折算演示装载分档（与后端 0/1/2/3 同一口径） */
function demoLoadLevel(items: BoardItem[]): number {
	const total = items.reduce((sum, item) => sum + Number(item.qty || 0), 0);
	if (total <= 0) return 0;
	if (total < 10) return 1;
	if (total < 50) return 2;
	return 3;
}

/** 演示任务动画完成 → 状态置「设备操作已完成(3)」，返回更新后的任务供调用方播放退回原点 */
function markLocalTaskDone(task: Board3DTask): Board3DTask | null {
	const index = demoTasks.value.findIndex((t) => t.id === task.id);
	if (index < 0) return null;
	const done = { ...task, status: 3, statusText: TASK_STATUS_TEXT[3] };
	demoTasks.value[index] = done;
	return done;
}

/** 记录已播放，避免轮询/重复点击把同一条任务反复排队 */
function lastPlayedTask(task: Board3DTask): void {
	currentTask.value = task;
	// 手动执行会一次播完「执行中(2) → 设备已完成(3) → 回调完成(4)」，
	// 把对应动作签名都标记掉，轮询拉到状态 2/3/4 时不再重复播放。
	playedSignatures.add(`${task.id}:2:run`);
	playedSignatures.add(`${task.id}:3:home`);
	playedSignatures.add(`${task.id}:4:home`);
}

/** 等当前设备动画播完，避免手动「模拟执行」被自动播放挡住 */
async function waitSceneIdle(): Promise<void> {
	let waited = 0;
	while (scene?.isPlaying && waited < 20000) {
		await new Promise((resolve) => setTimeout(resolve, 120));
		waited += 120;
	}
}

/**
 * 播放一次设备动作动画，并在播放期间点亮外部链接的「作业信息」卡。
 * 页面里所有直接调 scene.playTask 的地方统一走这里，
 * 卡片才能可靠做到「有动画才显示、播完就隐藏」。
 */
async function playSceneTask(task: Board3DTask): Promise<void> {
	if (!scene) return;
	animTask.value = task;
	try {
		await scene.playTask(task, taskPalletLevel(task), taskPalletStyle(task));
	} finally {
		animTask.value = null;
	}
}

/**
 * 顶部「模拟执行 / 执行选中任务」：
 *   未选库位时自动挑一个（优先有托盘的）；
 *   演示模式 → 本地入库/出库（已有本地任务则重播）；
 *   真实模式 → 有在途任务则执行，没有则按库位占位创建真实设备任务。
 */
async function simulateSelected(): Promise<void> {
	if (scene?.isPlaying) {
		ElMessage.warning('已有设备动画在播放，请稍候');
		return;
	}
	let cell = selectedCell.value;
	if (!cell) {
		cell = cells.value.find((c) => c.hasPallet) ?? sortedCells.value[0];
		if (!cell) {
			ElMessage.warning('当前仓库没有可演示的库位');
			return;
		}
		selectCell(cell);
	}
	const local = demoTasks.value.find(
		(t) => (t.sourceLocationId === cell!.id || t.targetLocationId === cell!.id) && [0, 2, 3].includes(t.status)
	);
	if (demoMode.value) {
		if (local) {
			await runTask(local);
			return;
		}
		await runDemoInOut(cell.hasPallet ? 'Out' : 'In', cell);
		return;
	}
	const task = findTaskForCell(cell.id);
	if (task) {
		await executeRealTask(task);
		return;
	}
	await runRealInOut(cell.hasPallet ? 'Out' : 'In', cell);
}

/** 任务卡片「模拟执行 / 执行任务」：演示模式全部走本地，真实模式走数据库任务链 */
async function runTask(task: Board3DTask): Promise<void> {
	if (!demoMode.value) {
		await executeRealTask(task);
		return;
	}
	if (task.id < 0) {
		playAnimation(task);
		return;
	}
	// 真实任务在演示模式下只做本地模拟，不写数据库
	if (task.optType === 3) {
		const source = cells.value.find((c) => c.id === task.sourceLocationId);
		const target = cells.value.find((c) => c.id === task.targetLocationId);
		if (!source || !target) {
			ElMessage.warning('移库任务的源位/目标位不存在');
			return;
		}
		await runDemoMove(source, target);
		return;
	}
	const cell = cells.value.find((c) => c.id === (task.optType === 0 ? task.targetLocationId : task.sourceLocationId));
	if (!cell) {
		ElMessage.warning('任务对应库位不存在');
		return;
	}
	await runDemoInOut(task.optType === 0 ? 'In' : 'Out', cell);
}

/** 纯动画演示，不调用任何接口、不改任何数据 */
function playAnimation(task: Board3DTask): void {
	if (!scene) return;
	if (scene.isPlaying) {
		ElMessage.warning('已有设备动画在播放，请稍候');
		return;
	}
	lastPlayedTask(task);
	log(`${logPrefix()} 播放任务 ${task.taskNo} 设备动作动画（不改数据）`, 'info');
	void playSceneTask(task).catch(() => undefined);
}

/**
 * 库位盘点：
 *   演示模式 → 只改页面内的物料数量/装载分档，刷新恢复数据库；
 *   真实模式 → 调 checkQuantity 委托库位看板 Check：同步装载明细与总库存，写盘盈/盘亏库存流水。
 */
async function handleCheck(item: BoardItem): Promise<void> {
	const cell = selectedCell.value;
	if (!cell) {
		ElMessage.warning('请先选择作业库位');
		return;
	}
	// 与库位看板一致：存在未完成任务时禁止盘点，先收口任务再动账
	const busyMsg = runningTaskBlock(cell, '盘点');
	if (busyMsg) {
		ElMessage.warning(busyMsg);
		log(`${logPrefix()} ${busyMsg}`, 'warn');
		return;
	}
	let inputValue = String(item.qty);
	try {
		const result = await ElMessageBox.prompt(
			`库位 ${cell.code} · ${item.skuName || item.skuCode}（账面 ${item.qty} ${item.unit ?? ''}）${demoMode.value ? '【演示模式：仅前端模拟，不写库存流水；切到真实模式盘点才会记录】' : ''}`,
			'库位盘点',
			{
				confirmButtonText: '确认盘点',
				cancelButtonText: '取消',
				inputValue,
				inputPattern: /^\d+(\.\d+)?$/,
				inputErrorMessage: '请输入非负数字',
			}
		);
		inputValue = result.value;
	} catch {
		return; // 用户取消
	}
	const realQty = Number(inputValue);
	if (Number.isNaN(realQty) || realQty < 0) {
		ElMessage.warning('实盘数量不正确');
		return;
	}

	// ---- 演示：只改前端临时明细与占位 ----
	if (demoMode.value) {
		const baseItems =
			demoDetails.value[cell.id]?.items ??
			(detail.value?.id === cell.id ? detail.value.items : displayDetail.value?.items ?? []);
		const items = baseItems.map((row) =>
			row.skuId === item.skuId && (row.batchNo ?? '') === (item.batchNo ?? '')
				? { ...row, qty: realQty, availableQty: realQty - (row.frozenQty ?? 0) }
				: row
		);
		const containerCode = demoDetails.value[cell.id]?.containerCode || displayDetail.value?.container?.code || cell.palletCode;
		const level = demoLoadLevel(items);
		setDemoDetail(cell.id, { containerCode, items });
		setDemoPatch(cell.id, {
			hasPallet: true,
			palletCode: containerCode,
			status: 'OCCUPIED',
			hasTask: false,
			hasCargo: level > 0,
			loadLevel: level,
		});
		refreshSelection();
		renderView(true);
		log(`[模拟] 盘点 ${cell.code} · ${item.skuName || item.skuCode}：账面 ${item.qty} → 实盘 ${realQty}（仅前端）`, 'ok');
		return;
	}

	// ---- 真实：只更新该物料的已有装载行数量 ----
	busy.value = true;
	try {
		const res: any = await wmsRack3DApi.checkQuantity({
			locationId: cell.id,
			skuId: item.skuId,
			qty: realQty,
			batchNo: item.batchNo,
		});
		const message = respMsg(res) ?? '盘点完成';
		ElMessage.success(message);
		log(`[真实] 盘点 ${cell.code}：${message}`, 'ok');
		await loadDetail();
		if (warehouseId.value) stateCache.delete(warehouseId.value);
		await loadState(true);
	} catch (e: any) {
		ElMessage.error(e?.message ?? '盘点失败');
		log(`[真实] 盘点失败：${e?.message ?? '未知错误'}`, 'err');
	} finally {
		busy.value = false;
	}
}

/** 任务卡片「修改完成」按钮是否可用 */
function canFinish(task: Board3DTask): boolean {
	if (task.id < 0) return task.status === 3;
	return [2, 3, 7].includes(task.status);
}

/**
 * 出入库任务完成后的统一收口刷新（真实 / 演示共用）：
 *   ① 等设备动作彻底停稳，避免 renderView 被 isPlaying 跳过、只留一个 pendingRender；
 *   ② 真实模式丢弃仓库快照缓存并重拉整仓快照（拿到最新 hasCargo / loadLevel）；
 *      演示模式不请求后端，保留 demoPatches / demoDetails 内存覆盖；
 *   ③ 两种模式都刷新右侧库位详情、选中态，并整体重建 3D 场景。
 * 这样带物料托盘在动画结束、任务收口之后仍按同一份装载分档画出货箱，不会退回只剩托盘。
 */
async function reloadAfterTaskDone(reloadDb: boolean): Promise<void> {
	await waitSceneIdle();
	if (reloadDb) {
		if (warehouseId.value) stateCache.delete(warehouseId.value);
		await loadState(true);
	}
	await loadDetail();
	refreshSelection();
	// loadState 的 applySnapshot 可能排队自动播放一条任务，重建前再等一次空闲
	await waitSceneIdle();
	renderView(true);
}

/**
 * 修改完成：
 *   演示任务 → 只改前端状态（刷新还原），随后堆垛机退回操作台原点；
 *   真实任务 → 确保设备回报完成后调 finish 写库，随后堆垛机退回操作台原点。
 * 演示模式下即使任务来自数据库任务表（id>0），也一律只改前端、不调写接口，
 * 保证「演示开关打开时不产生任何写库操作」这条边界不被轮询自动播放绕过。
 */
async function finishTask(task: Board3DTask): Promise<void> {
	const localTask = task.id < 0;
	const local = localTask || demoMode.value;
	busy.value = true;
	try {
		if (local) {
			if (localTask) {
				const index = demoTasks.value.findIndex((t) => t.id === task.id);
				if (index >= 0) {
					demoTasks.value[index] = { ...demoTasks.value[index], status: 4, statusText: TASK_STATUS_TEXT[4] };
				}
			}
			log(
				localTask
					? `[模拟] 任务 ${task.taskNo} 已修改完成（仅前端临时数据，刷新后还原）`
					: `[模拟] 任务 ${task.taskNo} 已在页面标记完成（演示模式不写数据库任务状态）`,
				'ok'
			);
		} else {
			// 3D 服务：按当前状态自动补齐 Start/DeviceCallback，最后 Finish 结算托盘与库存
			const res: any = await wmsRack3DApi.completeTask(task.id);
			log(`[真实] ${respMsg(res) ?? `任务 ${task.taskNo} 已修改完成，状态已写入数据库`}`, 'ok');
			// 随后 loadState 会直接覆盖快照，状态 4 不会回到队列，这里显式留一条「已完成」
			rememberDone({ ...task, status: 4, statusText: STATUS_DONE_TEXT });
		}
		currentTask.value = task;
		await scene?.returnHome(task);
		// 真实模式重拉整仓快照；演示模式保留内存覆盖，但同样整体重建 3D 与右侧看板
		await reloadAfterTaskDone(!local);
		void drainPlayQueue();
	} catch (e: any) {
		ElMessage.error(e?.message ?? '修改完成失败');
		log(`${local ? '[模拟]' : '[真实]'} 修改完成失败：${e?.message ?? '未知错误'}`, 'err');
	} finally {
		busy.value = false;
	}
}

/** 任务状态标签颜色 */
function statusTagType(status: number): string {
	if (status === 2 || status === 7) return 'warning';
	if (status === 3 || status === 4) return 'success';
	if (status === 5 || status === 6) return 'danger';
	return 'info';
}

/** 视角切换与自动环绕 */
function switchView(view: ViewMode): void {
	viewMode.value = view;
	scene?.setView(view);
}
function onAutoRotate(on: any): void {
	scene?.setAutoRotate(on === true);
}
/** 库位名称牌开关（大仓库关掉可减少精灵数量，提升低配设备帧率） */
function onLabelsChange(on: any): void {
	scene?.setLabelsVisible(on === true);
}
/**
 * 左右排序切换：第 1 排（绑定堆垛机的那排）默认在右，另一排（关联排）在左，轨道夹在中间；
 * 点「第1排在左」后整体镜像，变成 货架1｜轨道｜货架2。
 * 播放中不允许切，避免模型跳到一半。
 */
function setRowFirstSide(right: boolean): void {
	if (scene?.isPlaying) {
		rowFirstRight.value = scene.isRowFirstRight;
		ElMessage.warning('设备动画播放中，暂时不能切换左右排序');
		return;
	}
	rowFirstRight.value = right;
	scene?.setRowFirstRight(right, viewState.value ?? undefined);
}

/** 配置体检：只读检查排号/坐标/深位/设备绑定，帮助定位「3D 画不出/画歪」的配置原因 */
async function openConfigCheck(): Promise<void> {
	if (!warehouseId.value) {
		ElMessage.warning('请先选择仓库');
		return;
	}
	checkingConfig.value = true;
	try {
		const res: any = await wmsBoard3DApi.checkConfig({ warehouseId: warehouseId.value });
		const data = respData(res) as any;
		configCheck.value = {
			warehouseName: data?.warehouseName ?? warehouseName.value,
			issues: Array.isArray(data?.issues) ? data.issues : [],
		};
		configDialog.value = true;
	} catch (e: any) {
		ElMessage.error(e?.message ?? '配置体检失败（后端未重启时新接口可能尚未生效）');
	} finally {
		checkingConfig.value = false;
	}
}

/** 复制免登录外部链接（带当前仓库，对方无需登录即可查看实时 3D 状态） */
async function copyPublicLink(): Promise<void> {
	const href = router.resolve({ path: '/wms/rack3dDemo', query: { warehouseId: warehouseId.value } }).href;
	const url = `${window.location.origin}${window.location.pathname}${href}`;
	try {
		await navigator.clipboard.writeText(url);
		ElMessage.success('外部只读链接已复制');
	} catch {
		ElMessage.info(url);
	}
}
</script>


<style scoped>
/* ============================================================================
   深色科技风：配色与布局参考「WMS 立体库调度演示」示例页面
   （顶部状态 chips / 悬浮玻璃面板 / 底部视角+进度胶囊 / 发光图例）
   ============================================================================ */
.rack3d {
	--bg: #070b12;
	--panel: rgba(12, 20, 32, 0.86);
	--panel-border: rgba(90, 160, 255, 0.16);
	--text: #dbe7f5;
	--text-dim: #7d90a8;
	--accent: #35e0c8;
	--accent-2: #4d8dff;
	--warn: #ffb648;
	--danger: #ff5a6e;
	--cache: #b06bff;
	--ok: #3ddc84;
	position: relative;
	display: flex;
	flex-direction: column;
	height: calc(100vh - 110px);
	min-height: 620px;
	overflow: hidden;
	border-radius: 10px;
	background: radial-gradient(ellipse at 50% 0%, #16233a 0%, #0a1018 45%, #05080d 100%);
	color: var(--text);
	font-family: 'Barlow', 'Segoe UI', 'Microsoft YaHei', system-ui, sans-serif;
	-webkit-font-smoothing: antialiased;
}
.rack3d--public {
	height: 100vh;
	border-radius: 0;
}

/* ---- 顶栏 ---- */
.rack3d__bar {
	position: relative;
	z-index: 8;
	height: 58px;
	flex: 0 0 58px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 0 18px;
	background: linear-gradient(180deg, rgba(8, 14, 24, 0.94), rgba(8, 14, 24, 0.35));
	border-bottom: 1px solid rgba(90, 160, 255, 0.12);
	backdrop-filter: blur(8px);
	flex-wrap: wrap;
}
.rack3d__brand {
	display: flex;
	align-items: center;
	gap: 12px;
	min-width: 0;
}
.rack3d__logo {
	width: 38px;
	height: 38px;
	flex: 0 0 38px;
	display: grid;
	place-items: center;
	border-radius: 9px;
	font-weight: 800;
	font-size: 13px;
	letter-spacing: 0.5px;
	color: #04121a;
	background: linear-gradient(140deg, var(--accent), #2bb5ff);
	box-shadow: 0 0 22px rgba(53, 224, 200, 0.45);
}
.rack3d__brand-text {
	display: flex;
	flex-direction: column;
	line-height: 1.25;
	min-width: 0;
}
.rack3d__brand-text strong {
	font-size: 15px;
	letter-spacing: 0.4px;
}
.rack3d__brand-text small {
	font-size: 11px;
	color: var(--text-dim);
	letter-spacing: 0.6px;
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.rack3d__stats {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.rack3d__chip {
	display: flex;
	align-items: center;
	gap: 7px;
	height: 28px;
	padding: 0 11px;
	border-radius: 20px;
	font-size: 11.5px;
	color: var(--text-dim);
	background: rgba(70, 120, 200, 0.1);
	border: 1px solid rgba(90, 160, 255, 0.14);
	white-space: nowrap;
}
.rack3d__chip[data-state='online'] .rack3d__dot {
	background: var(--ok);
}
.rack3d__chip[data-state='mock'] .rack3d__dot {
	background: var(--warn);
}
.rack3d__dot {
	width: 7px;
	height: 7px;
	border-radius: 50%;
	background: var(--warn);
	box-shadow: 0 0 8px currentColor;
}
.rack3d__num {
	background: none;
	box-shadow: none;
	width: auto;
	height: auto;
	color: var(--accent);
	font-weight: 700;
	font-size: 13px;
	font-style: normal;
}
.rack3d__num--ok {
	color: var(--ok);
}
.rack3d__num--warn {
	color: var(--warn);
}
.rack3d__clock {
	font-size: 12px;
	color: var(--text-dim);
	font-variant-numeric: tabular-nums;
	margin-left: 4px;
}

/* ---- 主体与画布 ---- */
.rack3d__main {
	position: relative;
	flex: 1;
	min-height: 0;
}
.rack3d__canvas {
	position: absolute;
	inset: 0;
}
.rack3d__canvas :deep(.el-loading-mask) {
	background: rgba(10, 16, 28, 0.72);
}
.rack3d__placeholder {
	position: absolute;
	inset: 0;
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 24px;
	text-align: center;
	color: var(--text-dim);
	font-size: 14px;
}

/* ---- 悬浮玻璃面板 ---- */
.rack3d__side {
	position: absolute;
	top: 12px;
	bottom: 12px;
	width: 268px;
	padding: 14px;
	overflow-y: auto;
	border-radius: 10px;
	background: var(--panel);
	border: 1px solid var(--panel-border);
	box-shadow: 0 18px 40px rgba(0, 0, 0, 0.55);
	backdrop-filter: blur(10px);
	z-index: 5;
}
.rack3d__side::-webkit-scrollbar,
.rack3d__logs::-webkit-scrollbar {
	width: 5px;
}
.rack3d__side::-webkit-scrollbar-thumb,
.rack3d__logs::-webkit-scrollbar-thumb {
	background: rgba(90, 160, 255, 0.28);
	border-radius: 4px;
}
.rack3d__side--left {
	left: 16px;
}
.rack3d__side--right {
	right: 16px;
	width: 300px;
	display: flex;
	flex-direction: column;
}
.rack3d__block {
	margin-bottom: 16px;
	padding-bottom: 12px;
	border-bottom: 1px dashed rgba(90, 160, 255, 0.14);
}
.rack3d__block:last-child {
	margin-bottom: 0;
	border-bottom: 0;
	padding-bottom: 0;
}
.rack3d__block-title {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px;
	margin-bottom: 10px;
	font-size: 11px;
	font-weight: 600;
	letter-spacing: 1.6px;
	text-transform: uppercase;
	color: var(--text-dim);
}
.rack3d__load {
	width: 100%;
	margin-top: 8px;
}
.rack3d__hint {
	font-size: 11.5px;
	line-height: 1.7;
	color: #62778f;
}
.rack3d__hint--mini {
	margin-top: 6px;
	font-size: 10.5px;
}
/* 未完成任务提示：与库位看板一致的高亮警示条，避免「有托盘/无托盘」误导 */
.rack3d__warn {
	margin-top: 8px;
	padding: 7px 9px;
	border: 1px solid rgba(230, 162, 60, 0.45);
	border-radius: 6px;
	background: rgba(230, 162, 60, 0.12);
	font-size: 11.5px;
	line-height: 1.6;
	color: #e6a23c;
}
.rack3d__cell-select,
.rack3d__input {
	width: 100%;
}
.rack3d__cell-tag {
	display: inline-block;
	margin: 10px 0 6px;
	padding: 2px 10px;
	border-radius: 4px;
	font-size: 13px;
	font-weight: 700;
	letter-spacing: 1px;
	color: #04121a;
	background: linear-gradient(140deg, var(--accent), #2bb5ff);
}
.rack3d__cell-meta {
	font-size: 11px;
	line-height: 1.7;
	color: var(--text-dim);
	font-variant-numeric: tabular-nums;
}
.rack3d__act {
	width: 100%;
	margin: 10px 0 0;
}
.rack3d__act + .rack3d__act {
	margin-top: 8px;
}

/* ---- 图例 ---- */
.rack3d__legend {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 7px;
	font-size: 11.5px;
	color: var(--text-dim);
}
.rack3d__legend:last-child {
	margin-bottom: 0;
}
.dot {
	width: 16px;
	height: 8px;
	border-radius: 2px;
	display: inline-block;
}
.dot--empty {
	background: #1d2b3c;
	border: 1px solid #2f4a68;
}
.dot--pallet {
	background: #2f7d4a;
	box-shadow: 0 0 8px rgba(47, 125, 74, 0.8);
}
.dot--task {
	background: var(--warn);
	box-shadow: 0 0 8px rgba(255, 182, 72, 0.9);
}
.dot--deep {
	background: #6b3fb0;
	box-shadow: 0 0 8px rgba(176, 107, 255, 0.75);
}
.dot--zero {
	background: #f2c14e;
	box-shadow: 0 0 8px rgba(242, 193, 78, 0.8);
}
.dot--cache {
	background: #2fd6ff;
	box-shadow: 0 0 8px rgba(47, 214, 255, 0.85);
}

/* ---- 任务队列 ---- */
.rack3d__queue-title {
	margin-bottom: 8px;
}
.rack3d__task {
	padding: 9px 10px;
	margin-bottom: 8px;
	border-radius: 7px;
	border: 1px solid rgba(255, 255, 255, 0.06);
	border-left: 3px solid var(--accent-2);
	background: rgba(255, 255, 255, 0.035);
	cursor: pointer;
	transition: border-color 0.18s ease, background 0.18s ease;
	animation: rack3d-slide-in 0.28s ease;
}
.rack3d__task:hover {
	background: rgba(90, 160, 255, 0.08);
}
.rack3d__task--active {
	border-color: rgba(255, 182, 72, 0.4);
	border-left-color: var(--warn);
	background: rgba(255, 182, 72, 0.1);
}
.rack3d__task-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px;
}
.rack3d__task-no {
	font-size: 11.5px;
	font-weight: 700;
	letter-spacing: 0.3px;
	color: #bcd3ee;
}
.rack3d__task-desc {
	margin: 5px 0;
	font-size: 10.5px;
	line-height: 1.5;
	color: var(--text-dim);
	font-variant-numeric: tabular-nums;
}
.rack3d__task-actions {
	display: flex;
	flex-wrap: wrap;
	gap: 0;
}
.rack3d__task-done {
	margin-top: 2px;
	font-size: 10.5px;
	line-height: 1.6;
	color: var(--text-dim);
}
@keyframes rack3d-slide-in {
	from {
		opacity: 0;
		transform: translateX(8px);
	}
	to {
		opacity: 1;
		transform: none;
	}
}

/* ---- 执行日志 ---- */
.rack3d__log-title {
	margin-top: 6px;
}
.rack3d__logs {
	flex: 1 1 auto;
	min-height: 90px;
	max-height: 220px;
	overflow-y: auto;
	padding: 9px;
	border-radius: 7px;
	background: rgba(0, 0, 0, 0.35);
	border: 1px solid rgba(255, 255, 255, 0.05);
	font-family: 'JetBrains Mono', Consolas, monospace;
	font-size: 10.5px;
	line-height: 1.7;
	color: #93a6bd;
}
.rack3d__log--ok {
	color: var(--ok);
}
.rack3d__log--warn {
	color: var(--warn);
}
.rack3d__log--err {
	color: var(--danger);
}

/* ---- 底部：视角 / 开关 / 执行进度 ----
   绝对定位元素只有 left:50% 时，可用宽度只剩容器的一半，flex 会挤压子项，
   导致开关被压成 0 宽而「消失」。这里用 width:max-content 撑开内容，
   再用 max-width + flex-wrap 兜住窄窗口，子项禁止收缩。 */
.rack3d__views {
	position: absolute;
	left: 50%;
	bottom: 16px;
	transform: translateX(-50%);
	z-index: 6;
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	justify-content: center;
	gap: 8px 10px;
	box-sizing: border-box;
	width: max-content;
	max-width: calc(100% - 24px);
	padding: 8px 14px;
	border-radius: 20px;
	background: var(--panel);
	border: 1px solid var(--panel-border);
	box-shadow: 0 18px 40px rgba(0, 0, 0, 0.55);
	backdrop-filter: blur(10px);
	white-space: nowrap;
}
/* 所有直接子项保持自身宽度：开关、标签、进度条不会被 flex 压缩到看不见 */
.rack3d__views > * {
	flex: 0 0 auto;
}
.rack3d__view-group {
	display: flex;
	gap: 3px;
	padding: 3px;
	border-radius: 18px;
	background: rgba(0, 0, 0, 0.42);
	border: 1px solid rgba(90, 160, 255, 0.14);
}
/* 视角按钮：未选中=透明底+灰字，选中=蓝色渐变底+白字加粗，选中状态一眼可辨 */
.rack3d__view-btn {
	padding: 5px 14px;
	border: 1px solid transparent;
	border-radius: 14px;
	background: transparent;
	color: var(--text-dim);
	font-size: 12px;
	font-weight: 500;
	line-height: 1.2;
	cursor: pointer;
	transition: color 0.18s ease, background 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}
.rack3d__view-btn:hover {
	color: var(--text);
	background: rgba(77, 141, 255, 0.16);
}
.rack3d__view-btn.is-active {
	color: #ffffff;
	font-weight: 600;
	background: linear-gradient(135deg, #2f6fb3, #4d8dff);
	border-color: rgba(130, 200, 255, 0.72);
	box-shadow: 0 0 12px rgba(77, 141, 255, 0.55), inset 0 1px 0 rgba(255, 255, 255, 0.18);
}
.rack3d__view-btn.is-active:hover {
	color: #ffffff;
	background: linear-gradient(135deg, #3a7fc8, #5c9bff);
}
.rack3d__views-divider {
	width: 1px;
	height: 14px;
	background: rgba(90, 160, 255, 0.2);
}
.rack3d__views-label {
	font-size: 11px;
	color: #9fb4cc;
}
.rack3d__progress-wrap {
	display: flex;
	align-items: center;
	gap: 9px;
}
.rack3d__progress-label {
	min-width: 96px;
	font-size: 10.5px;
	color: var(--text-dim);
	text-align: right;
}
.rack3d__progress {
	width: 130px;
	height: 4px;
	border-radius: 3px;
	overflow: hidden;
	background: rgba(255, 255, 255, 0.08);
}
.rack3d__progress i {
	display: block;
	height: 100%;
	width: 0;
	border-radius: 3px;
	background: linear-gradient(90deg, var(--accent), #3aa0ff);
	transition: width 0.18s linear;
}

/* ---- 演示开关 ---- */
.rack3d__demo {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 2px 9px;
	border-radius: 999px;
	font-size: 11px;
	color: #a9c1e0;
	background: rgba(90, 160, 255, 0.1);
	border: 1px solid rgba(90, 160, 255, 0.22);
}
.rack3d__divider {
	height: 1px;
	margin: 10px 0 2px;
	background: linear-gradient(90deg, rgba(90, 160, 255, 0.32), transparent);
}

/* ---- 右侧当前操作 ---- */
.rack3d__op {
	margin-bottom: 14px;
	padding-bottom: 12px;
	border-bottom: 1px dashed rgba(90, 160, 255, 0.16);
}
.rack3d__op-card {
	padding: 9px 10px;
	border-radius: 7px;
	border: 1px solid rgba(90, 160, 255, 0.24);
	border-left: 3px solid var(--warn);
	background: linear-gradient(140deg, rgba(255, 182, 72, 0.09), rgba(90, 160, 255, 0.04));
}
.rack3d__op-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	margin-bottom: 5px;
}
.rack3d__op-type {
	font-size: 14px;
	font-weight: 700;
	letter-spacing: 1px;
	color: var(--warn);
}
.rack3d__op-row {
	font-size: 11.5px;
	line-height: 1.75;
	color: #a9c1e0;
	font-variant-numeric: tabular-nums;
}
.rack3d__op-step {
	margin: 7px 0 5px;
	font-size: 11px;
	color: #7ed0ff;
}
.rack3d__op-card .rack3d__progress {
	height: 4px;
}

/* ---- 外部只读链接：设备动画期间的作业信息卡（无动画时整卡隐藏） ---- */
.rack3d__now {
	position: absolute;
	right: 16px;
	top: 16px;
	z-index: 8;
	min-width: 196px;
	max-width: 268px;
	padding: 10px 13px;
	border-radius: 9px;
	background: rgba(8, 16, 28, 0.94);
	border: 1px solid rgba(57, 217, 138, 0.45);
	box-shadow: 0 10px 30px rgba(0, 0, 0, 0.55);
	pointer-events: none;
}
.rack3d__now-head {
	display: flex;
	align-items: center;
	gap: 7px;
	font-size: 12.5px;
	font-weight: 700;
	letter-spacing: 0.5px;
	color: #39d98a;
}
.rack3d__now-head em {
	margin-left: auto;
	font-style: normal;
	font-size: 10.5px;
	font-weight: 400;
	color: #7d90a8;
}
.rack3d__now-dot {
	width: 7px;
	height: 7px;
	border-radius: 50%;
	background: #39d98a;
	box-shadow: 0 0 8px rgba(57, 217, 138, 0.9);
	animation: rack3d-pulse 1.1s ease-in-out infinite;
}
.rack3d__now-route {
	margin-top: 6px;
	font-size: 12px;
	line-height: 1.5;
	color: #dbe7f5;
	font-variant-numeric: tabular-nums;
}
.rack3d__now-row {
	margin-top: 3px;
	font-size: 10.5px;
	color: #62778f;
	font-variant-numeric: tabular-nums;
}
@keyframes rack3d-pulse {
	0%,
	100% {
		opacity: 1;
	}
	50% {
		opacity: 0.35;
	}
}

/* ---- 点击库位详情卡 ---- */
.rack3d__pop {
	position: absolute;
	z-index: 7;
	width: 236px;
	max-height: calc(100% - 24px);
	overflow-y: auto;
	padding: 10px 12px 12px;
	border-radius: 8px;
	background: rgba(8, 16, 28, 0.95);
	border: 1px solid rgba(90, 160, 255, 0.35);
	box-shadow: 0 8px 24px rgba(0, 0, 0, 0.6);
	pointer-events: auto;
}
.rack3d__pop-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	margin-bottom: 6px;
}
.rack3d__pop-code {
	font-size: 14px;
	font-weight: 700;
	letter-spacing: 1px;
	color: var(--accent);
}
.rack3d__pop-close {
	background: transparent;
	border: 0;
	color: #7e9ac0;
	font-size: 18px;
	line-height: 1;
	cursor: pointer;
}
.rack3d__pop-close:hover {
	color: #fff;
}
.rack3d__pop-row {
	font-size: 11.5px;
	line-height: 1.8;
	color: #a9c1e0;
	font-variant-numeric: tabular-nums;
}
.rack3d__pop-row--muted {
	color: #62778f;
	font-size: 10.5px;
}
/* 弹窗里的物料简略清单：名称在左、数量在右，过长自动省略 */
.rack3d__pop-items {
	margin: 3px 0 2px;
	padding: 5px 7px;
	border-radius: 6px;
	background: rgba(90, 160, 255, 0.08);
	border: 1px solid rgba(90, 160, 255, 0.18);
}
.rack3d__pop-item {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 8px;
	font-size: 11.5px;
	line-height: 1.75;
	color: #d7e6ff;
}
.rack3d__pop-item-name {
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.rack3d__pop-item-qty {
	flex: 0 0 auto;
	color: #7dffd4;
	font-variant-numeric: tabular-nums;
}
.rack3d__pop-total {
	margin-top: 3px;
	padding-top: 3px;
	border-top: 1px dashed rgba(90, 160, 255, 0.2);
	font-size: 10.5px;
	color: #7e9ac0;
	text-align: right;
}

/* ---- 右侧库位看板（库位信息 / 托盘内容 / 操作） ---- */
.rack3d__board {
	flex: 0 0 auto;
	margin-bottom: 12px;
	padding-bottom: 10px;
	border-bottom: 1px dashed rgba(90, 160, 255, 0.16);
}
.rack3d__mode-tag {
	padding: 1px 8px;
	border-radius: 999px;
	font-size: 10px;
	font-weight: 600;
	letter-spacing: 0.6px;
	text-transform: none;
}
.rack3d__mode-tag.is-demo {
	color: #ffd591;
	background: rgba(255, 182, 72, 0.16);
	border: 1px solid rgba(255, 182, 72, 0.45);
}
.rack3d__mode-tag.is-real {
	color: #7dffd4;
	background: rgba(53, 224, 200, 0.14);
	border: 1px solid rgba(53, 224, 200, 0.42);
}
.rack3d__loc {
	padding: 9px 10px;
	margin-bottom: 10px;
	border-radius: 7px;
	background: linear-gradient(140deg, rgba(77, 141, 255, 0.1), rgba(53, 224, 200, 0.03));
	border: 1px solid rgba(90, 160, 255, 0.18);
}
.rack3d__loc-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.rack3d__loc-code {
	font-size: 15px;
	font-weight: 700;
	letter-spacing: 1.2px;
	color: var(--accent);
}
.rack3d__loc-sub {
	margin: 3px 0 7px;
	font-size: 10.5px;
	line-height: 1.5;
	color: var(--text-dim);
}
.rack3d__kv {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	font-size: 11.5px;
	line-height: 1.85;
	color: var(--text-dim);
}
.rack3d__kv b {
	font-weight: 600;
	color: #cfe0f2;
	text-align: right;
	font-variant-numeric: tabular-nums;
	word-break: break-all;
}
.rack3d__kv b.is-ok {
	color: var(--ok);
}
.rack3d__kv b.is-bad {
	color: var(--danger);
}
.rack3d__pallet {
	padding: 8px 10px;
	margin-bottom: 10px;
	border-radius: 7px;
	background: rgba(255, 255, 255, 0.03);
	border: 1px solid rgba(255, 255, 255, 0.06);
}
.rack3d__loadbar {
	height: 4px;
	margin: 6px 0 2px;
	border-radius: 3px;
	overflow: hidden;
	background: rgba(255, 255, 255, 0.08);
}
.rack3d__loadbar i {
	display: block;
	height: 100%;
	border-radius: 3px;
	background: linear-gradient(90deg, var(--accent), #3aa0ff);
	transition: width 0.25s ease;
}
.rack3d__items {
	display: flex;
	flex-direction: column;
	gap: 6px;
	margin-top: 8px;
}
.rack3d__item {
	padding: 6px 8px;
	border-radius: 6px;
	background: rgba(53, 224, 200, 0.06);
	border-left: 2px solid rgba(53, 224, 200, 0.6);
}
.rack3d__item-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.rack3d__item-name {
	font-size: 11.5px;
	font-weight: 600;
	color: #cfe0f2;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.rack3d__item-qty {
	flex: 0 0 auto;
	font-size: 11.5px;
	font-weight: 700;
	color: var(--accent);
	font-variant-numeric: tabular-nums;
}
.rack3d__item-sub {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-top: 2px;
	font-size: 10px;
	color: var(--text-dim);
}
.rack3d__item-sub span {
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.rack3d__ops {
	display: grid;
	/* 3 个按钮（入库/出库/移库）一行排开 */
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 6px;
	margin-bottom: 8px;
}
.rack3d__ops :deep(.el-button) {
	width: 100%;
	margin: 0;
	padding: 6px 0;
}
.rack3d__board .rack3d__input,
.rack3d__board .rack3d__cell-select {
	margin-bottom: 8px;
}
.rack3d__task-pallet {
	color: #8fa6c0;
}

/* 空托盘图例：与「托盘+物料」区分的琥珀色（3D 场景同口径） */
.dot--pallet-empty {
	background: #b08a4a;
	box-shadow: 0 0 8px rgba(176, 138, 74, 0.75);
}

/* ---- 配置体检 ---- */
.rack3d__check {
	max-height: 56vh;
	overflow-y: auto;
}
.rack3d__check-head {
	margin-bottom: 10px;
	font-size: 12px;
	color: var(--text-dim);
}
.rack3d__check-item {
	padding: 9px 11px;
	margin-bottom: 8px;
	border-radius: 8px;
	border-left: 3px solid var(--accent);
	background: rgba(70, 120, 200, 0.1);
}
.rack3d__check-item.is-error {
	border-left-color: #ff6b6b;
	background: rgba(255, 107, 107, 0.1);
}
.rack3d__check-item.is-warn {
	border-left-color: var(--warn);
	background: rgba(255, 182, 72, 0.1);
}
.rack3d__check-item.is-ok {
	border-left-color: #39d98a;
	background: rgba(57, 217, 138, 0.1);
}
.rack3d__check-title {
	margin-bottom: 4px;
	font-size: 13px;
	font-weight: 700;
	color: var(--text);
}
.rack3d__check-detail {
	font-size: 11.5px;
	line-height: 1.6;
	color: var(--text-dim);
}

/* 小屏适配：面板收窄，底部胶囊隐藏进度条 */
@media (max-width: 1280px) {
	.rack3d__side {
		width: 228px;
	}
	.rack3d__side--right {
		width: 246px;
	}
	.rack3d__clock {
		display: none;
	}
	.rack3d__progress-wrap {
		display: none;
	}
}
@media (max-width: 1080px) {
	.rack3d__brand-text small {
		display: none;
	}
	.rack3d__chip {
		padding: 0 8px;
	}
}
</style>
