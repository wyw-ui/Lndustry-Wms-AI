
export const FIELD_LABELS: Record<string, string> = {
	ok: '执行结果', error: '错误信息', count: '条数', meta: '附加信息', tool: '工具',
	type: '类型', name: '名称', code: '编码', status: '状态', message: '说明',
	result: '结果', reason: '原因', method: '方法', unit: '单位', score: '评分',
	note: '备注', confidence: '可信度', warnings: '警告', suggestions: '建议',

	sku_code: '物料编码', sku_name: '物料名称', doc_no: '单号', biz_no: '业务单号',
	order_numbers: '订单编号', warehouse_name: '仓库名称', warehouse_code: '仓库编码',
	warehouse_id: '仓库ID', source_warehouse: '来源仓库', target_warehouse: '目标仓库',
	location_code: '库位编码', current_location: '当前库位', suggested_location: '建议库位',
	location_status: '库位状态', ordered_locations: '库位顺序',
	from_location: '起点库位', to_location: '目标库位',
	container_code: '容器编码', target_location_id: '目标库位',

	qty: '数量', quantity: '数量', delta_qty: '差异量', on_hand_qty: '账面量',
	frozen_qty: '冻结量', locked_qty: '锁定量', available_qty: '可用量',
	total_quantity: '总数量', forecast_qty: '预测数量', suggested_qty: '建议数量',
	movement_count: '流水数', movement_type: '流水类型', direction: '方向',
	occurred_at: '发生时间', expect_qty: '需求数量',

	total_items: '库存记录数', total_skus: '物料种类数', total_warehouses: '仓库数',
	sku_count: '物料数', avg_orders_per_day: '日均订单数',

	severity: '严重度', clue: '线索', data_quality: '数据质量',
	data_completeness: '数据完整度（仅样本规模·非推荐正确率）',
	input_quality_confidence: '输入数据质量置信度（非推荐正确率）',
	deprecated: '旧字段已弃用标记',
	deprecated_fields: '已弃用旧字段清单',
	interpretation_warning: '口径强提示（非推荐正确率·须现场逐条验收）',
	anchor_assumption: '锚点假设', sample_days: '样本天数',
	requires_confirmation: '需人工确认', expected_gain: '预期收益',
	clustering_basis: '分组依据', priority_distribution: '优先级分布',
	risk_level: '风险等级', days_to_stockout: '预计缺货天数',
	estimated_distance: '预估距离', estimated_minutes: '预估耗时',
	stop_count: '停靠点数', suggested_headcount: '日均人力当量FTE（非排班人数）',
	delay_hours: '延迟小时数', next_maintenance_window: '下次维护窗口',
	avg_interval_days: '平均间隔天数',
	device_name: '设备名称', device_code: '设备编码', maintenance_type: '维护类型',
	sample_records: '样本记录数', elapsed_days: '已过天数', avg_labor_hours: '平均工时',
	avg_cost: '平均费用', historical_on_time_rate: '历史准时率', plan_time: '计划时间',
	actual_time: '实际时间', escalation: '处理建议', source_available: '来源仓可用量',
	target_available: '目标仓可用量', avg_daily_demand: '日均需求', trend_pct: '趋势',
	horizon_days: '预测周期', confidence_low: '波动下界（保守参考）', confidence_high: '波动上界（极端参考，非预测精度）',
	method_display: '计算方法', row_no: '排号', col_no: '列号', layer_no: '层号',
	matched_strategies: '命中策略', risks: '风险提示', in_transit_basis: '在途依据',

	truncated: '是否已截断', batch_no: '批次号', order_no: '订单号', adapter: '适配器',
	seasonal_missing_slots: '缺失季节样本日', active_sample_days: '有效出库天数',
	as_of: '计算基准时间', total_count: '总条数', returned_count: '返回条数',
	algorithm_version: '算法版本', params_hash: '参数指纹', reason_code: '结果原因',
	source_inventory_limit: '库存快照上限',
	wave_index: '波次序号', item_count: '条目数',
	wave_no: '波次号', trigger: '触发原因', forecast_window_qty: '预测窗口需求',
	lead_time_days: '提前期(天)', threshold_min_stock: '最低库存阈值',
	target_location: '目标库位', pallet_code: '托盘编码',

	value: '数值', congestion_factor: '拥堵系数', device_availability: '设备可用情况',
	suggestion_type: '建议类型', execution_type: '执行类型', external_id: '业务ID',
	external_no: '业务单号', recorded_at: '记录时间', priority: '优先级',
	algorithm: '算法', strategy: '策略', strategy_code: '策略编码',
	basis: '计算依据', detail: '说明', description: '说明',
};


