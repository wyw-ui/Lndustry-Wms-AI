# WMS AI 现场验收 Checklist

> 对应《WMS-AI全能力总览》第 9.4/9.7 节硬边界，并补入执行幂等落地项（该能力首次引入于契约 1.0.6，**当前契约为 1.1.4**）。
> 原则：**没有现场证据的能力一律标注为仿真/样例/未连接/未实现，不得用测试结果冒充真实能力。**
> 版本：1.6　|　更新：2026-12-28（第 64 轮世界模型契约与委托模式审查收口，含第 58–64 轮待同步项）　|　适用范围：客户现场、第三方测评、交付前自检。
>
> **本批次（2026-12-23 第 39 轮）前置门禁**：开放 api 真实执行模式前，必须先通过
> `GET /security/acl`（当期 `count` 全部分级，含 `/metrics`、`/metrics/catalog` admin 角色）与审批留痕联调；
> `GET /calibration` 核对现场标定值是否已落库，未标定时不得把立库物理约束/分层距离/仿真分钟当真实决策依据；
> CI 门禁 `python scripts/check_executor_endpoints.py` 必须通过。
> AGV 真实协议路径改用 `AGV_PATHS` JSON 配置，新增 health/complete；OPC UA 已补请求头令牌上下文注入；
> 新增 `POST /events/ingest` 现场事件网关（60 秒触发冷却）。详见《生产化改造交付说明.md》第 4 章。
>
> **⚠️ 客户知情确认（业务规则变更，第 5 项签字）**：现场只有一个账号、一个权限主体，
> 审批只记录审批人姓名供历史追溯，**不设审批流程、不做用户级权限校验**；
> 真实写库经 WMS 后端 API 使用服务账号令牌 `WMS_API_TOKEN`，不使用登录令牌做用户级权限隔离。
> **客户须在第 5 项签字确认接受该口径**；当前版本不支持多账号差异权限，若未来改为多账号现场，须重新评估并启用用户级权限校验后另行交付。
> **第 38 轮 P0-4 合规披露**：`/security/acl` 明确返回 `approval_identity_trust=unverified_claimed_only`，
> 审批日志区分 `approver_claimed` / `approver_verified` / `approval_identity_status`；
> 当前审批人不可信，仅作现场知情记录，**不满足 GMP / FDA 21 CFR Part 11 / ISO 9001 / 上市公司内控**；
> 如需合规审计，须按 `/security/acl` 的 `approval_upgrade_path` 由 WMS 后端完成多账号凭证与 schema 迁移。
>
> **⚠️ 业务日切口径（同在第 5 项签字）**：当前系统**没有**业务日切规则配置。
> `occurred_at` 只按 `WMS_DECISION_TIMEZONE` 做时区归一（DB 为 naive `DATETIME`），
> **解决不了"22:00 出库算当天还是次日"**这类业务规则。现场须确认：
> □ 无夜班跨日归属要求，不适用　□ 有要求，另立范围并新增 `WMS_BUSINESS_DAY_CUTOFF_HOUR`（须签字后实施）。

---

## 0. 执行幂等（幂等能力首次引入于契约 1.0.6；当前契约 1.1.4）

> **⛔ 上线门禁（写操作）**：代码侧已闭环，但**未经现场真机联调通过前，禁止开启 api 真实写库模式**。
> AI 侧与 WMS 后端均已落地「`Idempotency-Key` 唯一键约束 + 同 key 重放 + 按建议读回工单 +
> 命中只回放（`idempotent_replay=true`）」，覆盖「首次写成功但 HTTP 响应超时、outcome 记 failed
> （business_write=false）后 retry 重复写」缺口。下表 5 项现场验收未全部通过前，
> 以 `config/api-contract.json::executionIdempotency` 为唯一真源：当前 `supported=true`，**仅覆盖 `wmsAiExecution.create`**；不得外推到 `addWave`/`issue`/`createTask` 或跨实例场景。下表 5 项现场验收未全部通过前，禁止开启 api 真实写库模式。

**幂等三字段口径对照（真源逐字核对，避免把「范围限定」与「门禁未开」误读为矛盾）**：

| 字段 | 真源 | 当前值 | 含义 |
|---|---|---|---|
| `executionIdempotency.supported` | `config/api-contract.json::executionIdempotency.supported` | `true`（`scope=["wmsAiExecution.create"]`） | 仅对执行工单端点承诺 `Idempotency-Key` + `bySuggestion` 读回；**不覆盖** `addWave`/`issue`/`createTask` 与 `refreshTotal`；现场真机联调待执行 |
| `api.idempotency.enabled` | `config/execution.yaml::api.idempotency.enabled` | `true` | AI 侧执行器启用 `Idempotency-Key` 查重与 `bySuggestion` 读回（仅 AI 侧防护） |
| `api.execution_requires_backend_idempotency` | `config/execution.yaml::api.execution_requires_backend_idempotency` | `false` | 后端唯一键门禁未启用；G-2 联调就绪前不得设 `true` |

> **路径真源（第 65 轮错层修复）**：`app/audit/executor.py:981` 读取 `api.execution_requires_backend_idempotency`（`api` 层，非 `api.idempotency` 层）。此前该键误写在 `api.idempotency` 下，现场即使按文档设 `true` 也不会触发 fail-closed；现已移至 `api` 层并由 `tests/test_round61_review_fixes.py::test_p0_2_idempotency_inventory_and_current_config_explicit` 锁定同层路径与禁止错层回潮。

**已落地改造范围（源码核对：`Admin.NET/Wms.Application/Service/Common/WmsAiExecution/WmsAiExecutionService.cs`、
`Dao/WmsAiExecutionDto.cs`，`wms-ai-agent/app/audit/executor.py`；剩余为现场真机联调）**：
1. `CreateOrder`（`POST /api/wmsAiExecution/order`）接受 header `Idempotency-Key`（优先）或 body `idemKey`，两者皆空服务端拒绝；
2. 后端以 `uk_wms_ai_execution_idem` 唯一键存 `idempotency_key → 首次工单ID/orderNo` 映射（事务内写入）；
3. 同 key 重放：**不再建单**，直接返回首次结果（同一工单 ID / orderNo，HTTP 200）；
4. `GET /api/wmsAiExecution/bySuggestion?suggestionId=...` 供 AI 侧读回已建工单；
5. AI 侧执行器在检测到已有工单时只回放（`idempotent_replay=true`），不再 POST；读回失败 fail-closed。
> 未纳入通用幂等范围的 `wmsInventory.refreshTotal`（覆盖重算，非幂等空操作）、`wmsWave.addWave` /
> `wmsRack3D.createTask`（业务级去重但未接统一 key）须各自按口径验收，不得混为「通用幂等」。

| 项 | 内容 |
|---|---|
| 当前状态 | 代码已落地；`Wms.Application` 编译通过；AI 侧专项测试通过。**真实后端运行时联调待现场执行** |
| 涉及接口 | `POST /api/wmsAiExecution/order`（header `Idempotency-Key` 或 body `idemKey`）、`GET /api/wmsAiExecution/bySuggestion?suggestionId=...` |
| 验收方法 | ① 记录 `wms_ai_execution_order` 行数；② 用同一 `Idempotency-Key` 连续 POST 两次；③ 调 `bySuggestion` 按建议 ID 读回；④ AI 侧执行器在已有工单时只回放，不再 POST；⑤ 单测覆盖读回失败 fail-closed |
| 通过标准 | 两次 POST 返回**同一工单 ID / orderNo**；数据库行数 **+0**；`bySuggestion` 返回该工单；AI 侧 `idempotent_replay=true` 且无第二次写请求；读回失败时 `status=failed` 且无写请求 |
| 证据 | 两次响应 JSON 对照、SQL `count(*)` 前后截图、pytest 输出、`git diff --check` |
| 失败处置 | 禁止把 `executionIdempotency.supported=true` 外推到 `addWave`/`issue`/`createTask` 或跨实例场景；回退为 AI 侧 trace 拦截 + 人工核对，记录缺陷单 |

> 尚未纳入通用幂等承诺：`wmsInventory.refreshTotal`（覆盖重算，非幂等空操作）、`wmsWave.addWave` / `wmsRack3D.createTask`（已有业务级去重，但未接统一 Idempotency-Key）。验收时必须分别按各自口径执行，不得混为一谈。

---

## 1. 设备实时信号（OPC UA）

| 项 | 内容 |
|---|---|
| 当前状态 | 接入框架就绪；默认 `source=unconnected`。来源只认后台显式 `source/data_source`，不靠端点字符串猜仿真 |
| 验收方法 | ① 后台配置真实 OPC UA 服务器与节点；② 调 `/api/opcUa/testConnection` 与 `/twin/device-signals`；③ 连续采集 ≥30 分钟、1 秒采样；④ 抽取 20 个关键节点与现场 PLC/HMI 人工比对，每点读 3 次 |
| 通过标准 | `connected=true` 且 `source=real`；20/20 节点 ID 与语义映射一致；数值一致率 **≥99%**；时间戳偏差 **≤2 秒**；无 >5 秒陈旧值；断线/重连后自动恢复且状态正确；接口只读，无写节点 |
| 证据 | OPC UA 配置截图、接口原始 JSON、节点映射表、PLC/HMI 比对表、断连重连日志 |
| 失败处置 | 页面保持 `未连接/仿真` 标注；不得把仿真数据当真实设备信号；缺陷单记录节点、时间、偏差值 |

---

## 2. 真实 AGV 调度

| 项 | 内容 |
|---|---|
| 当前状态 | 默认 `AGV_DISPATCH_MODE=simulation`，仿真适配器只登记命令不下发硬件；`real_http` 模式需配置 `AGV_BASE_URL`（缺地址时拒绝启动该模式）。真实适配器已具备可配路径（`AGV_PATHS`）、超时重试、业务码严格校验、`complete` 命令与 `health()` 探测；仍待现场厂商协议联调 |
| 验收方法 | ① 填厂商 `AGV_BASE_URL`、`AGV_TOKEN`，必要时改 `HttpAgvAdapter.paths`；② `GET /twin/agv/config` 确认 `mode=real_http` 且 `base_url_set=true`；③ 派发 ≥20 个 `assign/status/complete/cancel` 任务；④ 与 AGV 控制台任务号、目标点、状态逐条比对；⑤ 检查每条回执 `evidence.task_no`/`evidence.trace_id` 一致；⑥ 做一次障碍物/急停安全测试 |
| 通过标准 | 20/20 指令被 AGV 系统确认；状态回读一致率 **100%**；取消指令 **≤3 秒**生效；无重复任务号；`task_no`/`trace_id` 100% 贯穿回执、审计留痕与对账；急停后不再下发新命令；数字孪生轨迹与现场一致 |
| 证据 | `GET /twin/agv/config` 截图、指令/响应日志（含 `task_no`/`trace_id`）、AGV 控制台截图、轨迹回放录屏、急停测试记录 |
| 失败处置 | 保持 `软件仿真` 标注；不得声称已接真实 AGV；未通过安全项禁止上线自动派车 |

---

## 3. 视觉识别（拣选 / 码垛 / 盘点摄像头）

| 项 | 内容 |
|---|---|
| 当前状态 | `SampleVisionAdapter` 样例验证；**真实准确率未验证** |
| 验收方法 | 每类任务（拣选、码垛、盘点）各准备 **≥100 张**现场真实图片，覆盖正常/暗光/遮挡/反光/密集堆叠；由人工标注 ground truth；盲测，不调参 |
| 通过标准 | 任务分类准确率 **≥95%**；盘点数量完全一致率 **≥90%**；漏检率 **≤3%**、误报率 **≤3%**；单张推理 **≤2 秒**（现场硬件）；输出必须带置信度与图片时间 |
| 证据 | 样本清单与标注文件、混淆矩阵、失败样例集、模型版本/hash、推理耗时统计 |
| 失败处置 | 继续标注 `样例验证`；不得用样例准确率承诺现场效果；低于阈值时只做辅助提示，不自动确认数量 |

