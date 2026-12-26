<template>
	<div class="copilot" :class="{ 'is-dialog': dialogMode }">
		<header v-if="!dialogMode" class="copilot__bar">
			<div class="copilot__brand">
				<span class="copilot__logo">AI</span>
				<div class="copilot__brand-text">
					<strong>AI Copilot</strong>
					<small>仓储智能助手 · 自然语言查库存 / 要建议 / 审建议</small>
				</div>
			</div>
			<div class="copilot__stats">
				<div class="copilot__chip" :data-state="healthState">
					<i class="copilot__dot"></i><span>AI 服务 {{ healthLabel }}</span>
				</div>
				<div class="copilot__chip">
					<span>数据库</span>
					<i class="copilot__num" :class="healthInfo?.db?.ok ? 'is-ok' : 'is-warn'">{{ healthInfo ? (healthInfo.db?.ok ? '正常' : '异常') : '未知' }}</i>
				</div>
				<div class="copilot__chip">
					<span>Ollama</span>
					<i class="copilot__num" :class="healthInfo?.ollama?.ok ? 'is-ok' : 'is-warn'">{{ healthInfo ? (healthInfo.ollama?.ok ? '就绪' : '异常') : '未知' }}</i>
				</div>
				<div class="copilot__chip">
					<i class="copilot__num">{{ healthInfo?.tools?.length ?? tools.length }}</i><span>可用工具</span>
				</div>
				<el-button size="small" plain :loading="healthLoading" @click="refreshAll">刷新</el-button>
			</div>
		</header>

		<div class="copilot__body">
			<section class="copilot__chat">
				<div class="copilot__chat-head">
					<div class="copilot__chat-title">
						<i class="copilot__title-dot"></i>
						<strong>智能对话</strong>
						<span class="copilot__chat-sub">基于真实仓储数据与只读工具链，回答不编造业务数字</span>
					</div>
					<div class="copilot__chat-actions">
						<el-button size="small" text @click="clearChat">清空对话</el-button>
					</div>
				</div>
				<div class="copilot__auth-scope" data-testid="auth-scope-notice">{{ AUTH_SCOPE_NOTICE }}</div>

				<div ref="messageListRef" class="copilot__messages">
					<div v-for="m in messages" :key="m.id" class="copilot__row" :class="m.role === 'user' ? 'is-user' : 'is-ai'">
						<div class="copilot__avatar">{{ m.role === 'user' ? '我' : 'AI' }}</div>
						<div class="copilot__bubble">
							<div class="copilot__meta">
								<b>{{ m.role === 'user' ? '你' : 'AI Copilot' }}</b>
								<span>{{ m.time }}</span>
							</div>
							<template v-if="m.table">
								<div class="copilot__answer-title">{{ m.table.title }}</div>
								<div class="copilot__table-wrap">
									<table class="copilot__answer-table">
										<thead>
											<tr><th v-for="(h, hi) in m.table.headers" :key="hi" :title="tooltipOf(h)">{{ h }}</th></tr>
										</thead>
										<tbody>
											<tr v-for="(row, ri) in m.table.rows" :key="ri">
												<td v-for="(cell, ci) in row" :key="ci">{{ cell }}</td>
											</tr>
										</tbody>
									</table>
								</div>
								<div v-if="m.table.footer" class="copilot__answer-footer">{{ m.table.footer }}</div>
							</template>
							<div v-else class="copilot__text" :class="{ 'is-error': m.error }">{{ humanizeAnswer(m.text, m.toolCalls) }}</div>
							<div v-if="m.warnings && m.warnings.length && !m.pending" class="copilot__warnings">
								<div class="copilot__warnings-title">数据提示</div>
								<div v-for="(w, wi) in m.warnings" :key="wi" class="copilot__warning-item">⚠ {{ w }}</div>
							</div>
							<div v-if="m.blockingExcluded && m.blockingExcluded.length && !m.pending" class="copilot__blocked">
								<div class="copilot__blocked-title">已阻断的波次（未进入建议中心，不可审批执行）</div>
								<div v-for="(b, bi) in m.blockingExcluded" :key="bi" class="copilot__blocked-item">
									<div class="copilot__blocked-head">波次 #{{ (b.waves || []).join('、#') }} 已阻断</div>
									<div v-for="(r, ri) in (b.reason || [])" :key="ri" class="copilot__blocked-reason">原因：{{ r }}</div>
									<div v-if="b.notice" class="copilot__blocked-notice">{{ b.notice }}</div>
									<button type="button" class="copilot__blocked-retry" :disabled="sending" @click="askAboutBlocking(b)">按此原因重新提问</button>
									<button type="button" class="copilot__blocked-retry" @click="openCalibrationSop()">标定引导 SOP</button>
								</div>
							</div>
							<div v-if="m.decisionGuard && m.decisionGuard.asrsBlockingNotice && !m.pending" class="copilot__blocked">
								<div class="copilot__blocked-title">多层立库未标定/阻断（fail-closed，未进入建议中心，不可审批执行）</div>
								<div class="copilot__blocked-item">
									<div class="copilot__blocked-head">AS/RS 垂直代价未标定</div>
									<div class="copilot__blocked-reason">{{ m.decisionGuard.asrsBlockingNotice }}</div>
								</div>
							</div>
							<div v-if="m.decisionGuard && (m.decisionGuard.degradationNotice || m.decisionGuard.intervalNotice || m.decisionGuard.globalDecisionNotice || m.decisionGuard.assumptionNotice || m.decisionGuard.autoNotice || m.decisionGuard.savingsNotice || m.decisionGuard.syntheticNotice || m.decisionGuard.reslotNotice) && !m.pending" class="copilot__decision-guard">
								<div class="copilot__decision-guard-title">决策护栏（数据契约强制，不可忽略）</div>
								<div v-if="m.decisionGuard.degradationNotice" class="copilot__decision-guard-item is-degraded">{{ m.decisionGuard.degradationNotice }}</div>
								<div v-if="m.decisionGuard.intervalNotice" class="copilot__decision-guard-item is-degraded">{{ m.decisionGuard.intervalNotice }}</div>
								<div v-if="m.decisionGuard.globalDecisionNotice" class="copilot__decision-guard-item is-degraded">{{ m.decisionGuard.globalDecisionNotice }}</div>
								<div v-if="m.decisionGuard.assumptionNotice" class="copilot__decision-guard-item is-assumption">{{ m.decisionGuard.assumptionNotice }}</div>
								<div v-if="m.decisionGuard.savingsNotice" class="copilot__decision-guard-item is-degraded">{{ m.decisionGuard.savingsNotice }}</div>
								<div v-if="m.decisionGuard.reslotNotice" class="copilot__decision-guard-item is-degraded">{{ m.decisionGuard.reslotNotice }}</div>
								<div v-if="m.decisionGuard.autoNotice" class="copilot__decision-guard-item is-auto">{{ m.decisionGuard.autoNotice }}</div>
								<div v-if="m.decisionGuard.syntheticNotice" class="copilot__decision-guard-item is-assumption">{{ m.decisionGuard.syntheticNotice }}</div>
							</div>
							<div v-if="m.pending" class="copilot__thinking"><i></i><i></i><i></i> {{ m.stageText || '正在理解您的问题…' }}</div>
							<div v-if="m.toolCalls.length && !m.pending && !m.error" class="copilot__tools-min">
								<i></i>已核对 {{ m.toolCalls.length }} 项真实数据
							</div>
						</div>
					</div>
				</div>

				<div class="copilot__composer">
					<div class="copilot__quick">
						<span class="copilot__quick-label">快捷提问</span>
						<button
							v-for="q in quickQuestions"
							:key="q"
							class="copilot__quick-chip"
							type="button"
							:disabled="sending"
							@click="sendMessage(q)"
						>
							{{ q }}
						</button>
					</div>
					<div class="copilot__input-box">
						<div class="copilot__input-head">
							<span><i></i>指令输入</span>
							<em>本地模型 · 数据不出内网</em>
						</div>
						<el-input
							v-model="inputText"
							type="textarea"
							:autosize="{ minRows: 2, maxRows: 6 }"
							resize="none"
							placeholder="输入你的仓储问题，例如：当前库存数量是多少？"
							:disabled="sending"
							@keydown.enter="onEnter"
						/>
						<div class="copilot__composer-foot">
							<span>
								Enter 发送 · Shift + Enter 换行<template v-if="sending"> · 本地模型推理可能需要十几秒，请稍候</template>
							</span>
							<el-button type="primary" :loading="sending" :disabled="!inputText.trim() || sending" @click="sendMessage()">发送</el-button>
						</div>
					</div>
				</div>
			</section>

			<aside class="copilot__side">
				<div class="copilot__tabs">
					<button type="button" :class="{ 'is-active': activeSideTab === 'suggestions' }" @click="activeSideTab = 'suggestions'">
						建议中心 <em>{{ suggestions.length }}</em>
					</button>
					<button type="button" :class="{ 'is-active': activeSideTab === 'operations' }" @click="switchToOperations">
						操作日志 <em>{{ operationLog.length }}</em>
					</button>
				</div>

				<div v-if="activeSideTab === 'suggestions'" class="copilot__side-body">
					<div class="copilot__side-toolbar">
						<el-select v-model="statusFilter" size="small" placeholder="待审批" style="width: 112px" @change="loadSuggestions(true)">
							<el-option v-for="o in statusOptions" :key="o.value" :label="o.label" :value="o.value" />
						</el-select>
						<el-select v-model="typeFilter" size="small" placeholder="全部类型" style="width: 142px" @change="loadSuggestions(true)">
							<el-option v-for="o in typeOptions" :key="o.value" :label="o.label" :value="o.value" />
						</el-select>
						<span class="copilot__toolbar-count">共 {{ suggestions.length }} 条</span>
						<el-button size="small" text :loading="suggestionLoading" @click="loadSuggestions(true)">刷新</el-button>
					</div>

					<div v-if="suggestionLoading && !suggestions.length" class="copilot__empty">正在加载建议…</div>
					<div v-else-if="!suggestions.length" class="copilot__empty">
						暂无建议记录
						<small>在对话中提出建议类问题后自动生成草稿</small>
					</div>

					<div v-for="group in suggestionGroups" :key="group.type" class="copilot__suggestion copilot__group-card" @click="openGroup(group)">
						<div class="copilot__suggestion-head">
							<div class="copilot__suggestion-top">
								<b>{{ group.label }}</b>
								<span class="copilot__group-count">{{ group.count }} 条</span>
								<span v-if="group.pending" class="copilot__group-pending">{{ group.pending }} 待处理</span>
								<span class="copilot__status" :data-status="group.latest.status">{{ statusLabel(group.latest.status) }}</span>
							</div>
							<p class="copilot__suggestion-sum">{{ summaryOf(group.latest) }}</p>
							<div class="copilot__suggestion-meta">
								<span>最近 {{ formatTime(group.latest.created_at) }}</span>
								<span class="copilot__group-open">查看详情 ▸</span>
							</div>
						</div>
					</div>
				</div>

					<div v-else class="copilot__side-body">
					<div class="copilot__side-toolbar">
						<span class="copilot__toolbar-count">共 {{ operationLog.length }} 条操作</span>
						<el-button size="small" text :loading="operationLogLoading" @click="loadOperationLog(true)">刷新</el-button>
					</div>
					<div v-if="operationLogLoading && !operationLog.length" class="copilot__empty">正在加载操作日志…</div>
					<div v-else-if="!operationLog.length" class="copilot__empty">
						暂无操作记录
						<small>点击建议的「确认执行」成功后，操作会记录在这里</small>
					</div>
					<div v-for="(op, i) in operationLog" :key="op.log_id ?? i" class="copilot__op-card">
						<div class="copilot__op-top">
							<b>{{ op.title }}</b>
							<span class="copilot__op-ok">执行成功</span>
						</div>
						<div class="copilot__op-line"><span>业务单号</span><em>{{ op.no }}</em></div>
						<div class="copilot__op-line"><span>操作类型</span><em>{{ op.suggestionLabel }}</em></div>
						<div class="copilot__op-line"><span>操作人</span><em>{{ actorLabel(op.actor) }}</em></div>
						<div class="copilot__op-line"><span>时间</span><em>{{ op.time }}</em></div>
						<div v-if="op.message" class="copilot__op-line"><span>说明</span><em>{{ op.message }}</em></div>
					</div>
				</div>

			</aside>
		</div>

		<!-- 建议中心：同类记录用原来的表格窗体展示，同物料跨仓库明确显示仓库 -->
		<el-dialog v-model="groupVisible" :title="`${groupTitle} · ${groupRows.length} 条`" width="1100px" append-to-body class="copilot__group-dialog" modal-class="copilot__dialog-mask" destroy-on-close>
			<template #header>
				<div class="copilot__dialog-head">
					<div class="copilot__dialog-mark">≡</div>
					<div class="copilot__dialog-heading">
						<div class="copilot__dialog-title">{{ groupTitle }}</div>
						<div class="copilot__dialog-sub">同类建议共 {{ groupRows.length }} 条 · 同一物料跨仓库会分别显示仓库 · 点击任意一条查看详情与审批留痕</div>
					</div>
				</div>
			</template>
			<el-table :data="groupRows" border size="small" max-height="520" @row-click="openSuggestionDetail">
				<el-table-column label="业务对象" min-width="240" show-overflow-tooltip>
					<template #default="scope">{{ suggestionBusinessTitle(scope.row) }}</template>
				</el-table-column>
				<el-table-column label="编号" width="90" align="center">
					<template #default="scope">#{{ scope.row.id }}</template>
				</el-table-column>
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><span class="copilot__status" :data-status="scope.row.status">{{ statusLabel(scope.row.status) }}</span></template>
				</el-table-column>
				<el-table-column label="摘要" min-width="280" show-overflow-tooltip>
					<template #default="scope">{{ summaryOf(scope.row) }}</template>
				</el-table-column>
				<el-table-column label="生成时间" width="160" align="center" show-overflow-tooltip>
					<template #default="scope">{{ formatTime(scope.row.created_at) }}</template>
				</el-table-column>
				<el-table-column label="操作" width="180" fixed="right" align="center">
					<template #default="scope">
						<span class="copilot__ops-buttons">
							<el-button v-if="scope.row.status === 'pending'" link type="primary" :loading="busyIds.includes(scope.row.id)" @click.stop="approve(scope.row)">批准</el-button>
							<el-button v-if="scope.row.status === 'pending'" link type="danger" @click.stop="reject(scope.row)">驳回</el-button>
							<el-button link type="primary" @click.stop="openSuggestionDetail(scope.row)">详情</el-button>
						</span>
					</template>
				</el-table-column>
			</el-table>
		</el-dialog>

		<el-dialog v-model="detailVisible" :title="detailTitle" width="820px" append-to-body class="copilot__detail-dialog" modal-class="copilot__dialog-mask" destroy-on-close @closed="onDetailClosed">
			<template #header>
				<div class="copilot__dialog-head">
					<div class="copilot__dialog-mark">✦</div>
					<div class="copilot__dialog-heading">
						<div class="copilot__dialog-title">{{ detailTitle }}</div>
						<div class="copilot__dialog-sub">建议详情与审批留痕</div>
					</div>
				</div>
			</template>
			<div v-if="detailLoading" class="copilot__empty">正在加载详情与审批日志…</div>
			<template v-else>
				<div class="copilot__detail-form">
					<section class="copilot__detail-section">
						<div class="copilot__detail-title">建议内容</div>
						<template v-if="humanDetail.rows.length">
							<div class="copilot__human">
								<template v-for="(r, i) in humanDetail.rows">
									<div v-if="r.groupHeader" :key="i" class="copilot__human-group">{{ r.label }}</div>
									<div v-else :key="i" class="copilot__human-row" :class="{ 'is-strong': r.strong }">
										<span class="copilot__human-label">{{ r.label }}</span>
										<span class="copilot__human-value">{{ r.value }}</span>
									</div>
								</template>
							</div>
							<div v-if="humanDetail.warnings.length" class="copilot__human-warn">
								<div v-for="(w, i) in humanDetail.warnings" :key="i">⚠ {{ w }}</div>
							</div>
						</template>
						<div v-else class="copilot__empty">该建议暂无可展示的内容</div>
					</section>

					<section class="copilot__detail-section">
						<div class="copilot__detail-title">审批日志 <span>{{ approvalLog.length }} 条</span><span v-if="healthInfo?.execution_mode === 'audit_only'" class="copilot__audit-only-note" data-testid="audit-only-notice">{{ AUDIT_ONLY_NOTICE }}</span></div>
						<div v-if="!approvalLog.length" class="copilot__empty">暂无审批日志</div>
						<div v-else class="copilot__timeline">
							<div v-for="(l, i) in approvalLog" :key="i" class="copilot__log">
								<div class="copilot__log-dot"></div>
								<div class="copilot__log-top">
									<b>{{ logActionLabel(l) }}</b>
									<span v-if="(l.from_status || l.from) && (l.to_status || l.to)">{{ statusLabel(l.from_status || l.from) }} → {{ statusLabel(l.to_status || l.to) }}</span>
								</div>
								<div class="copilot__log-meta">{{ actorLabel(l.actor || l.approver) }} · {{ formatTime(l.created_at || l.timestamp) }}</div>
								<small v-if="humanizeLogDetail(l.note || l.reason || l.detail)">{{ humanizeLogDetail(l.note || l.reason || l.detail) }}</small>
							</div>
						</div>
					</section>
				</div>
			</template>
			<template #footer>
				<div class="copilot__dialog-footer">
					<el-button @click="detailVisible = false">关闭</el-button>
					<template v-if="detailRow">
						<el-button v-if="canShowTrace(detailRow)" size="small" text type="primary" @click="viewTrace(detailRow)">执行留痕</el-button>
						<el-button v-if="canShowExecute(detailRow)" type="primary" plain :loading="isBusy(detailRow.id)" @click="confirmExecute(detailRow)">确认执行</el-button>
						<template v-if="detailRow.status === 'pending'">
							<el-button type="success" plain :loading="isBusy(detailRow.id)" @click="approve(detailRow)">批准</el-button>
							<el-button type="danger" plain :disabled="isBusy(detailRow.id)" @click="reject(detailRow)">驳回</el-button>
						</template>
						<el-button v-if="detailRow.status === 'approved'" type="danger" plain :loading="isBusy(detailRow.id)" @click="cancelApproval(detailRow)">撤销审批</el-button>
						<el-button v-if="detailRow.status === 'failed'" type="primary" plain :loading="isBusy(detailRow.id)" @click="retryExecution(detailRow)">失败重试</el-button>
						<el-button v-if="detailRow.status === 'executed' || detailRow.status === 'failed'" type="warning" plain :loading="isBusy(detailRow.id)" @click="rollback(detailRow)">执行后回滚</el-button>
					</template>
				</div>
			</template>
		</el-dialog>

		<el-dialog
			v-model="traceVisible"
			:title="traceSuggestionId ? `执行留痕 · 建议 #${traceSuggestionId}` : '执行留痕'"
			width="560px"
			append-to-body
			class="copilot__trace-dialog"
			destroy-on-close
		>
			<div v-if="traceLoading" class="copilot__empty">正在加载执行留痕…</div>
			<template v-else>
				<div v-if="traceError" class="copilot__trace-error">{{ traceError }}</div>
				<div v-if="!humanTraces.length" class="copilot__empty copilot__trace-empty">
					该建议尚未执行，暂无执行记录
					<small>只有点击「确认执行」成功后，才会在这里留下记录</small>
				</div>
				<div v-for="(t, i) in humanTraces" :key="i" class="copilot__trace-card">
					<div class="copilot__trace-card-top">
						<b>{{ t.title }}</b>
						<span class="copilot__trace-ok">执行成功</span>
					</div>
					<div class="copilot__trace-line"><span>业务单号</span><em>{{ t.no }}</em></div>
					<div class="copilot__trace-line"><span>执行人</span><em>{{ actorLabel(t.actor) }}</em></div>
					<div class="copilot__trace-line"><span>时间</span><em>{{ t.time }}</em></div>
					<div v-if="t.extra" class="copilot__trace-line"><span>说明</span><em>{{ t.extra }}</em></div>
				</div>

				<div v-if="chainView" class="copilot__chain">
					<div class="copilot__chain-title">业务链进度（可在本弹窗继续操作）</div>
					<div class="copilot__chain-steps">
						<span
							v-for="(s, idx) in chainView.defs" :key="s.key"
							class="copilot__chain-step"
							:class="{ 'is-done': chainView.done.includes(s.key), 'is-current': chainView.next && chainView.next.key === s.key }"
						>{{ idx + 1 }}. {{ s.label }}</span>
					</div>
					<div class="copilot__chain-next">
						<template v-if="chainView.next">
							<div class="copilot__chain-hint">{{ chainView.next.hint }}</div>
							<el-button type="primary" size="small" :loading="nextStepLoading" @click="openNextStep">
								下一步：{{ chainView.next.label }}
							</el-button>
						</template>
						<div v-else class="copilot__chain-done">业务链已走完，相关单据已闭环</div>
					</div>
				</div>
			</template>
		</el-dialog>

		<el-dialog
			v-model="nextStepVisible"
			:title="nextStep ? `下一步 · ${nextStep.label}` : '下一步'"
			width="620px"
			append-to-body
			class="copilot__next-step-dialog"
			destroy-on-close
		>
			<div v-if="nextStepLoading" class="copilot__empty">正在加载单据明细…</div>
			<template v-else>
				<div class="copilot__next-tip">{{ nextStepHint }}</div>

				<template v-if="nextStep && nextStep.input === 'pick'">
					<div class="copilot__next-line">
						<span>拣货员</span>
						<el-input v-model="nextForm.pickerUserName" size="small" style="width: 180px" placeholder="拣货员姓名" />
					</div>
					<div v-for="row in nextRows" :key="row.id" class="copilot__next-line">
						<span>{{ row.skuName || row.skuCode || ('明细 ' + row.id) }}</span>
						<span class="copilot__next-qty">应拣 {{ row.expectQty }}</span>
						<el-input-number v-model="row.actualQty" size="small" :min="0" :max="Number(row.expectQty) || undefined" :precision="0" />
					</div>
					<div class="copilot__next-line">
						<el-checkbox v-model="nextForm.finish">缺货短拣，剩余不再拣</el-checkbox>
					</div>
				</template>

				<template v-else-if="nextStep && nextStep.input === 'recheckStart'">
					<div class="copilot__next-line">
						<span>复核员</span>
						<el-input v-model="nextForm.checkerUserName" size="small" style="width: 180px" placeholder="复核员姓名" />
					</div>
				</template>

				<template v-else-if="nextStep && nextStep.input === 'recheckQty'">
					<div v-for="row in nextRows" :key="row.id" class="copilot__next-line">
						<span>{{ row.skuName || row.skuCode || ('明细 ' + row.id) }}</span>
						<span class="copilot__next-qty">已拣 {{ row.pickedQty }}</span>
						<el-input-number v-model="row.recheckQty" size="small" :min="0" :max="Number(row.pickedQty) || undefined" :precision="0" />
					</div>
				</template>

				<template v-else-if="nextStep && nextStep.input === 'package'">
					<div class="copilot__next-line">
						<span>包裹数量</span>
						<el-input-number v-model="nextForm.packageCount" size="small" :min="1" :precision="0" />
					</div>
				</template>

				<template v-else-if="nextStep && nextStep.input === 'ship'">
					<div class="copilot__next-line"><span>复核单</span><em>{{ nextForm.orderNo }}</em></div>
					<div v-if="nextForm.hasDiff" class="copilot__next-warn">存在短拣缺口或复核差异，必须填写原因才能正式出库</div>
					<div class="copilot__next-line">
						<span>差异原因</span>
						<el-input v-model="nextForm.reason" size="small" style="width: 320px" placeholder="如无差异可留空" />
					</div>
				</template>

				<template v-else-if="nextStep && nextStep.input === 'taskStart'">
					<div class="copilot__next-line"><span>任务编号</span><em>{{ nextForm.taskNo }}</em></div>
					<div class="copilot__next-line">
						<span>托盘编码</span>
						<el-input v-model="nextForm.containerCode" size="small" style="width: 220px" placeholder="请输入本次入库托盘编码" />
					</div>
					<div v-if="nextForm.needMovePallet" class="copilot__next-warn">该库位有占用托盘，系统将先自动创建移库前置任务</div>
				</template>

				<template v-else-if="nextStep && nextStep.input === 'inboundReceive'">
					<div class="copilot__next-line">
						<span>收货人</span>
						<el-input v-model="nextForm.receiverUserName" size="small" style="width: 180px" placeholder="收货人姓名" />
					</div>
					<div v-for="row in nextRows" :key="row.id" class="copilot__next-line">
						<span>{{ row.skuName || row.skuCode || ('明细 ' + row.id) }}</span>
						<span class="copilot__next-qty">应收 {{ row.expectQty }}</span>
						<el-input-number v-model="row.actualQty" size="small" :min="0" :precision="0" />
					</div>
				</template>

				<template v-else-if="nextStep && nextStep.input === 'qcSubmit'">
					<div v-for="row in nextRows" :key="row.id" class="copilot__next-line">
						<span>{{ row.skuName || row.skuCode || ('明细 ' + row.id) }}</span>
						<span class="copilot__next-qty">送检 {{ row.expectQty }}</span>
						<el-input-number v-model="row.qualifiedQty" size="small" :min="0" :max="Number(row.expectQty) || undefined" :precision="0" />
					</div>
				</template>

				<template v-else-if="nextStep && nextStep.input === 'checkInput'">
					<div v-for="row in nextRows" :key="row.id" class="copilot__next-line">
						<span>{{ row.skuName || row.skuCode || ('明细 ' + row.id) }}</span>
						<span class="copilot__next-qty">账面 {{ row.bookQty }}</span>
						<el-input-number v-model="row.realQty" size="small" :min="0" :precision="0" />
					</div>
				</template>

				<template v-else-if="nextStep && ['checkStart', 'checkFinish', 'movementAudit', 'putawayIssue', 'qcStart'].includes(nextStep.input)">
					<div class="copilot__next-line"><span>业务单据</span><em>{{ nextForm.docNo || '以当前建议关联的真实单据为准' }}</em></div>
					<div v-if="nextStep.input === 'checkFinish'" class="copilot__next-warn">差异将按实盘数量写回库存，请确认实物已复核</div>
				</template>
			</template>
			<template #footer>
				<el-button size="small" @click="nextStepVisible = false">取消</el-button>
				<el-button size="small" type="primary" :loading="nextStepBusy" @click="submitNextStep">确认并继续</el-button>
			</template>
		</el-dialog>

		<el-dialog
			v-model="approvalVisible"
			:title="`执行前审核 · 建议 #${approvalRow?.id ?? ''}`"
			width="min(680px, 94vw)"
			append-to-body
			class="copilot__approval-dialog"
			destroy-on-close
		>
			<div class="copilot__approval-intro">
				<i></i>
				<div>
					<strong>以下事项需要先审核，才能继续执行</strong>
					<span>可逐条查看详情并直接审核，全部完成后点击「重新执行」自动接续原流程。</span>
				</div>
			</div>
			<div v-if="approvalReasonText" class="copilot__approval-reasons">{{ approvalReasonText }}</div>
			<div class="copilot__approval-list">
				<div v-for="item in approvalItems" :key="item.id || item.label" class="copilot__approval-item">
					<div class="copilot__approval-item-main">
						<div class="copilot__approval-item-top">
							<b>{{ item.label }}</b>
							<span class="copilot__approval-status" :data-ok="item.approved ? 'true' : 'false'">
								{{ item.approved ? '已审核' : (item.statusText || '待审核') }}
							</span>
						</div>
						<div class="copilot__approval-item-meta">
							<span v-if="item.warehouse">{{ item.warehouse }}</span>
							<span>{{ item.reason }}</span>
						</div>
						<div v-if="item.message" class="copilot__approval-item-msg">{{ item.message }}</div>
					</div>
					<div class="copilot__approval-item-actions">
						<el-button size="small" text type="primary" @click="viewApprovalDetail(item)">查看详情</el-button>
						<el-button
							v-if="!item.approved"
							size="small"
							type="success"
							plain
							:loading="approvalBusyIds.includes(item.id)"
							@click="approvePending(item)"
						>
							审核通过
						</el-button>
					</div>
				</div>
			</div>
			<template #footer>
				<el-button @click="approvalVisible = false">稍后处理</el-button>
				<el-button type="primary" :loading="approvalRetrying" @click="retryAfterApproval">重新执行</el-button>
			</template>
		</el-dialog>

		<el-dialog
			v-model="approvalDetailVisible"
			:title="`单据详情 · ${approvalDetailOrder?.label ?? ''}`"
			width="min(560px, 94vw)"
			append-to-body
			class="copilot__approval-detail-dialog"
			destroy-on-close
		>
			<div v-if="approvalDetailLoading" class="copilot__empty">正在加载单据详情…</div>
			<template v-else>
				<div v-if="!approvalDetailRows.length" class="copilot__empty">该单据暂无可展示的业务信息</div>
				<div v-else class="copilot__human">
					<div v-for="(r, i) in approvalDetailRows" :key="i" class="copilot__human-row" :class="{ 'is-strong': r.strong }">
						<span class="copilot__human-label">{{ r.label }}</span>
						<span class="copilot__human-value">{{ r.value }}</span>
					</div>
				</div>
			</template>
		</el-dialog>

		<el-dialog
			v-if="formState"
			v-model="formPreviewVisible"
			:title="`${formState?.mode === 'update' ? '确认修改' : '确认填写'} · ${formState?.title ?? ''}`"
			width="min(640px, 94vw)"
			append-to-body
			class="copilot__form-dialog"
			destroy-on-close
		>
			<div class="copilot__form-tip">{{ formState?.mode === 'update' ? 'AI 已加载现有记录，请修改需要变更的字段后确认。确认前不会写入业务系统。' : 'AI 已根据对话填好以下信息，请核对后再确认。确认前不会写入业务系统。' }}</div>
			<div v-if="formSubmitError" class="copilot__form-error">
				<div class="copilot__form-error-title">系统校验提示</div>
				<div class="copilot__form-error-text">{{ formSubmitError }}</div>
				<div class="copilot__form-error-hint">请根据提示修改上方内容后再次提交，我会继续为您校验。</div>
			</div>
			<div v-if="!formState" class="copilot__empty">表单数据未就绪</div>
			<div v-else class="copilot__form-grid">
				<div
					v-for="f in formState.fields"
					:key="f.key"
					class="copilot__form-field"
					:class="{ 'is-full': f.type === 'detail_list' || (formState.form_key === 'encoding_rule' && f.key === 'SegmentConfig') }"
				>
					<label>
						{{ f.label }}
						<span v-if="f.required" class="copilot__form-req">*</span>
					</label>
					<template v-if="formState.form_key === 'encoding_rule' && f.key === 'SegmentConfig'">
						<div class="copilot__segment-list">
							<div v-for="(seg, si) in encodingSegments" :key="si" class="copilot__segment-row">
								<span class="copilot__segment-index">{{ si + 1 }}</span>
								<el-select v-model="seg.type" size="small" class="copilot__segment-type">
									<el-option v-for="t in ENCODING_SEG_TYPES" :key="t.value" :label="t.label" :value="t.value" />
								</el-select>
								<el-input
									v-if="seg.type === 'FIXED'"
									v-model="seg.value"
									size="small"
									class="copilot__segment-input"
									placeholder="固定文本，如 AI"
								/>
								<el-select
									v-else-if="seg.type === 'DATE'"
									v-model="seg.format"
									size="small"
									filterable
									allow-create
									default-first-option
									class="copilot__segment-input"
									placeholder="日期格式，如 yyyyMMdd"
								>
									<el-option v-for="df in ENCODING_DATE_FORMATS" :key="df" :label="df" :value="df" />
								</el-select>
								<span v-else class="copilot__segment-tip">流水号，位数取「流水位数」</span>
								<span class="copilot__segment-ops">
									<el-button size="small" text :disabled="si === 0" @click="moveEncodingSegment(si, -1)">上移</el-button>
									<el-button size="small" text :disabled="si === encodingSegments.length - 1" @click="moveEncodingSegment(si, 1)">下移</el-button>
									<el-button size="small" text type="danger" :disabled="encodingSegments.length <= ENCODING_SEG_MIN" @click="removeEncodingSegment(si)">删除</el-button>
								</span>
							</div>
							<el-button size="small" text type="primary" :disabled="encodingSegments.length >= ENCODING_SEG_MAX" @click="addEncodingSegment">+ 添加分段</el-button>
							<div class="copilot__segment-hint">各段按顺序用「分隔符号」拼接，最少 2 段、最多 3 段。</div>
						</div>
					</template>
					<template v-else-if="f.type === 'detail_list'">
						<div v-for="(row, ri) in formDetailRows(f)" :key="ri" class="copilot__form-detail-row">
							<template v-for="sub in (f.item_fields || [])">
								<el-select
									:key="sub.key"
									v-if="sub.type === 'lookup' && formLookups[sub.lookup || '']?.length"
									v-model="row[sub.key]"
									filterable
									default-first-option
									size="small"
									class="copilot__form-detail-input"
									:placeholder="`请选择${sub.label}`"
								>
									<el-option v-for="opt in formLookups[sub.lookup || '']" :key="String(opt.value)" :label="opt.label" :value="opt.value" />
								</el-select>
								<el-input-number
									:key="sub.key"
									v-else-if="sub.type === 'number'"
									v-model="row[sub.key]"
									:min="0"
									:precision="2"
									size="small"
									controls-position="right"
									class="copilot__form-detail-input"
								/>
								<el-input v-else :key="sub.key" v-model="row[sub.key]" size="small" class="copilot__form-detail-input" :placeholder="`请输入${sub.label}`" />
							</template>
							<el-button size="small" text type="danger" @click="removeFormDetail(f, ri)">删除</el-button>
						</div>
						<el-button size="small" text type="primary" @click="addFormDetail(f)">+ 添加一行明细</el-button>
					</template>
					<el-select
						v-else-if="f.type === 'lookup' && formLookups[f.lookup || '']?.length"
						v-model="formValues[f.key]"
						filterable
						default-first-option
						size="small"
						style="width:100%"
						:placeholder="`请选择${f.label}`"
					>
						<el-option v-for="opt in formLookups[f.lookup || '']" :key="String(opt.value)" :label="opt.label" :value="opt.value" />
					</el-select>
					<el-select v-else-if="f.type === 'enum' && f.options" v-model="formValues[f.key]" size="small" style="width:100%">
						<el-option v-for="(label, val) in f.options" :key="val" :label="label" :value="val" />
					</el-select>
					<el-switch v-else-if="f.type === 'bool'" v-model="formValues[f.key]" />
					<el-input-number v-else-if="f.type === 'number'" v-model="formValues[f.key]" :min="0" :precision="2" size="small" controls-position="right" style="width:100%" />
					<el-input v-else v-model="formValues[f.key]" size="small" :placeholder="`请输入${f.label}`" />
				</div>
			</div>
			<template #footer>
				<el-button text type="danger" @click="cancelFormFromDialog">取消填表</el-button>
				<el-button @click="formPreviewVisible = false">返回修改</el-button>
				<el-button type="primary" :loading="formSubmitting" @click="confirmFormSubmit">确认提交</el-button>
			</template>
		</el-dialog>

		<!-- 作业动作候选：用户只说动作没说具体单据时，列出真实单据让其选择，避免误操作其它单据 -->
		<el-dialog v-model="actionCandidateVisible" :title="`选择${actionCandidateTitle}单据`" width="820px" append-to-body destroy-on-close>
			<div class="action-candidate-tip">{{ actionCandidateHint }}</div>
			<el-table :data="actionCandidateRows" border size="small" max-height="430" @row-click="chooseActionCandidate">
				<el-table-column type="index" label="序号" width="62" align="center" />
				<el-table-column
					v-for="col in actionCandidateColumns"
					:key="col"
					:prop="col"
					:label="actionCandidateLabels[col] || col"
					min-width="130"
					show-overflow-tooltip
				/>
				<el-table-column label="操作" width="90" fixed="right" align="center">
					<template #default="scope">
						<el-button link type="primary" @click.stop="chooseActionCandidate(scope.row)">选择</el-button>
					</template>
				</el-table-column>
			</el-table>
			<template #footer>
				<el-button @click="actionCandidateVisible = false">取消</el-button>
			</template>
		</el-dialog>

		<!-- 原生业务表单：AI 收集完字段后原样弹出对应业务的 edit*.vue，与手动新增/编辑完全一致。
		     Teleport 到 body 使其 DOM 脱离 .copilot 深色作用域，避免 AI 深色样式污染原生浅色表单。 -->
		<Teleport to="body">
			<component
				v-if="nativeFormComponent"
				:is="nativeFormComponent"
				ref="nativeFormRef"
				:title="nativeFormTitle"
				@handle-query="onNativeFormSaved"
				@handleQuery="onNativeFormSaved"
			/>
		</Teleport>
	</div>
