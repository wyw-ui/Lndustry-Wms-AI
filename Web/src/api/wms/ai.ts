// ============================================================================
// WMS AI 接入服务（独立 Python FastAPI，默认 127.0.0.1:8100）前端封装。
//
// 【为什么不走 /@/utils/request】
//   request.ts 绑定后端 5005 的 VITE_API_URL、会自动加 Bearer token 并弹
//   Element 错误框。AI 服务是另一套进程、无鉴权、响应结构也不同，走它会
//   串 token 且错误提示重复，故这里用独立 axios 实例。
//
// 【地址来源】优先 window.__env__.VITE_AI_API_URL，未配置则回退当前主机 8100，
//   便于外部测评机器访问（不会写死 127.0.0.1 导致远程打不到）。
//
// 【接口路径】全部来自 contract.generated.ts（唯一真源：
//   wms-ai-agent/config/api-contract.json），本文件禁止硬编码 AI 端点。
// ============================================================================
import axios, { type AxiosInstance } from 'axios';
import { AI_ENDPOINTS, bindPath } from './contract.generated';

const env = (window as any).__env__ || {};
const AI_BASE: string = env.VITE_AI_API_URL || `${window.location.protocol}//${window.location.hostname}:8100`;

const aiHttp: AxiosInstance = axios.create({
	baseURL: AI_BASE,
	timeout: 240000, // 建议类工具走本地 3B CPU 推理，秒级起步，留足超时
	headers: { 'Content-Type': 'application/json' },
});

// 【融合模式】把已登录的 WMS token 透给 AI 服务，用于调用后台只读推荐接口。
// AI 服务不保存任何后台账号密码；权限完全跟随当前登录用户。
// 读取 localStorage 而不是引 request.ts，避免两套 axios 实例循环依赖。
aiHttp.interceptors.request.use((config) => {
	try {
		const token = localStorage.getItem('access-token');
		if (token) config.headers['X-WMS-Token'] = token;
	} catch {
		// 非浏览器环境忽略
	}
	return config;
});

/** 工具/编排层返回的单个调用结果（与后端 /chat 实际结构一致） */
export interface AiToolCall {
	id?: string;
	name?: string;             // 工具名（后端字段是 name，不是 tool）
	arguments?: Record<string, any>;
	result?: {
		ok: boolean;
		tool?: string;
		data?: any;
		error?: string | null;
		meta?: Record<string, any>;  // list_records 的列定义/中文标签
	};
	// 以下为前端归一化后的展示字段（两个页面把 name/result.ok 归一化到这里）
	tool?: string;
	ok?: boolean;
	error?: string | null;
}

/** POST /chat 响应 */
export interface AiChatResponse {
	question?: string;
	answer: string;
	tool_calls: AiToolCall[];
	mode: string;
	adapter?: string;
	suggestions?: any[];
}

/** 对话式表单字段定义 */
export interface FormFieldDef {
	key: string;
	label: string;
	type: 'text' | 'number' | 'bool' | 'enum' | 'lookup' | 'datetime' | 'detail_list';
	required?: boolean;
	default?: any;
	options?: Record<string, string>;
	lookup?: string;
	prompt?: string;
	item_fields?: FormFieldDef[];
}

/** 对话式表单会话状态 */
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

/** /tools 响应中的单个工具 */
export interface AiToolMeta {
	name: string;
	description: string;
	parameters: Record<string, any>;
	read_only: boolean;
}

/** 建议审批记录 */
export interface AiSuggestion {
	id: number;
	suggestion_type: string;
	status: string;
	content: any;
	created_at: string;
	[key: string]: any;
}

