# WMS AI 全能力总览：功能、算法、关键代码与技术栈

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
| pytest | 全量测试（339 passed） |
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
**源码**：`wms-ai-agent/app/algorithms/wave.py:447-544`　·　六种分批策略的调度入口，含容量硬约束与锚点

```python
def suggest_waves(
    orders: list[OutboundOrder],
    location_coords: LocationCoords | None = None,
    max_orders_per_wave: int = 5,
    strategy: str = "AUTO",
    capacity: dict[str, Any] | None = None,
    local_search_iterations: int = 0,
    skipped_out: list[dict[str, Any]] | None = None,
) -> list[WaveSuggestion]:
    ""
    coords = location_coords or {}
    cap = _normalize_capacity(capacity)
    if max_orders_per_wave:
        cap["max_orders"] = max(1, min(int(max_orders_per_wave), 50))
    grouped: dict[str, list[OutboundOrder]] = {}
    for order in orders:
        grouped.setdefault(order.warehouse_code or "UNKNOWN", []).append(order)

    suggestions: list[WaveSuggestion] = []
    valid_strategies = {"AUTO", "SKU", "CATEGORY", "PRIORITY", "SAVINGS", "SEED"}
    raw_strategy = str(strategy or "AUTO").upper()
    normalized_strategy = raw_strategy if raw_strategy in valid_strategies else "AUTO"

    for warehouse_code in sorted(grouped):
        warehouse_orders = grouped[warehouse_code]
        has_volume, has_weight, data_warnings = _hard_metrics(warehouse_orders)
        capacity_status = (
            "available" if has_volume and has_weight
            else ("partial_data" if has_volume or has_weight else "no_data")
        )

        eligible_orders: list[OutboundOrder] = []
        for order in warehouse_orders:
            over_reason = _self_over_capacity_reason(order, cap, has_volume, has_weight)
            if over_reason:
                if skipped_out is not None:
                    skipped_out.append(
                        {
                            "order_no": order.order_no,
                            "reason": f"订单自身超出单波容量：{over_reason}，需人工拆单",
                        }
                    )
                continue
            eligible_orders.append(order)
        if len(eligible_orders) < len(warehouse_orders):
> （下略，完整实现见源码文件）
```

> 分批核心：`_greedy_batches`（177）/ `_savings_batches`（243）/ `_seed_batches`（309），容量校验 `_capacity_ok`（115）。

#### 5.1.2 库位分配 `suggest_locations`
功能：为物料推荐候选库位，AUTO 评分 / COI / FEFO 策略，承重容积硬否决 + 同类聚集 + 距离软风险。
**源码**：`wms-ai-agent/app/algorithms/slotting.py:28-190`　·　硬否决与软风险打分主函数

```python
def suggest_locations(
    sku: Sku,
    locations: list[Location],
    occupancy: list[LocationOccupancy],
    quantity: int = 1,
    strategy: str = "AUTO",
    top_n: int = 5,
    anchor: Anchor = (0.0, 0.0),
    has_batch: bool = False,
    sku_categories: dict[int, int | None] | None = None,
    
    affinity_locations: dict[int, set[str]] | None = None,
    
    order_frequency: dict[int, Decimal] | None = None,
    params: dict[str, Any] | None = None,
    rejected_out: list[dict[str, Any]] | None = None,
) -> list[SlotSuggestion]:
    ""
    cfg = params or {}
    categories = sku_categories or {}
    affinity = affinity_locations or {}
    frequency = order_frequency or {}
    quantity = max(1, int(quantity or 1))
    volume = _sku_volume(sku, quantity)
    weight = sku.weight * quantity if sku.weight is not None else None
    fefo_enabled = bool(has_batch and sku.shelf_life_days and sku.shelf_life_days > 0)
    hard_reject = bool(cfg.get("hard_reject_overload", True))
    available_statuses = {
        str(value).upper()
        for value in cfg.get("available_location_statuses", ["AVAILABLE", "ENABLED", "1"])
    }
    affinity_bonus = float(cfg.get("affinity_bonus", 8.0))
    coi_weight = float(cfg.get("coi_weight", 0.001))
    normalized_strategy = str(strategy or "AUTO").upper()
    is_coi = normalized_strategy == "COI"

    occupied_by_location: dict[int, set[int]] = {}
    for item in occupancy:
        occupied_by_location.setdefault(item.location_id, set()).add(item.sku_id)

    results: list[SlotSuggestion] = []
    for location in locations:
        risks: list[str] = []
        matched: list[str] = []

> （下略，完整实现见源码文件）
```


#### 5.1.3 货位重排 `suggest_reslot`
功能：近8周流水做热度 ABC 与共现分析，给出货位调整建议及物理距离/综合得分双指标；收益计算含层惩罚修正。
**源码**：`wms-ai-agent/app/algorithms/reslot.py:31-216`　·　ABC 热度 + 共现 + 候选评分

```python
def suggest_reslot(
    movements: list[StockMovement],
    skus: list[Sku],
    locations: list[Location],
    top_n: int = 5,
    anchor: Anchor = (0.0, 0.0),
    anchor_note: str = "拣货口锚点缺失，取仓库坐标原点(0,0)近似",
    sku_locations: dict[int, str] | None = None,
    sku_categories: dict[int, int | None] | None = None,
    params: dict[str, Any] | None = None,
) -> ReSlotResult:
    ""
    cfg = params or {}
    heavy_threshold = Decimal(str(cfg.get("heavy_weight_kg", 20)))
    layer_penalty = float(cfg.get("layer_penalty", 2.0))
    affinity_bonus = float(cfg.get("affinity_bonus", 3.0))
    available_statuses = {
        str(value).upper()
        for value in cfg.get("available_location_statuses", ["AVAILABLE", "ENABLED", "1"])
    }
    movables = [movement for movement in movements if movement.occurred_at is not None]
    if not movables:
        return ReSlotResult(
            data_quality=DataQuality(
                confidence="low", warnings=["无可用流水样本，未生成调整建议"]
            ),
            anchor_assumption=anchor_note,
        )

    times = [movement.occurred_at for movement in movables if movement.occurred_at]
    sample_days = (max(times) - min(times)).days + 1 if times else 0
    outbound = [movement for movement in movables if _is_outbound(movement)]

    heat_count: dict[int, int] = defaultdict(int)
    heat_qty: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    current_location: dict[int, tuple[datetime, str]] = {}
    cooccurrence: dict[str, set[int]] = defaultdict(set)
    for movement in outbound:
        heat_count[movement.sku_id] += 1
        heat_qty[movement.sku_id] += abs(movement.quantity)
        code = movement.location_code
        if code and code not in {"0", ""} and movement.occurred_at:
            previous = current_location.get(movement.sku_id)
            if previous is None or movement.occurred_at >= previous[0]:
                current_location[movement.sku_id] = (movement.occurred_at, code)
> （下略，完整实现见源码文件）
```


#### 5.1.4 拣货路径 `suggest_pick_path`
功能：NEAREST 最近邻 / S_SHAPE 蛇形 / RETURN 返回型路径规划，拥堵与设备口径与公式一致。
**源码**：`wms-ai-agent/app/algorithms/intelligence.py:963-1094`　·　路径策略与耗时计算