</template>

<script setup lang="ts" name="wmsAiCopilot">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import aiApi, { type AiBlockingExcluded, type AiChatResponse, type AiSuggestion, type AiToolCall, type AiToolMeta, type FormState, type FormFieldDef } from '/@/api/wms/ai';
import mittBus from '/@/utils/mitt';
import request from '/@/utils/request';
import { WMS_ENDPOINTS } from '/@/api/wms/contract.generated';
import {
	wmsWaveApi, wmsPickTaskApi, wmsRecheckOrderApi, wmsTaskApi,
	wmsOutboundOrderApi, wmsRack3DApi, wmsLocationApi, wmsAiExecutionApi,
	wmsWarehouseApi, wmsZoneApi, wmsItemSkuApi, wmsItemCategoryApi,
	wmsAisleApi, wmsContainerApi, wmsBrandApi, wmsMerchantApi, wmsBatchApi, wmsDeviceApi,
	wmsUserSelectApi,
	wmsInboundOrderApi, wmsQcOrderApi, wmsPutawayTaskApi, wmsCheckOrderApi, wmsMovementApi,
} from '/@/api/wms';
import { useWmsCurrentUser } from '../common/wmsCurrentUser';
import { labelOf, tooltipOf, displayValue, SKIP_KEYS, FIELD_LABELS, isTechnicalKey, valueText, humanizeFreeText, humanizeDateTime } from './fieldLabels';
import { getNativeForm, toNativeRow, type NativeFormSpec } from './nativeFormRegistry';
import { getActionForm, type ActionFormSpec } from './actionFormRegistry';
import { AUTH_SCOPE_NOTICE, AUDIT_ONLY_EXECUTED_LABEL, AUDIT_ONLY_NOTICE, deriveDecisionGuard, type DecisionGuard } from '/@/utils/decisionGuard';


function warehouseNamesFromTools(toolCalls: AiToolCall[]): Record<string, string> {
	const map: Record<string, string> = {};
	for (const tc of toolCalls || []) {
		const data: any = tc?.result?.data;
		const rows = Array.isArray(data) ? data : (data && typeof data === 'object' ? [data] : []);
		for (const row of rows) {
			if (row && row.warehouse_code && row.warehouse_name && row.warehouse_code !== row.warehouse_name) {
				map[String(row.warehouse_code)] = String(row.warehouse_name);
			}
		}
	}
	return map;
}


const props = defineProps<{ dialogMode?: boolean }>();
const dialogMode = computed(() => Boolean(props.dialogMode));


type AnswerTable = {
	title: string;
	headers: string[];
	rows: string[][];
	footer: string;
};

type ChatMessage = {
	id: number;
	role: 'user' | 'assistant';
	text: string;
	toolCalls: AiToolCall[];
	table?: AnswerTable | null;
	mode?: string;
	warnings?: string[];
	blockingExcluded?: AiBlockingExcluded[];
	decisionGuard?: DecisionGuard | null;
	time: string;
	pending?: boolean;
	stageText?: string;
	error?: boolean;
};

const APPROVER = 'AI Copilot 测评台';
// 单账号现场：不设复核人，审批人姓名仅作操作人自述留痕、历史可查。
const AI_BASE = ((window as any).__env__ || {}).VITE_AI_API_URL || `${window.location.protocol}//${window.location.hostname}:8100`;


const SUGGESTION_TYPES = new Set([
	'suggest_waves', 'suggest_locations', 'suggest_reslot', 'forecast_demand', 'predict_stockout',
	'suggest_replenishment', 'suggest_transfer', 'forecast_labor', 'detect_anomalies',
	'predict_fulfillment_risk', 'predict_maintenance', 'suggest_pick_path',
	'wms_recommend_putaway', 'wms_recommend_pick', 'suggest_stocktake', 'suggest_movement',
]);

const _DIRECT_EXEC_TYPES = new Set(['suggest_waves', 'suggest_locations', 'suggest_reslot']);


const AI_ORDER_META: Record<string, { executionType: string; title: string }> = {
	forecast_demand: { executionType: 'demand_followup_order', title: '需求预测跟进单' },
	predict_stockout: { executionType: 'stockout_handle_order', title: '缺货预警处理单' },
	suggest_replenishment: { executionType: 'replenishment_order', title: '补货执行单' },
	suggest_transfer: { executionType: 'transfer_handle_order', title: '跨仓调拨处理单' },
	forecast_labor: { executionType: 'labor_plan_order', title: '人力排班跟进单' },
	detect_anomalies: { executionType: 'anomaly_handle_order', title: '异常处理单' },
	predict_fulfillment_risk: { executionType: 'fulfillment_risk_order', title: '履约风险处理单' },
	predict_maintenance: { executionType: 'maintenance_order', title: '设备维护工单' },
	suggest_pick_path: { executionType: 'pick_path_order', title: '拣货路径执行单' },
	wms_recommend_putaway: { executionType: 'putaway_task_created', title: '上架库位执行单' },
	wms_recommend_pick: { executionType: 'pick_task_created', title: '拣货货源执行单' },
	suggest_stocktake: { executionType: 'check_order_created', title: '盘点执行单' },
	suggest_movement: { executionType: 'movement_created', title: '移库执行单' },
};
const TRACE_KEY_PREFIX = 'aiCopilot.executionTrace.';

const quickQuestions = [
	'当前库存数量是多少',
	'最近有哪些异常',
	'预测未来7天需求',
	'货位优化建议',
	'拣货路径建议',
	'生成补货建议',
];

const statusOptions = [
	{ value: '', label: '全部状态' },
	{ value: 'pending', label: '待审批' },
	{ value: 'executed', label: '已执行' },
	{ value: 'failed', label: '执行失败' },
	{ value: 'rejected', label: '已驳回' },
	{ value: 'cancelled', label: '已撤销审批' },
	{ value: 'rolled_back', label: '执行后回滚' },
];

const healthInfo = ref<Record<string, any> | null>(null);
const healthLoading = ref(false);
const inputText = ref('');
const sending = ref(false);
const chatSessionId = ref('');
const messageListRef = ref<HTMLElement | null>(null);

const formSessionId = ref('');
const formState = ref<FormState | null>(null);
const formPreviewVisible = ref(false);
const formSubmitting = ref(false);
const formSubmitError = ref('');
const AI_THINKING_FALLBACK = '我已经收到您的问题，正在继续整理结果，请稍候。';
const formValues = reactive<Record<string, any>>({});

// 原生业务表单复用：AI 收集完数据后弹出对应的业务原生 edit 组件（全字段），
// 由原生组件负责校验与提交；提交成功后回调 handleQuery → 记录 AI 操作留痕。
const nativeFormComponent = ref<any>(null);
const nativeFormRef = ref<any>(null);
const nativeFormKey = ref('');
/** 当前挂载的是作业动作弹窗时记录动作信息，区分于普通 CRUD 表单留痕 */
const activeAction = ref<{ action: string; title: string; row: Record<string, any> } | null>(null);
/** 作业动作候选单据：模糊输入时让客户自己选，禁止 AI 猜单据 */
const actionCandidateVisible = ref(false);
const actionCandidateResolve = ref<ActionResolve | null>(null);
/** 原生表单提交成功回调（由 openNativeForm 注入） */
let nativeFormOnSaved: (() => void) | null = null;

type EncodingSegment = { type: string; value?: string; format?: string };
const ENCODING_SEG_MIN = 2;
const ENCODING_SEG_MAX = 3;
const ENCODING_SEG_TYPES = [
	{ value: 'FIXED', label: '固定文本' },
	{ value: 'DATE', label: '日期' },
	{ value: 'SEQ', label: '流水' },
];
const ENCODING_DATE_FORMATS = ['yyyyMMdd', 'yyyyMMddHHmmss', 'yyMMdd', 'yyyy-MM-dd', 'yyyyMM'];
const encodingSegments = reactive<EncodingSegment[]>([]);

const formLookups = reactive<Record<string, Array<{ value: any; label: string; code?: string }>>>({});
const formLookupsLoaded = ref(false);


const formHints = ref<Array<{ key: string; title: string; hints: string[] }>>([]);
const FORM_GENERIC_RE = /(新建|新增|填写|填一[张个]|建一[张个]|我要建|我要填|录入|登记|创建|预约|修改|更改|改成|改为|编辑|更新|调整为)/;
const ANALYSIS_INTENT_RE = /(建议|推荐|预测|分析|异常|盘点报告|补货方案|库位优化|拣货路径|波次组合)/;

// 流程作业动作：这些是「对已有单据执行动作」，不是填表，优先于填表意图识别。
const ACTION_RE = /(入库单.{0,6}收货|入库收货|收货|开始质检|提交质检|质检提交|质检结果|上架|出库任务|执行出库|下发波次|开始盘点|执行盘点|录入实盘|实盘录入|录入盘点数量|填写实盘)/;
// 前端有「上架任务」这个菜单，单说「新增上架任务」是建单不是作业；此处排除建单/改单语境。
const ACTION_EXCLUDE_RE = /(新增|新建|创建|填写|修改|编辑|更新)/;
function looksLikeActionIntent(text: string): boolean {
	const t = String(text || '');
	if (!ACTION_RE.test(t)) return false;
	return !(ACTION_EXCLUDE_RE.test(t) && !/(执行|开始|确认|提交|下发|收货|实盘)/.test(t));
}

type ActionResolve = {
	ok: boolean; action: string; title: string; entity: string; component: string;
	mode: 'dialog' | 'confirm'; api: string;
	keyword: string; match: 'exact' | 'fuzzy'; hint: string;
	columns: string[]; labels: Record<string, string>; rows: Array<Record<string, any>>; count: number;
	error?: string;
};

const actionCandidateRows = computed(() => actionCandidateResolve.value?.rows ?? []);
const actionCandidateColumns = computed(() => (actionCandidateResolve.value?.columns ?? []).filter((c) => !String(c).match(/^(warehouse_id|inbound_order_id|is_delete)$/i)));
const actionCandidateLabels = computed(() => actionCandidateResolve.value?.labels ?? {});
const actionCandidateTitle = computed(() => actionCandidateResolve.value?.title ?? '');
const actionCandidateHint = computed(() => {
	const r = actionCandidateResolve.value;
	if (!r) return '';
	return `${r.hint}。共找到 ${r.count} 条${r.keyword ? `，定位线索：${r.keyword}` : ''}。`;
});

function looksLikeFormIntent(text: string): boolean {
	const t = String(text || '').trim();
	if (!t) return false;
	if (ANALYSIS_INTENT_RE.test(t) && !/(新建|新增|填写|录入|创建|登记)(一[张个])?(入库单|出库单|物料|仓库|库位|盘点单|移库单|预约单)/.test(t)) {
		return false;
	}
	for (const form of formHints.value) {
		for (const hint of form.hints || []) {
			if (hint && t.includes(hint)) return true;
		}
		if (form.title && t.includes(form.title) && FORM_GENERIC_RE.test(t)) return true;
	}
	return FORM_GENERIC_RE.test(t);
}

async function loadFormHints(silent = true) {
	try {
		const res: any = await aiApi.forms();
		formHints.value = Array.isArray(res?.data?.forms) ? res.data.forms : [];
	} catch {
		if (!silent) ElMessage.warning('表单目录加载失败，已改用通用关键词识别');
	}
}


const suggestions = ref<AiSuggestion[]>([]);
const suggestionLoading = ref(false);
const statusFilter = ref('pending');
const typeFilter = ref('');

// 建议中心三层结构：类型卡（每类一条）→ 同类记录列表 → 单条详情表单弹窗
const groupVisible = ref(false);
const groupRows = ref<AiSuggestion[]>([]);
const groupTitle = ref('');

// 所有建议类型共用的身份显示：把能区分两行的字段全部写出来。
// 单据号/订单号/波次/任务号/盘点单/移库单 + 物料/设备/仓库 + 调拨方向。
const DISPLAY_KEY_LABELS: Record<string, string> = {
	doc_no: '单号', order_no: '订单号', wave_no: '波次号', task_no: '任务号',
	check_no: '盘点单号', biz_no: '业务单号', external_no: '外部单号',
	'单号': '单号', '订单号': '订单号', '波次号': '波次号', '业务单号': '业务单号', '单据编号': '单据编号',
	'出库单号': '出库单号', '入库单号': '入库单号', '移库单号': '移库单号', '盘点单号': '盘点单号', '任务号': '任务号',
	movement_order_id: '移库单号', check_order_id: '盘点单号', task_id: '任务号', pick_task_id: '拣货任务号',
};
const MATERIAL_KEYS = ['物料', '物料名称', 'sku_name', 'sku_code', '物料编码'];
const DEVICE_KEYS = ['设备名称', '设备', 'device_name', 'device_code', '设备编码'];
const WAREHOUSE_KEYS = ['仓库名称', '仓库', 'warehouse_name', 'warehouse_code', '仓库编码'];
function firstIdentityValue(record: any, keys: string[]): string {
	for (const key of keys) {
		const value = record?.[key];
		if (value !== undefined && value !== null && String(value).trim()) return String(value).trim();
	}
	return '';
}
function suggestionBusinessTitle(row: AiSuggestion): string {
	const parsed = parseContent((row as any).content ?? (row as any).content_json);
	const findRec = (node: any, d = 0): any => {
		if (d > 4 || !node || typeof node !== 'object' || Array.isArray(node)) return null;
		for (const k of ['data', 'suggestions', 'rows']) {
			const v = node[k];
			if (Array.isArray(v) && v.length && v[0] && typeof v[0] === 'object') return v[0];
			if (v && typeof v === 'object' && !Array.isArray(v)) {
				const nested = findRec(v, d + 1);
				if (nested) return nested;
			}
		}
		return null;
	};
	const first = findRec(parsed) || {};
	const parts: string[] = [];
	const seen = new Set<string>();
	const add = (label: string, value: string): void => {
		if (!value || seen.has(value)) return;
		seen.add(value);
		parts.push(`${label} ${value}`);
	};
	for (const key of Object.keys(DISPLAY_KEY_LABELS)) add(DISPLAY_KEY_LABELS[key], String(first[key] ?? '').trim());
	add('物料', firstIdentityValue(first, MATERIAL_KEYS));
	add('设备', firstIdentityValue(first, DEVICE_KEYS));
	const source = String(first.source_warehouse ?? '').trim();
	const target = String(first.target_warehouse ?? '').trim();
	if (source || target) add('调拨', `${source || '—'}→${target || '—'}`);
	else add('仓库', firstIdentityValue(first, WAREHOUSE_KEYS));
	return parts.length ? parts.slice(0, 4).join(' · ') : `建议 #${row.id}`;
}

const detailVisible = ref(false);
const detailRow = ref<AiSuggestion | null>(null);
const detailTitle = computed(() => (detailRow.value ? `建议详情 · #${detailRow.value.id} ${typeLabel(detailRow.value.suggestion_type)}` : '建议详情'));

// 同一批业务数据反复问答会生成多条只有时间戳/元信息不同的建议。
// 列表层按稳定业务指纹去重，保留最新一条，避免“点开详情全是重复数据”。
const SUGGESTION_VOLATILE_KEYS = new Set([
	'as_of', 'created_at', 'updated_at', 'timestamp', 'generated_at',
	'algorithm_version', 'params_hash', 'param_fingerprint', 'trace_id', 'run_id',
]);
function stableSuggestionValue(value: any, depth = 0): any {
	if (depth > 8) return '[deep]';
	if (Array.isArray(value)) return value.slice(0, 20).map((v) => stableSuggestionValue(v, depth + 1));
	if (!value || typeof value !== 'object') return value;
	const out: Record<string, any> = {};
	for (const key of Object.keys(value).sort()) {
		if (SUGGESTION_VOLATILE_KEYS.has(key)) continue;
		if (key === 'meta') continue;
		out[key] = stableSuggestionValue(value[key], depth + 1);
	}
	return out;
}
function suggestionSignature(row: AiSuggestion): string {
	const parsed = parseContent(row?.content);
	return JSON.stringify({
		type: String(row?.suggestion_type || ''),
		content: stableSuggestionValue(parsed),
	});
}
// 业务身份签名：同一类建议里，代表同一业务对象的多次快照视为同一条。
// 关键原则：身份只取“业务主体”（物料/设备/单据），绝不取库位/策略/理由等算法输出字段。
// 后台推荐接口的明细用中文字段（物料/设备名称），本地算法用英文字段，二者都要识别。
const IDENTITY_DOC_KEYS = [
	'doc_no', 'order_no', 'wave_no', 'task_no', 'check_no', 'biz_no', 'external_no',
	'单号', '订单号', '波次号', '业务单号', '单据编号',
];
function suggestionIdentity(row: AiSuggestion): string {
	const parsed = parseContent(row?.content);
	// 与后端 identity.py 一致：递归下钻包装层，取内层真实业务记录。
	// 货位优化等工具会嵌套两层 {ok,tool,data:{data:[...]}}，直接取外层 data 会拿不到物料。
	const findFirstRecord = (node: any, depth = 0): any => {
		if (depth > 4 || !node || typeof node !== 'object' || Array.isArray(node)) return null;
		for (const key of ['data', 'suggestions', 'rows']) {
			const arr = node[key];
			if (Array.isArray(arr) && arr.length && arr[0] && typeof arr[0] === 'object') return arr[0];
			if (arr && typeof arr === 'object' && !Array.isArray(arr)) {
				const nested = findFirstRecord(arr, depth + 1);
				if (nested) return nested;
			}
		}
		const hasSubject = IDENTITY_DOC_KEYS.some((k) => node[k] !== undefined && node[k] !== null && String(node[k]).trim())
			|| [['物料', '物料名称', 'sku_name', 'sku_code', '物料编码'], ['设备名称', '设备', 'device_name', 'device_code']]
				.some((grp) => grp.some((k) => node[k] !== undefined && node[k] !== null && String(node[k]).trim()));
		return hasSubject ? node : null;
	};
	const first = findFirstRecord(parsed);
	const identity: Record<string, any> = {};
	if (first) {
		const val = (key: string): string => {
			const v = first[key];
			return v !== undefined && v !== null ? String(v).trim() : '';
		};
		// 单据号优先：同一物料不同单据属于不同业务，不合并。
		for (const key of IDENTITY_DOC_KEYS) {
			const v = val(key);
			if (v) identity[key] = v;
		}
		// 业务主体归一化：中文名称优先于编码/数字 ID。
		// 后台推荐同一物料的多次快照，字段完整度不同（有的带 sku_id，有的只有“物料”），
		// 若把编码和名称都写进身份会导致同一对象身份漂移，因此每组只保留一个规范值。
		// 仓库参与身份：同物料不同仓库保留多行，并在卡片标题中显示仓库。
		const SUBJECT_GROUPS: Array<[string, string[]]> = [
			['物料', ['物料', '物料名称', 'sku_name', 'sku_code', '物料编码']],
			['设备', ['设备名称', '设备', 'device_name', 'device_code', '设备编码']],
			['仓库', ['仓库名称', '仓库', 'warehouse_name', 'warehouse_code', '仓库编码']],
			['类型', ['type', '类型']],
		];
		for (const [canon, candidates] of SUBJECT_GROUPS) {
			for (const key of candidates) {
				const v = val(key);
				if (v) { identity[canon] = v; break; }
			}
		}
	}
	return JSON.stringify({
		type: String(row?.suggestion_type || ''),
		identity,
		// 无业务身份时退回完整内容指纹，避免把不同内容误合并
		fallback: Object.keys(identity).length ? null : stableSuggestionValue(parsed),
	});
}
function rowTime(row: AiSuggestion): number {
	const t = Date.parse(String((row as any)?.created_at || (row as any)?.updated_at || ''));
	return Number.isFinite(t) ? t : 0;
}
function dedupeSuggestions(rows: AiSuggestion[]): AiSuggestion[] {
	// 先按业务身份分组，每组只保留 id 最大（最新）的一条。
	const byIdentity = new Map<string, AiSuggestion>();
	for (const row of rows || []) {
		const sig = suggestionIdentity(row);
		const prev = byIdentity.get(sig);
		if (!prev || row.id > prev.id || (row.id === prev.id && rowTime(row) > rowTime(prev))) {
			byIdentity.set(sig, row);
		}
	}
	// 再用完整内容指纹兜底，去掉身份不同但内容完全一致的情况。
	const seen = new Set<string>();
	const kept: AiSuggestion[] = [];
	for (const row of Array.from(byIdentity.values()).sort((a, b) => b.id - a.id)) {
		const sig = suggestionSignature(row);
		if (seen.has(sig)) continue;
		seen.add(sig);
		kept.push(row);
	}
	return kept;
}

// 历史建议里已经存了重复明细，展示时再做一次稳定去重，避免旧数据继续“刷屏”。
function stableDisplayValue(value: any, depth = 0): any {
	if (depth > 8) return '[deep]';
	if (Array.isArray(value)) return value.map((v) => stableDisplayValue(v, depth + 1));
	if (!value || typeof value !== 'object') return value;
	const out: Record<string, any> = {};
	for (const key of Object.keys(value).sort()) {
		if (SUGGESTION_VOLATILE_KEYS.has(key)) continue;
		if (key === 'meta') continue;
		out[key] = stableDisplayValue(value[key], depth + 1);
	}
	return out;
}
function dedupeDisplayValue(value: any, depth = 0): any {
	if (depth > 8) return value;
	if (Array.isArray(value)) {
		const seen = new Set<string>();
		const out: any[] = [];
		for (const item of value) {
			const normalized = dedupeDisplayValue(item, depth + 1);
			const sig = JSON.stringify(stableDisplayValue(normalized));
			if (seen.has(sig)) continue;
			seen.add(sig);
			out.push(normalized);
		}
		return out;
	}
	if (value && typeof value === 'object') {
		const out: Record<string, any> = {};
		for (const key of Object.keys(value)) out[key] = dedupeDisplayValue(value[key], depth + 1);
		return out;
	}
	return value;
}

const suggestionGroups = computed(() => {
	const map = new Map<string, AiSuggestion[]>();
	for (const row of suggestions.value || []) {
		const type = String(row?.suggestion_type || 'unknown');
		if (!map.has(type)) map.set(type, []);
		map.get(type)!.push(row);
	}
	return Array.from(map, ([type, rows]) => ({
		type,
		label: typeLabel(type),
		rows,
		latest: rows[0],
		count: rows.length,
		pending: rows.filter((r) => r.status === 'pending').length,
	}));
});
const expandedId = ref<number | null>(null);
const activeSideTab = ref<'suggestions' | 'operations'>('suggestions');
const operationLog = ref<any[]>([]);
const operationLogLoading = ref(false);
const detail = ref<any>(null);
const approvalLog = ref<any[]>([]);
const detailLoading = ref(false);
const busyIds = ref<number[]>([]);


const executionTraces = reactive<Record<number, any>>({});
const issueWaveMap = reactive<Record<number, boolean>>({});
const traceVisible = ref(false);
const traceLoading = ref(false);
const traceData = ref<any>(null);
const traceError = ref('');
const traceSuggestionId = ref<number | null>(null);


type ChainInput = 'none' | 'issueSources' | 'pick' | 'confirmPick' | 'recheckStart' | 'recheckQty' | 'package' | 'ship'
	| 'taskStart' | 'taskFinish' | 'putawayIssue' | 'checkStart' | 'checkInput' | 'checkFinish'
	| 'movementAudit' | 'inboundReceive' | 'qcStart' | 'qcSubmit';
type ChainStepDef = { key: string; label: string; hint: string; input: ChainInput };
const CHAIN_DEFS: Record<string, ChainStepDef[]> = {
	wave_created: [
		{ key: 'wave', label: '建波并下发', hint: '已生成出库任务', input: 'none' },
		{ key: 'pick', label: '提交拣货', hint: '录入每行实拣数量', input: 'pick' },
		{ key: 'confirmPick', label: '确认复核包装', hint: '按一任务一单生成复核包装单', input: 'confirmPick' },
		{ key: 'recheckStart', label: '开始复核', hint: '指定复核员并进入复核中', input: 'recheckStart' },
		{ key: 'recheckQty', label: '录入复核数量', hint: '逐行核对实拣数量', input: 'recheckQty' },
		{ key: 'package', label: '录入打包', hint: '填写包裹数量', input: 'package' },
		{ key: 'ship', label: '正式出库', hint: '短拣/复核差异必须填写原因', input: 'ship' },
	],
	location_task_created: [
		{ key: 'create', label: '创建设备任务', hint: '已创建', input: 'none' },
		{ key: 'taskStart', label: '下发任务', hint: '确认托盘编码，必要时自动建前置移库任务', input: 'taskStart' },
		{ key: 'taskFinish', label: '完成任务', hint: '设备执行完成后结算入账', input: 'taskFinish' },
	],
	inbound_order_created: [
		{ key: 'inboundReceive', label: '提交收货', hint: '逐行录入实收数量，合格后生成质检或上架任务', input: 'inboundReceive' },
		{ key: 'qcStart', label: '开始质检', hint: '无质检需求时自动跳过', input: 'qcStart' },
		{ key: 'qcSubmit', label: '提交质检', hint: '合格数量转入上架任务，不合格数量冻结', input: 'qcSubmit' },
	],
	putaway_task_created: [
		{ key: 'inboundReceive', label: '提交收货', hint: '逐行录入实收数量', input: 'inboundReceive' },
		{ key: 'qcStart', label: '开始质检', hint: '需质检时执行', input: 'qcStart' },
		{ key: 'qcSubmit', label: '提交质检', hint: '合格数量转入上架任务', input: 'qcSubmit' },
		{ key: 'putawayIssue', label: '按最终推荐上架', hint: '使用 AI 最终库位分配，生成设备任务', input: 'putawayIssue' },
		{ key: 'taskStart', label: '下发设备任务', hint: '确认托盘编码后下发', input: 'taskStart' },
		{ key: 'taskFinish', label: '完成上架', hint: '设备执行完成后结算入账', input: 'taskFinish' },
	],
	pick_task_created: [
		{ key: 'issueSources', label: '按最终推荐创建出库任务', hint: '使用 AI 最终货源下发，不再选择后台或 AI', input: 'issueSources' },
		{ key: 'pick', label: '提交拣货', hint: '逐行录入实拣数量', input: 'pick' },
		{ key: 'confirmPick', label: '确认复核包装', hint: '按一任务一单生成复核包装单', input: 'confirmPick' },
		{ key: 'recheckStart', label: '开始复核', hint: '指定复核员并进入复核中', input: 'recheckStart' },
		{ key: 'recheckQty', label: '录入复核数量', hint: '逐行核对实拣数量', input: 'recheckQty' },
		{ key: 'package', label: '录入打包', hint: '填写包裹数量', input: 'package' },
		{ key: 'ship', label: '正式出库', hint: '短拣/复核差异必须填写原因', input: 'ship' },
	],
	check_order_created: [
		{ key: 'checkStart', label: '开始盘点', hint: '进入盘点中状态', input: 'checkStart' },
		{ key: 'checkInput', label: '录入实盘数量', hint: '逐行录入实物数量', input: 'checkInput' },
		{ key: 'checkFinish', label: '差异入账完成', hint: '盘盈盘亏写回库存并结案', input: 'checkFinish' },
	],
	movement_created: [
		{ key: 'movementAudit', label: '审核移库单', hint: '审核通过后生成移库设备任务', input: 'movementAudit' },
		{ key: 'taskStart', label: '下发设备任务', hint: '确认托盘编码后下发', input: 'taskStart' },
		{ key: 'taskFinish', label: '完成移库', hint: '设备执行完成后结算入账', input: 'taskFinish' },
	],
};
const CHAIN_PREFIX = 'ai-copilot-chain-';
const chainDone = reactive<Record<number, string[]>>({});
const chainCtx = reactive<Record<number, Record<string, any>>>({});
const nextStepVisible = ref(false);
const nextStep = ref<ChainStepDef | null>(null);
const nextStepLoading = ref(false);
const nextStepBusy = ref(false);
const nextRows = ref<any[]>([]);
const nextForm = reactive<Record<string, any>>({});
const currentUser = useWmsCurrentUser();

const chainView = computed(() => chainFor(traceSuggestionId.value));
const nextStepHint = computed(() => nextStep.value?.hint || '');


const approvalVisible = ref(false);
const approvalRow = ref<AiSuggestion | null>(null);
const approvalItems = ref<PendingApproval[]>([]);
const approvalReasonText = ref('');
const approvalBusyIds = ref<number[]>([]);
const approvalRetrying = ref(false);
const approvalDetailVisible = ref(false);
const approvalDetailOrder = ref<PendingApproval | null>(null);
const approvalDetailLoading = ref(false);
const approvalDetailRows = ref<HumanRow[]>([]);

const tools = ref<AiToolMeta[]>([]);
const toolsLoading = ref(false);

let seq = 1;
let healthTimer: number | null = null;

const nowTime = () => new Date().toLocaleTimeString('zh-CN', { hour12: false });
const welcome = (): ChatMessage => ({
	id: seq++,
	role: 'assistant',
	text: '你好，我是仓储 AI Copilot。\n我可以查询真实库存、分析异常、预测需求，并给出可审批的仓储优化建议。\n点击下方快捷问题，或直接输入你的问题。',
	toolCalls: [],
	time: nowTime(),
});
const messages = ref<ChatMessage[]>([welcome()]);

const healthState = computed<'online' | 'degraded' | 'offline'>(() => {
	const h = healthInfo.value;
	if (!h) return 'offline';
	if (h.status === 'ok' && h.db?.ok && h.ollama?.ok) return 'online';
	return 'degraded';
});
const healthLabel = computed(() => ({ online: '在线', degraded: '降级', offline: '离线' }[healthState.value]));
const _lastMode = computed(() => {
	for (let i = messages.value.length - 1; i >= 0; i--) {
		const m = messages.value[i];
		if (m.role === 'assistant' && m.mode) return m.mode;
	}
	return '';
});