export const SKIP_KEYS = new Set([
	'ok', 'tool', 'count', 'error', 'meta', 'adapter_name', 'agent_mode',
	'execution_mode', 'input_params_json', 'content_json', 'execution_result_json',
	'id', 'created_at', 'updated_at', 'approved_at', 'executed_at',
	'value', 'unit',
	// P1-G：旧字段 deprecated，前端不渲染；仅保留 API/报表兼容
	'recommendation_confidence',
]);


export function isTechnicalKey(key: string): boolean {
	return /^[A-Za-z][A-Za-z0-9_]*$/.test(key) && !FIELD_LABELS[key];
}


export function labelOf(key: string): string {
	return FIELD_LABELS[key] || (isTechnicalKey(key) ? '业务信息' : key);
}

// 字段口径提示：避免把“输入数据质量”误读为“推荐正确率”。
export const FIELD_TOOLTIPS: Record<string, string> = {
	confidence: '已弃用字段，等同数据完整度，仅反映样本规模，不是推荐正确率。',
	data_completeness: '输入数据完整度（样本天数与流水规模），不是推荐正确率；推荐正确性须现场按业务规则逐条验收。',
	input_quality_confidence: '输入数据质量置信度（0~1 经验分档，随样本规模与缺重量比例变化），不是推荐正确率、历史命中率或统计置信区间；推荐正确性须现场按『重品不上高层』等规则逐条验收。',
	recommendation_confidence: '已弃用别名，请改用 input_quality_confidence；这是输入数据质量置信度，不是推荐正确率；前端不渲染该字段。',
	interpretation_warning: '0 建议 + 1.00 仅表示输入数据完整但样本不足/无满足规则的建议，不是推荐正确率，须现场按业务规则逐条验收。',
};

export function tooltipOf(label: string): string | undefined {
	return FIELD_TOOLTIPS[label] || Object.entries(FIELD_TOOLTIPS).find(([k]) => label.includes(FIELD_LABELS[k] || k))?.[1];
}


const VALUE_LABELS: Record<string, string> = {
	location_unavailable: '拣货库位不可用',
	location_available: '库位可用',
	no_location: '无可用库位',
	CATEGORY_MERGE: '按品类合并',
	SKU_JACCARD: '按物料相似度',
	PRIORITY_AND_PLAN_TIME: '按优先级与计划时间',
	FIFO: '先进先出',
	FEFO: '先到期先出',
	WEIGHT_FIT: '承重适配',
	VOLUME_FIT: '容积适配',
	WEIGHT: '承重优先',
	VOLUME: '容积优先',
	CATEGORY: '品类优先',
	NEAREST: '距离最近',
	LOCATION_NEAREST: '就近库位',
	CATEGORY_AFFINITY: '同类物料聚集',
	AFFINITY_RULE: '关联物料聚集',
	COI: '周转率优先',
	PICK_PALLET_FIRST: '整托优先拣选',
	PALLET_FIRST: '整托优先',
	PUTAWAY_EMPTY: '空库位优先上架',
	EMPTY_LOCATION: '空库位优先',
	SKU: '物料', sku: '物料',
	SAVINGS: '节约法分组（实验/仅诊断·已自动降级·大样本劣于AUTO 6-18%·不参与默认推荐）',
	SEED: '种子分批（已废弃）',
	SEED_AND_SHIFT_LOCAL_SEARCH: '种子分批加邻域优化',
	CLARKE_WRIGHT_SAVINGS: '克拉克赖特节约法',
	S_SHAPE: 'S形路径',
	RETURN: '往返路径',
	PRIORITY: '优先级优先',
	SALES_OUT: '销售出库',
	AVAILABLE: '可用',
	ENABLED: '启用',
	DISABLED: '停用',
	LOCKED: '锁定',
	BLOCKED: '冻结',
	UNKNOWN: '未知',
	HIGH: '高', MEDIUM: '中', LOW: '低',
	high: '高', medium: '中', low: '低',
	query_inventory: '库存查询', inventory_summary: '库存汇总',
	suggest_waves: '波次建议', suggest_locations: '库位建议', suggest_reslot: '库位优化',
	forecast_demand: '需求预测', predict_stockout: '缺货预测',
	suggest_replenishment: '补货建议', suggest_transfer: '跨仓调拨',
	forecast_labor: '人力预测', detect_anomalies: '异常检测',
	predict_fulfillment_risk: '履约风险', predict_maintenance: '设备维护预测',
	suggest_pick_path: '拣货路径建议',
	pending: '待审批', approved: '已批准', executed: '已执行',
	failed: '执行失败', rejected: '已驳回', cancelled: '已撤销审批', rolled_back: '执行后回滚',
	no_data: '无可用数据', all_zero: '结果均为0', filtered: '全部被规则过滤',
	AUTO: '自动', MANUAL: '手动',
	true: '是', false: '否',
};


