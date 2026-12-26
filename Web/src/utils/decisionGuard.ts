/**
 * 第 50 轮：AI 回答的「决策护栏」纯函数（数据 → UI 强制降级，不依赖 LLM 文本）。
 *
 * 设计意图：后端契约里的 `decision_usable=false` / `unpredicted=true` /
 * `model_assumptions` / `auto_vs_best_alternative` 若只躺在 JSON 里，
 * 靠文档约束不可靠。本模块从真实 tool_calls 派生前端必须展示的警示与降级提示，
 * 由 index.vue 模板消费，并由 scripts/smoke-decision-guard.mjs 编译渲染验证。
 */
export interface AiToolCallLike {
	tool?: string;
	ok?: boolean;
	result?: {
		data?: unknown;
		meta?: Record<string, any>;
	} | null;
}

export interface DecisionGuard {
	forecastUnusableCount: number;
	unpredictedCount: number;
	forecastQuality: Record<string, any> | null;
	modelAssumptions: Record<string, any> | null;
	autoComparison: Record<string, any> | null;
	degradationNotice: string | null;
	intervalNotice: string | null;
	assumptionNotice: string | null;
	autoNotice: string | null;
	objectiveWeights: Record<string, any> | null;
	syntheticNotice: string | null;
	savingsNotice: string | null;
	reslotNotice: string | null;
	globalDecisionNotice: string | null;
	asrsBlockingNotice: string | null;
	authScopeNotice: string | null;
}

/** 第 59 轮 P0-A：单账号 + 操作人自述不可验证的接口边界（合同/UI/审计同口径） */
export const AUTH_SCOPE_NOTICE =
	'权限边界：本期单账号（WMS_API_TOKEN 服务账号令牌）+ 操作人自述，身份不可验证（approval_identity_trust=unverified_claimed_only）、仅审计留痕；' +
	'不做用户级权限与行级隔离，须 G-1 客户知情签字；多账号模式属范围外，切换即触发 M-1 恒 BLOCKED。';

/** 第 61 轮 P1-15：AuditOnlyExecutor 的 status=executed 仅表示审批流完成，不代表已写业务库。 */
export const AUDIT_ONLY_EXECUTED_LABEL = '已执行（仅审计留痕·未写库）';
export const AUDIT_ONLY_NOTICE = '仅审计留痕、未写业务库（status=executed 只表示审批流完成）';

const SIMULATION_TOOLS = new Set([
	'simulation.run', 'simulation.compare', 'compare_scenarios', 'run_simulation',
]);