function friendlyError(e: any, fallback: string): string {
	const status = e?.response?.status ?? e?.status;
	const detail = e?.response?.data?.detail || e?.response?.data?.message || e?.detail;
	if (status === 409) {
		const backendDetail = String(detail || '').trim();
		return backendDetail
			? `该建议状态已变化：${backendDetail}。列表已为你刷新，请按最新状态操作`
			: '该建议已被处理过，列表已刷新，请按最新状态操作';
	}
	if (status === 502) return `AI 推理服务暂时不可用（502）${detail ? `：${detail}` : '，请稍后重试'}`;
	if (status === 404) return '当前 AI 服务版本未提供该接口，请确认服务已更新';
	if (status === 422 || status === 400) return `请求参数与当前 AI 服务版本不兼容${detail ? `：${detail}` : ''}`;
	if (status === 408 || e?.code === 'ECONNABORTED' || /timeout/i.test(e?.message || '')) return 'AI 服务响应超时（本地模型推理较慢），请稍后重试';
	if (status && status >= 500) return `AI 服务异常（${status}），请稍后重试`;
	if (!status && detail) return String(detail);
	if (e?.message === 'Network Error' || !status) return '无法连接 AI 服务（8100），请确认服务已启动';
	return detail ? String(detail) : fallback;
}

function scrollToBottom() {
	nextTick(() => {
		const el = messageListRef.value;
		if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
	});
}

async function loadHealth(silent = false) {
	healthLoading.value = true;
	try {
		const res = await aiApi.health();
		healthInfo.value = res.data as Record<string, any>;
	} catch (e: any) {
		healthInfo.value = null;
		if (!silent) ElMessage.error(friendlyError(e, 'AI 服务健康检查失败'));
	} finally {
		healthLoading.value = false;
	}
}

async function loadSuggestions(silent = false) {
	suggestionLoading.value = true;
	try {
		const res = await aiApi.suggestions({
			limit: 50,
			...(statusFilter.value ? { status: statusFilter.value } : {}),
			...(typeFilter.value ? { suggestion_type: typeFilter.value } : {}),
		});
		const items = (res.data as any)?.items;
		suggestions.value = dedupeSuggestions(Array.isArray(items) ? (items as AiSuggestion[]) : []);
		suggestions.value.forEach((s) => {
			if (issueWaveMap[s.id] === undefined) issueWaveMap[s.id] = true;
		});
		hydrateTraces();
	} catch (e: any) {
		suggestions.value = [];
		if (!silent) ElMessage.error(friendlyError(e, '加载建议列表失败'));
	} finally {
		suggestionLoading.value = false;
	}
}

async function loadTools(silent = false) {
	toolsLoading.value = true;
	try {
		const res = await aiApi.tools();
		const items = (res.data as any)?.tools;
		tools.value = Array.isArray(items) ? items : [];
	} catch (e: any) {
		tools.value = [];
		if (!silent) ElMessage.error(friendlyError(e, '加载工具清单失败'));
	} finally {
		toolsLoading.value = false;
	}
}

function refreshAll() {
	void loadHealth();
	void loadSuggestions(true);
	void loadTools(true);
}



const FORM_CANCEL_RE = /^(取消|算了|不填了|不要了|退出|停止|放弃)/;

function resetFormSession() {
	formSessionId.value = '';
	formState.value = null;
	formPreviewVisible.value = false;
	formSubmitting.value = false;
	formSubmitError.value = '';
	Object.keys(formValues).forEach((k) => delete formValues[k]);
	nativeFormComponent.value = null;
	nativeFormRef.value = null;
	nativeFormKey.value = '';
	nativeFormTitle.value = '';
	activeAction.value = null;
	actionCandidateVisible.value = false;
	actionCandidateResolve.value = null;
	nativeFormOnSaved = null;
}

// ============================================================================
// 原生业务表单复用
// ============================================================================

const nativeFormTitle = ref('');

/**
 * 判断是否用原生业务表单承接该 form_key。
 * 有原生 edit 组件且能安全复用时返回 spec，否则返回 null（走 AI 简化表单兜底）。
 */
function resolveNativeSpec(formKey: string, mode?: string): NativeFormSpec | null {
	const spec = getNativeForm(formKey);
	if (!spec) return null;
	// 原生组件只支持新增的（如移库），修改时回退 AI 简化表单，避免弹错语义的弹窗。
	if (mode === 'update' && spec.createOnly) return null;
	return spec;
}

/**
 * 弹出原生业务表单，把 AI 收集结果预填进去。
 * @returns 是否成功发起原生表单（false 表示应回退到 AI 简化表单）
 */
async function openNativeForm(state: FormState, spec: NativeFormSpec): Promise<boolean> {
	// 合并：已有记录全字段作底，AI 本轮收集的字段覆盖（修改模式保留未改字段）
	const merged: Record<string, any> = {
		...(state.values || {}),
		...formValues,
	};
	// 二次兜底：历史 form session / detail_list 里可能残留 lookup 空串，
	// 传给原生数字型下拉会触发后端模型绑定错误，这里直接剔除。
	for (const field of state.fields || []) {
		if ((field.type === 'lookup' || field.type === 'number' || field.type === 'datetime') &&
			(merged[field.key] === '' || merged[field.key] === null)) {
			delete merged[field.key];
		}
	}
	const row = toNativeRow(merged, spec);
	// 原生出库明细用 row.sku.code/name 展示物料，AI 只预填了 skuId；
	// 这里按 lookup 缓存补回展示对象，原生组件提交时会自行剔除，不影响后端。
	if (Array.isArray(row.details)) {
		const skuOptions = formLookups.sku || [];
		for (const detail of row.details) {
			if (!detail || detail.skuId == null || detail.sku) continue;
			const hit = skuOptions.find((o: any) => String(o.value) === String(detail.skuId));
			if (!hit) continue;
			const code = hit.code || '';
			const name = String(hit.label || '').replace(/^.*?（/, '').replace(/）$/, '');
			detail.sku = { code, name };
		}
	}
	// 移库原生表单是「单库位对」模型（顶层 locationId/targetLocationId），
	// AI 配置是 Details 明细数组；取第一条明细映射到顶层，才能预填原生表单。
	if (state.form_key === 'stock_transfer' && Array.isArray(row.details) && row.details.length) {
		const first = row.details[0] || {};
		if (first.locationId != null && row.locationId == null) row.locationId = first.locationId;
		if (first.targetLocationId != null && row.targetLocationId == null) row.targetLocationId = first.targetLocationId;
	}
	// 原生组件以 id>0 判断编辑，确保 Id 以 camelCase 传入
	if (state.mode === 'update' && row.id == null && merged.Id != null) {
		row.id = merged.Id;
	}

	try {
		const mod = await spec.loader();
		// 记录本次会话信息，供原生表单提交成功后写操作日志
		nativeFormOnSaved = () => {
			void recordNativeFormSaved(state, row);
		};
		nativeFormTitle.value = `${state.mode === 'update' ? '修改' : '新增'}${spec.title || state.title || ''}`;
		nativeFormKey.value = state.form_key || '';
		// 挂载原生组件，等待 ref 就绪后主动调用 openDialog（不依赖 ref 回调时机）
		nativeFormComponent.value = mod.default;
		await nextTick();
		await nextTick();
		const inst: any = nativeFormRef.value;
		if (!inst || typeof inst.openDialog !== 'function') {
			console.warn('[AI Copilot] 原生表单实例未就绪，回退到简化表单');
			nativeFormComponent.value = null;
			nativeFormOnSaved = null;
			return false;
		}
		try {
			// openDialog 在部分原生组件里是 async（如作业策略要加载规则下拉），
			// 必须等它完成再返回，否则详情回查/下拉加载会与提交竞态。
			await inst.openDialog(row);
		} catch (e) {
			console.warn('[AI Copilot] 原生表单预填失败，改为空白打开', e);
			await inst.openDialog({});
		}
		// AI 简化表单不再弹出
		formPreviewVisible.value = false;
		return true;
	} catch (e) {
		console.warn('[AI Copilot] 原生表单加载失败，回退到简化表单', e);
		nativeFormComponent.value = null;
		nativeFormOnSaved = null;
		return false;
	}
}

/** 原生表单提交成功后：写 AI 操作日志 + 回显成功消息 + 清理会话 */
async function recordNativeFormSaved(state: FormState, row: Record<string, any>) {
	const isUpdate = state.mode === 'update';
	const id = row?.id ?? row?.Id ?? '';
	const payload = { ...row };
	try {
		await aiApi.recordOperationLog({
			actor: 'AI Copilot 测评台',
			execution_type: `${isUpdate ? 'form_update' : 'form_create'}_${state.form_key}`,
			external_id: id ? String(id) : String(Date.now()),
			external_no: id ? String(id) : (state.title || nativeFormTitle.value),
			detail: {
				message: `${state.title || nativeFormTitle.value}已通过 AI 对话收集、原生表单确认${
					isUpdate ? '修改' : '创建'
				}`,
				form_key: state.form_key,
				wms_api: state.wms_api,
				payload,
			},
		});
	} catch (logError) {
		console.warn('[AI Copilot] 原生表单操作日志留痕失败', logError);
	}
	messages.value.push({
		id: seq++,
		role: 'assistant',
		text: `${state.title || nativeFormTitle.value}已${isUpdate ? '修改' : '提交'}成功。如需继续${
			isUpdate ? '修改' : '填写'
		}下一张，请直接告诉我。`,
		toolCalls: [],
		time: nowTime(),
	});
	resetFormSession();
	scrollToBottom();
	void loadSuggestions(true);
}

function onNativeFormSaved() {
	const cb = nativeFormOnSaved;
	nativeFormOnSaved = null;
	const action = activeAction.value;
	if (action) {
		// 原生组件可能同时抛出 handleQuery / handle-query 两个事件，先清空再处理，防止回显两次。
		activeAction.value = null;
		void recordActionSaved(action);
	}
	if (cb) cb();
}

/** 作业动作在原生弹窗提交成功后写操作留痕，并向客户回显确定结果 */
async function recordActionSaved(action: { action: string; title: string; row: Record<string, any> }) {
	const id = action.row?.id ?? action.row?.Id ?? '';
	try {
		await aiApi.recordOperationLog({
			actor: 'AI Copilot 测评台',
			execution_type: `action_${action.action}`,
			external_id: id ? String(id) : String(Date.now()),
			external_no: id ? String(id) : action.title,
			detail: {
				message: `${action.title}已通过 AI 定位单据、原生作业弹窗确认执行`,
				action: action.action,
				payload: action.row,
			},
		});
	} catch (logError) {
		console.warn('[AI Copilot] 作业动作留痕失败', logError);
	}
	messages.value.push({
		id: seq++,
		role: 'assistant',
		text: `${action.title}已在确认弹窗中完成提交。如需继续处理其他单据，请直接告诉我。`,
		toolCalls: [],
		time: nowTime(),
	});
	activeAction.value = null;
	resetFormSession();
	scrollToBottom();
	void loadSuggestions(true);
}

function actionRowLabel(row: Record<string, any>): string {
	if (!row) return '';
	return String(row.orderNo || row.order_no || row.name || row.id || '');
}

/** 流程作业动作：先定位真实单据，精确唯一直接弹窗，模糊则弹候选列表让客户选。 */
async function sendActionMessage(text: string) {
	const userMsg: ChatMessage = { id: seq++, role: 'user', text, toolCalls: [], time: nowTime() };
	const aiMsg: ChatMessage = { id: seq++, role: 'assistant', text: '', toolCalls: [], time: nowTime(), pending: true };
	messages.value.push(userMsg, aiMsg);
	inputText.value = '';
	sending.value = true;
	scrollToBottom();
	try {
		const response = await aiApi.resolveAction({ message: text });
		const resolve = (response as any).data as ActionResolve;
		if (!resolve?.ok) {
			aiMsg.text = `我没有识别到可执行的单据，${resolve?.error || '请写明要执行的动作和单据'}。`;
			return;
		}
		if (!resolve.count) {
			aiMsg.text = `没有找到匹配的${resolve.title}单据${resolve.keyword ? `（${resolve.keyword}）` : ''}。请提供更准确的单号，或到${resolve.title}页面确认单据是否已生成。`;
			return;
		}
		if (resolve.match === 'exact' && resolve.count === 1) {
			const label = actionRowLabel(resolve.rows[0]);
			aiMsg.text = `已准确找到${resolve.title}单据 ${label}，正在打开前端确认窗体，请核对后提交。`;
			scrollToBottom();
			await openActionForm(resolve, resolve.rows[0]);
			return;
		}
		aiMsg.text = `${resolve.hint}。共找到 ${resolve.count} 条，请在下方选择一条后继续。`;
		actionCandidateResolve.value = resolve;
		actionCandidateVisible.value = true;
	} catch (e: any) {
		console.error('[AI Copilot] 作业动作失败', e);
		aiMsg.text = friendlyError(e, '单据定位失败，请稍后再试');
	} finally {
		aiMsg.pending = false;
		sending.value = false;
		scrollToBottom();
	}
}

/** 客户在候选列表里选中一条单据后，按前端原生形态打开作业弹窗 */
async function chooseActionCandidate(row: Record<string, any>) {
	const resolve = actionCandidateResolve.value;
	if (!resolve) return;
	actionCandidateVisible.value = false;
	messages.value.push({
		id: seq++, role: 'user', text: `选择${resolve.title}单据：${actionRowLabel(row)}`, toolCalls: [], time: nowTime(),
	});
	scrollToBottom();
	await openActionForm(resolve, row);
}

/** 前端「开始质检 / 开始盘点」没有表单，只有确认弹窗 + 接口，AI 必须走完全相同路径 */
async function runConfirmAction(resolve: ActionResolve, row: Record<string, any>, spec: ActionFormSpec) {
	const label = actionRowLabel(row);
	const text = spec.confirmText?.(row) ?? `确认${resolve.title}【${label}】?`;
	let confirmed: boolean;
	try {
		await ElMessageBox.confirm(text, '确认操作', {
			confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning',
		});
		confirmed = true;
	} catch {
		messages.value.push({
			id: seq++, role: 'assistant', text: `已取消${resolve.title}，没有改动任何单据。`, toolCalls: [], time: nowTime(),
		});
		return;
	}
	if (!confirmed) return;
	try {
		if (spec.api === 'wmsQcOrder.start') await wmsQcOrderApi.start(Number(row.id));
		else if (spec.api === 'wmsCheckOrder.start') await wmsCheckOrderApi.start(Number(row.id));
		else throw new Error('未配置对应的前端接口');
		await recordActionSaved({ action: resolve.action, title: resolve.title, row });
	} catch (e: any) {
		messages.value.push({
			id: seq++, role: 'assistant', text: `${resolve.title}没有成功，${friendlyError(e, '请稍后重试或到前端页面处理')}`, toolCalls: [], time: nowTime(),
		});
		scrollToBottom();
	}
}

/** 按前端真实作业形态打开：有表单的复用原生弹窗，无表单的复用前端确认弹窗 */
async function openActionForm(resolve: ActionResolve, row: Record<string, any>) {
	const spec = getActionForm(resolve.action);
	if (!spec) {
		messages.value.push({
			id: seq++, role: 'assistant', text: `${resolve.title}暂时不能通过对话执行，请到前端对应页面处理。`, toolCalls: [], time: nowTime(),
		});
		return;
	}
	actionCandidateResolve.value = null;
	if (spec.mode === 'confirm') {
		await runConfirmAction(resolve, row, spec);
		return;
	}
	if (!spec.loader) {
		messages.value.push({
			id: seq++, role: 'assistant', text: `${resolve.title}暂时不能通过对话执行，请到前端对应页面处理。`, toolCalls: [], time: nowTime(),
		});
		return;
	}
	try {
		const mod = await spec.loader();
		activeAction.value = { action: resolve.action, title: resolve.title, row };
		nativeFormTitle.value = resolve.title;
		nativeFormKey.value = `action_${resolve.action}`;
		nativeFormComponent.value = mod.default;
		await nextTick();
		await nextTick();
		const inst: any = nativeFormRef.value;
		if (!inst || typeof inst.openDialog !== 'function') {
			throw new Error('作业弹窗没有加载完成');
		}
		await inst.openDialog(row);
		formPreviewVisible.value = false;
	} catch (e) {
		console.warn('[AI Copilot] 作业弹窗加载失败', e);
		activeAction.value = null;
		nativeFormComponent.value = null;
		messages.value.push({
			id: seq++, role: 'assistant', text: `${resolve.title}弹窗没有打开成功，请到前端对应页面处理。`, toolCalls: [], time: nowTime(),
		});
		scrollToBottom();
	}
}


function pickLookupOptions(
	rows: any[], valueKey: string, labelKeys: string[], codeKey = ''
): Array<{ value: any; label: string; code?: string }> {
	const out: Array<{ value: any; label: string; code?: string }> = [];
	const seen = new Set<string>();
	for (const row of rows || []) {
		if (!row || typeof row !== 'object') continue;
		const value = row[valueKey];
		if (value === undefined || value === null || value === '') continue;
		const found = labelKeys.map((k) => row[k]).find((v) => v !== undefined && v !== null && String(v).trim() !== '');
		const code = codeKey ? row[codeKey] : undefined;
		const name = found ? String(found) : '';
		const label = code && name && String(code) !== name
			? `${code}（${name}）`
			: (name || (code ? String(code) : '') || String(value));
		const dedupe = `${String(value)}|${label}`;
		if (seen.has(dedupe)) continue;
		seen.add(dedupe);
		out.push({ value, label, code: code ? String(code) : undefined });
	}
	return out;
}


async function loadFormLookups(force = false, onlyKeys?: string[]) {
	if (formLookupsLoaded.value && !force && !onlyKeys?.length) return;
	if (!onlyKeys?.length) formLookupsLoaded.value = true;
	const tasks: Array<[string, () => Promise<any>, string, string[], string]> = [
		['warehouse', () => wmsWarehouseApi.getList(), 'id', ['name', 'code'], 'code'],
		['zone', () => wmsZoneApi.getList(), 'id', ['name', 'code'], 'code'],
		['sku', () => wmsItemSkuApi.getList(), 'id', ['name', 'code'], 'code'],
		['category', () => wmsItemCategoryApi.getList(), 'id', ['name', 'code'], ''],
		['location', () => wmsLocationApi.getList(), 'id', ['code', 'name'], 'code'],
		['aisle', () => wmsAisleApi.getList(), 'id', ['code', 'name'], 'code'],
		['container', () => wmsContainerApi.getList(), 'id', ['code', 'name'], 'code'],
		['brand', () => wmsBrandApi.getList(), 'id', ['name', 'code'], 'code'],
		['merchant', () => wmsMerchantApi.getList(), 'id', ['name', 'code'], 'code'],
		['batch', () => wmsBatchApi.getList(), 'id', ['batchNo'], 'batchNo'],
		['device', () => wmsDeviceApi.getList(), 'id', ['deviceName', 'deviceCode'], 'deviceCode'],
		['user', () => wmsUserSelectApi.list(), 'id', ['realName', 'displayName', 'account'], ''],
	];
	for (const [key, loader, valueKey, labelKeys, codeKey] of tasks) {
		if (onlyKeys?.length && !onlyKeys.includes(key)) continue;
		try {
			const body = wmsPayload(await loader());
			const rows = Array.isArray(body) ? body : (body?.items || []);
			const sourceRows = key === 'category'
				? rows.filter((row: any) => !row?.hasChildren && !row?.children?.length)
				: rows;
			formLookups[key] = pickLookupOptions(sourceRows, valueKey, labelKeys, codeKey);
		} catch {
			formLookups[key] = [];
		}
	}
}


function resolveLookupValue(field: FormFieldDef, value: any): { ok: boolean; value: any } {
	if (value === undefined || value === null || String(value).trim() === '') {
		return { ok: true, value: undefined };
	}
	const opts = formLookups[field.lookup || ''] || [];
	const text = String(value).trim();
	const normalizedText = text.toLowerCase();
	const normalize = (v: any) => String(v ?? '').trim().toLowerCase();
	if (opts.length) {
		const hit = opts.find((o) => {
			const label = String(o.label ?? '');
			const normalizedLabel = normalize(label);
			return normalize(o.value) === normalizedText
				|| normalize(o.code) === normalizedText
				|| normalizedLabel === normalizedText
				|| label.startsWith(`${text}（`)
				|| label.includes(`（${text}）`)
				|| normalizedLabel.startsWith(`${normalizedText}（`)
				|| normalizedLabel.includes(`（${normalizedText}）`);
		});
		return hit ? { ok: true, value: hit.value } : { ok: false, value: undefined };
	}
	if (/^-?\d+$/.test(text)) return { ok: true, value: Number(text) };
	return { ok: false, value: undefined };
}

function _normalizeLookupValue(field: FormFieldDef, value: any): any {
	return resolveLookupValue(field, value).value;
}

function makeDetailRow(field: FormFieldDef): Record<string, any> {
	const row: Record<string, any> = {};
	for (const sub of field.item_fields || []) {
		row[sub.key] = sub.default ?? '';
	}
	return row;
}


function formDetailRows(field: FormFieldDef): Array<Record<string, any>> {
	const current = formValues[field.key];
	if (!Array.isArray(current)) {
		formValues[field.key] = [makeDetailRow(field)];
		return formValues[field.key];
	}
	if (!current.length) current.push(makeDetailRow(field));
	return current;
}

function addFormDetail(field: FormFieldDef) {
	formValues[field.key] = formDetailRows(field).concat(makeDetailRow(field));
}

function removeFormDetail(field: FormFieldDef, index: number) {
	const rows = formValues[field.key];
	if (!Array.isArray(rows)) return;
	rows.splice(index, 1);
	if (!rows.length) rows.push(makeDetailRow(field));
}

function parseEncodingSegments(json?: any): EncodingSegment[] {
	try {
		const arr = typeof json === 'string' ? JSON.parse(json || '[]') : json;
		if (Array.isArray(arr)) {
			return arr
				.filter((s: any) => s && s.type)
				.slice(0, ENCODING_SEG_MAX)
				.map((s: any) => ({ type: String(s.type), value: s.value == null ? '' : String(s.value), format: s.format == null ? '' : String(s.format) }));
		}
	} catch {
		return [];
	}
	return [];
}

function buildEncodingSegmentJson(): string {
	return JSON.stringify(encodingSegments.map((s) => (
		s.type === 'FIXED'
			? { type: 'FIXED', value: String(s.value || '').trim() }
			: s.type === 'DATE'
				? { type: 'DATE', format: String(s.format || '').trim() }
				: { type: 'SEQ' }
	)));
}

function syncEncodingSegmentJson() {
	if (formState.value?.form_key === 'encoding_rule' && formValues.SegmentConfig !== undefined) {
		formValues.SegmentConfig = buildEncodingSegmentJson();
	}
}

function addEncodingSegment() {
	if (encodingSegments.length >= ENCODING_SEG_MAX) return;
	encodingSegments.push({ type: 'FIXED', value: '' });
	syncEncodingSegmentJson();
}

function moveEncodingSegment(index: number, dir: number) {
	const target = index + dir;
	if (target < 0 || target >= encodingSegments.length) return;
	const current = { ...encodingSegments[index] };
	encodingSegments[index] = { ...encodingSegments[target] };
	encodingSegments[target] = current;
	syncEncodingSegmentJson();
}

function removeEncodingSegment(index: number) {
	if (encodingSegments.length <= ENCODING_SEG_MIN) return;
	encodingSegments.splice(index, 1);
	syncEncodingSegmentJson();
}

watch(encodingSegments, () => syncEncodingSegmentJson(), { deep: true });


type AutoCategoryResult = {
	ok: boolean;
	value?: any;
	name?: string;
	created?: boolean;
	message?: string;
};

function extractCreatedCategoryId(payload: any, depth = 0): number | undefined {
	if (depth > 4) return undefined;
	if (typeof payload === 'number') return payload > 0 ? payload : undefined;
	if (typeof payload === 'string') {
		const text = payload.trim();
		return /^\d+$/.test(text) && Number(text) > 0 ? Number(text) : undefined;
	}
	if (!payload || typeof payload !== 'object') return undefined;
	return extractCreatedCategoryId(
		payload.id ?? payload.Id ?? payload.value ?? payload.Value ?? payload.result ?? payload.Result ?? payload.data ?? payload.Data,
		depth + 1,
	);
}

function categoryMatchesText(row: any, text: string): boolean {
	const normalize = (v: any) => String(v ?? '').trim().toLowerCase();
	const target = normalize(text);
	if (!target) return false;
	const name = row?.name ?? row?.Name;
	const code = row?.code ?? row?.Code;
	const candidates = [name, code, code && name ? `${code}（${name}）` : ''];
	return candidates.some((candidate) => {
		const value = normalize(candidate);
		return value === target || value.startsWith(`${target}（`) || value.includes(`（${target}）`);
	});
}

async function ensureItemCategory(field: FormFieldDef, rawValue: any): Promise<AutoCategoryResult> {
	if (formState.value?.form_key !== 'item_sku' || field.key !== 'CategoryId' || field.lookup !== 'category') {
		return { ok: false };
	}
	const name = String(rawValue ?? '')
		.trim()
		.replace(/^(物料分类|分类|类型)\s*[:：是为]?\s*/, '')
		.replace(/[，,。；;]+$/, '')
		.trim();
	if (!name || /^\d+$/.test(name)) return { ok: false };

	let rows: any[];
	try {
		const body = wmsPayload(await wmsItemCategoryApi.getList());
		rows = Array.isArray(body) ? body : (body?.items || []);
	} catch {
		rows = [];
	}
	const existing = rows.find((row) => categoryMatchesText(row, name));
	if (existing) {
		const id = existing.id ?? existing.Id;
		const isLeaf = !existing.hasChildren && !existing.children?.length;
		if (id && isLeaf) {
			return { ok: true, value: Number(id), name: String(existing.name ?? existing.Name ?? name), created: false };
		}
		return { ok: false, message: `分类【${name}】已经存在，但它下面还有子分类，请选择它下面的末级分类。` };
	}

	try {
		const created = wmsPayload(await wmsItemCategoryApi.add({
			Name: name,
			Code: '',
			Remark: 'AI自动创建',
			ParentId: 0,
		}));
		const id = extractCreatedCategoryId(created);
		if (!id) return { ok: false, message: `分类【${name}】已提交新增，但系统没有返回编号，请稍后重试。` };
		await loadFormLookups(true, ['category']);
		const resolved = resolveLookupValue(field, id);
		return { ok: true, value: resolved.ok ? resolved.value : id, name, created: true };
	} catch {
		try {
			const body = wmsPayload(await wmsItemCategoryApi.getList());
			const refreshed = Array.isArray(body) ? body : (body?.items || []);
			const hit = refreshed.find((row: any) => categoryMatchesText(row, name));
			const id = hit?.id ?? hit?.Id;
			if (id && !hit?.hasChildren && !hit?.children?.length) {
				await loadFormLookups(true, ['category']);
				const resolved = resolveLookupValue(field, id);
				return { ok: true, value: resolved.ok ? resolved.value : Number(id), name, created: true };
			}
		} catch {
			/* 预期降级：刷新分类失败时保持原错误提示 */
		}
		return { ok: false, message: `分类【${name}】暂时无法自动新增，请检查名称后重试，或先在物料类型管理中新增该分类。` };
	}
}

async function applyFormState(state: FormState): Promise<{ invalidLookups: string[]; autoCreatedCategories: string[]; notes: string[] }> {
	formState.value = state;
	formSubmitError.value = '';
	Object.keys(formValues).forEach((k) => delete formValues[k]);
	const invalidLookups: string[] = [];
	const autoCreatedCategories: string[] = [];
	const notes: string[] = [];
	for (const field of state.fields || []) {
		if (field.type === 'detail_list') {
			const raw = state.values?.[field.key];
			const rows = Array.isArray(raw) && raw.length
				? raw.map((r: any) => ({ ...makeDetailRow(field), ...r }))
				: [makeDetailRow(field)];
			for (const row of rows) {
				for (const sub of field.item_fields || []) {
					if (sub.type === 'lookup' && row[sub.key] !== undefined) {
						const resolved = resolveLookupValue(sub, row[sub.key]);
						if (!resolved.ok) invalidLookups.push(`${field.label}中的${sub.label}`);
						row[sub.key] = resolved.value;
					}
				}
			}
			formValues[field.key] = rows;
			continue;
		}
		let value = state.values?.[field.key] !== undefined ? state.values[field.key] : field.default;
		if (formState.value?.form_key === 'encoding_rule' && field.key === 'SegmentConfig') {
			encodingSegments.splice(0, encodingSegments.length, ...parseEncodingSegments(value));
			while (encodingSegments.length < ENCODING_SEG_MIN) encodingSegments.push({ type: 'FIXED', value: '' });
			value = buildEncodingSegmentJson();
		}
		if (field.type === 'lookup') {
			const resolved = resolveLookupValue(field, value);
			if (resolved.ok) {
				value = resolved.value;
			} else {
				const auto = await ensureItemCategory(field, value);
				if (auto.ok && auto.value !== undefined) {
					value = auto.value;
					if (auto.created && auto.name) autoCreatedCategories.push(auto.name);
				} else {
					if (auto.message) notes.push(auto.message);
					invalidLookups.push(field.label);
					value = undefined;
				}
			}
		}
		if (field.type === 'enum' && field.options && value !== undefined && value !== null && value !== '') {
			const text = String(value).trim();
			if (text in field.options) {
				value = text;
			} else {
				const entry = Object.entries(field.options).find(([, label]) => label === text);
				if (entry) value = entry[0];
			}
		}
		if (field.type === 'bool' && typeof value === 'string') value = value === 'true' || value === '是' || value === '需要';
		// lookup/number 字段未解析时不能写空串：原生表单会把 '' 提交给 long/long? 字段，
		// ASP.NET 模型绑定会直接报英文 "The supplied value is invalid."。
		if (value === undefined || value === null || (field.type === 'datetime' && value === '')) {
			if (field.type === 'lookup' || field.type === 'number' || field.type === 'datetime') delete formValues[field.key];
			else formValues[field.key] = '';
		} else {
			formValues[field.key] = value;
		}
		if (state.values && typeof state.values === 'object') state.values[field.key] = value;
	}
	return { invalidLookups, autoCreatedCategories, notes };
}


const FORM_CREATE_RE = /(新建|新增|创建|填写|填一[张个]|建一[张个]|我要建|我要填|录入|登记|预约)/;
const FORM_MODIFY_RE = /(修改|更改|改成|改为|编辑|更新|调整为)/;

function isFormModifyText(text: string): boolean {
	return FORM_MODIFY_RE.test(text) && !FORM_CREATE_RE.test(text);
}

const MODIFY_STOPWORDS = new Set(['ai', 'id', 'code', 'no', 'name', 'the', 'and', 'for', 'update', 'edit', 'modify', 'change', 'set', 'to']);

function extractModifyKeyword(text: string): string {
	const labelled = text.match(/(?:编码|编号|代码|code)\s*[:：是为]?\s*([A-Za-z0-9][A-Za-z0-9_-]{1,40})/i);
	if (labelled) return labelled[1];
	// 中文名称定位：客户常用「策略名称是XXX」「名称叫XXX」指定要修改的记录。
	// 不取「编码」是因为编码常被说成枚举显示名（如「先进先出」= WAVE_FIFO），无法定位。
	const cnNamed = text.match(/(?:名称|单号|标题)\s*[:：]?\s*(?:是|叫|为)\s*([A-Za-z0-9\u4e00-\u9fa5][\u4e00-\u9fa5A-Za-z0-9_-]{1,40})/);
	if (cnNamed) return cnNamed[1].trim();
	const token = text.match(/(?<![A-Za-z0-9])([A-Z][A-Z0-9]*(?:[-_][A-Z0-9]+)+|[A-Za-z]+\d+)(?![A-Za-z0-9])/);
	if (token) return token[1];
	const quoted = text.match(/[「『"']([^」』"']{2,30})[」』"']/);
	if (quoted) return quoted[1];
	const plain = text.matchAll(/(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)*)(?![A-Za-z0-9])/g);
	for (const m of plain) {
		if (!MODIFY_STOPWORDS.has(m[1].toLowerCase())) return m[1];
	}
	return '';
}


function appendCustomerNote(base: string, note: string): string {
	const cleanBase = String(base || '').trim();
	const cleanNote = String(note || '').trim();
	if (!cleanNote) return cleanBase;
	if (!cleanBase) return cleanNote;
	return `${cleanBase}${/[。！？.!?]$/.test(cleanBase) ? '' : '。'}${cleanNote}`;
}

async function sendFormMessage(text: string) {
	if (FORM_CANCEL_RE.test(text)) {
		resetFormSession();
		messages.value.push(
			{ id: seq++, role: 'user', text, toolCalls: [], time: nowTime() },
			{ id: seq++, role: 'assistant', text: '好的，已取消本次填表。您也可以直接问我库存或看建议。', toolCalls: [], time: nowTime() },
		);
		inputText.value = '';
		scrollToBottom();
		return;
	}
	messages.value.push({ id: seq++, role: 'user', text, toolCalls: [], time: nowTime() });
	const aiMsg: ChatMessage = { id: seq++, role: 'assistant', text: '', toolCalls: [], time: nowTime(), pending: true };
	messages.value.push(aiMsg);
	const liveAiMsg = messages.value[messages.value.length - 1];
	inputText.value = '';
	sending.value = true;
	scrollToBottom();
	try {
		const isNewSession = !formSessionId.value;
		await loadFormLookups(isNewSession);
		const isModify = isNewSession && isFormModifyText(text);
		const res = await aiApi.formChat({
			message: text,
			session_id: formSessionId.value,
			...(isModify ? { mode: 'update' as const, keyword: extractModifyKeyword(text) } : {}),
		});
		const state = res.data as FormState;
		formSessionId.value = state?.session_id || formSessionId.value;
		liveAiMsg.text = state?.answer || '我已经记下了，请继续补充信息。';
		liveAiMsg.pending = false;
		if (state?.error) {
			resetFormSession();
			return;
		}
		if (state?.ready) {
			const applied = await applyFormState(state);
			if (applied.autoCreatedCategories.length) {
				const names = applied.autoCreatedCategories.join('、');
				liveAiMsg.text = appendCustomerNote(liveAiMsg.text, `分类【${names}】原先不存在，我已经为您新增并填入表单。`);
			}
			for (const note of applied.notes) {
				liveAiMsg.text = appendCustomerNote(liveAiMsg.text, note);
			}
			if (applied.invalidLookups.length) {
				ElMessage.warning(`已清除无法匹配的下拉内容，请重新选择：${applied.invalidLookups.join('、')}`);
			}
			// 优先弹出与前端一致的原生业务表单；无原生组件时回退到 AI 简化表单。
			const nativeSpec = resolveNativeSpec(state.form_key || '', state.mode);
			if (nativeSpec) {
				const opened = await openNativeForm(state, nativeSpec);
				if (!opened) formPreviewVisible.value = true;
			} else {
				formPreviewVisible.value = true;
			}
		}
	} catch (e: any) {
		liveAiMsg.pending = false;
		liveAiMsg.error = true;
		liveAiMsg.text = friendlyError(e, '填表服务暂时不可用，请稍后重试');
	} finally {
		sending.value = false;
		scrollToBottom();
	}
}