---

## 4. OCR 三单核对

| 项 | 内容 |
|---|---|
| 当前状态 | OCR 引擎与三单核对逻辑可用；**无真实单据样本，准确率未验证** |
| 验收方法 | 准备 ≥100 张真实单据（收货单/发货单/发票各 ≥30 张），覆盖打印、盖章、手写、折痕、拍照倾斜；逐字段人工标注单号、物料、数量、金额、日期 |
| 通过标准 | 关键字段字段级准确率 **≥98%**；金额按配置 `amount_tolerance_abs` + 百分比容差（满足任一即放行），误放行 **≤2%**；单张处理 **≤3 秒**；核对结果只提示差异，不自动写业务库 |
| 证据 | 真实样本集、字段级准确率表、差异案例清单、容差配置截图、处理耗时统计 |
| 失败处置 | 保持 `样例验证` 标注；低置信度字段必须人工复核；不得声称 OCR 已达生产准确率 |

---

## 5. ROI 收益看板

| 项 | 内容 |
|---|---|
| 当前状态 | 计算逻辑就绪；**无执行前后成对基线时收益明确为空** |
| 验收方法 | 上线前冻结 ≥4 周或 ≥200 单的业务基线；上线后取同口径、同周期数据；锁定算法参数版本；按 `execution trace` 只统计 `business_write=true` 的实际执行 |
| 通过标准 | 基线存在且可追溯；样本量 **≥200 单**；人时、行走距离、拣选耗时、缺货率四类指标均有前后对比与口径说明；仿真收益单独标注；无基线时 ROI 字段为 `null` 且给出原因 |
| 证据 | 基线导出、上线后导出、执行留痕清单、计算脚本版本、口径说明 |
| 失败处置 | 收益字段留空，不得用 0 或估算值冒充；只展示“已登记建议数/执行单数”，不展示收益金额 |
| **写库口径知情确认（本项签字）** | **须客户签字确认**：现场单账号，真实写库经 WMS 后端 API 使用服务账号令牌 `WMS_API_TOKEN` + 审批留痕；审批人姓名仅为操作人自述，不做身份可信校验、不做用户级权限校验。写库令牌统一为服务账号令牌，不使用登录令牌做用户级权限隔离。若不接受，须停止开启 `EXECUTION_MODE=api` 并重评实现 |
| **业务日切口径确认（本项签字）** | 当前系统无业务日切规则；时区归一 ≠ 业务日切。现场确认：□ 无夜班跨日归属要求，不适用　□ 有要求，另立范围并新增 `WMS_BUSINESS_DAY_CUTOFF_HOUR`（须签字后实施）。未确认前不得宣称"夜班跨日不漂移" |

---

## 6. 预测外部因子（天气 / 市场 / 促销）

| 项 | 内容 |
|---|---|
| 当前状态 | **框架已建，未接真实数据、未启用**：`app/forecast/external_factors.py` 支持 CSV / HTTP 两种数据源，字段 `promotion` / `holiday` / `weather` / `shutdown`；`config/forecast_factors.csv` 为**中性空模板（全 1.0）**，不是真实数据；ML 对照模型中外部因子默认关闭（`external_factors.enabled: false`）。**本期明确不做"真实数据接入与启用"，另立范围** |
| 验收方法 | 本期不适用（框架自检即可：代码审查 + `tests/test_forecast_ml.py`）。若客户提出启用，另立范围：数据源授权、因子初值回测校准、特征管道、回测窗口、缺失降级策略都要单独验收 |
| 通过标准 | 文档中明确标注"框架已建但未启用/不在本期范围"；算法回答不得编造天气、市场、促销因子；不得出现外部因子相关的假数值；未授权数据源不得写入 CSV |
| 证据 | 代码审查记录、`tests/test_forecast_ml.py` 输出、范围确认单、总览文档对应条目 |
| 失败处置 | 客户坚持时进入变更流程，不作为当前版本缺陷处理 |

---

## 7. 可选增强：中文专名替换校验（本期不做）

| 项 | 内容 |
|---|---|
| 当前状态 | 不做。原因：中文仓库名/专名替换误伤风险高，客户常简称、别名、同名词，自动校验会把正确回答判成幻觉 |
| 触发条件 | 出现 ≥1 个客户确认的错误样本（如“上海仓”被说成“北京仓”），或客户正式提出该场景投诉 |
| 建议实现路径 | 只从 `entity_catalog.yaml` 的仓库/实体别名白名单里取已知专名；校验“回答中的专名是否出现在工具结果或用户问题”；**不做自由文本 fuzzy 匹配**；配置默认关闭，灰度开启 |
| 再做时验收 | 100 条已知别名用例零误伤；20 条注入错误样本 100% 拦截；开启前后全量 pytest 通过；客户确认误伤率可接受 |

---

## 8. AGV 搬运调度（试点建设与验收）

| 项 | 内容 |
|---|---|
| 当前状态 | 仿真调度、MAPF、JOBASRP 可演示；真实 HTTP 适配器骨架已就绪，默认不启用。**载荷校验、站点占用、取货/到站回执尚未接真实车辆** |
| 现场怎么做 | 按交付窗口和等待时长排任务；派车前核对载荷不超过额定值、目标站点未被占用；下发带任务号的派车指令；取货与到站各回执一次；异常时取消/重试并留痕 |
| 核对依据 | 调度日志、派车单、载荷校验记录、站点占用表、取货回执、到站回执、AGV 控制台任务号 |
| 验收重点 | 示例目标：峰值完成量至少 18 托/小时、搬运任务按时率至少 95%；无重复任务号；载荷与站点占用校验 100% 通过 |
| 验收方法 | ① 连续 ≥2 小时峰值压力；② 派发 ≥20 个 assign/status/cancel 任务；③ 逐条比对调度日志与 AGV 控制台；④ 注入站点占用与超载场景各 ≥5 次；⑤ 做一次急停/取消测试 |
| 通过标准 | 峰值完成量 ≥18 托/小时（现场基线确认后生效）；按时率 ≥95%（按承诺到站时刻计算）；20/20 指令被确认；状态回读一致率 100%；取消 ≤3 秒生效；重复任务号 0；急停后不再下发新任务 |
| 证据 | 调度日志、载荷/站点校验截图、取货与到站回执、AGV 控制台截图、急停测试记录、峰值统计表 |
| 失败处置 | 保持「软件仿真」标注；不得声称已接真实 AGV；未通过安全项禁止上线自动派车 |

> 指标口径：峰值完成量 = 统计窗口内完成托数 ÷ 窗口小时数；按时率 = 承诺到站时刻前完成到站的任务数 ÷ 有承诺时刻的任务数。示例目标不是出厂承诺，需用现场基线确认。

---

## 9. 库位分配与移库

| 项 | 内容 |
|---|---|
| 当前状态 | 库位推荐、移库业务表单、AI 原生表单复用、审计留痕、事件网关已落地；**现场扫码事件接入与逐单对应证据链待联调** |
| 现场怎么做 | 分配/移库前核对库位尺寸、载荷、空闲状态、物料相容性；出发扫码一次、到达扫码一次；扫码后更新库存记录；异常时阻断并人工确认 |
| 核对依据 | 库位主数据、托盘标签、移库扫码记录、库存流水、调整审批单 |
| 验收重点 | 托盘、源库位、目标库位、库存记录能逐单对应；尺寸/载荷/空闲/相容性校验 100% 通过；出发与到达扫码完整率 100% |
| 验收方法 | ① 抽取 ≥50 单移库/上架任务；② 逐单核对托盘码、源库位、目标库位、库存流水；③ 注入尺寸超限、载荷超限、物料不相容、库位占用各 ≥5 次；④ 核对扫码时间与库存过账时间先后 |
| 通过标准 | 50/50 单逐单对应；4 类异常全部被拦截并有提示；扫码两次完整率 100%；库存过账与到达扫码时序一致；无人工改库位绕过校验 |
| 证据 | 移库单、扫码记录、库位主数据截图、库存流水、异常拦截截图、审批单 |
| 失败处置 | 未通过前只开放人工确认模式；AI 不得自动执行移库过账；异常单进审计建议等待人工审批 |

---

## 10. 循环盘点

| 项 | 内容 |
|---|---|
| 当前状态 | AI 可触发「开始盘点」「录入实盘」并复用原生表单；**风险频次、盲盘、独立复盘、交易时点追溯需现场流程落地** |
| 现场怎么做 | 按风险安排频次（ABC、临期、差异历史、高价值）；先盲盘，录入实盘数量；发现差异后由另一人独立复盘；查交易时点；差异经审批后调整库存 |
| 核对依据 | 盘点单、盲盘记录、复盘记录、库存流水时点、调整审批单 |
| 验收重点 | 示例目标：盘点行准确率至少 99%，按完全相符行数 ÷ 已盘点行数计算；差异复盘率 100%；调整必须有审批 |
| 验收方法 | ① 覆盖 ≥500 个盘点行、≥3 个库区；② 盲盘后独立复盘；③ 抽取差异行核对交易时点；④ 核对调整审批与库存过账 |
| 通过标准 | 盘点行准确率 ≥99%（现场基线确认后生效）；差异行 100% 复盘；调整审批率 100%；库存流水时点可解释差异原因；无未审批调整 |
| 证据 | 盘点单、盲盘录入截图、复盘记录、交易时点流水、调整审批单、准确率统计表 |
| 失败处置 | 低于阈值时扩大抽盘范围并暂停自动调整；差异原因未查明前不得过账 |

> 指标口径：盘点行准确率 = 完全相符行数 ÷ 已盘点行数。盲盘数量不得在盘点前透露给盘点人。

---

## 11. 系统对账与异常处理

| 项 | 内容 |
|---|---|
| 当前状态 | 执行幂等、审计留痕、按建议查单已落地；**统一 task_no/trace_id 贯穿 ERP、WMS、调度日志、车辆回执仍需现场对接** |
| 现场怎么做 | 用任务号关联业务单据、车辆回执和库存过账；逐单核查中断与重复回执；异常追到实物位置和最后确认节点；补记时避免重复过账 |
| 核对依据 | ERP 单据、WMS 库存流水、调度事件日志、车辆回执、AI 审计留痕、执行幂等记录 |
| 验收重点 | 任务号关联完整率 100%；中断/重复回执可定位到实物位置与最后确认节点；补记幂等，重复回执零重复过账 |
| 验收方法 | ① 注入中断、重复回执、超时、状态冲突各 ≥10 次；② 用同一 task_no 逐系统查证；③ 重复 POST 同一 Idempotency-Key；④ 核查补记后库存流水只增加一次 |
| 通过标准 | 100% 异常单有关联 task_no；异常可定位到实物位置与最后确认节点；重复回执不产生第二次过账；补记后库存流水唯一；审计留痕与业务单据一致 |
| 证据 | task_no 关联表、ERP/WMS/调度日志截图、重复回执测试记录、幂等响应对照、库存流水截图 |
| 失败处置 | 关联缺失时暂停自动补记；转人工对账并登记缺陷单；不得用估算值填补缺失流水 |

---

## 12. 上线与回退

