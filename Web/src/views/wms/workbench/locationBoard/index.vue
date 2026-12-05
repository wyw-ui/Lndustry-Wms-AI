<template>
	<div class="wms-container board-page">
		<!-- ==================== 筛选区 + 统计 + 图例 ==================== -->
		<el-card shadow="hover" class="card-tight">
			<div class="board-toolbar">
				<el-form :inline="true" class="board-form" :model="queryParams">
					<el-form-item label="仓库">
						<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" placeholder="全部仓库" width="180px" @change="onWarehouseChange" />
					</el-form-item>
					<!-- 巷道级联：随所选仓库过滤其下巷道，选中巷道再联动筛选库位 -->
					<el-form-item label="巷道">
						<WmsRefSelect v-model="queryParams.aisleId" :api="wmsAisleApi" :params="{ warehouseId: queryParams.warehouseId }" placeholder="全部巷道" width="160px" @change="handleQuery" />
					</el-form-item>
					<el-form-item label="库区">
						<WmsRefSelect v-model="queryParams.zoneId" :api="wmsZoneApi" :params="{ warehouseId: queryParams.warehouseId }" placeholder="全部库区" width="160px" @change="handleQuery" />
					</el-form-item>
					<el-form-item label="关键字">
						<el-input
							v-model="queryParams.keyword"
							placeholder="库位编码/名称 或 物料编码/名称"
							clearable
							style="width: 250px"
							@keyup.enter="handleQuery"
							@clear="handleQuery"
						/>
					</el-form-item>
					<el-form-item>
						<el-button-group>
							<el-button type="primary" icon="ele-Search" :loading="loading" @click="handleQuery" v-auth="'wmsLocationBoard:page'">查询</el-button>
							<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
						</el-button-group>
					</el-form-item>
				</el-form>
			</div>

			<!-- 统计与图例：统计口径与卡片状态色一一对应 -->
			<div class="board-meta">
				<div class="stats">
					<span class="stat"><b>{{ stats.total }}</b>库位</span>
					<span class="stat st-used"><b>{{ stats.used }}</b>占用</span>
					<span class="stat st-empty"><b>{{ stats.empty }}</b>空闲</span>
					<span class="stat st-pallet"><b>{{ stats.pallet }}</b>有托盘</span>
					<span class="stat st-task"><b>{{ stats.task }}</b>任务中</span>
				</div>
				<div class="legend">
					<span class="lg-item"><i class="dot is-empty" />空位</span>
					<span class="lg-item"><i class="dot is-idle-pallet" />空托</span>
					<span class="lg-item"><i class="dot is-used" />占用</span>
					<span class="lg-item"><i class="dot is-full" />满载</span>
					<span class="lg-item"><i class="dot is-task" />任务中</span>
					<span class="lg-item"><i class="dot is-off" />不可用</span>
					<span class="lg-item"><el-icon><ele-Box /></el-icon>有托盘</span>
				</div>
			</div>
		</el-card>

		<!-- ==================== 库位网格（货架面：层 × 列，按巷道分区） ==================== -->
		<el-card shadow="hover" class="board-card" v-loading="loading">
			<section v-for="sec in rackSections" :key="sec.key" class="rack-section">
				<div class="rack-wrap">
					<!-- 货架面：列头 + 层行，磁贴严格对齐 -->
					<div class="rack-grid">
						<div class="col-head">
							<span class="corner">层\列</span>
							<span v-for="col in sec.cols" :key="col" class="col-no" :style="{ flexBasis: `${sec.cellWidth}px` }">{{ pad2(col) }}</span>
						</div>

						<!-- 行 = 层（顶层在上，符合货架直观） -->
						<div v-for="row in sec.rows" :key="row.layerNo" class="rack-row">
							<span class="row-no">{{ pad2(row.layerNo) }}</span>
							<div v-for="cell in row.cells" :key="cell.colNo" class="rack-cell" :style="{ width: `${sec.cellWidth}px` }">
								<div
									v-for="loc in cell.locations"
									:key="loc.id"
									class="loc-tile"
									:class="[cellClass(loc), { 'is-active': loc.id === activeId, 'has-task': !!loc.runningTask }]"
									:title="cellTitle(loc)"
									@click="openLocation(loc)"
								>
									<!-- 头：状态点 + 库位编码（行业惯例：编码是库位第一身份） -->
									<div class="tile-head">
										<i class="tile-dot" />
										<span class="tile-code">{{ loc.code }}</span>
										<!-- OPC 与台账不一致：只做现场核对提示，不改变业务判定 -->
										<i v-if="opcDiff(loc)" class="tile-warn" title="OPC 检测与台账不一致">!</i>
									</div>

									<!-- 中：有托盘才出托盘图标；装载数量大号显示 -->
									<div class="tile-main">
										<svg v-if="loc.hasPallet" class="tile-pallet" viewBox="0 0 24 20" aria-hidden="true">
											<path d="M4 3h16v9H4z" fill="currentColor" opacity="0.5" />
											<path d="M2 14h20v2H2zM5 16h2v3H5zM11 16h2v3h-2zM17 16h2v3h-2z" fill="currentColor" />
										</svg>
										<div v-if="loc.totalQty > 0" class="tile-qty">
											<b>{{ fmtQty(loc.totalQty) }}</b>
											<i v-if="containerMax(loc) > 0" class="tile-cap">/{{ fmtQty(containerMax(loc)) }}</i>
										</div>
										<span v-else class="tile-empty">{{ loc.hasPallet ? '空托' : '空位' }}</span>
									</div>

									<!-- 底：物料种数 + 托盘码（散货/空位明确标注） -->
									<div class="tile-foot">
										<span>{{ loc.items.length ? loc.items.length + ' 种' : '' }}</span>
										<span class="tile-pallet-code">{{ loc.container?.code || (loc.totalQty > 0 ? '散货' : '') }}</span>
									</div>

									<!-- 装载进度：底部细线（满载转红，见状态色） -->
									<i v-if="loadPercent(loc) > 0" class="tile-load" :style="{ width: `${loadPercent(loc)}%` }" />

									<!-- 设备任务状态：有任务才出现，完成后接口不再返回 -->
									<span v-if="loc.runningTask" class="tile-task" :class="taskClass(loc.runningTask)">
										{{ dirLabel(loc.runningTask.direction) }} · {{ loc.runningTask.statusText || '待处理' }}
									</span>
								</div>
								<!-- 该层该列没有库位：虚位占位，保持行列对齐 -->
								<div v-if="!cell.locations.length" class="loc-tile is-void" />
							</div>
						</div>
					</div>

					<!-- 竖向巷道带：上入口 / 下出口，中间竖排巷道名（对齐参考图巷道标识） -->
					<div class="aisle-lane" :title="`${sec.aisleName} · 第${sec.rowNo ?? '-'}排`">
						<span class="lane-cap">入口</span>
						<span class="lane-name">{{ sec.aisleCode }}</span>
						<span class="lane-meta">{{ sec.rows.length }}层×{{ sec.cols.length }}列</span>
						<span class="lane-cap is-out">出口</span>
					</div>
				</div>
			</section>

			<el-empty v-if="!loading && rows.length === 0" description="当前仓库暂无库位数据，请先在「库位管理」配置库位" />
		</el-card>

		<!-- ==================== 库位详情抽屉 ==================== -->
		<el-drawer v-model="drawerVisible" :title="`${current.code} ${current.name || ''}`" size="min(720px, 94vw)" class="wms-board-drawer">
			<!-- 库位基础信息 -->
			<el-descriptions title="库位信息" :column="3" border size="small">
				<el-descriptions-item label="所属仓库">{{ current.warehouse?.name || '—' }}</el-descriptions-item>
				<el-descriptions-item label="巷道">{{ current.aisle?.name || '—' }}</el-descriptions-item>
				<el-descriptions-item label="库区">{{ current.zone?.name || '—' }}</el-descriptions-item>
				<el-descriptions-item label="类型">{{ locationTypeText(current.locationType) }}</el-descriptions-item>
				<el-descriptions-item label="状态">{{ locationStatusText(current.status) }}</el-descriptions-item>
				<el-descriptions-item label="行列层">{{ current.rowNo ?? '-' }} / {{ current.colNo ?? '-' }} / {{ current.layerNo ?? '-' }}</el-descriptions-item>
			</el-descriptions>

			<!-- 托盘信息：OPC 实时优先，离线回退台账 -->
			<el-descriptions title="托盘信息" :column="3" border size="small" class="mt-3">
				<el-descriptions-item label="托盘状态">
					<el-tag :type="current.hasPallet ? 'success' : 'info'" size="small">{{ current.hasPallet ? '有托盘' : '无托盘' }}</el-tag>
					<span class="form-tip ml-2">按容器台账</span>
				</el-descriptions-item>
				<el-descriptions-item label="托盘编码">{{ current.container?.code || '—' }}</el-descriptions-item>
				<el-descriptions-item label="上一库位">{{ current.container?.preLocationCode || '—' }}</el-descriptions-item>
				<el-descriptions-item label="装载 / 上限">
					{{ current.container ? `${current.container.currentUnitQty ?? 0} / ${Number(current.container.maxUnitQty) > 0 ? current.container.maxUnitQty : '不限'}` : '—' }}
				</el-descriptions-item>
				<el-descriptions-item label="OPC 检测">
					<el-tag v-if="current.opcHasPallet === null || current.opcHasPallet === undefined" type="info" size="small">未读到（未启用/离线）</el-tag>
					<el-tag v-else-if="opcDiff(current)" type="danger" size="small">
						{{ current.opcHasPallet ? '有托盘' : '无托盘' }} · 与台账不一致
					</el-tag>
					<el-tag v-else type="success" size="small">{{ current.opcHasPallet ? '有托盘' : '无托盘' }} · 与台账一致</el-tag>
				</el-descriptions-item>
			</el-descriptions>

			<!-- 进行中任务：物料类操作禁用，仅保留「托盘出入库」供现场腾挪（如入库目标位被占用先出库托盘） -->
			<div v-if="current.runningTask" class="running-tip">
				<el-alert type="warning" :closable="false" show-icon>
					<template #title>
						该库位有进行中任务：{{ dirLabel(current.runningTask.direction) }} · {{ current.runningTask.statusText }}（{{ current.runningTask.taskNo }}）
					</template>
					<template #default>
						<span>{{
							current.runningTask?.direction === 'Out'
								? '出库任务已创建，请到「设备任务」页执行；完成后自动结算库存并生成拣货任务，无需在看板二次确认。'
								: '入库任务请到「设备任务」页下发并完成；任务完成前禁止物料入库 / 出库 / 移库 / 盘点。'
						}}</span>
						<span class="ml-2">如库位被托盘占用，可用下方「托盘出入库」先出库到缓存位。</span>
					</template>
				</el-alert>
			</div>

			<!-- 托盘物料明细 -->
			<div class="sec-title">
				托盘物料明细（{{ current.items.length }} 种，合计 {{ current.totalQty }}）
				<el-tag v-if="!current.items.length" size="small" type="info" class="ml-2">无物料</el-tag>
			</div>
			<el-table :data="current.items" size="small" border max-height="280" empty-text="该库位暂无库存物料">
				<el-table-column prop="skuCode" label="物料编码" width="130" show-overflow-tooltip />
				<el-table-column prop="skuName" label="物料名称" min-width="150" show-overflow-tooltip />
				<el-table-column prop="unit" label="单位" width="60" align="center" />
				<el-table-column prop="batchNo" label="批次" width="120" show-overflow-tooltip />
				<el-table-column prop="containerCode" label="容器" width="110" show-overflow-tooltip />
				<el-table-column prop="qty" label="总数" width="72" align="right" />
				<el-table-column prop="frozenQty" label="冻结" width="60" align="right" />
				<el-table-column prop="availableQty" label="可用" width="72" align="right" />
			</el-table>

			<!-- 操作按钮：有未完成任务时禁用物料类操作（入库/出库/移库/盘点），保留托盘出入库用于腾挪 -->
			<div class="op-bar">
				<el-tooltip :content="inTip" placement="top">
					<el-button type="success" icon="ele-Download" :disabled="!canIn" @click="openInOut('In')" v-auth="'wmsLocationBoard:startInOut'">入库</el-button>
				</el-tooltip>
				<el-tooltip :content="outTip" placement="top">
					<el-button type="warning" icon="ele-Upload" :disabled="!canOut" @click="openInOut('Out')" v-auth="'wmsLocationBoard:startInOut'">出库</el-button>
				</el-tooltip>
				<el-tooltip :content="moveTip" placement="top">
					<el-button type="primary" icon="ele-Switch" :disabled="!canMove" @click="openMove" v-auth="'wmsLocationBoard:move'">移库</el-button>
				</el-tooltip>
				<el-tooltip :content="checkTip" placement="top">
					<el-button type="info" icon="ele-DataLine" :disabled="!canCheck" @click="openCheck" v-auth="'wmsLocationBoard:check'">盘点</el-button>
				</el-tooltip>
				<el-tooltip :content="deviceTip" placement="top">
					<el-button type="danger" icon="ele-Operation" :disabled="!canDevice" @click="openDevice" v-auth="'wmsLocationBoard:deviceInOut'">托盘出入库</el-button>
				</el-tooltip>
			</div>
			<div v-if="current.runningTask" class="op-tip">该库位存在未完成任务：已限制物料入库 / 出库 / 移库 / 盘点，仅保留「托盘出入库」用于现场腾挪托盘</div>
		<div v-else-if="!current.clickable" class="op-tip">该库位当前不可操作：库位已禁用/锁定</div>
		</el-drawer>

		<!-- ==================== 出入库弹窗（一步：填写明细 → 发起即创建待执行设备任务，任务完成才结算） ==================== -->
		<el-dialog
			v-model="inout.visible"
			:title="inout.dir === 'In' ? '库位入库（多规格）' : '库位出库（多规格）'"
			width="820px"
			:close-on-click-modal="false"
			class="wms-board-dialog"
		>
				<div class="dialog-head-tip">
					<el-tag :type="inout.dir === 'In' ? 'success' : 'warning'" size="small">{{ inout.dir === 'In' ? '入库' : '出库' }}</el-tag>
					<span class="loc-code">{{ current.code }} {{ current.name || '' }}</span>
					<span v-if="inout.dir === 'Out' && current.container" class="muted">托盘 {{ current.container.code }} · 可用装载 {{ current.container.currentUnitQty ?? 0 }}</span>
					<span v-if="inout.dir === 'In'" class="muted">托盘剩余可装 {{ inCapacity > 0 ? inCapacity : '不限' }}</span>
				</div>
				<el-alert
					type="warning"
					:closable="false"
					show-icon
					class="mt-3"
					title="点「发起任务」即创建待执行设备任务，无需二次确认"
					:description="inout.dir === 'Out' ? '出库发起时锁定装载数量；到「设备任务」页执行完成后自动扣减装载数量与整体库存，并生成拣货任务。' : '入库发起时只建单与待执行任务、不改库存；到「设备任务」页执行完成后统一入账并写入装载明细。'"
				/>
				<el-alert v-if="inout.preflight.needMoveFrontPallet" type="error" :closable="false" show-icon class="mt-3" :title="inout.preflight.reason">
					<template #default>{{
						noMoveTarget(inout.preflight)
							? '当前没有可用的空库位（无托盘、无散货、未被未完成任务占用；深位目标还要求对应浅位无托盘），无法创建前置移库任务；请先腾出空库位后重试。'
							: ''
					}}</template>
				</el-alert>

				<el-form label-width="88px" class="mt-3">
					<el-form-item v-if="inout.preflight.needMoveFrontPallet && !noMoveTarget(inout.preflight)" label="移库目标" required>
						<el-select v-model="inout.moveTargetId" placeholder="选择浅位托盘的移库目标" filterable style="width: 100%">
							<el-option
								v-for="t in inout.preflight.moveTargets"
								:key="t.id"
								:value="t.id"
								:label="moveTargetLabel(t)"
							/>
						</el-select>
						<div class="form-tip">默认选中深位优先的推荐目标，可手动改选；目标仅限当前仓库无托盘、无散货、未被未完成任务占用，深位目标还要求对应浅位无托盘。</div>
					</el-form-item>
					<el-form-item v-if="inout.dir === 'In'" label="托盘码" required>
						<el-input
							v-model="inout.containerCode"
							:readonly="inout.fixedPallet"
							:placeholder="inout.fixedPallet ? '空托上货，使用该库位现有托盘' : '本次入库使用的托盘码（可在「容器管理」中查到）'"
							clearable
							style="width: 300px"
						/>
						<span class="form-tip ml-2">{{ inout.fixedPallet ? '空托上货：物料将装到该库位现有托盘上' : '托盘必须已存在，且不能压着其他库位的货' }}</span>
					</el-form-item>

					<el-form-item label="物料明细" required>
						<div class="detail-editor">
							<div class="detail-head">
								<span class="dr-sku">物料</span>
								<span class="dr-batch">批次</span>
								<span class="dr-qty">数量</span>
								<span class="dr-limit">上限</span>
								<span class="dr-op" />
							</div>

							<div v-for="(row, idx) in inout.rows" :key="row.uid" class="detail-row">
								<!-- 出库：只能选本托盘已有物料（同物料不同批次分行，避免扣错批次） -->
								<el-select
									v-if="inout.dir === 'Out'"
									v-model="row.itemKey"
									placeholder="选择托盘上的物料/批次"
									filterable
									class="dr-sku"
									@change="onOutRowChange(row)"
								>
									<el-option v-for="it in outCandidates" :key="it.key" :value="it.key" :label="it.label" />
								</el-select>
								<!-- 入库：由通用多选物料弹窗批量添加，行内只读展示 -->
								<div v-else class="dr-sku dr-sku-text" :title="row.label">
									<span class="sku-name">{{ row.label || '未选择物料' }}</span>
								</div>

								<el-input v-model="row.batchNo" :placeholder="inout.dir === 'In' ? '留空自动生成' : '默认库存批次'" clearable class="dr-batch" />
								<!-- 数量按整件录入：precision=0 后输入框不再显示 1.0000，也不接受小数 -->
								<el-input-number v-model="row.qty" :min="0" :precision="0" :step="1" class="dr-qty" />
								<span class="dr-limit">{{ limitText(row) }}</span>
								<el-button
									icon="ele-Delete"
									type="danger"
									link
									class="dr-op"
									:disabled="inout.rows.length <= 1"
									@click="removeInoutRow(idx)"
								/>
							</div>

							<div class="detail-actions">
								<div class="left">
									<el-button v-if="inout.dir === 'In'" size="small" type="primary" plain icon="ele-List" @click="skuDialogRef?.open()"
										>选择物料（多选）</el-button
									>
									<el-button v-else size="small" icon="ele-Plus" :disabled="inout.rows.length >= outCandidates.length" @click="addInoutRow">添加物料行</el-button>
								</div>
								<div class="right">
									<span class="total">合计 <b>{{ inoutTotal }}</b> 件</span>
									<span v-if="inout.dir === 'In' && inCapacity > 0" class="muted">/ 最多 {{ inCapacity }}</span>
								</div>
							</div>

							<div v-if="!inout.rows.length" class="empty-tip">
								{{ inout.dir === 'In' ? '尚未选择物料，点击「选择物料（多选）」从通用物料库批量添加' : '暂无明细行，点击「添加物料行」从本托盘物料中选择' }}
							</div>
						</div>
					</el-form-item>

					<el-form-item label="备注">
						<el-input v-model="inout.remark" type="textarea" :rows="2" placeholder="选填" />
					</el-form-item>
				</el-form>
				<template #footer>
					<el-button @click="inout.visible = false">取消</el-button>
					<el-button type="primary" :loading="inout.loading" @click="doStart">发起任务</el-button>
				</template>
		</el-dialog>

		<!-- 通用多选物料弹窗（与入库单等页面同一组件，风格一致；已选物料置灰防重复） -->
		<WmsSkuDialog ref="skuDialogRef" title="选择入库物料（可多选）" :multiple="true" :disabled-ids="inoutUsedSkuIds" @confirm="onInoutSkuPicked" />
		<!-- 盘点新增物料（复用同一弹窗；空托时可一次多选，逐行盘盈） -->
		<WmsSkuDialog ref="checkSkuDialogRef" title="选择盘点物料（可多选）" :multiple="true" :disabled-ids="checkUsedSkuIds" @confirm="onCheckSkuPicked" />

		<!-- ==================== 移库弹窗（起始须有托盘，目标须空库位无托盘） ==================== -->
		<el-dialog v-model="move.visible" title="库位移库" width="560px" :close-on-click-modal="false" class="wms-board-dialog">
			<el-form label-width="90px">
				<el-form-item label="源库位">
					<span class="loc-code">{{ current.code }}</span>
					<el-tag size="small" type="primary" class="ml-2">{{ current.container?.code || '有托盘' }}</el-tag>
				</el-form-item>
				<el-form-item label="目标库位" required>
					<el-select v-model="move.targetId" placeholder="选择空库位（无托盘）" filterable style="width: 100%">
						<el-option
							v-for="t in moveTargets"
							:key="t.id"
							:value="t.id"
							:label="moveTargetLabel(t)"
						/>
					</el-select>
					<div class="form-tip">仅列出当前仓库可用、无托盘、无散货且未被未完成任务占用的库位（双深深位要求对应浅位无托盘），与移库执行同一套校验；提交后创建移库任务，任务完成时只改托盘位置——托盘上有装载内容时才同步库存位置与流水，空托盘不动库存</div>
				</el-form-item>
				<el-form-item label="搬运范围">
					<el-radio-group v-model="move.wholePallet">
						<el-radio :value="true">整托全部库存</el-radio>