function cancelFormFromDialog() {
	formPreviewVisible.value = false;
	formSubmitting.value = false;
	formState.value = null;
	formSessionId.value = '';
	Object.keys(formValues).forEach((k) => delete formValues[k]);
	messages.value.push({
		id: seq++, role: 'assistant',
		text: '已取消本次填表，之前填写的内容不会提交。需要重新开始的话，直接告诉我「新建入库单」即可。',
		toolCalls: [], time: nowTime(),
	});
	scrollToBottom();
}


function isEmptyFormValue(value: any): boolean {
	return value === undefined || value === null || String(value).trim() === '';
}

function coerceFormValue(field: FormFieldDef, value: any): { ok: boolean; value: any } {
	if (field.type === 'lookup') return resolveLookupValue(field, value);
	const text = String(value).trim();
	if (field.type === 'number') {
		const num = Number(text);
		const min = typeof field.min === 'number' ? field.min : 0;
		if (!Number.isFinite(num) || num < min) return { ok: false, value: undefined };
		return { ok: true, value: num };
	}
	if (field.type === 'enum' && field.options) {
		if (text in field.options) return { ok: true, value: /^\d+$/.test(text) ? Number(text) : text };
		const entry = Object.entries(field.options).find(([, label]) => label === text);
		return entry ? { ok: true, value: /^\d+$/.test(entry[0]) ? Number(entry[0]) : entry[0] } : { ok: false, value: undefined };
	}
	if (field.type === 'bool') {
		return { ok: true, value: value === true || value === 'true' || value === '是' || value === '需要' };
	}
	if (field.key.endsWith('Id') && /^-?\d+$/.test(text)) return { ok: true, value: Number(text) };
	return { ok: true, value: text };
}

function buildFormPayload(): { ok: boolean; payload: Record<string, any>; error: string } {
	const state = formState.value;
	if (!state) return { ok: false, payload: {}, error: '表单数据未就绪' };
	const payload: Record<string, any> = {};
	for (const field of state.fields || []) {
		if (field.type === 'detail_list') {
			const rows = Array.isArray(formValues[field.key]) ? formValues[field.key] as Array<Record<string, any>> : [];
			if (field.required && !rows.length) return { ok: false, payload: {}, error: `请至少填写一条${field.label}` };
			const items: Array<Record<string, any>> = [];
			for (const row of rows) {
				const item: Record<string, any> = {};
				for (const sub of field.item_fields || []) {
					const raw = row[sub.key];
					if (isEmptyFormValue(raw)) {
						if (sub.required) return { ok: false, payload: {}, error: `请填写${field.label}中的${sub.label}` };
						continue;
					}
					const coerced = coerceFormValue(sub, raw);
					if (!coerced.ok) {
						const reason = sub.type === 'lookup' ? `请从下拉列表选择${sub.label}` : (sub.type === 'number' && Number(raw) < 0) ? `${sub.label}不能为负数` : `请检查${sub.label}的格式`;
						return { ok: false, payload: {}, error: `${field.label}中的${reason}` };
					}
					item[sub.key] = coerced.value;
				}
				items.push(item);
			}
			payload[field.key] = items;
			continue;
		}
		const raw = formValues[field.key];
		if (isEmptyFormValue(raw)) {
			if (field.required) return { ok: false, payload: {}, error: `请填写${field.label}` };
			continue;
		}
		const coerced = coerceFormValue(field, raw);
		if (!coerced.ok) {
			const reason = field.type === 'lookup' ? `请从下拉列表选择${field.label}` : (field.type === 'number' && Number(raw) < 0) ? `${field.label}不能为负数` : `请检查${field.label}的格式`;
			return { ok: false, payload: {}, error: reason };
		}
		payload[field.key] = coerced.value;
	}
	if (state.mode === 'update' && state.values?.Id != null) {
		payload.Id = /^\d+$/.test(String(state.values.Id)) ? Number(state.values.Id) : state.values.Id;
	}
	return { ok: true, payload, error: '' };
}

function _validateFormValues(): string {
	return buildFormPayload().error;
}


async function confirmFormSubmit() {
	const state = formState.value;
	if (!state || formSubmitting.value) return;
	const built = buildFormPayload();
	if (!built.ok) {
		formSubmitError.value = built.error;
		return;
	}
	const endpoint = (WMS_ENDPOINTS as Record<string, any>)[state.wms_api || ''];
	if (!endpoint) {
		const reason = '当前业务接口尚未配置，暂时无法提交。请稍后重试或联系管理员。';
		formSubmitError.value = reason;
		messages.value.push({
			id: seq++, role: 'assistant',
			text: reason, toolCalls: [], time: nowTime(),
		});
		return;
	}
	formSubmitting.value = true;
	formSubmitError.value = '';
	const submitMsg: ChatMessage = {
		id: seq++, role: 'assistant', text: '', toolCalls: [],
		time: nowTime(), pending: true, stageText: '正在提交并校验业务规则…',
	};
	messages.value.push(submitMsg);
	const liveSubmitMsg = messages.value[messages.value.length - 1];
	scrollToBottom();
	try {
		const payload = built.payload;
		const isUpdate = state.mode === 'update';
		const result = wmsPayload(await request.post(endpoint.path, payload));
		const id = (typeof result === 'string' || typeof result === 'number')
			? result
			: (result?.id ?? result?.Id ?? result?.orderId ?? result?.orderNo ?? result?.OrderNo ?? '');

		try {
			await aiApi.recordOperationLog({
				actor: 'AI Copilot 测评台',
				execution_type: `${isUpdate ? 'form_update' : 'form_create'}_${state.form_key}`,
				external_id: id || String(Date.now()),
				external_no: id ? String(id) : state.title,
				detail: {
					message: `${state.title}已通过 AI 对话式填表${isUpdate ? '修改' : '创建'}`,
					form_key: state.form_key,
					wms_api: state.wms_api,
					payload,
				},
			});
		} catch (logError) {
			console.warn('[AI Copilot] 操作日志留痕失败', logError);
		}

		liveSubmitMsg.pending = false;
		liveSubmitMsg.text = `${state.title}已${isUpdate ? '修改' : '提交'}，业务系统返回${id ? `单据编号 ${id}` : '操作成功'}。如需继续${isUpdate ? '修改' : '填写'}下一张，请直接告诉我。`;
		formPreviewVisible.value = false;
		resetFormSession();
		scrollToBottom();
		void loadSuggestions(true);
	} catch (e: any) {
		const reason = customerValidationText(e, state);
		formSubmitError.value = reason;
		liveSubmitMsg.pending = false;
		liveSubmitMsg.text = `系统校验没有通过，${state.title}暂未提交。\n校验提示：${reason}\n请根据提示修改上方内容后再次提交，我会继续为您校验。`;
		scrollToBottom();
	} finally {
		formSubmitting.value = false;
		scrollToBottom();
	}
}

async function sendMessage(preset?: string) {
	const text = (preset ?? inputText.value).trim();
	if (!text || sending.value) return;
	if (healthState.value === 'offline') {
		ElMessage.warning('AI 服务当前离线，请确认 8100 服务已启动后再提问');
		return;
	}
	const inFormSession = Boolean(formSessionId.value);
	// 作业动作优先于填表：「收货 / 开始质检 / 出库任务」是对已有单据执行动作，不是新增表单。
	if (!inFormSession && looksLikeActionIntent(text)) {
		await sendActionMessage(text);
		return;
	}
	if (inFormSession || looksLikeFormIntent(text)) {
		await sendFormMessage(text);
		return;
	}
	const userMsg: ChatMessage = { id: seq++, role: 'user', text, toolCalls: [], time: nowTime() };
	const aiMsg: ChatMessage = { id: seq++, role: 'assistant', text: '', toolCalls: [], time: nowTime(), pending: true };
	messages.value.push(userMsg, aiMsg);
	inputText.value = '';
	sending.value = true;
	scrollToBottom();
	try {
		const data: AiChatResponse = await aiApi.chatStream(text, chatSessionId.value, (stageText: string) => {
			aiMsg.stageText = stageText;
			scrollToBottom();
		});
		if (data?.session_id) chatSessionId.value = data.session_id;
		aiMsg.text = data?.answer || AI_THINKING_FALLBACK;
		aiMsg.toolCalls = Array.isArray(data?.tool_calls)
			? data.tool_calls.map((t: any) => ({
					tool: String(t?.name ?? t?.result?.tool ?? t?.tool ?? 'unknown'),
					ok: Boolean(t?.result?.ok ?? t?.ok),
					error: t?.result?.error ?? t?.error ?? null,
					result: t?.result,
				}))
			: [];
		// 第 50 轮：从真实 tool_calls 派生决策护栏，UI 强制降级与假设展示（不依赖 LLM 文本）
		aiMsg.decisionGuard = deriveDecisionGuard(aiMsg.toolCalls);
		aiMsg.table = buildAnswerTable(aiMsg.text, aiMsg.toolCalls);
		aiMsg.mode = data?.mode;
		aiMsg.warnings = Array.isArray(data?.warnings)
			? data.warnings.map((w: any) => String(w)).filter((w: string) => w.trim())
			: [];
		// C-1：把后端透传的 blocking_excluded 显式呈现给用户，避免只看到「少了几条建议」。
		aiMsg.blockingExcluded = Array.isArray(data?.blocking_excluded)
			? data.blocking_excluded.filter((b: any) => b && typeof b === 'object')
			: [];
		aiMsg.pending = false;
		if (aiMsg.toolCalls.length) void loadSuggestions(true);
	} catch (e: any) {
		aiMsg.pending = false;
		aiMsg.error = true;
		aiMsg.text = friendlyError(e, 'AI 对话失败');
	} finally {
		sending.value = false;
		scrollToBottom();
	}
}

/** C-1：阻断不是死路——把阻断原因带入可编辑追问草稿，用户可修改后重新提问或人工拆分 */
function askAboutBlocking(b: AiBlockingExcluded) {
	const waves = (b.waves || []).join('、');
	const reasons = (b.reason || []).join('；');
	inputText.value = `波次 ${waves} 因立库物理约束被阻断（${reasons}）。请按现场已标定设备参数重新拆分波次，并说明哪些波次可以继续生成建议。`;
	ElMessage.info('已填入追问草稿，可修改后发送，或直接在业务页面人工拆分波次');
}

/** 第 50 轮 4.1：红块 → 标定 SOP 引导，避免现场缺 aisle_axis / 未标定而卡死 */
function openCalibrationSop() {
	ElMessageBox.alert(
		'1) 补齐库位主数据 aisle_axis、layer_no、货格尺寸与设备参数（堆垛机速度/提升机速度/站台容量）；\n' +
		'2) 通过 POST /calibration 按现场实测写入巷道跨数上限、垂直代价与 meters_per_grid；\n' +
		'3) 旧版 distance_calibrated:false 须删除或改 null（真实系数 1.0/1.0 须显式 true），详见 config/calibration.yaml::sop.upgrade_from_round39；\n' +
		'4) 按《现场验收checklist.md》G-3 做 ≥20 条真实路线标定回放，偏差在容差内再重跑波次。\n' +
		'在标定完成前，blocking 波次不进入建议中心、不可审批执行（fail-closed，不是 0 条建议）。',
		'立库物理参数标定引导 SOP',
		{ confirmButtonText: '我知道了', type: 'warning' },
	).catch(() => undefined);
}

function onEnter(e: KeyboardEvent) {
	if (e.shiftKey || (e as any).isComposing) return;
	e.preventDefault();
	void sendMessage();
}

function clearChat() {
	if (sending.value) return;
	const oldSessionId = chatSessionId.value;
	messages.value = [welcome()];
	chatSessionId.value = '';
	resetFormSession();
	if (oldSessionId) void aiApi.resetChat(oldSessionId).catch(() => undefined);
}


function handleClearFromDialog() {
	if (dialogMode.value) clearChat();
}

function _toolSummary(tc: AiToolCall): string {
	if (tc?.error) return String(tc.error).slice(0, 90);
	const r: any = tc?.result;
	if (r == null) return '无返回内容';
	if (typeof r === 'string') return r.slice(0, 90);
	if (typeof r === 'number' || typeof r === 'boolean') return String(r);
	if (Array.isArray(r)) return `${r.length} 条结果`;
	if (r.count !== undefined) return `${r.count} 条结果${r.tool ? ` · ${typeLabel(String(r.tool))}` : ''}`;
	if (r.summary) return String(r.summary).slice(0, 90);
	if (r.data && Array.isArray(r.data)) return `${r.data.length} 条数据`;
	const h = humanizeContent(r);
	if (h.rows.length) return h.rows.slice(0, 2).map((x) => `${x.label}：${x.value}`).join('，').slice(0, 90);
	return '已返回查询结果';
}


function skuLabel(item: any): string {
	const code = item?.sku_code ?? item?.code ?? item?.skuCode;
	const name = item?.sku_name ?? item?.name ?? item?.skuName;
	if (code && name && String(code) !== String(name)) return `${code}（${name}）`;
	return String(code || name || '物料');
}


function humanizeAnswer(text: string, toolCalls: AiToolCall[]): string {
	let raw = humanizeDateTime(String(text || '').trim());
	if (!raw) return AI_THINKING_FALLBACK;

	const looksTechnical = /工具返回结果|工具：|明细：|^\s*[{[]/.test(raw) || /[a-z][a-z0-9_]{2,}\s*[:：]/.test(raw);

	const allQuery = toolCalls.length > 0 && toolCalls.every(
		(tc) => tc?.ok && ['query_inventory', 'inventory_summary', 'stock_movements', 'list_records'].includes(String(tc.tool || ''))
	);
	if (allQuery && !looksTechnical) return raw;

	const conclusion = conclusionFromTools(toolCalls);
	if (conclusion) return humanizeDateTime(conclusion);
	const cleaned = humanizeFreeText(raw, warehouseNamesFromTools(toolCalls));
	return looksTechnical ? sanitizeText(cleaned) : cleaned;
}


const QUERY_TABLE_COLUMNS: Record<string, Array<{ keys: string[]; label: string }>> = {
	query_inventory: [
		{ keys: ['warehouse_name', 'warehouse_code'], label: '仓库' },
		{ keys: ['sku_code', 'code'], label: '物料编码' },
		{ keys: ['sku_name', 'name'], label: '物料名称' },
		{ keys: ['on_hand_qty'], label: '账面量' },
		{ keys: ['available_qty'], label: '可用量' },
		{ keys: ['unit'], label: '单位' },
	],
	stock_movements: [
		{ keys: ['sku_code', 'code'], label: '物料编码' },
		{ keys: ['sku_name', 'name'], label: '物料名称' },
		{ keys: ['biz_no'], label: '业务单号' },
		{ keys: ['direction', 'movement_type'], label: '流水类型' },
		{ keys: ['quantity'], label: '数量' },
		{ keys: ['occurred_at'], label: '发生时间' },
	],
};

function buildAnswerTable(text: string, toolCalls: AiToolCall[]): AnswerTable | null {
	if (!toolCalls.length || !toolCalls.every((tc) => tc?.ok && (QUERY_TABLE_COLUMNS[tc.tool || ''] || tc.tool === 'list_records'))) return null;
	const lines = String(text || '').split('\n').map((s) => s.trim()).filter(Boolean);
	const title = lines.find((s) => /^查询到的.+如下/.test(s)) || '查询结果：';
	const footer = lines.filter((s) => /^共\s*\d+\s*条/.test(s) || /^可能仅显示部分数据/.test(s)).join(' ');
	const headers: string[] = [];
	const rows: string[][] = [];

	for (const tc of toolCalls) {
		const tool = String(tc.tool || '');
		const data: any = tc.result?.data;
		if (tool === 'list_records') {
			const meta: any = tc.result?.meta || {};
			const labels: Record<string, string> = meta.labels || {};
			const columns: string[] = meta.columns || Object.keys(labels);
			if (!columns.length || !Array.isArray(data) || !data.length) continue;
			if (!headers.length) headers.push(...columns.map((c) => labels[c] || c));
			for (const item of data) {
				rows.push(columns.map((c) => humanizeDateTime(item?.[c] != null && String(item[c]).trim() !== '' ? String(item[c]) : '—')));
			}
			continue;
		}
		if (tool === 'inventory_summary' && data && typeof data === 'object' && !Array.isArray(data)) {
			if (!headers.length) headers.push('指标', '数值');
			for (const [key, value] of Object.entries(data)) {
				if (value === null || value === undefined || String(value) === '') continue;
				rows.push([labelOf(key), humanizeDateTime(String(value))]);
			}
			continue;
		}
		const columns = QUERY_TABLE_COLUMNS[tool];
		if (!columns || !Array.isArray(data) || !data.length) continue;
		if (!headers.length) headers.push(...columns.map((c) => c.label));
		for (const item of data) {
			rows.push(columns.map((c) => {
				const raw = pickField(item, ...c.keys) || '—';
				if (c.label === '流水类型' && (raw === '1' || raw === '2')) return raw === '1' ? '入库' : '出库';
				return humanizeDateTime(raw);
			}));
		}
	}
	return rows.length ? { title, headers, rows, footer } : null;
}


function conclusionFromTools(toolCalls: AiToolCall[]): string {
	const parts: string[] = [];
	for (const tc of toolCalls || []) {
		if (!tc?.ok || !tc?.result?.data) continue;
		const tool = String(tc.tool || '');
		const data: any = tc.result.data;
		if (tool === 'inventory_summary' && typeof data === 'object' && !Array.isArray(data)) {
			const seg: string[] = [];
			if (data.total_items != null) seg.push(`库存记录 ${data.total_items} 条`);
			if (data.total_skus != null) seg.push(`涉及物料 ${data.total_skus} 种`);
			if (data.on_hand_qty != null) seg.push(`账面总量 ${data.on_hand_qty}`);
			if (data.available_qty != null) seg.push(`可用量 ${data.available_qty}`);
			if (seg.length) parts.push(`库存汇总：${seg.join('，')}。`);
		} else if (tool === 'query_inventory' && Array.isArray(data)) {
			if (!data.length) { parts.push('当前没有查询到库存记录。'); continue; }
			const rows = data.slice(0, 3).map((it: any) => {
				const seg: string[] = [skuLabel(it)];
				if (it?.on_hand_qty != null) seg.push(`账面 ${it.on_hand_qty}`);
				if (it?.available_qty != null) seg.push(`可用 ${it.available_qty}`);
				if (it?.unit) seg.push(String(it.unit));
				return seg.join('，');
			});
			parts.push(`共查询到 ${data.length} 条库存记录：${rows.join('；')}${data.length > 3 ? ' 等' : ''}。`);
		} else if (tool === 'stock_movements' && Array.isArray(data)) {
			if (!data.length) { parts.push('当前没有查询到库存流水。'); continue; }
			const rows = data.slice(0, 3).map((it: any) => {
				const seg: string[] = [skuLabel(it)];
				if (it?.quantity != null) seg.push(`数量 ${it.quantity}`);
				if (it?.movement_type) seg.push(String(valueText(it.movement_type)));
				return seg.join('，');
			});
			parts.push(`共查询到 ${data.length} 条库存流水：${rows.join('；')}${data.length > 3 ? ' 等' : ''}。`);
		}
	}
	return parts.join('\n');
}


function sanitizeText(raw: string): string {
	return raw
		.replace(/```[\s\S]*?```/g, '')
		.replace(/^[ \t]*[{[][\s\S]*?[}\]][ \t]*$/gm, '')
		.replace(/[a-z][a-z0-9_]{2,}\s*[:=]\s*/g, '')
		.replace(/工具返回结果[^\n]*[:：]?/g, '')
		.replace(/\n{3,}/g, '\n\n')
		.trim();
}

type HumanRow = { label: string; value: string; strong?: boolean; groupHeader?: boolean };


function parseContent(c: any): any {
	if (c === null || c === undefined) return null;
	if (typeof c === 'string') {
		try { return JSON.parse(c); } catch { return c; }
	}
	return c;
}


function humanizeContent(content: any, preferredGroupKeys?: string[]): { rows: HumanRow[]; warnings: string[] } {
	const parsed = dedupeDisplayValue(parseContent(content));
	const rows: HumanRow[] = [];
	const warnings: string[] = [];
	if (parsed === null) return { rows, warnings };
	if (typeof parsed !== 'object') {
		rows.push({ label: '内容', value: String(parsed) });
		return { rows, warnings };
	}

	if (parsed.summary) rows.push({ label: '说明', value: String(parsed.summary), strong: true });
	else if (parsed.reason) rows.push({ label: '原因', value: String(parsed.reason), strong: true });
	else if (parsed.description) rows.push({ label: '说明', value: String(parsed.description), strong: true });
	if (parsed.error) rows.push({ label: '执行异常', value: String(parsed.error), strong: true });

	contentNodes(parsed).forEach((n) => {
		const w = n.warnings;
		const clean = (x: any) => String(x ?? '').trim()
			.replace(/^(location_unavailable|location_available|no_location)\s*[:：]\s*/i, '');
		if (Array.isArray(w)) w.forEach((x: any) => { const s = clean(x); if (s && !warnings.includes(s)) warnings.push(s); });
		else if (typeof w === 'string' && clean(w) && !warnings.includes(clean(w))) warnings.push(clean(w));
	});

	const seen = new Set<string>();
	// 分组展示时每组单独去重：同一候选库位内部不重复，组之间仍保留完整字段。
	let activeSeen = seen;
	const FIELD_VALUE_MAPS: Record<string, Record<string, string>> = {
		maintenance_type: { '1': '保养', '2': '维修', '3': '点检', '4': '校准' },
	};
	const addRow = (key: string, raw: any, overrideLabel?: string) => {
		if (SKIP_KEYS.has(key) || key === 'warnings' || key.startsWith('_')) return;
		if (!overrideLabel && isTechnicalKey(key)) return;
		const label = overrideLabel || labelOf(key);
		let normalized = raw;
		const mapped = FIELD_VALUE_MAPS[key]?.[String(raw)];
		if (mapped) normalized = mapped;
		else if (typeof raw === 'string' && /(?:_time|_at|window|date)$/.test(key)) normalized = humanizeDateTime(raw);
		const value = displayValue(normalized);
		if (value === '—' || value === '无') return;
		const sig = `${label}=${value}`;
		if (activeSeen.has(sig)) return;
		activeSeen.add(sig);
		rows.push({ label, value });
	};


	const addMeasure = (key: string, raw: any) => {
		const val = displayValue(raw.value);
		const unit = raw.unit ? String(raw.unit).trim() : '';
		if (val !== '—') addRow(key, `${val}${unit ? ` ${unit}` : ''}`);
		Object.keys(raw).forEach((k) => {
			if (k === 'value' || k === 'unit' || SKIP_KEYS.has(k) || !FIELD_LABELS[k]) return;
			addRow(k, raw[k]);
		});
	};


	const groupHeadersSeen = new Set<string>();
	// 每条业务记录生成一个有辨识度的标题；调用方可指定优先分组键（如库位建议按库位编码）。
	const TITLE_KEYS = [
		...(preferredGroupKeys || []),
		'type', 'device_name', 'device_code', 'wave_no', 'wave_index',
		'order_no', 'doc_no', 'sku_code', 'sku_name', 'location_code',
		'warehouse_name', 'name', 'code', 'biz_no',
	];
	const groupTitle = (item: any, index: number): { text: string; keys: Set<string> } => {
		const parts: string[] = [];
		const used = new Set<string>();
		for (const key of TITLE_KEYS) {
			if (used.has(key)) continue;
			const raw = item?.[key];
			if (raw === undefined || raw === null || String(raw).trim() === '') continue;
			parts.push(`${labelOf(key)}：${displayValue(raw)}`);
			used.add(key);
			if (parts.length >= 3) break;
		}
		return { text: parts.length ? parts.join(' · ') : `第 ${index + 1} 条`, keys: used };
	};

	const skuCodeSeen = new Set<string>();
	const addSkuPair = (node: any) => {
		const code = pickField(node, 'sku_code', 'skuCode', 'code');
		const name = pickField(node, 'sku_name', 'skuName', 'item_name', 'product_name');
		if (code && code !== name && !skuCodeSeen.has(code)) {
			skuCodeSeen.add(code);
			rows.push({ label: '物料', value: name ? `${code}（${name}）` : code });
		}
	};

	const walk = (node: any, depth: number, inDataQuality = false) => {
		if (depth > 4 || rows.length > 160) return;
		if (Array.isArray(node)) {
			const items = node.slice(0, 40);
			// 业务对象数组：逐条成组展示，每组独立去重，字段不再跨条目互相覆盖。
			const objectItems = items.filter(
				(it) => it && typeof it === 'object' && !Array.isArray(it)
					&& !('value' in it || 'unit' in it)
					&& Object.keys(it).some((k) => FIELD_LABELS[k] && !SKIP_KEYS.has(k)),
			);
			if (objectItems.length > 0 && objectItems.length === items.filter((it) => it !== null && it !== undefined).length) {
				objectItems.forEach((item, i) => {
					const { text, keys } = groupTitle(item, i);
					const sig = `group:${text}`;
					if (groupHeadersSeen.has(sig)) return;
					groupHeadersSeen.add(sig);
					activeSeen = new Set<string>();
					rows.push({ label: text, value: '', strong: true, groupHeader: true });
					Object.keys(item).forEach((k) => {
						if (keys.has(k) || k === 'warnings' || k.startsWith('_')) return;
						addRow(k, item[k]);
					});
				});
				activeSeen = seen;
				return;
			}
			// 非记录数组（数值/度量/标量）：保持原有逐项展示。
			items.forEach((item, i) => {
				if (item && typeof item === 'object' && !Array.isArray(item) && ('value' in item || 'unit' in item)) {
					addMeasure(`第${i + 1}项`, item);
				} else if (item && typeof item === 'object' && !Array.isArray(item)) {
					addSkuPair(item);
					Object.keys(item).forEach((k) => addRow(k, item[k]));
				} else if (item !== null && item !== undefined) {
					addRow(`第${i + 1}项`, item);
				}
			});
			activeSeen = seen;
			return;
		}
		if (!node || typeof node !== 'object') return;
		if (depth > 0) addSkuPair(node);
		Object.keys(node).forEach((k) => {
			if (SKIP_KEYS.has(k)) return;
			// P1-G：data_quality 内旧字段 confidence/recommendation_confidence 不渲染
			if (inDataQuality && (k === 'confidence' || k === 'recommendation_confidence')) return;
			if (k === 'sku_name' || k === 'skuName' || k === 'item_name' || k === 'product_name') return;
			const v = node[k];
			if (v && typeof v === 'object' && !Array.isArray(v) && ('value' in v || 'unit' in v)) {
				addMeasure(k, v);
			} else if (v && typeof v === 'object') {
				walk(v, depth + 1, k === 'data_quality');
			} else {
				addRow(k, v);
			}
		});
	};

	const body = parsed.data ?? parsed.suggestions;
	if (body) walk(body, 0);
	walk(parsed, 0);

	return { rows, warnings };
}


function humanizeLogDetail(raw: any): string {
	if (raw === null || raw === undefined) return '';
	if (typeof raw !== 'object' && typeof raw !== 'string') return String(raw);
	let obj: any = raw;
	if (typeof raw === 'string') {
		try { obj = JSON.parse(raw); } catch { return raw; }
	}
	if (!obj || typeof obj !== 'object') return String(obj);
	const parts: string[] = [];
	const topShown = new Set([
		'action', 'event', 'status', 'from_status', 'to_status', 'from', 'to',
		'actor', 'approver', 'created_at', 'timestamp', 'note', 'reason', 'detail',
		'suggestion_id', 'log_id', 'recorded_at',
		'suggestion_type', 'execution_type', 'external_id', 'external_no',
	]);
	Object.keys(obj).forEach((k) => {
		if (SKIP_KEYS.has(k) || topShown.has(k) || k.startsWith('_') || isTechnicalKey(k)) return;
		parts.push(`${labelOf(k)}：${displayValue(obj[k])}`);
	});
	return parts.join('；');
}


function logActionLabel(l: any): string {
	const a = String(l?.action || l?.event || '').toLowerCase();
	return ({
		create: '创建建议', approve: '批准', approved: '批准', reject: '驳回', rejected: '驳回',
		execute: '执行', executed: '执行', rollback: '执行后回滚', rolled_back: '执行后回滚',
		cancel: '撤销审批', cancelled: '撤销审批', retry: '失败重试', retry_after_approval: '失败重试',
		trace: '执行留痕', execution_trace: '执行留痕', fail: '执行失败', failed: '执行失败',
	} as Record<string, string>)[a] || '操作';
}


const humanDetail = computed(() => {
	const d: any = detail.value;
	if (!d) return { rows: [] as HumanRow[], warnings: [] as string[] };
	const suggestionType = String(d.suggestion_type || d.tool || '');
	// 库位建议应按“候选库位”分组，避免同一物料下连续重复出现编码/层号让人误以为数据重复。
	const preferredGroups = suggestionType === 'suggest_locations' || suggestionType === 'wms_recommend_putaway'
		? ['location_code', 'suggested_location']
		: undefined;
	const result = humanizeContent(d.content ?? d.content_json ?? d, preferredGroups);
	const args = d.arguments && typeof d.arguments === 'object' ? d.arguments : {};
	const metaKeys = [
		'as_of', 'algorithm_version', 'params_hash', 'total_count', 'returned_count',
		'truncated', 'reason_code', 'basis', 'source_inventory_limit', 'warnings',
	];
	const seen = new Set(result.rows.map((r) => `${r.label}=${r.value}`));
	for (const key of metaKeys) {
		if (args[key] === undefined || args[key] === null || args[key] === '') continue;
		const label = labelOf(key);
		const value = displayValue(args[key]);
		if (!value || value === '—' || value === '无') continue;
		const sig = `${label}=${value}`;
		if (seen.has(sig)) continue;
		seen.add(sig);
		result.rows.push({ label, value });
	}
	return result;
});


const humanTraces = computed(() => {
	const raw: any = traceData.value;
	const list: any[] = Array.isArray(raw) ? raw : (raw ? [raw] : []);
	return list.filter(Boolean).map((t: any) => {
		const d: any = t.detail && typeof t.detail === 'object' ? t.detail : {};
		const et = String(t.execution_type || '');
		return {
			title: et.startsWith('form_update_') ? '对话式修改' : et.startsWith('form_create_') ? '对话式新增' : executionLabel(et),
			no: pickField(t, 'external_no', 'externalNo') || (t.external_id != null ? `#${t.external_id}` : '—'),
			actor: t.actor || t.approver || '—',
			time: formatTime(t.recorded_at || t.created_at || t.executed_at),
			extra: pickField(d, 'message', 'waveNo', 'orderNo') || '',
		};
	});
});


async function loadOperationLog(silent = false) {
	operationLogLoading.value = true;
	try {
		const res: any = await aiApi.allExecutionTraces();
		const items: any[] = Array.isArray(res?.data?.items) ? res.data.items : [];
		operationLog.value = items.map((t: any) => {
			const d: any = t.detail && typeof t.detail === 'object' ? t.detail : {};
			const et = String(t.execution_type || '');
			return {
				log_id: t.log_id,
				title: et.startsWith('form_update_') ? '对话式修改' : et.startsWith('form_create_') ? '对话式新增' : executionLabel(et),
				no: pickField(t, 'external_no', 'externalNo') || (t.external_id != null ? `#${t.external_id}` : '—'),
				suggestionLabel: typeLabel(t.suggestion_type || ''),
				actor: actorLabel(t.actor),
				time: formatTime(t.created_at || t.recorded_at),
				message: pickField(d, 'message', 'waveNo', 'orderNo') || '',
			};
		});
	} catch (e: any) {
		if (!silent) ElMessage.error(friendlyError(e, '加载操作日志失败'));
	} finally {
		operationLogLoading.value = false;
	}
}


function switchToOperations() {
	activeSideTab.value = 'operations';
	void loadOperationLog(true);
}

function formatTime(v: any): string {
	if (!v) return '—';
	const d = new Date(v);
	if (Number.isNaN(d.getTime())) return humanizeDateTime(String(v));
	const p = (n: number) => String(n).padStart(2, '0');
	return `${d.getFullYear()}年${p(d.getMonth() + 1)}月${p(d.getDate())}日 ${p(d.getHours())}时${p(d.getMinutes())}分${p(d.getSeconds())}秒`;
}

const ACTOR_LABELS: Record<string, string> = {
	ai: '智能助手',
	'ai-copilot': '智能助手',
	'ai-copilot-eval': '智能助手测评台',
	'AI Copilot 测评台': '智能助手测评台',
	'ai-staleness-sweeper': '智能巡检',
	'ai-audit': '智能审计',
	admin: '系统管理员',
	system: '系统',
};

function actorLabel(actor: any): string {
	const text = String(actor ?? '').trim();
	if (!text) return '—';
	if (ACTOR_LABELS[text]) return ACTOR_LABELS[text];
	if (/^[a-z][a-z0-9._-]*$/i.test(text) && !/[一-龥]/.test(text)) return '智能助手';
	return text;
}

function statusLabel(s: string): string {
	const labels: Record<string, string> = { pending: '待审批', approved: '已批准', executed: '已执行', failed: '执行失败', rejected: '已驳回', cancelled: '已撤销审批', rolled_back: '执行后回滚' };
	// 审计留痕模式（audit_only）：executed 只表示审批流完成，未写业务库，避免客户误读为真实执行。
	const isAuditOnly = healthInfo.value?.execution_mode === 'audit_only';
	if (s === 'executed' && isAuditOnly) return AUDIT_ONLY_EXECUTED_LABEL;
	return labels[s] || s || '未知';
}


const TYPE_LABELS: Record<string, string> = {
	query_inventory: '库存查询',
	inventory_summary: '库存汇总',
	stock_movements: '库存流水',
	detect_anomalies: '异常检测',
	forecast_demand: '需求预测',
	forecast_labor: '人力预测',
	predict_stockout: '缺货预测',
	predict_fulfillment_risk: '履约风险预警',
	predict_maintenance: '设备维护预测',
	suggest_locations: '入库货位建议',
	suggest_pick_path: '拣货路径建议',
	suggest_replenishment: '补货建议',
	suggest_reslot: '货位优化建议',
	suggest_transfer: '跨仓调拨建议',
	suggest_waves: '出库波次建议',
	suggest_stocktake: '盘点建议',
	suggest_movement: '移库建议',
	list_records: '业务单据查询',
	wms_recommend_putaway: '上架库位推荐',
	wms_recommend_pick: '拣货货源推荐',
};

const EXECUTION_LABELS: Record<string, string> = {
	wave_created: '创建波次',
	wave_issued: '下发拣货任务',
	location_assigned: '分配库位',
	location_task_created: '创建设备任务',
	putaway_task_created: '创建上架任务',
	pick_task_created: '创建拣货任务',
	check_order_created: '创建盘点任务',
	movement_created: '创建移库任务',
	inbound_order_created: '创建入库单',
	reslot_done: '库位优化任务',
	ai_order_created: '生成执行工单',
	demand_followup_order: '需求预测跟进单',
	stockout_handle_order: '缺货预警处理单',
	replenishment_order: '补货执行单',
	transfer_handle_order: '跨仓调拨处理单',
	labor_plan_order: '人力排班跟进单',
	anomaly_handle_order: '异常处理单',
	fulfillment_risk_order: '履约风险处理单',
	maintenance_order: '设备维护工单',
	pick_path_order: '拣货路径执行单',
};

function typeLabel(s: string): string {
	return TYPE_LABELS[s] || 'AI 建议';
}

const typeOptions = [
	{ value: '', label: '全部类型' },
	...Array.from(SUGGESTION_TYPES).map((key) => ({ value: key, label: typeLabel(key) })),
];

function executionLabel(s: string): string {
	return EXECUTION_LABELS[s] || '执行操作';
}

function businessSummary(suggestionType: string, row: any): string {
	if (!row || typeof row !== 'object') return '';
	const t = String(suggestionType || '');
	const pick = (keys: string[]) => {
		for (const key of keys) {
			const v = row[key];
			if (v !== undefined && v !== null && v !== '') return v;
		}
		return undefined;
	};
	const text = (v: any) => (v === undefined || v === null ? '' : valueText(v));
	const dateText = (v: any) => (v === undefined || v === null ? '' : humanizeDateTime(valueText(v)));

	if (t === 'suggest_replenishment') {
		const fields: Array<[string[], string]> = [
			[['sku_code', 'sku_name', '物料编码', '物料名称'], '物料'],
			[['warehouse_code', 'warehouse_name', '仓库编码', '仓库名称'], '仓库'],
			[['suggested_qty', '建议数量', 'qty', 'quantity'], '建议补货'],
			[['available_qty', '可用量'], '可用量'],
			[['forecast_window_qty', '预测窗口需求', 'threshold_min_stock', '最低库存阈值'], '预测需求/阈值'],
			[['trigger', '触发原因'], '触发原因'],
		];
		const parts = fields.map(([keys, label]) => {
			const v = pick(keys);
			return v === undefined ? '' : `${label} ${text(v)}`;
		}).filter(Boolean);
		if (parts.length) return parts.join('，');
	}

	if (t === 'wms_recommend_putaway') {
		const fields: Array<[string[], string]> = [
			[['物料', 'sku_name', 'sku_code', '物料名称', '物料编码'], '物料'],
			[['应收数量', 'suggested_qty', 'qty'], '数量'],
			[['最终上架库位', 'suggested_location', 'target_location', 'location_code'], '建议库位'],
			[['命中策略', 'strategy_code', 'strategy'], '命中策略'],
			[['推荐理由', 'reason', 'description'], '理由'],
		];
		const parts = fields.map(([keys, label]) => {
			const v = pick(keys);
			return v === undefined ? '' : `${label} ${text(v)}`;
		}).filter(Boolean);
		if (parts.length) return parts.join('，');
	}

	if (t === 'predict_maintenance') {
		const parts = [
			pick(['device_name', 'device_code', '设备名称', '设备编码']),
			pick(['risk_level', '风险等级']),
			pick(['next_maintenance_window', '下次维护窗口']),
			pick(['reason', '原因', 'description']),
		].filter((v) => v !== undefined);
		if (parts.length) {
			return `设备 ${text(parts[0])}，风险 ${text(parts[1] || '未知')}${parts[2] ? `，建议 ${dateText(parts[2])} 前维护` : ''}${parts[3] ? `；${text(parts[3])}` : ''}`;
		}
	}

	if (t === 'predict_fulfillment_risk') {
		const order = pick(['order_no', 'doc_no', '订单号', '业务单号']);
		const hours = pick(['delay_hours', '延迟小时数']);
		const risk = pick(['risk_level', '风险等级']);
		const action = pick(['escalation', '处理建议', 'reason']);
		const parts = [order && `订单 ${text(order)}`, hours && `延误 ${text(hours)} 小时`, risk && `风险 ${text(risk)}`, action && text(action)].filter(Boolean);
		if (parts.length) return parts.join('，');
	}

	if (t === 'detect_anomalies') {
		const parts = [
			pick(['type', '类型']),
			pick(['doc_no', 'order_no', '单号']),
			pick(['sku_code', 'sku_name', '物料编码', '物料名称']),
			pick(['delta_qty', '差异量']),
			pick(['clue', '线索', 'reason', 'description']),
		].filter((v) => v !== undefined).map((v, i) => (i === 4 ? text(v) : text(v)));
		if (parts.length) return parts.join('，');
	}

	const priorityKeys = [
		'summary', 'reason', 'description', 'clue', 'escalation', 'trigger', '推荐理由',
		'risk_level', 'severity', 'type', 'sku_code', 'sku_name', 'doc_no', 'order_no',
		'device_name', 'device_code', 'warehouse_code', 'warehouse_name',
		'物料', '物料名称', '最终上架库位', 'suggested_location', 'target_location',
		'suggested_qty', '应收数量', 'qty', 'quantity', 'delta_qty', 'delay_hours',
		'available_qty', 'forecast_window_qty', 'location_code', 'next_maintenance_window',
	];
	const parts: string[] = [];
	for (const key of priorityKeys) {
		if (parts.length >= 3) break;
		const v = row[key];
		if (v === undefined || v === null || v === '') continue;
		const d = displayValue(v);
		if (!d || d === '—' || d === '无') continue;
		parts.push(`${labelOf(key)}：${d}`);
	}
	return parts.join('，');
}

function summaryOf(s: AiSuggestion): string {
	const c: any = s?.content;
	if (!c) return '暂无摘要';
	const parsed = parseContent(c);
	if (parsed && typeof parsed === 'object') {
		if (parsed.summary) return String(parsed.summary).slice(0, 90);
		if (parsed.reason || parsed.description) return String(parsed.reason || parsed.description).slice(0, 90);
		if (parsed.error) return `执行异常：${parsed.error}`;
		const arr = parsed.data ?? parsed.suggestions ?? parsed.rows;
		if (Array.isArray(arr)) {
			if (arr.length) {
				const first = arr[0];
				const biz = first && typeof first === 'object' ? businessSummary(String(s.suggestion_type || ''), first) : '';
				if (biz) return `${biz}${arr.length > 1 ? `，另有 ${arr.length - 1} 条` : ''}`.slice(0, 140);
			}
			return `${typeLabel(s.suggestion_type)} · ${arr.length} 条结果`;
		}
		const h = humanizeContent(parsed);
		if (h.rows.length) return h.rows.slice(0, 2).map((r) => `${r.label}：${r.value}`).join('，').slice(0, 100);
		return `${typeLabel(s.suggestion_type)} · 已生成建议`;
	}
	const text = String(c).trim();
	if (text.startsWith('{') || text.startsWith('[')) return `${typeLabel(s.suggestion_type)} · 已生成建议`;
	return text.slice(0, 100);
}

function _paramNames(t: AiToolMeta): string {
	const props = t?.parameters?.properties;
	const names = props && typeof props === 'object' ? Object.keys(props) : [];
	return names.length ? `参数：${names.join(' / ')}` : '无入参';
}

async function reloadDetail(id: number) {
	try {
		const [d, l] = await Promise.all([aiApi.suggestion(id), aiApi.suggestionLog(id)]);
		const dd: any = d.data as any;
		detail.value = dd?.suggestion ?? dd;
		const ll: any = l.data as any;
		approvalLog.value = Array.isArray(ll?.items) ? ll.items : [];
	} catch (e: any) {
		ElMessage.error(friendlyError(e, '加载建议详情失败'));
	}
}

function openGroup(group: { type: string; label: string; rows: AiSuggestion[] }) {
	groupTitle.value = group.label;
	groupRows.value = group.rows;
	groupVisible.value = true;
}

async function openSuggestionDetail(row: AiSuggestion) {
	// 详情窗是类型列表窗的子窗：关闭详情后仍回到类型列表，不把父窗一起收掉。
	detailVisible.value = true;
	detailRow.value = row;
	expandedId.value = row.id;
	detail.value = null;
	approvalLog.value = [];
	detailLoading.value = true;
	try {
		await reloadDetail(row.id);
	} finally {
		detailLoading.value = false;
	}
}

function onDetailClosed() {
	detailRow.value = null;
	expandedId.value = null;
}

function isBusy(id: number): boolean {
	return busyIds.value.includes(id);
}


async function postFallback(path: string, body: Record<string, unknown>) {
	const response = await fetch(`${AI_BASE}${path}`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body),
	});
	let payload: any = null;
	try {
		payload = await response.json();
	} catch {
		/* 预期降级：忽略可选读取失败并保留已有值 */
	}
	if (!response.ok) {
		const err: any = new Error(payload?.detail || `HTTP ${response.status}`);
		err.status = response.status;
		throw err;
	}
	return payload;
}