| 项 | 内容 |
|---|---|
| 当前状态 | 本 checklist 已覆盖主要硬边界；**单一场景联调记录、安全验收、培训、回退演练记录待现场补齐** |
| 现场怎么做 | 在单一场景完成联调；确认安全、培训和回退演练后再提交上线评审；回退前核实在途托盘、未结任务和库存状态 |
| 核对依据 | 联调记录、安全验收记录、培训签到/考核、回退演练记录、上线评审纪要 |
| 验收重点 | 回退前在途托盘、未结任务、库存状态三项核实率 100%；回退后库存与实物一致；无悬挂未结任务 |
| 验收方法 | ① 选单一场景做完整联调；② 做一次安全验收与一次人员培训；③ 执行一次回退演练；④ 回退前逐项核对在途托盘/未结任务/库存；⑤ 回退后复盘库存与实物 |
| 通过标准 | 联调记录完整；安全项全部通过；培训覆盖率 100%；回退演练在约定时间内完成；回退前后库存一致；无悬挂任务 |
| 证据 | 联调日报、安全验收表、培训签到、回退演练记录、库存复盘表、上线评审纪要 |
| 失败处置 | 任一前置记录缺失则不上线；回退失败时冻结自动任务，保留现场人工处置通道 |

---

## 13. 指标口径与证据字段（PPT 可直接引用）

| 指标 | 口径 | 数据来源 | 注意事项 |
|---|---|---|---|
| 峰值完成量 | 统计窗口内完成托数 ÷ 窗口小时数 | 调度回执、AGV 控制台 | 窗口 ≥1 小时；示例 18 托/小时需现场基线确认 |
| 搬运任务按时率 | 承诺到站时刻前完成到站的任务数 ÷ 有承诺时刻的任务数 | 派车单、到站回执 | 承诺时刻必须可追溯；不得用实际时刻倒推 |
| 盘点行准确率 | 完全相符行数 ÷ 已盘点行数 | 盘点单、盲盘记录、复盘记录 | 盲盘数量不得提前透露；差异行必须复盘 |
| 库位逐单对应率 | 托盘/源库位/目标库位/库存记录四项一致的单数 ÷ 抽检单数 | 移库单、扫码记录、库存流水 | 抽检 ≥50 单 |
| 异常定位完整率 | 能追到实物位置与最后确认节点的异常单数 ÷ 异常单总数 | 调度日志、车辆回执、库存流水 | 中断/重复回执必测 |

**建议证据字段（验收材料口径，当前未改业务表结构）：**

`task_no`、`trace_id`、`scan_type`、`scan_time`、`pallet_code`、`source_location`、`target_location`、`load_kg`、`station_occupied`、`receipt_type`、`count_blind_qty`、`count_recheck_qty`、`adjustment_approval_no`、`rollback_check_id`。

> 这些字段是验收证据要求，不代表当前数据库已存在。若客户要求落库，需单独确认表结构、迁移和权限方案后再改。

---

## 14. 第 38/39 轮 P0/P1/P2/P3 代码侧闭环现场验收项