const METHOD_TECH_RE = /(移动平均|平滑趋势|分母|钳制|early\+|TSP|greedy|启发式最近邻|欧氏距离|行列坐标|col_no|row_no|置信区间|加权平均系数)/i;

export function valueText(v: any): string {
	const s = String(v ?? '').trim();
	if (VALUE_LABELS[s]) return VALUE_LABELS[s];
	if (METHOD_TECH_RE.test(s)) return '依据历史趋势估算，需人工确认';
	return s;
}


export function humanizeDateTime(text: string): string {
	return String(text ?? '').replace(
		/(?<!\d)(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T ](\d{1,2}):(\d{1,2})(?::(\d{1,2}))?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?(?!\d)/g,
		(_all, y: string, mo: string, d: string, h?: string, mi?: string, s?: string) => {
			const p = (n: number) => String(n).padStart(2, '0');
			const datePart = `${y}年${p(Number(mo))}月${p(Number(d))}日`;
			if (!h) return datePart;
			return `${datePart} ${p(Number(h))}时${p(Number(mi))}分${p(Number(s ?? 0))}秒`;
		},
	);
}


export function humanizeFreeText(text: string, warehouseNames: Record<string, string> = {}): string {
	let out = humanizeDateTime(String(text ?? ''));
	const wh = { ck1: '仓库1', ck2: '仓库2', ...warehouseNames };
	for (const [code, name] of Object.entries(wh)) {
		if (!code || !name) continue;
		out = out.replace(new RegExp(`(?<![A-Za-z0-9_])${code}(?![A-Za-z0-9_])`, 'g'), name);
	}
	out = out.replace(/(?<![A-Za-z0-9_])(location_unavailable|location_available|no_location)\s*[:：]\s*/gi, '');
	out = out.replace(/[^，。；\n]*?(?:移动平均|平滑趋势|分母\s*early|钳制\s*\[|TSP\s*greedy|欧氏距离|行列坐标)[^，。；\n]*/gi, '依据历史趋势估算，需人工确认');
	// 后端已中文化的文案里可能已含该短语，替换后去掉紧邻重复，避免"…需人工确认，依据历史趋势估算，需人工确认…"。
	out = out.replace(/(依据历史趋势估算，需人工确认)[，,\s]*(依据历史趋势估算，需人工确认)+/g, '$1');
	const keys = Object.keys(VALUE_LABELS).sort((a, b) => b.length - a.length);
	for (const k of keys) {
		out = out.replace(
			new RegExp(`(?<![A-Za-z0-9_])${k}(?![A-Za-z0-9_])`, 'gi'),
			VALUE_LABELS[k],
		);
	}
	return out;
}


export function displayValue(v: any): string {
	if (v === null || v === undefined || v === '') return '—';
	if (typeof v === 'boolean') return v ? '是' : '否';
	if (Array.isArray(v)) {
		if (!v.length) return '无';
		const parts = v.slice(0, 6).map((x) => {
			if (x && typeof x === 'object') {
				const inner = Object.keys(x)
					.filter((k) => !isTechnicalKey(k) && !SKIP_KEYS.has(k))
					.slice(0, 4)
					.map((k) => `${labelOf(k)}：${displayValue(x[k])}`)
					.filter((s) => !s.endsWith('：—'));
				return inner.join('，');
			}
			return typeof x === 'string' ? humanizeFreeText(x) : valueText(x);
		}).filter(Boolean);
		return parts.length ? parts.join('、') : '无';
	}
	if (typeof v === 'object') {
		const parts = Object.keys(v)
			.filter((k) => !isTechnicalKey(k) && !SKIP_KEYS.has(k))
			.slice(0, 6)
			.map((k) => `${labelOf(k)}：${displayValue(v[k])}`)
			.filter((s) => !s.endsWith('：—'));
		return parts.length ? parts.join('，') : '—';
	}
	if (typeof v === 'string') return humanizeFreeText(v);
	return valueText(v);
}