function needsFallback(e: any): boolean {
	return e?.response?.status === 422 || e?.response?.status === 400;
}

function track(id: number, on: boolean) {
	busyIds.value = on ? [...busyIds.value, id] : busyIds.value.filter((x) => x !== id);
}

async function approve(row: AiSuggestion) {
	let note: string;
	try {
		const r = await ElMessageBox.prompt('可填写审批备注（可选），确认后将按审计模式执行建议。', `批准建议 #${row.id}`, {
			confirmButtonText: '确认批准',
			cancelButtonText: '取消',
			inputPlaceholder: '例如：同意，按只读审计模式执行',
			inputType: 'textarea',
		});
		note = r.value || '';
	} catch {
		return;
	}
	track(row.id, true);
	try {
		try {
			await aiApi.approveSuggestion(row.id, APPROVER, note);
		} catch (e: any) {
			if (!needsFallback(e)) throw e;
			await postFallback(aiApi.path.approve(row.id), { approver: APPROVER, note });
		}
		ElMessage.success('已批准，执行结果可在建议详情中查看');
		await loadSuggestions(true);
		if (expandedId.value === row.id) await reloadDetail(row.id);
	} catch (e: any) {
		ElMessage.error(friendlyError(e, '批准建议失败'));
	} finally {
		track(row.id, false);
	}
}

async function reject(row: AiSuggestion) {
	let reason: string;
	try {
		const r = await ElMessageBox.prompt('请填写驳回原因，驳回后该建议不可再次审批。', `驳回建议 #${row.id}`, {
			confirmButtonText: '确认驳回',
			cancelButtonText: '取消',
			inputPlaceholder: '例如：与当前库存策略冲突',
			inputType: 'textarea',
			inputPattern: /\S+/,
			inputErrorMessage: '请填写驳回原因',
		});
		reason = r.value || '';
	} catch {
		return;
	}
	track(row.id, true);
	try {
		try {
			await aiApi.rejectSuggestion(row.id, reason, APPROVER);
		} catch (e: any) {
			if (!needsFallback(e)) throw e;
			await postFallback(aiApi.path.reject(row.id), { approver: APPROVER, reason });
		}
		ElMessage.success('已驳回该建议');
		await loadSuggestions(true);
		if (expandedId.value === row.id) await reloadDetail(row.id);
	} catch (e: any) {
		ElMessage.error(friendlyError(e, '驳回建议失败'));
	} finally {
		track(row.id, false);
	}
}

async function cancelApproval(row: AiSuggestion) {
	try {
		await ElMessageBox.confirm(`确认撤销建议 #${row.id} 的审批？该建议尚未执行，撤销后需重新发起。`, '撤销审批', {
			confirmButtonText: '确认撤销',
			cancelButtonText: '取消',
			type: 'warning',
		});
	} catch {
		return;
	}
	track(row.id, true);
	try {
		try {
			await aiApi.cancelSuggestion(row.id, APPROVER, '撤销审批');
		} catch (e: any) {
			if (!needsFallback(e)) throw e;
			await postFallback(aiApi.path.cancel(row.id), { actor: APPROVER, note: '撤销审批' });
		}
		ElMessage.success('已撤销审批');
		await loadSuggestions(true);
		if (expandedId.value === row.id) await reloadDetail(row.id);
	} catch (e: any) {
		ElMessage.error(friendlyError(e, '撤销审批失败'));
	} finally {
		track(row.id, false);
	}
}

async function retryExecution(row: AiSuggestion) {
	track(row.id, true);
	try {
		try {
			await aiApi.retrySuggestion(row.id, APPROVER, '执行失败后重新审批');
		} catch (e: any) {
			if (!needsFallback(e)) throw e;
			await postFallback(aiApi.path.retry(row.id), { actor: APPROVER, note: '执行失败后重新审批' });
		}
		await loadSuggestions(true);
		ElMessage.success('已回到待审批，请重新审核后再执行');
		if (expandedId.value === row.id) await reloadDetail(row.id);
	} catch (e: any) {
		ElMessage.error(friendlyError(e, '失败重试失败'));
	} finally {
		track(row.id, false);
	}
}

async function rollback(row: AiSuggestion) {
	try {
		await ElMessageBox.confirm(`确认回滚建议 #${row.id}？将按执行前快照反向写回业务库。`, '回滚建议', {
			confirmButtonText: '确认回滚',
			cancelButtonText: '取消',
			type: 'warning',
		});
	} catch {
		return;
	}
	track(row.id, true);
	try {
		try {
			await aiApi.rollbackSuggestion(row.id, APPROVER);
		} catch (e: any) {
			if (!needsFallback(e)) throw e;
			await postFallback(aiApi.path.rollback(row.id), { actor: APPROVER, note: '测评台回滚' });
		}
		ElMessage.success('已执行后回滚');
		await loadSuggestions(true);
		if (expandedId.value === row.id) await reloadDetail(row.id);
	} catch (e: any) {
		const status = e?.response?.status ?? e?.status;
		if (status === 409) {
			await loadSuggestions(true);
			if (expandedId.value === row.id) await reloadDetail(row.id);
			const fresh = suggestions.value.find((s) => s.id === row.id);
			ElMessage.warning(fresh?.status === 'rolled_back'
				? '该建议此前已执行后回滚，无需重复操作，列表已更新为最新状态'
				: friendlyError(e, '回滚失败'));
		} else {
			ElMessage.error(friendlyError(e, '回滚失败'));
		}
	} finally {
		track(row.id, false);
	}
}

// ============================================================================
// ============================================================================
type ExecResult = {
	externalId: string | number;
	externalNo: string;
	executionType: string;
	detail: Record<string, any>;
	message: string;
	warning?: string;
};


type PendingApproval = {
	id: number;
	label: string;
	status?: number;
	statusText?: string;
	warehouse?: string;
	reason: string;
	approved?: boolean;
	message?: string;
};
type BlockedError = Error & { blocked?: boolean; reasons?: string[]; pending?: PendingApproval[] };

function blocked(reasons: string[], pending?: PendingApproval[]): BlockedError {
	const e: BlockedError = new Error(reasons.join('；'));
	e.blocked = true;
	e.reasons = reasons;
	e.pending = pending;
	return e;
}

function escHtml(v: any): string {
	return String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' } as Record<string, string>)[c] || c);
}


function contentNodes(value: any, depth = 0, out: any[] = []): any[] {
	if (depth > 6 || out.length > 200) return out;
	if (Array.isArray(value)) {
		value.slice(0, 100).forEach((v) => contentNodes(v, depth + 1, out));
		return out;
	}
	if (value && typeof value === 'object') {
		out.push(value);
		Object.values(value).slice(0, 30).forEach((v) => {
			if (v && typeof v === 'object') contentNodes(v, depth + 1, out);
		});
	}
	return out;
}

function pickField(node: any, ...keys: string[]): string {
	for (const k of keys) {
		const v = node?.[k];
		if (v !== undefined && v !== null && String(v).trim()) return String(v).trim();
	}
	return '';
}


function collectOrderNumbers(row: AiSuggestion): string[] {
	const nums: string[] = [];
	contentNodes(row?.content).forEach((n) => {
		const raw = n.order_numbers ?? n.orderNumbers ?? n.order_nos;
		if (Array.isArray(raw)) raw.forEach((v) => { const s = String(v ?? '').trim(); if (s) nums.push(s); });
		else if (typeof raw === 'string' && raw.trim()) nums.push(raw.trim());
	});
	return Array.from(new Set(nums));
}


function canShowExecute(row: AiSuggestion): boolean {
	return (row.status === 'pending' || row.status === 'approved') && SUGGESTION_TYPES.has(row.suggestion_type);
}

function canShowTrace(row: AiSuggestion): boolean {
	return SUGGESTION_TYPES.has(row.suggestion_type);
}

function executionAvailability(row: AiSuggestion): { ok: boolean; reason: string } {
	const t = row?.suggestion_type || '';
	if (!SUGGESTION_TYPES.has(t)) return { ok: false, reason: '查询/其它非建议类记录不提供确认执行' };
	if (t === 'suggest_waves') {
		return collectOrderNumbers(row).length
			? { ok: true, reason: '' }
			: { ok: false, reason: '建议内容未包含 order_numbers，无法解析出库订单' };
	}
	const nodes = contentNodes(row?.content);
	if (t === 'suggest_reslot') {
		const ok = nodes.some((n) =>
			pickField(n, 'suggested_location', 'suggestedLocation', 'to_location', 'target_location') &&
			pickField(n, 'current_location', 'currentLocation', 'from_location', 'source_location'));
		return ok ? { ok: true, reason: '' } : { ok: false, reason: '缺少 current_location / suggested_location，无法生成移库任务' };
	}
	if (t === 'suggest_locations') {
		const ok = nodes.some((n) =>
			pickField(n, 'location_code', 'locationCode', 'to_location_code') &&
			pickField(n, 'container_code', 'containerCode', 'pallet_code', 'palletCode'));
		return ok ? { ok: true, reason: '' } : { ok: false, reason: '缺少托盘/容器编码（container_code），无法安全生成入库设备任务' };
	}
	if (t === 'wms_recommend_putaway') {
		const id = Number(row?.input_params?.inbound_order_id ?? 0);
		const hasFinal = contentNodes(row?.content).some((n) =>
			stepNumber(pickField(n, 'location_id', 'locationId')) > 0
			&& stepNumber(pickField(n, 'alloc_qty', 'allocQty', '应收数量')) > 0);
		return id > 0 && hasFinal
			? { ok: true, reason: '' }
			: { ok: false, reason: '缺少入库单编号或最终库位明细，无法按推荐生成上架任务' };
	}
	if (t === 'wms_recommend_pick') {
		const waveId = stepNumber(row?.input_params?.wave_id ?? row?.input_params?.WaveId);
		const orderId = stepNumber(row?.input_params?.outbound_order_id ?? row?.input_params?.OrderId);
		const hasFinal = contentNodes(row?.content).some((n) =>
			!!pickField(n, 'location_code', 'locationCode', '最终拣货库位')
			&& stepNumber(pickField(n, 'alloc_qty', 'allocQty', '建议出库数量')) > 0);
		return (waveId > 0 || orderId > 0) && hasFinal
			? { ok: true, reason: '' }
			: { ok: false, reason: '缺少波次/出库单编号或最终货源明细，无法按推荐创建出库任务' };
	}
	if (t === 'suggest_stocktake' || t === 'suggest_movement') {
		return row?.content != null
			? { ok: true, reason: '' }
			: { ok: false, reason: '建议内容为空，无法生成执行工单' };
	}
	if (AI_ORDER_META[t]) {
		return row?.content != null
			? { ok: true, reason: '' }
			: { ok: false, reason: '建议内容为空，无法生成执行工单' };
	}
	return { ok: false, reason: '该类型未登记执行策略，禁止确认写入' };
}

function _executionMark(id: number): string {
	const t = executionTraces[id];
	if (!t) return '';
	return pickField(t, 'external_no', 'externalNo') || (t.external_id != null ? `#${t.external_id}` : '');
}


function wmsPayload(res: any): any {
	const body = res?.data !== undefined ? res.data : res;
	if (body && typeof body === 'object' && Object.prototype.hasOwnProperty.call(body, 'code') && body.code !== 200) {
		const msg = body.message && typeof body.message === 'object' ? JSON.stringify(body.message) : body.message;
		throw new Error(`WMS 返回 code=${body.code}：${msg || '业务失败'}`);
	}
	return body && typeof body === 'object' && Object.prototype.hasOwnProperty.call(body, 'result') ? body.result : body;
}

function wmsErrorText(e: any): string {
	const d = e?.response?.data;
	if (d && typeof d === 'object') return String(d.message || d.detail || JSON.stringify(d.errors || '') || e?.message || '未知错误');
	return String(e?.message || e || '未知错误');
}

function escapeRegExp(text: string): string {
	return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function humanizeValidationCodes(text: string, state?: FormState | null): string {
	const pairs: Array<[string, string]> = [];
	for (const field of state?.fields || []) {
		for (const [key, label] of Object.entries(field.options || {})) {
			if (!key || /^\d+$/.test(key) || key === label) continue;
			pairs.push([key, String(label)]);
		}
	}
	pairs.sort((a, b) => b[0].length - a[0].length);
	let out = text;
	const seen = new Set<string>();
	for (const [key, label] of pairs) {
		if (seen.has(key)) continue;
		seen.add(key);
		out = out.replace(new RegExp(`\\b${escapeRegExp(key)}\\b`, 'g'), label);
	}
	out = out
		.replace(/「([^」]+)」不属于(.+?)可用规则，可用：([^\s。]+)/, '「$1」不适用于$2可选规则：$3')
		.replace(/(可选规则：)([^\s。]+)/, (_m, prefix: string, list: string) => `${prefix}${list.replace(/\//g, '、')}`);
	return out;
}

function customerValidationText(e: any, state?: FormState | null): string {
	let text = wmsErrorText(e).trim();
	text = text
		.replace(/^接口调用失败\s*[:：]?/, '')
		.replace(/^请求失败\s*[:：]?/, '')
		.replace(/^服务器错误\s*[:：]?/, '')
		.replace(/\s+/g, ' ')
		.trim();
	if (!text || text === '未知错误') {
		return '业务系统没有通过本次提交，请检查必填项、编号是否重复以及所选对象是否符合业务规则。';
	}

	const duplicate = text.match(/Duplicate entry\s+'([^']+)'\s+for key\s+'([^']+)'/i);
	if (duplicate) {
		const entry = duplicate[1];
		const key = duplicate[2];
		if (/aisle/i.test(key) || state?.form_key === 'aisle') {
			const withWarehouse = entry.match(/^\d+-(.+)$/);
			const code = withWarehouse ? withWarehouse[1] : entry;
			return `巷道编码 ${code} 在当前仓库下已经存在，请换一个巷道编码后重新提交。`;
		}
		const value = entry.length <= 32 ? entry : '';
		return value
			? `${value} 已存在，请更换编号或名称后重新提交。`
			: '填写的编号或名称已存在，请更换后重新提交。';
	}
	if (/already\s+exists/i.test(text)) {
		return '填写的编号或名称已存在，请更换后重新提交。';
	}
	if (/cannot be null|doesn't have a default value|is required/i.test(text)) {
		return '还有必填信息没有填写完整，请检查表单中标有星号的项目后重新提交。';
	}
	if (/foreign key constraint|constraint fails/i.test(text)) {
		return '所选关联对象不存在或已被停用，请重新选择后提交。';
	}
	if (/data too long/i.test(text)) {
		return '填写内容过长，请缩短后重新提交。';
	}
	if (/incorrect|invalid|truncated/i.test(text)) {
		return '填写内容格式不符合系统要求，请检查后重新提交。';
	}
	const finalText = text.length > 300 ? `${text.slice(0, 300)}…` : text;
	return humanizeValidationCodes(finalText, state);
}

function showBlockedReasons(title: string, reasons: string[]) {
	void ElMessageBox.alert(reasons.map((r) => `• ${escHtml(r)}`).join('<br/>'), title, {
		dangerouslyUseHTMLString: true,
		type: 'error',
		confirmButtonText: '我知道了',
	});
}


function outboundStatusText(st: number): string {
	return ({
		0: '草稿', 1: '待审核', 2: '已审核', 3: '拣货中', 4: '复核中',
		5: '已出库', 6: '已完成', 7: '已取消', 8: '已作废',
	} as Record<number, string>)[st] || `状态 ${st}`;
}


async function resolveOrderIds(orderNos: string[]): Promise<{ ids: number[]; orders: any[] }> {
	const reasons: string[] = [];
	const pending: PendingApproval[] = [];
	const ids: number[] = [];
	const orders: any[] = [];
	const warehouses = new Set<string>();
	for (const no of orderNos) {
		try {
			const page = wmsPayload(await wmsOutboundOrderApi.getPage({ keyword: no, page: 1, pageSize: 20 }));
			const items: any[] = Array.isArray(page?.items) ? page.items : [];
			const hit = items.find((o) => String(o?.orderNo ?? '').trim().toUpperCase() === no.toUpperCase());
			if (!hit) { reasons.push(`单号 ${no}：未查到出库订单`); continue; }
			const st = Number(hit.status);
			if (st !== 2) {
				const id = Number(hit.id);
				pending.push({
					id: Number.isFinite(id) ? id : 0,
					label: no,
					status: st,
					statusText: outboundStatusText(st),
					warehouse: hit.warehouseName ? String(hit.warehouseName) : (hit.warehouseCode ? String(hit.warehouseCode) : ''),
					reason: st === 1 ? '该订单尚未审核，审核通过后即可入波' : `当前状态不允许入波（需已审核）`,
				});
				reasons.push(`单号 ${no}：当前 ${outboundStatusText(st)}，需先审核`);
				continue;
			}
			const id = Number(hit.id);
			if (!Number.isFinite(id) || id <= 0) { reasons.push(`单号 ${no}：返回无效订单ID`); continue; }
			if (!ids.includes(id)) {
				ids.push(id);
				orders.push(hit);
				if (hit.warehouseId != null) warehouses.add(String(hit.warehouseId));
			}
		} catch (e: any) {
			reasons.push(`单号 ${no}：查询失败（${wmsErrorText(e)}）`);
		}
	}
	if (warehouses.size > 1) reasons.push('建议包含多个仓库的订单，WMS 要求同一波次必须同仓，请拆分后执行');
	if (reasons.length) throw blocked(reasons, pending.length ? pending : undefined);
	return { ids, orders };
}


async function resolveLocationId(code: string): Promise<number> {
	const page = wmsPayload(await wmsLocationApi.getPage({ keyword: code, page: 1, pageSize: 20 }));
	const items: any[] = Array.isArray(page?.items) ? page.items : [];
	const hit = items.find((l) => String(l?.code ?? '').trim().toUpperCase() === code.toUpperCase());
	if (!hit) throw blocked([`库位 ${code}：未查到匹配库位`]);
	const id = Number(hit.id);
	if (!Number.isFinite(id) || id <= 0) throw blocked([`库位 ${code}：返回无效库位ID`]);
	return id;
}

async function executeWave(row: AiSuggestion): Promise<ExecResult> {
	const orderNumbers = collectOrderNumbers(row);
	const { ids: orderIds } = await resolveOrderIds(orderNumbers);
	const name = `AI-${row.id}`;
	const waveId = Number(wmsPayload(await wmsWaveApi.addWave({ Name: name, OrderIds: orderIds })));
	if (!Number.isFinite(waveId) || waveId <= 0) throw new Error('波次已提交但未返回有效波次ID，请到波次管理核实后重试');
	let waveNo = `W${waveId}`;
	try {
		const d = wmsPayload(await wmsWaveApi.getDetail(waveId));
		waveNo = pickField(d, 'orderNo', 'waveNo', 'no') || waveNo;
	} catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }

	let issued = false;
	let warning = '';
	if (issueWaveMap[row.id] !== false) {
		try {
			wmsPayload(await wmsWaveApi.issue(waveId));
			issued = true;
		} catch (e: any) {
			warning = `波次 ${waveNo} 已创建，但下发拣货任务失败：${wmsErrorText(e)}。请到波次管理手动下发，勿重复点确认执行。`;
		}
	}
	return {
		externalId: waveId,
		externalNo: waveNo,
		executionType: 'wave_created',
		detail: { suggestionId: row.id, name, orderNumbers, orderIds, waveId, waveNo, issued },
		message: `已创建波次 ${waveNo}${issued ? '并下发拣货任务' : ''}；后续拣货、复核包装、正式出库需在 WMS 对应页面按实物完成`,
		warning,
	};
}

async function executeReslot(row: AiSuggestion): Promise<ExecResult> {
	const nodes = contentNodes(row?.content).filter((n) =>
		pickField(n, 'suggested_location', 'suggestedLocation', 'to_location', 'target_location') &&
		pickField(n, 'current_location', 'currentLocation', 'from_location', 'source_location'));
	if (!nodes.length) throw blocked(['建议内容缺少 current_location / suggested_location']);
	const tasks: any[] = [];
	const failed: string[] = [];
	const seen = new Set<string>();
	for (const n of nodes.slice(0, 10)) {
		const from = pickField(n, 'current_location', 'currentLocation', 'from_location', 'source_location');
		const to = pickField(n, 'suggested_location', 'suggestedLocation', 'to_location', 'target_location');
		const key = `${from}>${to}`;
		if (seen.has(key)) continue;
		seen.add(key);
		try {
			const locationId = await resolveLocationId(from);
			const targetLocationId = await resolveLocationId(to);
			const res = wmsPayload(await wmsRack3DApi.createTask({
				locationId, optType: 'Move', targetLocationId, remark: `AI Copilot 建议 #${row.id} 库位优化`,
			}));
			tasks.push({ from, to, taskId: res?.taskId ?? null, taskNo: pickField(res, 'taskNo', 'orderNo') });
		} catch (e: any) {
			failed.push(`${from} → ${to}：${e?.blocked ? (e.reasons || []).join('；') : wmsErrorText(e)}`);
		}
	}
	if (!tasks.length) throw blocked(failed.length ? failed : ['未能创建任何移库任务']);
	const first = tasks[0];
	return {
		externalId: first.taskId || first.taskNo || `suggestion-${row.id}`,
		externalNo: first.taskNo || (first.taskId ? `TASK-${first.taskId}` : `LOCAL-${row.id}`),
		executionType: 'location_task_created',
		detail: { suggestionId: row.id, tasks, reason: pickField(nodes[0], 'reason', 'expected_gain') },
		message: `已生成 ${tasks.length} 个移库设备任务（待下发执行）；设备执行完成后库位才会实际变化`,
		warning: failed.length ? `部分库位任务未创建：${failed.join('；')}` : undefined,
	};
}

async function executeLocation(row: AiSuggestion): Promise<ExecResult> {
	const nodes = contentNodes(row?.content).filter((n) =>
		pickField(n, 'location_code', 'locationCode', 'to_location_code') &&
		pickField(n, 'container_code', 'containerCode', 'pallet_code', 'palletCode'));
	if (!nodes.length) throw blocked(['建议内容缺少库位编码或托盘/容器编码']);
	const tasks: any[] = [];
	const failed: string[] = [];
	const seen = new Set<string>();
	for (const n of nodes.slice(0, 10)) {
		const code = pickField(n, 'location_code', 'locationCode', 'to_location_code');
		const containerCode = pickField(n, 'container_code', 'containerCode', 'pallet_code', 'palletCode');
		const key = `${code}>${containerCode}`;
		if (seen.has(key)) continue;
		seen.add(key);
		try {
			const locationId = await resolveLocationId(code);
			const res = wmsPayload(await wmsRack3DApi.createTask({
				locationId, optType: 'In', containerCode, remark: `AI Copilot 建议 #${row.id} 货位上架`,
			}));
			tasks.push({ location: code, containerCode, taskId: res?.taskId ?? null, taskNo: pickField(res, 'taskNo', 'orderNo') });
		} catch (e: any) {
			failed.push(`${code}/${containerCode}：${e?.blocked ? (e.reasons || []).join('；') : wmsErrorText(e)}`);
		}
	}
	if (!tasks.length) throw blocked(failed.length ? failed : ['未能创建任何入库设备任务']);
	const first = tasks[0];
	return {
		externalId: first.taskId || first.taskNo || `suggestion-${row.id}`,
		externalNo: first.taskNo || (first.taskId ? `TASK-${first.taskId}` : `LOCAL-${row.id}`),
		executionType: 'location_task_created',
		detail: { suggestionId: row.id, tasks, skuCode: pickField(nodes[0], 'sku_code', 'skuCode') },
		message: `已生成 ${tasks.length} 个入库设备任务（待下发执行）；设备执行并完成确认后库存才会实际变化`,
		warning: failed.length ? `部分上架任务未创建：${failed.join('；')}` : undefined,
	};
}