const aiApi = {
	/** 服务健康与模式（db / ollama / tools 数量） */
	health: () => aiHttp.get(AI_ENDPOINTS.health.path),
	/** 可用工具清单（全部只读） */
	tools: () => aiHttp.get<{ tools: AiToolMeta[] }>(AI_ENDPOINTS.tools.path),
	/** 自然语言对话：查库存 / 要建议，核心入口 */
	chat: (message: string) => aiHttp.post<AiChatResponse>(AI_ENDPOINTS.chat.path, { message }),
	/** 可对话式填写的表单清单 */
	forms: () => aiHttp.get<{ forms: Array<{ key: string; title: string; hints: string[] }>; confirm_mode: string }>(AI_ENDPOINTS['forms.list'].path),
	/** 对话式填表：推进会话（抽字段/追问/预览） */
	formChat: (payload: { message: string; session_id?: string; form_key?: string; mode?: 'create' | 'update'; keyword?: string }) =>
		aiHttp.post<FormState>(AI_ENDPOINTS['form.chat'].path, payload),
	/** 所有 AI 操作统一留痕（建表/新增单据也进操作日志） */
	recordOperationLog: (payload: {
		actor: string;
		execution_type: string;
		external_id: string | number;
		external_no: string;
		detail?: Record<string, any>;
	}) => aiHttp.post<{ recorded: boolean; trace: Record<string, any> }>(AI_ENDPOINTS['operation-logs.create'].path, payload),
	/** 建议列表 */
	suggestions: (params?: { status?: string; limit?: number }) => aiHttp.get<{ items: AiSuggestion[] }>(AI_ENDPOINTS['suggestions.list'].path, { params }),
	/** 单条建议详情 */
	suggestion: (id: number) => aiHttp.get<AiSuggestion>(bindPath(AI_ENDPOINTS['suggestions.get'].path, { suggestion_id: id })),
	/** 审批日志 */
	suggestionLog: (id: number) => aiHttp.get(bindPath(AI_ENDPOINTS['suggestions.log'].path, { suggestion_id: id })),
	/** 全局操作日志：所有通过 AI 执行过的任务留痕 */
	allExecutionTraces: () => aiHttp.get<{ items: any[]; count: number }>(AI_ENDPOINTS['execution-traces.list'].path),
	/** 执行留痕（前端真实写库成功后的回调登记） */
	executionTrace: (id: number) => aiHttp.get(bindPath(AI_ENDPOINTS['suggestions.trace.get'].path, { suggestion_id: id })),
	recordExecutionTrace: (id: number, body: Record<string, any>) =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.trace.create'].path, { suggestion_id: id }), body),
	/** 批准（触发执行器，默认 audit_only 不写业务库）。后端 ApproveRequest 必填 approver。 */
	approveSuggestion: (id: number, approver = 'AI Copilot 测评台', note = '') =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.approve'].path, { suggestion_id: id }), { approver, note }),
	/** 驳回。后端 RejectRequest 必填 approver 与非空 reason。 */
	rejectSuggestion: (id: number, reason = '测评驳回', approver = 'AI Copilot 测评台') =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.reject'].path, { suggestion_id: id }), { approver, reason: reason || '测评驳回' }),
	/** 回滚（仅终态 executed/failed 可回滚，重复 409）。后端 RollbackRequest 必填 actor。 */
	rollbackSuggestion: (id: number, actor = 'AI Copilot 测评台') =>
		aiHttp.post(bindPath(AI_ENDPOINTS['suggestions.rollback'].path, { suggestion_id: id }), { actor }),
	/** 原始路径拼接入口：供页面内 fetch 调用，避免页面再写一次 /suggestions/... */
	path: {
		executionTrace: (id: number) => bindPath(AI_ENDPOINTS['suggestions.trace.create'].path, { suggestion_id: id }),
		executionTraceRead: (id: number) => bindPath(AI_ENDPOINTS['suggestions.trace.get'].path, { suggestion_id: id }),
		approve: (id: number) => bindPath(AI_ENDPOINTS['suggestions.approve'].path, { suggestion_id: id }),
		reject: (id: number) => bindPath(AI_ENDPOINTS['suggestions.reject'].path, { suggestion_id: id }),
		rollback: (id: number) => bindPath(AI_ENDPOINTS['suggestions.rollback'].path, { suggestion_id: id }),
	},
};

export default aiApi;