```python
def suggest_pick_path(
    wave_no: str | None,
    locations: list[Location],
    pick_codes: list[str],
    tasks: list[TaskRecord],
    devices: list[Device] | None = None,
    routing_strategy: str = "NEAREST",
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ""
    cfg = params or {}
    active_filter_note = ""
    raw_active = cfg.get("active_task_statuses")
    if raw_active is not None:
        active_statuses: set[int] = set()
        for value in raw_active or []:
            try:
                active_statuses.add(int(value))
            except (TypeError, ValueError):
                continue
        filtered = [task for task in tasks if task.status in active_statuses]
        if not filtered:
            active_filter_note = "当前快照无活跃任务，拥堵系数不作为耗时依据"
        tasks = filtered
    coords = {
        location.code: (float(location.row_no), float(location.col_no))
        for location in locations
        if location.row_no is not None and location.col_no is not None
    }
    if not coords:
        return {
            "wave_no": wave_no or "全部待拣任务",
            "routing_strategy": str(routing_strategy or "NEAREST").upper(),
            "ordered_locations": [],
            "stop_count": 0,
            "estimated_distance": {"value": None, "unit": "坐标格", "note": "无可用库位坐标，距离不可用（不是0）"},
            "estimated_minutes": {"value": None, "unit": "分钟", "note": "无可用库位坐标，耗时不可用"},
            "congestion_factor": "无库位坐标，未估算",
            "device_availability": "无库位坐标，未估算",
            "method": "无可用库位坐标，未生成路径",
        }

    points = [code for code in dict.fromkeys(pick_codes) if code in coords]
    if not points:
        points = sorted(coords)[:5]
> （下略，完整实现见源码文件）
```


### 5.2 预测 / 风险 / 异常类

#### 5.2.1 需求预测 `forecast_demand`
功能：近8周出库流水预测未来 N 天需求量、趋势与预估区间（固定比例，不是统计置信区间）；含完整日期补零与单日样本除零修复。
**源码**：`wms-ai-agent/app/algorithms/intelligence.py:45-169`　·　时间序列预测主函数

```python
def forecast_demand(
    movements: list[StockMovement],
    sku_code: str | None = None,
    days: int = 7,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    early_floor = _dec(cfg.get("early_floor", cfg.get("trend_smoothing", 1.0)))
    trend_min = _dec(cfg.get("trend_min", -0.9))
    trend_max = _dec(cfg.get("trend_max", 2.0))
    low_pct = _dec(cfg.get("confidence_low_pct", 0.8))
    high_pct = _dec(cfg.get("confidence_high_pct", 1.2))
    season_period = max(1, int(cfg.get("seasonal_period_days", 7) or 7))
    min_season_samples = max(2, int(cfg.get("min_seasonal_samples", 14) or 14))
    seasonal_blend = _dec(cfg.get("seasonal_blend", 0.4))
    seasonal_blend = max(Decimal("0"), min(seasonal_blend, Decimal("1")))
    horizon = max(1, min(int(days if days is not None else 7), 90))
    cutoff = as_of.date() if as_of else None
    grouped: dict[int, dict[Any, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    codes: dict[int, str] = {}
    for movement in movements:
        if not _is_outbound(movement) or not movement.occurred_at:
            continue
        day = _date(movement.occurred_at)
        if cutoff is not None and day is not None and day > cutoff:
            continue
        if sku_code and sku_code not in f"{movement.sku_code or ''} {movement.sku_name or ''}":
            continue
        code = movement.sku_code or movement.sku_name or str(movement.sku_id)
        # 同一物料编码/名称变化时只保留一条序列，不能被拆成两个预测结果。
        codes.setdefault(movement.sku_id, code)
        grouped[movement.sku_id][day] += abs(movement.quantity)

    results: list[dict[str, Any]] = []
    for sku_id, daily in grouped.items():
        code = codes[sku_id]
        dates = sorted(day for day in daily if day is not None)
        if not dates:
            continue
        first_day = dates[0]
        last_day = dates[-1]
        span_days = (last_day - first_day).days + 1
        filled: dict[Any, Decimal] = {}
> （下略，完整实现见源码文件）
```


#### 5.2.2 缺货预测 `predict_stockout`
功能：预测需求 × 当前可用库存 × 预警阈值算缺货天数与高中低风险；**在途入库已纳入计算**。
**源码**：`wms-ai-agent/app/algorithms/intelligence.py:248-325`　·　在途口径见 _in_transit_summary:163

```python
def predict_stockout(
    forecasts: list[dict[str, Any]],
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
    horizon_days: int = 14,
    receipts: list[InboundReceipt] | None = None,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    ""
    horizon_days = max(1, int(horizon_days if horizon_days is not None else 14))
    warning_by_sku: dict[int, list[StockWarning]] = defaultdict(list)
    for warning in warnings:
        warning_by_sku[warning.sku_id].append(warning)
    stock_by_sku: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in inventory:
        stock_by_sku[item.sku_id] += item.available_qty
    transit = _in_transit_summary(receipts, params, as_of=as_of)
    results: list[dict[str, Any]] = []
    for forecast in forecasts:
        sku_id = int(forecast["sku_id"])
        daily = _dec(forecast["avg_daily_demand"])
        available = stock_by_sku.get(sku_id, Decimal("0"))
        on_hand_days = available / daily if daily > 0 else Decimal(horizon_days * 2)
        info = transit.get(sku_id)
        in_transit_qty = info["qty"] if info else Decimal("0")
        arrival_days = info["arrival_days"] if info else None
        arrival_text = "未知" if arrival_days is None else str(arrival_days)
        estimated_count = int((info or {}).get("estimated_count") or 0)
        estimate_note = (
            f"（其中 {estimated_count} 单无预约到货日，按默认 {arrival_text} 天估算）"
            if estimated_count else ""
        )
        if daily > 0 and info and Decimal(arrival_days or 0) <= on_hand_days:
            days_left = (available + in_transit_qty) / daily
            effective_available = available + in_transit_qty
            transit_note = (
                f"已计入在途 {in_transit_qty.quantize(Decimal('0.01'))} 件，"
                f"预计 {arrival_text} 天到货，到货前库存可支撑{estimate_note}"
            )
        else:
            days_left = on_hand_days
            effective_available = available
            if info:
                transit_note = (
> （下略，完整实现见源码文件）
```


#### 5.2.3 动态补货 `suggest_replenishment`
功能：预测需求 × 补货周期 − 可用库存，算动态补货量与触发原因，替代固定阈值。
**源码**：`wms-ai-agent/app/algorithms/intelligence.py:328-426`

```python
def suggest_replenishment(
    forecasts: list[dict[str, Any]],
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
    lead_time_days: int = 3,
    horizon_days: int = 14,
    receipts: list[InboundReceipt] | None = None,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    ""
    horizon_days = max(1, int(horizon_days if horizon_days is not None else 14))
    lead_time_days = max(0, int(lead_time_days if lead_time_days is not None else 0))
    stock_by_sku: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in inventory:
        stock_by_sku[item.sku_id] += item.available_qty
    warning_by_sku: dict[int, StockWarning] = {}
    warning_by_sku_warehouse: dict[tuple[int, str], StockWarning] = {}
    for warning in warnings:
        warning_by_sku.setdefault(warning.sku_id, warning)
        if warning.warehouse_code:
            warning_by_sku_warehouse.setdefault(
                (warning.sku_id, warning.warehouse_code), warning
            )
    warehouses_by_sku: dict[int, set[str]] = defaultdict(set)
    for item in inventory:
        if item.warehouse_code:
            warehouses_by_sku[item.sku_id].add(item.warehouse_code)
    transit = _in_transit_summary(receipts, params, as_of=as_of)
    cover_days = Decimal(horizon_days + max(0, lead_time_days))
    results: list[dict[str, Any]] = []
    for forecast in forecasts:
        sku_id = int(forecast["sku_id"])
        daily = _dec(forecast["avg_daily_demand"])
        available = stock_by_sku.get(sku_id, Decimal("0"))
        info = transit.get(sku_id)
        in_transit_qty = info["qty"] if info else Decimal("0")
        arrival_days = info["arrival_days"] if info else None
        arrival_text = "未知" if arrival_days is None else str(arrival_days)
        counted_transit = (
            in_transit_qty
            if info and Decimal(arrival_days if arrival_days is not None else cover_days) <= cover_days
            else Decimal("0")
        )
        effective_available = available + counted_transit
> （下略，完整实现见源码文件）
```