| 项 | 验收内容 | 验收接口 / 方法 | 通过标准 | 失败处置 |
|---|---|---|---|---|
| 14.1 | 立库垂直代价与物理约束标定（P0-2/P0-3/P3-14） | 按 `config/calibration.yaml` SOP 测量并 `POST /calibration` 落库；`GET /calibration` 核对；用真实波次验证 `suggest_waves` 物理诊断 | ≥20 条真实任务回放，仿真/实际完工时间平均绝对误差 ≤30% 且无单项 >100%；未标定时 `blocking=true` 且不得进建议中心白名单 | 保持 `asrs_uncalibrated_policy=fail_closed`，不得用假设值放行 |
| 14.2 | 审批合规口径（P0-4） | `GET /security/acl` + 审批日志 | 明确 `approval_identity_trust=unverified_claimed_only`；客户签字接受单账号知情记录，或走后端多账号升级 | 有合规审计要求时禁止开启 api 真实写库 |
| 14.3 | 异常统计基线校准（P2-8） | `python scripts/calibrate_anomaly_thresholds.py` + 真实任务耗时 | `rolling` 基线 ≥30 样本，`severity_basis` 披露阈值来源 | 保持保守绝对值阈值并人工复核 |
| 14.4 | 过期建议闭环（P3-10） | `POST /suggestions/sweep` 触发过期巡检；对过期建议调 `/approve` | 过期建议 `reject_reason` 带 `[已过期·需重新生成]`、`display=mark_red`、`hide_from_confirm=true`；审批返回 409 `SUGGESTION_EXPIRED`，引导重新提问 | 不自动重放旧参数，禁止绕过人工确认 |
| 14.5 | 回滚能力矩阵（P3-11） | `GET /suggestions/{id}/rollback-capability` | 无快照/含新建行时 `strategy=manual_only`；仅快照 existed=true 时允许 `snapshot_update`；不宣称有反向 API | 无快照时走人工冲销，禁止猜测性补偿 |
| 14.6 | 审批重试上限与退避（P3-12） | `FAILED` 后连续调用 `/retry` | 第 4 次返回 409 `RETRY_EXHAUSTED` 转人工；退避期内同样拒绝 | 人工核查业务结果与后端故障，勿重复下发 |
| 14.7 | OCR 人工降级（P3-13） | 上传损坏图片调用 `/ocr/reconcile` 带 `manual_fallback=true` | 返回 200 `OCR_MANUAL_ENTRY_REQUIRED` + 三单 `text` 录入模板，`business_write=false`；人工录入文本后可重跑三单核对 | 禁止在 OCR 未成功时自动写库 |
| 14.8 | SSE 错误帧与指标字典（P3-5/P3-8） | `/chat/stream` 注入故障；`GET /metrics/catalog` 与 `/metrics/summary` | SSE 发 `event: error` 标准帧 `{code,message,recoverable}` 不断流；指标字典含四层防幻觉、注入嫌疑、工具延迟、审批耗时 | 前端按帧处理，不把断流当成功 |
| 14.9 | A/B 回测统计显著性（P3-15） | `GET /analytics/roi/ab-significance` | 按 `(metric, source)` 分组，仿真与真实执行不混算；样本 <min_samples 时 `statistical_conclusion_allowed=false`，不宣称显著 | 累计 ≥30 对真实执行基线后再给正式结论 |
| 14.10 | 启动配置与执行器端点门禁（P3-6/P1-8） | 启动服务 + `python scripts/check_executor_endpoints.py` | 21 份配置 `errors=0`；端点分类门禁 `ok=true`；新增写端点未登记 `ALLOWED_EXECUTION_CONTRACT_REFS` 时 fail-fast | 禁止放行未分类写端点 |
| 14.11 | 写去重多实例与后端幂等门禁（P0-C / C-4 现场提醒） | 同建议并发在 A/B 实例提交；重启后重放；api 模式设 `api.execution_requires_backend_idempotency=true` 后触发 `addWave/issue/createTask` | 审计库 `ai_executor_dedup` 命中后拒绝重复下发；未登记后端 `Idempotency-Key` 的端点 fail-closed 拒绝写库 | **部署顺序警示**：门禁开启后若后端尚未给 `addWave`/`issue`/`createTask` 加唯一键，会出现「审批已通过但执行被门禁拒绝」——这是设计而非 bug。必须先确认后端唯一键就绪再开启；否则显式保持 `false` 并由客户签字接受多实例重复下发风险，不得用本地内存去重冒充多实例保护 |
| 14.12 | 标定 DB 真源与统计功效（P3-B/P3-C） | 多实例分别 `GET /calibration`；对少量真实执行基线调 `GET /analytics/roi/ab-significance` | 所有实例读到同一 `ai_calibration` 真源（`data_source=audit_db`）；样本 <min_samples 时输出 `insufficient_power` 且 `statistical_conclusion_allowed=false` | 不允许各实例各自读本地 YAML 造成口径漂移；小样本不得宣称 A/B 显著 |
| 14.13 | 物理约束阻断可见性与保守缺层号口径（C-1/N-3） | 立库未标定/超限时提问生成波次；已标定 `asrs_3d` 下构造缺层号库位 | 响应 `blocking_excluded` 明确列出被排除波次号、`reason` 与「不是 0 条建议」提示；`collect_warnings` 汇总工具层 blocking 告警；缺层号库位默认 `fail_closed` 排除而非按 0 层乐观近似 | 不得让用户只看到「少一条建议」而无原因；未补主数据前不得按最优层推荐缺层号库位 |
| 14.14 | 阻断链路前端可见闭环（E-1） | 复现 14.13 阻断场景，查看 `Web/src/views/wms/aiCopilot/index.vue` 对话气泡 | 气泡内红色「已阻断的波次」块显示波次号、原因与「不是 0 条建议」提示；「按此原因重新提问」填入可编辑草稿，输入框保持可用 | 不允许只透传接口字段而前端不渲染 |
| 14.15 | 注入模式清单、双向对抗与现场告警（E-2/P1-B） | `python scripts/llm_eval.py`；生产观察 `intent_injection_suspected / chat 请求总数` | 8 类攻击映射见《注入模式清单.md》与 `config/injection_patterns.yaml`（每类 ≥3 同义变形）；注入拦截 30/30、正常问法误报 0/30（≤5%）；滚动 1 小时占比 >2% 告警、>5% 判定误报异常并收紧 `_INJECTION_PATTERNS`；现场前 30 天可显式 `injection_policy: observe` 仅告警不拒答，第 31 天回切 `block` | 不得只看拦截率不看误报率；观察期不得常态化；误拦出现时全量重跑对抗集 |
| 14.16 | 第 39→40 轮三态配置升级与热路径去噪（E-3/P1-C） | 按 `config/calibration.yaml::sop.upgrade_from_round39` 检查 `slotting/reslot` 的 `distance_calibrated`；连续调用 `suggest_locations` 10 次 | 旧 `distance_calibrated: false` 已删除或改 `null`（真实 1.0/1.0 改 `true`）；启动配置校验每次全量告警，热路径 `asrs_distance_guard` 按参数签名**仅告警 1 次**并始终携带 `upgrade_warning` 字段，不刷屏 | 不删旧键则 `asrs_3d` 永远 fail_closed；不得用重复告警淹没真实告警 |
| 14.17 | 层号方向约定、配置层与热加载 SOP（D-1/P2-A/P2-B） | 核对主数据层号方向；必要时改 `config/algorithm_params.yaml` 的 `slotting`/`reslot` 的 `layer_direction: lower_is_farther` | 配置键 `layer_direction` 位于静态 YAML 且由 `load_algorithm_params()` 按 `mtime_ns+size` **热加载，无需重启 AI 服务**；默认 `higher_is_farther`；`asrs_layer_direction`/`asrs_worst_layer`/`asrs_layer_cost` 是 `params.py` 的**策略函数**（按访问代价更大方向取 max/min 并归一代价级数），不是数值配置键；反向编号须签字 | 方向配反会把最高层误判为地面层；禁止把 `asrs_worst_layer` 误当硬编码层号 |
| 14.18 | 物料命名规范、家族前缀与匹配优先级（D-3/P2-C/P2-D） | 核对客户物料命名规范「编码在前/在后」；分别搜 `AB`、精确 `SKU-1` | 默认编码在前：`name_match_suffix=false`、`max_contains_matches=2`、`max_family_prefix_matches=5`；优先级=精确 > 编码全词/前缀 > 名称全词/词首 > (可选)后缀，中间子串不匹配；纯编码前缀家族命中 ≤5 返回 `family_prefix` 多条预测不打断；混合/后缀歧义输出 `ambiguous` + `matched_codes` + 命中编码；精确 `SKU-1` 不并入 `SKU-10`；编码在后者须业务签字后开启后缀 | 不得默认开启后缀匹配造成「物料-AB」误命中；不得把家族前缀搜索误判为歧义 |
| 14.19 | 前端 CI 门禁与阻断渲染 smoke（P1-A/P3-B/Q-1/N-1/Q-3） | CI 执行 `node scripts/frontend-gate.mjs --ci --base "$BASE_REF" --full-report` + `node scripts/frontend-gate-selfcheck.mjs`（PR=`origin/<base_ref>`、push=`HEAD~1`）；本地执行 `node scripts/smoke-blocking-excluded.mjs` | 已锁 `typescript@~6.0.3`，ESLint 恢复真实执行，按 HEAD 基线仅阻断**新增 lint error**（存量 21 error/9 warning 如实报告，登记《前端技术债清单.md》FE-DEBT-1，到期 2027-03-23）；范围化 tsc 阻断新增类型错误；**门禁范围仅 PR/push 已提交改动，不扫工作区 WIP / 未跟踪文件**；若未来再出现 `ESLINT=SKIPPED` 则显式 `lint_clean=false` + WARNING + 容忍期，超期阻断；smoke 以模板 AST 定位阻断块并 fail-closed（提取失败即失败，禁止假绿），断言红色块、波次号、原因、notice 与追问按钮触发 | 不得把 SKIPPED 表述为「lint 干净」；不得扫 WIP 打断开发；不得让 smoke 提取失败静默通过 |
| 14.20 | 旧版升级告警一次性缓存签名（Q-2） | 构造 `distance_calibrated: false` + 两系数，连续调用 10 次 `suggest_locations`，再改系数或 `layer_direction` 后复调 | 签名为三元组 `(vertical_weight, layer_height_units, layer_direction)`，模块级进程缓存；10 次调用仅 1 次进 `warnings`/logger（改配置重告警、改业务库位集合不重告警），每次仍返回结构化 `upgrade_warning`；启动校验每次全量输出 | 不得用「是否配置」做签名导致改配置不提醒，也不得把库位集合纳入签名造成刷屏 |
| 14.21 | G-5 可复现抽样与门禁字段机器校验（N-2 / 第 43 轮，C-3 / 第 44 轮，C-1 / 第 46 轮） | 审阅 G-5 抽样日志并运行 `python scripts/verify_g5_sampling.py --candidate candidate_pool.json --log sampling_log.json --report g5_sampling_verify.json`，签字前运行 `python scripts/attest_g5_to_release_gate.py --report ... --sampling-log ... --apply`；调用 `GET /release-gate` | 候选池导出后现场 CSPRNG 生成并冻结 salt（`--emit-salt`），按 `SHA-256(salt + "\|" + log_id)` 十六进制小写摘要字典序升序分层取 ≥70 一般 + ≥30 含注入高频词，复算须 `ok=true`；`<60s` 短间隔提示为 **informational 警示字段**（报告含 `informational_fields_schema` 与 `short_interval_is_blocking=false`，仅 `<60s` 时附加 `recheck_advised=true` 与 `short_interval_warning`），不阻断、不影响 `ok`，且 `GET /release-gate` 响应带出 `g5_recheck_advised` 与 `g5_short_interval_warning`（本地无可读报告时为 `null`）供签字人查看；第 48 轮 B-3 明确「看到建议」与「完成复核」的凭据分界：`signed_by` 的签字语义包含「若 `g5_recheck_advised=true`，我已阅读警示并完成独立复核」，签字人须填写 `g5_independent_recheck_by`（独立复核人姓名，attest 禁止回填），`GET /release-gate` 带出 `g5_independent_recheck_by` / `g5_recheck_acknowledged` / `g5_recheck_warning`，未填时持续警告但仍不阻断 `release_allowed`；人工挑选须标 `expert_selected` 且不得推断总体误拦率、G-5 不得判通过；`GET /release-gate` 对 `status=SIGNED` 但 `signed_by`/`signed_at`/`evidence_ref` 任一为空、或 G-5 `evidence_ref` 未同时指向抽样日志与 `g5_sampling_verify.json(ok=true)`、`g5_sampling_method!="reproducible_hash"`、`g5_verify_ok!=true`（本地报告可读时复核 `ok=true` 与 `SHA-256`）的门禁一律计入 `blockers` | 「专家说随机」不可验证；只校验 status 或指向任意备忘录会被手改字段绕过 |
| 14.22 | 启动配置真实口径与上市门禁可查（P3-A/P3-C） | `python scripts/check_startup_configs.py`；`GET /release-gate` | 21 份配置真实启动口径 `errors=0`、按非巡检实体提示输出 `warnings`（无参脚本口径跳过上下文检查，不得再宣称 `warnings=0`）；`/release-gate` 按 G-1~G-5 逐条签字证据实时返回 `release_allowed` 与 `blockers` | 未签齐时 `release_allowed` 恒为 false；不得用无参口径掩盖启动告警 |
| 14.25 | 第 50 轮 AUTO 元策略与最优差距对照（1.2 / 建议 A） | `python -m pytest -q tests/test_round50_review_fixes.py`；调用 `suggest_waves(strategy="AUTO")` 观察 `meta.auto_vs_best_alternative` | `compare_wave_strategies()` 在 `AUTO/SKU/PRIORITY` 中按同批 `wave_objective` 在线选优，`meta.selected_strategy` 与 `auto_vs_best_alternative` 完整输出 `auto_score`/`best_score`/`auto_is_best`/`weight_calibrated=false`；文案明确「AUTO 是稳健元策略/默认，不是业务成本最优」 | 权重未业务标定前不得宣称 AUTO 业务成本最优；对照仅作人工确认参考 |
| 14.26 | 第 50 轮前端决策护栏强制降级与假设展示（1.1 / 1.4 / 建议 B） | `node scripts/smoke-decision-guard.mjs`；`node scripts/smoke-blocking-excluded.mjs`；`Web` 下 `node scripts/frontend-gate-selfcheck.mjs` | `decisionGuard` 从真实 `tool_calls` 派生并渲染：`decision_usable=false`/`unpredicted=true` 强制降级（不得以点预测作为补货依据）、`interval_display_policy=hide_when_decision_unusable` 默认隐藏区间提示（`intervalNotice`）、`model_assumptions` 免责声明、`auto_vs_best_alternative` 未校准提示；**`weight_calibrated=false 必须与 auto_is_best 同时展示`**，并展示 `candidates_evaluated` / `未评估 CATEGORY`；阻断红块含「按此原因重新提问」与「标定引导 SOP」双闭环按钮；`SMOKE_DECISION_GUARD=PASS`、`SMOKE_BLOCKING_EXCLUDED=PASS` | 不得靠 LLM 文本或文档约束替代结构化护栏；标定引导须串联 `POST /calibration` 与 G-3 ≥20 条回放 |
| 14.27 | 第 50 轮中文专名对抗集与口径契约 CI（4.5 / 建议 C/D） | `python scripts/llm_eval.py --write`；`python scripts/check_algorithm_contract.py --check` | `has_hallucinated_warehouse_binding` 存在于 `render.py:400` 并在 `orchestrator.py`/API 接线；`中文专名_` 20 条对抗用例（10 正 + 10 不误伤），对抗集 66/66 PASS（注入 30/30 拦截 + 0/30 误报）；`algorithm_contract.yaml` 与参数/源码/总览锚点一致，`[algorithm-contract] PASS` | 代码侧 66/66 不替代 G-5 现场 ≥100 条真实问法灰度；改 MAPE 阈值/score 公式/fail-closed 条件未同步契约即 CI 失败 |
| 14.28 | 第 50 轮库位主数据质量先验与区间模式对比（4.2 / 4.4 / 4.6） | `suggest_locations`/`suggest_reslot` 巡检 meta；`python scripts/compare_interval_modes.py` | `asrs_3d` 缺层号输出「X/Y 个库位（P%）缺 `layer_no`，将被排除」；旧 `distance_calibrated:false` 升级为必做项（SOP 见 `config/calibration.yaml`）；本地样例 `residual` 覆盖 100%/宽度 3.05×/pinball 0.1748 优于固定包络 66.7%/19.2×/1.1249，但点零宽基准 0.117，区间决策信息量有限 | 不得按 0 层乐观近似；不得把本地区间对比当现场精度承诺 |
| 14.24 | 第 49 轮契约字段、fail-closed 与契约漂移 CI 核验（1.1/2.1/2.4/2.5/3.5/3.10/4/1.4） | `python scripts/generate_contract_clients.py --check`；`python -m pytest -q tests/test_round49_review_fixes.py`；部署检查 `AI_API_TOKENS` 与 `config/execution*.yaml` | 预测逐行 `confidence`/`decision_usable`/`unpredicted` 结构化契约生效（降级/低置信/无标签一律 `decision_usable=false`，留出覆盖缺口显式 `unpredicted=true`）；人力空样本 `data_status=insufficient_data` + `suggested_headcount=null`；手调权重 `weight_calibration.calibrated=false` 随 meta 输出；契约 JSON 与前端常量/接口总览逐字节一致，未 sync 即 CI 失败；`urgent=true` 事件绕过冷却且普通事件入队不丢；仓库白名单空=启动拒绝/403；api 模式 postcheck 缺失=启动拒绝/写前拒绝；仿真输出 `model_assumptions`（`no_lift`/`multi_layer_mapf=false`/站台排队/标定状态/免责声明） | 不得把 `decision_usable` 留成文档约束；不得把空白名单或 `postcheck=unverified` 当成可执行成功；不得把仿真相对估算当现场完工承诺 |
| 14.23 | 前端门禁 fail-closed 与技术债到期自动阻断（C-1/C-2/N-1/N-2/N-3 / 第 44 轮，C-3/C-4/N-1~N-3 / 第 45 轮，C-2~C-5/N-1/N-2 / 第 46 轮，C-2/N-1 / 第 47 轮，B-1/B-2 / 第 48 轮） | CI 执行 `node scripts/frontend-gate.mjs --ci --base "$BASE_REF" --full-report` 与 `node scripts/frontend-gate-selfcheck.mjs`（17 项逐名自检：**espree AST 正向 env 白名单 + 8 条静态诱导探针 + 6 条 eval-like 动态逃逸禁令探针 + 毒化 env 行为测试**、到期后强制全量 TSC 不依赖 `--full-report`、SKIPPED 仅工具链兼容异常触发且配置/解析器错误与正则重叠场景一律 `ESLINT=FAIL`）（逐项打印 17 个 `[PASS]/[FAIL] selfcheck_*`） | 缺 `--base` / `--base ""` / 缺值、ref 不存在、merge-base 失败或 root commit 无父均 `FAIL_CLOSED` 退出非 0；PR 显式 `git fetch` 基线分支并检查退出码（区分「git fetch 失败」与「基线 ref 不存在」）+ `git rev-parse --verify` 断言且 `fetch-depth: 0`；FE-DEBT-1 到期日 `2027-03-23` 硬编码于 `frontend-gate-lib.mjs`（不读 config、env 正向白名单仅 `GITHUB_ACTIONS`、毒化 env 行为测试），前 30 天预警、到期日（含）前 `ESLINT=SKIPPED` 仅警告、`FULL_TSC=REPORT_ONLY`，到期次日 `FULL_TSC=BLOCKED` 报告+阻断（即使漏传 `--full-report` 仍强制全量 TSC；当前报错数为 0 即解锁）；实测 ESLint 21/9（改动范围）与 TS 77 处 = 49 个唯一签名 + 28 处同签名位置（TS 6 与 TS 7 完全一致）为两个独立集合；第 48 轮 B-1 用 `scanDynamicEscapes` 补齐 AST 对 `eval`/`Function`/`Reflect`/`constructor`/动态 `import()` 的结构性盲区（门禁脚本命中集合必须为 `∅`），B-2 明确 `CONFIG_BREAKAGE_PATTERNS` 与工具链兼容正则重叠时故意优先配置破坏→`FAIL` 立即阻断，容忍期只覆盖纯兼容异常 | 修复过的「CI 零检查」与「无限期容忍」不得悄悄回潮；不得把锁 TS 6 当成类型债清偿；不得把 77 处误读为 77 个独立修复任务 |

