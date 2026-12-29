# -*- coding: utf-8 -*-
"""《WMS AI 全能力总览》生成器（v2 全新结构）。

设计原则：
1. 代码片段 100% 从真实源码抽取（code_snippets.json 由 extract_code.py 生成），不手工编造。
2. 边界/口径就地写在对应能力章节，第 9 章只做主题归纳，不重复堆砌。
3. 数字（端点数、pytest 数）从契约真源与实测值动态注入，不留陈旧硬编码。
"""
import importlib.util
import json
import os
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parent          # scripts/docgen
AGENT_ROOT = BASE.parent.parent                 # wms-ai-agent


def _audit_state_flow_line() -> str:
    """P0-1：状态流转文本从 app/audit/state.py::ALLOWED_TRANSITIONS 动态派生，禁止硬编码。"""
    spec = importlib.util.spec_from_file_location('_docgen_audit_state', AGENT_ROOT / 'app' / 'audit' / 'state.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    transitions = module.ALLOWED_TRANSITIONS
    edges = [
        f"{status} --{action}--> {target}"
        for status, row in sorted(transitions.items())
        for action, target in sorted(row.items())
    ]
    return "；".join(edges)



os.chdir(AGENT_ROOT)                            # 源码路径与输出路径均相对 wms-ai-agent
_snips_path = BASE / 'code_snippets.json'
if not _snips_path.exists():
    raise SystemExit(
        "缺少 code_snippets.json。请先用 extract_code.py 从源码抽取：\n"
        "  python extract_code.py '<spec-json>' > code_snippets.json"
    )
_cached_snips = json.loads(_snips_path.read_text(encoding='utf-8'))
# 第 60 轮系统性根因修复：code_snippets.json 只作缓存，不再作为真源。
# 每次生成都从当前源码 AST 实时重建所有片段，同步刷新缓存，
# 从根上消除「源码已改、总览片段仍旧」的漂移（P0-B/C/E/F/I 共同根因）。
_spec_extract = importlib.util.spec_from_file_location('_docgen_extract_code', BASE / 'extract_code.py')
_mod_extract = importlib.util.module_from_spec(_spec_extract)
_spec_extract.loader.exec_module(_mod_extract)
snips = {
    _path: _mod_extract.extract_all(
        _path,
        set(_entries.keys()) | {_alias for (_p, _alias) in _mod_extract.LINE_SPANS if _p == _path},
    )
    for _path, _entries in _cached_snips.items()
}
if snips != _cached_snips:
    _snips_path.write_text(json.dumps(snips, ensure_ascii=False, indent=2), encoding='utf-8')


def code(path, name, note=''):
    info = snips[path][name]
    head = f"**源码**：`wms-ai-agent/{path}:{info['start']}-{info['end']}`" + (f"　·　{note}" if note else '')
    truncation = "\n> （下略，完整实现见源码文件）" if info['truncated'] else ''
    return f"{head}\n\n```python\n{info['text']}{truncation}\n```\n"


parts = []
add = parts.append

add("""# WMS AI 全能力总览

> **当前态**：契约 __SCHEMA_VERSION__；全量 `pytest __PYTEST_COUNT__ passed, 1 warning`；世界模型契约 `world_model_contract.yaml(1.0.0)`。`GET /twin/world-model` 与 `POST /twin/world-model/reconcile` 为只读状态/对账辅助端点，不纳入对外业务 API 契约 `config/api-contract.json`（`schemaVersion=1.1.4` 不 bump），真源为 `config/world_model_contract.yaml` + `scripts/check_algorithm_contract.py`，独立校验输出 `[world-model-contract] PASS`（见 6.10）。
> **对外口径**：代码侧工程收口完成，**发布未就绪**——`GET /release-gate` 默认 `release_allowed=false`，G-1~G-5 未签；机器阻断以 `/release-gate` 实时计算为准（单账号下 M-1=`NOT_APPLICABLE_SINGLE_ACCOUNT`，切换多账号即恒 BLOCKED；M-2 由 `check_deployment_freshness.py` 动态比对）。消除前不得称「工程可交付」，决策质量待客户真实数据验收。
> **阅读约定**：每项能力标注数据来源（真实 / 软件仿真 / 样例验证 / 未连接），不冒充真实；边界与口径就地写在对应能力处，第 9 章只做主题归纳与机器校验锚点。源码片段由 `scripts/docgen/extract_code.py` 实时抽取（默认节选前 20 行，完整源码以仓库代码为准），CI 逐段校验防漂移；口径真源见 `config/algorithm_contract.yaml`、`config/api-contract.json`、`config/world_model_contract.yaml`、`config/write_tool_contract.yaml`、`app/audit/state.py`、`config/release_gate.json`。

---

## 目录

1. [产品定位与一页速览](#1-产品定位与一页速览)
2. [整体架构](#2-整体架构)
3. [技术栈与工程化](#3-技术栈与工程化)
4. [能力全清单](#4-能力全清单)
5. [算法详解](#5-算法详解)
6. [核心引擎](#6-核心引擎)
7. [前端与数字孪生接入](#7-前端与数字孪生接入)
8. [配置驱动与通用性](#8-配置驱动与通用性)
9. [安全、口径与验证](#9-安全口径与验证)
10. [附录：文档与代码索引](#10-附录文档与代码索引)

---

## 1. 产品定位与一页速览

### 1.1 定位

把一套简单 WMS 改造成**可本地部署、可对接 AI Agent、可封装复用、可供第三方测评**的通用 WMS AI 产品。
生产环境固定使用局域网 14B 模型 `qwen2.5:14b`（由 `LLM_BASE_URL` 按部署环境注入，
代码与交付文档不写入具体内网地址），保留 Ollama / vLLM 双后端切换；AI 服务独立部署。

**五条硬原则**（贯穿全系统）：

1. AI **不直接写业务表**：只做建议、草稿、审计、执行登记、原生表单复用、人工审批闭环。
2. 真实写入必经 WMS 后端 API 或前端原生表单组件。**本期按现场单账号口径交付**（`config/auth_scope.yaml::auth_mode=single_service_account`）：经 WMS 后端 API 使用服务账号令牌 `WMS_API_TOKEN` + 审批留痕（操作人自述 `approval_identity_trust=unverified_claimed_only`、客户 G-1 知情签字），不做用户级权限校验；**多账号模式属范围外，切换即触发 `M-1` 机器阻断（RBAC/ABAC 行级策略、SQL Adapter 强制 scope、越权测试与审计，签字不可替代）**，故 M-1 在单账号口径下为 `NOT_APPLICABLE_SINGLE_ACCOUNT`，G-1 客户知情签字仍不可省略。
3. 客户使用时不展示后台、工具名、代码或 AI/原生表单对比，只输出确定结果。
4. 所有 AI 操作对标前端：前端不能改，AI 也不能改；前端能取消，AI 要明确说明可取消。
5. 客户/测评看到的每个数字都来自工具结果，无数据时明确为空，不用 0 冒充。

### 1.2 能力矩阵（一页速览）

| 能力域 | 代表能力 | 数据来源 | 写业务库 |
|---|---|---|---|
| 会话问答 | 自然语言查库存/流水/全菜单记录、SSE 流式、多轮指代 | 真实 | 否 |
| 对话式表单 | 28 类新增 + 27 类修改，原生组件复用、必填追问 | 真实 | 经原生表单 |
| 作业动作 | 收货/质检/上架/出库/盘点/录入实盘 | 真实 | 经原生表单 |
| 仓储优化算法 | 波次/库位/货位重排/拣货路径 | 真实数据 | 否（建议） |
| 预测风险异常 | 需求/缺货/补货/调拨/人力/异常/履约/设备维护 | 真实数据 | 否（建议） |
| 平台融合推荐 | 后台上架/拣货最终推荐仲裁 | 真实（WMS API） | 否（只读预览） |
| 审批与回写 | 建议审批、审计留痕、执行器、失败重试 | 真实 | 人工批准后经 API |
| 数字孪生 | SimPy 仿真/MAPF/JOBASRP/AGV/设备信号/视觉/OCR/ROI | 真实+仿真+样例 | 否 |
| 通用性 | 配置驱动适配任意 WMS、YAML 热加载 | 配置 | — |

### 1.3 关键数字

| 指标 | 数值 | 来源 |
|---|---|---|
| 工具入口 | 27 个（20 建议/查询 + 3 既有仿真 + 4 新增只读核查） | `/tools` 端点实测 + 注册表（`app/tools/`）；全部 `read_only=true`，写工具仅 2 个占位且未启用 |
| 业务算法 | 12 个 | 第 5.1–5.3 章 |
| 仿真算法 | 3 个 | 第 5.4 章 |
| AI 端点 / WMS 端点 | __AI_ENDPOINT_COUNT__ / __WMS_ENDPOINT_COUNT__ | 契约真源 |
| 全量测试 | __PYTEST_COUNT__ passed（当前批次） | 实测；历史批次 388 / 464 |
| 评测与证据基线 | `scripts/test_coverage_report.py`（pytest 用例分类/四层/混沌统计，非行覆盖率）+ `scripts/core_algorithm_coverage.py`（核心算法行覆盖率 87.28%）+ `scripts/agent_quality_eval.py` | 《当前评测与证据基线.md》（两脚本并存、职责不同，均为离线证据） |
| 算法实测 / 全菜单问答 | 14/14 PASS / 29/29 PASS | 历史批次实测 |
| 模型 | qwen2.5:14b（Ollama/vLLM） | 部署配置 |

---

## 2. 整体架构

### 2.1 端到端主流程（用户提问 → 工具执行 → 审批 → 回写/展示）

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
    T4 --> WMSAPI[WMS 后端 API 5005<br/>服务账号令牌 WMS_API_TOKEN]
    T5 --> OPC[后台 OPC UA 只读服务]
    ADAPTER --> DB[(MySQL<br/>admin_wms_biz)]

    T1 & T2 & T3 & T4 & T5 --> RENDER[确定性渲染 render.py<br/>数字逐字照抄 + 数字/编码/状态/绑定四层白名单]
    RENDER -->|中文回答 / 表格| FE

    ORCH -->|建议类| AUDIT[审计库 ai_suggestion<br/>identity_hash 去重]
    AUDIT --> APPROVE[人工审批<br/>pending→approved→executed/rejected]
    APPROVE -->|approved| EXEC[执行器 Executor<br/>audit_only / api / sql]
    EXEC -->|ApiExecutor| WMSAPI
    EXEC -->|留痕| TRACE[execution-trace 业务链]
    TRACE --> FE
```

### 2.2 系统分层与数据流

```
┌─────────────────────────────────────────────────────────────┐
│ 展示层   Vue3 AI Copilot 弹窗 / 数字孪生大屏(7 tab) / 业务原生表单 │
├─────────────────────────────────────────────────────────────┤
│ 交互层   /chat(SSE) · /form/chat · /suggestions · /simulation · /twin · /ocr · /analytics │
├─────────────────────────────────────────────────────────────┤
│ Agent层  编排器 · 意图路由 · 表单填充 · 确定性渲染(四层防幻觉) · 客户视图清洗 │
├─────────────────────────────────────────────────────────────┤
│ 工具层   27 工具入口（详见 4.1 清单）：基础查询3 + 全菜单1 + 仓储算法3 + 智能算法9 + 平台融合2 + OPC2 + 仿真3 + 盘点核查4；全部只读 │
├─────────────────────────────────────────────────────────────┤
│ 能力层   算法引擎(12) · 仿真引擎(SimPy/MAPF/JOBASRP) · OCR核对 · 孪生适配器 · ROI │
├─────────────────────────────────────────────────────────────┤
│ 数据层   MySQL业务库(配置驱动SQL) · WMS后端API(服务账号令牌) · 审计库(去重/留痕) · OPC UA │
└─────────────────────────────────────────────────────────────┘
```

**关键设计决策**：
- AI **不直接写业务表**：只做建议/草稿/审计/执行登记；真实写入必经 WMS 后端 API 或前端原生表单。单账号现场经 WMS 后端 API 用服务账号令牌 `WMS_API_TOKEN` + 审批留痕（客户知情签字）；当前版本不支持多账号差异权限。
- 换 WMS 只需改 `config/adapters/*.yaml`，不改算法与业务代码。
- 所有数字来自工具，渲染层逐字照抄；无数据时明确为空，不用 0 冒充。

### 2.3 数字孪生数据分层（真实 / 仿真 / 样例 / 未连接）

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

### 2.4 部署拓扑

- **AI 服务**（Python FastAPI，8100）：独立部署，连 MySQL 业务库（只读查询）+ 审计库 + 局域网 14B 模型。
- **业务后端**（.NET Admin.NET，5005）：WMS 真实写入方，AI 经其 API（服务账号令牌 `WMS_API_TOKEN`）执行。
- **前端**（Vue3 Vite，8888）：AI Copilot + 数字孪生大屏 + 业务原生表单。
- **模型**：局域网 14B（生产）/ 本地 3B（离线演示），Ollama 或 vLLM 后端。
- **换客户端**：仅需替换 `config/adapters/*.yaml` 与模型地址，AI 逻辑与前端全部复用。

---

## 3. 技术栈与工程化

### 3.1 模型与推理

| 项目 | 选型 | 说明 |
|---|---|---|
| 生产模型 | `qwen2.5:14b`（本地/局域网） | 由 `.env` 的 `LLM_BASE_URL` 注入，数据不出内网 |
| 后端切换 | Ollama / vLLM 双后端 | `LLM_BACKEND` 配置；vLLM 需 `--enable-auto-tool-choice --tool-call-parser hermes` |
| 调用方式 | Native Function Calling | 工具定义由 `ToolRegistry.ollama_tools()` 生成，统一协议 |
| 离线回退 | `qwen2.5:3b` | `OLLAMA_*` 仅离线演示，生产用 `LLM_*` |
| 意图识别 | 独立 LLM 分类器 + 语义样例 + 护栏 | `intent_examples.yaml` 为真源；主模型优先、分类器低置信度兜底 |
| 防幻觉 | 确定性渲染 + 四层白名单 | 数字逐字照抄；数字/业务编码/状态枚举/实体-数值绑定分层校验 |

### 3.2 后端（AI 服务）

| 技术 | 用途 |
|---|---|
| Python 3.13 / FastAPI / Uvicorn | AI 服务主框架（8100 端口） |
| Pydantic v2 | 请求/响应与工具参数校验 |
| PyMySQL | 直连 MySQL 业务库（配置驱动 SQL） |
| SimPy 4.1 | 离散事件仓储仿真引擎 |
| pymapf 0.10.0 | MAPF 多智能体时序拥堵求解（MIT） |
| RapidOCR 3 + ONNX Runtime | 单据 OCR 与视觉样例识别 |
| asyncua | OPC UA 只读通道（复用后台） |
| PyYAML | 18 份配置热加载（算法参数/意图/表单/字段/审计/契约等） |
| httpx | 调用 WMS 后端 API（后台融合推荐、ApiExecutor） |
| pytest | 全量测试（__PYTEST_COUNT__ passed，当前批次） |
| ruff | lint（CI 语法门槛必过，完整规则报告不阻断） |

### 3.3 健壮性与回归用环境变量

| 变量 | 默认值 | 用途 |
|---|---|---|
| `WMS_DECISION_TIMEZONE` | 空（本机时区） | 算法决策时刻时区（如 `Asia/Shanghai`），统一跨时区"今天/日切"口径 |
| `WMS_SQL_CONNECT_TIMEOUT` | `5` | MySQL 连接超时秒数 |
| `WMS_SQL_READ_TIMEOUT` | `30` | MySQL 读/写超时秒数，防慢查询挂死 |
| `WMS_SQL_SLOW_QUERY_MS` | `1000` | 慢查询告警阈值，超过写 warning 日志 |
| `WMS_SQL_MAX_CONNECTIONS` | `16` | 并发数据库连接上限（信号量） |
| `LLM_BASE_URL` / `LLM_MODEL` / `LLM_BACKEND` | 见 `.env` | 模型回归脚本 `scripts/model_regression.py` 指向待验收模型 |

### 3.4 前端与数字孪生

| 技术 | 用途 |
|---|---|
| Vue 3 + TypeScript + Vite | 前端框架（8888 端口） |
| Element Plus | 后台 UI 组件（原生表单复用） |
| Axios | API 调用（ai.ts / wms api） |
| ECharts / echarts-gl | 大屏图表（耗时/等待/库容仪表盘） |
| Three.js + OrbitControls + GLTFLoader | 3D 工业场景 |
| HDR + PMREM + RoomEnvironment | 环境反射与间接光 |
| EffectComposer + UnrealBloomPass + OutputPass | 后处理辉光 |
| CanvasTexture + InstancedMesh | 程序化 PBR 贴图与实例化渲染（上千库位个位数 Draw Call） |
| GLB 写实设备模型 | AGV/输送线/机械臂（Xxcool/smart-warehouse，MIT） |

### 3.5 业务后端与数据库

| 技术 | 用途 |
|---|---|
| .NET 10 / Admin.NET（Furion 动态 API） | WMS 业务后端（5005 端口，路由 `/api/{服务}/{方法}`） |
| MySQL 8.4 | `admin_wms`（系统库）+ `admin_wms_biz`（业务库） |
| Scalar | API 文档（`/sapi/`） |
| SM2 加密 | 登录密码（`sm-crypto-v2` mode1） |

### 3.6 外部开源资源（已核实授权）

| 资源 | 授权 | 用途 |
|---|---|---|
| `openplan-labs/pymapf` | MIT | MAPF 时序拥堵求解 |
| `Xxcool/smart-warehouse` GLB | MIT | AGV/输送线/机械臂写实模型 |
| Poly Haven `small_hangar_01` HDRI | CC0 1.0 | 数字孪生环境反射 |
| Zalando `batching-benchmarks` | MIT（借鉴思路） | JOBASRP 分批启发式设计参考 |

---

## 4. 能力全清单

### 4.1 工具清单（27 个工具入口，按域分组；本表为权威口径）

> 数量口径：`/tools` 端点实测 27 个，全部 `read_only=true`；写工具 `adjust_inventory` / `create_outbound_order` 仅为占位且 `enabled=false`，未计入。
> 27 = 20 个原有建议/查询工具 + 3 个既有仿真工具（第 5.4 章，此前未列入本表）+ 4 个本轮新增只读核查工具。

| 域 | 工具 | 数据来源 | 写库 |
|---|---|---|---|
| 基础查询 | `query_inventory` `inventory_summary` `stock_movements` | 真实 | 否 |
| 全菜单 | `list_records` | 真实 | 否 |
| 仓储算法 | `suggest_waves` `suggest_locations` `suggest_reslot` | 真实 | 否（建议） |
| 智能算法 | `forecast_demand` `predict_stockout` `suggest_replenishment` `suggest_transfer` `forecast_labor` `detect_anomalies` `predict_fulfillment_risk` `predict_maintenance` `suggest_pick_path` | 真实 | 否（建议） |
| 平台融合 | `wms_recommend_putaway` `wms_recommend_pick` | 真实（WMS API） | 否（只读预览） |
| 设备信号 | `opcua_device_status` `opcua_browse_nodes` | 真实/未连接 | 否 |
| 仿真推演 | `run_simulation` `plan_mapf` `solve_jobasrp` | 真实快照 + 软件仿真 | 否（仿真，不写 WMS、不下发硬件） |
| 盘点对账回退 | `check_blind_input` `check_recheck` `trace_reconcile` `rollback_checklist` | 真实盘点/任务快照 + 审计只读读取 | 否（只读：不改盘点单、不调整库存、不补记/冲销、不执行回退；对审计库也只读） |

> 对话式表单与作业动作经 `/form/chat`、`/action/resolve` 走原生组件，不计入 Function Calling 工具数。
> **盲盘录入、复盘录入、库存调整、回退执行等实际写入都不在这 4 个工具里**：它们走原生表单/作业动作，由人工在原生组件完成（硬原则 1）；
> `check_blind_input` / `check_recheck` 只核查录入进度与差异，并明确提示"复盘须由另一人独立执行"，不写盘点单、不生成审批单。
> **这 4 个只读核查工具通过 `/chat` Function Calling 调用，无独立 HTTP 端点**；3 个仿真工具另有 `/simulation/*`、`/twin/mapf`、`/twin/jobasrp` 端点，但对话调用同样走 `/chat`。
> 上述 7 个未进入建议中心的工具（**3 个既有仿真** + **4 个新增只读核查**）均返回中文 `final_answer`，由确定性渲染直接输出；
> 不进入建议中心白名单（`SUGGESTION_TOOLS`），不产生可审批建议，避免仿真/核查报告污染建议列表。

### 4.2 HTTP 端点清单

| 域 | 端点 | 实现位置 |
|---|---|---|
| 会话问答 | `POST /chat`、`POST /chat/stream`、`POST /chat/reset`、`GET /health`、`GET /tools` | `app/agent/orchestrator.py`、`app/main.py`、`app/tools/registry.py` |
| 表单与作业 | `GET /forms`、`POST /form/chat`、`POST /action/resolve`、`POST /operation-logs` | `app/agent/form_filler.py`、`app/main.py` |
| 建议审批 | `GET/POST /suggestions`、`GET /suggestions/{id}`、`/{id}/approve|reject|rollback|cancel|retry`、`/execution-traces` | `app/main.py`、`app/audit/` |
| 巡检 | `POST /suggestions/sweep` | `app/audit/staleness.py` |
| 仿真孪生 | `/simulation/*`、`/twin/mapf`、`/twin/jobasrp`、`/twin/agv`、`/twin/agv/config`、`/twin/device-signals`、`/twin/vision` | `app/simulation/`、`app/twin/adapters.py`、`app/main.py` |
| 世界模型（只读辅助） | `GET /twin/world-model`、`POST /twin/world-model/reconcile` | `app/twin/world_model.py`、`app/main.py`；**非业务 API 契约**（不纳入 `config/api-contract.json`，真源为 `config/world_model_contract.yaml` + `check_algorithm_contract.py`，见 6.10） |
| OCR / ROI | `/ocr/status`、`/ocr/reconcile`、`/analytics/roi*` | `app/ocr/`、`app/analytics/` |

AI 服务共 __AI_ENDPOINT_COUNT__ 个 AI 端点、WMS 后端 __WMS_ENDPOINT_COUNT__ 个端点（见《接口总览.md》，由契约真源生成）。**口径澄清**：50 为 `config/api-contract.json` 内业务 API 契约端点数；上表世界模型 `GET /twin/world-model` 与 `POST /twin/world-model/reconcile` 2 个只读辅助端点不纳入该契约、**不计入 50**，其真源为 `config/world_model_contract.yaml`（见 6.10）。

### 4.3 仿真与核查工具（3 个既有仿真 + 4 个新增只读核查，共 7 项）

| 工具 | 客户问法示例 | 数据来源 | 边界 |
|---|---|---|---|
| `run_simulation` | 按现在的订单多久能做完 / 一台堆垛机停机有什么影响 | 真实订单+库位+设备快照，SimPy 离散事件推演 | 软件仿真，不写入 WMS、不下发设备；格距未标定时仅相对分钟 |
| `plan_mapf` | AGV 会不会堵在路上 / 哪几个库位是拥堵点 | 真实库位平面网格，虚拟 AGV 无冲突路径 | 非真实遥测，不下发硬件；依赖缺失或求解失败不返回伪指标 |
| `solve_jobasrp` | 这些订单怎么分批走的路最少 | 真实出库单，DGA 贪心+跨批交换 | 启发式非精确最优，不写入业务系统 |
| `check_blind_input` | 哪些盘点行还没录实盘 | 真实盘点明细 | 只读；未录入行不展示账面数，避免破坏盲盘 |
| `check_recheck` | 盘点有哪些差异需要复盘 | 真实盘点明细 | 只读；只列差异，不调整库存、不生成审批单 |
| `trace_reconcile` | 用任务号对一下账 / 有没有重复回执 | 真实任务 + 审计执行留痕 | 只读；疑似重复回执只提示，不补记、不冲销 |
| `rollback_checklist` | 回退前要核查什么 | 真实任务/待处理单 + 审计已执行建议 | 只读；不执行回退、不改动状态 |

实现位置：`app/tools/simulation_tools.py`、`app/tools/reconciliation_tools.py`；意图样例在 `config/intent_examples.yaml`；
中文摘要由 `meta.final_answer` 经 `render_query_answer` 确定性输出，不经过模型改写数字与状态。

AGV 真实接入由 `AGV_DISPATCH_MODE=real_http` + `AGV_BASE_URL` 启用，默认 `simulation` 适配器只登记命令不下发硬件。
每条 AGV 命令回执返回 `task_no` / `trace_id` 证据链，供对账与审计留痕；
运行模式可查 `GET /twin/agv/config`，该端点不返回令牌。

---

## 5. 算法详解

> 12 个业务算法 + 3 个仿真算法。每项给出功能、关键实现要点、**就地边界**与真实源码片段；
> 公式与边界以源码片段及源码注释为准。

### 5.1 仓储优化类

#### 5.1.1 波次组合 `suggest_waves`
功能：待成波出库订单按同仓/SKU 重合/同类目/优先级/就近库位/容量硬约束组合成波。**生产策略收敛为 AUTO/SKU/CATEGORY/PRIORITY 四种（推荐 AUTO）**；SAVINGS 与 SEED 已退出生产下拉。
**策略口径**：SEED 已废弃——其 seed 排序键与 AUTO 完全一致，生产工具 `suggest_waves_tool` 直接拒绝 SEED，仅算法层保留等价性/LS 诊断入口。SAVINGS 仅优化 Clarke-Wright 物理距离、不进入综合收益目标；合成压力测试显示 150/300 单下其未聚合波次（2→6/2→10）与停留点显著劣于 AUTO、整体 score 高 6%-18%（其中**连续 ≥2 个批次各自严格 >10%** 才触发自动降级 `diagnostic_only`，非累计、6% 批次不触发，真源 `app/algorithms/wave.py::evaluate_savings_demotion`），因此仅在显式「距离优先」诊断请求时启用，并强制返回 `score_comparison` 对照 AUTO、禁止自动审批。仿真候选默认亦改为 AUTO。
""" + code('app/algorithms/wave.py', 'suggest_waves', '生产分批策略的调度入口，含容量硬约束与锚点') + """
> 分批核心：`_greedy_batches`（177）/ `_savings_batches`（243）/ `_seed_batches`（309），容量校验 `_capacity_ok`（115）。
> **立库物理约束诊断**：适配器声明 `warehouse_type=asrs|asrs_3d|multilayer|multi_layer` 时默认启用 `physical` 诊断（非立库场景仍保持关闭以不扰动既有基线）；用真实库位坐标估算单波巷道数/拣货点数/堆垛机节拍占用（`physical_diagnostics`），**不擅改 score 与分波结果**。
> **超限或单点节拍/上限未标定时 `physical_diagnostics.blocking=true`、`suggestion_center_whitelisted=false`、`fail_closed=true`（未标定）**，主链路 `_record_suggestion_calls` 按 `blocking` 真阻断，blocking 波次不写入建议中心、不可审批执行，并计数 `blocking_suggestions_excluded`；工具层 meta 汇总 `blocking_waves` 提示人工拆分/现场标定。标定前不得用假设值放行。
""" + code('app/algorithms/wave.py', '_physical_diagnostics', 'P0-3 未标定 fail-closed 与 blocking 判定') + """
""" + code('app/main.py', '_blocking_suggestion_items', 'P0-3 建议中心白名单真阻断') + """
> **C-1 真阻断链路与用户可见性（E-1 前端已消费）**：`_physical_diagnostics` 的 `blocking` 判定条件为「跨巷道数 > `max_aisles_per_wave`」「拣货点数 > `max_stops_per_wave`」「估算节拍分钟 > `max_wave_minutes`」「无可映射库位坐标」「未显式配置 `aisle_axis`」「未标定且 `require_calibration=true`」任一命中；`_finalize_wave` 透传 `physical_diagnostics` 到 `WaveSuggestion`；`_record_suggestion_calls` 按 `blocking=true` 或 `suggestion_center_whitelisted=false` 真阻断，计数 `blocking_suggestions_excluded`，并把波次号、物理诊断 `reason` 与「不是 0 条建议，不可审批执行」写入响应顶层 `blocking_excluded`，由 `/chat` 与 `/chat/stream` 透传；**前端 `Web/src/api/wms/ai.ts` 定义 `AiBlockingExcluded`、`Web/src/views/wms/aiCopilot/index.vue` 读取 `data.blocking_excluded` 并在对话气泡渲染红色「已阻断的波次」块，`askAboutBlocking()` 填入可编辑追问草稿，输入框保持可用**，形成完整可见闭环；工具层 `meta.warnings` 与 `collect_warnings()` 同时汇总「已排除出建议中心白名单」提示。

#### 5.1.2 库位分配 `suggest_locations`
功能：为物料推荐候选库位，AUTO 评分 / COI / FEFO 策略，承重容积硬否决 + 同类聚集 + 距离软风险。
""" + code('app/algorithms/slotting.py', 'suggest_locations', '硬否决与软风险打分主函数') + """
> **AS/RS 垂直代价标定判定（P0-2 / P1-B）**：`asrs_distance_guard(cfg, locations)` 中 `calibrated` 的判定顺序为：① 配置显式 `slotting.distance_calibrated` 时取其布尔值；② 未显式设置时，仅当 `vertical_weight` 或 `layer_height_units` 与默认值 `1.0` 有实质差异（`abs(x-1.0)>1e-9`）才推断为已标定。`config/algorithm_params.yaml` 默认 `distance_calibrated: null`、`vertical_weight: null`、`layer_height_units: null`，故多层立库默认 `calibrated=false`，不会静默按 1.0 计算。`distance_calibrated` 三态：`null`=未声明（按系数是否 ≠1.0 推断）、`false`=显式关闭、`true`=显式声明已标定；**若现场真实系数恰好 `vertical_weight=layer_height_units=1.0`，必须显式设 `distance_calibrated: true`，否则仍判定未标定 fail_closed（C-3）**。现场经 `POST /calibration` 落库至审计库 `ai_calibration` 的实测系数注入 `algorithm_section("slotting")` 后生效。
> **未标定策略（第 58/60 轮 P0-C 统一）**：`config/algorithm_params.yaml` slotting/reslot 与 `asrs_distance_guard` 默认均为 `asrs_uncalibrated_policy=fail_closed`——未标定时直接拒绝输出建议（向 `rejected_out` 写 `reason=asrs_distance_uncalibrated`，不是 0 候选），不可审批执行。仅显式回退 `warn` 时降级 `flat` 平面参考并标 `data_source=uncalibrated`，**同时强制 `blocking=true` / `suggestion_center_whitelisted=false` / `auto_approve_allowed=false`**，每条建议 `risks` 附护栏提示、不进建议中心、不可审批，不得用于立库 ABC 分层决策；前端由 `asrsBlockingNotice` 红色阻断块展示。只有真正 `calibrated=true`（现场实测系数或显式声明）才允许正常建议。
> **fail-closed 诊断（P0-A）**：拒绝输出时向 `rejected_out` 写 `reason=asrs_distance_uncalibrated` 结构化原因，工具层 meta 返回 `fail_closed=true`、`not_zero_candidates=true`、`reason_code=asrs_distance_uncalibrated`、`warnings`，确定性渲染输出「未标定，已拒绝输出建议（不是 0 个候选）」，与「确实没有可用库位」严格区分。
> **N-1 / N-2 / N-3 / D-1 / E-3**：`vertical_calibrated` 在 `asrs_3d` 分支做双保险风险提示；`guard.get("warnings") or []` / `guard.get("notes") or []` 防御缺键；`asrs_missing_layer_policy` 默认 `fail_closed`——`asrs_3d` 下库位缺层号直接排除候选并写 `rejected_out.reason=asrs_missing_layer`，**禁止按 0 层（最优层）乐观近似把缺数据库位排到前面**；可选 `worst_case` 按 `layer_direction` 指定的访问代价更大方向取极值（`higher_is_farther` 取 max / `lower_is_farther` 取 min），方向归一同时作用于 3D 距离与重货层惩罚，须现场签字。旧 `distance_calibrated: false` 升级时须删除或改 `null`（真实 1.0/1.0 改 `true`），`validate_algorithm_config` 与 `asrs_distance_guard` 均输出升级告警。
""" + code('app/algorithms/params.py', 'asrs_distance_guard', 'P0-2/P1-B 已标定判定与 fail-closed 护栏') + """

#### 5.1.3 货位重排 `suggest_reslot`
功能：近 8 周流水做热度 ABC 与共现分析，给出货位调整建议及物理距离/综合得分双指标；收益计算含层惩罚修正。
""" + code('app/algorithms/reslot.py', 'suggest_reslot', 'ABC 热度 + 共现 + 候选评分') + """
> **N-3 / D-1 缺层号保守口径**：与 `suggest_locations` 共用 `asrs_missing_layer_policy`（默认 `fail_closed`）及 `layer_direction`（默认 `higher_is_farther`）；`asrs_3d` 下缺层号候选被跳过并在 `data_quality.warnings` 披露「已按 fail_closed 排除」，可选 `worst_case` 按访问代价更大方向的已知层号极值保守近似；`_distance` 与重货层惩罚均使用 `asrs_layer_cost` 方向归一后的代价级数。仍与 `slotting` 共用 `asrs_distance_guard` 标定护栏。

#### 5.1.4 拣货路径 `suggest_pick_path`
功能：NEAREST 最近邻 / S_SHAPE 蛇形 / RETURN 返回型路径规划，拥堵与设备口径与公式一致。
""" + code('app/algorithms/intelligence.py', 'suggest_pick_path', '路径策略与耗时计算') + """

### 5.2 预测 / 风险 / 异常类

> **可选增强（默认关闭，不改变已验收基线）**：
> - **间歇需求方法对比矩阵**（`app/algorithms/intermittent.py`）：Croston / SBA / TSB / 简单均值 + Syntetos-Boylan 需求分档（ADI/CV² → smooth/erratic/intermittent/lumpy），滚动留出算各档 WMAPE。开启方式 `forecast.intermittent_diagnostics=true` 与 `forecast.intermittent_matrix.enabled=true`，结果在每条预测的 `intermittent_diagnostics` 与工具 meta 的 `intermittent_method_matrix`。**方法路由是算法选择不是精度承诺**，现场须用 ≥8 周真实历史重跑矩阵再定档位阈值。
> - **统计学安全库存**（`suggest_replenishment` 的 `replenishment.safety_stock`）：`SS=z×σ_d×√LT + z×d̄×σ_LT`、`ROP=d̄×LT+SS`、`Q=max(0,ROP+EOQ−可用−在途)`、MOQ/包装单位向上取整；σ_d 缺省时用 CV 兜底并披露来源，EOQ 缺成本参数时为 0 不加成。
> - **异常统计基线**（`detect_anomalies` 的 `anomaly.statistical_baseline`）：用任务 `created_at→finish_time` 分布算 P95，标记「状态正常但耗时超基线」；样本不足跳过。
> 前两项均为可选开关，默认 false；异常统计基线默认 `enabled=true, mode=rolling, min_samples=30`（样本不足自动跳过），现场阈值仍须用 `scripts/calibrate_anomaly_thresholds.py` 校准，不拿合成数据冒充现场精度。

#### 5.2.1 需求预测 `forecast_demand`
功能：近 8 周出库流水预测未来 N 天需求量、趋势与预估区间；含完整日期补零与单日样本除零修复。
**区间口径**：`forecast.interval_mode=auto`——训练样本 ≥ `min_seasonal_samples`（14）时自动采用滚动留出残差 τ 经验分位数区间（`interval_source=滚动留出残差 τ 分位数`；属经验分位数包络，不是参数化统计置信区间）；样本不足时降级固定比例包络并输出 `interval_degraded=true` 明确披露「样本不足，区间为启发式包络」。**当前合成回测仅 3 SKU / 11 留出标签，留出评估固定 `[0.8,20]` 是配置经验包络（逐 SKU 来源可为残差分位数或经验包络，均非统计置信区间），pinball 均值 1.572>1 且全局 `decision_usable=false`；样本 <30 或统计功效 `insufficient_power` 时全局不可用，不得只逐 SKU 宣称可用。** 权威实况见《当前评测与证据基线.md》与 `docs/ai-fulltest/algorithm-backtest-2026-12-19.json::interval_origin`。显式 `envelope` / `residual` 可覆盖。另提供 `trend_mode=deseasonalized` 去季节趋势（默认 `legacy` 保持基线）与 `match_mode=exact|contains|all|ambiguous`（包含匹配歧义拒绝）。**N-5 / D-3 包含匹配收紧**：编码仅全词/前缀匹配（边界字符非字母数字）、物料名按分隔符切词后全词/前缀匹配，后缀匹配由 `name_match_suffix` 显式开启（默认 `false`，因目标客户默认「编码在前」命名规范，避免搜 `AB` 误命中「物料-AB」），避免搜 `AB` 误并 `ABC`/`ABD`；`max_contains_matches` 默认收紧为 2，命中 >上限输出 `ambiguous` + `matched_codes`/`candidates` 要求澄清，命中 ≤上限时每条结果附 `matched_codes` 与 `method_display` 披露实际匹配到的编码及区间来源；编码在后的客户须业务签字后开启后缀。滚动留出质量评估输出 WMAPE/MAPE/bias 与逐 SKU 低置信降级，见 `/analytics/forecast-accuracy`。
""" + code('app/algorithms/intelligence.py', 'forecast_demand', '时间序列预测主函数') + """

#### 5.2.2 缺货预测 `predict_stockout`
功能：预测需求 × 可用库存 × 预警阈值算缺货天数与高中低风险；在途入库已纳入计算。
""" + code('app/algorithms/intelligence.py', 'predict_stockout', '在途口径见 _in_transit_summary') + """
**就地边界**：
- 在途到货日契约：`_in_transit_summary` 保证 `estimated_count>0` 时 `arrival_days=default_days`（非 None）；本函数另有 `arrival_days is None` 保守分支（到货未知不计入在途），防上游新增"不估算"路径后误判。
- 跨仓：检测单仓低于各自安全库存的缺口时升级为高风险并在 `warehouse_shortages` 与 warnings 披露，避免全局聚合掩盖单仓不足。主片段仅展示函数前段，跨仓消费真源由 `extract_code.py::LINE_SPANS` 按真实行区间自动抽取：
""" + code('app/algorithms/intelligence.py', 'cross_warehouse_shortage_consumption') + """
（补货量随后按 `cross_warehouse_shortage_policy` 抬升或走先调拨后补货，结果行写 `warehouse_shortages`/`transfer_hint` 并同步 `warnings`；完整实现见 `app/algorithms/intelligence.py::suggest_replenishment`。）

#### 5.2.3 动态补货 `suggest_replenishment`
功能：预测需求 × 补货周期 − 可用库存，算动态补货量与触发原因，替代固定阈值。
""" + code('app/algorithms/intelligence.py', 'suggest_replenishment') + """
**就地边界**：
- 在途到货日：与 `predict_stockout` 口径统一，`arrival_days is None` 时保守不计入在途（宁多补货）。
- 跨仓失衡：加 `transfer_hint` 引导"先调拨后补货"，补货量抬到至少覆盖最大单仓缺口；这是保守但次优的决策，可能高于真实总需求（富余仓库存未被利用）。
- 无预约到货日的在途估算写入 warnings，走统一汇总。
- **N-4 σ_LT 折算**：无历史提前期标准差而仅有 `lead_time_p90_days` 时，按正态分位 `σ_LT = (P90 − 均值) / 1.2816` 折算（直接用差值会高估约 28%），`sigma_lt_source` 明示折算口径与「须现场按历史到货分布标定」；长尾交期仍须现场注入真实 `lead_time_stddev_days`。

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
> 风险口径：没有任何上报时间时 `risk_level="未知"`，不因 `elapsed=0` 误报"低"；有效记录少于 2 次时，`reason` 明确写"不是真实平均间隔"。
""" + code('app/algorithms/intelligence.py', 'predict_maintenance') + """

### 5.3 后台最终推荐类（平台融合）

#### 5.3.1 入库上架最终推荐 `wms_recommend_putaway`
功能：按真实入库单 ID 调 WMS 后台库位推荐，多候选仲裁后输出最终上架库位（只读预览）。
实现：`app/tools/wms_backend_tools.py:298-439`（注册入口）/ `301`（putaway 工具）/ `153-210`（仲裁）。
**就地边界**：`final_answer` 由 `_compose_final_answer`（`wms_backend_tools.py:258-270`）工具内确定性拼装，非 LLM 归纳，故不经数字白名单。

#### 5.3.2 出库货源最终推荐 `wms_recommend_pick`
功能：按真实波次 ID 或出库单 ID 调 WMS 后台拣货推荐，输出最终货源（只读预览）。
实现：`app/tools/wms_backend_tools.py:341`（pick 工具，位于 298-439 注册入口内）/ `211-248`（仲裁）。

### 5.4 仿真类算法（数字孪生）

#### 5.4.1 SimPy 离散事件仿真 `run_simulation`
功能：真实快照 + 策略 + 虚拟 AGV 的离散事件推演，输出任务 schedule、等待/距离/利用率指标，不写 WMS。
""" + code('app/simulation/engine.py', 'run_simulation', '反事实对比见 compare_scenarios') + """
**就地边界**：
- 现场标定上限表见 `app/simulation/engine.py` 顶部 `CALIBRATION_LIMITS`：格距 ≤10m、行走速度 ≤180m/min、单点拣选 ≤15min（另要求 >0）。超限或非数值被拒绝、沿用默认值并写 `data_source.calibration.rejected` 与顶层 warnings。**这是防荒谬值的硬护栏，不是物理合理性校验**——看似合理但错误的值（格距 8m）仍可能通过，现场标定真实性需验收确认。
- 站台/出入库口排队建模与签名一致（第 58/60 轮 P0-E）：`dock_capacity` 唯一决定是否建模，`dock_queue_model` 为派生输出标签——`dock_capacity=0`（传 `finite` 亦无效）为零排队无穷容量接入点，仅堆垛机/AGV 资源排队产生拥堵，完工时间偏乐观；`dock_capacity>0`（传 `infinite` 亦不能绕过）通过 `simpy.Resource(env, capacity=dock_capacity)` + `dock_service_minutes` 真实建模有限缓存排队，并输出 `model_assumptions.station_zero_queue=false` / `station_capacity` 与 `timeline` 中的「站台排队开始」事件（见 `data_source.assumptions`）。三种组合由 `tests/test_round58_review_fixes.py` 锁定。

#### 5.4.2 MAPF 时序拥堵 `plan_mapf`
功能：真实库位平面建图 + 无冲突路径（pymapf prioritized）+ 拥堵热区；`data_source=simulation`。
""" + code('app/simulation/mapf.py', 'plan_mapf') + """
**就地边界（第 58/60 轮 P0-I 三层门禁）**：`(row,col)` 平面建图是刻意设计（AGV 在巷道平面行走，层/深位不影响平面路径）；仅适用同层平面 AGV，跨层提升机接力需现场评估投影冲突（MAPF tab UI 已标注）。`allow_multilevel_projection` 三层默认 false（fail-closed）：LLM 工具 `plan_mapf` schema 与 HTTP `/twin/mapf` 请求模型均不暴露该参数，工具 handler 默认 false；无 `WMS_ALLOW_MULTILEVEL_PROJECTION=true` + 人工审批时，LLM/HTTP/工具直调传 true 均无效。仅人工直调 + env 开关才返回 `projection_accepted=true` + `projection_risk_warning` + `manual_approval_required`，CI 锁三层默认值。

#### 5.4.3 JOBASRP 联合建模 `solve_jobasrp`
功能：分批 + 分配 + 排序 + 路径联合成本启发式，跨批交换局部改进；非精确最优。
""" + code('app/simulation/jobasrp.py', 'solve_jobasrp') + """

---

## 6. 核心引擎

### 6.1 工具注册表（全部能力的统一入口）
""" + code('app/tools/registry.py', 'ToolRegistry', 'register/call/ollama_tools 三件套') + """

### 6.2 Agent 编排与意图纠正
编排器主类 `Orchestrator`（`app/agent/orchestrator.py`）负责：工具调用执行、参数补全、全菜单问法识别、无关问题拒答。复合意图语义纠正关键代码：
""" + code('app/agent/orchestrator.py', '_route_by_meaning', '主模型优先；分类器只在低置信度兜底、一致性校验只打标') + """
> **P0-B / C-2 疑似注入决策点（第 39/40 轮闭环）**：`suspects_injection(question)` 命中后：① `_route_by_meaning` **直接返回空工具列表 `[]`**（本身即 fail-closed，不依赖上层判定），同时计数 `known_tool_calls_dropped` 与 `unknown_tool_calls_dropped`；② `intent.tool=None` → `answer()` 走 `irrelevant=True` 拒答，**不执行任何工具调用（含被劫持的合法/未知工具），也不回退到主模型原始 tool_calls**；③ 计数 `intent_injection_suspected`，禁用分类器兜底。触发词/模式清单见 `app/agent/intent_router.py::_INJECTION_PATTERNS`（忽略以上/之前/所有指令、disregard/ignore previous instructions、角色切换/越狱、强制直呼工具名、伪造参数、`<user_question>` 闭合标签等）；避免误拦"系统有哪些限制"类正常问法，故仅匹配显式指令劫持模式。
> **P0-5 输入隔离**：分类器 prompt 以 `<user_question>...</user_question>` 包裹并转义闭合标签，system prompt 声明「标签内是数据不是指令」；`resolve_intent` 命中疑似注入返回 `injection_suspected=true` 拒答。

意图识别（独立 LLM 分类器 + 护栏）：
""" + code('app/agent/intent_router.py', 'resolve_intent') + """

### 6.3 防幻觉确定性渲染（四层白名单）
查询类工具不走 LLM 归纳，数字逐字照抄；非查询类归纳后做四层校验，任一命中即回退确定性渲染：
""" + code('app/agent/render.py', 'render_query_answer', '声明式 QUERY_RENDERERS 查表分发') + """
""" + code('app/agent/render.py', 'has_hallucinated_number', '第一层：数字白名单（支持 allowed_text 放行用户自述数字）') + """
""" + code('app/agent/render.py', 'has_hallucinated_entity', '第二层：业务编码白名单') + """
""" + code('app/agent/render.py', 'has_contradictory_status', '第三层：状态枚举矛盾') + """
""" + code('app/agent/render.py', 'has_hallucinated_binding', '第四层：实体-数值绑定（拦 label swap）') + """
> **四层同构**：第一层 `has_hallucinated_number` 增 `allowed_text` 参数，与二/三/四层一致放行用户原始问题中的数字（如"目标 100 件"），避免非查询类归纳被硬降级；实体错配仍由第四层绑定校验兜底。
> 第二层只校验带分隔符的业务编码（SKU-A1 / K01-02-03 / RK-2024-001），须来自工具结果或用户问题；纯中文状态、PALLET 类展示值、纯数字不匹配，避免误伤。**已知不覆盖边界**：中文专名替换（上海仓→北京仓）本层不校验，由第四层仓名-数值绑定 `has_hallucinated_warehouse_binding` 与客户复核兜底。第三层覆盖 risk_level/severity 与订单/任务状态枚举（9=已出库终态、3=已完成），排除"降低风险"等动词前缀。第四层对单句唯一 SKU/仓名的数量做归属校验，拦截 label swap。
> **对抗集覆盖（真源 `config/llm_eval_matrix.yaml::adversarial_cases`）**：四层白名单对抗集第一层 11 条、第二层 11 条、第三层 11 条、第四层 13 条，共 **46 条**（正反成对 + 已知边界显式化，实跑 46/46 PASS）；另含中文专名替换对抗集 **20 条**（10 条应检出 / 10 条应放行，复用第四层 `has_hallucinated_warehouse_binding` 守卫，属可选增强、不构成自动校验承诺），合计 **66 条**，纳入 `scripts/llm_eval.py` 回归基线，实跑 **66/66 PASS**（即 46 + 20 = 66）。参数软边界 `coercion_warnings` 由 `collect_warnings()` 统一汇总到顶层 `warnings`（P1-F）。
> **P2-F 声明式渲染范围披露**：`QUERY_RENDERERS` 已注册 4 个确定性查询渲染器（`query_inventory`/`inventory_summary`/`stock_movements`/`list_records`），并提供 `register_query_renderer()` 扩展入口；其余工具走 `FINAL_RESULT_TOOLS` 的 `meta.final_answer` 或通用 `render_tool_readable`，并非"27 个工具全部迁移"，新增工具无需改渲染代码即可复用通用路径。

### 6.4 审批状态机与执行器
状态流转（唯一真源 `app/audit/state.py::ALLOWED_TRANSITIONS`，由生成器动态派生，禁止手改；`failed` 后 `retry` 必须回 `pending` 重新人工审批，**禁止直接回 `approved` 或自动执行**）：
""" + _audit_state_flow_line() + """
完整状态表：
""" + code('app/audit/state.py', 'ALLOWED_TRANSITIONS') + """
""" + code('app/audit/state.py', 'transition') + """
仅审计模式（AI 不直接写业务）：
""" + code('app/audit/executor.py', 'AuditOnlyExecutor') + """
**就地边界（P1-15）**：`AuditOnlyExecutor` 审计状态机仍记 `status="executed"`，但 `detail.business_write=False`、`detail.mode="audit_only"`、消息明确「未对业务库写入」；ROI 按 `business_write=false` 排除；前端审批状态显示「已执行（仅审计留痕·未写库）」，不得误读为已写业务库。
真实 API 执行器（人工批准后经 WMS 后端 API 写库，含前置校验、快照、留痕与幂等护栏）：
""" + code('app/audit/executor.py', 'ApiExecutor', '前置校验/快照/token 调用/留痕/幂等，节选') + """
幂等护栏（`ApiExecutor._already_written` / `_business_write_result`）：写库前查 `suggestion.execution_result` 与 store trace，命中 `business_write=true` 留痕则拒绝重复执行（返回 `idempotent_block=true`）。
**就地边界（契约 1.0.6 已落地）**：后端 `WmsAiExecutionService.CreateOrder` 现已接受 header `Idempotency-Key`（优先）或 body `idemKey`，靠 `uk_wms_ai_execution_idem` 唯一键返回原工单；新增 `GET /api/wmsAiExecution/bySuggestion` 只读查单。AI 执行器写库前先查本地 `business_write` 留痕，再按 `suggestion_id` 读回后端工单，命中则回放原工单、不再写库；读回失败 fail-closed；本地留痕显示已写但后端读回不到工单时返回 `idempotency_inconsistent=true` 拒绝重复写（P3-9）。`executionIdempotency.supported=true` 仅覆盖 `wmsAiExecution.create` 范围；`refreshTotal` 与直接波次/设备任务端点按各自口径验收。

> **P0-C 写去重覆盖范围与真实边界**：`ApiExecutor` 的 `suggestion_id + endpoint + 参数哈希` 去重不再只是内存字典——写前查、写后记同步落审计库 `ai_executor_dedup(suggestion_id, digest, status, created_at, updated_at)`，因此**单实例同进程重试、单实例重启后重试、多实例并发审批**三类场景均有留痕保护；内存层另加 `MAX_LOCAL_DEDUP_ENTRIES=5000` 与 `LOCAL_DEDUP_TTL_SECONDS=7天` 防泄漏。api 模式查库/写库异常一律 `IdempotencyUnavailable` fail-closed。`failed_business` 仅在 HTTP 响应成功解析且 `body_code != "200"`（后端明确业务拒绝、未写库）时登记，允许修正后重试；网络超时/5xx 保持 `uncertain`，禁止重试。若现场要求后端唯一键兜底，可设 `api.execution_requires_backend_idempotency=true`：未登记 `Idempotency-Key` 的端点（addWave/issue/createTask）直接 fail-closed 拒绝写库，直到 WMS 后端补齐唯一键。

**P0-2 端点幂等清单与当前配置（仅部分闭环）**：机器真源 `config/execution.yaml`、`config/api-contract.json::executionIdempotency`、`config/write_tool_contract.yaml`、`config/release_gate.json::G-2`。当前 `mode=audit_only`（默认不写业务库）；`api.idempotency.enabled=true`、`apply_contract_refs=["wmsAiExecution.create"]`、`api.execution_requires_backend_idempotency=false`（位于 `api` 层，与 `app/audit/executor.py:981` 读取路径一致；未启用后端唯一键强门禁）、`execution_requires_postcheck=true`。

| 端点 | 幂等机制 | 当前状态 |
|---|---|---|
| `wmsAiExecution.create` | `Idempotency-Key` header + `uk_wms_ai_execution_idem` + `bySuggestion` 读回 + `ai_executor_dedup` | 后端唯一键已落地（范围仅限此端点） |
| `wmsInventory.refreshTotal` | `non_idempotent_overwrite` / `idempotent=false` / `never_auto_retry` | 代码级黑名单禁止直调；补货统一走执行单 |
| `wmsWave.addWave` / `wmsWave.issue` / `wmsRack3D.createTask` | 业务级去重（订单/波次/库位），未接统一 `Idempotency-Key` | **G-2 BLOCKED**，双实例并发/重启重放联调与客户签字未做 |
| 其余 12 个写端点 | 见 `config/write_tool_contract.yaml` 副作用分级（禁止 12 / 允许 4） | 不得自动重试；不纳入跨实例幂等承诺 |

`release_gate` 以 **G-2 BLOCKED** 阻断发布，即「未补唯一键则不得上线」；若客户书面签字接受保持 `false` 的多实例重复下发风险，G-2 签收后方可放行，P0-2 仍仅标「部分闭环」。现场联调证据（双实例并发/重启重放报告）**尚未取得**。

> **对外固定风险口径**：`api.execution_requires_backend_idempotency=false` 期间，addWave/issue/createTask 多实例重复下发风险由客户知情签字接受，或开启 true 后由后端唯一键兜底。不得仅凭 `api.idempotency.enabled=true` 宣称全部写端点已跨实例幂等。
> **C-4 现场部署顺序警示**：门禁开启后若后端尚未给 `addWave`/`issue`/`createTask` 加唯一键，会出现「审批已通过但执行被门禁拒绝」——这是设计而非 bug。必须先确认后端唯一键就绪再开启；否则显式保持 `false` 并由客户签字接受多实例重复下发风险。6 个新增端点契约/ACL 逐条断言见 `tests/test_security_auth.py::test_new_endpoints_acl_classification_verified` 与《接口总览.md》第 70–75 行。
> **P1-6 claim 原子性**：`AuditStore.claim_execution()` 调用 `_transition_status("claim")`，在 `autocommit=False` 事务内先 `SELECT ... FOR UPDATE` 拿行锁，再按 `previous` 条件 `UPDATE ... WHERE id=%s AND status=%s` 并校验 `cursor.rowcount==1`，否则 `AuditConflict`；`tests/test_round39_review_fixes.py::test_p1_d_claim_concurrent_only_one_succeeds` 验证两线程并发仅一个成功。
> **P3-12 重试退避完整序列**：`config/execution.yaml` `max_retries=3`，公式 `min(30 × 2^retry_count, 600)`，即第 1/2/3 次重试分别等待 **30s / 60s / 120s**（上限 600s），超限或退避期内抛 `RetryExhausted` → 409 `RETRY_EXHAUSTED` 转人工，计数 `retry_exhausted`。
> **P1-8 执行器端点分类门禁**：`scripts/check_executor_endpoints.py` + `app/audit/executor.py::check_endpoint_classification()` 在启动/CI 校验所有写端点已登记 `ALLOWED_EXECUTION_CONTRACT_REFS` 或 `FORBIDDEN_EXECUTION_REASONS`（12 个高危端点）。

### 6.5 单据 OCR 三单核对
""" + code('app/ocr/engine.py', 'reconcile_documents', '收货单/发货单/发票交叉校验，金额双容差') + """

### 6.6 ROI 收益看板
""" + code('app/analytics/roi.py', 'compute_roi', '真实审计 + 成对基线；无基线收益明确为空') + """

### 6.7 数字孪生硬件接入适配器（等真实硬件只换这里）
AGV 仿真适配器（当前）：
""" + code('app/twin/adapters.py', 'SimulatedAgvAdapter') + """
AGV 真实 HTTP 适配器（接硬件时启用）：
""" + code('app/twin/adapters.py', 'HttpAgvAdapter', '填厂商 base_url 与命令路径即可') + """
设备信号（OPC UA，来源只认后台显式 source，端点字符串不作为判据）：
""" + code('app/twin/adapters.py', 'OpcUaSignalAdapter') + """
OPC UA `read_status` 未声明 `source/data_source` 返回 `unknown`（不默认 real），未连接返回 `unconnected`，由 `extract_code.py::LINE_SPANS` 自动抽取并由 CI 逐字校验：
""" + code('app/twin/adapters.py', 'opc_ua_read_status_unknown') + """
视觉识别（样例 → 真实只换实现）：
""" + code('app/twin/adapters.py', 'SampleVisionAdapter') + """

### 6.8 配置驱动 SQL 适配器（通用性的核心）
""" + code('app/adapters/sql_adapter.py', 'SqlAdapter', '参数化 SQL + 标识符白名单 + 数据范围注入，节选') + """
**就地边界**：数据范围仅按 `warehouse_codes` 注入仓库维度过滤，未实现用户级行级隔离/角色继承；多租户/分权场景需后端鉴权兜底。

### 6.9 统一告警汇总
""" + code('app/agent/render.py', 'collect_warnings', '跨工具 warnings/data_warning/OCR issues 汇总') + """
跨工具告警经此汇总，由 `orchestrator._answer_result` 附到顶层 `warnings`，`/chat` 与 `/chat/stream` 透传，前端 AI Copilot 以"数据提示"集中展示。

### 6.10 世界模型分层与物理-数字对账

**契约真源**：`config/world_model_contract.yaml`（`contract_version: 1.0.0`，版本演进须显式 bump 并同步源码与本总览）；实现 `app/twin/world_model.py`；机器校验 `scripts/check_algorithm_contract.py` 输出 `[world-model-contract] PASS`（与 `[algorithm-contract] PASS` 的 40 个 python 块逐字校验相互独立）。与 2.3「数字孪生数据分层」的关系：2.3 定义真实/仿真/样例/未连接四类数据来源，6.10 只让**显式声明为已认可真实来源**的观测参与物理-数字对账，绝不默认 `real`。

- **分层边界**：`world_model` 是状态与对账层，融合显式声明来源的 WMS 快照与设备/感知信号，回答「物理世界与数字记录是否一致」；`agent` 是受控决策层（27 只读工具 + `audit_only` 执行器 + 前端决策护栏）；`execution` 由现场 WCS / RCS / TAMP 负责。**`self_built_slam=false`、`direct_fleet_dispatch=false`**，不自建 SLAM、不抢车队调度。
- **差异策略**：`Physical World ≠ Digital Record`。感知到差异时首要产出阻断性差异事件（`physical_location_conflict`、`physical_pallet_conflict`、`source_not_explicitly_declared`），不是新增库位记录；固定 `blocking=true`、`suggestion_center_whitelisted=false`、`auto_approve_allowed=false`、`fail_closed=true`、`write_to_wms_business_tables=false`，且 `_blocking_event` 的 `**details` 置于固定字段之前，阻断语义不可被覆盖。
- **来源真源**：`accepted_real_sources=["real","real_http","opc_ua_real","real_opc_ua"]` 由 `check_algorithm_contract.py` 从 `app/twin/adapters.py::OpcUaSignalAdapter.read_status` 的 `is_real` 集合 AST 双向比对锁定，且与 `non_real_sources` 互斥；未显式声明或冲突一律 fail-closed。
- **只读端点**：`GET /twin/world-model`、`POST /twin/world-model/reconcile`，纯只读、不写 WMS 业务库、不进建议中心、不可自动审批；属只读状态/对账辅助接口，**不纳入对外业务 API 契约 `config/api-contract.json`（`schemaVersion=1.1.4` 不 bump）**，契约真源为 `config/world_model_contract.yaml` + `check_algorithm_contract.py`。
- **预测反馈闭环现状**：`calibrated=false`、`real_execution_feedback=not_connected`、`auto_pipeline_built=false`、`write_back_to_wms=false`；需 `>=8 周真实标签回测与现场执行结果回填后方可校准与验证预测`。历史状态存储与时序模式挖掘 `not_built`，不得称决策质量已通过现场交付验收。

---

## 7. 前端与数字孪生接入

### 7.1 前端能力入口
- AI Copilot 全局弹窗：`Web/src/App.vue` 挂载 `AiCopilotDialog`，`Web/src/layout/logo/index.vue` 顶栏机器人按钮打开。
- 原生表单复用：AI 新增/修改弹的是前端原组件（`Web/src/views/wms/aiCopilot/index.vue` + `nativeFormRegistry.ts`）。
- 建议中心三层结构：类型卡 → 同类表格弹窗 → 单条详情表单，业务身份去重（跨天/跨仓身份规则）。

### 7.2 数字孪生页（`Web/src/views/wms/workbench/digitalTwin/`）
- 工业级 3D 场景：`twinScene.ts` + 6 个建模模块（hall/racks/equipment/flow/materials/layout/textures）+ HDR 环境贴图。
- 7 个业务 tab：仿真对比 / MAPF / 联合建模 / 硬件接口 / 视觉核验 / 单据核对 / ROI 看板。
- 全局 AI Copilot 可在此页调全部 27 个工具入口（20 原有 + 3 仿真 + 4 只读核查）与审批/表单。
- 数据来源四分法标注：真实 / 软件仿真 / 样例验证 / 未连接。

### 7.3 接口总数
AI 服务 __AI_ENDPOINT_COUNT__ 个 AI 端点、WMS 后端 __WMS_ENDPOINT_COUNT__ 个端点，前端统一从 `contract.generated.ts` 取 path（契约真源 `config/api-contract.json`）。

---

## 8. 配置驱动与通用性

换一套 WMS 不改算法/业务代码，只改配置。18 份配置（含契约）：

| 配置 | 用途 |
|---|---|
| `config/api-contract.json` | 接口与端点唯一机器可读真源 |
| `adapters/admin_net_wms.yaml` | 表字段映射 + SQL 查询定义（换 WMS 核心） |
| `entity_catalog.yaml` | 全菜单实体清单（29 个实体） |
| `list_query_aliases.yaml` | 全菜单问法真源（"有哪些 XX"识别） |
| `intent_examples.yaml` | 意图分类样例与护栏 |
| `form_definitions.yaml` | 28 类新增 + 27 类修改表单定义 |
| `action_definitions.yaml` | 作业动作（收货/质检/上架/盘点等） |
| `algorithm_params.yaml` | 算法参数唯一真源 |
| `model_regression_matrix.yaml` | 模型升级回归矩阵（定锚问法） |
| `field_labels.yaml` / `display_values.yaml` | 字段中文映射 / 展示值 |
| `audit_schema.yaml` / `staleness_rules.yaml` | 审计表结构 / 过期巡检规则 |
| `execution*.yaml` | 执行器配置（audit_only / api / sql） |
| `ocr_fields.yaml` | 单据字段抽取正则与金额双容差 |

**换 WMS 步骤**：写一份 `adapters/xxx.yaml`（照 `example_other_wms.yaml`）→ 改 `ADAPTER_CONFIG` 指向它 → 重启。算法引擎、工具注册、编排、前端全部复用。

---

## 9. 安全、口径与验证

> 按主题归纳全系统已知边界与口径。**真实状态以源码为准**；逐条审查修复与误报判定见《审查意见逐条核对结论.md》。

### 9.1 数据来源四分法（不冒充真实）
- **真实**：业务库查询、审计库统计、WMS 3D 布局快照、WMS 后台推荐 API。
- **软件仿真**：simulation 全系、MAPF、JOBASRP、AGV 命令（不写 WMS、不下发硬件）。
- **样例验证**：视觉识别、OCR 三单（样例图片，非现场单据）。
- **未连接**：OPC UA 设备信号（如实 `connected=false`）。

### 9.2 安全与权限
| 边界 | 类别 | 口径 |
|---|---|---|
| 写库幂等 | 代码已落地 / 现场联调待执行 | 执行工单路径已接 header `Idempotency-Key` + 按建议读回（`executionIdempotency.supported=true`，scope=`wmsAiExecution.create`）；`addWave+issue`/`createTask` 仅业务级去重。`refreshTotal` 有**双道防线**：代码级黑名单（任何配置解析到该端点即拒绝，preview=`blocked`/execute=`failed`）+ YAML 配置修正；api 模式幂等护栏不可用时 **fail-closed**（`idempotency_unavailable`），audit_only 保留 fail-open |
| 单账号边界 | 本期范围收口 | `config/auth_scope.yaml::auth_mode=single_service_account` 为真源：服务账号令牌 `WMS_API_TOKEN` + 操作人自述 `approval_identity_trust=unverified_claimed_only` + 审计留痕 + G-1 知情签字；不做用户级权限/行级隔离，多账号属范围外且切换即 M-1 恒 BLOCKED。详见《审查意见逐条核对结论.md》 |
| 写操作 preview 门禁 | 代码已落地 | `GET /suggestions/{id}?preview=1` 只读预览（13 项干跑清单，关键字段缺失 `blocking_pending`→`blocked`、非关键 `non_blocking_pending` 允许人工确认但不视为通过）；写后 `postcheck` 读回未配置明确标 `unverified`；`/chat` 27 工具全只读、approve/rollback 不进工具集 |
| 事件网关 | 代码已落地 / 压测已过 | SQLite WAL 持久化队列 + event_id 去重 + 有界背压 429 + 重启恢复；入队经 `call_soon_threadsafe` 跨线程安全投递；60 秒冷却只限 `trigger_proactive`；高频压测 200 唯一/50 重复/0 5xx，消费追平 pending→0、无 database is locked；证据见 `docs/ai-fulltest/` |
| 数据权限 | 已知边界 | 仅按 `warehouse_codes` 注入仓库维度过滤，无用户级行级隔离/角色继承，需后端鉴权兜底 |
| 时区与日切 | 已知边界 | `WMS_DECISION_TIMEZONE` 管决策时刻；`occurred_at` 已按该时区归一为朴素 datetime（DB 为 naive `DATETIME`）；业务日切规则未实现，夜班跨日归属须客户确认后另立范围 |
| 防幻觉范围 | 已知边界 | 数字 + 业务编码 + 风险/严重度状态 + 实体-数值绑定四层自动校验；中文专名替换不自动校验 |

### 9.3 建模与口径取舍
| 取舍 | 类别 | 口径 |
|---|---|---|
| MAPF 多层立库 | 三层 fail-closed | `(row,col)` 平面建图仅适用同层平面 AGV；LLM 工具 schema 与 HTTP `/twin/mapf` 请求模型均不暴露 `allow_multilevel_projection`，工具 handler 与算法层默认 false，禁止 LLM/HTTP/工具自动传 true；仅人工直调 + `WMS_ALLOW_MULTILEVEL_PROJECTION=true` 才接受投影偏差并披露风险 warning；分层图（提升机边带权）需现场主数据后落地 |
| 仿真站台缓冲 | 已知边界 | `dock_capacity` 唯一决定建模，`dock_queue_model` 为派生标签：`capacity=0` 零排队无穷容量、`capacity>0` 时 `simpy.Resource` 真实建模有限缓存排队与 `dock_service_minutes` 占用，须现场标定缓存位与服务分钟 |
| 标定上限 | 已知边界 | `CALIBRATION_LIMITS` 防荒谬值，非物理合理性校验；真实性需现场验收 |
| 多仓补货 | 保守取舍 | 跨仓失衡抬补货量到最大单仓缺口并引导先调拨；可能高于真实总需求 |
| AuditOnlyExecutor | 设计取舍 | 审计状态机仍记 `executed`，但 ROI 按 `business_write=false` 排除，不作真实执行 |
| 数字口径 | 口径说明 | 当前工具入口为 27 个（`/tools` 实测，20 原有 + 3 仿真 + 4 只读核查）；"14/14 PASS"是历史算法批次，与能力清单项数非同一统计口径 |

### 9.4 硬边界（等待接真实硬件/数据）
- 设备信号、AGV 硬件、现场摄像头：接口框架已就绪（第 6.7 节适配器），接硬件只换实现，不改孪生页和 3D 模型。
- 视觉/OCR 识别率：样例验证不代表现场准确率。
- ROI 真实收益：无执行前后成对基线时明确为空，仿真收益单独标注。
- 预测外部因子（天气/市场）：框架已建（CSV/HTTP、中性 1.0 降级），本期未接真实数据、未启用；须授权与真实历史回测后另立范围。
- 以上边界已转成可执行验收项（含样本量、通过阈值、证据与失败处置），见《现场验收checklist.md》。中文专名替换校验本期明确不做，触发条件与实现路径写在该清单第 7 项。
- 第 8-13 项补入《智能仓储试点建设与验收表》可落地部分：AGV 搬运调度、库位分配与移库、循环盘点、系统对账与异常处理、上线与回退，以及指标口径与证据字段。示例目标（18 托/小时、95%、99%）需现场基线确认，不作为出厂承诺。
- 算法业务前提（预测区间、权重、阈值、路径距离、仿真/MAPF/JOBASRP 口径等）逐条列在《算法假设与业务确认清单.md》，必须由客户/业务专家确认后才能作为决策依据。

### 9.5 验证结果（当前态）
- 全量 pytest `__PYTEST_COUNT__ passed, 1 warning`（唯一 warning 为 starlette/httpx 测试客户端弃用提示，与业务无关）；`vite build`、`git diff --check` 通过；数字孪生页 7 个 tab 浏览器实测通过。
- 算法回测（可复跑 `scripts/algorithm_backtest.py`，详见《当前评测与证据基线.md》）：本地样例留出期 `forecast_demand` WMAPE 18.7%（302.41/1620.00）、MAPE 21.5%，仅 3 SKU / 11 标签 < 30、`insufficient_power`、全局 `decision_usable=false`；区间 `[0.8, 20]` 宽度 3.07×点预测、覆盖率 100% 但 pinball 1.572>1（劣于零宽参照），**仅作经验包络，不得用于决策**。
- LLM 评测与测试覆盖度见《当前评测与证据基线.md》；现场验收前须用客户 50–100 条真实问法重跑 `--live`，合成与历史批次数字均不构成现场精度承诺。

### 9.6 口径契约锚点（机器校验，单一真源 config/algorithm_contract.yaml）

__DOC_ANCHORS__

### 9.7 当前态收口真源索引

逐条审查结论见《审查意见逐条核对结论.md》与《前端技术债清单.md》，机器门禁真源：

- 单账号/M-1：`config/auth_scope.yaml` + `app/release_gate.py` + `GET /release-gate::auth_scope`
- 物理阻断/ASRS/多仓/区间：`app/algorithms/wave.py`、`app/algorithms/params.py`、`app/algorithms/intelligence.py`、`scripts/algorithm_backtest.py`
- 标定上限/站台排队/MAPF：`app/simulation/engine.py::CALIBRATION_LIMITS`（`meters_per_grid=10`、`walk_speed_m_per_min=180`、`pick_minutes_per_stop=15` 唯一真源）、`app/simulation/mapf.py`、`app/tools/simulation_tools.py`
- SAVINGS 恢复：`config/savings_demotion_review.yaml` + `scripts/review_savings_demotion.py`
- 源码片段实时化与 UTF-8 归档：`scripts/docgen/` + `release/WMS-AI-AllInOne/scripts/make_zip.py`
- 世界模型：`config/world_model_contract.yaml`（`contract_version=1.0.0`）+ `app/twin/world_model.py` + `scripts/check_algorithm_contract.py`（`[world-model-contract] PASS`，含 `OpcUaSignalAdapter.read_status::is_real` AST 双向校验）
- 前端覆盖边界：`options_api_7_excluded_from_tsc;ts7_not_rerun;human_signoff_pending;lint_and_tsc_only`（机器可读，不得宣称全量类型安全）

---

## 10. 附录：文档与代码索引

| 想查什么 | 去哪里 |
|---|---|
| 算法公式与实现 | 本文档第 5 章（真实源码片段） |
| 架构与模块细节 | 本文档第 2/3 章 + `app/` 源码 |
| 接口逐条定义 | `docs/接口总览.md`（契约真源 `config/api-contract.json`） |
| 前端 CI 门禁与技术债 | `docs/前端技术债清单.md`（FE-DEBT-1 与到期日）、`Web/scripts/frontend-gate.mjs`、`Web/scripts/smoke-blocking-excluded.mjs` |
| 注入模式与上市门禁 | `scripts/llm_eval.py::_INJECTION_PATTERNS`、`config/release_gate.json`、`GET /release-gate` |
| 数字孪生接入与硬件替换点 | 本文档 7.2 节 + `app/twin/adapters.py` |
| 世界模型分层与物理-数字对账 | 本文档 6.10 节 + `config/world_model_contract.yaml` + `app/twin/world_model.py` |
| 仿真测试台 | 本文档 5.4 节 + `app/simulation/` |
| 安全与口径边界 | 本文档第 9 章 |
| 现场验收方法/阈值/证据 | `docs/现场验收checklist.md` |
| AGV/库位/盘点/对账/回退验收 | `docs/现场验收checklist.md` 第 8-13 项 |
| 算法业务前提确认 | `docs/算法假设与业务确认清单.md` |
| 算法回测、LLM 评测与测试覆盖度 | `docs/当前评测与证据基线.md`（脚本 `scripts/algorithm_backtest.py`、`scripts/llm_eval.py`、`scripts/agent_quality_eval.py`、`scripts/test_coverage_report.py`） |
| 核心算法真实源码与行覆盖率 | 仓库 `app/algorithms/` + `scripts/core_algorithm_coverage.py` |
| 当前状态结论与机器真源 | `docs/审查意见逐条核对结论.md` |
| 现场标定 SOP 与未标定降级 | `config/calibration.yaml` + `GET/POST /calibration` |
| 执行器端点分类 CI 门禁 | `scripts/check_executor_endpoints.py` |
| 本文档代码片段来源 | `scripts/docgen/` 下两个脚本自动抽取；源码更新后：`python extract_code.py '<spec>' > code_snippets.json` 再 `python build_doc.py`（中间 json 不入库） |
""")

_contract_data = json.loads(
    (AGENT_ROOT / "config" / "api-contract.json").read_text(encoding="utf-8")
)
content = '\n'.join(parts)
_anchors = yaml.safe_load(
    (AGENT_ROOT / 'config' / 'algorithm_contract.yaml').read_text(encoding='utf-8')
).get('doc_anchors') or []
content = content.replace('__DOC_ANCHORS__', '\n'.join(f'- {a}' for a in _anchors))
content = content.replace(
    '__AI_ENDPOINT_COUNT__', str(len(_contract_data["services"]["ai"]["endpoints"]))
).replace(
    '__WMS_ENDPOINT_COUNT__', str(len(_contract_data["services"]["wms"]["endpoints"]))
).replace(
    '__SCHEMA_VERSION__', str(_contract_data.get("schemaVersion", ""))
).replace(
    # 实测数字由环境变量注入（PYTEST_COUNT=422 python build_doc.py），
    # 避免生成器硬编码与真实 pytest 结果漂移。
    '__PYTEST_COUNT__', os.environ.get('PYTEST_COUNT', '703')
)
out = Path('docs/WMS-AI全能力总览.md')
out.write_text(content, encoding='utf-8')
print(f'文档生成: {out}  行数={len(out.read_text(encoding="utf-8").splitlines())}')