#### 5.2.4 跨仓调拨 `suggest_transfer`
功能：从有货仓调到缺货仓，算数量/源目标仓/在途口径；修正预测缺口计算。
**源码**：`wms-ai-agent/app/algorithms/intelligence.py:429-566`

```python
def suggest_transfer(
    inventory: list[InventoryItem],
    tasks: list[TaskRecord],
    warnings: list[StockWarning],
    sku_code: str | None = None,
    forecasts: list[dict[str, Any]] | None = None,
    params: dict[str, Any] | None = None,
    receipts: list[InboundReceipt] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    inbound_cfg = cfg.get("inbound") if isinstance(cfg.get("inbound"), dict) else cfg
    transit = _in_transit_by_warehouse(receipts, inbound_cfg, as_of=as_of)
    max_out_ratio = _dec(cfg.get("max_out_ratio", 0.3))
    raw_lead_time = cfg.get("lead_time_days", 3)
    try:
        lead_time_days = max(1, int(raw_lead_time))
    except (TypeError, ValueError):
        lead_time_days = 3
    stock: dict[tuple[int, str], Decimal] = defaultdict(lambda: Decimal("0"))
    names: dict[int, str] = {}
    for item in inventory:
        if sku_code and sku_code not in f"{item.sku_code or ''} {item.sku_name or ''}":
            continue
        stock[(item.sku_id, item.warehouse_code or "UNKNOWN")] += item.available_qty
        names[item.sku_id] = item.sku_code or item.sku_name or str(item.sku_id)
    warning_by_sku = {warning.sku_id: warning for warning in warnings}
    warning_by_sku_warehouse = {
        (warning.sku_id, warning.warehouse_code): warning
        for warning in warnings
        if warning.warehouse_code
    }
    forecast_by_sku: dict[int, Decimal] = {}
    forecast_by_sku_warehouse: dict[tuple[int, str], Decimal] = {}
    for forecast_row in forecasts or []:
        if forecast_row.get("sku_id") is None:
            continue
        sku = int(forecast_row["sku_id"])
        daily = _dec(forecast_row.get("avg_daily_demand"))
        warehouse = forecast_row.get("warehouse_code")
        if warehouse:
            forecast_by_sku_warehouse[(sku, str(warehouse))] = daily
        else:
            forecast_by_sku.setdefault(sku, daily)
> （下略，完整实现见源码文件）
```


#### 5.2.5 人力预测 `forecast_labor`
功能：按历史订单/任务/拣选行预测未来 N 天人力需求（人时/人数 KPI），权重配置化。
> 分母口径：`history_days` 是订单与任务日期的并集跨度，只用于展示整体历史覆盖范围；日均分别用 `order_history_days` / `task_history_days` 作分母。两个日均值分母不同是刻意设计，前端并排展示时应带上各自跨度字段，避免误读。
**源码**：`wms-ai-agent/app/algorithms/intelligence.py:569-633`

```python
def forecast_labor(
    orders: list[FulfillmentOrder],
    tasks: list[TaskRecord],
    warehouse_code: str | None = None,
    days: int = 7,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    ""
    cfg = params or {}
    w_order = float(cfg.get("weight_per_order", 0.35))
    w_task = float(cfg.get("weight_per_task", 0.5))
    w_line = float(cfg.get("weight_per_pick_line", 0))
    shift_hours = float(cfg.get("shift_hours", 8))
    horizon = max(1, min(int(days if days is not None else 7), 90))
    cutoff = as_of.date() if as_of else None
    filtered_orders = [
        order for order in orders
        if (not warehouse_code or order.warehouse_code == warehouse_code)
        and (cutoff is None or not order.created_at or order.created_at.date() <= cutoff)
    ]
    filtered_tasks = [
        task for task in tasks
        if (not warehouse_code or task.warehouse_code == warehouse_code)
        and (cutoff is None or not task.created_at or task.created_at.date() <= cutoff)
    ]
    order_dates = [order.created_at.date() for order in filtered_orders if order.created_at]
    task_dates = [task.created_at.date() for task in filtered_tasks if task.created_at]
    all_dates = order_dates + task_dates
    span = max(1, (max(all_dates) - min(all_dates)).days + 1) if all_dates else 1
    order_span = max(1, (max(order_dates) - min(order_dates)).days + 1) if order_dates else 0
    task_span = max(1, (max(task_dates) - min(task_dates)).days + 1) if task_dates else 0
    # 订单与任务各自除以自己的历史跨度，避免日期范围差异大时日均值被并集稀释。
    daily_orders = len(filtered_orders) / order_span if order_span else 0.0
    daily_tasks = len(filtered_tasks) / task_span if task_span else 0.0
    daily_lines = (
        sum(abs(getattr(task, "pick_line_count", 0) or 0) for task in filtered_tasks) / task_span
        if w_line > 0 and task_span
        else 0.0
    )
    labor_hours = daily_orders * w_order + daily_tasks * w_task + daily_lines * w_line
    return {
        "warehouse_code": warehouse_code or "全部仓",
        "history_days": span,
        "order_history_days": order_span,
> （下略，完整实现见源码文件）
```


#### 5.2.6 异常检测 `detect_anomalies`
功能：聚合入库短收、盘点差异、盘点录入缺失、任务异常，输出异常清单与根因线索。
**源码**：`wms-ai-agent/app/algorithms/intelligence.py:636-770`

```python
def detect_anomalies(
    receipts: list[InboundReceipt],
    checks: list[CheckResult],
    tasks: list[TaskRecord],
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    abnormal_statuses = {
        int(value)
        for value in cfg.get("task_abnormal_statuses", [5, 6, 7, 8, 9])
        if str(value).strip() != ""
    }
    inbound_cfg = cfg.get("inbound") if isinstance(cfg.get("inbound"), dict) else cfg
    transit_statuses = {
        int(value)
        for value in inbound_cfg.get("in_transit_statuses", [1, 2])
        if str(value).strip() != ""
    }
    known_statuses = {
        int(value)
        for value in cfg.get("known_inbound_statuses", [0, 1, 2, 3, 4, 9])
        if str(value).strip() != ""
    }
    # 已取消入库单不再产生短收/超收告警：业务上已作废，不能按应收数量追责。
    cancelled_statuses = {
        int(value)
        for value in cfg.get("cancelled_inbound_statuses", [0])
        if str(value).strip() != ""
    }
    high_severity_statuses = {
        int(value)
        for value in cfg.get("high_severity_statuses", [6, 7, 8, 9])
        if str(value).strip() != ""
    }
    severity_abs = _dec(cfg.get("severity_abs_threshold", 10))
    severity_ratio = _dec(cfg.get("severity_ratio_threshold", Decimal("0.05")))
    severity_ratio_min_abs = _dec(cfg.get("severity_ratio_min_abs", 2))

    def severity_of(delta: Decimal, baseline: Decimal | None) -> str:
        difference = abs(delta)
        # 小基数 100% 差异不能仅凭比例判高，必须同时达到绝对量门槛。
        if (
            baseline
            and baseline > 0
> （下略，完整实现见源码文件）
```


