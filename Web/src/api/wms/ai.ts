// ============================================================================
//
//
//
// ============================================================================
import axios, { type AxiosInstance } from 'axios';
import { AI_ENDPOINTS, bindPath } from './contract.generated';

const env = (window as any).__env__ || {};
const AI_BASE: string = env.VITE_AI_API_URL || `${window.location.protocol}//${window.location.hostname}:8100`;
// 端到端预算：连接池 + 工具并发 + 首轮推理缓存后，默认 90s；
// 现场 14B 首次冷启动较慢时可用 VITE_AI_TIMEOUT_MS 覆盖，不再无条件兜底 240s。
const AI_TIMEOUT_MS = Number(env.VITE_AI_TIMEOUT_MS) || 90000;

const aiHttp: AxiosInstance = axios.create({
	baseURL: AI_BASE,
	timeout: AI_TIMEOUT_MS,
	headers: { 'Content-Type': 'application/json' },
});

aiHttp.interceptors.request.use((config) => {
	try {
		const token = localStorage.getItem('access-token');
		if (token) config.headers['X-WMS-Token'] = token;
	} catch {
		/* 预期降级：忽略可选读取失败并保留已有值 */
	}
	return config;
});


export interface AiToolCall {
	id?: string;
	name?: string;
	arguments?: Record<string, any>;
	result?: {
		ok: boolean;
		tool?: string;
		data?: any;
		error?: string | null;
		meta?: Record<string, any>;
	};
	tool?: string;
	ok?: boolean;
	error?: string | null;
}


/** C-1：立库物理约束阻断后由 /chat 与 /chat/stream 顶层透传的可见提示 */
export interface AiBlockingExcluded {
	suggestion_type?: string;
	waves?: number[];
	reason?: string[];
	notice?: string;
}

export interface AiChatResponse {
	question?: string;
	session_id?: string;
	resolved_question?: string;
	answer: string;
	tool_calls: AiToolCall[];
	warnings?: string[];
	blocking_excluded?: AiBlockingExcluded[];
	mode: string;
	adapter?: string;
	suggestions?: any[];
}


export interface FormFieldDef {
	key: string;
	label: string;
	type: 'text' | 'number' | 'bool' | 'enum' | 'lookup' | 'datetime' | 'detail_list';
	min?: number;
	required?: boolean;
	default?: any;
	options?: Record<string, string>;
	lookup?: string;
	prompt?: string;
	item_fields?: FormFieldDef[];
}


export interface FormState {
	session_id: string;
	form_key: string;
	title: string;
	mode?: 'create' | 'update';
	wms_api: string;
	error?: string;
	confirm_mode: string;
	fields: FormFieldDef[];
	values: Record<string, any>;
	missing: Array<{ key: string; label: string; prompt: string; type: string }>;
	ready: boolean;
	question: string;
	answer: string;
}


export interface AiToolMeta {
	name: string;
	description: string;
	parameters: Record<string, any>;
	read_only: boolean;
}


export interface AiSuggestion {
	id: number;
	suggestion_type: string;
	status: string;
	content: any;
	created_at: string;
	[key: string]: any;
}

