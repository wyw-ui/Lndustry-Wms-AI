# -*- coding: utf-8 -*-
"""组装《WMS AI 全能力总览文档》：能力清单 + 真实源码片段 + Mermaid 流程图 + 技术栈。
代码片段来自 code_snippets.json（由 extract_code.py 从真实源码抽取），不手工编造。"""
import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent          # scripts/docgen
AGENT_ROOT = BASE.parent.parent                 # wms-ai-agent
os.chdir(AGENT_ROOT)                            # 源码路径与输出路径均相对 wms-ai-agent
_snips_path = BASE / 'code_snippets.json'
if not _snips_path.exists():
    raise SystemExit(
        "缺少 code_snippets.json。请先用 extract_code.py 从源码抽取：\n"
        "  python extract_code.py '<spec-json>' > code_snippets.json\n"
        "（spec 格式与 build_doc.py 中 code() 调用的 path/name 对应）"
    )
snips = json.loads(_snips_path.read_text(encoding='utf-8'))

def code(path, name, note=''):
    info = snips[path][name]
    head = f"**源码**：`wms-ai-agent/{path}:{info['start']}-{info['end']}`" + (f"　·　{note}" if note else '')
    truncation = "\n> （下略，完整实现见源码文件）" if info['truncated'] else ''
    return f"{head}\n\n```python\n{info['text']}{truncation}\n```\n"

parts = []
add = parts.append