#### 5.2.7 履约风险 `predict_fulfillment_risk`
功能：按计划时间/任务进度/历史履约率识别延迟风险订单并给出升级建议。
**源码**：`wms-ai-agent/app/algorithms/intelligence.py:773-845`

```python
def predict_fulfillment_risk(
    orders: list[FulfillmentOrder], params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    high_delay_hours = float(cfg.get("high_delay_hours", 24))
    cancel_statuses = {
        int(value)
        for value in cfg.get("cancel_statuses", [0])
        if str(value).strip() != ""
    }
    abnormal_statuses = {
        int(value)
        for value in cfg.get("abnormal_statuses", [5, 6, 9])
        if str(value).strip() != ""
    }
    active_orders = [
        order for order in orders if order.status not in cancel_statuses
    ]
    valid = [order for order in active_orders if order.plan_time]
    on_time = sum(
        1
        for order in valid
        if (order.ship_time or order.task_finish_time)
        and (order.ship_time or order.task_finish_time) <= order.plan_time
    )
    # 无历史时可算出货率时必须留空，不能冒充 100% 履约。
    on_time_rate = round(on_time / len(valid), 3) if valid else None
    results: list[dict[str, Any]] = []
    for order in active_orders:
        if not order.plan_time:
            continue
        actual = order.ship_time or order.task_finish_time
        delay_hours = (
            (actual - order.plan_time).total_seconds() / 3600 if actual else 0.0
        )
        if (
            order.status in abnormal_statuses
            or order.task_status in abnormal_statuses
            or order.abnormal_reason
        ):
            risk = "高"
            escalation = "立即通知主管，核查任务异常并改派"
        elif delay_hours > 0:
            risk = "高" if delay_hours > high_delay_hours else "中"
> （下略，完整实现见源码文件）
```


#### 5.2.8 设备维护 `predict_maintenance`
功能：基于维护记录间隔、耗时与成本预测下次维护窗口与故障风险。
> 风险口径：没有任何上报时间时 `risk_level="未知"`，不因 `elapsed=0` 误报“低”；有效记录少于 2 次时，`reason` 明确写“不是真实平均间隔”。
**源码**：`wms-ai-agent/app/algorithms/intelligence.py:848-940`

```python
def predict_maintenance(
    devices: list[Device],
    records: list[MaintenanceRecord],
    as_of: datetime | None = None,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    high_ratio = float(cfg.get("high_risk_interval_ratio", 1.2))
    medium_ratio = float(cfg.get("medium_risk_cycle_ratio", 0.8))
    by_device: dict[int, list[MaintenanceRecord]] = defaultdict(list)
    for record in records:
        by_device[record.device_id].append(record)
    results: list[dict[str, Any]] = []
    for device in devices:
        items = by_device.get(device.id, [])
        if not items:
            continue
        # 无 report_time 的记录不参与排序、间隔、“近 N 次”文案和平均值，单独披露。
        dated_items = [record for record in items if record.report_time]
        timed_items = sorted(dated_items, key=lambda record: record.report_time)
        # 全部记录都没有时间时，平均值只能退化为对全部记录统计，并明确披露。
        base_items = timed_items or items
        intervals = [
            (timed_items[index].report_time - timed_items[index - 1].report_time).days
            for index in range(1, len(timed_items))
        ]
        interval = sum(intervals) / len(intervals) if intervals else float(device.maintain_cycle or 30)
        last = timed_items[-1].report_time if timed_items else None
        next_window = last + timedelta(days=max(1, int(interval))) if last else None
        elapsed = ((as_of or datetime.now()) - last).days if last else 0
        cycle = device.maintain_cycle or 30
        # 没有任何上报时间时无法判断风险，不能因为 elapsed=0 就报“低”。
        if not timed_items:
            risk = "未知"
        else:
            risk = "高" if elapsed > interval * high_ratio else ("中" if elapsed > cycle * medium_ratio else "低")
        # 适配器已把空值归一为 0；这里再兜底，保证纯函数被其他调用方传入 None 时不崩。
        # 平均值基数与 sample_records/reason 统一，避免间隔用有效记录、成本用全部记录。
        # 与 avg_cost 一样走 Decimal，避免脏数据里的 float/Decimal 分钟被 int() 截断。
        avg_labor = float(
            sum((_dec(record.labor_minutes or 0) for record in base_items), Decimal("0"))
            / len(base_items) / 60
        )
        avg_cost = sum((_dec(record.total_cost) for record in base_items), Decimal("0")) / len(base_items)
> （下略，完整实现见源码文件）
```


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
**源码**：`wms-ai-agent/app/simulation/engine.py:63-468`　·　反事实对比见 compare_scenarios:471

```python
def run_simulation(
    *,
    orders: list[OutboundOrder],
    locations: list[Location],
    devices: list[Device],
    warehouse_code: str = "",
    wave_strategy: str = "AUTO",
    routing_strategy: str = "NEAREST",
    order_multiplier: float = 1.0,
    breakdown_device: str = "",
    breakdown_at_minute: float = 0.0,
    breakdown_duration_minutes: float = 0.0,
    device_limit: int = 0,
    seed: int = 42,
    calibration: dict[str, Any] | None = None,
    virtual_agv_count: int = 0,
) -> dict[str, Any]:
    """跑一个仿真场景。orders/locations/devices 必须是真实快照，不能由本函数生成。"""
    params = load_algorithm_params()
    # 现场标定运行时覆盖：0/未提供表示沿用 algorithm_params.yaml，不写回配置文件。
    pick_params = dict(params.get("pick_path") or {})
    applied_calibration: dict[str, float] = {}
    for key in ("meters_per_grid", "walk_speed_m_per_min", "pick_minutes_per_stop"):
        raw = (calibration or {}).get(key)
        if raw is None:
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if value > 0:
            pick_params[key] = value
            applied_calibration[key] = value
    assumptions: list[str] = [
        "任务在仿真 0 分钟同时到达（真实订单缺少到达时间字段）",
        "设备服务时间取 suggest_pick_path 的估算分钟数，需现场标定格距和速度后才有物理意义",
        "拥堵来自堆垛机资源排队，未叠加路径算法中的拥堵提示（避免重复计算）",
    ]

    coords = _coords(locations)
    effective_orders = _scale_orders(orders, order_multiplier, seed)
    if order_multiplier > 1.0:
        assumptions.append(f"订单量已按 {order_multiplier:g} 倍注入（复制真实订单并改号，非真实新增订单）")
    agv_count = max(0, min(int(virtual_agv_count or 0), 20))
    if agv_count:
> （下略，完整实现见源码文件）
```


#### 5.4.2 MAPF 时序拥堵 `plan_mapf`
功能：真实库位平面建图 + 无冲突路径（pymapf prioritized）+ 拥堵热区；`data_source=simulation`。
**源码**：`wms-ai-agent/app/simulation/mapf.py:56-184`