function aiOrderBusinessKey(row: AiSuggestion): string {
	const nodes = contentNodes(row?.content);
	const n = nodes[0] || {};
	const key = pickField(n, 'sku_code', 'skuCode', 'order_no', 'orderNo', 'doc_no', 'docNo', 'device_code', 'deviceCode', 'wave_no', 'waveNo', 'warehouse_code', 'warehouseCode');
	return key || `suggestion-${row.id}`;
}


function extractBusinessIds(row: AiSuggestion): Record<string, number> {
	const ids: Record<string, number> = {};
	const sources: any[] = [row?.input_params, ...contentNodes(row?.content)];
	const keys = [
		'putaway_task_id', 'putawayTaskId', 'check_order_id', 'checkOrderId',
		'movement_order_id', 'movementOrderId', 'inbound_order_id', 'inboundOrderId',
		'qc_order_id', 'qcOrderId', 'pick_task_id', 'pickTaskId', 'task_id', 'taskId',
		'wave_id', 'waveId', 'outbound_order_id', 'outboundOrderId', 'order_id', 'orderId',
		'inbound_detail_id', 'inboundDetailId',
	];
	for (const src of sources) {
		if (!src || typeof src !== 'object') continue;
		for (const key of keys) {
			const value = Number(src[key] ?? 0);
			if (value > 0 && !ids[key]) ids[key] = value;
		}
	}
	return {
		putawayTaskId: ids.putaway_task_id || ids.putawayTaskId || 0,
		checkOrderId: ids.check_order_id || ids.checkOrderId || 0,
		movementOrderId: ids.movement_order_id || ids.movementOrderId || 0,
		inboundOrderId: ids.inbound_order_id || ids.inboundOrderId || 0,
		inboundDetailId: ids.inbound_detail_id || ids.inboundDetailId || 0,
		qcOrderId: ids.qc_order_id || ids.qcOrderId || 0,
		pickTaskId: ids.pick_task_id || ids.pickTaskId || 0,
		taskId: ids.task_id || ids.taskId || 0,
		waveId: ids.wave_id || ids.waveId || 0,
		outboundOrderId: ids.outbound_order_id || ids.outboundOrderId || 0,
		orderId: ids.order_id || ids.orderId || 0,
	};
}


async function executeAiOrder(row: AiSuggestion): Promise<ExecResult> {
	const meta = AI_ORDER_META[row.suggestion_type];
	if (!meta) throw blocked([`建议类型 ${row.suggestion_type} 未登记执行工单策略`]);
	const businessKey = aiOrderBusinessKey(row).slice(0, 64);
	const idemKey = `${row.id}:${meta.executionType}:${businessKey}`.slice(0, 128);
	const payload = {
		suggestionId: row.id,
		suggestionType: row.suggestion_type,
		executionType: meta.executionType,
		source: 'ai-copilot',
		summary: summaryOf(row),
		content: row.content,
		confirmedAt: new Date().toISOString(),
	};
	const result = wmsPayload(await wmsAiExecutionApi.create({
		IdemKey: idemKey,
		SuggestionId: row.id,
		SuggestionType: row.suggestion_type,
		ExecutionType: meta.executionType,
		WarehouseId: Number(row.input_params?.warehouse_id ?? row.input_params?.warehouseId ?? 0) || null,
		SkuCode: aiOrderBusinessKey(row).slice(0, 64),
		Qty: null,
		Payload: payload,
		CreatedBy: APPROVER,
		Remark: `AI Copilot 建议 #${row.id} 确认生成${meta.title}`,
	}));
	const orderNo = pickField(result, 'orderNo', 'order_no') || `AIE-${row.id}`;
	return {
		externalId: pickField(result, 'id') || idemKey,
		externalNo: orderNo,
		executionType: meta.executionType,
		detail: { suggestionId: row.id, orderNo, idemKey, title: meta.title, businessKey, created: true, ...extractBusinessIds(row) },
		message: `已创建${meta.title} ${orderNo}（待处理，需业务人员按单执行）`,
	};
}

function executeSuggestion(row: AiSuggestion): Promise<ExecResult> {
	switch (row.suggestion_type) {
		case 'suggest_waves': return executeWave(row);
		case 'suggest_reslot': return executeReslot(row);
		case 'suggest_locations': return executeLocation(row);
		default: return executeAiOrder(row);
	}
}


async function postExecutionTrace(row: AiSuggestion, result: ExecResult): Promise<any | null> {
	const body = {
		actor: APPROVER,
		execution_type: result.executionType,
		external_id: result.externalId,
		external_no: result.externalNo,
		detail: { ...result.detail, message: result.message, warning: result.warning || '', executed_at: new Date().toISOString() },
	};
	const send = () => fetch(`${AI_BASE}${aiApi.path.executionTrace(row.id)}`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body),
	});
	try {
		let response = await send();
		if (response.status === 409 && row.status === 'pending') {
			try {
				try {
					await aiApi.approveSuggestion(row.id, APPROVER, '前端真实写库成功后登记执行留痕');
				} catch (e: any) {
					if (!needsFallback(e)) throw e;
					await postFallback(aiApi.path.approve(row.id), { approver: APPROVER, note: '前端真实写库成功后登记执行留痕' });
				}
				response = await send();
			} catch (e: any) {
				console.warn('[AI Copilot] 补审批失败，留痕降级为本地记录', row.id, e?.message || e);
			}
		}
		let payload: any = null;
		try { payload = await response.json(); } catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
		if (!response.ok) throw new Error(payload?.detail || `HTTP ${response.status}`);
		console.info('[AI Copilot] 执行留痕成功', row.id, payload);
		return payload;
	} catch (e: any) {
		console.warn('[AI Copilot] 留痕失败但真实执行已成功', row.id, e?.message || e);
		return null;
	}
}

function saveLocalTrace(row: AiSuggestion, result: ExecResult, remote: any | null) {
	const trace = {
		id: row.id,
		suggestion_id: row.id,
		actor: APPROVER,
		execution_type: result.executionType,
		external_id: result.externalId,
		external_no: result.externalNo,
		detail: result.detail,
		created_at: new Date().toISOString(),
		source: remote ? 'ai-service' : 'local',
	};
	executionTraces[row.id] = trace;
	try { localStorage.setItem(`${TRACE_KEY_PREFIX}${row.id}`, JSON.stringify(trace)); } catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
}

function hydrateTraces() {
	try {
		for (let i = 0; i < localStorage.length; i++) {
			const key = localStorage.key(i);
			if (!key || !key.startsWith(TRACE_KEY_PREFIX)) continue;
			const id = Number(key.slice(TRACE_KEY_PREFIX.length));
			const trace = JSON.parse(localStorage.getItem(key) || 'null');
			if (Number.isFinite(id) && trace) executionTraces[id] = trace;
		}
		for (let i = 0; i < localStorage.length; i++) {
			const key = localStorage.key(i);
			if (!key || !key.startsWith(CHAIN_PREFIX)) continue;
			const id = Number(key.slice(CHAIN_PREFIX.length));
			const saved = JSON.parse(localStorage.getItem(key) || 'null');
			if (Number.isFinite(id) && saved) {
				chainDone[id] = Array.isArray(saved.done) ? saved.done : [];
				chainCtx[id] = saved.ctx || {};
			}
		}
	} catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
}


function ensureChain(id: number | null) {
	if (!id) return null;
	const trace = executionTraces[id];
	if (!trace) return null;
	if (!chainDone[id]) {
		let saved: any = null;
		try { saved = JSON.parse(localStorage.getItem(`${CHAIN_PREFIX}${id}`) || 'null'); } catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
		chainDone[id] = Array.isArray(saved?.done)
			? saved.done
			: (Array.isArray(trace.detail?.chain_done) ? trace.detail.chain_done : []);
		chainCtx[id] = { ...(saved?.ctx || trace.detail?.chain_ctx || {}) };
	}
	const ctx = chainCtx[id];
	const d = trace.detail || {};
	if (!ctx.waveId && d.waveId) ctx.waveId = d.waveId;
	if (!ctx.tasks && Array.isArray(d.tasks)) ctx.tasks = d.tasks;
	if (!ctx.orderNumbers && Array.isArray(d.orderNumbers)) ctx.orderNumbers = d.orderNumbers;
	if (!ctx.recheckId && d.recheckId) ctx.recheckId = d.recheckId;
	for (const key of ['putawayTaskId', 'checkOrderId', 'movementOrderId', 'inboundOrderId', 'inboundDetailId', 'qcOrderId', 'pickTaskId', 'taskId', 'waveId', 'outboundOrderId', 'orderId', 'strategyCode', 'needQc', 'businessKey']) {
		if (!ctx[key] && d[key]) ctx[key] = d[key];
	}
	return ctx;
}

function chainFor(id: number | null) {
	if (!id) return null;
	const trace = executionTraces[id];
	if (!trace) return null;
	const rawDefs = CHAIN_DEFS[trace.execution_type];
	if (!rawDefs) return null;
	const ctx = ensureChain(id);
	if (!ctx) return null;
	const defs = rawDefs.filter((s) => {
		if (['qcStart', 'qcSubmit'].includes(s.input) && ctx.needQc === false) return false;
		if (s.input === 'issueSources' && !(ctx.waveId || ctx.orderId || ctx.outboundOrderId)) return false;
		return true;
	});
	const done = chainDone[id] || [];
	const next = defs.find((s) => !done.includes(s.key)) || null;
	return { defs, done, ctx, next };
}

function persistChain(id: number) {
	try {
		localStorage.setItem(`${CHAIN_PREFIX}${id}`, JSON.stringify({ done: chainDone[id] || [], ctx: chainCtx[id] || {} }));
	} catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
	const trace = executionTraces[id];
	if (trace) {
		trace.detail = { ...(trace.detail || {}), chain_done: chainDone[id] || [], chain_ctx: chainCtx[id] || {} };
		try { localStorage.setItem(`${TRACE_KEY_PREFIX}${id}`, JSON.stringify(trace)); } catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
	}
}


async function findRecheckId(ctx: Record<string, any>): Promise<number> {
	if (ctx.recheckId) return Number(ctx.recheckId);
	const keyword = String(ctx.orderNumbers?.[0] || ctx.outboundOrderNo || '').trim();
	if (!keyword) return 0;
	const page: any = wmsPayload(await wmsRecheckOrderApi.getPage({ keyword, page: 1, pageSize: 10 }));
	const items: any[] = Array.isArray(page?.items) ? page.items : [];
	const hit = items.find((r: any) => Number(r.status) !== 4) || items[0];
	const id = Number(hit?.id || 0);
	if (id) ctx.recheckId = id;
	return id;
}

function stepNumber(value: any): number {
	const num = Number(value);
	return Number.isFinite(num) ? num : 0;
}

async function refreshInboundContext(ctx: Record<string, any>) {
	const inboundId = stepNumber(ctx.inboundOrderId);
	if (!inboundId) return;
	try {
		const detail: any = wmsPayload(await wmsInboundOrderApi.getDetail(inboundId));
		const order = detail?.inboundOrder || detail || {};
		ctx.needQc = !!order.needQc;
		ctx.docNo = order.orderNo || ctx.docNo || '';
	} catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
	if (ctx.needQc && !ctx.qcOrderId) {
		try {
			const page: any = wmsPayload(await wmsQcOrderApi.getPage({ keyword: ctx.docNo, page: 1, pageSize: 10 }));
			const items: any[] = Array.isArray(page?.items) ? page.items : [];
			const hit = items.find((r) => Number(r.status) === 1) || items[0];
			if (hit?.id) ctx.qcOrderId = Number(hit.id);
		} catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
	}
	if (!ctx.putawayTaskId) {
		try {
			const page: any = wmsPayload(await wmsPutawayTaskApi.getPage({ keyword: ctx.docNo, page: 1, pageSize: 10 }));
			const items: any[] = Array.isArray(page?.items) ? page.items : [];
			const hit = items.find((r) => Number(r.status) === 1)
				|| items.find((r) => Number(r.inboundOrderId) === inboundId)
				|| items[0];
			if (hit?.id) ctx.putawayTaskId = Number(hit.id);
		} catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
	}
}

async function resolveManualPickSources(row: AiSuggestion, ctx: Record<string, any>): Promise<{ contentId: number; qty: number }[]> {
	const waveId = stepNumber(ctx.waveId);
	const orderId = stepNumber(ctx.orderId || ctx.outboundOrderId);
	const sources: any[] = wmsPayload(await wmsWaveApi.manualSources({
		waveId: waveId || undefined,
		orderId: orderId || undefined,
	})) || [];
	const finalRows = contentNodes(row?.content).filter((n) =>
		stepNumber(pickField(n, 'alloc_qty', 'allocQty', '建议出库数量')) > 0);
	if (!finalRows.length) throw new Error('AI 建议内容缺少可执行货源明细');
	const used = new Set<number>();
	const result: { contentId: number; qty: number }[] = [];
	for (const node of finalRows) {
		const locationCode = String(pickField(node, 'location_code', 'locationCode', '最终拣货库位') || '').trim();
		const containerCode = String(pickField(node, 'container_code', 'containerCode', '托盘') || '').trim();
		const batchNo = String(pickField(node, 'batch_no', 'batchNo', '批次') || '').trim();
		const skuId = stepNumber(pickField(node, 'sku_id', 'skuId'));
		const qty = stepNumber(pickField(node, 'alloc_qty', 'allocQty', '建议出库数量'));
		if (!locationCode || qty <= 0) throw new Error('AI 推荐货源缺少库位或数量');
		const hit = sources.find((s) => {
			const contentId = stepNumber(s?.contentId ?? s?.id);
			if (!contentId || used.has(contentId)) return false;
			if (String(s?.locationCode || s?.location?.code || '').trim() !== locationCode) return false;
			if (skuId && stepNumber(s?.skuId) !== skuId) return false;
			if (containerCode && String(s?.containerCode || '').trim() !== containerCode) return false;
			if (batchNo && String(s?.batchNo || '').trim() !== batchNo) return false;
			return true;
		});
		if (!hit) throw new Error(`未找到与 AI 推荐一致的装载行：${locationCode}`);
		const contentId = stepNumber(hit.contentId ?? hit.id);
		used.add(contentId);
		result.push({ contentId, qty });
	}
	return result;
}

function resolveManualPutawayAllocations(row: AiSuggestion, details: any[]): any[] {
	const finalRows = contentNodes(row?.content).filter((n) =>
		stepNumber(pickField(n, 'location_id', 'locationId')) > 0
		&& stepNumber(pickField(n, 'alloc_qty', 'allocQty', '应收数量')) > 0);
	if (!finalRows.length) return [];
	const grouped = new Map<number, any[]>();
	for (const node of finalRows) {
		const inboundDetailId = stepNumber(pickField(node, 'inbound_detail_id', 'inboundDetailId'));
		const skuId = stepNumber(pickField(node, 'sku_id', 'skuId'));
		const qty = stepNumber(pickField(node, 'alloc_qty', 'allocQty', '应收数量'));
		const batchNo = String(pickField(node, 'batch_no', 'batchNo') || '').trim();
		const locationId = stepNumber(pickField(node, 'location_id', 'locationId'));
		if (!locationId || qty <= 0) throw new Error('AI 推荐上架库位缺少库位或数量');
		const target = details.find((d) => Number(d?.id) === inboundDetailId)
			|| details.find((d) => skuId && Number(d?.skuId) === skuId
				&& (!batchNo || String(d?.batchNo || '').trim() === batchNo)
				&& stepNumber(d?.qty ?? d?.expectQty) === qty)
			|| details.find((d) => skuId && Number(d?.skuId) === skuId);
		if (!target?.id) throw new Error('未找到 AI 推荐对应的上架任务明细');
		const detailId = Number(target.id);
		const lines = grouped.get(detailId) || [];
		lines.push({ locationId, qty });
		grouped.set(detailId, lines);
	}
	const allocations: any[] = [];
	for (const [detailId, lines] of grouped) {
		const detail = details.find((d) => Number(d?.id) === detailId);
		const expected = stepNumber(detail?.expectQty ?? detail?.qty);
		const total = lines.reduce((sum, line) => sum + Number(line.qty || 0), 0);
		if (expected > 0 && Math.abs(total - expected) > 0.0001) {
			throw new Error(`上架明细 ${detailId} 的 AI 推荐数量与任务数量不一致`);
		}
		allocations.push({ detailId, lines });
	}
	return allocations;
}

async function openNextStep() {
	const id = traceSuggestionId.value;
	const chain = chainFor(id);
	if (!id || !chain?.next) return;
	nextStep.value = chain.next;
	nextStepVisible.value = true;
	nextStepLoading.value = true;
	nextRows.value = [];
	for (const k of Object.keys(nextForm)) delete nextForm[k];
	Object.assign(nextForm, {
		pickerUserName: currentUser.name || '',
		checkerUserName: currentUser.name || '',
		finish: false,
		packageCount: 1,
		reason: '',
		containerCode: '',
		orderNo: '',
		docNo: '',
		receiverUserName: currentUser.name || '',
		hasDiff: false,
	});
	try {
		const ctx = chain.ctx || {};
		switch (chain.next.input) {
			case 'issueSources': {
				const waveId = stepNumber(ctx.waveId);
				const orderId = stepNumber(ctx.orderId || ctx.outboundOrderId);
				if (!waveId && !orderId) throw new Error('缺少波次ID或出库订单ID，无法创建出库任务');
				break;
			}
			case 'pick': {
				let task: any = null;
				if (ctx.pickTaskId) {
					task = wmsPayload(await wmsPickTaskApi.getDetail(Number(ctx.pickTaskId)));
				} else if (ctx.waveId) {
					task = wmsPayload(await wmsWaveApi.getPickTask(Number(ctx.waveId)));
					if (task?.id) ctx.pickTaskId = task.id;
				}
				if (!task?.id) throw new Error('尚未找到拣货任务，请先完成建波或下发');
				nextRows.value = (task.details || []).map((d: any) => ({
					id: d.id,
					skuName: d.skuName,
					skuCode: d.skuCode,
					expectQty: d.expectQty ?? d.planQty ?? d.qty ?? 0,
					actualQty: 0,
				}));
				if (!nextRows.value.length) throw new Error('拣货任务没有明细，请先在 WMS 下发拣货任务');
				break;
			}
			case 'confirmPick': {
				if (!ctx.pickTaskId) throw new Error('缺少拣货任务ID');
				break;
			}
			case 'recheckStart':
			case 'recheckQty':
			case 'package':
			case 'ship': {
				const recheckId = await findRecheckId(ctx);
				if (!recheckId) throw new Error('未找到复核包装单，请先确认拣货完成');
				if (chain.next.input !== 'recheckStart') {
					const detail: any = wmsPayload(await wmsRecheckOrderApi.getDetail(recheckId));
					const order = detail?.outboundOrder || detail || {};
					nextForm.orderNo = order.orderNo || detail.orderNo || '';
					const details: any[] = order.details || [];
					if (chain.next.input === 'recheckQty') {
						nextRows.value = details.map((d: any) => ({
							id: d.id,
							skuName: d.skuName,
							skuCode: d.skuCode,
							pickedQty: d.pickedQty ?? 0,
							recheckQty: d.recheckQty ?? d.pickedQty ?? 0,
						}));
					} else {
						nextForm.hasDiff = details.some((d: any) =>
							(Number(d.expectQty ?? 0) - Number(d.pickedQty ?? 0) > 0) ||
							(Number(d.recheckQty ?? 0) > 0 && Number(d.pickedQty ?? 0) - Number(d.recheckQty ?? 0) > 0));
					}
				}
				break;
			}
			case 'inboundReceive': {
				const id = Number(ctx.inboundOrderId || 0);
				if (!id) throw new Error('缺少入库单ID，无法提交收货');
				const detail: any = wmsPayload(await wmsInboundOrderApi.getDetail(id));
				const order = detail?.inboundOrder || detail || {};
				ctx.needQc = !!order.needQc;
				nextForm.docNo = order.orderNo || '';
				nextRows.value = (order.details || []).map((d: any) => ({
					id: d.id,
					skuName: d.skuName,
					skuCode: d.skuCode,
					expectQty: d.expectQty ?? 0,
					actualQty: Number(d.recvQty ?? d.expectQty ?? 0),
				}));
				if (!nextRows.value.length) throw new Error('入库单没有明细，无法提交收货');
				break;
			}
			case 'qcStart':
			case 'qcSubmit': {
				const id = Number(ctx.qcOrderId || 0);
				if (!id) break;
				const detail: any = wmsPayload(await wmsQcOrderApi.getDetail(id));
				const order = detail?.qcOrder || detail || {};
				nextForm.docNo = order.orderNo || '';
				if (chain.next.input === 'qcSubmit') {
					nextRows.value = (order.details || []).map((d: any) => ({
						id: d.id,
						skuName: d.skuName,
						skuCode: d.skuCode,
						expectQty: d.qualifiedQty ?? d.qty ?? 0,
						qualifiedQty: Number(d.qualifiedQty ?? d.qty ?? 0),
					}));
					if (!nextRows.value.length) throw new Error('质检单没有明细，无法提交质检结果');
				}
				break;
			}
			case 'putawayIssue': {
				const id = Number(ctx.putawayTaskId || 0);
				if (!id) throw new Error('缺少上架任务ID，无法下发');
				const preview: any = wmsPayload(await wmsPutawayTaskApi.previewIssue(id));
				nextForm.docNo = pickField(preview, 'taskNo', 'orderNo') || `上架任务 ${id}`;
				ctx.strategyCode = pickField(preview, 'strategyCode') || ctx.strategyCode || '';
				const taskDetails: any[] = Array.isArray(preview?.details) ? preview.details : [];
				if (!taskDetails.length) throw new Error('上架预览未返回任务明细，无法确认最终库位');
				nextRows.value = taskDetails.map((d: any) => ({
					id: d.detailId || d.id,
					skuId: d.skuId,
					skuName: d.skuName,
					skuCode: d.skuCode,
					expectQty: d.qty ?? d.availableQty ?? 0,
					locationCode: d.toLocationCode || d.locationCode || '',
				}));
				break;
			}
			case 'checkStart':
			case 'checkInput':
			case 'checkFinish': {
				const id = Number(ctx.checkOrderId || 0);
				if (!id) throw new Error('缺少盘点单ID，无法继续盘点');
				const detail: any = wmsPayload(await wmsCheckOrderApi.getDetail(id));
				const order = detail?.checkOrder || detail || {};
				nextForm.docNo = order.orderNo || '';
				if (chain.next.input === 'checkInput') {
					nextRows.value = (order.details || []).map((d: any) => ({
						id: d.id,
						skuName: d.skuName,
						skuCode: d.skuCode,
						bookQty: d.bookQty ?? 0,
						realQty: Number(d.realQty ?? d.bookQty ?? 0),
					}));
					if (!nextRows.value.length) throw new Error('盘点单没有明细，无法录入实盘数');
				}
				break;
			}
			case 'movementAudit': {
				const id = Number(ctx.movementOrderId || 0);
				if (!id) throw new Error('缺少移库单ID，无法审核');
				const detail: any = wmsPayload(await wmsMovementApi.getDetail(id));
				nextForm.docNo = pickField(detail, 'orderNo') || `移库单 ${id}`;
				break;
			}
			case 'taskStart':
			case 'taskFinish': {
				const task = (ctx.tasks || [])[0];
				const taskId = Number(task?.taskId || 0);
				if (!taskId) throw new Error('缺少设备任务ID');
				ctx.taskId = taskId;
				nextForm.taskNo = task.taskNo || `TASK-${taskId}`;
				if (chain.next.input === 'taskStart') {
					try {
						const pre: any = wmsPayload(await wmsTaskApi.preflightStart(taskId));
						nextForm.needMovePallet = !!pre?.needMovePallet;
						nextForm.moveTargetLocationId = pre?.moveTargets?.[0]?.locationId;
						if (pre?.defaultContainerCode) nextForm.containerCode = pre.defaultContainerCode;
					} catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
				}
				break;
			}
		}
	} catch (e: any) {
		nextStepVisible.value = false;
		ElMessage.error(`加载下一步失败：${wmsErrorText(e)}`);
	} finally {
		nextStepLoading.value = false;
	}
}


async function submitNextStep() {
	const id = traceSuggestionId.value;
	const chain = chainFor(id);
	const step = nextStep.value;
	if (!id || !chain || !step) return;
	nextStepBusy.value = true;
	try {
		const ctx = chain.ctx || {};
		switch (step.input) {
			case 'issueSources': {
				const row = suggestions.value.find((s) => Number(s.id) === Number(id));
				if (!row) throw new Error('未找到原 AI 建议，无法读取最终货源');
				const manualSources = await resolveManualPickSources(row, ctx);
				const waveId = stepNumber(ctx.waveId);
				const orderId = stepNumber(ctx.orderId || ctx.outboundOrderId);
				if (waveId) {
					wmsPayload(await wmsWaveApi.issue(waveId, pickField(row.input_params, 'strategy_code', 'strategyCode') || ctx.strategyCode || undefined, manualSources));
					const task: any = wmsPayload(await wmsWaveApi.getPickTask(waveId));
					if (task?.id) ctx.pickTaskId = Number(task.id);
				} else if (orderId) {
					wmsPayload(await wmsWaveApi.issueByOrder(orderId, pickField(row.input_params, 'strategy_code', 'strategyCode') || ctx.strategyCode || undefined, manualSources));
					const finalRows = contentNodes(row.content);
					const orderNo = String(pickField(finalRows[0] || {}, '出库单号') || ctx.docNo || '');
					const page: any = wmsPayload(await wmsPickTaskApi.getPage({ keyword: orderNo, page: 1, pageSize: 10 }));
					const items: any[] = Array.isArray(page?.items) ? page.items : [];
					const task = items.find((t: any) => Number(t.outboundOrderId) === orderId) || items[0];
					if (task?.id) ctx.pickTaskId = Number(task.id);
				} else throw new Error('缺少波次ID或出库订单ID');
				break;
			}
			case 'pick': {
				const details = nextRows.value
					.filter((r) => Number(r.actualQty) > 0)
					.map((r) => ({ detailId: r.id, actualQty: Number(r.actualQty) }));
				if (!details.length && !nextForm.finish) throw new Error('请至少录入一行实拣数量');
				wmsPayload(await wmsPickTaskApi.submitPick({
					id: Number(ctx.pickTaskId),
					pickerUserId: currentUser.id,
					pickerUserName: String(nextForm.pickerUserName || currentUser.name || '').trim(),
					details,
					finish: !!nextForm.finish,
				}));
				break;
			}
			case 'confirmPick':
				wmsPayload(await wmsPickTaskApi.confirm(Number(ctx.pickTaskId)));
				break;
			case 'recheckStart':
				wmsPayload(await wmsRecheckOrderApi.start(Number(ctx.recheckId)));
				break;
			case 'recheckQty': {
				let saved = 0;
				for (const r of nextRows.value) {
					if (Number(r.recheckQty) > 0) {
						wmsPayload(await wmsRecheckOrderApi.saveRecheckQty({
							recheckOrderId: Number(ctx.recheckId), detailId: r.id, recheckQty: Number(r.recheckQty),
						}));
						saved++;
					}
				}
				if (!saved) throw new Error('请至少录入一行复核数量');
				break;
			}
			case 'package':
				wmsPayload(await wmsRecheckOrderApi.savePackage({
					id: Number(ctx.recheckId), packageCount: Number(nextForm.packageCount) || 1,
				}));
				break;
			case 'ship': {
				const reason = String(nextForm.reason || '').trim();
				if (nextForm.hasDiff && !reason) throw new Error('存在短拣缺口或复核差异，必须填写原因');
				wmsPayload(await wmsRecheckOrderApi.ship(Number(ctx.recheckId), reason || undefined));
				break;
			}
			case 'inboundReceive': {
				const details = nextRows.value
					.map((r) => ({ detailId: Number(r.id), recvQty: Number(r.actualQty) }))
					.filter((d) => d.recvQty > 0);
				if (!details.length) throw new Error('请至少录入一行实收数量');
				wmsPayload(await wmsInboundOrderApi.receive({
					id: Number(ctx.inboundOrderId),
					receiverUserName: String(nextForm.receiverUserName || currentUser.name || '').trim(),
					details,
				}));
				await refreshInboundContext(ctx);
				break;
			}
			case 'qcStart': {
				if (Number(ctx.qcOrderId) > 0) wmsPayload(await wmsQcOrderApi.start(Number(ctx.qcOrderId)));
				break;
			}
			case 'qcSubmit': {
				const details = nextRows.value
					.map((r) => ({ detailId: Number(r.id), passQty: Number(r.qualifiedQty), failQty: 0 }))
					.filter((d) => d.passQty > 0);
				if (!details.length) throw new Error('请至少录入一行合格数量');
				wmsPayload(await wmsQcOrderApi.submit({ id: Number(ctx.qcOrderId), details }));
				await refreshInboundContext(ctx);
				break;
			}
			case 'putawayIssue': {
				const taskId = Number(ctx.putawayTaskId);
				const suggestion = suggestions.value.find((s) => Number(s.id) === Number(id));
				const allocations = suggestion ? resolveManualPutawayAllocations(suggestion, nextRows.value) : [];
				wmsPayload(await wmsPutawayTaskApi.issue({
					id: taskId,
					strategyCode: ctx.strategyCode || '',
					operatorUserId: currentUser.id,
					operatorUserName: currentUser.name || '',
					allocations,
				}));
				try {
					const page: any = wmsPayload(await wmsTaskApi.getPage({
						keyword: String(nextForm.docNo || taskId), page: 1, pageSize: 5,
					}));
					const items: any[] = Array.isArray(page?.items) ? page.items : [];
					const task = items.find((t: any) => Number(t.status) === 1) || items[0];
					if (task?.id) ctx.tasks = [{ taskId: task.id, taskNo: task.taskNo || '' }];
				} catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
				break;
			}
			case 'checkStart': {
				const checkId = Number(ctx.checkOrderId);
				const detail: any = wmsPayload(await wmsCheckOrderApi.getDetail(checkId));
				const order: any = detail?.checkOrder || detail || {};
				const status = Number(order.status ?? -1);
				if (status !== 0) {
					nextForm.docNo = order.orderNo || nextForm.docNo || String(checkId);
					break;
				}
				try {
					wmsPayload(await wmsCheckOrderApi.start(checkId));
				} catch (e: any) {
					if (/只有待盘|已开始|盘点中/.test(String(e?.message || e))) {
						nextForm.docNo = order.orderNo || nextForm.docNo || String(checkId);
						break;
					}
					throw e;
				}
				break;
			}
			case 'checkInput': {
				const details = nextRows.value
					.map((r) => ({ detailId: Number(r.id), realQty: Number(r.realQty) }))
					.filter((d) => d.realQty >= 0);
				if (!details.length) throw new Error('盘点单没有可录入的明细');
				wmsPayload(await wmsCheckOrderApi.inputRealQty({ id: Number(ctx.checkOrderId), details }));
				break;
			}
			case 'checkFinish':
				wmsPayload(await wmsCheckOrderApi.finish(Number(ctx.checkOrderId)));
				break;
			case 'movementAudit': {
				const id = Number(ctx.movementOrderId);
				wmsPayload(await wmsMovementApi.audit(id));
				try {
					const page: any = wmsPayload(await wmsTaskApi.getPage({
						keyword: String(nextForm.docNo || id), page: 1, pageSize: 5,
					}));
					const items: any[] = Array.isArray(page?.items) ? page.items : [];
					const task = items.find((t: any) => Number(t.status) === 1) || items[0];
					if (task?.id) ctx.tasks = [{ taskId: task.id, taskNo: task.taskNo || '' }];
				} catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
				break;
			}
			case 'taskStart': {
				const taskId = Number(ctx.taskId);
				if (nextForm.needMovePallet) {
					wmsPayload(await wmsTaskApi.clearPalletForInbound({
						id: taskId, moveTargetLocationId: Number(nextForm.moveTargetLocationId) || 0,
					}));
				} else {
					const containerCode = String(nextForm.containerCode || '').trim();
					if (!containerCode) throw new Error('请输入托盘编码');
					wmsPayload(await wmsTaskApi.startDispatch({ id: taskId, containerCode }));
				}
				break;
			}
			case 'taskFinish':
				wmsPayload(await wmsRack3DApi.completeTask(Number(ctx.taskId)));
				break;
		}
		chainDone[id] = [...(chainDone[id] || []), step.key];
		persistChain(id);
		nextStepVisible.value = false;
		ElMessage.success(`${step.label}已完成，可在下方继续下一步`);
		await loadSuggestions(true);
	} catch (e: any) {
		ElMessage.error(`${step.label}失败：${wmsErrorText(e)}`);
	} finally {
		nextStepBusy.value = false;
	}
}