<!--						<el-radio :value="false">指定物料/批次</el-radio>-->
					</el-radio-group>
				</el-form-item>
				<el-form-item v-if="!move.wholePallet" label="物料" required>
					<el-select v-model="move.itemKey" placeholder="请选择物料（含批次）" filterable style="width: 100%">
						<el-option v-for="it in outCandidates" :key="it.key" :value="it.key" :label="it.label" />
					</el-select>
				</el-form-item>
				<el-form-item label="备注">
					<el-input v-model="move.remark" type="textarea" :rows="2" placeholder="选填" />
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="move.visible = false">取消</el-button>
				<el-button type="primary" :loading="move.loading" @click="doMove">创建移库任务</el-button>
			</template>
		</el-dialog>

		<!-- ==================== 盘点弹窗（逐行录入实盘数；可添加物料，空托可一次添加多条） ==================== -->
		<el-dialog v-model="check.visible" title="库位盘点" width="min(960px, 94vw)" :close-on-click-modal="false" class="wms-board-dialog">
			<div class="dialog-head-tip">
				<el-tag size="small" type="info">盘点</el-tag>
				<span class="loc-code">{{ current.code }} {{ current.name || '' }}</span>
				<span class="muted">{{ current.container ? `托盘 ${current.container.code}` : '无托盘（散货）' }}</span>
				<el-button type="primary" icon="ele-Plus" size="small" class="ml-2" @click="openCheckSkuDialog">添加物料</el-button>
				<span class="form-tip ml-2">盘盈可添加物料（空托可多条）；录入/新增后点底部「批量盘点」提交，系统自动生成盘点单并差异入账</span>
			</div>

			<!-- 列表只录入与改动，执行统一走底部批量盘点 -->
			<el-table :data="checkRows" size="small" border max-height="460" class="mt-3" empty-text="暂无物料明细，点上方「添加物料」选择盘盈物料（可多选）">
				<el-table-column type="index" label="#" width="45" align="center" />
				<el-table-column prop="skuCode" label="物料编码" min-width="120" show-overflow-tooltip />
				<el-table-column prop="skuName" label="物料名称" min-width="130" show-overflow-tooltip />
				<el-table-column prop="batchNo" label="批次" min-width="110" show-overflow-tooltip />
				<el-table-column prop="qty" label="账面数量" min-width="90" align="right" />
				<el-table-column label="实盘数量" min-width="130">
					<template #default="scope">
						<!-- 与出入库同口径：实盘数按整件录入，不显示小数位 -->
						<el-input-number v-model="scope.row.realQty" :min="0" :precision="0" :step="1" size="small" style="width: 100%" />
					</template>
				</el-table-column>
				<el-table-column label="操作" width="70" align="center" fixed="right">
					<template #default="scope">
						<el-button v-if="scope.row.pending" type="danger" link size="small" @click="removeCheckRow(scope.$index)">移除</el-button>
					</template>
				</el-table-column>
			</el-table>

			<el-alert type="info" :closable="false" show-icon class="mt-3" title="盘点后生成盘点单据（留痕），并同步：库存总账（写盘盈/盘亏流水）与托盘装载明细数量" />
			<template #footer>
				<el-button @click="check.visible = false">关闭</el-button>
				<el-button type="primary" :loading="check.loading" :disabled="!checkPending.length" @click="doCheckAll">
					批量盘点{{ checkPending.length ? `（${checkPending.length}）` : '' }}
				</el-button>
			</template>
		</el-dialog>

		<!-- ==================== 托盘设备出入库（只建设备任务，不建单不动账） ==================== -->
		<el-dialog v-model="device.visible" title="托盘设备出入库" width="540px" :close-on-click-modal="false" class="wms-board-dialog">
			<el-form label-width="90px">
				<el-form-item label="方向">
					<el-radio-group v-model="device.dir">
						<el-radio value="In">入库</el-radio>
						<el-radio value="Out">出库</el-radio>
					</el-radio-group>
				</el-form-item>
				<el-form-item label="库位">
					<span class="loc-code">{{ current.code }}</span>
					<el-tag size="small" :type="current.hasPallet ? 'success' : 'info'" class="ml-2">
						{{ current.hasPallet ? (isIdlePallet(current) ? '空托（可换托盘）' : '有托盘有货') : '无托盘' }}
					</el-tag>
				</el-form-item>
			<el-form-item label="托盘码" :required="device.dir === 'In'">
				<el-input v-model="device.containerCode" :placeholder="device.dir === 'In' ? '必填：本次入库使用的托盘码' : '默认当前托盘'" clearable />
			</el-form-item>
			<el-alert v-if="device.preflight.needMoveFrontPallet" type="error" :closable="false" show-icon class="mt-3" :title="device.preflight.reason">
				<template #default>{{
					noMoveTarget(device.preflight)
						? '当前没有可用的空库位（无托盘、无散货、未被未完成任务占用；深位目标还要求对应浅位无托盘），无法创建前置移库任务；请先腾出空库位后重试。'
						: ''
				}}</template>
			</el-alert>
			<el-form-item v-if="device.preflight.needMoveFrontPallet && !noMoveTarget(device.preflight)" label="移库目标" required>
				<el-select v-model="device.moveTargetId" placeholder="选择浅位托盘的移库目标" filterable style="width: 100%">
					<el-option
						v-for="t in device.preflight.moveTargets"
						:key="t.id"
						:value="t.id"
						:label="moveTargetLabel(t)"
					/>
				</el-select>
				<div class="form-tip">默认深位优先，可手动改选；目标须无托盘、无散货且未被未完成任务占用，浅位托盘移走后本托盘任务才可执行。</div>
			</el-form-item>
			<el-alert type="warning" :closable="false" show-icon title="纯托盘设备任务：只搬运托盘，不涉及物料 / 数量 / 批次">
					<template #default>物料进出账请使用抽屉中的「入库 / 出库」按钮。</template>
				</el-alert>
			</el-form>
			<template #footer>
				<el-button @click="device.visible = false">取消</el-button>
				<el-button type="primary" :loading="device.loading" @click="doDevice">创建设备任务</el-button>
			</template>
		</el-dialog>
	</div>