```python
def plan_mapf(
    *,
    orders: list[OutboundOrder],
    locations: list[Location],
    agv_count: int = 3,
    algorithm: str = "prioritized",
    max_agents: int = _MAX_AGENTS,
) -> dict[str, Any]:
    """对真实出库单做 MAPF 时序拥堵仿真。

    agv_count: 注入的虚拟 AGV 台数（软件假设）。每台 AGV 认领一张单的首个拣货库位平面格。
    """
    agv_count = max(1, min(int(agv_count if agv_count is not None else 3), max(1, int(max_agents))))
    try:
        import pymapf  # type: ignore
    except ImportError:
        return {
            "ok": False,
            "error": "MAPF 依赖 pymapf 未安装（pip install pymapf），已跳过时序拥堵仿真",
            "data_source": "simulation",
        }

    grid, cell_to_codes, code_to_cell, rows, cols = _build_grid(locations)
    passable = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] == 0]
    if not passable:
        return {
            "ok": False,
            "error": "真实库位无(row_no,col_no)坐标，MAPF 无可用网格",
            "data_source": "simulation",
        }

    # 每张单取首个有平面坐标的拣货库位作为目标；目标平面格去重，避免两个 agent 同终点。
    goals: list[tuple[tuple[int, int], str]] = []
    seen_cells: set[tuple[int, int]] = set()
    for order in orders:
        for line in order.lines:
            code = (line.location_code or "").strip()
            cell = code_to_cell.get(code)
            if cell and cell not in seen_cells:
                seen_cells.add(cell)
                goals.append((cell, code))
                break
        if len(goals) >= min(agv_count, max_agents):
            break

> （下略，完整实现见源码文件）
```


#### 5.4.3 JOBASRP 联合建模 `solve_jobasrp`
功能：分批 + 分配 + 排序 + 路径联合成本启发式，跨批交换局部改进；非精确最优。
**源码**：`wms-ai-agent/app/simulation/jobasrp.py:90-218`

```python
def solve_jobasrp(
    *,
    orders: list[OutboundOrder],
    locations: list[Location],
    max_batch_size: int = 4,
    switch_cost: float = 2.0,
    improve_iterations: int = 40,
) -> dict[str, Any]:
    """JOBASRP 联合优化：分批 + 排序 + 路径，局部交换改进。"""
    coords = _coords(locations)
    # 建索引：0 号留作入库口，真实库位从 1 开始
    codes_map: dict[str, int] = {}
    coord_list: list[tuple[float, float]] = [(0.0, 0.0)]
    for code, point in coords.items():
        if code not in codes_map:
            codes_map[code] = len(coord_list)
            coord_list.append(point)

    valid_orders: list[tuple[str, list[str]]] = []
    for order in orders:
        codes = _order_codes(order, coords)
        if codes:
            valid_orders.append((order.order_no, codes))
    if not valid_orders:
        return {
            "ok": False,
            "error": "真实出库单无可映射库位坐标，JOBASRP 无输入；不返回伪优化结果",
            "data_source": "simulation",
        }

    # 初始分批：按 DGA 思路，拣货点相近的订单优先合批（最近邻聚类 + 容量约束）
    remaining = list(range(len(valid_orders)))
    batches: list[list[int]] = []
    while remaining:
        seed = remaining.pop(0)
        group = [seed]
        while len(group) < max_batch_size and remaining:
            # 找与当前批已有拣货点平均距离最近的订单
            def proximity(candidate: int) -> float:
                cand_codes = valid_orders[candidate][1]
                best = float("inf")
                for member in group:
                    for c1 in valid_orders[member][1]:
                        for c2 in cand_codes:
                            p1, p2 = coord_list[codes_map[c1]], coord_list[codes_map[c2]]
> （下略，完整实现见源码文件）
```


---

## 6. 核心引擎关键代码

### 6.1 工具注册表（全部能力的统一入口）
**源码**：`wms-ai-agent/app/tools/registry.py:44-124`　·　register/call/ollama_tools 三件套

```python
class ToolRegistry:
    def __init__(self) -> None:
        self._definitions: dict[str, ToolDefinition] = {}
        self._handlers: dict[str, Callable[..., Any]] = {}

    def register(self, definition: ToolDefinition, handler: Callable[..., Any]) -> None:
        if definition.name in self._definitions:
            raise ValueError(f"工具重复注册: {definition.name}")
        self._definitions[definition.name] = definition
        self._handlers[definition.name] = handler

    def names(self) -> list[str]:
        return sorted(self._definitions)

    def definitions(self) -> list[ToolDefinition]:
        return [self._definitions[name] for name in self.names()]

    def get(self, name: str) -> ToolDefinition:
        return self._definitions[name]

    async def call(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        if name not in self._handlers:
            raise KeyError(f"未注册工具: {name}")
        raw_args = arguments or {}
        if not isinstance(raw_args, dict):
            raise ValueError("工具参数必须是对象")

        definition = self._definitions[name]
        parameters = definition.parameters or {}
        required = parameters.get("required") or []
        properties = parameters.get("properties") or {}
        # 没有声明参数 schema 的工具不接受任何 LLM 传参，避免幻觉字段透传到 handler。
        if not properties and raw_args:
            raise ValueError("该能力不接受参数，请直接提问或按表单填写后再提交。")
        # LLM 偶尔会补出不存在的参数或把数字写成字符串；先按声明收敛，再校验必填。
        args = {
            key: _coerce_value(key, value, properties.get(key) or {})
            for key, value in raw_args.items()
            if key in properties
        }
        missing: list[str] = []
        for key in required:
            value = args.get(key)
            if value is None or (isinstance(value, str) and not value.strip()):
                missing.append(key)
> （下略，完整实现见源码文件）
```


### 6.2 Agent 编排与意图纠正
编排器主类 `Orchestrator`（`app/agent/orchestrator.py:267-458`）负责：工具调用执行、参数补全、全菜单问法识别、无关问题拒答。复合意图语义纠正关键代码：
**源码**：`wms-ai-agent/app/agent/orchestrator.py:155-208`　·　语义路由：模型选工具与原生 tool call 不一致时纠正

```python
async def _route_by_meaning(
    question: str,
    tool_calls: list[dict[str, Any]],
    registry: ToolRegistry,
    client: OllamaClient,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """主模型优先；分类器只在低置信度时兜底，且逐个调用纠正、不去重掉其他意图。"""
    valid_names = set(registry.names())
    calls = [call for call in tool_calls if isinstance(call, dict)]
    known = [
        call for call in calls
        if str((call.get("function") or {}).get("name") or "") in valid_names
    ]
    unknown = [
        call for call in calls
        if str((call.get("function") or {}).get("name") or "") not in valid_names
    ]
    # 主模型已经给出合法工具调用：不再跑分类器，避免两套决策互相覆盖。
    if known and not unknown:
        return known, None

    intent = await resolve_intent(question, client, registry.names())
    best_tool = str((intent or {}).get("tool") or "")
    if best_tool not in valid_names:
        # 分类器无结论/判无关，但主模型有合法调用时，保留模型结果。
        return known, intent

    if not calls:
        arguments = _recover_intent_arguments(question, best_tool, registry)
        return [_synthesize_tool_call(best_tool, arguments)], intent

    try:
        best_params = (registry.get(best_tool).parameters or {}).get("properties") or {}
    except KeyError:
        return known, intent
    recovered = _recover_intent_arguments(question, best_tool, registry)
    corrected = list(known)
    seen = {
        str((call.get("function") or {}).get("name") or "") for call in corrected
    }
    for call in unknown:
        # 只纠正模型选错/未注册的调用，且同一工具只补一次，避免重复调用吞掉其他意图。
        if best_tool in seen:
            continue
        function = call.get("function") or {}
> （下略，完整实现见源码文件）
```