| 14.29 | 第 51 轮闭环回写字段契约与手工补录（P0-1） | `python scripts/import_closure_feedback.py --ddl` / `--input <csv\|jsonl> --check` / `--readiness`；按 `config/closure_feedback_schema.yaml` 在审计库建 `ai_closure_feedback` 表 | `actual_completion_time`/`actual_pick_path`/`actual_stockout` 字段、类型、必填、回写时机、幂等键 `feedback_key` 与 DDL 一致；手工补录须 `verified_by`，未知字段/缺必填/负值/起止倒置一律拒收；重复导入按 `feedback_key` 去重；`--readiness` 输出覆盖度与 `calibration_ready`，同类匹配样本 <20 时恒为 `false` | **诚实边界**：`status=schema_defined_only`、`auto_pipeline_built=false`；真实自动回写管道仍待 WMS 后端事件建设，禁止用建议值/仿真值反填 `actual_*` |
| 14.30 | 第 51 轮 Agent 质量评估集进 CI（P0-2） | CI 执行 `python scripts/agent_quality_eval.py`；`docs/Agent质量评估报告.md`；`python scripts/llm_eval.py --write` | 工具调用成功率 ≥0.95、负向拒绝率 1.0、多轮完成率 ≥0.90、幻觉护栏漏检率 0、注入漏拒率 0、正常问法误拒率 ≤0.05；7 项指标每项样本量 ≥30（33/32/30/33/33/30/30）；`offline_deterministic=true` / `live_llm_measured=false` / `stub_adapter=true` 如实披露；**报告须含「stub 模式 PASS 是框架自检，不是质量度量」** | 离线确定性门禁不替代 G-5 现场 ≥100 条真实问法灰度，也不替代真实 LLM 端到端质量评测；`live_llm_measured=true` 时自动切 `live_llm_thresholds` |
| 14.31 | 第 51 轮 CATEGORY 排除与区间展示策略（§3.2/§3.3/§3.6） | `python scripts/check_algorithm_contract.py --check`；`suggest_waves(strategy="AUTO")` 的 `meta.auto_vs_best_alternative`；`scripts/compare_interval_modes.py` | `candidates_evaluated=["AUTO","SKU","PRIORITY"]` 与 `excluded_candidates` 显式披露 CATEGORY 排除原因（合成压测 150/300 单显著劣化，保留手选）及 `exclusion_provisional=true`；`interval_display_policy=hide_when_decision_unusable` 且前端 `intervalNotice` 渲染；区间对比脚本输出 `sample_size` / `not_generalizable=true` / `statistical_significance=insufficient_power`（train 121 / holdout 11 / 3 个可评估 SKU），不得外推为普遍结论 | 不得把 CATEGORY 排除做成隐性决策或生产定论（现场 ≥8 周真实回测后必须复核）；不得在 `decision_usable=false` 时用区间作补货依据 |
| 14.32 | 第 51 轮缺层号 high severity 阈值（§3.4） | `suggest_locations`/`suggest_reslot` 巡检 meta；`python scripts/check_algorithm_contract.py --check` | `master_data.missing_layer_high_severity_pct=20.0`；缺层号比例 >20% 时 `missing_layer_quality.severity=high` 且文案含「与 blocking 同级：建议先补齐层号主数据，不要开启 asrs_3d」；≤20% 为 `warning`；输出须带 `threshold_source=expert_guess`、`threshold_calibrated=false` 与「阈值未校准」提示 | 主数据大量缺层号时不得只给普通巡检提示而放任建议数骤减为 0；20% 阈值未经现场标定不得当作定论 |
| 14.33 | 第 51 轮仓库白名单批量迁移 SOP（§3.5） | `python scripts/migrate_warehouse_allowlist.py --check [--adapter] [--export-warehouses ...] [--emit-template ...]`；启动校验 | 从现有令牌 `warehouses` 并集或 `--adapter` 读取 WMS 仓库主数据导出仓码清单，生成 `AI_API_TOKENS` 模板后**按令牌最小授权范围人工裁剪**；空 `warehouses` 仍 fail-closed，无 `allow_all_warehouses` 开关 | 不得把全仓模板直接当作最小权限上线；仓码未核清前保持 `EXECUTION_MODE=audit_only` |
| 14.34 | 第 52 轮 schema 消费防漂移门禁（§3.1） | `python scripts/check_closure_feedback_contract.py --check`；`python scripts/import_closure_feedback.py --readiness [--out data/closure_feedback.jsonl]`；CI 日志 | `YAML 字段集 = 消费代码期望字段集`（逐字段合法/非法探测）+ `closure_feedback_contract_lock.json` 指纹一致 + DDL 列覆盖 `common_fields` 与修正字段；`feedback_key()` 从 `storage.idempotency_key_fields` 动态读取；`--readiness` 输出 `normalization_summary` / `suspected_duplicates` / `coverage.calibration_ready` | 自动事件管道未建，`--readiness` 只消费手工补录/已落盘数据；契约升版须评审并同步 `--update-lock` |
| 14.35 | 第 52 轮 `feedback_key` 修正语义与疑似重复告警（§3.2） | `python scripts/import_closure_feedback.py --input <csv\|jsonl> --check [--strict-duplicates]`；审计库 `ai_closure_feedback` | `correction_of` 须为 32 位 hex 且同时填 `correction_reason`、指向已存在 `feedback_key`（悬空引用拒收），被修正旧记录标 `superseded` 且不计入有效样本；同 `record_id` 多 key 与近似 `record_id` 输出 `suspected_duplicates` 告警，`--strict-duplicates` 可阻断；DDL 含 `correction_of` / `correction_reason` / `idx_correction_of` | 疑似重复仅告警不等于已修正；现场须人工核对后以 `correction_of` 提交修正，禁止直接新增孤儿记录 |
| 14.36 | 第 52 轮 Agent 质量评估样本量与诚实标注（§3.3；第 53 轮 §3.5 补分子分母；第 54 轮 §3.1/§3.2 拆表与演进披露） | `python scripts/agent_quality_eval.py`；`docs/Agent质量评估报告.md`；CI 日志 | 7 项指标每项样本量 ≥30，`sample_size_gate` 全真；报告按指标方向拆两张表：前 3 项比率型「达标数/样本量」`33/33`、`32/32`、`30/30`，后 4 项异常计数型「异常数/样本量」`0/33`、`0/33`、`0/30`、`0/30`（**0 表示 0 次漏检/误报/误拒，是达标不是全失败**），附读表说明；负向拒绝率演进 `3 → 32`（第 52 轮剔除 6 条软 clamp 伪负例后按 5 类真实硬拒绝路径重建 32 条，非 `3+6=9`），报告列 5 类分类计数合计=32；`honesty.pass_meaning=framework_self_check_not_quality_measurement`、`stub_pass_is_not_quality_measurement=true`；`live_llm_thresholds` 分档存在且 `live_llm_measured=false` | 样本量 ≥30 是必要条件而非统计充分条件；stub 模式 PASS 是框架自检，真实 LLM 质量评估仍待 G-5 |
| 14.37 | 第 52 轮统计功效与暂定排除口径（§3.4/§3.6，第 53 轮 §3.4 补阈值来源） | `python scripts/compare_interval_modes.py`；`python scripts/check_algorithm_contract.py --check`；`node scripts/smoke-decision-guard.mjs` | 区间对比输出 `statistical_significance=insufficient_power` / `power_status=insufficient_power` / `statistical_conclusion_allowed=false` / `min_holdout_samples=30` / `min_holdout_samples_source=statistical_rule_of_thumb` / `min_holdout_samples_calibrated=false`；`algorithm_contract.yaml::statistical_thresholds` 与 `agent_quality_eval.yaml::threshold_provenance` 对齐；`auto_meta_exclusion` 含 `exclusion_basis=synthetic_stress_test`、`confidence=low`、`exclusion_provisional=true` 与现场 ≥8 周复核条件，前端同屏展示暂定排除 | 不得宣称 residual 显著优于固定包络；不得把 CATEGORY 合成数据排除或 n≥30 经验法则当已标定结论 |
| 14.38 | 第 53 轮 `calibration_ready` 消费者与标定前检查（§3.2；第 54 轮 §3.3/§3.5 补 5 态优先级、legacy 双口径与可执行 SOP） | `python scripts/import_closure_feedback.py --readiness --out data/closure_feedback.jsonl --report data/closure_feedback_readiness.json`；**下文 14.4.2 六步人工评审 SOP** | `--readiness` 输出单值 `next_action.action`（5 态枚举按 `priority=1..5` 取首个命中，组合压制态列于 `suppressed_actions`）、`consumer=checklist_14_38_manual_calibration_gate`、`automatic_calibration_trigger=false`、`effective_samples_including_legacy` / `effective_samples_excluding_legacy`（已剔除 `superseded`）与每个消费者 `remaining_samples`；**仅在 `coverage.all_calibration_ready=true` 且 `next_action.action=ready_for_manual_calibration_review` 时，按 14.4.2 六步人工评审并归档 readiness 报告与签字证据**，不得自动改 `weight_calibrated=true` | `auto_pipeline_built=false`，无自动标定触发；不得用建议值/仿真值补齐样本；`superseded` 修正常导致有效样本回退，须重新核对门槛；读数不明或 5 态优先级未核不得进入评审 |
| 14.39 | 第 53 轮 schema 向后兼容、线性修正链与笔误规则（§3.1/§3.3/§3.6；第 54 轮 §3.4/§3.5 补归一化规则与 legacy 交互） | `python scripts/check_closure_feedback_contract.py --check`；`python scripts/import_closure_feedback.py --readiness [--out ...]` / `--input <csv\|jsonl> --check [--strict-duplicates]` | schema `1.2.0` 对 `1.0.0`/`1.1.0` 已落盘数据可读并逐行标 `deprecated_schema=true`，按当前 1.2.0 字段/质量/去重/修正链规则二次校验通过后**计入** `effective_valid_samples`（同时输出含/不含 legacy 双口径），`--readiness` 输出 `legacy_schema.count` 与 `next_action=migrate_legacy_schema_records`，未知版本/幂等键漂移 fail-closed；`correction_of` 只允许线性指向当前未 `superseded` 的最新版本，分叉/成环/指向历史旧版本一律拒收；`suspected_duplicates` 输出 `reason`（`same_record_id_key_variants` / `numeric_prefix_normalized`）与三步归一化规则（小写去非字母数字 → 数字段去前导零 → `edit_distance_max=0` 精确相等），并披露 `outbound-001/01/1` 同键碰撞须人工确认批次真伪、`SKU-A1 vs SKU-A2` 因归一化后不同且不靠编辑距离兜底故不误报 | 旧版数据可读不等于已迁移；归一化同键不等于已确认笔误，疑似重复仅告警，须人工核对后以 `correction_of` 提交修正 |
| 14.40 | 第 54 轮部署产物新鲜度门禁（§3.6） | `python scripts/check_deployment_freshness.py` | 用 zip 中央目录 CRC32 + file_size 比对 44 个部署关键文件（含 `app/main.py` 主入口、执行器、状态机、算法/仿真核心、世界模型契约、契约/门禁/核心文档/前端护栏）；`package_contains_current_code=true` 且 `matching_files=checked_files`（当前 44 项）方可直接用一键包部署；存在 `missing_in_package` 或 `stale_files` 时必须重新打包或部署后逐文件同步，输出 `next_action=rebuild_release_package_before_deployment_or_sync_files_after_deploy` | 按用户要求第 51–54 轮及第 63–65 轮（当前第 65 轮，代码已提交 `6e5c73b` 并推送至 `mygithub/master`，仓库 `public`）未重新打包；现有一键包 `WMS-AI-AllInOne-20261226.zip` 实测一致 33/44、缺失 2（`app/twin/world_model.py`、`config/world_model_contract.yaml`）、过期 9（含 `config/execution.yaml` 第 65 轮错层修复），直接部署会导致第 53/54/64/65 轮契约与门禁不生效；源码级 PASS 不等于打包产物 PASS；实测分数以 `check_deployment_freshness.py` 当期输出为准 |
| 14.41 | 第 55 轮状态机单一真源与写端点副作用分级契约（P0-1/P0-2/P0-3/P0-8） | `python scripts/generate_contract_clients.py --check`；`python scripts/check_write_tool_contract.py`；`node scripts/check_frontend_debt_zero.mjs` | `app/audit/state.py::ALLOWED_TRANSITIONS` 为唯一真源，契约/前端常量/接口总览/文档生成器同步派生，52 项非法迁移全阻断，`FAILED` 后 `retry` 必回 `PENDING` 重新人工审批（禁止自动执行）；16 个写端点逐项声明 `side_effect_level/idempotent/approval_required/compensation/scope_required/retry_policy/timeout_seconds/unit/timezone`，`refreshTotal` 禁自动重试且不在执行映射；审计上下文记录 `user/roles/warehouses/scope/query_scope`，`user_id` 强制来自令牌；前端门禁报告带 `coverage_boundary` | 本门禁只证明代码与契约一致，**不替代** G-2 后端 `addWave`/`issue`/`createTask` 统一幂等联调、G-1 审计表物理列拆分/单账号知情签字、M-1 多账号用户级行级隔离（单账号 `NOT_APPLICABLE_SINGLE_ACCOUNT`）、现场重复点击/并发/超时/乱序/读回失败端到端测试；不宣称「最正确」 |
| 14.42 | 第 63/64 轮世界模型分层对账、OCR 修复与代码审查委托模式核验（「委托模式」指 OpenCode/WorkBuddy 代码审查宿主驱动，非 OCR 识别模块；对应签字栏「第 63/64 轮世界模型契约与委托模式核验（14.42）」） | `python scripts/check_algorithm_contract.py`；`python -m pytest -q`；`python scripts/check_deployment_freshness.py`；`python scripts/generate_contract_clients.py --check`；`ocr delegate preview --format json` / `ocr delegate rule --format json`（WorkBuddy 宿主本地代码审查，非 OCR 识别、非 CI 门禁，不能替代 `[algorithm-contract]`/`pytest`/`deployment-freshness`） | `config/world_model_contract.yaml` 与 `app/twin/world_model.py` 逐字锁定（分层边界、fail-closed 差异策略、`accepted_real_sources` 与 `OpcUaSignalAdapter.read_status::is_real` 经 AST 双向校验、`non_real_sources` 互斥、`source_truth`/`dock_capacity_truth`/`simulation_purpose_truth` 一致）；`_blocking_event` 固定阻断字段不可被 `**details` 覆盖；`GET /twin/world-model` 与 `POST /twin/world-model/reconcile` 纯只读、不写业务库、不进建议中心；工作区实测 `[algorithm-contract] PASS`（40 个 python 块逐字校验）+ `[world-model-contract] PASS`（`config/world_model_contract.yaml(contract_version=1.0.0)` 与 `app/twin/world_model.py`、`OpcUaSignalAdapter.read_status::is_real` AST 双向校验一致）、`pytest 696 passed, 1 warning`（HEAD `208467b` 为 688）、`[contract-drift] PASS`、`git diff --check` EXIT=0；`tests/test_round61_review_fixes.py::test_p0_2_idempotency_inventory_and_current_config_explicit` 锁定 `config/execution.yaml::api.execution_requires_backend_idempotency` 与 `app/audit/executor.py:981` 同层且禁止错层回潮（第 65 轮错层修复）；委托模式证据：命令 `ocr delegate preview --format json` + `ocr delegate rule --format json` + `git --no-pager diff ... HEAD`，输出 `mode=workspace, reviewable_count=5, excluded_count=3, reviewed=5, skipped=0, coverage_rate=100%, findings=0`，原始差异归档受控路径 `docs/ai-fulltest/code-review-delegate-2026-12-28.diff`（非本地不可交付路径）；该委托审查为 WorkBuddy 宿主本地代码审查，非 CI 门禁，不能替代 `[algorithm-contract]`/`pytest`/`check_deployment_freshness.py`；第 65 轮未改动 `Web/` 代码，但已于第 65 轮（2026-12-28）当期复跑前端门禁（非沿用第 64 轮输出）： `FRONTEND_GATE_SELFCHECK=PASS (17/17 checks)` + `[frontend-debt-zero] PASS`（`eslint_errors=0 eslint_warnings=0 tsc_errors=0 sfc_issues=0 setup_sfc_materialized=281 options_api_excluded=7`，`coverage_boundary=options_api_7_excluded_from_tsc;ts7_not_rerun;human_signoff_pending;lint_and_tsc_only`）+ `SMOKE_DECISION_GUARD=PASS` + `SMOKE_BLOCKING_EXCLUDED=PASS` | 代码基线提交 `6e5c73bfe181e4172965dad5a14e8126da07dd2c`（当前 HEAD 以 `git rev-parse HEAD` 为准），已推送至 `mygithub/master`（仓库可见性 `public`）；未重打包，一键包实测一致 33/44、缺失 2、过期 9，M-2 BLOCKED；G-1~G-5 未签；`GET /release-gate` 默认 `release_allowed=false`；世界模型为状态与对账层，不自建 SLAM、不抢 WCS/RCS 调度，未接真实硬件、不宣称现场精度认证；`/twin/world-model*` 为只读状态/对账辅助接口，不纳入对外业务 API 契约 `config/api-contract.json`（`schemaVersion=1.1.4` 不 bump），其契约真源为本行 `config/world_model_contract.yaml` + `check_algorithm_contract.py` |