</template>

<script lang="ts" setup name="wmsLocationBoard">
	// ============================================================================
	// 库位看板（WMS 工作台）
	// 看板数据：库位 → 托盘（OPC 实时优先，回退台账）→ 托盘物料明细 → 进行中任务。
	// 操作全部走 wmsLocation 服务（单据/流水/任务由各自 service 归口创建）：
	//   出库 = 一步（发起：建单+任务+锁 locked_quantity → 任务完成：扣装载数量/整体库存+生成拣货任务），支持多规格
	//   入库 = 一步发起（建单+待执行任务 → 设备任务页下发并完成），支持多规格
	//   移库   = 起始必须有托盘（空托盘也可移）、目标走后端接口（当前仓库/无托盘/深位前位无托盘），只建移库任务；
	//            任务完成时搬托盘，托盘上有装载内容才同步库存位置与流水（不改库存总量）
	//   盘点   = 逐行录入实盘数，可添加物料盘盈（空托可多条），调整库存总账并同步托盘装载明细
	//   托盘出入库 = 只创建设备任务（不建单、不动账、无物料）；库位有未完成任务时仍允许，用于把占用托盘出库到缓存位
	// 状态校验（有托盘不能入库 / 无托盘不能出库）前后端双重校验；
	//   有未完成任务时卡片统一打开详情抽屉，只禁用物料入库 / 出库 / 移库 / 盘点，保留「托盘出入库」。
	// ============================================================================
	import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import WmsSkuDialog from '../../common/wmsSkuDialog.vue';
	import { wmsLocationApi, wmsWarehouseApi, wmsAisleApi, wmsZoneApi, wmsCheckOrderApi } from '/@/api/wms';

	// ---------------- 类型定义（模板变量全部有明确类型，避免 IDE 报 Unresolved variable） ----------------
	/** 库位上的物料行（与后端 WmsLocationBoardItemVo 对齐） */
	interface BoardItem {
		skuId: number;
		skuCode: string;
		skuName: string;
		unit: string;
		batchNo: string;
		containerCode: string;
		qty: number;
		frozenQty: number;
		availableQty: number;
	}

	/** 库位上未完成的任务（后端 WmsLocationTaskVo） */
	interface BoardTask {
		taskId: number;
		taskNo: string;
		direction: 'In' | 'Out' | 'Move' | string;
		status: number;
		statusText: string;
		qty: number;
		skuName: string;
	}

	/** 托盘（后端 WmsContainerVo 子集） */
	interface BoardContainer {
		id?: number;
		code?: string;
		name?: string;
		currentUnitQty?: number;
		maxUnitQty?: number;
		locationCode?: string;
    preLocationCode?: string;
	}

	/** 看板库位行（后端 WmsLocationBoardVo） */
	interface BoardLocation {
		id: number;
		code: string;
		name?: string;
		warehouseId: number;
		aisleId?: number;
		rowNo?: number;
		colNo?: number;
		layerNo?: number;
		locationType?: string;
		status?: string;
		warehouse?: { name?: string };
		aisle?: { code?: string; name?: string };
		zone?: { name?: string };
		container?: BoardContainer | null;
		items: BoardItem[];
		totalQty: number;
		occupyState: string;
		/** 是否有托盘（唯一口径：容器表 current_location_id 命中该库位） */
		hasPallet: boolean;
		/** 是否读到 OPC 托盘信号（不代表有/无托盘） */
		palletFromOpc: boolean;
		/** OPC 实时读到的托盘状态（null=未读到，仅用于和台账核对） */
		opcHasPallet?: boolean | null;
		clickable: boolean;
		runningTask?: BoardTask | null;
	}

	/** 货架面单元格：同一「层 + 列」上的库位（常规 1 个，多深位会并列多个） */
	interface RackCell {
		colNo: number;
		locations: BoardLocation[];
	}

	/** 货架面一行 = 一层 */
	interface RackRow {
		layerNo: number;
		cells: RackCell[];
	}

	/** 货架面一个巷道区块：层 × 列 + 竖向巷道带文案 */
	interface RackSection {
		key: string;
		/** 巷道简称（竖排显示，如 A01） */
		aisleCode: string;
		/** 巷道全称（悬浮提示用） */
		aisleName: string;
		rowNo?: number;
		cols: number[];
		rows: RackRow[];
		/** 列宽：同一「层+列」有双深位时按倍数加宽，保证上下行严格对齐 */
		cellWidth: number;
	}

	/** 出入库明细行 */
	interface InoutRow {
		/** 行唯一键：删除中间行时保证输入框状态不串行 */
		uid: number;
		/** 出库行用于选择「物料+批次」的唯一键（skuId|batchNo） */
		itemKey?: string;
		skuId?: number;
		/** 入库/出库展示文案 */
		label: string;
		batchNo: string;
		qty: number;
	}

	/** 出库可选物料（含批次，避免同物料多批次扣错账） */
	interface OutCandidate extends BoardItem {
		key: string;
		label: string;
	}

	/** 盘点行（在明细副本上改实盘数，不影响看板原始数据；pending = 手动新增待盘盈的物料行） */
	interface CheckRow extends BoardItem {
		realQty: number;
		pending?: boolean;
	}

	/** 移库目标库位（后端 getMoveTargets，规则与 move 执行一致） */
	interface MoveTarget {
		id: number;
		code: string;
		name?: string;
		warehouseName?: string; // 归属仓库（下拉展示）
		depthNo?: number; // 1=浅位 2=深位（深位优先展示）
	}

	/** 出入库双深预检结果（后端 LocationInOutPreflightVo） */
	interface InOutPreflight {
		needMoveFrontPallet: boolean;
		frontLocationId?: number;
		frontLocationCode?: string;
		frontPalletCode?: string;
		recommendedMoveTargetId?: number;
		moveTargets: MoveTarget[];
		reason: string;
	}

	/** 空库位占位对象：抽屉/弹窗始终有值，模板无需到处判空 */
	const emptyLocation = (): BoardLocation => ({
		id: 0,
		code: '',
		name: '',
		warehouseId: 0,
		items: [],
		totalQty: 0,
		occupyState: 'Empty',
		hasPallet: false,
		palletFromOpc: false,
		clickable: false,
		container: null,
		runningTask: null,
	});

	/** 空预检对象：每次打开弹窗先复位，避免上一库位的浅位提示残留 */
	const emptyPreflight = (): InOutPreflight => ({
		needMoveFrontPallet: false,
		frontLocationId: undefined,
		frontLocationCode: '',
		frontPalletCode: '',
		recommendedMoveTargetId: undefined,
		moveTargets: [],
		reason: '',
	});

	/** 移库目标下拉文案：仓库 + 名称 + 编码 + 深位标签，避免只显示编码现场不好找 */
	const moveTargetLabel = (t: MoveTarget) =>
		`（${t.warehouseName || '—'}）${t.name ? ' ' + t.name : ''} - ${t.code}${t.depthNo === 2 ? '（深位）' : ''}`;

	/** 双深预检已判定需要前置移库，但没有任何可选目标（含深位浅位被占用的情况） */
	const noMoveTarget = (p: InOutPreflight) => p.needMoveFrontPallet && p.moveTargets.length === 0;

	// ---------------- 数量口径：现场按整件计数，统一显示/提交为整数 ----------------
	/** 后端数量列是 decimal，会回传 10.0000 这类值；这里统一取整，避免各处分别格式化 */
	const toIntQty = (n: any) => Math.trunc(Number(n ?? 0)) || 0;

	/** 看板数据入口规整数量：磁贴、物料明细表、装载/上限、合计、出库可选量都取自这里 */
	const normalizeBoardQty = (list: BoardLocation[]) => {
		for (const loc of list) {
			loc.totalQty = toIntQty(loc.totalQty);
			for (const it of loc.items ?? []) {
				it.qty = toIntQty(it.qty);
				it.frozenQty = toIntQty(it.frozenQty);
				it.availableQty = toIntQty(it.availableQty);
			}
			if (loc.container) {
				loc.container.currentUnitQty = toIntQty(loc.container.currentUnitQty);
				loc.container.maxUnitQty = toIntQty(loc.container.maxUnitQty);
			}
			if (loc.runningTask) loc.runningTask.qty = toIntQty(loc.runningTask.qty);
		}
		return list;
	};

	// ---------------- 查询与看板数据 ----------------
	const loading = ref(false);
	const rows = ref<BoardLocation[]>([]);
	const queryParams = reactive<{ warehouseId?: number; aisleId?: number; zoneId?: number; keyword: string }>({
		warehouseId: undefined,
		aisleId: undefined,
		zoneId: undefined,
		keyword: '',
	});
	/** 默认仓库：进入页面只看一个仓库的数据，重置时也回到它（筛选中可切换） */
	let defaultWarehouseId: number | undefined;

	/** 看板请求序号：快速切换筛选时只认最后一次发起的结果，避免旧仓库/巷道的慢响应覆盖新结果 */
	let boardSeq = 0;

	/** 拉取看板（silent=true 为任务轮询静默刷新，不闪加载态） */
	const loadBoard = async (silent = false) => {
		const seq = ++boardSeq;
		if (!silent) loading.value = true;
		try {
			const res = await wmsLocationApi.getBoard({ ...queryParams });
			// 已有更新的请求发起（甚至已返回），本次结果直接丢弃
			if (seq !== boardSeq) return;
			rows.value = normalizeBoardQty(res.data?.result ?? []);
			// 刷新后同步抽屉当前库位对象：否则盘点/出入库完成后抽屉仍显示旧数据（托盘/数量对不上）
			if (current.value.id) {
				const fresh = rows.value.find((r) => r.id === current.value.id);
				if (fresh) current.value = fresh;
			}
		} finally {
			// 只有最新请求才关闭加载态；旧请求结束不能把新请求的 loading 提前关掉
			if (seq === boardSeq) loading.value = false;
		}
	};
	const handleQuery = () => loadBoard();
	const resetQuery = () => {
		queryParams.warehouseId = defaultWarehouseId;
		queryParams.aisleId = undefined;
		queryParams.zoneId = undefined;
		queryParams.keyword = '';
		loadBoard();
	};

	// 切换仓库 → 先清空从属的巷道/库区再重查；直接赋值不会触发下拉 change，所以只发一次请求。
	// 仓库清空（选「全部仓库」）也走同一查询（后端 WarehouseId>0 才过滤）
	const onWarehouseChange = () => {
		queryParams.aisleId = undefined;
		queryParams.zoneId = undefined;
		// 抽屉里的库位属于原仓库，切仓后一并关闭，避免展示错仓库的数据
		drawerVisible.value = false;
		loadBoard();
	};

	// 货架面：按巷道分区，区块内「层（顶→底）× 列（左→右）」二维排布；
	// 后端已按 仓库/排/列/层/深 排序，这里只做矩阵化，不改变库位顺序
	const rackSections = computed<RackSection[]>(() => {
		const groups = new Map<string, BoardLocation[]>();
		for (const loc of rows.value) {
			const key = String(loc.aisleId ?? loc.rowNo ?? 0);
			const list = groups.get(key) ?? [];
			list.push(loc);
			groups.set(key, list);
		}

		return [...groups.entries()].map(([key, list]) => {
			const cols = [...new Set(list.map((l) => l.colNo ?? 0))].sort((a, b) => a - b);
			const layers = [...new Set(list.map((l) => l.layerNo ?? 0))].sort((a, b) => b - a); // 层号降序：高位在上
			const first = list[0];
			const code = first.aisle?.code || first.aisle?.name || '-';
			const rowList: RackRow[] = layers.map((layerNo) => ({
				layerNo,
				cells: cols.map((colNo) => ({
					colNo,
					locations: list.filter((l) => (l.layerNo ?? 0) === layerNo && (l.colNo ?? 0) === colNo),
				})),
			}));
			// 一个格子最多几个库位（双深位/多深位），列宽按此倍数展开；96/6 与样式里磁贴宽、间距保持一致
			const depth = Math.max(1, ...rowList.flatMap((r) => r.cells.map((c) => c.locations.length)));
			return {
				key,
				aisleCode: code,
				aisleName: `巷道 ${code}${first.aisle?.name && first.aisle.name !== code ? ' · ' + first.aisle.name : ''}`,
				rowNo: first.rowNo,
				cols,
				rows: rowList,
				cellWidth: depth * 96 + (depth - 1) * 6,
			};
		});
	});

	/** 磁贴角标：排号两位显示（与现场货架贴标一致） */
	const pad2 = (n?: number) => String(n ?? 0).padStart(2, '0');

	/** 托盘装载百分比（入库上限可视化） */
	const loadPercent = (loc: BoardLocation) => {
		const max = Number(loc.container?.maxUnitQty ?? 0);
		if (max <= 0) return 0;
		return Math.min(100, Math.round((Number(loc.container?.currentUnitQty ?? 0) / max) * 100));
	};

	/** 卡片状态类：任务中 > 不可用 > 满载 > 占用 > 空托 > 空位（空托/空位同为 Empty，按有无托盘再分色） */
	const cellClass = (loc: BoardLocation) => {
		if (loc.runningTask) return 'is-task';
		if (loc.status !== 'AVAILABLE') return 'is-off';
		if (loadPercent(loc) >= 100) return 'is-full';
		if (loc.occupyState === 'Occupied') return 'is-used';
		return loc.hasPallet ? 'is-idle-pallet' : 'is-empty';
	};

	/** 托盘装载上限（0 = 未配上限，不显示 /x） */
	const containerMax = (loc: BoardLocation) => Number(loc.container?.maxUnitQty ?? 0);

	/** 数量显示：整数不带小数，小数最多两位（去掉末尾 0） */
	const fmtQty = (n: number) => {
		const v = Number(n ?? 0);
		return Number.isInteger(v) ? String(v) : v.toFixed(2).replace(/\.?0+$/, '');
	};

	/** 任务状态配色：待处理（橙）/ 执行中（蓝）/ 设备完成（绿）/ 重新执行（红） */
	const taskClass = (t: BoardTask) => (t.status === 2 ? 'is-running' : t.status === 3 ? 'is-done' : t.status === 7 ? 'is-retry' : 'is-waiting');

	/** 磁贴悬浮提示：库位 + 托盘 + 装载/合计 + 物料摘要 */
	const cellTitle = (loc: BoardLocation) => {
		const pallet = loc.hasPallet ? `托盘 ${loc.container?.code ?? '（OPC 读到有托盘）'}` : '无托盘';
		const load = containerMax(loc) > 0 ? `装载 ${fmtQty(loc.totalQty)}/${fmtQty(containerMax(loc))}` : `合计 ${fmtQty(loc.totalQty)}`;
		const skus = loc.items.map((i) => `${i.skuName}×${i.qty}`).join('，') || '无物料';
		const task = loc.runningTask ? `\n任务 ${loc.runningTask.taskNo}：${dirLabel(loc.runningTask.direction)} ${loc.runningTask.statusText}` : '';
		const opc = opcDiff(loc) ? `\n注意：OPC 检测${loc.opcHasPallet ? '有' : '无'}托盘，与台账不一致` : '';
		return `${loc.code} ${loc.name ?? ''}\n${pallet}｜${load}\n${skus}${task}${opc}`;
	};

	/** 任务方向文案（In/Out/Move → 入库/出库/移库） */
	const dirLabel = (d: string) => (d === 'In' ? '入库' : d === 'Out' ? '出库' : '移库');

	/** 字典文案（后端返回的是字符串契约值，避免为了两个值再拉一次字典） */
	const locationTypeText = (v?: string) => ({ PALLET: '托盘位', BOX: '箱位', FLOOR: '地堆', PICK: '拣选位', CACHE: '缓存库位' })[v ?? ''] ?? v ?? '—';
	const locationStatusText = (v?: string) => ({ AVAILABLE: '可用', DISABLED: '禁用', LOCKED: '锁定' })[v ?? ''] ?? v ?? '—';

	/** 顶部统计：占用/空闲按「有无实物」统计（任务中/禁用库位也计入，保证 占用 + 空闲 = 总数）；托盘/任务实时 */
	const stats = computed(() => {
		let used = 0,
			empty = 0,
			pallet = 0,
			task = 0;
		for (const loc of rows.value) {
			if (loc.runningTask) task++;
			if (loc.hasPallet) pallet++;
			// 卡片颜色会因任务中/禁用被覆盖，但顶部汇总仍按实物统计，避免五个数字对不上
			if (Number(loc.totalQty ?? 0) > 0) used++;
			else empty++;
		}
		return { total: rows.value.length, used, empty, pallet, task };
	});

	// 有任务的库位轮询刷新：任务完成（接口不再返回）后角标自动消失
	let pollTimer: any = null;
	watch(rows, (list) => {
		clearInterval(pollTimer);
		pollTimer = null;
		if (list.some((l) => l.runningTask)) pollTimer = setInterval(() => loadBoard(true), 8000);
	});
	onUnmounted(() => clearInterval(pollTimer));

	// ---------------- 详情抽屉 ----------------
	const drawerVisible = ref(false);
	const current = ref<BoardLocation>(emptyLocation());
	/** 当前选中的库位（磁贴高亮），抽屉关闭即取消高亮 */
	const activeId = ref(0);
	watch(drawerVisible, (v) => {
		if (!v) activeId.value = 0;
	});

	/** 空托：有托盘但没有任何物料 —— 允许直接上货，且必须用这个托盘（不能再放第二个托盘） */
	const isIdlePallet = (loc: BoardLocation) => loc.hasPallet && Number(loc.totalQty ?? 0) <= 0;

	/** OPC 读到的托盘状态与容器台账不一致（只提示，业务判定一律以台账为准） */
	const opcDiff = (loc: BoardLocation) =>
		loc.opcHasPallet !== null && loc.opcHasPallet !== undefined && loc.opcHasPallet !== loc.hasPallet;

	/**
	 * 抽屉按钮可用性：
	 *  - 库位可用（非禁用/锁定）即可做「托盘出入库」，不因「有未完成任务」受限——
	 *    典型场景：入库任务的目标位被托盘占用，现场需要先把托盘出库到缓存位；
	 *  - 物料类操作（入库/出库/移库/盘点）在任务期间一律禁用，避免与在途任务抢账。
	 */
	const isLocationAvailable = computed(() => current.value.status === 'AVAILABLE');
	const canMaterialOp = computed(() => isLocationAvailable.value && !current.value.runningTask);
	const canIn = computed(() => canMaterialOp.value && (!current.value.hasPallet || isIdlePallet(current.value)));
	const canOut = computed(() => canMaterialOp.value && current.value.hasPallet && current.value.items.length > 0);
	const canMove = computed(() => canMaterialOp.value && current.value.hasPallet);
	const canCheck = computed(() => canMaterialOp.value && (current.value.hasPallet || current.value.items.length > 0));
	const canDevice = computed(() => isLocationAvailable.value);
	const inTip = computed(() =>
		!isLocationAvailable.value
			? '库位已禁用/锁定'
			: current.value.runningTask
			? '该库位存在未完成任务，禁止物料入库'
			: current.value.hasPallet && !isIdlePallet(current.value)
			? '该库位托盘已有货，不能入库（补货请先出库或移库）'
			: isIdlePallet(current.value)
			? '空托上货：直接把物料装到该库位的托盘上'
			: ''
	);
	const outTip = computed(() =>
		!isLocationAvailable.value
			? '库位已禁用/锁定'
			: current.value.runningTask
			? '该库位存在未完成任务，禁止物料出库'
			: !current.value.hasPallet
			? '该库位无托盘，无法出库'
			: !current.value.items.length
			? '该托盘上没有可出库的物料'
			: ''
	);
	const moveTip = computed(() =>
		!isLocationAvailable.value
			? '库位已禁用/锁定'
			: current.value.runningTask
			? '该库位存在未完成任务，禁止移库'
			: current.value.hasPallet
			? ''
			: '起始库位必须有托盘容器'
	);
	const checkTip = computed(() =>
		!isLocationAvailable.value
			? '库位已禁用/锁定'
			: current.value.runningTask
			? '该库位存在未完成任务，禁止盘点'
			: !current.value.hasPallet && !current.value.items.length
			? '无托盘且无物料，无可盘点对象'
			: ''
	);
	const deviceTip = computed(() => (isLocationAvailable.value ? '' : '库位已禁用/锁定'));

	/**
	 * 点击卡片：任何状态都打开同一个详情抽屉（空托 / 有物料 / 有任务一致）。
	 * 角标为「入库·待处理」的任务一律到「设备任务」页执行，看板不回弹入库弹窗、不做二次确认；
	 * 任务期间抽屉内物料类按钮禁用，仅保留「托盘出入库」用于现场腾挪托盘。
	 */
	const openLocation = (loc: BoardLocation) => {
		current.value = loc;
		activeId.value = loc.id;
		drawerVisible.value = true;
	};

	// ---------------- 出入库（多规格）----------------
	// 一步发起：建单 + 建「待执行」设备任务，不确认执行、不改库存；
	// 出库发起时锁装载数量，入库只建单；两者都在「设备任务」页执行完成后统一结算。
	/** 出入库/托盘设备弹窗共用的双深预检容器：preflight 为后端结果，moveTargetId 为用户可改选目标 */
	type PreflightHolder = { preflight: InOutPreflight; moveTargetId?: number };
	const inout = reactive({
		visible: false,
		loading: false,
		dir: 'In' as 'In' | 'Out',
		locationId: 0,
		/** 空托上货：托盘码锁定为库位现有托盘，不允许改 */
		fixedPallet: false,
		rows: [] as InoutRow[],
		containerCode: '',
		remark: '',
		preflight: emptyPreflight(),
		moveTargetId: undefined as number | undefined,
	});

	/**
	 * 双深预检：① 复位弹窗状态；② 后端按「仓库+行+列+层+DepthNo=1」判断浅位；
	 * ③ 有托盘时默认选中深位优先的推荐目标，用户可在下拉里改选。
	 */
	const loadInOutPreflight = async (dir: 'In' | 'Out', holder: PreflightHolder) => {
		holder.preflight = emptyPreflight();
		holder.moveTargetId = undefined;
		const res = await wmsLocationApi.inOutPreflight({ locationId: current.value.id, direction: dir });
		const data = res.data?.result as InOutPreflight | undefined;
		if (!data?.needMoveFrontPallet) return;
		holder.preflight = data;
		holder.moveTargetId = data.recommendedMoveTargetId;
	};

	/** 入库剩余可装量（0 = 未配上限，不限制） */
	const inCapacity = computed(() => {
		const max = Number(current.value.container?.maxUnitQty ?? 0);
		if (max <= 0) return 0;
		return Math.max(0, max - Number(current.value.container?.currentUnitQty ?? 0));
	});

	/** 本次明细合计（按整件累加） */
	const inoutTotal = computed(() => inout.rows.reduce((s, r) => s + toIntQty(r.qty), 0));

	/** 出库可选物料：同物料不同批次各占一行（itemKey = skuId|batchNo） */
	const outCandidates = computed<OutCandidate[]>(() =>
		(current.value.items || []).map((it) => ({
			...it,
			key: `${it.skuId}|${it.batchNo ?? ''}`,
			label: `${it.skuCode} ${it.skuName}${it.batchNo ? ' · ' + it.batchNo : ''}（可用 ${it.availableQty}）`,
		}))
	);

	/** 行上限文案：入库=剩余可装，出库=该物料可用量 */
	const limitText = (row: InoutRow) => {
		if (inout.dir === 'In') return inCapacity.value > 0 ? `最多 ${inCapacity.value}` : '不限';
		const it = outCandidates.value.find((c) => c.key === row.itemKey);
		return it ? `可用 ${it.availableQty}` : '—';
	};

	/** 明细行自增键（配合 :key 使用） */
	let rowSeq = 0;
	const newInoutRow = (): InoutRow => ({ uid: ++rowSeq, itemKey: undefined, skuId: undefined, label: '', batchNo: '', qty: 1 });
	/** 添加出库明细行：行数不能超过托盘上可出「物料+批次」种类数（每行选一种，超出无意义） */
	const addInoutRow = () => {
		if (inout.rows.length >= outCandidates.value.length) {
			return ElMessage.warning(`最多添加 ${outCandidates.value.length} 行：当前托盘共 ${outCandidates.value.length} 种可出物料，已全部列出`);
		}
		inout.rows.push(newInoutRow());
	};
	const removeInoutRow = (idx: number) => inout.rows.splice(idx, 1);

	// 通用多选物料弹窗（与入库单等页面同组件）：入库方向批量加行
	const skuDialogRef = ref();
	const inoutUsedSkuIds = computed(() => inout.rows.map((r) => r.skuId).filter((x): x is number => !!x));
	const onInoutSkuPicked = (list: any[]) => {
		for (const s of list) {
			if (inout.rows.some((r) => r.skuId === s.id)) continue;
			inout.rows.push({ uid: ++rowSeq, itemKey: undefined, skuId: s.id, label: `${s.code} ${s.name}`, batchNo: '', qty: 1 });
		}
	};

	/** 出库选「物料+批次」后回填批次；数量默认 1（由现场按实际出库量改，不超过可用量） */
	const onOutRowChange = (row: InoutRow) => {
		const it = outCandidates.value.find((c) => c.key === row.itemKey);
		if (!it) return;
		row.skuId = it.skuId;
		row.batchNo = it.batchNo || '';
		row.label = it.label;
		row.qty = 1;
	};

	const openInOut = async (dir: 'In' | 'Out') => {
		const loc = current.value;
		// 托盘状态校验（与后端一致的前置提示，后端仍会再校验一次）
		if (dir === 'In' && loc.hasPallet && !isIdlePallet(loc)) return ElMessage.warning('该库位托盘已有货，不能入库（补货请先出库或移库）');
		if (dir === 'Out' && !loc.hasPallet) return ElMessage.warning('该库位无托盘，无法出库');
		if (dir === 'Out' && !loc.items.length) return ElMessage.warning('该托盘上没有可出库的物料');
		// 空托上货：托盘锁定为库位上现有的那个，避免又放一个新托盘造成"一托两处"
		const idlePallet = dir === 'In' && isIdlePallet(loc);
		Object.assign(inout, {
			visible: true,
			loading: false,
			dir,
			fixedPallet: idlePallet,
			locationId: loc.id,
			// 出库预填一行默认物料（只有一种物料时免选择），数量统一默认 1；入库由通用弹窗加行，空列表起
			rows:
				dir === 'Out' && loc.items.length === 1
					? [
							{
								uid: ++rowSeq,
								itemKey: `${loc.items[0].skuId}|${loc.items[0].batchNo ?? ''}`,
								skuId: loc.items[0].skuId,
								label: `${loc.items[0].skuCode} ${loc.items[0].skuName}`,
								batchNo: loc.items[0].batchNo || '',
								qty: 1, // 出库默认 1 件，不默认出满可用量
							},
						]
					: dir === 'Out'
					? [newInoutRow()]
					: [],
		containerCode: dir === 'Out' || idlePallet ? loc.container?.code || '' : '',
		remark: '',
	});
	// 预检失败由全局拦截器提示；后端提交时仍会再校验一次，不会因前端跳过而误建任务
	await loadInOutPreflight(dir, inout);
};

	/** 一步发起：① 逐行校验 → ② 调 startInOut 建单 + 建待执行设备任务 → ③ 关闭弹窗并刷新看板（失败由拦截器弹错，停留弹窗） */
	const doStart = async () => {
		const rowsIn = inout.rows.filter((r) => r.skuId);
		if (!rowsIn.length) return ElMessage.warning('请至少选择一行物料');
		if (inout.rows.some((r) => !r.skuId)) return ElMessage.warning('存在未选择物料的明细行');
		if (inout.rows.some((r) => !(r.qty > 0))) return ElMessage.warning('每行数量必须大于 0');

		// 入库：合计不能超过容器剩余装载量（0 = 未配上限）
		if (inout.dir === 'In') {
			if (!inout.containerCode) return ElMessage.warning('入库必须填写托盘码');
			if (inCapacity.value > 0 && inoutTotal.value > inCapacity.value)
				return ElMessage.warning(`入库合计 ${inoutTotal.value} 超过托盘剩余可装 ${inCapacity.value}`);
		}
		if (noMoveTarget(inout.preflight))
			return ElMessage.warning('当前没有可用的移库目标，请先腾出空库位后再发起');
		if (inout.preflight.needMoveFrontPallet && !inout.moveTargetId)
			return ElMessage.warning('请选择浅位托盘的移库目标');

		// 出库：按「物料+批次」汇总校验（同一物料/批次可拆成多行，合计也不能超过可用量）
		if (inout.dir === 'Out') {
			const grouped = new Map<string, number>();
			for (const r of rowsIn) {
				const key = `${r.skuId}|${r.batchNo ?? ''}`;
				grouped.set(key, (grouped.get(key) ?? 0) + toIntQty(r.qty));
			}
			for (const [key, sum] of grouped) {
				const it = outCandidates.value.find((c) => c.key === key);
				if (it && sum > Number(it.availableQty)) {
					return ElMessage.warning(`物料「${it.skuName}」出库合计 ${sum} 不能大于可用数量 ${it.availableQty}`);
				}
			}
		}

		inout.loading = true;
		try {
			const res = await wmsLocationApi.startInOut({
				locationId: inout.locationId,
				direction: inout.dir,
				// 提交前再取整兜底：输入框已限整数，避免旧值/粘贴值把小数带进后端
				details: rowsIn.map((r) => ({ skuId: r.skuId, qty: toIntQty(r.qty), batchNo: r.batchNo || null })),
				containerCode: inout.containerCode || null,
				remark: inout.remark || null,
				moveTargetLocationId: inout.moveTargetId ?? 0,
			});
			// ③ 提示 + 关闭弹窗 + 刷新看板：卡片立即显示「待处理」任务角标，执行统一到「设备任务」页
			ElMessage.success(res.data?.result?.message || '任务已创建（待执行），请在任务中心执行');
			inout.visible = false;
			drawerVisible.value = false;
			await loadBoard();
		} finally {
			inout.loading = false;
		}
	};

	// ---------------- 移库 ----------------
	const move = reactive({
		visible: false,
		loading: false,
		targetId: undefined as number | undefined,
		wholePallet: true,
		itemKey: undefined as string | undefined,
		remark: '',
	});

	/** 可选目标：后端按源库位推导当前仓库过滤（无托盘/深位前位无托盘与 move 执行同一套校验） */
	const moveTargets = ref<MoveTarget[]>([]);

	const openMove = async () => {
		if (!current.value.hasPallet) return ElMessage.warning('起始库位必须有托盘容器');
		Object.assign(move, { visible: true, loading: false, targetId: undefined, wholePallet: true, itemKey: undefined, remark: '' });
		moveTargets.value = [];
		const res = await wmsLocationApi.getMoveTargets({ locationId: current.value.id });
		moveTargets.value = res.data?.result ?? [];
		if (!moveTargets.value.length) ElMessage.warning('当前仓库没有可用的移库目标库位，请先腾出空库位');
	};

	const doMove = async () => {
		if (!move.targetId) return ElMessage.warning('请选择目标库位');
		if (!move.wholePallet && !move.itemKey) return ElMessage.warning('请选择要搬运的物料');
		const it = move.wholePallet ? undefined : outCandidates.value.find((c) => c.key === move.itemKey);
		if (!move.wholePallet && !it) return ElMessage.warning('物料不存在，请重新选择');
		move.loading = true;
		try {
			const res = await wmsLocationApi.move({
				locationId: current.value.id,
				targetLocationId: move.targetId,
				skuId: move.wholePallet ? 0 : it!.skuId,
				batchNo: move.wholePallet ? null : it!.batchNo || null,
				remark: move.remark || null,
			});
			ElMessage.success(res.data?.result?.message || '移库任务已创建，待任务中心完成');
			move.visible = false;
			drawerVisible.value = false;
			await loadBoard();
		} finally {
			move.loading = false;
		}
	};

	// ---------------- 盘点 ----------------
	const check = reactive({ visible: false, loading: false });
	const checkRows = ref<CheckRow[]>([]);

	// 新增物料（盘盈）：复用通用多选物料弹窗，空托时可一次添加多条
	const checkSkuDialogRef = ref();
	const checkUsedSkuIds = computed(() => checkRows.value.map((r) => r.skuId));
	const openCheckSkuDialog = () => checkSkuDialogRef.value?.open();
	const onCheckSkuPicked = (list: any[]) => {
		for (const s of list) {
			if (checkRows.value.some((r) => r.skuId === s.id)) continue;
			checkRows.value.push({
				skuId: s.id,
				skuCode: s.code,
				skuName: s.name,
				unit: s.unit || '',
				batchNo: '',
				containerCode: '',
				qty: 0,
				frozenQty: 0,
				availableQty: 0,
				realQty: 0,
				pending: true,
			});
		}
	};
	const removeCheckRow = (idx: number) => checkRows.value.splice(idx, 1);

	const openCheck = () => {
		// 明细复制一份（实盘数在副本上改，取消不影响看板数据）；初始实盘数取整，避免回显小数
		checkRows.value = (current.value.items || []).map((it) => ({ ...it, realQty: toIntQty(it.qty) }));
		Object.assign(check, { visible: true, loading: false });
	};

	/** 待盘行 = 实盘数被改过的账面行 + 录入了数量的新增行（批量提交只处理这些，新增行 0 无盘盈意义） */
	const checkPending = computed(() =>
		checkRows.value.filter((r) => (r.pending ? toIntQty(r.realQty) > 0 : toIntQty(r.realQty) !== toIntQty(r.qty)))
	);

	/** 盘后刷新：重建账面行，未提交的新增物料行保留，避免刷丢 */
	const refreshCheckRows = async () => {
		await loadBoard();
		const fresh: CheckRow[] = current.value.items.map((it) => ({ ...it, realQty: toIntQty(it.qty) }));
		for (const r of checkRows.value)
			if (r.pending && !fresh.some((f) => f.skuId === r.skuId && (f.batchNo || '') === (r.batchNo || ''))) fresh.push(r);
		checkRows.value = fresh;
	};

	/**
	 * 批量盘点：一次调用后端 boardCheck（建单 → 录实盘 → 差异入账），生成一张已完成的盘点单据留痕。
	 * 提交该库位全部盘点行（未改动行实盘=账面，账实相符不产生流水），后端与盘点管理页共用同一套入账逻辑；
	 * 有改动行（checkPending）才建单，避免无变化时产生空单据。
	 */
	const doCheckAll = async () => {
		if (!checkPending.value.length) return ElMessage.warning('没有需要盘点的行（实盘数与账面一致且无新增物料）');
		check.loading = true;
		try {
			const res = await wmsCheckOrderApi.boardCheck({
				locationId: current.value.id,
				rows: checkRows.value.map((r) => ({
					skuId: r.skuId,
					batchNo: r.batchNo || null,
					containerCode: r.containerCode || current.value.container?.code || null,
					realQty: toIntQty(r.realQty),
				})),
			});
			const orderNo = res.data?.result?.orderNo;
			ElMessage.success(orderNo ? `盘点完成，已生成盘点单 ${orderNo}` : '盘点完成');
		} finally {
			check.loading = false;
		}
		await refreshCheckRows();
	};

	// ---------------- 托盘设备出入库（纯托盘任务：不建单、不动账、无物料） ----------------
	const device = reactive({
		visible: false,
		loading: false,
		dir: 'In' as 'In' | 'Out',
		containerCode: '',
		preflight: emptyPreflight(),
		moveTargetId: undefined as number | undefined,
	});

	const openDevice = async () => {
		// 有托盘默认出库、无托盘默认入库（贴合现场直觉）
		Object.assign(device, {
			visible: true,
			loading: false,
			dir: current.value.hasPallet ? 'Out' : 'In',
			containerCode: current.value.hasPallet ? current.value.container?.code || '' : '',
		});
		// 双深预检只取决于库位坐标，与方向无关；方向切换后无需重复请求
		await loadInOutPreflight(device.dir, device);
	};

	const doDevice = async () => {
		const loc = current.value;
		// 空托不挡位：库位上只有空托盘时可换新托盘入库（后端会把空托解绑回空闲池）；有货才拒绝
		if (device.dir === 'In' && loc.hasPallet && !isIdlePallet(loc)) return ElMessage.warning('该库位托盘已有货，不能再放新托盘；请先出库或移库');
		if (device.dir === 'Out' && !loc.hasPallet) return ElMessage.warning('该库位无托盘，无法出库');
		if (device.dir === 'In' && !device.containerCode) return ElMessage.warning('入库必须填写托盘码');
		if (noMoveTarget(device.preflight))
			return ElMessage.warning('当前没有可用的移库目标，请先腾出空库位后再发起');
		if (device.preflight.needMoveFrontPallet && !device.moveTargetId)
			return ElMessage.warning('请选择浅位托盘的移库目标');
		device.loading = true;
		try {
			const res = await wmsLocationApi.deviceInOut({
				locationId: loc.id,
				direction: device.dir,
				containerCode: device.containerCode || null,
				moveTargetLocationId: device.moveTargetId ?? 0,
			});
			ElMessage.success(res.data?.result?.message || '设备任务已创建');
			device.visible = false;
			drawerVisible.value = false;
			await loadBoard();
		} finally {
			device.loading = false;
		}
	};

	// 默认只显示一个仓库：进入页面先取仓库列表，用首个启用仓库作为默认筛选（重置也回到它）
	onMounted(async () => {
		try {
			const res = await wmsWarehouseApi.getList();
			const list = res.data?.result?.items ?? res.data?.result ?? [];
			const first = list.find((w: any) => w.status === 1) ?? list[0];
			if (first) {
				defaultWarehouseId = first.id;
				queryParams.warehouseId = defaultWarehouseId;
			}
		} catch {
			// 仓库列表拉取失败不阻塞看板（如无权限），退回全量展示
		}
		// 首屏只查一次：赋值不再依赖 watch 触发，避免重复请求
		await loadBoard();
	});