意图识别（独立 LLM 分类器 + 护栏）：
**源码**：`wms-ai-agent/app/agent/intent_router.py:132-181`

```python
async def resolve_intent(
    question: str,
    client: OllamaClient,
    available_tools: list[str],
) -> dict[str, Any] | None:
    ""
    config = _load_config()
    if not config:
        return None

    prompt = _build_prompt(config, question, available_tools)
    try:
        response = await client.chat(
            [
                {"role": "system", "content": _INTENT_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            options={"temperature": 0},
        )
    except Exception as exc:
        _logger.warning("意图分类 LLM 调用失败，跳过纠正: %s", exc)
        return None

    raw = message_content(response).strip()
    
    answer = raw.strip('`').strip().strip('"').strip("'").strip()
    answer = answer.rstrip('。.！!；;')
    
    tool = answer if answer in available_tools else None
    if tool is None:
        for candidate in available_tools:
            if candidate in raw:
                tool = candidate
                break
    tool, guardrail = _apply_guardrails(question, tool, config, available_tools)
    if tool is None:
        if raw.lower() in {"none", "null", "无", "无关"}:
            return {"tool": None, "raw": raw, "method": "llm-classification", "irrelevant": True}
        _logger.warning(
            "意图分类结果无法匹配工具，保留模型原工具调用：question=%s, raw=%r",
            str(question)[:200],
            raw[:200],
        )
        return None

> （下略，完整实现见源码文件）
```


### 6.3 防幻觉确定性渲染
查询类工具不走 LLM 归纳，数字逐字照抄；非查询类归纳后做白名单校验：
**源码**：`wms-ai-agent/app/agent/render.py:735-766`　·　QUERY_TOOLS 命中直接确定性渲染

```python
def render_query_answer(
    executed: list[dict[str, Any]], adapter: str | None = None
) -> str | None:
    ""
    if not executed or not all(isinstance(call, dict) for call in executed):
        return None
    adapter = _resolve_adapter(adapter, executed)
    for call in executed:
        if call.get("name") not in QUERY_TOOLS | FINAL_RESULT_TOOLS:
            return None
        result = call.get("result")
        if not isinstance(result, dict) or result.get("ok") is not True:
            return None

    lines: list[str] = []
    for call in executed:
        name = call["name"]
        result = call["result"]
        arguments = call.get("arguments")
        if name == "query_inventory":
            lines.extend(_render_query_inventory(result, arguments, adapter))
        elif name == "inventory_summary":
            lines.extend(_render_inventory_summary(result, adapter))
        elif name == "stock_movements":
            lines.extend(_render_stock_movements(result, arguments, adapter))
        elif name == "list_records":
            lines.extend(_render_list_records(result))
        elif name in FINAL_RESULT_TOOLS:
            meta = result.get("meta") or {}
            final_answer = meta.get("final_answer")
            lines.append(str(final_answer) if final_answer else render_tool_readable(call, adapter))
    return "\n".join(lines)
```

**源码**：`wms-ai-agent/app/agent/render.py:53-66`　·　数字白名单兜底：回答出现工具不存在的数字则拦截

```python
def has_hallucinated_number(answer: str, executed: list[dict[str, Any]]) -> bool:
    ""
    answer_numbers = extract_numbers(answer)
    if not answer_numbers:
        return False
    tool_numbers = _tool_numbers(executed)
    
    exact_missing = answer_numbers - tool_numbers
    if not exact_missing:
        return False
    
    tool_values = _numeric_values(tool_numbers)
    missing_values = _numeric_values(exact_missing) - tool_values
    return bool(missing_values)
```


### 6.4 审批状态机与执行器
状态流转（pending → approved → executed/failed/cancelled；executed/failed → rolled_back；failed → retry → pending（重新审批））：
完整状态表（可直接核对，不再只展示 transition 函数）：
**源码**：`wms-ai-agent/app/audit/state.py:14-23`

```python
ALLOWED_TRANSITIONS: dict[str, dict[str, str]] = {
    PENDING: {"approve": APPROVED, "reject": REJECTED, "cancel": CANCELLED},
    APPROVED: {"execute": EXECUTED, "fail": FAILED, "cancel": CANCELLED},
    REJECTED: {},
    EXECUTED: {"rollback": ROLLED_BACK},
    # 失败后必须重新人工审批，第一次批准不能永久有效。
    FAILED: {"retry": PENDING, "rollback": ROLLED_BACK},
    ROLLED_BACK: {},
    CANCELLED: {},
}
```

**源码**：`wms-ai-agent/app/audit/state.py:34-40`

```python
def transition(status: str, action: str) -> str:
    next_status = ALLOWED_TRANSITIONS.get(status, {}).get(action)
    if next_status is None:
        raise AuditConflict(
            f"状态冲突：当前状态 {status!r} 不允许动作 {action!r}"
        )
    return next_status
```

仅审计模式（AI 不直接写业务）：
**源码**：`wms-ai-agent/app/audit/executor.py:50-65`

```python
class AuditOnlyExecutor(BaseExecutor):
    ""

    def __init__(self, config: ExecutionConfig) -> None:
        self.config = config

    def execute(self, suggestion: Mapping[str, Any]) -> ExecutionOutcome:
        return ExecutionOutcome(
            status="executed",
            message=self.config.audit_only_message,
            detail={
                "suggestion_id": suggestion.get("id"),
                "business_write": False,
                "mode": "audit_only",
            },
        )
```

真实 API 执行器（人工批准后经 WMS 后端 API 写库，含前置校验与留痕）：
**源码**：`wms-ai-agent/app/audit/executor.py:298-468`　·　前置校验/快照/token 调用/留痕，节选

```python
class ApiExecutor(BaseExecutor):
    ""

    def __init__(self, config: ExecutionConfig, store: Any = None) -> None:
        self.config = config
        self.store = store

    def execute(self, suggestion: Mapping[str, Any]) -> ExecutionOutcome:
        base_url = self.config.api_base_url
        if not base_url:
            return ExecutionOutcome(
                status="failed",
                message="api 模式未配置 base_url",
                detail={"business_write": False, "mode": self.config.mode},
            )
        suggestion_type = str(suggestion.get("suggestion_type") or "")
        endpoint = self.config.api_endpoint_config(suggestion_type)
        path = str(endpoint.get("path") or endpoint.get("endpoint") or "").strip()
        if not path or path == "/":
            return ExecutionOutcome(
                status="failed",
                message=f"{suggestion_type or '该类型'}未配置执行端点，请联系管理员",
                detail={
                    "business_write": False,
                    "mode": self.config.mode,
                    "reason": "业务 API 路径为空或为根路径，禁止发起真实写库请求",
                    "suggestion_type": suggestion_type or None,
                },
            )
        token = os.environ.get("WMS_API_TOKEN") or ""
        require_token = bool((self.config.raw.get("api") or {}).get("require_token", False))
        if require_token and not token:
            return ExecutionOutcome(
                status="failed",
                message="未配置 WMS API 令牌，已跳过真实写库，请联系管理员",
                detail={
                    "business_write": False,
                    "mode": self.config.mode,
                    "reason": "api.require_token=true 但 WMS_API_TOKEN 为空",
                    "auth_header_present": False,
                },
            )
        url = f"{base_url}/{path.lstrip('/')}"
        method = str(endpoint.get("http_method") or "POST").upper()
        params = _resolve_template(endpoint.get("query_params") or {}, suggestion)