const aiApi = {
	
	health: () => aiHttp.get(AI_ENDPOINTS.health.path),
	
	tools: () => aiHttp.get<{ tools: AiToolMeta[] }>(AI_ENDPOINTS.tools.path),
	
	chat: (message: string, sessionId?: string) => aiHttp.post<AiChatResponse>(AI_ENDPOINTS.chat.path, { message, session_id: sessionId || '' }),

	resetChat: (sessionId: string) => aiHttp.post<{ reset: boolean }>(AI_ENDPOINTS['chat.reset'].path, { session_id: sessionId }),

	chatStream: async (
		message: string,
		sessionId: string,
		onStage: (text: string) => void,
	): Promise<AiChatResponse> => {
		const token = localStorage.getItem('access-token') || '';
		const response = await fetch(`${AI_BASE}${AI_ENDPOINTS['chat.stream'].path}`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json', 'X-WMS-Token': token },
			body: JSON.stringify({ message, session_id: sessionId }),
		});
		if (!response.ok || !response.body) throw new Error(`HTTP ${response.status}`);
		const reader = response.body.getReader();
		const decoder = new TextDecoder();
		let buffer = '';
		while (true) {
			const { value, done } = await reader.read();
			if (done) break;
			buffer += decoder.decode(value, { stream: true });
			const blocks = buffer.split('\n\n');
			buffer = blocks.pop() || '';
			for (const block of blocks) {
				const line = block.split('\n').find((item) => item.startsWith('data: '));
				if (!line) continue;
				const event = JSON.parse(line.slice(6));
				if (event.stage === 'final') return event.payload as AiChatResponse;
				if (event.stage === 'error') throw new Error(String(event.text || 'AI 服务异常'));
				if (event.text) onStage(String(event.text));
			}
		}
		throw new Error('流式响应提前结束');
	},
	
	forms: () => aiHttp.get<{ forms: Array<{ key: string; title: string; hints: string[] }>; confirm_mode: string }>(AI_ENDPOINTS['forms.list'].path),
	
	formChat: (payload: { message: string; session_id?: string; form_key?: string; mode?: 'create' | 'update'; keyword?: string }) =>
		aiHttp.post<FormState>(AI_ENDPOINTS['form.chat'].path, payload),

	resolveAction: (payload: { message: string; action?: string }) =>
		aiHttp.post<{
			ok: boolean; action: string; title: string; entity: string; component: string;
			mode: 'dialog' | 'confirm'; api: string;
			keyword: string; match: 'exact' | 'fuzzy'; hint: string;
			columns: string[]; labels: Record<string, string>; rows: Array<Record<string, any>>; count: number;
			error?: string;
		}>('/action/resolve', payload),
	
	recordOperationLog: (payload: {
		actor: string;
		execution_type: string;
		external_id: string | number;
		external_no: string;
		detail?: Record<string, any>;
	}) => aiHttp.post<{ recorded: boolean; trace: Record<string, any> }>(AI_ENDPOINTS['operation-logs.create'].path, payload),
	
	suggestions: (params?: { status?: string; suggestion_type?: string; limit?: number }) => aiHttp.get<{ items: AiSuggestion[] }>(AI_ENDPOINTS['suggestions.list'].path, { params }),
	
	suggestion: (id: number) => aiHttp.get<AiSuggestion>(bindPath(AI_ENDPOINTS['suggestions.get'].path, { suggestion_id: id })),
	
	suggestionLog: (id: number) => aiHttp.get(bindPath(AI_ENDPOINTS['suggestions.log'].path, { suggestion_id: id })),
	
	allExecutionTraces: () => aiHttp.get<{ items: any[]; count: number }>(AI_ENDPOINTS['execution-traces.list'].path),
	
	executionTrace: (id: number) => aiHttp.get(bindPath(AI_ENDPOINTS['suggestions.trace.get'].path, { suggestion_id: id })),
	recordExecutionTrace: (id: number, body: Record<string, any>) =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.trace.create'].path, { suggestion_id: id }), body),
	
	// 单账号现场口径：操作人自述填名字即留痕（写入 approved_by，非身份可信凭据），不设审批流程。
	approveSuggestion: (id: number, approver = 'AI Copilot 测评台', note = '') =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.approve'].path, { suggestion_id: id }), {
			approver, note,
		}),
	
	rejectSuggestion: (id: number, reason = '测评驳回', approver = 'AI Copilot 测评台') =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.reject'].path, { suggestion_id: id }), { approver, reason: reason || '测评驳回' }),
	
	rollbackSuggestion: (id: number, actor = 'AI Copilot 测评台') =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.rollback'].path, { suggestion_id: id }), { actor }),

	cancelSuggestion: (id: number, actor = 'AI Copilot 测评台', note = '') =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.cancel'].path, { suggestion_id: id }), { actor, note }),

	retrySuggestion: (id: number, actor = 'AI Copilot 测评台', note = '') =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.retry'].path, { suggestion_id: id }), { actor, note }),
	
	// 数字孪生仿真测试台（内部测试用途，结果不写入 WMS）
	simulationScenarios: () => aiHttp.get<{
		wave_strategies: string[]; routing_strategies: string[]; engine: string; purpose: string;
	}>('/simulation/scenarios'),

	simulationRun: (payload: {
		warehouse_code?: string; wave_strategy?: string; routing_strategy?: string;
		order_multiplier?: number; breakdown_device?: string; breakdown_at_minute?: number;
		breakdown_duration_minutes?: number; device_limit?: number; seed?: number;
		meters_per_grid?: number; walk_speed_m_per_min?: number; pick_minutes_per_stop?: number;
		virtual_agv_count?: number;
	}) => aiHttp.post<any>('/simulation/run', payload),

	simulationCompare: (payload: {
		warehouse_code?: string; seed?: number; baseline?: Record<string, any>; candidate?: Record<string, any>;
	}) => aiHttp.post<any>('/simulation/compare', payload),

	simulationHistory: () => aiHttp.get<{ items: Array<{ run_id: string; kind: string; scenario: any }>; count: number }>('/simulation/history'),

	simulationResult: (runId: string) => aiHttp.get<any>(`/simulation/result/${runId}`),

	// 数字孪生扩展能力（软件仿真模型，结果带 data_source 标注，不写入 WMS）
	twinMapf: (payload: { warehouse_code?: string; agv_count?: number; algorithm?: string }) =>
		aiHttp.post<any>('/twin/mapf', payload),
	twinJobasrp: (payload: { warehouse_code?: string; max_batch_size?: number; switch_cost?: number; improve_iterations?: number }) =>
		aiHttp.post<any>('/twin/jobasrp', payload),
	twinAgv: (payload: { command: string; agv_id?: string; target?: string; task_no?: string; trace_id?: string }) =>
		aiHttp.post<any>('/twin/agv', payload),
	twinAgvConfig: () => aiHttp.get<any>(bindPath(AI_ENDPOINTS['twin.agv-config'].path)),
	twinDeviceSignals: (nodeIds?: string) => aiHttp.get<any>('/twin/device-signals', { params: nodeIds ? { node_ids: nodeIds } : {} }),
	twinVision: (payload: { image_path: string; scene: string }) => aiHttp.post<any>('/twin/vision', payload),

	// 单据 OCR 三单核对（样例验证 / 已识别文本，差异入审计建议供人工审批，不写 WMS 业务表）
	ocrStatus: () => aiHttp.get<{ engine: string; available: boolean; install_hint: string; note: string }>('/ocr/status'),
	ocrReconcile: (payload: {
		receipt?: { text?: string; image_path?: string };
		shipment?: { text?: string; image_path?: string };
		invoice?: { text?: string; image_path?: string };
		amount_tolerance_pct?: number;
		amount_tolerance_abs?: number;
		create_suggestion?: boolean;
	}) => aiHttp.post<any>('/ocr/reconcile', payload),

	// 现场事件接入与主动决策调度
	ingestEvent: (payload: {
		event_type: string; event_id?: string; warehouse_code?: string; sku_code?: string;
		location_code?: string; task_no?: string; occurred_at?: string;
		payload?: Record<string, any>; trigger_proactive?: boolean;
	}) => aiHttp.post(AI_ENDPOINTS['events.ingest'].path, payload),

	proactiveStatus: () => aiHttp.get<any>(AI_ENDPOINTS['proactive.status'].path),
	proactiveRun: () => aiHttp.post<any>(AI_ENDPOINTS['proactive.run'].path),
	securityAcl: () => aiHttp.get<any>(AI_ENDPOINTS['security.acl'].path),

	// ROI 收益看板（只认真实执行成对基线；仿真收益单独标注，不作为真实节省）
	analyticsRoi: () => aiHttp.get<any>('/analytics/roi'),
	roiBaselines: () => aiHttp.get<{ items: any[]; count: number }>('/analytics/roi/baselines'),
	addRoiBaseline: (payload: {
		metric: string; before_value: number; after_value: number;
		source?: string; unit?: string; biz_no?: string; note?: string;
	}) => aiHttp.post<any>('/analytics/roi/baselines', payload),

	path: {
		executionTrace: (id: number) => bindPath(AI_ENDPOINTS['suggestions.trace.create'].path, { suggestion_id: id }),
		executionTraceRead: (id: number) => bindPath(AI_ENDPOINTS['suggestions.trace.get'].path, { suggestion_id: id }),
		approve: (id: number) => bindPath(AI_ENDPOINTS['suggestions.approve'].path, { suggestion_id: id }),
		reject: (id: number) => bindPath(AI_ENDPOINTS['suggestions.reject'].path, { suggestion_id: id }),
		rollback: (id: number) => bindPath(AI_ENDPOINTS['suggestions.rollback'].path, { suggestion_id: id }),
		cancel: (id: number) => bindPath(AI_ENDPOINTS['suggestions.cancel'].path, { suggestion_id: id }),
		retry: (id: number) => bindPath(AI_ENDPOINTS['suggestions.retry'].path, { suggestion_id: id }),
	},
};

export default aiApi;