</script>

<style lang="scss" scoped>
	.board-page {
		.board-toolbar {
			display: flex;
			justify-content: space-between;
			align-items: flex-start;
			flex-wrap: wrap;
			gap: 8px;
		}

		.board-form {
			flex: 1 1 640px;
		}

		// 统计条：数字 + 文案的胶囊组，与图例同行右对齐
		.board-meta {
			display: flex;
			justify-content: space-between;
			align-items: center;
			flex-wrap: wrap;
			gap: 8px;
			margin-top: 4px;
			padding-top: 8px;
			border-top: 1px dashed var(--el-border-color-lighter);

			.stats {
				display: flex;
				align-items: center;
				gap: 8px;
				flex-wrap: wrap;
			}

			.stat {
				display: inline-flex;
				align-items: baseline;
				gap: 4px;
				padding: 3px 10px;
				border-radius: 999px;
				background: var(--el-fill-color-light);
				color: var(--el-text-color-secondary);
				font-size: 12px;

				b {
					font-size: 14px;
					color: var(--el-text-color-primary);
					font-weight: 700;
				}

				&.st-used b { color: var(--el-color-warning); }
				&.st-empty b { color: var(--el-color-success); }
				&.st-pallet b { color: var(--el-color-primary); }
				&.st-task b { color: var(--el-color-danger); }
			}

			.legend {
				display: flex;
				align-items: center;
				gap: 14px;
				color: var(--el-text-color-secondary);
				font-size: 12px;
				white-space: nowrap;

				.lg-item {
					display: inline-flex;
					align-items: center;
					gap: 4px;
				}
			}
		}

		.board-card {
			margin-top: 5px;
			overflow: auto;
		}

		// 巷道区块
		.rack-section {
			margin-bottom: 14px;

			&:last-child {
				margin-bottom: 2px;
			}
		}

		.rack-wrap {
			display: flex;
			align-items: stretch;
			gap: 8px;
			overflow-x: auto;
			padding-bottom: 2px;
		}

		.rack-grid {
			display: inline-flex;
			flex-direction: column;
			gap: 4px;
		}

		// 列头 / 行头宽度固定，保证磁贴严格对齐
		.col-head,
		.rack-row {
			display: flex;
			align-items: center;
			gap: 4px;
		}

		.corner,
		.row-no {
			flex: 0 0 40px;
		}

		.corner {
			text-align: right;
			padding-right: 4px;
			font-size: 10px;
			color: var(--el-text-color-placeholder);
			letter-spacing: -0.5px;
		}

		// 列号：小圆角标签，和行号呼应
		.col-no {
			flex: 0 0 46px;
			height: 16px;
			line-height: 16px;
			text-align: center;
			font-size: 10px;
			color: var(--el-text-color-secondary);
			background: var(--el-fill-color-light);
			border-radius: 3px;
		}

		.row-no {
			text-align: right;
			padding-right: 4px;
			font-size: 10px;
			color: var(--el-text-color-secondary);
		}

		.rack-cell {
			display: flex;
			flex: none;
			gap: 6px;
		}

		// 竖向巷道带：上入口、下出口，中间竖排巷道名（对齐参考图的巷道标识）
		.aisle-lane {
			flex: 0 0 26px;
			min-height: 60px;
			display: flex;
			flex-direction: column;
			align-items: center;
			justify-content: space-between;
			gap: 2px;
			padding: 2px 0;
			border-radius: 4px;
			background: var(--el-fill-color-light);
			border: 1px dashed var(--el-border-color);
			color: var(--el-text-color-secondary);
			font-size: 10px;
			overflow: hidden;

			.lane-cap {
				flex: none;
				writing-mode: vertical-rl;
				letter-spacing: 1px;
				color: var(--el-text-color-placeholder);
				font-size: 9px;
			}

			.lane-name {
				flex: 1 1 auto;
				writing-mode: vertical-rl;
				text-orientation: upright;
				letter-spacing: 2px;
				font-size: 11px;
				font-weight: 600;
				color: var(--el-color-primary);
				overflow: hidden;
				text-overflow: ellipsis;
				white-space: nowrap;
			}

			.lane-meta {
				flex: none;
				writing-mode: vertical-rl;
				font-size: 9px;
				color: var(--el-text-color-placeholder);
			}
		}

		// 库位磁贴：编码 + 托盘 + 装载量 + 任务状态（行业惯例四要素）
		.loc-tile {
			position: relative;
			width: 96px;
			height: 84px;
			flex: none;
			display: flex;
			flex-direction: column;
			justify-content: space-between;
			padding: 5px 7px 6px;
			border: 1px solid var(--el-border-color-lighter);
			border-radius: 5px;
			background: var(--el-bg-color);
			cursor: pointer;
			overflow: hidden;
			transition: box-shadow 0.15s, border-color 0.15s, transform 0.15s;

			&:hover {
				transform: translateY(-1px);
				box-shadow: 0 2px 8px rgb(0 0 0 / 12%);
				border-color: var(--el-color-primary-light-5);
			}

			// 头部：状态点 + 库位编码
			.tile-head {
				display: flex;
				align-items: center;
				gap: 4px;
				height: 14px;

				.tile-dot {
					flex: none;
					width: 6px;
					height: 6px;
					border-radius: 50%;
				}

				.tile-code {
					flex: 1 1 auto;
					min-width: 0;
					font-size: 12px;
					font-weight: 600;
					line-height: 14px;
					color: var(--el-text-color-primary);
					white-space: nowrap;
					overflow: hidden;
					text-overflow: ellipsis;
				}

				// OPC 与台账不一致的提示角标
				.tile-warn {
					flex: none;
					width: 12px;
					height: 12px;
					line-height: 12px;
					border-radius: 50%;
					background: var(--el-color-danger);
					color: #fff;
					font-size: 9px;
					font-style: normal;
					text-align: center;
				}
			}

			// 中部：托盘图形（有托盘才显示）+ 大号装载量
			.tile-main {
				display: flex;
				align-items: center;
				gap: 6px;
				height: 32px;
				overflow: hidden;

				.tile-pallet {
					flex: none;
					width: 26px;
					height: 22px;
					color: var(--el-color-primary-light-5);
				}

				.tile-qty {
					display: flex;
					align-items: baseline;
					gap: 2px;
					min-width: 0;
					overflow: hidden;

					b {
						font-size: 17px;
						line-height: 1;
						font-weight: 700;
						color: var(--el-text-color-primary);
					}

					.tile-cap {
						font-style: normal;
						font-size: 10px;
						color: var(--el-text-color-secondary);
					}
				}

				.tile-empty {
					font-size: 11px;
					color: var(--el-text-color-placeholder);
				}
			}

			// 底部：物料种数 + 托盘码
			.tile-foot {
				display: flex;
				justify-content: space-between;
				align-items: center;
				gap: 4px;
				height: 12px;
				font-size: 10px;
				color: var(--el-text-color-secondary);

				span {
					overflow: hidden;
					white-space: nowrap;
					text-overflow: ellipsis;
				}

				.tile-pallet-code {
					max-width: 58px;
					text-align: right;
					color: var(--el-text-color-placeholder);
				}
			}

			// 任务状态条：待处理/执行中/设备完成/重新执行，颜色区分
			.tile-task {
				position: absolute;
				left: 0;
				right: 0;
				bottom: 0;
				height: 15px;
				line-height: 15px;
				text-align: center;
				font-size: 9px;
				color: #fff;
				background: #e6a23c;
				white-space: nowrap;
				overflow: hidden;
				text-overflow: ellipsis;

				&.is-running { background: #409eff; }
				&.is-done { background: #67c23a; }
				&.is-retry { background: #f56c6c; }
			}

			// 装载进度：底部细线；有任务条时上移，避免被盖住
			.tile-load {
				position: absolute;
				left: 0;
				bottom: 0;
				height: 3px;
				background: color-mix(in srgb, var(--el-color-success) 70%, transparent);
			}

			// 有任务条时给底部留出 20px，避免任务条压住托盘码
			&.has-task {
				padding-bottom: 20px;
			}

			&.has-task .tile-load {
				bottom: 18px;
			}

			// 状态配色：底色浅、状态点亮
			&.is-empty {
				background: #f5fbf5;
				border-color: #dcefdc;
				.tile-dot { background: #67c23a; }
			}

			// 空托（有托无货）：紫色系，与空位浅绿明显区分
			&.is-idle-pallet {
				background: #f7f4ff;
				border-color: #e6ddf9;
				.tile-dot { background: #8e6bd6; }
			}

			&.is-used {
				background: #fffbf1;
				border-color: #f5e6c6;
				.tile-dot { background: #e6a23c; }
				.tile-load { background: #e6a23c; }
			}

			&.is-full {
				background: #fff4f4;
				border-color: #f6d7d7;
				.tile-dot { background: #f56c6c; }
				.tile-load { background: #f56c6c; }
			}

			&.is-task {
				background: #f2f8ff;
				border-color: #cfe4ff;
				.tile-dot { background: #409eff; }
			}

			&.is-off {
				background: #f7f8fa;
				border-color: #e6e8eb;
				opacity: 0.85;
				.tile-dot { background: #c0c4cc; }
				.tile-pallet { color: #c0c4cc; }
			}

			// 无库位的占位格：虚线留白，保持行列对齐
			&.is-void {
				border-style: dashed;
				background: transparent;
				opacity: 0.45;
				cursor: default;

				&:hover {
					transform: none;
					box-shadow: none;
					border-color: var(--el-border-color-lighter);
				}
			}

			// 当前选中：橙色描边 + 外发光
			&.is-active {
				border-color: var(--el-color-warning);
				box-shadow: 0 0 0 2px color-mix(in srgb, var(--el-color-warning) 28%, transparent);
			}
		}

	}

	// 图例圆点（与卡片状态同色）
	.dot {
		width: 10px;
		height: 10px;
		border-radius: 50%;
		display: inline-block;

		&.is-empty { background: var(--el-color-success); }
		&.is-idle-pallet { background: #8e6bd6; }
		&.is-used { background: var(--el-color-warning); }
		&.is-full { background: var(--el-color-danger); }
		&.is-task { background: var(--el-color-primary); }
		&.is-off { background: var(--el-color-info); }
	}

	.sec-title {
		margin: 14px 0 8px;
		font-size: 13px;
		font-weight: 600;
		color: var(--el-text-color-primary);
	}

	.running-tip {
		margin-top: 12px;
	}

	.op-bar {
		margin-top: 14px;
		display: flex;
		flex-wrap: wrap;
		gap: 8px;

		:deep(.el-button + .el-button) {
			margin-left: 0;
		}
	}

	.op-tip {
		margin-top: 8px;
		font-size: 12px;
		color: var(--el-color-warning);
	}

	// 弹窗/抽屉内的小标题与提示
	.dialog-head-tip {
		display: flex;
		align-items: center;
		gap: 8px;
		flex-wrap: wrap;
		padding: 8px 12px;
		border-radius: 6px;
		background: var(--el-fill-color-lighter);

		.loc-code {
			font-weight: 600;
			color: var(--el-text-color-primary);
		}

		.muted {
			color: var(--el-text-color-secondary);
			font-size: 12px;
		}
	}

	.form-tip {
		font-size: 12px;
		color: var(--el-text-color-secondary);
		line-height: 1.5;
	}

	// 出入库多行物料编辑器（表头 + 行：物料/批次/数量/上限 对齐）
	.detail-editor {
		width: 100%;
		display: flex;
		flex-direction: column;
		gap: 8px;
		padding: 10px;
		border: 1px solid var(--el-border-color-lighter);
		border-radius: 8px;
		background: var(--el-fill-color-lighter);

		.detail-head,
		.detail-row {
			display: flex;
			align-items: center;
			gap: 6px;
		}

		.detail-head {
			padding: 0 6px;
			font-size: 12px;
			color: var(--el-text-color-secondary);
		}

		.dr-sku { flex: 1 1 auto; min-width: 0; }
		.dr-batch { flex: 0 0 140px; }
		.dr-qty { flex: 0 0 120px; }
		.dr-limit { flex: 0 0 88px; text-align: right; font-size: 12px; color: var(--el-text-color-secondary); }
		.dr-op { flex: 0 0 32px; }

		.detail-row {
			padding: 6px;
			border-radius: 6px;
			background: var(--el-bg-color);
			border: 1px solid var(--el-border-color-lighter);

			// 入库行：物料由通用多选弹窗添加，行内只读展示（编码 名称）
			.dr-sku-text {
				display: flex;
				align-items: center;
				height: 32px;
				padding: 0 10px;
				border: 1px solid var(--el-border-color);
				border-radius: var(--el-border-radius);
				background: var(--el-fill-color-light);

				.sku-name {
					white-space: nowrap;
					overflow: hidden;
					text-overflow: ellipsis;
					font-size: 13px;
					color: var(--el-text-color-primary);
				}
			}
		}

		.detail-actions {
			display: flex;
			align-items: center;
			justify-content: space-between;
			gap: 8px;
			flex-wrap: wrap;

			.right {
				display: inline-flex;
				align-items: baseline;
				gap: 4px;
				font-size: 12px;
				color: var(--el-text-color-secondary);

				b {
					font-size: 14px;
					color: var(--el-color-primary);
				}
			}
		}

		.empty-tip {
			padding: 10px 6px;
			text-align: center;
			font-size: 12px;
			color: var(--el-text-color-secondary);
			border: 1px dashed var(--el-border-color);
			border-radius: 6px;
			background: var(--el-bg-color);
		}
	}

	.mt-3 {
		margin-top: 12px;
	}

	.ml-2 {
		margin-left: 8px;
	}

	.muted {
		color: var(--el-text-color-secondary);
		font-size: 12px;
	}
</style>

<!-- 弹窗/抽屉是 teleport 到 body 的，scoped 样式选不中，这里用非 scoped 类名统一处理内边距 -->
<style lang="scss">
	.wms-board-dialog {
		.el-dialog__header {
			padding: 16px 20px 10px;
			margin-right: 0;
			border-bottom: 1px solid var(--el-border-color-lighter);
		}

		.el-dialog__body {
			padding: 16px 20px;
		}

		.el-dialog__footer {
			padding: 12px 20px 16px;
			border-top: 1px solid var(--el-border-color-lighter);
		}
	}

	.wms-board-drawer {
		.el-drawer__header {
			padding: 16px 20px 10px;
			margin-bottom: 0;
			border-bottom: 1px solid var(--el-border-color-lighter);
		}

		.el-drawer__body {
			padding: 16px 20px;
		}
	}
</style>