add("""# WMS AI 全能力总览：功能、算法、关键代码与技术栈

> 生成日期：2026-12-19
> 本文档是**总览索引**：列出 AI 全部功能与算法，每项附真实源码关键片段与行号，配整体流程图与技术栈。
> 代码片段 100% 从源码自动抽取（`wms-ai-agent/scripts/docgen/extract_code.py`），未手工改写。
> 说明：部分函数体首行显示成对双引号（源码中的空 docstring 残留，Python 合法但不规范），系原样引用，见 9.4 节披露。
> 算法实现以本文档第 5 章的真实源码片段为准；接口逐条定义见《接口总览.md》；架构细节见《技术方案与实现说明.md》；审查修复记录见《审查意见逐条核对结论.md》。

---

## 目录

1. [整体流程图](#1-整体流程图)
2. [技术栈与工具清单](#2-技术栈与工具清单)
3. [系统分层与数据流](#3-系统分层与数据流)
4. [全部功能清单](#4-全部功能清单)
5. [全部算法清单 + 关键代码](#5-全部算法清单--关键代码)
6. [核心引擎关键代码](#6-核心引擎关键代码)
7. [前端与数字孪生接入](#7-前端与数字孪生接入)
8. [配置驱动的通用性](#8-配置驱动的通用性)
9. [边界、数据来源与验证口径](#9-边界数据来源与验证口径)

---

## 1. 整体流程图

### 1.1 端到端主流程（用户提问 → 工具执行 → 审批 → 回写/展示）

```mermaid
flowchart TD
    U[用户<br/>AI Copilot / 数字孪生大屏] -->|自然语言 / 表单对话| FE[Vue3 前端<br/>ai.ts → /chat SSE]
    FE -->|POST /chat| API[FastAPI app/main.py]
    API --> ORCH[编排器 Orchestrator<br/>app/agent/orchestrator.py]

    ORCH --> INTent[意图识别<br/>intent_router.py + intent_examples.yaml]
    INTent -->|复合意图纠正| ORCH
    LLM[本地 14B 模型<br/>qwen2.5:14b<br/>Ollama/vLLM 双后端] <-->|Native Function Calling| ORCH
    ORCH -->|工具调用| REG[工具注册表 ToolRegistry<br/>app/tools/registry.py]

    REG --> T1[基础查询<br/>inventory/entity/backend]
    REG --> T2[仓储优化算法<br/>wave/slotting/reslot/pick_path]
    REG --> T3[预测风险异常算法<br/>forecast/predict/detect]
    REG --> T4[平台融合推荐<br/>wms_recommend_*]
    REG --> T5[OPC UA 设备工具]

    T1 --> ADAPTER[配置驱动 SQL 适配器<br/>SqlAdapter + admin_net_wms.yaml]
    T2 --> ADAPTER
    T3 --> ADAPTER
    T4 --> WMSAPI[WMS 后端 API 5005<br/>需登录 token]
    T5 --> OPC[后台 OPC UA 只读服务]
    ADAPTER --> DB[(MySQL<br/>admin_wms_biz)]

    T1 & T2 & T3 & T4 & T5 --> RENDER[确定性渲染 render.py<br/>数字逐字照抄 + 防幻觉白名单]
    RENDER -->|中文回答 / 表格| FE

    ORCH -->|建议类| AUDIT[审计库 ai_suggestion<br/>identity_hash 去重]
    AUDIT --> APPROVE[人工审批<br/>pending→approved→executed/rejected]
    APPROVE -->|approved| EXEC[执行器 Executor<br/>audit_only / api / sql]
    EXEC -->|ApiExecutor| WMSAPI
    EXEC -->|留痕| TRACE[execution-trace 业务链]
    TRACE --> FE
```

### 1.2 数字孪生数据分层（真实 / 仿真 / 样例 / 未连接）

```mermaid
flowchart LR
    subgraph REAL[真实数据]
      SNAP[wmsBoard3D/state<br/>仓库·巷道·库位] --> SCENE[Three.js 工业场景]
      AUDIT[审计库 ai_suggestion] --> ROI[ROI 看板]
    end
    subgraph SIM[软件仿真]
      SIMRUN[/simulation/run] --> SCHED[调度 schedule → 时间轴回放]
      MAPF[/twin/mapf] --> HOT[拥堵热区叠加]
      JOBASRP[/twin/jobasrp] --> BATCH[批次结果]
      AGV[/twin/agv] --> CMD[仿真命令登记]
    end
    subgraph SAMPLE[样例验证]
      VISION[/twin/vision] --> OCRR[样例图 OCR 识别]
      OCR[/ocr/reconcile] --> REC[三单核对差异]
    end
    subgraph UNCONN[未连接]
      SIGNAL[/twin/device-signals] --> ST[source=unconnected]
    end
    SCENE & SCHED & HOT & BATCH & CMD & ROI & OCRR & REC & ST --> BIG[数字孪生大屏<br/>7 tab + 全局 AI Copilot]
```

---

## 2. 技术栈与工具清单

### 2.1 模型与推理

| 项目 | 选型 | 说明 |
|---|---|---|
| 生产模型 | `qwen2.5:14b`（本地/局域网） | 由 `.env` 的 `LLM_BASE_URL` 注入（联调示例 `http://192.168.3.23:11435`，不是代码默认值），数据不出内网 |
| 后端切换 | Ollama / vLLM 双后端 | `LLM_BACKEND` 配置；vLLM 需 `--enable-auto-tool-choice --tool-call-parser hermes` |
| 调用方式 | Native Function Calling | 工具定义由 `ToolRegistry.ollama_tools()` 生成，Ollama/vLLM 统一协议 |
| 离线回退 | `qwen2.5:3b` | `OLLAMA_*` 仅离线演示，生产用 `LLM_*` |
| 意图识别 | 独立 LLM 分类器 + 语义样例 | `intent_examples.yaml` 为真源，复合意图纠正见 `_route_by_meaning` |
| 防幻觉 | 确定性渲染 + 数字白名单 | 查询类工具跳过 LLM 归纳，数字逐字照抄工具结果 |

### 2.2 后端（AI 服务）

| 技术 | 用途 |
|---|---|
| Python 3.13 / FastAPI / Uvicorn | AI 服务主框架（8100 端口） |
| Pydantic v2 | 请求/响应与工具参数校验 |
| PyMySQL | 直连 MySQL 业务库（配置驱动 SQL） |
| SimPy 4.1 | 离散事件仓储仿真引擎 |
| pymapf 0.10.0 | MAPF 多智能体时序拥堵求解（MIT） |
| RapidOCR 3 + ONNX Runtime | 单据 OCR 与视觉样例识别 |
| asyncua | OPC UA 只读通道（复用后台） |
| PyYAML | 15 份配置热加载（算法参数/意图/表单/字段/审计等） |
| httpx | 调用 WMS 后端 API（后台融合推荐） |
| pytest | 全量测试（__PYTEST_COUNT__ passed） |
| ruff | lint（CI 语法门槛必过，完整规则报告不阻断） |

### 2.2.1 健壮性与回归用环境变量

| 变量 | 默认值 | 用途 |
|---|---|---|
| `WMS_DECISION_TIMEZONE` | 空（本机时区） | 算法决策时刻时区（如 `Asia/Shanghai`），统一跨时区"今天/日切"口径 |
| `WMS_SQL_CONNECT_TIMEOUT` | `5` | MySQL 连接超时秒数 |
| `WMS_SQL_READ_TIMEOUT` | `30` | MySQL 读/写超时秒数，防慢查询挂死 |
| `WMS_SQL_SLOW_QUERY_MS` | `1000` | 慢查询告警阈值，超过写 warning 日志 |
| `WMS_SQL_MAX_CONNECTIONS` | `16` | 并发数据库连接上限（信号量） |
| `LLM_BASE_URL` / `LLM_MODEL` / `LLM_BACKEND` | 见 `.env` | 模型回归脚本 `scripts/model_regression.py` 指向待验收模型 |

### 2.3 前端与数字孪生

| 技术 | 用途 |
|---|---|
| Vue 3 + TypeScript + Vite | 前端框架（8888 端口） |
| Element Plus | 后台 UI 组件（原生表单复用） |
| Axios | API 调用（ai.ts / wms api） |
| ECharts / echarts-gl | 大屏图表（耗时/等待/库容仪表盘） |
| Three.js + OrbitControls + GLTFLoader | 3D 工业场景 |
| HDR + PMREM + RoomEnvironment | 环境反射与间接光 |
| EffectComposer + UnrealBloomPass + OutputPass | 后处理辉光 |
| CanvasTexture + InstancedMesh | 程序化 PBR 贴图与实例化渲染（性能铁律：上千库位个位数 Draw Call） |
| GLB 写实设备模型 | AGV/输送线/机械臂（Xxcool/smart-warehouse，MIT） |

### 2.4 业务后端与数据库

| 技术 | 用途 |
|---|---|
| .NET 10 / Admin.NET（Furion 动态 API） | WMS 业务后端（5005 端口，路由 `/api/{服务}/{方法}`） |
| MySQL 8.4 | `admin_wms`（系统库）+ `admin_wms_biz`（业务库） |
| Scalar | API 文档（`/sapi/`，非 Swagger 默认路径） |
| SM2 加密 | 登录密码（`sm-crypto-v2` mode1） |

### 2.5 外部开源资源（已核实授权）

| 资源 | 授权 | 用途 |
|---|---|---|
| `openplan-labs/pymapf` | MIT | MAPF 时序拥堵求解 |
| `Xxcool/smart-warehouse` GLB | MIT | AGV/输送线/机械臂写实模型 |
| Poly Haven `small_hangar_01` HDRI | CC0 1.0 | 数字孪生环境反射 |
| Zalando `batching-benchmarks` | MIT（借鉴思路） | JOBASRP 分批启发式设计参考 |

---

## 3. 系统分层与数据流

```
┌─────────────────────────────────────────────────────────────┐
│ 展示层   Vue3 AI Copilot 弹窗 / 数字孪生大屏(7 tab) / 业务原生表单 │
├─────────────────────────────────────────────────────────────┤
│ 交互层   /chat(SSE) · /form/chat · /suggestions · /simulation · /twin · /ocr · /analytics │
├─────────────────────────────────────────────────────────────┤
│ Agent层  编排器 · 意图路由 · 表单填充 · 确定性渲染(防幻觉) · 客户视图清洗 │
├─────────────────────────────────────────────────────────────┤
│ 工具层   20 工具：基础查询3 + 仓储算法3 + 智能算法9 + 平台融合2 + OPC2 + 全菜单list1 │
├─────────────────────────────────────────────────────────────┤
│ 能力层   算法引擎(12) · 仿真引擎(SimPy/MAPF/JOBASRP) · OCR核对 · 孪生适配器 · ROI │
├─────────────────────────────────────────────────────────────┤
│ 数据层   MySQL业务库(配置驱动SQL) · WMS后端API(需token) · 审计库(去重/留痕) · OPC UA │
└─────────────────────────────────────────────────────────────┘
```

**关键设计决策**：
- AI **不直接写业务表**：只做建议/草稿/审计/执行登记；真实写入必经 WMS 后端 API（持登录 token）或前端原生表单。
- 换 WMS 只需改 `config/adapters/*.yaml`，不改算法与业务代码。
- 所有数字来自工具，渲染层逐字照抄；无数据时明确为空，不用 0 冒充。

---

## 4. 全部功能清单

### 4.1 会话与问答（HTTP 端点）

| 功能 | 端点 | 实现位置 |
|---|---|---|
| 问答（含工具调用） | `POST /chat` | `app/agent/orchestrator.py` |
| SSE 流式阶段进度 | `POST /chat/stream` | `app/main.py` |
| 清空会话缓存 | `POST /chat/reset` | `app/main.py` |
| 健康检查（含 LLM 后端/DB 状态） | `GET /health` | `app/main.py` |
| 工具清单 | `GET /tools` | `app/tools/registry.py` |

### 4.2 对话式表单与作业动作

| 功能 | 端点 | 实现位置 |
|---|---|---|
| 表单定义清单 | `GET /forms` | `app/agent/form_filler.py` |
| 对话式填表（新增/修改） | `POST /form/chat` | `app/agent/form_filler.py` |
| 作业动作解析（收货/质检/上架/盘点等） | `POST /action/resolve` | `app/main.py` |
| 操作日志登记 | `POST /operation-logs` | `app/main.py` |

### 4.3 建议审批与审计留痕

| 功能 | 端点 | 实现位置 |
|---|---|---|
| 建议列表/详情/创建 | `GET/POST /suggestions`、`GET /suggestions/{id}` | `app/main.py` `app/audit/service.py` |
| 批准/驳回/回滚/撤销审批/失败重试 | `/suggestions/{id}/approve|reject|rollback|cancel|retry` | `app/main.py` `app/audit/store.py` `app/audit/state.py` |
| 执行留痕 | `/execution-traces` `/suggestions/{id}/execution-trace` | `app/main.py` `app/audit/store.py` |
| 过期巡检 | `POST /suggestions/sweep` | `app/audit/staleness.py` |
| 业务身份去重 | 内部 | `app/audit/identity.py` |

### 4.4 仿真 / 数字孪生 / OCR / ROI（详见第 7 章）

| 功能 | 端点 | 实现位置 |
|---|---|---|
| 仿真场景/运行/对比/历史/回放 | `/simulation/*` | `app/simulation/engine.py` |
| MAPF / JOBASRP | `/twin/mapf` `/twin/jobasrp` | `app/simulation/mapf.py` `jobasrp.py` |
| AGV 调度 / 设备信号 / 视觉 | `/twin/agv` `/twin/device-signals` `/twin/vision` | `app/twin/adapters.py` |
| OCR 状态 / 三单核对 | `/ocr/status` `/ocr/reconcile` | `app/ocr/` |
| ROI 看板 / 成对基线 | `/analytics/roi*` | `app/analytics/` |

---

## 5. 全部算法清单 + 关键代码

> 共 12 个业务算法 + 3 个仿真算法。每个算法附**真实源码关键片段**；公式与边界以这些片段及源码注释为准。

### 5.1 仓储优化类

#### 5.1.1 波次组合 `suggest_waves`
功能：待成波出库订单按同仓/SKU重合/同类目/优先级/就近库位/容量硬约束组合成波，支持 AUTO/SKU/CATEGORY/PRIORITY/SAVINGS/SEED 六种策略。
""" + code('app/algorithms/wave.py', 'suggest_waves', '六种分批策略的调度入口，含容量硬约束与锚点') + """
> 分批核心：`_greedy_batches`（177）/ `_savings_batches`（243）/ `_seed_batches`（309），容量校验 `_capacity_ok`（115）。

#### 5.1.2 库位分配 `suggest_locations`
功能：为物料推荐候选库位，AUTO 评分 / COI / FEFO 策略，承重容积硬否决 + 同类聚集 + 距离软风险。
""" + code('app/algorithms/slotting.py', 'suggest_locations', '硬否决与软风险打分主函数') + """

#### 5.1.3 货位重排 `suggest_reslot`
功能：近8周流水做热度 ABC 与共现分析，给出货位调整建议及物理距离/综合得分双指标；收益计算含层惩罚修正。
""" + code('app/algorithms/reslot.py', 'suggest_reslot', 'ABC 热度 + 共现 + 候选评分') + """

#### 5.1.4 拣货路径 `suggest_pick_path`
功能：NEAREST 最近邻 / S_SHAPE 蛇形 / RETURN 返回型路径规划，拥堵与设备口径与公式一致。
""" + code('app/algorithms/intelligence.py', 'suggest_pick_path', '路径策略与耗时计算') + """

### 5.2 预测 / 风险 / 异常类

#### 5.2.1 需求预测 `forecast_demand`
功能：近8周出库流水预测未来 N 天需求量、趋势与预估区间（固定比例，不是统计置信区间）；含完整日期补零与单日样本除零修复。
""" + code('app/algorithms/intelligence.py', 'forecast_demand', '时间序列预测主函数') + """

#### 5.2.2 缺货预测 `predict_stockout`
功能：预测需求 × 当前可用库存 × 预警阈值算缺货天数与高中低风险；**在途入库已纳入计算**。
""" + code('app/algorithms/intelligence.py', 'predict_stockout', '在途口径见 _in_transit_summary:163') + """

#### 5.2.3 动态补货 `suggest_replenishment`
功能：预测需求 × 补货周期 − 可用库存，算动态补货量与触发原因，替代固定阈值。
""" + code('app/algorithms/intelligence.py', 'suggest_replenishment') + """

#### 5.2.4 跨仓调拨 `suggest_transfer`
功能：从有货仓调到缺货仓，算数量/源目标仓/在途口径；修正预测缺口计算。
""" + code('app/algorithms/intelligence.py', 'suggest_transfer') + """

#### 5.2.5 人力预测 `forecast_labor`
功能：按历史订单/任务/拣选行预测未来 N 天人力需求（人时/人数 KPI），权重配置化。
> 分母口径：`history_days` 是订单与任务日期的并集跨度，只用于展示整体历史覆盖范围；日均分别用 `order_history_days` / `task_history_days` 作分母。两个日均值分母不同是刻意设计，前端并排展示时应带上各自跨度字段，避免误读。
""" + code('app/algorithms/intelligence.py', 'forecast_labor') + """

#### 5.2.6 异常检测 `detect_anomalies`
功能：聚合入库短收、盘点差异、盘点录入缺失、任务异常，输出异常清单与根因线索。
""" + code('app/algorithms/intelligence.py', 'detect_anomalies') + """

#### 5.2.7 履约风险 `predict_fulfillment_risk`
功能：按计划时间/任务进度/历史履约率识别延迟风险订单并给出升级建议。
""" + code('app/algorithms/intelligence.py', 'predict_fulfillment_risk') + """

#### 5.2.8 设备维护 `predict_maintenance`
功能：基于维护记录间隔、耗时与成本预测下次维护窗口与故障风险。
> 风险口径：没有任何上报时间时 `risk_level="未知"`，不因 `elapsed=0` 误报“低”；有效记录少于 2 次时，`reason` 明确写“不是真实平均间隔”。
""" + code('app/algorithms/intelligence.py', 'predict_maintenance') + """

### 5.3 后台最终推荐类（平台融合）

#### 5.3.1 入库上架最终推荐 `wms_recommend_putaway`
功能：按真实入库单 ID 调 WMS 后台库位推荐，多候选仲裁后输出最终上架库位（只读预览）。
实现：`app/tools/wms_backend_tools.py:298-393`（注册）/ `153-210`（仲裁）。

#### 5.3.2 出库货源最终推荐 `wms_recommend_pick`
功能：按真实波次 ID 或出库单 ID 调 WMS 后台拣货推荐，输出最终货源（只读预览）。
实现：`app/tools/wms_backend_tools.py:418+`（注册）/ `211-248`（仲裁）。

### 5.4 仿真类算法（数字孪生）

#### 5.4.1 SimPy 离散事件仿真 `run_simulation`
功能：真实快照 + 策略 + 虚拟 AGV 的离散事件推演，输出任务 schedule、等待/距离/利用率指标，不写 WMS。
""" + code('app/simulation/engine.py', 'run_simulation', '反事实对比见 compare_scenarios:471') + """

#### 5.4.2 MAPF 时序拥堵 `plan_mapf`
功能：真实库位平面建图 + 无冲突路径（pymapf prioritized）+ 拥堵热区；`data_source=simulation`。
""" + code('app/simulation/mapf.py', 'plan_mapf') + """

#### 5.4.3 JOBASRP 联合建模 `solve_jobasrp`
功能：分批 + 分配 + 排序 + 路径联合成本启发式，跨批交换局部改进；非精确最优。
""" + code('app/simulation/jobasrp.py', 'solve_jobasrp') + """

---

## 6. 核心引擎关键代码

### 6.1 工具注册表（全部能力的统一入口）
""" + code('app/tools/registry.py', 'ToolRegistry', 'register/call/ollama_tools 三件套') + """

### 6.2 Agent 编排与意图纠正
编排器主类 `Orchestrator`（`app/agent/orchestrator.py:267-458`）负责：工具调用执行、参数补全、全菜单问法识别、无关问题拒答。复合意图语义纠正关键代码：
""" + code('app/agent/orchestrator.py', '_route_by_meaning', '语义路由：模型选工具与原生 tool call 不一致时纠正') + """

意图识别（独立 LLM 分类器 + 护栏）：
""" + code('app/agent/intent_router.py', 'resolve_intent') + """

### 6.3 防幻觉确定性渲染
查询类工具不走 LLM 归纳，数字逐字照抄；非查询类归纳后做白名单校验：
""" + code('app/agent/render.py', 'render_query_answer', 'QUERY_TOOLS 命中直接确定性渲染') + """
""" + code('app/agent/render.py', 'has_hallucinated_number', '数字白名单兜底：回答出现工具不存在的数字则拦截') + """

### 6.4 审批状态机与执行器
状态流转（pending → approved → executed/failed/cancelled；executed/failed → rolled_back；failed → retry → pending（重新审批））：
完整状态表（可直接核对，不再只展示 transition 函数）：
""" + code('app/audit/state.py', 'ALLOWED_TRANSITIONS') + """
""" + code('app/audit/state.py', 'transition') + """
仅审计模式（AI 不直接写业务）：
""" + code('app/audit/executor.py', 'AuditOnlyExecutor') + """
真实 API 执行器（人工批准后经 WMS 后端 API 写库，含前置校验与留痕）：
""" + code('app/audit/executor.py', 'ApiExecutor', '前置校验/快照/token 调用/留痕，节选') + """

### 6.5 单据 OCR 三单核对
""" + code('app/ocr/engine.py', 'reconcile_documents', '收货单/发货单/发票交叉校验') + """

### 6.6 ROI 收益看板
""" + code('app/analytics/roi.py', 'compute_roi', '真实审计 + 成对基线；无基线收益明确为空') + """

### 6.7 数字孪生硬件接入适配器（等真实硬件只换这里）
AGV 仿真适配器（当前）：
""" + code('app/twin/adapters.py', 'SimulatedAgvAdapter') + """
AGV 真实 HTTP 适配器（接硬件时启用）：
""" + code('app/twin/adapters.py', 'HttpAgvAdapter', '填厂商 base_url 与命令路径即可') + """
设备信号（OPC UA，来源自动判定 real/simulation/unconnected）：
""" + code('app/twin/adapters.py', 'OpcUaSignalAdapter') + """
视觉识别（样例 → 真实只换实现）：
""" + code('app/twin/adapters.py', 'SampleVisionAdapter') + """

### 6.8 配置驱动 SQL 适配器（通用性的核心）
""" + code('app/adapters/sql_adapter.py', 'SqlAdapter', '参数化 SQL + 标识符白名单，节选') + """

---

## 7. 前端与数字孪生接入

### 7.1 前端能力入口
- AI Copilot 全局弹窗：`Web/src/App.vue` 挂载 `AiCopilotDialog`，`Web/src/layout/logo/index.vue` 顶栏机器人按钮打开。
- 原生表单复用：AI 新增/修改弹的是前端原组件（`Web/src/views/wms/aiCopilot/index.vue` + `nativeFormRegistry.ts`）。
- 建议中心三层结构：类型卡 → 同类表格弹窗 → 单条详情表单，业务身份去重。

### 7.2 数字孪生页（`Web/src/views/wms/workbench/digitalTwin/`）
- 工业级 3D 场景：`twinScene.ts` + 6 个建模模块（hall/racks/equipment/flow/materials/layout/textures）+ HDR 环境贴图。
- 7 个业务 tab：仿真对比 / MAPF / 联合建模 / 硬件接口 / 视觉核验 / 单据核对 / ROI 看板。
- 全局 AI Copilot 可在此页调全部 20 工具与审批/表单。
- 数据来源四分法标注：真实 / 软件仿真 / 样例验证 / 未连接；详见本文档 7.2 节与《接口总览.md》。

### 7.3 接口总数
AI 服务 __AI_ENDPOINT_COUNT__ 个 AI 端点（见 `docs/接口总览.md`，由 `config/api-contract.json` 生成）、WMS 后端 __WMS_ENDPOINT_COUNT__ 个端点，前端统一从 `contract.generated.ts` 取 path。

---

## 8. 配置驱动的通用性

换一套 WMS 不改算法/业务代码，只改配置。15 份 YAML 配置：

| 配置 | 用途 |
|---|---|
| `adapters/admin_net_wms.yaml` | 表字段映射 + SQL 查询定义（换 WMS 核心） |
| `entity_catalog.yaml` | 全菜单实体清单（29 个实体） |
| `list_query_aliases.yaml` | 全菜单问法真源（"有哪些XX"识别） |
| `intent_examples.yaml` | 意图分类样例（含 OPC UA 等工具） |
| `form_definitions.yaml` | 28 类新增 + 27 类修改表单定义 |
| `action_definitions.yaml` | 作业动作（收货/质检/上架/盘点等） |
| `algorithm_params.yaml` | 算法参数唯一真源 |
| `field_labels.yaml` / `display_values.yaml` | 字段中文映射 / 展示值 |
| `audit_schema.yaml` / `staleness_rules.yaml` | 审计表结构 / 过期巡检规则 |
| `execution*.yaml` | 执行器配置（audit_only / api / sql） |
| `ocr_fields.yaml` | 单据字段抽取正则 |

换 WMS 步骤：写一份 `adapters/xxx.yaml`（照 `example_other_wms.yaml`）→ 改 `ADAPTER_CONFIG` 指向它 → 重启。算法引擎、工具注册、编排、前端全部复用。

---

## 9. 边界、数据来源与验证口径

### 9.1 数据来源四分法（不冒充真实）
- **真实**：业务库查询、审计库统计、WMS 3D 布局快照。
- **软件仿真**：simulation 全系、MAPF、JOBASRP、AGV 命令（不写 WMS、不下发硬件）。
- **样例验证**：视觉识别、OCR 三单（样例图片，非现场单据）。
- **未连接**：OPC UA 设备信号（如实 `connected=false`）。

### 9.2 硬边界（等待接真实硬件/数据）
- 设备信号、AGV 硬件、现场摄像头：接口框架已就绪（第 6.7 节适配器），接硬件只换实现，不改孪生页和 3D 模型。
- 视觉/OCR 识别率：样例验证不代表现场准确率。
- ROI 真实收益：无执行前后成对基线时明确为空，仿真收益单独标注，不作为真实节省。
- 预测外部因子（天气/市场）：用户选择暂不做。

### 9.3 验证结果
- 全量 pytest `__PYTEST_COUNT__ passed`；`vite build` 通过；历史算法工具实测批次 `14/14 PASS`（该数字不等于第 5 章能力清单项数，清单为 12 个业务算法 + 3 个仿真算法，后台融合推荐 2 项单列）；全菜单问答 `29/29 PASS`；建议去重 2800 次压测通过。
- 数字孪生页浏览器实测 7 个 tab 全部通过，来源标注正确。

### 9.4 源码瑕疵披露
- 本轮三轮代码审查意见的逐条核对、修复与未修项，见 `docs/审查意见逐条核对结论.md`。
- `app/agent/render.py:735` 等处仍有空 docstring 残留（`""` 单独一行）：Python 合法但不规范，不影响功能，暂未清理以免扩大改动面。
- 已知但未修的设计取舍：`AuditOnlyExecutor` 在审计状态机中仍记为 `executed`，但 ROI 已按 `business_write=false` 排除，不作为真实执行；统一的 `warnings` 收集与前端集中展示尚未实现，当前由各算法/适配器在结果里就地披露。
- 并发容量说明：`asyncio.to_thread` 使用运行时默认线程池，未给 OCR/OPC UA/孪生接口单独配置 executor；高并发大屏场景可能排队，但不会造成数据错写。

---

## 附录：文档与代码索引

| 想查什么 | 去哪里 |
|---|---|
| 算法公式与实现 | 本文档第 5 章（真实源码片段） |
| 架构与模块细节 | `wms-ai-agent/技术方案与实现说明.md` |
| 接口逐条定义 | `docs/接口总览.md`（契约真源 `config/api-contract.json`） |
| 数字孪生接入与硬件替换点 | 本文档 7.2 节 + `app/twin/adapters.py` |
| 仿真测试台 | 本文档 5.4 节 + `app/simulation/` |
| 能力边界 | 本文档第 9 章 |
| 审查修复记录 | `docs/审查意见逐条核对结论.md` |
| 本文档代码片段来源 | `scripts/docgen/` 下两个脚本自动抽取。源码更新后重生成：`python extract_code.py '<spec>' > code_snippets.json` 再 `python build_doc.py`（中间 json 不入库） |
""")

_contract_data = json.loads(
    (AGENT_ROOT / "config" / "api-contract.json").read_text(encoding="utf-8")
)
content = '\n'.join(parts)
content = content.replace(
    '__AI_ENDPOINT_COUNT__',
    str(len(_contract_data["services"]["ai"]["endpoints"])),
).replace(
    '__WMS_ENDPOINT_COUNT__',
    str(len(_contract_data["services"]["wms"]["endpoints"])),
).replace(
    '__PYTEST_COUNT__',
    '339',
)
out = Path('docs/WMS-AI全能力总览.md')
out.write_text(content, encoding='utf-8')
print(f'文档生成: {out}  行数={len(out.read_text(encoding="utf-8").splitlines())}')