> （下略，完整实现见源码文件）
```


### 6.5 单据 OCR 三单核对
**源码**：`wms-ai-agent/app/ocr/engine.py:70-116`　·　收货单/发货单/发票交叉校验

```python
def reconcile_documents(
    receipt: dict[str, Any],
    shipment: dict[str, Any],
    invoice: dict[str, Any],
    amount_tolerance_pct: float | None = None,
    amount_tolerance_abs: float | None = None,
) -> dict[str, Any]:
    """三单核对主入口。每单可传 text（已识别文本）或 image_path（需 OCR 引擎）。"""
    tolerance = default_amount_tolerance_pct() if amount_tolerance_pct is None else float(amount_tolerance_pct)
    abs_tolerance = default_amount_tolerance_abs() if amount_tolerance_abs is None else float(amount_tolerance_abs)
    docs: dict[str, Any] = {}
    ocr_notes: list[str] = []
    sources: dict[str, str] = {}
    for key, payload in (("receipt", receipt), ("shipment", shipment), ("invoice", invoice)):
        payload = payload or {}
        text = str(payload.get("text") or "")
        image_path = str(payload.get("image_path") or "")
        if not text and image_path:
            recognized = image_to_text(image_path)
            if not recognized.get("ok"):
                return {"ok": False, "error": f"{key} 图片识别失败：{recognized.get('error')}"}
            text = str(recognized["text"])
            ocr_notes.append(f"{key}: RapidOCR 识别 {recognized.get('line_count', 0)} 行")
            sources[key] = "图片 OCR 识别"
        elif not text:
            return {"ok": False, "error": f"{key} 未提供 text 或 image_path"}
        else:
            sources[key] = "已识别文本输入"
        docs[key] = extract_doc(key, text)

    result = reconcile_three_way(docs["receipt"], docs["shipment"], docs["invoice"], tolerance, abs_tolerance)
    business_ok = bool(result["summary"]["passed"])
    # ok 表示三单核对业务通过，不再用 True 覆盖 blocking 差异。
    result["ok"] = business_ok
    result["business_ok"] = business_ok
    unique_sources = set(sources.values())
    result["ocr"] = {
        "engine": "RapidOCR" if ocr_available() else "未提供（本次使用已识别文本）",
        "notes": ocr_notes or ["本次输入为已识别文本，未调用 OCR 引擎"],
        "sources": sources,
        "source_label": (
            "图片 OCR 识别" if unique_sources == {"图片 OCR 识别"}
            else "已识别文本输入" if unique_sources == {"已识别文本输入"}
            else "混合输入（图片 OCR / 文本）"
        ),
> （下略，完整实现见源码文件）
```


### 6.6 ROI 收益看板
**源码**：`wms-ai-agent/app/analytics/roi.py:85-223`　·　真实审计 + 成对基线；无基线收益明确为空

```python
def compute_roi(store: AuditStore, baseline_store: BaselineStore | None = None) -> dict[str, Any]:
    # 分页读取，避免旧版 10 万条硬上限导致大客户看板静默少算。
    rows: list[dict[str, Any]] = []
    batch_size = 10_000
    offset = 0
    while True:
        try:
            batch = store.list(None, batch_size, offset)
            paged = True
        except TypeError:
            # 兼容测试替身/旧适配器只实现 list(status, limit) 的情况。
            batch = store.list(None, batch_size)
            paged = False
        rows.extend(batch)
        if not paged or len(batch) < batch_size:
            break
        offset += batch_size
    total = len(rows)
    statuses = Counter(str(row.get("status") or "unknown") for row in rows)
    types = Counter(str(row.get("suggestion_type") or "unknown") for row in rows)

    audit_only_executed = sum(
        1 for row in rows
        if row.get("status") == "executed" and not _has_business_write(row)
    )
    executed = sum(
        1 for row in rows
        if row.get("status") == "executed" and _has_business_write(row)
    )
    rejected = statuses.get("rejected", 0)
    approved = statuses.get("approved", 0)
    failed = statuses.get("failed", 0)
    pending = statuses.get("pending", 0)
    # 执行率分母 = 已有结论的建议（执行+驳回+失败+已批准），pending 不进分母。
    # failed 必须计入，否则失败越多执行率虚高越严重。
    decided = executed + rejected + failed + approved
    exec_rate = round(executed / decided, 4) if decided else None

    # 缺货风险：从 predict_stockout 建议里数高风险物料（字段来自真实 content）
    high_risk_skus: set[str] = set()
    risk_levels: Counter[str] = Counter()
    for row in rows:
        if row.get("suggestion_type") != "predict_stockout":
            continue
        data = _content_data(row)
> （下略，完整实现见源码文件）
```


### 6.7 数字孪生硬件接入适配器（等真实硬件只换这里）
AGV 仿真适配器（当前）：
**源码**：`wms-ai-agent/app/twin/adapters.py:52-123`

```python
class SimulatedAgvAdapter(AgvDispatchAdapter):
    """仿真 AGV 适配器：只登记命令与回显状态，不接任何硬件。"""

    kind = "simulation"
    MAX_TRACKED = 1000
    # 仿真任务老化时间：超时仍未 complete/cancel 的任务自动淘汰，避免长期占用 AGV。
    TASK_TTL_SECONDS = 3600

    def __init__(self) -> None:
        self._tasks: dict[str, dict[str, Any]] = {}
        self._agvs: dict[str, dict[str, Any]] = {}

    def _purge_expired(self) -> None:
        now = time.time()
        expired = [
            task_no
            for task_no, record in self._tasks.items()
            if record.get("status") == "assigned"
            and now - float(record.get("assigned_at", 0)) > self.TASK_TTL_SECONDS
        ]
        for task_no in expired:
            self.cancel(task_no)

    def assign(self, agv_id: str, target: str, task_no: str) -> dict[str, Any]:
        self._purge_expired()
        task_full = task_no not in self._tasks and len(self._tasks) >= self.MAX_TRACKED
        agv_full = agv_id not in self._agvs and len(self._agvs) >= self.MAX_TRACKED
        if task_full or agv_full:
            return {
                "ok": False,
                "source": self.kind,
                "error": f"仿真任务/AGV 已达上限 {self.MAX_TRACKED}，请先取消旧任务",
            }
        record = {
            "task_no": task_no,
            "agv_id": agv_id,
            "target": target,
            "status": "assigned",
            "assigned_at": round(time.time(), 3),
        }
        self._tasks[task_no] = record
        self._agvs[agv_id] = {"agv_id": agv_id, "state": "前往目标", "task_no": task_no, "target": target}
        return {"ok": True, "source": self.kind, "command": "assign", **record,
                "note": "仿真调度，未向真实 AGV 下发任何命令"}

> （下略，完整实现见源码文件）
```

AGV 真实 HTTP 适配器（接硬件时启用）：
**源码**：`wms-ai-agent/app/twin/adapters.py:126-172`　·　填厂商 base_url 与命令路径即可

```python
class HttpAgvAdapter(AgvDispatchAdapter):
    """真实 AGV HTTP 协议适配器骨架：拿到厂商接口后填入 path 即可切换。

    默认不启用；仅当 base_url 与命令路径配置齐全时才发真实 HTTP 命令。
    """

    kind = "real_http"

    def __init__(self, base_url: str, paths: dict[str, str] | None = None, token: str = "") -> None:
        if not base_url:
            raise ValueError("真实 AGV 适配器需要 base_url")
        self.base_url = base_url.rstrip("/")
        self.paths = paths or {
            "assign": "/agv/assign",
            "status": "/agv/status",
            "cancel": "/agv/cancel",
        }
        self.token = token

    def _post(self, command: str, body: dict[str, Any]) -> dict[str, Any]:
        path = self.paths.get(command)
        if not path:
            return {"ok": False, "source": self.kind, "error": f"未配置 {command} 命令路径"}
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, ValueError) as exc:
            return {"ok": False, "source": self.kind, "error": f"AGV 接口调用失败: {exc}"}
        return {"ok": True, "source": self.kind, "command": command, "data": payload}

    def assign(self, agv_id: str, target: str, task_no: str) -> dict[str, Any]:
        return self._post("assign", {"agvId": agv_id, "target": target, "taskNo": task_no})

    def status(self, agv_id: str = "") -> dict[str, Any]:
        return self._post("status", {"agvId": agv_id})