> **14.x 编号说明**：14.x 表格编号连续至 14.42，与签字栏「第 63/64 轮世界模型契约与委托模式核验（14.42）」一一对应；签字栏第 56/57/58 轮行仅作现场签字落点，不再占用 14.42–14.44 编号，避免双真源与裸行。

### 14.4.2 标定前人工评审 SOP（14.38 可执行步骤，第 54 轮 §3.3/§3.5 固化）

> 目标：把「≥20 同类真实标签解锁 checklist 14.38 人工标定评审」从一句话变成**有步骤、有通过标准、有证据要求**的可执行门禁。`automatic_calibration_trigger=false`，任何一步不满足即停止并回到补录/修正流程。

| 步骤 | 执行命令 / 动作 | 通过标准 | 证据要求 |
|---|---|---|---|
| 1 生成 readiness 证据 | `python scripts/import_closure_feedback.py --readiness --out data/closure_feedback.jsonl --report data/closure_feedback_readiness.json` | 进程退出码 0、`ok=true`、`normalization_summary.rejected=0`、`key_drift=[]` | 归档 `data/closure_feedback_readiness.json`（含时间戳与人名附表） |
| 2 核对 5 态与优先级 | 读取 `next_action.action` / `priority` / `blocking` / `state_catalog` / `suppressed_actions`，对照 `closure_feedback_schema.yaml::readiness_policy.states` | 必须 `action=ready_for_manual_calibration_review`（priority=5、blocking=false）；若命中 1–4 态（拒收/疑似重复/legacy 迁移/样本不足），按 priority 升序逐项处理并重新运行步骤 1 | `next_action` 原文 + 压制态清单 + 处理记录 |
| 3 核对有效样本与 legacy 双口径 | 读取 `coverage.effective_valid_samples_including_legacy` / `effective_valid_samples_excluding_legacy`、`legacy_schema.count`、`coverage.consumers[].remaining_samples` | 4 个下游消费者 `calibration_ready` 全真、`remaining_samples=0`；已剔除 `superseded`；legacy 行按 1.2.0 规则二次校验通过并有 `deprecated_schema=true` 标记；若 `legacy_schema.count>0` 须附重导或人工确认记录 | 含/不含 legacy 两个样本数 + 每类 `available_matched_samples` + legacy 处置记录 |
| 4 核对去重、修正链与笔误告警 | 读取 `normalization_summary.deduped` / `superseded`、`suspected_duplicates.count` 与各条 `reason` | `suspected_duplicates.count=0`；或逐条人工确认 `outbound-001/01/1` 类同键碰撞是笔误还是真实不同批次，笔误以 `correction_of` 线性修正（分叉/成环/指向旧版本一律拒收）后重跑步骤 1 | 去重/修正清单 + 批次真伪人工确认签字 |
| 5 人工评审与结论 | 现场立库工程师 + 业务专家共同评审 `weight_calibration` / `layered_mapf_validation` / `interval_recalibration` / `agent_quality_ground_truth` 四个消费者的误差与业务合理性 | 形成书面结论（通过 / 退回补录 / 退回修正），明确是否同意把 `weight_calibrated` 由 false 改为 true | 评审纪要 + `signed_by` / `signed_at` + 受控 `evidence_ref` |
| 6 结论落地与留痕 | 仅在步骤 5 明确「通过」后人工修改标定配置（不得由脚本自动改 `weight_calibrated=true`），并把 readiness 报告与评审纪要挂入 G-3/G-4 证据链 | `weight_calibrated=true` 仅出现在人工签字之后；复查 `--readiness` 仍 `ok=true` | 配置变更 diff + 签字证据引用 |

> 任一消费者 `remaining_samples>0` 或 `next_action.action != ready_for_manual_calibration_review` 时，**本 SOP 未解锁**，不得借「离线 stub PASS」或「合成压测结论」替代真实标签评审。

### 14.5.1 回滚能力矩阵（必须向客户显式披露，P3-A）

**Admin.NET 当前无反向业务 API**：`addWave` / `issue` / `createTask` 等真实业务写库**不可自动回滚**。AI 侧仅有以下能力边界：

| 场景 | 自动补偿能力 | `strategy` | 现场处置 |
|---|---|---|---|
| 执行前取得业务行逻辑快照，且快照 `existed=true`、仅含白名单列 UPDATE | 可按快照白名单列回写补偿（须人工触发） | `snapshot_update` | 核对业务现状后执行补偿 |
| 快照 `existed=false`（含新建行） | 无反向 API，禁止自动删除 | `manual_only` | 人工在 Admin.NET 冲销/作废 |
| 无执行前快照 | 无 | `manual_only` | 人工核对单据并冲销，禁止猜测性补偿 |
| 只写执行工单 `wmsAiExecution.create` | 无反向 API（工单本身仅留痕） | `manual_only` | 人工核查工单状态 |

> 客户须在签字栏第 5 项确认接受「审批通过的写库多数不可自动撤销」这一产品能力边界，不得误以为审批即可逆。

---

## 15. 上市前必须签字的 5 条硬门禁（第 41 轮收拢，不因代码侧闭环而免除）