async function confirmExecute(row: AiSuggestion) {
	if (isBusy(row.id)) return;
	const availability = executionAvailability(row);
	if (!availability.ok) { ElMessage.warning(availability.reason); return; }
	const orderNos = row.suggestion_type === 'suggest_waves' ? collectOrderNumbers(row) : [];
	const lines = [
		`确认执行建议 #${row.id}（${typeLabel(row.suggestion_type)}）？`,
		'将真实写入 WMS 业务库（新建波次/设备任务/AI执行工单），此操作不可自动撤销。',
		...(orderNos.length ? [`涉及订单：${orderNos.join('、')}`] : []),
		...(row.suggestion_type === 'suggest_waves' ? [`同时下发拣货任务：${issueWaveMap[row.id] !== false ? '是' : '否'}`] : []),
	];
	try {
		await ElMessageBox.confirm(lines.map((l, i) => (i === 0 ? `<b>${escHtml(l)}</b>` : escHtml(l))).join('<br/>'), '二次确认 · 真实写入', {
			dangerouslyUseHTMLString: true,
			confirmButtonText: '确认执行',
			cancelButtonText: '取消',
			type: 'warning',
			customClass: 'copilot__confirm',
		});
	} catch { return; }

	track(row.id, true);
	try {
		const result = await executeSuggestion(row);
		const remote = await postExecutionTrace(row, result);
		saveLocalTrace(row, result, remote);
		if (result.warning) ElMessage.warning(result.warning);
		else ElMessage.success(result.message);
		await loadSuggestions(true);
		if (expandedId.value === row.id) await reloadDetail(row.id);
		await viewTrace(row);
	} catch (e: any) {
		if (e?.blocked && Array.isArray(e.reasons)) {
			if (Array.isArray(e.pending) && e.pending.length) {
				openApprovalDialog(row, e.pending, e.reasons);
			} else {
				showBlockedReasons('执行前校验未通过', e.reasons);
			}
		} else {
			ElMessage.error(`真实执行失败：${wmsErrorText(e)}`);
		}
	} finally {
		track(row.id, false);
	}
}


function openApprovalDialog(row: AiSuggestion, pending: PendingApproval[], reasons: string[]) {
	approvalRow.value = row;
	approvalItems.value = pending.map((p) => ({ ...p, approved: false, message: '' }));
	approvalReasonText.value = reasons.join('；');
	approvalVisible.value = true;
}


async function approvePending(item: PendingApproval) {
	if (!item.id) { ElMessage.error('该单据缺少有效ID，无法审核'); return; }
	approvalBusyIds.value = [...approvalBusyIds.value, item.id];
	try {
		wmsPayload(await wmsOutboundOrderApi.approve(item.id));
		item.approved = true;
		item.status = 2;
		item.statusText = '已审核';
		item.message = '审核通过，已具备入波条件';
		ElMessage.success(`${item.label} 审核通过`);
	} catch (e: any) {
		item.message = `审核失败：${wmsErrorText(e)}`;
		ElMessage.error(item.message);
	} finally {
		approvalBusyIds.value = approvalBusyIds.value.filter((x) => x !== item.id);
	}
}


async function viewApprovalDetail(item: PendingApproval) {
	approvalDetailOrder.value = item;
	approvalDetailVisible.value = true;
	approvalDetailLoading.value = true;
	approvalDetailRows.value = [];
	try {
		const d: any = wmsPayload(await wmsOutboundOrderApi.getDetail(item.id));
		const rows: HumanRow[] = [];
		const top = (k: string, v: any) => {
			if (v !== undefined && v !== null && String(v).trim()) rows.push({ label: k, value: String(v) });
		};
		top('单据编号', d?.orderNo ?? d?.order_no);
		top('当前状态', d?.status != null ? outboundStatusText(Number(d.status)) : '');
		top('仓库', d?.warehouseName ?? d?.warehouseCode);
		top('计划时间', formatTime(d?.planTime ?? d?.plan_time));
		top('承运商', d?.carrierCode ?? d?.carrier_code);
		top('创建时间', formatTime(d?.createTime ?? d?.create_time));
		const details: any[] = Array.isArray(d?.details) ? d.details : (Array.isArray(d?.items) ? d.items : []);
		details.slice(0, 12).forEach((line: any, i: number) => {
			const code = pickField(line, 'sku_code', 'skuCode', 'code');
			const name = pickField(line, 'sku_name', 'skuName', 'itemName', 'productName');
			const label = code ? `物料${i + 1}` : `明细${i + 1}`;
			const val = name ? `${code}（${name}）` : code;
			if (val) rows.push({ label, value: `${val}，数量 ${pickField(line, 'expect_qty', 'expectQty', 'qty') || '—'}` });
		});
		approvalDetailRows.value = rows;
	} catch (e: any) {
		approvalDetailRows.value = [{ label: '提示', value: `详情加载失败：${wmsErrorText(e)}` }];
	} finally {
		approvalDetailLoading.value = false;
	}
}


async function retryAfterApproval() {
	const unapproved = approvalItems.value.filter((x) => !x.approved);
	if (unapproved.length) {
		ElMessage.warning(`还有 ${unapproved.length} 项未审核通过，请先完成审核`);
		return;
	}
	const row = approvalRow.value;
	if (!row) { approvalVisible.value = false; return; }
	approvalVisible.value = false;
	approvalRetrying.value = true;
	track(row.id, true);
	try {
		const result = await executeSuggestion(row);
		const remote = await postExecutionTrace(row, result);
		saveLocalTrace(row, result, remote);
		if (result.warning) ElMessage.warning(result.warning);
		else ElMessage.success(result.message);
		await loadSuggestions(true);
		if (expandedId.value === row.id) await reloadDetail(row.id);
	} catch (e: any) {
		if (e?.blocked && Array.isArray(e.pending) && e.pending.length) {
			openApprovalDialog(row, e.pending, e.reasons);
		} else if (e?.blocked && Array.isArray(e.reasons)) {
			showBlockedReasons('执行前校验未通过', e.reasons);
		} else {
			ElMessage.error(`真实执行失败：${wmsErrorText(e)}`);
		}
	} finally {
		approvalRetrying.value = false;
		track(row.id, false);
	}
}

async function viewTrace(row: AiSuggestion) {
	traceSuggestionId.value = row.id;
	traceVisible.value = true;
	traceLoading.value = true;
	traceData.value = executionTraces[row.id] || null;
	traceError.value = '';
	try {
		const response = await fetch(`${AI_BASE}${aiApi.path.executionTrace(row.id)}`);
		if (response.status === 404) {
			traceError.value = 'AI 服务尚未提供执行留痕接口（404），当前显示本地执行记录';
			return;
		}
		if (!response.ok) { traceError.value = `加载留痕失败（HTTP ${response.status}），当前显示本地执行记录`; return; }
		let payload: any = null;
		try { payload = await response.json(); } catch { /* 预期降级：忽略可选读取失败并保留已有值 */ }
		traceData.value = payload?.trace ?? payload?.items ?? payload ?? executionTraces[row.id] ?? null;
	} catch {
		traceError.value = '无法连接 AI 服务（8100），当前显示本地执行记录';
	} finally {
		traceLoading.value = false;
	}
}

onMounted(() => {
	void loadHealth(true);
	void loadSuggestions(true);
	void loadTools(true);
	void loadOperationLog(true);
	void loadFormHints(true);
	healthTimer = window.setInterval(() => void loadHealth(true), 60000);
	void scrollToBottom();
	mittBus.on('clearWmsAiConversation', handleClearFromDialog);
});

onBeforeUnmount(() => {
	if (healthTimer !== null) window.clearInterval(healthTimer);
	mittBus.off('clearWmsAiConversation', handleClearFromDialog);
});
</script>

<style scoped>

.action-candidate-tip {
	padding: 8px 10px;
	margin-bottom: 10px;
	color: #606266;
	font-size: 13px;
	background: #f4f4f5;
	border-radius: 4px;
}