> （下略，完整实现见源码文件）
```

设备信号（OPC UA，来源自动判定 real/simulation/unconnected）：
**源码**：`wms-ai-agent/app/twin/adapters.py:186-236`

```python
class OpcUaSignalAdapter(DeviceSignalAdapter):
    """复用 Admin.NET 后台 OPC UA 只读接口；数据来源由后台返回的连接决定。"""

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        base = wms_base_var.get().rstrip("/")
        token = wms_token_var.get().strip()
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(
            f"{base}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": f"OPC UA 后台调用失败: {exc}"}
        if str(payload.get("code")) != "200":
            return {"ok": False, "error": f"后台业务错误: {payload.get('message') or payload.get('code')}"}
        return {"ok": True, "data": payload.get("result")}

    def read_status(self, node_ids: list[str] | None = None) -> dict[str, Any]:
        probe = self._post("/api/opcUa/testConnection", {})
        result = probe.get("data") or {}
        connected = bool(result.get("connected")) if isinstance(result, dict) else False
        # 端点字符串（含 localhost、端口、simulation 字样）一律不作为仿真判据：
        # 客户可能把真实 OPC UA 部署在 localhost，或用 simulation 作为业务命名。
        # 只信后台显式声明的 source / data_source。
        endpoint = str(result.get("endpoint") or result.get("serverUrl") or "") if isinstance(result, dict) else ""
        declared = str(result.get("source") or result.get("data_source") or "").strip().lower() if isinstance(result, dict) else ""
        is_sim = declared in {"simulation", "sim"}
        source = "unconnected" if not connected else ("simulation" if is_sim else "real")
        payload: dict[str, Any] = {
            "ok": True,
            "source": source,
            "connected": connected,
            "endpoint": endpoint,
            "note": {
                "unconnected": "后台未接 OPC UA 服务器，无设备实时信号",
                "simulation": "后台连接的是仿真/本地 OPC UA 服务器，非真实设备信号",
                "real": "后台连接真实 OPC UA 服务器；节点语义仍需现场标定",
            }[source],
> （下略，完整实现见源码文件）
```

视觉识别（样例 → 真实只换实现）：
**源码**：`wms-ai-agent/app/twin/adapters.py:250-298`

```python
class SampleVisionAdapter(VisionAdapter):
    """样例视觉适配器：用 OCR/规则对图片做链路验证，明确标注非现场摄像头。

    scene: picking（拣选）/ palletizing（码垛）/ inventory（盘点）
    当前只验证"图片→结构化结果→业务字段"链路能跑通，不承诺现场识别率。
    """

    VALID_SCENES = ("picking", "palletizing", "inventory")

    def recognize(self, image_path: str, scene: str) -> dict[str, Any]:
        if scene not in self.VALID_SCENES:
            return {"ok": False, "error": f"未知视觉场景: {scene}"}
        from ..ocr.engine import image_to_text, ocr_available

        base: dict[str, Any] = {
            "ok": True,
            "source": "sample",
            "scene": scene,
            "image_path": image_path,
            "confidence": None,
            "needs_review": True,
            "note": "样例验证：非现场摄像头，不代表真实场景识别准确率；结果必须人工复核",
        }
        if not ocr_available():
            base.update(recognized=False, reason="OCR 引擎不可用，未做识别；链路已验证到接口层")
            return base
        extracted = image_to_text(image_path)
        base.update(
            recognized=bool(extracted.get("ok")),
            ocr=extracted,
            scene_fields=self._scene_fields(scene, extracted),
        )
        return base

    @staticmethod
    def _scene_fields(scene: str, extracted: dict[str, Any]) -> dict[str, Any]:
        text = str(extracted.get("text") or "")
        fields: dict[str, Any] = {"raw_text_length": len(text)}
        if scene == "picking":
            # 拣选场景关注库位码/物料码/数量；用简单规则抽取，样例口径
            import re

            fields["location_codes"] = re.findall(r"\b\d-\d-\d-\d\b", text)[:10]
            fields["quantity_tokens"] = re.findall(r"\b\d{1,4}\b", text)[:10]
        elif scene == "palletizing":
> （下略，完整实现见源码文件）
```


### 6.8 配置驱动 SQL 适配器（通用性的核心）
**源码**：`wms-ai-agent/app/adapters/sql_adapter.py:104-745`　·　参数化 SQL + 标识符白名单，节选

```python
class SqlAdapter(WmsAdapter):
    ""

    def __init__(self, config: AdapterConfig, connection_kwargs: Mapping[str, Any] | None = None):
        self.config = config
        self.connection_kwargs: dict[str, Any] = dict(
            connection_kwargs if connection_kwargs is not None else config.connection_kwargs(os.environ)
        )

    
    def _alias(self, entity: str) -> str:
        return f"t_{entity}"

    def _qualified_table(self, entity: str) -> str:
        table = self.config.tables.get(entity)
        if not table:
            raise AdapterError(f"适配器 {self.config.name} 未映射实体 {entity!r}")
        return f"{_ident(self.config.database)}.{_ident(table)}"

    def _column(self, entity: str, field: str) -> str:
        columns = self.config.columns.get(entity, {})
        column = columns.get(field)
        if not column:
            raise AdapterError(f"适配器 {self.config.name} 未映射字段 {entity}.{field}")
        _ident(column)
        return column

    def _resolve(self, template: str, depth: int = 0) -> str:
        if depth > _MAX_DEPTH:
            raise AdapterError("派生字段递归层级过深")

        def replace(match: re.Match[str]) -> str:
            entity, field = match.group(1), match.group(2)
            if entity == "derived":
                expression = self.config.derived.get(field)
                if not expression:
                    raise AdapterError(f"未定义派生字段 {field}")
                return self._resolve(expression, depth + 1)
            column = self._column(entity, field)
            return f"{self._alias(entity)}.{_ident(column)}"

        resolved = _TOKEN_RE.sub(replace, template)
        leftover = _TOKEN_RE.search(resolved)
        if leftover:
            raise AdapterError(
> （下略，完整实现见源码文件）
```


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
AI 服务 36 个 AI 端点（见 `docs/接口总览.md`，由 `config/api-contract.json` 生成）、WMS 后端 279 个端点，前端统一从 `contract.generated.ts` 取 path。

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
- 全量 pytest `339 passed`；`vite build` 通过；历史算法工具实测批次 `14/14 PASS`（该数字不等于第 5 章能力清单项数，清单为 12 个业务算法 + 3 个仿真算法，后台融合推荐 2 项单列）；全菜单问答 `29/29 PASS`；建议去重 2800 次压测通过。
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