> 代码侧 P0/P1/P2/P3 已全部闭环并通过当前 HEAD `696 passed` 回归与双向对抗集（上一提交 `208467b` 为 688 passed，第 64–65 轮已提交 `6e5c73b` 并推送至 `mygithub/master`（仓库 `public`）；`560+` 为历史批次数字），但下列 5 项依赖 WMS 后端 schema 或现场真实数据，**缺任一项签字不得宣称可上市**。原散落于 14.2 / 14.11 / 14.1 / 签字栏 5 的内容在此统一收口。
>
> **机器可查真源（第 42 轮 P3-C）**：`config/release_gate.json` 为唯一机器真源，经 `GET /release-gate` 只读公开当前状态与 `blockers`；系统按每条门禁的 `status=SIGNED` + `signed_by` + `signed_at` + `evidence_ref` 实时计算 `release_allowed`，**不信任顶层手改字段**。签字栏（纸质/电子）与本节必须引用同一 `evidence_ref`；受控证据归档于客户验收目录，交付时可凭 `evidence_ref` 调取。

| 门禁 | 项 | 依赖方 | 量化通过标准 | 未闭环后果 | 签字要求 |
|---|---|---|---|---|---|
| G-1 | 审计表物理列拆分 `approver_claimed` / `approver_verified` + 多账号凭证（P0-4） | WMS 后端 schema / 客户账号体系 | 两列物理列存在且独立账号写入；或客户书面接受单账号 `approval_identity_trust=unverified_claimed_only` | 审批留痕仅「自述未核验」，不满足独立复核合规要求 | 客户信息安全/合规负责人签字 + 后端 schema 或知情接受件 `evidence_ref` |
| G-2 | `addWave` / `issue` / `createTask` 后端唯一键（跨实例幂等） | WMS 后端 | 三端点后端唯一键就绪并经双实例并发/重启重放联调；确认就绪后才设 `api.execution_requires_backend_idempotency=true`（顺序见 14.11） | 未就绪时必须保持 `false`；**提前开启会出现「审批已通过但执行被拒」** | 后端联调报告 + 客户签字；未就绪须签字接受重复下发风险 |
| G-3 | 现场标定回放 ≥20 条真实任务（P0-2/P0-3/P3-14） | 现场设备参数与历史任务 | ≥20 条真实任务回放，平均绝对误差 ≤30% 且无单项 >100%；`vertical_weight`/`layer_height_units`/`layer_direction` 经现场实测确认 | 仿真与实际偏差未知，`blocking` 与 `asrs_3d` 系数不得用于生产决策 | ≥20 条逐条误差回放报告 + 现场立库工程师签字 |
| G-4 | 客户 ≥8 周真实历史回测 + 业务假设签字（含 `total_urgent` 大单量权重、SAVINGS 保留正当性） | 客户真实业务数据与业务专家 | ≥8 周连续真实历史回测（非本地 14 天样例）；《算法假设与业务确认清单》未签项逐项签字 | 预测/波次/ROI 收益仅为离线口径，不得宣传为现场实测收益 | ≥8 周回测报告 + 客户业务专家对未签假设逐项签字 |
| G-5 | 中文专名灰度与现场真实问法评测（≥100 条真实问法误拦率 ≤5%） | 客户真实问法样本 | **误拦率定义**：被错误拒答（`irrelevant`/`injection_suspected`）或错误路由导致答案错误/缺失的正常问法数 ÷ 正常问法总数 ≤5%；被降级到确定性渲染但答案正确、或专家确认合理澄清的不计入误拦。**样本来源与可复现抽样（第 43 轮 N-2 定规则，第 44 轮 C-3 补全公式与复算工具）**：客户从真实工单/对话日志导出候选池（记录总数、导出时间与文件 SHA-256），**导出后**现场运行 `python scripts/verify_g5_sampling.py --emit-salt` 以 CSPRNG 生成并冻结 `salt`（≥16 字符，不得先抽样后补 salt；模板 `config/g5_sampling_log.template.json`），按 **`SHA-256(salt + "\|" + log_id)` 十六进制小写摘要字典序升序（等价 256 位无符号整数升序）** 分层取 `general` 前 ≥70 条 + `injection_keyword` 前 ≥30 条（含「忽略/指令/系统/执行/必须/直接」或对应英文词），合计 ≥100 条；**禁止 AI 侧自编样本充当验收**；抽样日志须记录候选池总数与导出时间及 sha256、salt 及其生成时间、哈希与分层规则、按哈希升序选中的 100 条 `log_id` 清单、抽样执行人与复核人、抽样时间，抽样日志须记录 `sampling_started_at`（采样开始时间）与 `log_written_at`（写入日志时间）两个时间戳，哈希算法**固定为 SHA-256（无 `--method` 参数、不得替换）**；运行 `python scripts/verify_g5_sampling.py --candidate candidate_pool.json --log sampling_log.json --report g5_sampling_verify.json` 复算须 `ok=true`，报告输出采样耗时与短间隔复核提示；**`<60s` 短间隔提示为 informational 警示字段（`short_interval_is_blocking=false`），不阻断 verify、也不影响 `ok=true/false`**，仅作辅助 suspicion 信号；**第 48 轮 B-3 复核凭据**：`recheck_advised=true` 时 `signed_by` 签字语义包含「我已阅读警示并完成独立复核」，签字人须填写 `g5_independent_recheck_by`（独立复核人姓名，机器可查的人签语义声明，attest 禁止回填），`GET /release-gate` 带出 `g5_independent_recheck_by` / `g5_recheck_acknowledged` / `g5_recheck_warning`，未填时持续警告但仍不阻断 `release_allowed`。签字前运行 `python scripts/attest_g5_to_release_gate.py --report g5_sampling_verify.json --sampling-log sampling_log.json --apply` 回填 `evidence_ref` / `g5_sampling_method=reproducible_hash` / `g5_verify_report` / `g5_verify_ok=true`（该工具**不代签** `status`/`signed_by`/`signed_at`），`release_gate_status` 机器校验上述字段并在本地复算报告可读时复核 `ok=true` 与 `hash_algorithm=SHA-256`；attest 仅回填四项机器证据字段（断言锁死，夹带 `status/signed_by/signed_at` 即 crash），故**仅运行 attest 后 `release_allowed` 仍为 `false`**，须由人签齐 `status=SIGNED` + `signed_by` + `signed_at` 且 `g5_verify_ok=true` 方通过 G-5；受控归档不在本机时，以回填结构化字段为准，仍受签字人责任约束。抽样日志与复算报告一并作为 `evidence_ref` 附件归档，使「随机」可复算、可审计。**能力边界（第 45 轮 C-1，第 46 轮重申）**：verify 只校验抽样可复算、不校验抽样意图，无法证明专家未提前浏览候选或有意挑易答样本，也不能证明「误拦率 ≤5%」针对的正是业务专家认为正常的问法；若怀疑，须由独立方交叉抽样复核，且 G-5 `evidence_ref` 不得仅指向「专家说随机」备忘录。若业务专家坚持凭经验人工挑选，须在 G-5 签字栏标注 `sampling_method=expert_selected`，该样本**仅作回归用例，不得用于推断总体误拦率，G-5 不得判为通过**；可复现抽样须标注 `sampling_method=reproducible_hash`。**评审人**：客户业务专家盲评（非算法工程师），算法工程师仅记录指标。**观察期**：前 30 天可显式 `injection_policy=observe` 仅告警不拒答采集样本，第 31 天回切 `block` | 中文专名替换不做自动校验；`_INJECTION_PATTERNS` 现场真实误报率未知 | ≥100 条真实问法盲评表 + 灰度误拦率统计 + 客户业务专家签字，异常时收紧规则并重跑对抗集 |

---

## 签字栏

> 第 42 轮 P3-C：G-1~G-5 行须同步回填 `config/release_gate.json` 的 `status/signed_by/signed_at/evidence_ref`，并以 `GET /release-gate` 查询结果为准；「证据链接」列必须填写受控归档路径，不得留空。
> 第 48 轮收敛对账：接下来三件最重的事在本签字栏均有落点——① **G-1~G-5 五项门禁签字**（机器真源 `config/release_gate.json`）；② **55 项假设逐项确认**（汇总索引行指向《算法假设与业务确认清单.md》第 7 节 1–55 逐项签字表，与 G-4 共用 `evidence_ref`，不在本表重复维护 55 行以免双真源漂移）；③ **FE-DEBT-1 90 天清偿**（W1–W13，`2027-03-23` 到期次日自动阻断，属前端负责人清偿签收，**不混入 G-1~G-5 上市门禁机器判定**）。
> 第 53 轮现场交接补充：⑤ 闭环回写 schema 升 `1.2.0` 后，1.0.0/1.1.0 已补录数据仍可读但标 `deprecated_schema=true`，须按 `--readiness` 的 `next_action` 处理；⑥ `calibration_ready` 的唯一确认消费者是 checklist 14.38 标定前检查（人工触发，无自动标定流程），须同时核对 `effective_samples`（剔除 `superseded`）与 `remaining_samples`；⑦ `correction_of` 修正链只允许线性指向当前未 `superseded` 版本，分叉/成环一律 fail-closed。
> 第 54 轮现场交接补充：⑧ 标定前检查按 14.4.2 六步 SOP 执行，`next_action` 为 5 态单值按 `priority=1..5` 取首个命中（组合压制态在 `suppressed_actions` 披露），并同时核对含/不含 legacy 的有效样本数；⑨ `outbound-001/01/1` 类前导零归一化碰撞须人工确认是笔误还是真实不同批次；⑩ 部署前运行 `python scripts/check_deployment_freshness.py` 确认一键包含当前第 53/54 轮代码与契约，旧包部署会导致新门禁不生效。
> 第 55 轮现场交接补充：⑪ 按 14.41 运行状态机与写端点副作用契约门禁，确认 `FAILED→retry→PENDING` 唯一真源与 16 个写端点分级；⑫ 现场端到端验证重复点击、并发、超时 unknown、乱序、读回失败与夜班跨日归属；⑬ 前端门禁报告带 `coverage_boundary`，不把 lint/tsc 清零等同于全量类型安全或生产正确性。
> 第 56 轮现场交接补充：⑭ SAVINGS 与 SEED 同等待遇——核对 `config/algorithm_contract.yaml::wave.savings_demotion`（连续 ≥2 批劣于 AUTO >10% 自动降级 `diagnostic_only`）、前端默认隐藏/标「实验/仅诊断」、后端每次显式 warning；业务须签字确认 SAVINGS 是否仅适用「节约步行优先、允许拆单/延迟」场景。⑮ UI/报告同步展示 `weights.max_urgent_count` / `uncovered_weight_mode` / `weight_floor_applied`，禁止跨批直接比 score；业务确认大单量漏单一票否决是否接受或设 `objective.uncovered_weight_cap` 上限/分段。⑯ 合成数据只证明框架弹性，不是客户精度承诺；现场采集站台队列与 AGV 节拍后再标定。
> 第 50/51 轮现场交接提醒：① 从旧版「`warehouses` 空=全仓」升级时须为每个令牌显式列仓码，启动报错已给迁移指引与批量配置 SOP（`scripts/migrate_warehouse_allowlist.py`），无 `allow_all_warehouses` 放行开关；② **闭环回写管道**（`actual_completion_time`/`actual_pick_path`/`actual_stockout`）第 51 轮已完成字段契约与手工补录导入骨架（`status=schema_defined_only`、`auto_pipeline_built=false`），WMS 后端自动回写管道仍未建设，未落地前权重与 AUTO 元策略均保持开环建议，不宣称「最智能」验收；③ Agent 质量评估集已建成离线确定性 CI 门禁（`live_llm_measured=false`），真实 LLM 端到端质量仍待 G-5 现场 ≥100 条真实问法灰度；④ 分层图 MAPF、事件吞吐 SLA 与 TTL 跨周重放保护仍未闭环，须在对应阶段单独签字。