.copilot {
	--bg: #050a12;
	--panel: rgba(10, 18, 31, 0.86);
	--panel-solid: rgba(7, 13, 23, 0.94);
	--panel-border: rgba(122, 182, 232, 0.14);
	--panel-border-strong: rgba(97, 215, 255, 0.34);
	--line: rgba(122, 182, 232, 0.1);
	--text: #dce8f7;
	--text-dim: #8397ac;
	--text-mute: #65788e;
	--accent: #61d7ff;
	--accent-2: #4d8dff;
	--mint: #35e0b0;
	--warn: #f2b21c;
	--danger: #ff6b7d;
	--ok: #3ddc84;
	position: relative;
	display: flex;
	flex-direction: column;
	height: 100vh;
	min-height: 620px;
	overflow: hidden;
	background: radial-gradient(ellipse 80% 55% at 50% -10%, rgba(29, 63, 104, 0.55) 0%, rgba(10, 18, 31, 0.96) 46%, #05080e 100%);
	color: var(--text);
	font-family: 'Barlow', 'Segoe UI', 'Microsoft YaHei', system-ui, sans-serif;
	-webkit-font-smoothing: antialiased;

	&.is-dialog {
		height: 100%;
		min-height: 0;
		border-radius: 12px;
	}
}

.copilot :deep(.el-button) {
	border-radius: 7px;
	font-weight: 500;
	transition: transform 0.18s ease, box-shadow 0.18s ease, background 0.18s ease, border-color 0.18s ease, color 0.18s ease;
}
.copilot :deep(.el-button:not(.is-disabled):not(.is-loading):hover) {
	transform: translateY(-1px);
}
.copilot :deep(.el-input__wrapper) {
	background: rgba(4, 10, 19, 0.55);
	box-shadow: 0 0 0 1px rgba(122, 182, 232, 0.16) inset;
	transition: box-shadow 0.18s ease, background 0.18s ease;
}
.copilot :deep(.el-input__wrapper:hover) {
	background: rgba(6, 14, 26, 0.72);
	box-shadow: 0 0 0 1px rgba(97, 215, 255, 0.32) inset;
}
.copilot :deep(.el-input__wrapper.is-focus) {
	background: rgba(6, 14, 26, 0.82);
	box-shadow: 0 0 0 1px rgba(97, 215, 255, 0.55) inset, 0 0 0 3px rgba(97, 215, 255, 0.08);
}
.copilot :deep(.el-input__inner) {
	color: var(--text);
}
.copilot :deep(.el-input__inner::placeholder) {
	color: var(--text-mute);
}
.copilot :deep(.el-select__wrapper) {
	background: rgba(8, 16, 28, 0.9);
	box-shadow: 0 0 0 1px rgba(122, 182, 232, 0.18) inset;
}
.copilot :deep(.el-select__placeholder),
.copilot :deep(.el-select__selected-item) {
	color: var(--text);
}
.copilot :deep(.el-button--primary) {
	background: linear-gradient(135deg, #1a8fc7, #3aa7ff);
	border-color: rgba(97, 215, 255, 0.6);
	color: #04121a;
	font-weight: 600;
	box-shadow: 0 4px 16px rgba(97, 215, 255, 0.24);
}
.copilot :deep(.el-button--primary:hover) {
	background: linear-gradient(135deg, #38b4e8, #69c5ff);
}


.copilot__bar {
	position: relative;
	z-index: 5;
	height: 62px;
	flex: 0 0 62px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 0 20px;
	background: linear-gradient(180deg, rgba(9, 17, 30, 0.94), rgba(8, 15, 26, 0.78));
	border-bottom: 1px solid rgba(122, 182, 232, 0.1);
	backdrop-filter: blur(16px) saturate(140%);
	flex-wrap: wrap;
}
.copilot__bar::after {
	content: '';
	position: absolute;
	left: 16px;
	right: 16px;
	bottom: 0;
	height: 1px;
	background: linear-gradient(90deg, transparent, rgba(97, 215, 255, 0.55) 18%, rgba(77, 141, 255, 0.35) 55%, rgba(242, 178, 28, 0.28) 82%, transparent);
	pointer-events: none;
}
.copilot__brand {
	display: flex;
	align-items: center;
	gap: 12px;
	min-width: 0;
}
.copilot__logo {
	position: relative;
	overflow: hidden;
	width: 38px;
	height: 38px;
	flex: 0 0 38px;
	display: grid;
	place-items: center;
	border-radius: 10px;
	font-weight: 800;
	font-size: 13px;
	letter-spacing: 0.6px;
	color: #04121a;
	background: linear-gradient(140deg, #8ce9ff, #3aa7ff 70%);
	box-shadow: 0 0 20px rgba(97, 215, 255, 0.38), inset 0 1px 0 rgba(255, 255, 255, 0.55);
}
.copilot__logo::after {
	content: '';
	position: absolute;
	inset: 0;
	background: linear-gradient(135deg, rgba(255, 255, 255, 0.35), transparent 45%);
	pointer-events: none;
}
.copilot__brand-text {
	display: flex;
	flex-direction: column;
	line-height: 1.25;
	min-width: 0;
}
.copilot__brand-text strong {
	font-size: 15px;
	letter-spacing: 0.4px;
	color: #eaf4ff;
}
.copilot__brand-text small {
	font-size: 11px;
	color: var(--text-dim);
	letter-spacing: 0.4px;
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.copilot__stats {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.copilot__chip {
	display: flex;
	align-items: center;
	gap: 7px;
	height: 28px;
	padding: 0 11px;
	border-radius: 20px;
	font-size: 11.5px;
	color: var(--text-dim);
	background: rgba(97, 215, 255, 0.06);
	border: 1px solid rgba(97, 215, 255, 0.14);
	box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
	white-space: nowrap;
}
.copilot__chip[data-state='online'] .copilot__dot {
	color: var(--ok);
}
.copilot__chip[data-state='degraded'] .copilot__dot {
	color: var(--warn);
}
.copilot__dot {
	width: 7px;
	height: 7px;
	border-radius: 50%;
	color: var(--danger);
	background: currentColor;
	box-shadow: 0 0 8px currentColor;
}
.copilot__num {
	background: none;
	box-shadow: none;
	width: auto;
	height: auto;
	color: var(--accent);
	font-weight: 700;
	font-size: 12px;
	font-style: normal;
	text-shadow: 0 0 12px rgba(97, 215, 255, 0.38);
	font-variant-numeric: tabular-nums;
}
.copilot__num.is-ok {
	color: var(--mint);
	text-shadow: 0 0 12px rgba(53, 224, 176, 0.34);
}
.copilot__num.is-warn {
	color: var(--warn);
	text-shadow: 0 0 12px rgba(242, 178, 28, 0.34);
}


.copilot__body {
	flex: 1;
	min-height: 0;
	display: flex;
	gap: 16px;
	padding: 16px;
}
.copilot__chat {
	flex: 1;
	min-width: 0;
	display: flex;
	flex-direction: column;
	border-radius: 12px;
	background: linear-gradient(180deg, rgba(12, 21, 36, 0.86), rgba(7, 13, 24, 0.88));
	border: 1px solid var(--panel-border);
	box-shadow: 0 22px 50px rgba(0, 0, 0, 0.42), inset 0 1px 0 rgba(255, 255, 255, 0.03);
	backdrop-filter: blur(16px) saturate(140%);
	overflow: hidden;
}
.copilot__chat-head {
	height: 50px;
	flex: 0 0 50px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	padding: 0 16px;
	border-bottom: 1px solid var(--line);
}

.copilot.is-dialog .copilot__chat-head {
	display: none;
}
.copilot__chat-title {
	display: flex;
	align-items: center;
	gap: 8px;
	min-width: 0;
}
.copilot__title-dot {
	width: 6px;
	height: 6px;
	border-radius: 50%;
	background: var(--accent);
	box-shadow: 0 0 10px var(--accent);
}
.copilot__chat-title strong {
	font-size: 13px;
	letter-spacing: 0.5px;
	color: #eaf4ff;
}
.copilot__chat-sub {
	font-size: 11px;
	color: var(--text-mute);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.copilot__chat-actions {
	display: flex;
	align-items: center;
	gap: 8px;
	flex: 0 0 auto;
}
.copilot__mode-pill {
	padding: 3px 9px;
	border-radius: 999px;
	font-size: 10.5px;
	color: #f7cf80;
	background: rgba(242, 178, 28, 0.1);
	border: 1px solid rgba(242, 178, 28, 0.3);
}


.copilot__messages {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	padding: 18px 20px 8px;
	scrollbar-width: thin;
	scrollbar-color: rgba(97, 215, 255, 0.24) transparent;

	background-image:
		radial-gradient(ellipse 60% 45% at 50% 30%, rgba(77, 141, 255, 0.10) 0%, transparent 72%),
		linear-gradient(rgba(97, 215, 255, 0.035) 1px, transparent 1px),
		linear-gradient(90deg, rgba(97, 215, 255, 0.035) 1px, transparent 1px);
	background-size: 100% 100%, 36px 36px, 36px 36px;
}
.copilot__messages::-webkit-scrollbar,
.copilot__side-body::-webkit-scrollbar,
.copilot__raw::-webkit-scrollbar {
	width: 6px;
	height: 6px;
}
.copilot__messages::-webkit-scrollbar-track,
.copilot__side-body::-webkit-scrollbar-track,
.copilot__raw::-webkit-scrollbar-track {
	background: transparent;
}
.copilot__messages::-webkit-scrollbar-thumb,
.copilot__side-body::-webkit-scrollbar-thumb,
.copilot__raw::-webkit-scrollbar-thumb {
	background: rgba(97, 215, 255, 0.2);
	border-radius: 999px;
}
.copilot__messages::-webkit-scrollbar-thumb:hover,
.copilot__side-body::-webkit-scrollbar-thumb:hover,
.copilot__raw::-webkit-scrollbar-thumb:hover {
	background: rgba(97, 215, 255, 0.42);
}
.copilot__row {
	display: flex;
	gap: 10px;
	margin-bottom: 18px;
	align-items: flex-start;
}
.copilot__row.is-user {
	flex-direction: row-reverse;
}
.copilot__avatar {
	width: 30px;
	height: 30px;
	flex: 0 0 30px;
	display: grid;
	place-items: center;
	border-radius: 9px;
	font-size: 11px;
	font-weight: 700;
	color: #04121a;
	background: linear-gradient(140deg, #8ce9ff, #3aa7ff 70%);
	box-shadow: 0 0 14px rgba(97, 215, 255, 0.25);
}
.copilot__row.is-user .copilot__avatar {
	background: linear-gradient(140deg, #ffd37a, #f2b21c 75%);
	box-shadow: 0 0 14px rgba(242, 178, 28, 0.25);
}
.copilot__bubble {
	max-width: min(820px, 86%);
	min-width: 0;
	padding: 11px 14px;
	border-radius: 11px;
	background: rgba(13, 24, 39, 0.82);
	border: 1px solid rgba(122, 182, 232, 0.14);
	box-shadow: 0 10px 28px rgba(0, 0, 0, 0.28);
}
.copilot__row.is-user .copilot__bubble {
	background: rgba(242, 178, 28, 0.08);
	border-color: rgba(242, 178, 28, 0.22);
}
.copilot__meta {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 6px;
	font-size: 10.5px;
	color: var(--text-mute);
}
.copilot__meta b {
	color: #a9c1e0;
	font-size: 11px;
}
.copilot__mode {
	padding: 1px 6px;
	border-radius: 999px;
	background: rgba(97, 215, 255, 0.08);
	border: 1px solid rgba(97, 215, 255, 0.16);
	color: #9edcff;
}
.copilot__text {
	white-space: pre-wrap;
	word-break: break-word;
	line-height: 1.75;
	font-size: 13px;
	color: var(--text);
}
.copilot__text.is-error {
	color: #ff93a0;
}

.copilot__answer-title {
	font-size: 13px;
	line-height: 1.6;
	color: var(--text);
	margin-bottom: 7px;
}
.copilot__table-wrap {
	max-width: 100%;
	max-height: 260px;
	overflow: auto;
	margin: 6px 0;
	border: 1px solid rgba(97, 215, 255, 0.18);
	border-radius: 8px;
	background: rgba(12, 26, 46, 0.55);
	box-shadow: inset 0 0 24px rgba(20, 110, 180, 0.06);
}
.copilot__answer-table {
	width: 100%;
	border-collapse: collapse;
	font-size: 12px;
	white-space: nowrap;
}
.copilot__answer-table th {
	position: sticky;
	top: 0;
	z-index: 1;
	padding: 7px 10px;
	text-align: left;
	font-weight: 600;
	letter-spacing: 0.3px;
	color: #9edcff;
	background: rgba(97, 215, 255, 0.12);
	border-bottom: 1px solid rgba(97, 215, 255, 0.24);
}
.copilot__answer-table td {
	padding: 6px 10px;
	color: var(--text);
	border-bottom: 1px solid rgba(122, 182, 232, 0.09);
}
.copilot__answer-table tbody tr:nth-child(even) {
	background: rgba(97, 215, 255, 0.03);
}
.copilot__answer-table tbody tr:hover {
	background: rgba(97, 215, 255, 0.09);
}
.copilot__answer-table tbody tr:last-child td {
	border-bottom: none;
}
.copilot__answer-footer {
	margin-top: 6px;
	font-size: 11px;
	color: var(--text-mute);
}
.copilot__thinking {
	display: flex;
	align-items: center;
	gap: 5px;
	margin-top: 8px;
	font-size: 11px;
	color: var(--accent);
}
.copilot__thinking i {
	width: 4px;
	height: 4px;
	border-radius: 50%;
	background: var(--accent);
	box-shadow: 0 0 8px var(--accent);
	animation: copilot-pulse 1.1s infinite ease-in-out;
}
.copilot__thinking i:nth-child(2) {
	animation-delay: 0.15s;
}
.copilot__thinking i:nth-child(3) {
	animation-delay: 0.3s;
	margin-right: 5px;
}
@keyframes copilot-pulse {
	0%, 100% { opacity: 0.25; transform: translateY(0); }
	50% { opacity: 1; transform: translateY(-2px); }
}
.copilot__tools {
	margin-top: 10px;
	padding-top: 9px;
	border-top: 1px dashed rgba(122, 182, 232, 0.16);
}
.copilot__tools-title {
	margin-bottom: 7px;
	font-size: 10.5px;
	letter-spacing: 1px;
	color: var(--text-dim);
}
.copilot__tool {
	margin-bottom: 6px;
	border-radius: 7px;
	background: rgba(4, 10, 19, 0.55);
	border: 1px solid rgba(122, 182, 232, 0.12);
	overflow: hidden;
}
.copilot__tool-head {
	display: flex;
	align-items: center;
	gap: 8px;
	padding: 7px 10px;
	cursor: pointer;
	transition: background 0.18s ease;
}
.copilot__tool-head:hover {
	background: rgba(97, 215, 255, 0.06);
}
.copilot__tool-icon {
	color: var(--accent);
	font-size: 12px;
}
.copilot__tool-name {
	font-size: 11.5px;
	color: #cfe8ff;
	white-space: nowrap;
}
.copilot__tool-flag {
	flex: 0 0 auto;
	font-size: 10px;
	padding: 1px 6px;
	border-radius: 999px;
	background: rgba(61, 220, 132, 0.12);
	color: #6ce0a0;
	border: 1px solid rgba(61, 220, 132, 0.3);
}
.copilot__tool-flag[data-ok='false'] {
	background: rgba(255, 107, 125, 0.12);
	color: #ff93a0;
	border-color: rgba(255, 107, 125, 0.34);
}
.copilot__tool-sum {
	flex: 1;
	min-width: 0;
	font-size: 10.5px;
	color: var(--text-dim);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.copilot__tool-caret {
	flex: 0 0 auto;
	font-size: 10px;
	color: var(--accent);
}
.copilot__raw {
	margin: 0;
	padding: 10px 12px;
	max-height: 240px;
	overflow: auto;
	font-size: 10.5px;
	line-height: 1.6;
	color: #9fc7e8;
	background: rgba(2, 7, 14, 0.88);
	border-top: 1px solid rgba(122, 182, 232, 0.12);
	white-space: pre-wrap;
	word-break: break-word;
}


.copilot__composer {
	flex: 0 0 auto;
	padding: 10px 16px 14px;
	border-top: 1px solid var(--line);
	background: rgba(8, 15, 27, 0.62);
}
.copilot__quick {
	display: flex;
	align-items: center;
	gap: 7px;
	flex-wrap: wrap;
	margin-bottom: 9px;
}
.copilot__quick-label {
	font-size: 10.5px;
	letter-spacing: 1px;
	color: var(--text-mute);
}
.copilot__quick-chip {
	padding: 5px 12px;
	border-radius: 999px;
	font-size: 11px;
	color: #bcd6ef;
	background: linear-gradient(180deg, rgba(97, 215, 255, 0.12), rgba(77, 141, 255, 0.06));
	border: 1px solid rgba(97, 215, 255, 0.22);
	box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
	cursor: pointer;
	transition: all 0.18s ease;
}
.copilot__quick-chip:hover:not(:disabled) {
	color: #dff3ff;
	border-color: rgba(97, 215, 255, 0.5);
	box-shadow: 0 0 12px rgba(97, 215, 255, 0.16);
	transform: translateY(-1px);
}
.copilot__quick-chip:disabled {
	opacity: 0.45;
	cursor: not-allowed;
}
.copilot__input-box {
	position: relative;
	border-radius: 12px;
	background: linear-gradient(180deg, rgba(7, 17, 31, 0.78), rgba(4, 10, 19, 0.62));
	border: 1px solid rgba(97, 215, 255, 0.18);
	padding: 9px 12px 10px;
	box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04), 0 8px 24px rgba(0, 0, 0, 0.24);
}
.copilot__input-box::before {
	content: '';
	position: absolute;
	left: 0;
	top: 12px;
	bottom: 12px;
	width: 2px;
	border-radius: 2px;
	background: linear-gradient(180deg, transparent, var(--accent), transparent);
	box-shadow: 0 0 10px rgba(97, 215, 255, 0.55);
}
.copilot__input-box:focus-within {
	border-color: rgba(97, 215, 255, 0.62);
	box-shadow: 0 0 0 3px rgba(97, 215, 255, 0.1), 0 0 24px rgba(97, 215, 255, 0.18), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.copilot__input-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	margin-bottom: 6px;
}
.copilot__input-head span {
	display: flex;
	align-items: center;
	gap: 6px;
	font-size: 10.5px;
	font-weight: 600;
	letter-spacing: 0.8px;
	color: #9fe9ff;
}
.copilot__input-head i {
	width: 6px;
	height: 6px;
	border-radius: 50%;
	background: var(--accent);
	box-shadow: 0 0 10px var(--accent);
}
.copilot__input-head em {
	font-style: normal;
	font-size: 9.5px;
	color: var(--text-mute);
}
.copilot :deep(.el-textarea__inner) {
	min-height: 58px;
	padding: 10px 12px;
	border-radius: 9px;
	background: linear-gradient(180deg, rgba(8, 18, 32, 0.94), rgba(5, 12, 22, 0.94));
	box-shadow: 0 0 0 1px rgba(122, 182, 232, 0.16) inset;
	color: #e8f5ff;
	font-size: 12.5px;
	line-height: 1.65;
	transition: box-shadow 0.18s ease, background 0.18s ease;
}
.copilot :deep(.el-textarea__inner::placeholder) {
	color: rgba(138, 165, 190, 0.72);
}
.copilot :deep(.el-textarea__inner:focus) {
	background: linear-gradient(180deg, rgba(9, 22, 39, 0.98), rgba(6, 15, 27, 0.98));
	box-shadow: 0 0 0 1px rgba(97, 215, 255, 0.55) inset, 0 0 0 3px rgba(97, 215, 255, 0.08);
}
.copilot__composer-foot {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	margin-top: 8px;
}
.copilot__composer-foot span {
	font-size: 10.5px;
	color: var(--text-mute);
}
.copilot__composer-foot :deep(.el-button--primary) {
	height: 34px;
	padding: 0 24px;
	border-radius: 9px;
	letter-spacing: 2px;
	box-shadow: 0 0 0 1px rgba(97, 215, 255, 0.28) inset, 0 6px 22px rgba(97, 215, 255, 0.28);
}
.copilot__composer-foot :deep(.el-button--primary:not(.is-disabled):hover) {
	box-shadow: 0 0 0 1px rgba(97, 215, 255, 0.5) inset, 0 8px 28px rgba(97, 215, 255, 0.4);
}


.copilot__side {
	width: 372px;
	flex: 0 0 372px;
	display: flex;
	flex-direction: column;
	min-height: 0;
	border-radius: 12px;
	overflow: hidden;
	background: linear-gradient(180deg, rgba(12, 21, 36, 0.92), rgba(7, 13, 24, 0.9));
	border: 1px solid rgba(97, 215, 255, 0.16);
	box-shadow: 0 22px 50px rgba(0, 0, 0, 0.5), 0 0 24px rgba(97, 215, 255, 0.06), inset 0 1px 0 rgba(255, 255, 255, 0.05);
	backdrop-filter: blur(16px) saturate(140%);
}
.copilot__tabs {
	display: flex;
	flex: 0 0 44px;
	height: 44px;
	border-bottom: 1px solid var(--line);
}
.copilot__tabs button {
	flex: 1;
	position: relative;
	background: transparent;
	border: 0;
	color: var(--text-dim);
	font-size: 12px;
	cursor: pointer;
	transition: color 0.18s ease, background 0.18s ease;
}
.copilot__tabs button:hover {
	color: #dff3ff;
	background: rgba(97, 215, 255, 0.04);
}
.copilot__tabs button.is-active {
	color: var(--accent);
}
.copilot__tabs button.is-active::after {
	content: '';
	position: absolute;
	left: 18px;
	right: 18px;
	bottom: 0;
	height: 2px;
	border-radius: 2px;
	background: var(--accent);
	box-shadow: 0 0 10px var(--accent);
}
.copilot__tabs .copilot__tab-static {
	flex: 1;
	display: flex;
	align-items: center;
	justify-content: center;
	position: relative;
	color: var(--accent);
	font-size: 12.5px;
	font-weight: 600;
	letter-spacing: 0.5px;
}
.copilot__tabs .copilot__tab-static::after {
	content: '';
	position: absolute;
	left: 18px;
	right: 18px;
	bottom: 0;
	height: 2px;
	border-radius: 2px;
	background: var(--accent);
	box-shadow: 0 0 10px var(--accent);
}
.copilot__tabs em {
	font-style: normal;
	font-size: 10px;
	padding: 1px 5px;
	margin-left: 5px;
	border-radius: 999px;
	background: rgba(97, 215, 255, 0.12);
}
.copilot__side-body {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	padding: 14px 13px 18px;
	scrollbar-width: thin;
	scrollbar-color: rgba(97, 215, 255, 0.24) transparent;
}
.copilot__side-toolbar {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: 8px;
	margin-bottom: 12px;
}
.copilot__side-toolbar .el-select { flex: 1 1 118px; min-width: 108px; }
.copilot__side-toolbar .el-button { order: 2; margin-left: auto; }
.copilot__toolbar-count {
	order: 3;
	flex: 1 1 100%;
	font-size: 11.5px;
	color: var(--text-dim);
}
.copilot__empty {
	padding: 22px 10px;
	text-align: center;
	font-size: 12px;
	color: var(--text-mute);
	line-height: 1.8;
}
.copilot__empty small {
	display: block;
	font-size: 10.5px;
	color: var(--text-mute);
}
.copilot__suggestion {
	margin-bottom: 9px;
	border-radius: 9px;
	overflow: hidden;
	background: rgba(4, 10, 19, 0.5);
	border: 1px solid rgba(122, 182, 232, 0.12);
	transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
.copilot__suggestion:hover {
	border-color: rgba(97, 215, 255, 0.3);
}
.copilot__suggestion.is-open {
	border-color: rgba(97, 215, 255, 0.42);
	box-shadow: 0 0 18px rgba(97, 215, 255, 0.08);
}
.copilot__suggestion-head {
	padding: 10px 11px 4px;
	cursor: pointer;
}
.copilot__suggestion-top {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px;
}
.copilot__suggestion-top b {
	font-size: 11.5px;
	color: #d6e9ff;
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.copilot__status {
	flex: 0 0 auto;
	padding: 2px 7px;
	border-radius: 999px;
	font-size: 10px;
	background: rgba(122, 182, 232, 0.1);
	color: #a9c1e0;
	border: 1px solid rgba(122, 182, 232, 0.22);
}
.copilot__status[data-status='pending'] {
	background: rgba(242, 178, 28, 0.12);
	color: #f7cf80;
	border-color: rgba(242, 178, 28, 0.34);
}
.copilot__status[data-status='executed'],
.copilot__status[data-status='approved'] {
	background: rgba(61, 220, 132, 0.12);
	color: #6ce0a0;
	border-color: rgba(61, 220, 132, 0.32);
}
.copilot__status[data-status='failed'],
.copilot__status[data-status='rejected'] {
	background: rgba(255, 107, 125, 0.12);
	color: #ff93a0;
	border-color: rgba(255, 107, 125, 0.32);
}
.copilot__executed-mark {
	flex: 0 1 auto;
	min-width: 0;
	padding: 2px 7px;
	border-radius: 999px;
	font-size: 10px;
	color: #6ce0a0;
	background: rgba(53, 224, 176, 0.1);
	border: 1px solid rgba(53, 224, 176, 0.3);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.copilot__suggestion-sum {
	margin: 6px 0;
	font-size: 11px;
	line-height: 1.6;
	color: var(--text-dim);
	display: -webkit-box;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
}
.copilot__suggestion-meta {
	display: flex;
	justify-content: space-between;
	font-size: 10px;
	color: var(--text-mute);
}
.copilot__suggestion-actions {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: 5px 6px;
	padding: 4px 11px 9px;
}
.copilot__suggestion-actions .el-button {
	margin: 0;
	white-space: nowrap;
}
.copilot__final {
	font-size: 10px;
	color: var(--text-mute);
}
.copilot__execute-check {
	--el-checkbox-font-size: 10px;
	white-space: nowrap;
}
.copilot__execute-check :deep(.el-checkbox__label) {
	font-size: 10px;
	color: var(--text-dim);
	padding-left: 4px;
}
.copilot__trace-error {
	margin-bottom: 8px;
	padding: 8px 10px;
	border-radius: 7px;
	font-size: 11px;
	line-height: 1.6;
	color: #f7cf80;
	background: rgba(242, 178, 28, 0.08);
	border: 1px solid rgba(242, 178, 28, 0.24);
}
.copilot__trace-empty {
	padding: 26px 12px;
	text-align: center;
	line-height: 1.8;
}
.copilot__trace-empty small {
	display: block;
	color: var(--text-mute);
}

.copilot__op-card {
	padding: 9px 11px;
	margin-bottom: 8px;
	border-radius: 8px;
	background: rgba(97, 215, 255, 0.04);
	border: 1px solid rgba(97, 215, 255, 0.14);
}
.copilot__op-top {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px;
	padding-bottom: 5px;
	margin-bottom: 5px;
	border-bottom: 1px dashed rgba(122, 182, 232, 0.14);
}
.copilot__op-top b { font-size: 11.5px; color: #cfe8ff; }
.copilot__op-ok {
	font-size: 9.5px;
	padding: 1px 6px;
	border-radius: 999px;
	color: #6ce0a0;
	background: rgba(61, 220, 132, 0.1);
	white-space: nowrap;
}
.copilot__op-line {
	display: flex;
	gap: 8px;
	padding: 2px 0;
	font-size: 10.5px;
}
.copilot__op-line span { flex: 0 0 52px; color: var(--text-mute); }
.copilot__op-line em { flex: 1; font-style: normal; color: #dce8f7; word-break: break-word; }
.copilot__trace-card {
	max-width: 460px;
	margin: 0 auto 10px;
	padding: 10px 12px;
	border-radius: 8px;
	background: rgba(97, 215, 255, 0.04);
	border: 1px solid rgba(97, 215, 255, 0.16);
}
.copilot__trace-card-top {
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding-bottom: 6px;
	margin-bottom: 6px;
	border-bottom: 1px dashed rgba(122, 182, 232, 0.14);
}
.copilot__trace-card-top b { font-size: 12px; color: #cfe8ff; }
.copilot__trace-ok {
	font-size: 10px;
	padding: 1px 7px;
	border-radius: 999px;
	color: #6ce0a0;
	background: rgba(61, 220, 132, 0.1);
	border: 1px solid rgba(61, 220, 132, 0.28);
}
.copilot__trace-line {
	display: flex;
	gap: 10px;
	padding: 3px 0;
	font-size: 11px;
}
.copilot__trace-line span { flex: 0 0 60px; color: var(--text-mute); }
.copilot__trace-line em { flex: 1; font-style: normal; color: #dce8f7; word-break: break-word; }

:global(.copilot__trace-dialog) {
	background: linear-gradient(180deg, rgba(12, 21, 36, 0.97), rgba(7, 13, 24, 0.97));
	border: 1px solid rgba(97, 215, 255, 0.28);
	box-shadow: 0 24px 70px rgba(0, 0, 0, 0.65), 0 0 22px rgba(97, 215, 255, 0.1);
}
:global(.copilot__trace-dialog .el-dialog__title),
:global(.copilot__confirm .el-message-box__title) {
	color: #eaf4ff;
}
:global(.copilot__trace-dialog .el-dialog__body) {
	color: #ffffff;
}
:global(.copilot__trace-dialog .copilot__empty),
:global(.copilot__trace-dialog .copilot__empty small) {
	color: #ffffff;
}
:global(.copilot__trace-dialog .copilot__empty small) {
	opacity: 0.78;
}
:global(.copilot__trace-dialog .copilot__trace-card-top b),
:global(.copilot__trace-dialog .copilot__trace-line em) {
	color: #ffffff;
}
:global(.copilot__trace-dialog .copilot__trace-line span) {
	color: rgba(255, 255, 255, 0.72);
}

.copilot__group-card {
	position: relative;
	cursor: pointer;
	background: linear-gradient(135deg, rgba(12, 24, 41, 0.88), rgba(5, 11, 21, 0.9));
	box-shadow: 0 8px 18px rgba(0, 0, 0, 0.18);
	transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}
.copilot__group-card::before {
	content: '';
	position: absolute;
	left: 0;
	top: 10px;
	bottom: 10px;
	width: 2px;
	border-radius: 2px;
	background: linear-gradient(180deg, rgba(97, 215, 255, 0.9), rgba(97, 215, 255, 0.08));
	opacity: 0.65;
}
.copilot__group-card:hover {
	transform: translateY(-2px);
	border-color: rgba(97, 215, 255, 0.42);
	box-shadow: 0 12px 28px rgba(0, 0, 0, 0.26), 0 0 16px rgba(97, 215, 255, 0.08);
}
.copilot__group-card:hover::before { opacity: 1; }
.copilot__group-card .copilot__suggestion-head { padding: 11px 12px 9px; }
.copilot__group-card .copilot__suggestion-top { flex-wrap: wrap; row-gap: 6px; }
.copilot__group-card .copilot__suggestion-top b {
	flex: 1 1 calc(100% - 76px);
	font-size: 12.5px;
	font-weight: 600;
	letter-spacing: 0.2px;
}
.copilot__group-card .copilot__status { order: 1; }
.copilot__group-card .copilot__suggestion-sum {
	margin: 8px 0 9px;
	font-size: 11.5px;
	line-height: 1.6;
	color: rgba(218, 233, 249, 0.8);
}
.copilot__group-card .copilot__suggestion-meta {
	padding-top: 8px;
	border-top: 1px dashed rgba(122, 182, 232, 0.14);
}
.copilot__group-count,
.copilot__group-pending {
	order: 2;
	padding: 2px 8px;
	border-radius: 999px;
	font-size: 10.5px;
	line-height: 1.4;
	letter-spacing: 0.2px;
}
.copilot__group-count {
	background: rgba(97, 215, 255, 0.12);
	color: #61d7ff;
	border: 1px solid rgba(97, 215, 255, 0.22);
}
.copilot__group-pending {
	background: rgba(242, 178, 28, 0.12);
	color: #f7cf80;
	border: 1px solid rgba(242, 178, 28, 0.28);
}
.copilot__group-open {
	display: inline-flex;
	align-items: center;
	color: #61d7ff;
	font-weight: 600;
	transition: gap 0.18s ease, color 0.18s ease;
}
.copilot__group-card:hover .copilot__group-open { color: #9cecff; gap: 4px; }

:global(.copilot__group-dialog),
:global(.copilot__detail-dialog) {
	background: linear-gradient(180deg, rgba(12, 21, 36, 0.98), rgba(7, 13, 24, 0.98));
	border: 1px solid rgba(97, 215, 255, 0.28);
	box-shadow: 0 24px 70px rgba(0, 0, 0, 0.65), 0 0 22px rgba(97, 215, 255, 0.1);
}
:global(.copilot__group-dialog .el-dialog__title),
:global(.copilot__detail-dialog .el-dialog__title) { color: #eaf4ff; }
:global(.copilot__group-dialog .el-dialog__body),
:global(.copilot__detail-dialog .el-dialog__body) { color: #dce8f7; padding-top: 8px; }
:global(.copilot__group-dialog .el-dialog__footer),
:global(.copilot__detail-dialog .el-dialog__footer) { border-top: 1px solid rgba(122, 182, 232, 0.14); }
:global(.copilot__group-tip) {
	margin-bottom: 12px;
	padding: 9px 12px;
	border-radius: 6px;
	background: rgba(97, 215, 255, 0.08);
	color: rgba(220, 232, 247, 0.82);
	font-size: 13px;
}
:global(.copilot__group-dialog .el-table),
:global(.copilot__detail-dialog .el-table) { background: transparent; color: #dce8f7; }
:global(.copilot__group-dialog .el-table th.el-table__cell),
:global(.copilot__detail-dialog .el-table th.el-table__cell) { background: rgba(16, 29, 48, 0.9); color: #a8c4df; }
:global(.copilot__group-dialog .el-table td.el-table__cell),
:global(.copilot__detail-dialog .el-table td.el-table__cell) { border-bottom: 1px solid rgba(122, 182, 232, 0.1); }
:global(.copilot__group-dialog .el-table__row:hover > td.el-table__cell),
:global(.copilot__detail-dialog .el-table__row:hover > td.el-table__cell) { background: rgba(97, 215, 255, 0.08); }
:global(.copilot__group-dialog .el-table__inner-wrapper::before),
:global(.copilot__detail-dialog .el-table__inner-wrapper::before) { background: rgba(122, 182, 232, 0.1); }
.copilot__detail-form {
	max-height: 60vh;
	overflow-y: auto;
	padding-right: 4px;
}
.copilot__detail-form .copilot__empty,
.copilot__detail-form .copilot__empty small { color: rgba(220, 232, 247, 0.78); }
.copilot__detail-form .copilot__log-meta { color: rgba(220, 232, 247, 0.68); }


:global(.copilot__chain) {
	max-width: 460px;
	margin: 12px auto 0;
	padding: 12px;
	border-radius: 8px;
	background: rgba(53, 224, 176, 0.05);
	border: 1px solid rgba(53, 224, 176, 0.22);
}
:global(.copilot__chain-title) {
	font-size: 12px;
	font-weight: 600;
	color: #6ce0a0;
	margin-bottom: 9px;
}
:global(.copilot__chain-steps) {
	display: flex;
	flex-wrap: wrap;
	gap: 5px;
	margin-bottom: 11px;
}
:global(.copilot__chain-step) {
	font-size: 10px;
	padding: 3px 7px;
	border-radius: 999px;
	color: rgba(255, 255, 255, 0.55);
	background: rgba(255, 255, 255, 0.05);
	border: 1px solid rgba(255, 255, 255, 0.1);
	white-space: nowrap;
}
:global(.copilot__chain-step.is-done) {
	color: #6ce0a0;
	background: rgba(61, 220, 132, 0.1);
	border-color: rgba(61, 220, 132, 0.3);
}
:global(.copilot__chain-step.is-current) {
	color: #ffd166;
	background: rgba(242, 178, 28, 0.12);
	border-color: rgba(242, 178, 28, 0.45);
}
:global(.copilot__chain-next) {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
}
:global(.copilot__chain-hint) {
	flex: 1;
	font-size: 10px;
	line-height: 1.5;
	color: rgba(255, 255, 255, 0.72);
}
:global(.copilot__chain-done) {
	font-size: 11px;
	color: #6ce0a0;
}
:global(.copilot__next-step-dialog) {
	background: linear-gradient(180deg, rgba(12, 21, 36, 0.97), rgba(7, 13, 24, 0.97));
	border: 1px solid rgba(97, 215, 255, 0.28);
}
:global(.copilot__next-step-dialog .el-dialog__title) { color: #eaf4ff; }
:global(.copilot__next-step-dialog .el-dialog__body) { color: #ffffff; }
:global(.copilot__next-tip) {
	font-size: 11px;
	line-height: 1.6;
	color: rgba(255, 255, 255, 0.72);
	margin-bottom: 10px;
}
:global(.copilot__next-line) {
	display: flex;
	align-items: center;
	gap: 10px;
	padding: 6px 0;
	font-size: 11px;
	border-bottom: 1px dashed rgba(122, 182, 232, 0.12);
}
:global(.copilot__next-line > span:first-child) {
	flex: 1;
	color: rgba(255, 255, 255, 0.86);
}
:global(.copilot__next-line em) {
	font-style: normal;
	color: #ffffff;
}
:global(.copilot__next-qty) {
	font-size: 10px;
	color: rgba(255, 255, 255, 0.6);
}
:global(.copilot__next-warn) {
	margin: 8px 0;
	padding: 7px 9px;
	border-radius: 6px;
	font-size: 10px;
	line-height: 1.5;
	color: #f7cf80;
	background: rgba(242, 178, 28, 0.08);
	border: 1px solid rgba(242, 178, 28, 0.24);
}
:global(.copilot__confirm) {
	background: linear-gradient(180deg, rgba(12, 21, 36, 0.97), rgba(7, 13, 24, 0.97));
	border: 1px solid rgba(242, 178, 28, 0.34);
}
:global(.copilot__confirm .el-message-box__message) {
	color: #dce8f7;
	line-height: 1.9;
	font-size: 12.5px;
}

.copilot__tools-min {
	display: flex;
	align-items: center;
	gap: 6px;
	margin-top: 8px;
	font-size: 10px;
	color: var(--text-mute);
}
.copilot__tools-min i {
	width: 5px;
	height: 5px;
	border-radius: 50%;
	background: var(--mint);
	box-shadow: 0 0 8px var(--mint);
}

:global(.copilot__approval-dialog),
:global(.copilot__approval-detail-dialog) {
	background: linear-gradient(180deg, rgba(12, 21, 36, 0.98), rgba(7, 13, 24, 0.98));
	border: 1px solid rgba(97, 215, 255, 0.3);
	box-shadow: 0 24px 70px rgba(0, 0, 0, 0.65), 0 0 24px rgba(97, 215, 255, 0.12);
}
:global(.copilot__approval-dialog .el-dialog__title),
:global(.copilot__approval-detail-dialog .el-dialog__title) { color: #eaf4ff; }
:global(.copilot__approval-dialog .el-dialog__body),
:global(.copilot__approval-detail-dialog .el-dialog__body) { color: #e8f3ff; padding-top: 6px; }
:global(.copilot__approval-dialog .el-dialog__footer) { padding-top: 4px; }
.copilot__approval-intro {
	display: flex;
	gap: 11px;
	align-items: flex-start;
	padding: 11px 13px;
	margin-bottom: 12px;
	border-radius: 9px;
	background: rgba(242, 178, 28, 0.08);
	border: 1px solid rgba(242, 178, 28, 0.26);
}
.copilot__approval-intro > i {
	flex: 0 0 8px;
	width: 8px;
	height: 8px;
	margin-top: 6px;
	border-radius: 50%;
	background: #f2b21c;
	box-shadow: 0 0 10px #f2b21c;
}
.copilot__approval-intro strong,
.copilot__approval-intro span { display: block; font-style: normal; }
.copilot__approval-intro strong { font-size: 12.5px; color: #f7cf80; margin-bottom: 3px; }
.copilot__approval-intro span { font-size: 11px; color: #cbb894; line-height: 1.6; }
.copilot__approval-reasons {
	padding: 8px 11px;
	margin-bottom: 10px;
	border-radius: 7px;
	font-size: 10.5px;
	line-height: 1.7;
	color: #e6b7bd;
	background: rgba(255, 107, 125, 0.07);
	border: 1px solid rgba(255, 107, 125, 0.18);
}
.copilot__approval-list { display: flex; flex-direction: column; gap: 8px; }
.copilot__approval-item {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 10px 12px;
	border-radius: 9px;
	background: rgba(97, 215, 255, 0.04);
	border: 1px solid rgba(97, 215, 255, 0.14);
}
.copilot__approval-item-main { min-width: 0; }
.copilot__approval-item-top { display: flex; align-items: center; gap: 8px; }
.copilot__approval-item-top b { font-size: 12.5px; color: #dceeff; }
.copilot__approval-status {
	font-size: 9.5px;
	padding: 1px 7px;
	border-radius: 999px;
	color: #f7cf80;
	background: rgba(242, 178, 28, 0.12);
	border: 1px solid rgba(242, 178, 28, 0.3);
	white-space: nowrap;
}
.copilot__approval-status[data-ok='true'] { color: #6ce0a0; background: rgba(61, 220, 132, 0.12); border-color: rgba(61, 220, 132, 0.3); }
.copilot__approval-item-meta { display: flex; flex-wrap: wrap; gap: 4px 12px; margin-top: 4px; font-size: 10.5px; color: var(--text-mute); }
.copilot__approval-item-msg { margin-top: 4px; font-size: 10px; color: #8fe9ff; }
.copilot__approval-item-actions { display: flex; align-items: center; gap: 4px; flex: 0 0 auto; }
.copilot__approval-item-actions .el-button { margin: 0; }
.copilot__detail {
	padding: 8px 11px 11px;
	border-top: 1px dashed rgba(122, 182, 232, 0.14);
}
.copilot__detail-title {
	display: flex;
	justify-content: space-between;
	font-size: 10.5px;
	letter-spacing: 0.6px;
	color: #9fb4cb;
	margin: 6px 0;
}
.copilot__detail .copilot__raw {
	max-height: 190px;
}
.copilot__human {
	border: 1px solid rgba(122, 182, 232, 0.12);
	border-radius: 7px;
	overflow: hidden;
}
.copilot__human-row {
	display: flex;
	gap: 8px;
	align-items: flex-start;
	padding: 5px 8px;
	font-size: 10.5px;
	line-height: 1.5;
	&:nth-child(odd) { background: rgba(97, 215, 255, 0.03); }
	&.is-strong .copilot__human-value { color: #8fe9ff; font-weight: 600; }
}
.copilot__human-label {
	flex: 0 0 88px;
	color: #89a4bd;
	white-space: nowrap;
}
.copilot__human-value {
	flex: 1;
	color: #e2efff;
	word-break: break-word;
	line-height: 1.65;
}
.copilot__human-warn {
	margin-top: 6px;
	padding: 6px 8px;
	border-radius: 6px;
	background: rgba(245, 173, 24, 0.08);
	border: 1px solid rgba(245, 173, 24, 0.2);
	color: #f5c26b;
	font-size: 10px;
	line-height: 1.6;
}
.copilot__warnings {
	margin-top: 8px;
	padding: 7px 10px;
	border-radius: 7px;
	background: rgba(245, 173, 24, 0.07);
	border: 1px solid rgba(245, 173, 24, 0.22);
	color: #f5c26b;
	font-size: 11px;
	line-height: 1.7;
}
.copilot__warnings-title {
	font-weight: 600;
	margin-bottom: 3px;
	letter-spacing: 0.5px;
}
.copilot__warning-item {
	padding-left: 2px;
}
.copilot__decision-guard {
	margin-top: 8px;
	padding: 8px 10px;
	border-radius: 7px;
	background: rgba(245, 168, 66, 0.08);
	border: 1px solid rgba(245, 168, 66, 0.32);
	color: #ffd9a8;
	font-size: 11px;
	line-height: 1.7;
}
.copilot__decision-guard-title {
	font-weight: 600;
	margin-bottom: 4px;
	letter-spacing: 0.5px;
}
.copilot__decision-guard-item { padding: 2px 0; }
.copilot__decision-guard-item.is-degraded { color: #ffb3b3; }
.copilot__auth-scope {
	margin: 6px 14px 0;
	padding: 6px 10px;
	border-radius: 6px;
	background: rgba(245, 82, 82, 0.06);
	border: 1px solid rgba(245, 82, 82, 0.22);
	color: var(--danger);
	font-size: 11px;
	line-height: 1.6;
}
.copilot__audit-only-note {
	margin-left: 8px;
	padding: 2px 6px;
	border-radius: 4px;
	background: rgba(245, 82, 82, 0.06);
	border: 1px solid rgba(245, 82, 82, 0.22);
	color: var(--danger);
	font-size: 11px;
	font-weight: 400;
}
.copilot__blocked {
	margin-top: 8px;
	padding: 8px 10px;
	border-radius: 7px;
	background: rgba(245, 82, 82, 0.08);
	border: 1px solid rgba(245, 82, 82, 0.28);
	color: #ffb3b3;
	font-size: 11px;
	line-height: 1.7;
}
.copilot__blocked-title {
	font-weight: 600;
	margin-bottom: 4px;
	letter-spacing: 0.5px;
}
.copilot__blocked-item {
	padding: 4px 0;
	& + .copilot__blocked-item { border-top: 1px dashed rgba(245, 82, 82, 0.22); }
}
.copilot__blocked-head { font-weight: 600; }
.copilot__blocked-reason { padding-left: 2px; }
.copilot__blocked-notice { padding-left: 2px; opacity: 0.9; }
.copilot__blocked-retry {
	margin-top: 4px;
	padding: 2px 8px;
	border-radius: 5px;
	border: 1px solid rgba(245, 82, 82, 0.4);
	background: rgba(245, 82, 82, 0.12);
	color: #ffd0d0;
	font-size: 10px;
	cursor: pointer;
	&:hover:not(:disabled) { background: rgba(245, 82, 82, 0.22); }
	&:disabled { opacity: 0.5; cursor: not-allowed; }
}
.copilot__raw-toggle {
	margin: 6px 0 2px;
	font-size: 10px;
	color: #6d9fc4;
	cursor: pointer;
	user-select: none;
	&:hover { color: #8fe9ff; }
}
.copilot__log {
	padding: 7px 8px;
	margin-bottom: 6px;
	border-radius: 6px;
	background: rgba(97, 215, 255, 0.04);
	border: 1px solid rgba(97, 215, 255, 0.1);
}
.copilot__log-top {
	display: flex;
	justify-content: space-between;
	gap: 6px;
	font-size: 12px;
	color: #cfe8ff;
}
.copilot__log-meta,
.copilot__log small {
	display: block;
	margin-top: 3px;
	font-size: 11px;
	color: var(--text-mute);
}
.copilot__tool-card {
	padding: 9px 10px;
	margin-bottom: 8px;
	border-radius: 8px;
	background: rgba(4, 10, 19, 0.5);
	border: 1px solid rgba(122, 182, 232, 0.12);
}
.copilot__tool-card-top {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px;
}
.copilot__tool-card-top b {
	font-size: 11.5px;
	color: #cfe8ff;
}
.copilot__readonly {
	font-size: 9.5px;
	padding: 1px 6px;
	border-radius: 999px;
	background: rgba(61, 220, 132, 0.1);
	color: #6ce0a0;
	border: 1px solid rgba(61, 220, 132, 0.28);
}
.copilot__readonly[data-ro='false'] {
	background: rgba(242, 178, 28, 0.12);
	color: #f7cf80;
	border-color: rgba(242, 178, 28, 0.32);
}
.copilot__tool-card p {
	margin: 5px 0;
	font-size: 10.5px;
	line-height: 1.6;
	color: var(--text-dim);
}
.copilot__tool-params {
	font-size: 9.5px;
	color: var(--text-mute);
	word-break: break-all;
}


:global(.copilot__form-dialog.el-dialog) {
	background: #0b1826;
	border: 1px solid rgba(122, 182, 232, 0.22);
	border-radius: 12px;
}
:global(.copilot__form-dialog .el-dialog__header) {
	margin-right: 0;
	padding: 15px 20px 10px;
	border-bottom: 1px solid rgba(122, 182, 232, 0.14);
}
:global(.copilot__form-dialog .el-dialog__title) {
	color: #d8f2ff;
	font-size: 15px;
	font-weight: 600;
	letter-spacing: 0.4px;
}
:global(.copilot__form-dialog .el-dialog__body) {
	padding: 14px 20px 6px;
}
:global(.copilot__form-dialog .el-dialog__footer) {
	padding: 10px 20px 18px;
	border-top: 1px solid rgba(122, 182, 232, 0.12);
}
.copilot__form-tip {
	margin-bottom: 14px;
	padding: 8px 10px;
	border-radius: 6px;
	background: rgba(97, 215, 255, 0.07);
	border: 1px solid rgba(97, 215, 255, 0.18);
	color: #9fd8f5;
	font-size: 11.5px;
	line-height: 1.6;
}
.copilot__form-error {
	margin: -4px 0 14px;
	padding: 10px 12px;
	border-radius: 6px;
	background: rgba(255, 184, 77, 0.09);
	border: 1px solid rgba(255, 184, 77, 0.32);
	color: #ffd89a;
	font-size: 12px;
	line-height: 1.6;
}
.copilot__form-error-title {
	font-weight: 600;
	margin-bottom: 4px;
}
.copilot__form-error-text {
	color: #ffe9c2;
	word-break: break-word;
}
.copilot__form-error-hint {
	margin-top: 4px;
	color: rgba(255, 216, 154, 0.78);
	font-size: 11px;
}
.copilot__form-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px 16px;
	max-height: 52vh;
	overflow-y: auto;
	padding: 2px 4px 2px 0;
}
.copilot__form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
	&.is-full { grid-column: 1 / -1; }
	> label {
		color: #a8cee8;
		font-size: 11.5px;
		font-weight: 500;
	}
}
.copilot__form-req {
	margin-left: 2px;
	color: #ff8080;
}
.copilot__form-detail-row {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 8px;
}
.copilot__form-detail-input {
	flex: 1;
	min-width: 0;
}
.copilot__segment-list {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.copilot__segment-row {
	display: flex;
	align-items: center;
	gap: 8px;
}
.copilot__segment-index {
	width: 18px;
	color: #8ec8ec;
	font-size: 12px;
	text-align: center;
}
.copilot__segment-type {
	width: 104px;
	flex: 0 0 104px;
}
.copilot__segment-input {
	flex: 1;
	min-width: 0;
}
.copilot__segment-tip {
	flex: 1;
	color: #8fb9d4;
	font-size: 11.5px;
}
.copilot__segment-ops {
	display: flex;
	align-items: center;
	gap: 2px;
}
.copilot__segment-hint {
	color: rgba(168, 206, 232, 0.72);
	font-size: 11px;
	line-height: 1.5;
}

@media (max-width: 1180px) {
	.copilot__side {
		width: 290px;
		flex-basis: 290px;
	}
	.copilot__bubble {
		max-width: 90%;
	}
}
@media (max-width: 900px) {
	.copilot__body {
		flex-direction: column;
	}
	.copilot__side {
		width: 100%;
		flex: 0 0 38%;
	}
	.copilot__chat {
		flex: 1;
	}
}
@media (max-width: 640px) {
	.copilot__bar {
		height: auto;
		flex: 0 0 auto;
		padding: 10px 12px;
	}
	.copilot__stats {
		width: 100%;
	}
	.copilot__body {
		padding: 8px;
		gap: 8px;
	}
	.copilot__messages {
		padding: 12px 10px 6px;
	}
	.copilot__bubble {
		max-width: 94%;
	}
	.copilot__chat-sub {
		display: none;
	}
}
</style>

<style>
/* 建议中心弹窗 Teleport 到 body，这里用非 scoped 样式统一表格与弹窗配色 */
.copilot__dialog-mask {
	background: rgba(2, 7, 15, 0.72) !important;
	backdrop-filter: blur(3px);
}
.copilot__group-dialog,
.copilot__detail-dialog {
	--el-dialog-bg-color: transparent;
	--el-table-bg-color: transparent;
	--el-table-tr-bg-color: transparent;
	--el-table-header-bg-color: rgba(16, 29, 48, 0.92);
	--el-table-text-color: #dce8f7;
	--el-table-header-text-color: #a8c4df;
	--el-table-border-color: rgba(122, 182, 232, 0.14);
}
.copilot__group-dialog .el-dialog__header,
.copilot__detail-dialog .el-dialog__header {
	box-sizing: border-box;
	display: flex;
	align-items: center;
	height: auto;
	min-height: 72px;
	padding: 0;
	margin-right: 0;
	border-bottom: 1px solid rgba(122, 182, 232, 0.16);
	background: linear-gradient(90deg, rgba(97, 215, 255, 0.1), rgba(7, 13, 24, 0) 72%);
}
.copilot__dialog-head {
	width: 100%;
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 15px 20px;
}
.copilot__dialog-mark {
	flex: 0 0 auto;
	width: 34px;
	height: 34px;
	display: grid;
	place-items: center;
	border-radius: 9px;
	font-size: 16px;
	color: #8fe9ff;
	background: linear-gradient(135deg, rgba(97, 215, 255, 0.22), rgba(97, 215, 255, 0.05));
	border: 1px solid rgba(97, 215, 255, 0.28);
	box-shadow: inset 0 0 12px rgba(97, 215, 255, 0.08);
}
.copilot__dialog-heading { min-width: 0; }
.copilot__dialog-title {
	font-size: 16px;
	font-weight: 600;
	letter-spacing: 0.3px;
	line-height: 1.35;
	color: #f0f7ff;
}
.copilot__dialog-sub {
	margin-top: 4px;
	font-size: 12px;
	line-height: 1.4;
	color: rgba(200, 220, 240, 0.66);
}
.copilot__group-dialog .el-dialog__headerbtn,
.copilot__detail-dialog .el-dialog__headerbtn {
	top: 17px;
	right: 16px;
	width: 28px;
	height: 28px;
}
.copilot__group-dialog .el-dialog__headerbtn .el-dialog__close,
.copilot__detail-dialog .el-dialog__headerbtn .el-dialog__close {
	color: #9fb4cb;
	font-size: 17px;
}
.copilot__group-dialog .el-dialog__body,
.copilot__detail-dialog .el-dialog__body {
	background: transparent;
	padding: 16px 20px 18px;
}
.copilot__group-dialog .el-table,
.copilot__detail-dialog .el-table {
	background: transparent;
}
.copilot__group-dialog .el-table__row,
.copilot__detail-dialog .el-table__row {
	background: transparent !important;
	cursor: pointer;
}
.copilot__group-dialog .el-table td.el-table__cell,
.copilot__detail-dialog .el-table td.el-table__cell {
	background: transparent !important;
	font-size: 12.5px;
}
.copilot__group-dialog .el-table th.el-table__cell {
	font-size: 12.5px;
	font-weight: 600;
}
.copilot__group-dialog .el-table__row:hover > td.el-table__cell,
.copilot__detail-dialog .el-table__row:hover > td.el-table__cell {
	background: rgba(97, 215, 255, 0.08) !important;
}
.copilot__group-dialog .el-table .el-button--primary {
	font-weight: 600;
}
.copilot__group-dialog .el-table .el-button.is-link,
.copilot__group-dialog .el-table .el-button--primary.is-link {
	color: #61d7ff !important;
}
.copilot__group-dialog .el-table .el-button.is-link:hover,
.copilot__group-dialog .el-table .el-button--primary.is-link:hover {
	color: #9cecff !important;
}
.copilot__group-dialog .el-table__inner-wrapper,
.copilot__group-dialog .el-table__body-wrapper {
	background: transparent !important;
}
.copilot__group-dialog .el-table::before,
.copilot__group-dialog .el-table__inner-wrapper::before {
	background: rgba(122, 182, 232, 0.14) !important;
}
/* 同类建议表格：保留原生表格操作列，避免按钮与时间列重叠 */
.copilot__ops-buttons {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	white-space: nowrap;
}
.copilot__ops-buttons .el-button + .el-button {
	margin-left: 0 !important;
}
.copilot__detail-form {
	max-height: 62vh;
	padding-right: 0;
}
.copilot__detail-section {
	padding: 12px 13px 13px;
	margin-bottom: 12px;
	border-radius: 10px;
	border: 1px solid rgba(122, 182, 232, 0.14);
	background: linear-gradient(180deg, rgba(11, 22, 38, 0.72), rgba(5, 11, 21, 0.5));
}
.copilot__detail-section:last-child { margin-bottom: 0; }
.copilot__detail-form .copilot__detail-title {
	position: relative;
	padding-left: 10px;
	margin: 0 0 10px;
	font-size: 13px;
	font-weight: 600;
	letter-spacing: 0.5px;
	color: #bcd8f2;
}
.copilot__detail-form .copilot__detail-title::before {
	content: '';
	position: absolute;
	left: 0;
	top: 3px;
	bottom: 3px;
	width: 2px;
	border-radius: 2px;
	background: #61d7ff;
}
.copilot__detail-form .copilot__detail-title span {
	font-size: 10.5px;
	font-weight: 400;
	color: rgba(180, 205, 228, 0.7);
}
.copilot__detail-form .copilot__human {
	border-radius: 8px;
}
.copilot__detail-form .copilot__human-group {
	padding: 8px 11px;
	margin-top: 8px;
	font-size: 12px;
	font-weight: 600;
	line-height: 1.5;
	color: #bff0ff;
	background: linear-gradient(90deg, rgba(97, 215, 255, 0.16), rgba(97, 215, 255, 0.04));
	border-left: 3px solid #61d7ff;
	border-radius: 5px;
}
.copilot__detail-form .copilot__human-group:first-child {
	margin-top: 0;
}
.copilot__detail-form .copilot__human-row {
	display: grid;
	grid-template-columns: 120px minmax(0, 1fr);
	gap: 10px;
	align-items: start;
	padding: 8px 10px;
	font-size: 12.5px;
}
.copilot__detail-form .copilot__human-label {
	white-space: normal;
	color: #89a4bd;
}
.copilot__detail-form .copilot__human-value {
	color: #e2efff;
	line-height: 1.65;
}
.copilot__timeline {
	position: relative;
	padding-left: 18px;
}
.copilot__timeline::before {
	content: '';
	position: absolute;
	left: 4px;
	top: 8px;
	bottom: 8px;
	width: 1px;
	background: rgba(97, 215, 255, 0.22);
}
.copilot__timeline .copilot__log {
	position: relative;
	padding: 9px 11px;
	margin-bottom: 8px;
	border-radius: 8px;
	background: rgba(97, 215, 255, 0.05);
}
.copilot__timeline .copilot__log:last-child { margin-bottom: 0; }
.copilot__log-dot {
	position: absolute;
	left: -18px;
	top: 13px;
	width: 9px;
	height: 9px;
	border-radius: 50%;
	background: #61d7ff;
	box-shadow: 0 0 0 3px rgba(97, 215, 255, 0.12);
}
.copilot__dialog-footer {
	display: flex;
	flex-wrap: wrap;
	justify-content: flex-end;
	gap: 8px;
}
.copilot__dialog-footer .el-button + .el-button { margin-left: 0 !important; }
</style>