export function deriveDecisionGuard(toolCalls: AiToolCallLike[] | null | undefined): DecisionGuard {
	const guard: DecisionGuard = {
		forecastUnusableCount: 0,
		unpredictedCount: 0,
		forecastQuality: null,
		modelAssumptions: null,
		autoComparison: null,
		degradationNotice: null,
		intervalNotice: null,
		assumptionNotice: null,
		autoNotice: null,
		objectiveWeights: null,
		syntheticNotice: null,
		savingsNotice: null,
		reslotNotice: null,
		globalDecisionNotice: null,
		asrsBlockingNotice: null,
		authScopeNotice: AUTH_SCOPE_NOTICE,
	};
	for (const tc of toolCalls || []) {
		if (!tc?.ok) continue;
		const tool = String(tc.tool || '');
		const meta = tc.result?.meta || {};
		const data = tc.result?.data;
		if (tool === 'forecast_demand') {
			const rows = Array.isArray(data) ? data : [];
			for (const row of rows) {
				if (row && typeof row === 'object') {
					if ((row as Record<string, unknown>).decision_usable === false) guard.forecastUnusableCount += 1;
					if ((row as Record<string, unknown>).unpredicted === true) guard.unpredictedCount += 1;
				}
			}
			if (meta.forecast_quality && typeof meta.forecast_quality === 'object') {
				guard.forecastQuality = meta.forecast_quality as Record<string, any>;
			}
		}
		if (SIMULATION_TOOLS.has(tool)) {
			const assumptions = (data && typeof data === 'object' && !Array.isArray(data)
				? (data as Record<string, any>).model_assumptions
				: null) || meta.model_assumptions || null;
			if (assumptions && typeof assumptions === 'object') guard.modelAssumptions = assumptions;
		}
		if (tool === 'suggest_waves' && meta.auto_vs_best_alternative && typeof meta.auto_vs_best_alternative === 'object') {
			guard.autoComparison = meta.auto_vs_best_alternative as Record<string, any>;
		}
		if (tool === 'suggest_waves' || SIMULATION_TOOLS.has(tool)) {
			const weights = meta.objective_weights
				|| (guard.autoComparison && (guard.autoComparison as Record<string, any>).weights)
				|| null;
			if (weights && typeof weights === 'object') guard.objectiveWeights = weights as Record<string, any>;
			guard.syntheticNotice = '合成数据只证明框架弹性，不是客户精度承诺';
			const demotion = meta.score_comparison?.savings_demotion;
			if (demotion?.demoted === true || meta.diagnostic_strategy_warning || meta.strategy === 'SAVINGS') {
				guard.savingsNotice =
					`SAVINGS 已自动降级为「实验/仅诊断」（与 SEED 同等待遇，不参与默认推荐）：` +
					`连续 ≥${demotion?.min_consecutive_batches ?? 2} 批劣于 AUTO 超过 ` +
					`${demotion?.threshold_pct ?? 10}% 即触发（basis=${demotion?.basis ?? 'synthetic_stress_test'}，` +
					'calibrated=false）；是否仅适用于「节约步行优先、允许拆单/延迟」须业务签字，不得由算法默认替客户做价值判断。' +
					'合成降级非永久结论，须业务签字 + 真实回测后经人工复核入口恢复，签字前默认隐藏。';
			}
		}
		// 第 59 轮 P0-C：多层立库未标定 fail_closed / 显式 warn 的阻断必须在 UI 红色阻断，
		// 不能只躺在 meta 里（blocking=true / suggestion_center_whitelisted=false / auto_approve_allowed=false）。
		if ((tool === 'suggest_locations' || tool === 'suggest_reslot')
			&& (meta.blocking === true || meta.suggestion_center_whitelisted === false
				|| meta.reason_code === 'asrs_distance_uncalibrated')) {
			guard.asrsBlockingNotice =
				`多层立库垂直代价未标定（${meta.reason_code || 'asrs_distance_uncalibrated'}）：` +
				'已强制 blocking=true / suggestion_center_whitelisted=false / auto_approve_allowed=false，' +
				'结果不进入建议中心、不可审批执行（fail-closed，不是 0 条建议）；' +
				'须按现场设备参数完成标定与业务签字后重新计算。';
		}
		// P1-G：suggest_reslot 0 建议 + input_quality_confidence=1.00 强提示
		if (tool === 'suggest_reslot') {
			const dq = (data && typeof data === 'object' ? (data as Record<string, any>).data_quality : null)
				|| (typeof data === 'object' && data !== null && 'data_quality' in data ? (data as any).data_quality : null);
			if (dq && typeof dq === 'object') {
				const warning = dq.interpretation_warning
					|| 'input_quality_confidence 是输入数据质量经验分档，不是推荐正确率或统计置信度；0 建议 + 1.00 仅表示输入数据完整但样本不足/无满足规则的建议，须现场逐条验收。';
				guard.reslotNotice =
					`${warning}（旧字段 confidence/recommendation_confidence 已弃用 deprecated=${dq.deprecated !== false}，前端不渲染）`;
			}
		}
	}
	if (guard.forecastUnusableCount > 0 || guard.unpredictedCount > 0 || guard.forecastQuality?.degraded === true) {
		const wmape = guard.forecastQuality?.wmape_pct;
		const wmapeText = typeof wmape === 'number' ? `（留出 WMAPE ${wmape}%）` : '';
		guard.degradationNotice =
			`预测已强制降级：${guard.forecastUnusableCount} 行 decision_usable=false、` +
			`${guard.unpredictedCount} 行 unpredicted=true${wmapeText}；` +
			'不得以点预测作为补货依据，请按历史日均 + 波动带人工复核。';
		// 第 51 轮 §3.2 / 第 57 轮 P1-C：样本 <30 或统计功效不足时全局 decision_usable=false；
		// 当前区间按 pinball 口径劣于零宽参照，仅作经验包络，不得用于决策。
		guard.intervalNotice =
			'预测区间已默认隐藏：当前区间按 pinball 口径劣于零宽参照（仅作经验包络，不得用于决策，不作为补货依据）；' +
			'样本 <30 或统计功效不足时全局 decision_usable=false，须现场 8-12 周真实历史重标定后方可展示。';
		guard.globalDecisionNotice =
			'全局决策可用性=false（样本不足/统计功效不足，不仅逐 SKU 低置信降级）；' +
			'禁止把点预测、区间或策略得分直接作为补货/选型决策依据。';
	}
	if (guard.modelAssumptions?.disclaimer) {
		guard.assumptionNotice = String(guard.modelAssumptions.disclaimer);
	} else if (guard.modelAssumptions) {
		guard.assumptionNotice = '仿真结果基于相对坐标估算，未建模提升机换层与站台排队，不得作为现场完工时间承诺。';
	}
	const weights = guard.objectiveWeights;
	const weightsNotice = weights
		? `；weights.max_urgent_count=${weights.max_urgent_count}、` +
			`uncovered_weight_mode=${weights.uncovered_weight_mode}、` +
			`weight_floor_applied=${weights.weight_floor_applied}，禁止跨批直接比 score` +
			(weights.large_batch_veto_risk === true
				? '；P1-3 大单量漏单一票否决风险：漏单权重淹没其他维度，须业务确认接受或设上限/分段'
				: '')
		: '';
	if (guard.autoComparison && guard.autoComparison.comparable === true) {
		const cmp = guard.autoComparison;
		// 第 51 轮 §3.1/§3.3：auto_is_best 与 weight_calibrated=false 必须同屏展示，
		// 并显式披露 candidates_evaluated / excluded_candidates，杜绝「AUTO 真的不是最优」误读。
		const evaluated = Array.isArray(cmp.candidates_evaluated)
			? cmp.candidates_evaluated.join('/')
			: 'AUTO/SKU/PRIORITY';
		const excluded = Array.isArray(cmp.excluded_candidates) && cmp.excluded_candidates.length
			? `；未评估 ${cmp.excluded_candidates.map((e: any) => e.strategy || '').join('/')}` +
				`（合成压测劣化，exclusion_provisional=true，须现场 ≥8 周真实回测复核，保留手选）`
			: '';
		if (cmp.auto_is_best === false) {
			guard.autoNotice =
				`AUTO 为稳健元策略，本批已按未校准收益函数在线选择 ${cmp.selected_strategy}` +
				`（auto_is_best=false，weight_calibrated=false；AUTO 基线 score=${cmp.auto_score}，` +
				`最优 score=${cmp.best_score}，AUTO 相对最优差 ${cmp.auto_vs_best_alternative_delta_pct}%）；` +
				`候选 ${evaluated}${excluded}；权重未业务标定，须人工确认${weightsNotice}。`;
		} else {
			guard.autoNotice =
				`AUTO 元策略本批选中基线 AUTO（auto_is_best=true，weight_calibrated=false，` +
				`score=${cmp.best_score}）；候选 ${evaluated}${excluded}；` +
				`权重未业务标定，AUTO 不宣称业务成本最优${weightsNotice}。`;
		}
	} else if (guard.autoComparison && guard.autoComparison.comparable === false) {
		guard.autoNotice =
			'AUTO 多策略对照不可用（数据完整度不足，weight_calibrated=false），已保持 AUTO 基线，须人工确认。';
	}
	return guard;
}