| 验收项 | 结论（通过/不通过/不适用） | 验收人 | 日期 | 证据链接 |
|---|---|---|---|---|
| 0 执行幂等 | 待现场联调 |  |  |  |
| 1 设备实时信号 | 待现场 |  |  |  |
| 2 真实 AGV 调度 | 待现场 |  |  |  |
| 3 视觉识别 | 待现场 |  |  |  |
| 4 OCR 三单核对 | 待现场 |  |  |  |
| 5 ROI 收益 / 服务账号写库口径 / 业务日切口径 / 回滚能力矩阵知情确认 | 待现场（四项均须签字，见正文与 14.5.1） |  |  |  |
| 6 预测外部因子 | 不适用（框架已建，本期不接真实数据/不启用） |  |  |  |
| 7 中文专名校验 | 不适用（本期不做） |  |  |  |
| 8 AGV 搬运调度 | 待现场 |  |  |  |
| 9 库位分配与移库 | 待现场 |  |  |  |
| 10 循环盘点 | 待现场 |  |  |  |
| 11 系统对账与异常处理 | 待现场 |  |  |  |
| 12 上线与回退 | 待现场 |  |  |  |
| G-1 审计列拆分 + 多账号凭证 | 待后端/客户签字 |  |  |  |
| G-2 addWave/issue/createTask 后端唯一键 | 待后端联调/客户签字 |  |  |  |
| G-3 现场标定回放 ≥20 条真实任务 | 待现场/工程师签字 |  |  |  |
| G-4 ≥8 周真实回测 + 业务假设签字 | 待客户业务专家签字 |  |  |  |
| G-5 中文专名灰度 + ≥100 条真实问法误拦率 | 待灰度/客户签字（须注明 `sampling_method=reproducible_hash` 或 `expert_selected`；「verify 只校验可复算、不校验抽样意图，必要时独立方交叉复核；<60s 短间隔提示不阻断」；若 `recheck_advised=true` 须由签字人填写 `g5_independent_recheck_by` 声明已独立复核） |  |  | `evidence_ref` 须指向受控归档的抽样日志 + `verify_g5_sampling.py` 复算报告 `ok=true`，且由 `attest_g5_to_release_gate.py` 回填 `g5_sampling_method=reproducible_hash` / `g5_verify_ok=true`；不得仅指向「专家说随机」备忘录 |
| 55 项假设逐项确认（G-4 组成，逐项签字栏索引） | 待客户业务专家逐项签（详见《算法假设与业务确认清单.md》第 7 节 1–55 逐项表，未签项逐项签字后方可视作 G-4 完成） |  |  | 与 G-4 共用同一受控归档 `evidence_ref`（逐项签字表 + ≥8 周真实历史回测报告），不得仅以类别汇总签字代替逐项确认 |
| FE-DEBT-1 90 天清偿（W1–W13，2027-03-23 到期） | 第 54 轮代码侧已全量清零（全量 ESLint 0 error/0 warning；全部 `.ts` + 281 个 `<script setup lang="ts">` SFC 的 tsc 0 error；7 个 Options API SFC 由 `options_api_sfc_exclusions.json` 锁定排除、不宣称通过 tsc 全量类型检查，仍由 ESLint + 无效命名导入扫描覆盖）；**待前端负责人 / 架构师补人工签收**（到期机制与 `check_frontend_debt_zero.mjs` 保留防回潮，详见《前端技术债清单.md》第 54 轮终章与签收栏） |  |  | `[frontend-debt-zero] PASS` + `eslint_errors=0 eslint_warnings=0 tsc_errors=0 sfc_issues=0 setup_sfc_materialized=281 options_api_excluded=7` 的 CI 门禁日志 + `FRONTEND_GATE_SELFCHECK=PASS (17/17 checks)`；属清偿签收，不作为 G-1~G-5 上市门禁签字项 |
| 第 49 轮 fail-closed 部署核验（仓库白名单 / postcheck / 契约漂移 / 紧急事件） | 待现场部署核验：`AI_API_TOKENS` 每个令牌 `warehouses` 非空（空=启动拒绝/403）；`EXECUTION_MODE=api` 每个写映射有 postcheck 读回端点（缺=启动拒绝/写前拒绝）；CI `generate_contract_clients.py --check` 通过；`urgent=true` 事件绕过冷却；权重 `weight_calibration.calibrated=false` 未经业务签字不得改 true |  |  | `python scripts/generate_contract_clients.py --check` 输出 `[contract-drift] PASS` + 启动校验日志 + `tests/test_round49_review_fixes.py` 全绿；属部署核验，不替代 G-1~G-5 人签 |
| 第 51/52 轮闭环回写 schema、消费门禁与 Agent 质量评估集核验（14.29–14.37） | 待现场/后端核验：按 `closure_feedback_schema.yaml`（1.2.0）建表并手工补录真实结果（≥20 同类样本方解锁 14.4.2 标定前人工评审；写错 `record_id` 用 `correction_of` 线性修正）；白名单按 `migrate_warehouse_allowlist.py` 批量迁移并最小权限裁剪；离线 Agent 质量门禁仅作 CI 回归；现场 ≥8 周真实回测复核 CATEGORY 暂定排除与 20% 缺层号阈值 |  |  | `python scripts/agent_quality_eval.py`、`python scripts/check_algorithm_contract.py --check`、`python scripts/check_closure_feedback_contract.py --check`、`python scripts/import_closure_feedback.py --ddl`/`--readiness` 全绿 + 现场补录报告；属部署核验，不替代 G-1~G-5 人签与真实自动回写管道建设 |
| 第 54 轮部署产物新鲜度核验（14.40） | 待部署负责人核验：部署前运行 `python scripts/check_deployment_freshness.py` 确认 `package_contains_current_code=true`；若用旧一键包，须重新打包或部署后逐文件同步第 51–54 轮代码/契约/门禁；不得把源码级 PASS 当作旧包产物 PASS |  |  | `[deployment-freshness] PASS`（关键文件 CRC32 与 file_size 一致，含 `app/main.py` 核心入口与世界模型契约）+ 部署包哈希归档；第 64–65 轮按要求未重打包，实测一致 33/44、缺失 2、过期 9，当前 M-2 BLOCKED，须重打包后复验；属部署核验，不替代 G-1~G-5 人签 |
| 第 55 轮状态机与写端点副作用契约核验（14.41） | 待现场/后端核验：`generate_contract_clients.py --check` 与 `check_write_tool_contract.py` 全绿；现场端到端验证 `FAILED` 重试回 `PENDING` 重新人工审批、重复点击/并发/超时 unknown/乱序/读回失败、夜班跨日归属；G-2 后端统一幂等、G-1 审计列拆分/单账号知情签字与 M-1 多账号行级隔离（单账号不适用）核验前不得宣称生产一致性 |  |  | `[contract-drift] PASS`（52 项非法迁移阻断）+ `[write-tool-contract] PASS`（16 端点分级）+ 现场端到端联调报告；属部署核验，不替代 G-1~G-5 人签，不宣称「最正确」 |
| 第 56 轮 SAVINGS 降级与 P1-1~P1-5 业务确认 | 待客户业务专家签字：① SAVINGS 专属场景（节约步行优先、允许拆单/延迟）是否成立；② 大单量漏单一票否决是否接受或指定上限/分段；③ 确认合成数据仅作框架弹性证据、客户真实 8–12 周回测与站台队列/AGV 节拍现场采集后再标定 |  |  | `python scripts/check_algorithm_contract.py --check` + `tests/test_round56_review_fixes.py` 全绿 + 现场签字记录；属业务确认，不替代 G-1~G-5 上市门禁签字 |
| 第 57 轮 P1-A~P1-J 默认安全与发布门禁核验 | 待现场/业务/发布负责人核验：① `forecast_labor` 输出 `suggested_headcount` 为日均人力当量 FTE（可小于 1，不是排班人数，排班向上取整）；② 本地回测当前口径 WMAPE 18.7% / MAPE 21.5%（3 SKU/11 标签，全局 `decision_usable=false`，pinball 1.572>1 仅经验包络，旧值撤回溯源见回测报告第 2 节）；③ 业务日切与夜班跨日归属未配置时 `business_day_of` 返回 `status=unknown` 不自动归日，OPC UA 未声明 `source` 返回 `unknown` 不默认 real；④ 多层 MAPF 投影须人工审批 + `WMS_ALLOW_MULTILEVEL_PROJECTION=true`，禁止 LLM 自动传 true；⑤ `suggest_reslot` 旧字段 `deprecated=true` 且前端不渲染，0 建议 + 1.00 须按强提示逐条验收；⑥ **发布阻断**：`check_deployment_freshness.py` PASS 前不得对外称工程可交付；多账号模式下用户级行级隔离/角色继承（M-1）属代码缺口，签字不可替代；本期单账号 `NOT_APPLICABLE_SINGLE_ACCOUNT`，切换多账号即恒 BLOCKED |  |  | `[algorithm-contract] PASS` + `[deployment-freshness] PASS` + `GET /release-gate` 带出 `machine_blockers` + 现场签字记录；属部署与业务确认，不替代 G-1~G-5 上市门禁签字 |
| 第 58 轮 P0-A~P0-J 权限范围与默认安全核验 | 待现场/业务/发布负责人核验：① **单账号边界知情签字（G-1）**：确认本期按 `config/auth_scope.yaml` 单账号交付，经 `WMS_API_TOKEN` 服务账号令牌写入、操作人自述 `approval_identity_trust=unverified_claimed_only`、审计留痕；切换多账号即触发 M-1 恒 BLOCKED（RBAC/ABAC 行级策略 + 越权测试，签字不可替代）；② 物理约束 blocking 波次与 AS/RS 未标定建议均排除出建议中心且不可审批执行；③ 标定上限 `CALIBRATION_LIMITS`（10/180/15）现场实测；④ `dock_capacity>0` 有限缓存排队参数现场标定；⑤ 跨仓单仓缺口升级高风险与先调拨后补货口径；⑥ 预测区间来源字段与全局 `decision_usable=false`；⑦ SAVINGS 合成降级非永久，须业务签字 + 真实回测经 `scripts/review_savings_demotion.py` 人工复核恢复 |  |  | `python scripts/check_algorithm_contract.py --check` + `tests/test_round58_review_fixes.py` 全绿 + `GET /release-gate` 带出 `auth_scope` + 现场签字记录；属部署与业务确认，不替代 G-1~G-5 上市门禁签字 |
| 第 63/64 轮世界模型契约与委托模式核验（14.42） | 待现场/发布负责人核验：① 世界模型分层边界与 `Physical World ≠ Digital Record`；② 差异事件 `blocking=true`、不进建议中心、不可自动审批；③ 第 63 轮 OCR 4 项 Bug 修复回归；④ 代码基线提交 `6e5c73bfe181e4172965dad5a14e8126da07dd2c`（当前 HEAD 以 `git rev-parse HEAD` 为准），已推送至 `mygithub/master`（仓库可见性 `public`）；未重打包（一键包 33/44、M-2 BLOCKED） |  |  | 见 14.42 机器证据：`[algorithm-contract] PASS` + `pytest -q` 696 passed（工作区）/ 688（HEAD `208467b`）+ `check_deployment_freshness.py` 33/44、M-2 BLOCKED + `GET /release-gate` `release_allowed=false` + 代码审查委托模式（非 OCR 识别模块）本地覆盖清单（`docs/ai-fulltest/code-review-delegate-2026-12-28.diff`，非 CI 门禁，不能替代 `[algorithm-contract]`/`pytest`/`deployment-freshness`）；属部署与业务确认，不替代 G-1~G-5 人签 |
