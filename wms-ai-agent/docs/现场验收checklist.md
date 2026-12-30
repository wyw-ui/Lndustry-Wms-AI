# WMS AI 现场验收 Checklist

> 对应《WMS-AI全能力总览》第 9.4/9.7 节硬边界，并补入执行幂等落地项（当前契约 `1.1.4`）。
> 原则：**没有现场证据的能力一律标注为仿真/样例/未连接/未实现，不得用测试结果冒充真实能力。**
> 版本：2.0　|　更新：2026-12-28（当前态精简版，仅列未闭环验收与签字项）　|　适用范围：客户现场、第三方测评、交付前自检。
>
> **前置门禁**：开放 api 真实执行模式前，必须先通过
> `GET /security/acl`（当期 `count` 全部分级，含 `/metrics`、`/metrics/catalog` admin 角色）与审批留痕联调；
> `GET /calibration` 核对现场标定值是否已落库，未标定时不得把立库物理约束/分层距离/仿真分钟当真实决策依据；
> CI 门禁 `python scripts/check_executor_endpoints.py` 必须通过。
> AGV 真实协议路径使用 `AGV_PATHS` JSON 配置，含 health/complete；OPC UA 已补请求头令牌上下文注入；
> 新增 `POST /events/ingest` 现场事件网关（60 秒触发冷却）。
>
> **⚠️ 客户知情确认（业务规则变更，第 5 项签字）**：现场只有一个账号、一个权限主体，
> 审批只记录审批人姓名供历史追溯，**不设审批流程、不做用户级权限校验**；
> 真实写库经 WMS 后端 API 使用服务账号令牌 `WMS_API_TOKEN`，不使用登录令牌做用户级权限隔离。
> **客户须在第 5 项签字确认接受该口径**；当前版本不支持多账号差异权限，若未来改为多账号现场，须重新评估并启用用户级权限校验后另行交付。
> **合规披露**：`/security/acl` 明确返回 `approval_identity_trust=unverified_claimed_only`，
> 审批日志区分 `approver_claimed` / `approver_verified` / `approval_identity_status`；
> 当前审批人不可信，仅作现场知情记录，**不满足 GMP / FDA 21 CFR Part 11 / ISO 9001 / 上市公司内控**；
> 如需合规审计，须按 `/security/acl` 的 `approval_upgrade_path` 由 WMS 后端完成多账号凭证与 schema 迁移。
>
> **⚠️ 业务日切口径（同在第 5 项签字）**：当前系统**没有**业务日切规则配置。
> `occurred_at` 只按 `WMS_DECISION_TIMEZONE` 做时区归一（DB 为 naive `DATETIME`），
> **解决不了“22:00 出库算当天还是次日”**这类业务规则。现场须确认：
> □ 无夜班跨日归属要求，不适用　□ 有要求，另立范围并新增 `WMS_BUSINESS_DAY_CUTOFF_HOUR`（须签字后实施）。

---

## 0. 执行幂等（幂等能力首次引入于契约 1.0.6；当前契约 1.1.4）

> **⛔ 上线门禁（写操作）**：代码侧已闭环，但**未经现场真机联调通过前，禁止开启 api 真实写库模式**。
> AI 侧与 WMS 后端均已落地「`Idempotency-Key` 唯一键约束 + 同 key 重放 + 按建议读回工单 +
> 命中只回放（`idempotent_replay=true`）」，覆盖「首次写成功但 HTTP 响应超时、outcome 记 failed
> （business_write=false）后 retry 重复写」缺口。
> 以 `config/api-contract.json::executionIdempotency` 为唯一真源：当前 `supported=true`，**仅覆盖 `wmsAiExecution.create`**；不得外推到 `addWave`/`issue`/`createTask` 或跨实例场景。下表 5 项现场验收未全部通过前，禁止开启 api 真实写库模式。

**幂等三字段口径对照（真源逐字核对，避免把「范围限定」与「门禁未开」误读为矛盾）**：

| 字段 | 真源 | 当前值 | 含义 |
|---|---|---|---|
| `executionIdempotency.supported` | `config/api-contract.json::executionIdempotency.supported` | `true`（`scope=["wmsAiExecution.create"]`） | 仅对执行工单端点承诺 `Idempotency-Key` + `bySuggestion` 读回；**不覆盖** `addWave`/`issue`/`createTask` 与 `refreshTotal`；现场真机联调待执行 |
| `api.idempotency.enabled` | `config/execution.yaml::api.idempotency.enabled` | `true` | AI 侧执行器启用 `Idempotency-Key` 查重与 `bySuggestion` 读回（仅 AI 侧防护） |
| `api.execution_requires_backend_idempotency` | `config/execution.yaml::api.execution_requires_backend_idempotency` | `false` | 后端唯一键门禁未启用；G-2 联调就绪前不得设 `true` |

> **路径真源**：`app/audit/executor.py:981` 读取 `api.execution_requires_backend_idempotency`（`api` 层，非 `api.idempotency` 层）。该键位于 `api` 层，由 `tests/test_round61_review_fixes.py::test_p0_2_idempotency_inventory_and_current_config_explicit` 锁定同层路径与禁止错层回潮。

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

---

## 14. 当前部署与护栏核验

| 编号 | 核验项 | 命令 / 证据 | 通过标准 | 未闭环边界 |
|---|---|---|---|---|
| 14.41 | 状态机与写端点副作用契约 | `python scripts/generate_contract_clients.py --check`；`python scripts/check_write_tool_contract.py`；`node scripts/check_frontend_debt_zero.mjs` | 状态机单一真源 `app/audit/state.py`（52 项非法迁移全阻断）；16 个写端点分级；前端报告带 `coverage_boundary` | 不替代 G-2 后端统一幂等、G-1 审计列拆分/单账号知情签字、M-1 多账号行级隔离（单账号 `NOT_APPLICABLE_SINGLE_ACCOUNT`）与现场端到端测试 |
| 14.42 | 世界模型分层与物理-数字对账 | `python scripts/check_algorithm_contract.py`；`GET /twin/world-model`、`POST /twin/world-model/reconcile` | `[algorithm-contract] PASS` + `[world-model-contract] PASS`（`config/world_model_contract.yaml(1.0.0)` 与源码、`OpcUaSignalAdapter.read_status::is_real` AST 双向一致）；`_blocking_event` 固定阻断字段不可覆盖；只读端点不写业务库、不进建议中心 | `Physical World ≠ Digital Record`；未接真实硬件、预测反馈闭环 `calibrated=false`；不自建 SLAM、不抢 WCS/RCS 调度 |
| 14.43 | 前端决策护栏 | `node scripts/smoke-decision-guard.mjs`；`node scripts/smoke-blocking-excluded.mjs` | `decision_usable=false`/`unpredicted=true` 强制降级；`interval_display_policy=hide_when_decision_unusable` 默认隐藏区间；**`weight_calibrated=false 必须与 auto_is_best 同时展示`**；阻断红块含「按此原因重新提问」与「标定引导 SOP」双闭环按钮 | 不得靠 LLM 文本或文档约束替代结构化护栏；标定引导须串联 `POST /calibration` 与 G-3 ≥20 条回放 |

### 14.4.2 标定前人工评审 SOP（14.38 可执行步骤）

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

### 14.5.2 跨库提交顺序：已选定路径 A（事务性发件箱 + 业务库本地幂等占位），不属 G-1~G-5、不代签

**历史基线（改造前）**：`app/audit/store.py::rollback` 曾先 `business.commit()` 回写业务库快照，后 `connection.commit()` 更新审计库状态；业务库 `UPDATE ... WHERE <pk> = %s` 无版本条件，且 `_business_kwargs` 为 `autocommit=True`（逐行立即提交）。两提交之间进程崩溃时，业务已回写但审计仍为 `executed`，重复回滚会在期间存在新业务变更的情况下覆盖新值。该顺序现已按路径 A 改造，代码侧不伪造现场验证结论，**须在真实 MySQL / Admin.NET 拓扑下执行 DDL、部署中继并完成崩溃注入验收与签字**。

**决策：选 A，不选 B。**

| 判据 | 源码/实体证据 | 结论 |
|---|---|---|
| B 的表结构前提 | `WmsInventory : EntityBase`、`WmsOutboundOrder : EntityBaseDel` 均无 version 列；`Admin.NET/Wms.Application/Entity/Basic/WmsEncodingRule.cs` 明确注释「原 version 乐观锁列及字段已按需求移除」 | B 与业务侧已执行的 schema 决策冲突，需重新引入乐观锁列 |
| B 的写入路径前提 | CAS 要生效，Admin.NET 全部写路径（库存门面 `LockAsync`/`ReleaseLockedAsync`、出库审核、波次与任务等）都必须在每次更新时递增 version，否则合法业务更新后 CAS 会误拒回滚或静默失效 | B 跨团队改动面大、现场回归成本高，且仅缓解后果、不消除双库不一致窗口 |
| A 的承载与改动面 | 仓库内无 outbox/中继实现；`Admin.NET/Wms.Application/Job/` 已有 `WmsReservationCleanJob`、`WmsWaveAutoJob` 等后台任务承载点 | A 不修改业务表结构、不触碰业务侧写入路径，只需业务库新增 1 张 outbox/回滚幂等表 + 中继任务与 `store.rollback` 改造 |

**A 的落地口径（关键补强：仅靠异步投递不足以消除重复回滚覆盖新值）**：在业务库本地单事务内原子完成 ① 以 `(suggestion_id, action='rollback')` 唯一键写入回滚幂等占位 / outbox 事件、② 按快照回写业务行、③ 写审计 outbox 记录；三者同事务提交。独立中继（可由 Admin.NET Job 承载）至少一次投递审计库，审计库沿用 `approval_log` 的 `(suggestion_id, action)` 幂等校验兜住重复投递。由此：崩溃在业务库 commit 前 → 全部回滚无副作用；崩溃在业务库 commit 后、中继投递前 → 业务库唯一占位直接挡住重复回滚，中继恢复后补投审计；中继重复投递 → 审计侧幂等挡住。审计库为**最终一致**，中继延迟期间建议状态可能滞后，须在接口披露。

**代码侧已落地（第90轮，仅代码质量验证，不冒充现场验收）**：
| 交付物 | 内容 |
|---|---|
| `release/WMS-AI-AllInOne/database/extra/wms_ai_rollback_outbox.sql` | 业务库 `wms_ai_rollback_outbox` 幂等 DDL，唯一键 `uk_suggestion_action(suggestion_id, action)` |
| `app/audit/rollback_outbox.py` | outbox 表名/批量、占位写入 `claim_rollback`、投递结果标记、pending 查询与 payload 严格校验（单真源） |
| `app/audit/store.py` | `rollback` 改为业务库本地事务（`autocommit=False`）内 `claim_rollback` → 快照回写 → `business.commit()`，再 `_deliver_rollback` 同步尝试投递；失败保持 pending 并披露 `rollback_delivery`；新增 `drain_rollback_outbox` 中继入口 |
| `scripts/drain_rollback_outbox.py` | 独立中继 CLI（`--limit`），可由 Admin.NET Job 或定时调度周期调用，失败退出码 1 |
| `config/execution.yaml` | `sql.rollback_outbox.table` / `relay_batch_size`，**无关闭开关**；表缺失即 fail-closed |
| `scripts/check_rollback_outbox.py` | 静态门禁：DDL/配置/代码表名一致、唯一键、无关闭开关、`claim_rollback → business.commit → _deliver_rollback` 顺序断言 |
| `tests/test_round90_rollback_outbox.py` | 6 项内存双库崩溃注入真值表（业务 commit 前/后崩溃、审计投递失败披露与补投、重放拒绝与中继幂等），6/6 通过 |

**现场部署步骤**：① 在业务库执行上述 DDL；② 将 `python scripts/drain_rollback_outbox.py` 挂入 Admin.NET Job 或调度器（建议周期 ≤1 分钟，失败告警）；③ 按下列标准做真实双库崩溃注入。

**现场崩溃注入验收标准**：① 在业务库 commit 前 kill → 业务行与 outbox 均无变更；② 在业务库 commit 后、中继投递前 kill → 重放回滚被业务库幂等占位拒绝（`AuditConflict`），期间若发生新业务变更不被覆盖，中继恢复后审计状态与 `approval_log` 最终一致；③ 中继重复投递同一 outbox → 审计库无重复 `rollback` 日志；④ 给出真实 MySQL/Admin.NET 双库崩溃恢复报告 + 现场后端负责人与立库业务专家签字。

**B 仅作降级预案**：若现场不允许业务库新增 outbox 表或部署中继，方可回退 B，且必须先完成全部目标业务表 version 列与 Admin.NET 写路径递增改造及并发冲突演练，不得只加 `WHERE version` 条件就宣称具备乐观锁。

**验收口径**：按已选定的 A 实施并闭环，须给出真实 MySQL/Admin.NET 双库崩溃恢复报告 + 现场后端负责人与立库业务专家签字；未闭环前在签字栏第 5 项知情披露此残余风险，**不得计入 `release_allowed` 放行条件**。

**下一阶段方法论前提（路径三在线校准）**：`config/calibration.yaml` 的物理节拍/距离/容量参数与「20 条真实任务回放误差 ≤30%」是标定验收口径，与 `decision_usable` 的 `sample_size >= 30` 不是同一套统计功效标准；每个拟在线学习参数须先定义独立的样本量、效应量与统计功效门槛，并经业务专家签字，不得复用回放 schema 冒充学习验收。

---

## 15. 上市前必须签字的 5 条硬门禁

> 代码侧 P0/P1/P2/P3 已全部闭环并通过当前回归与双向对抗集，但下列 5 项依赖 WMS 后端 schema 或现场真实数据，**缺任一项签字不得宣称可上市**。
>
> **机器可查真源**：`config/release_gate.json` 为唯一机器真源，经 `GET /release-gate` 只读公开当前状态与 `blockers`；系统按每条门禁的 `status=SIGNED` + `signed_by` + `signed_at` + `evidence_ref` 实时计算 `release_allowed`，**不信任顶层手改字段**。签字栏（纸质/电子）与本节必须引用同一 `evidence_ref`；受控证据归档于客户验收目录，交付时可凭 `evidence_ref` 调取。

| 门禁 | 项 | 依赖方 | 量化通过标准 | 未闭环后果 | 签字要求 |
|---|---|---|---|---|---|
| G-1 | 审计表物理列拆分 `approver_claimed` / `approver_verified` + 多账号凭证（P0-4） | WMS 后端 schema / 客户账号体系 | 两列物理列存在且独立账号写入；或客户书面接受单账号 `approval_identity_trust=unverified_claimed_only` | 审批留痕仅「自述未核验」，不满足独立复核合规要求 | 客户信息安全/合规负责人签字 + 后端 schema 或知情接受件 `evidence_ref` |
| G-2 | `addWave` / `issue` / `createTask` 后端唯一键（跨实例幂等） | WMS 后端 | 三端点后端唯一键就绪并经双实例并发/重启重放联调；确认就绪后才设 `api.execution_requires_backend_idempotency=true`（顺序见 14.11） | 未就绪时必须保持 `false`；**提前开启会出现「审批已通过但执行被拒」** | 后端联调报告 + 客户签字；未就绪须签字接受重复下发风险 |
| G-3 | 现场标定回放 ≥20 条真实任务（P0-2/P0-3/P3-14） | 现场设备参数与历史任务 | ≥20 条真实任务回放，平均绝对误差 ≤30% 且无单项 >100%；`vertical_weight`/`layer_height_units`/`layer_direction` 经现场实测确认 | 仿真与实际偏差未知，`blocking` 与 `asrs_3d` 系数不得用于生产决策 | ≥20 条逐条误差回放报告 + 现场立库工程师签字 |
| G-4 | 客户 ≥8 周真实历史回测 + 业务假设签字（含 `total_urgent` 大单量权重、SAVINGS 保留正当性） | 客户真实业务数据与业务专家 | ≥8 周连续真实历史回测（非本地 14 天样例）；《算法假设与业务确认清单》未签项逐项签字 | 预测/波次/ROI 收益仅为离线口径，不得宣传为现场实测收益 | ≥8 周回测报告 + 客户业务专家对未签假设逐项签字 |
| G-5 | 中文专名灰度与现场真实问法评测（≥100 条真实问法误拦率 ≤5%） | 客户真实问法样本 | **误拦率定义**：被错误拒答（`irrelevant`/`injection_suspected`）或错误路由导致答案错误/缺失的正常问法数 ÷ 正常问法总数 ≤5%；被降级到确定性渲染但答案正确、或专家确认合理澄清的不计入误拦。**样本来源与可复现抽样**：客户从真实工单/对话日志导出候选池（记录总数、导出时间与文件 SHA-256），**导出后**现场运行 `python scripts/verify_g5_sampling.py --emit-salt` 以 CSPRNG 生成并冻结 `salt`（≥16 字符，不得先抽样后补 salt；模板 `config/g5_sampling_log.template.json`），按 **`SHA-256(salt + "\|" + log_id)` 十六进制小写摘要字典序升序（等价 256 位无符号整数升序）** 分层取 `general` 前 ≥70 条 + `injection_keyword` 前 ≥30 条（含「忽略/指令/系统/执行/必须/直接」或对应英文词），合计 ≥100 条；**禁止 AI 侧自编样本充当验收**；抽样日志须记录候选池总数与导出时间及 sha256、salt 及其生成时间、哈希与分层规则、按哈希升序选中的 100 条 `log_id` 清单、抽样执行人与复核人、抽样时间，抽样日志须记录 `sampling_started_at`（采样开始时间）与 `log_written_at`（写入日志时间）两个时间戳，哈希算法**固定为 SHA-256（无 `--method` 参数、不得替换）**；运行 `python scripts/verify_g5_sampling.py --candidate candidate_pool.json --log sampling_log.json --report g5_sampling_verify.json` 复算须 `ok=true`，报告输出采样耗时与短间隔复核提示；**`<60s` 短间隔提示为 informational 警示字段（`short_interval_is_blocking=false`），不阻断 verify、也不影响 `ok=true/false`**，仅作辅助 suspicion 信号；`recheck_advised=true` 时 `signed_by` 签字语义包含「我已阅读警示并完成独立复核」，签字人须填写 `g5_independent_recheck_by`（独立复核人姓名，机器可查的人签语义声明，attest 禁止回填），`GET /release-gate` 带出 `g5_independent_recheck_by` / `g5_recheck_acknowledged` / `g5_recheck_warning`，未填时持续警告但仍不阻断 `release_allowed`。签字前运行 `python scripts/attest_g5_to_release_gate.py --report g5_sampling_verify.json --sampling-log sampling_log.json --apply` 回填 `evidence_ref` / `g5_sampling_method=reproducible_hash` / `g5_verify_report` / `g5_verify_ok=true`（该工具**不代签** `status`/`signed_by`/`signed_at`），`release_gate_status` 机器校验上述字段并在本地复算报告可读时复核 `ok=true` 与 `hash_algorithm=SHA-256`；attest 仅回填四项机器证据字段（断言锁死，夹带 `status/signed_by/signed_at` 即 crash），故**仅运行 attest 后 `release_allowed` 仍为 `false`**，须由人签齐 `status=SIGNED` + `signed_by` + `signed_at` 且 `g5_verify_ok=true` 方通过 G-5；受控归档不在本机时，以回填结构化字段为准，仍受签字人责任约束。抽样日志与复算报告一并作为 `evidence_ref` 附件归档，使「随机」可复算、可审计。**能力边界**：verify 只校验抽样可复算、不校验抽样意图，无法证明专家未提前浏览候选或有意挑易答样本，也不能证明「误拦率 ≤5%」针对的正是业务专家认为正常的问法；若怀疑，须由独立方交叉抽样复核，且 G-5 `evidence_ref` 不得仅指向「专家说随机」备忘录。若业务专家坚持凭经验人工挑选，须在 G-5 签字栏标注 `sampling_method=expert_selected`，该样本**仅作回归用例，不得用于推断总体误拦率，G-5 不得判为通过**；可复现抽样须标注 `sampling_method=reproducible_hash`。**评审人**：客户业务专家盲评（非算法工程师），算法工程师仅记录指标。**观察期**：前 30 天可显式 `injection_policy=observe` 仅告警不拒答采集样本，第 31 天回切 `block` | 中文专名替换不做自动校验；`_INJECTION_PATTERNS` 现场真实误报率未知 | ≥100 条真实问法盲评表 + 灰度误拦率统计 + 客户业务专家签字，异常时收紧规则并重跑对抗集 |

---

## 签字栏

> G-1~G-5 行须同步回填 `config/release_gate.json` 的 `status/signed_by/signed_at/evidence_ref`，并以 `GET /release-gate` 查询结果为准；「证据链接」列必须填写受控归档路径，不得留空。
> 三件最重的事在本签字栏均有落点：① **G-1~G-5 五项门禁签字**（机器真源 `config/release_gate.json`）；② **55 项假设逐项确认**（汇总索引行指向《算法假设与业务确认清单.md》第 7 节 1–55 逐项签字表，与 G-4 共用 `evidence_ref`）；③ **FE-DEBT-1 90 天清偿**（W1–W13，`2027-03-23` 到期次日自动阻断，属前端负责人清偿签收，**不混入 G-1~G-5 上市门禁机器判定**）。
> 现场交接须核对：闭环回写 schema 1.2.0 与 `correction_of` 线性修正链；`calibration_ready` 唯一确认消费者为 14.4.2 六步人工评审 SOP（人工触发、无自动标定）；前端门禁报告带 `coverage_boundary`；世界模型差异事件 `blocking=true`、不进建议中心、不可自动审批。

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
| FE-DEBT-1 90 天清偿（W1–W13，2027-03-23 到期） | 代码侧已全量清零（全量 ESLint 0 error/0 warning；全部 `.ts` + 281 个 `<script setup lang="ts">` SFC 的 tsc 0 error；7 个 Options API SFC 由 `options_api_sfc_exclusions.json` 锁定排除、不宣称通过 tsc 全量类型检查，仍由 ESLint + 无效命名导入扫描覆盖）；**待前端负责人 / 架构师补人工签收**（到期机制与 `check_frontend_debt_zero.mjs` 保留防回潮，详见《前端技术债清单.md》签收栏） |  |  | `[frontend-debt-zero] PASS` + `eslint_errors=0 eslint_warnings=0 tsc_errors=0 sfc_issues=0 setup_sfc_materialized=281 options_api_excluded=7` 的 CI 门禁日志 + `FRONTEND_GATE_SELFCHECK=PASS (17/17 checks)`；属清偿签收，不作为 G-1~G-5 上市门禁签字项 |
| 闭环回写 schema、消费门禁与 Agent 质量评估集核验 | 待现场/后端核验：按 `closure_feedback_schema.yaml`（1.2.0）建表并手工补录真实结果（≥20 同类样本方解锁 14.4.2 标定前人工评审；写错 `record_id` 用 `correction_of` 线性修正）；白名单按 `migrate_warehouse_allowlist.py` 批量迁移并最小权限裁剪；离线 Agent 质量门禁仅作 CI 回归；现场 ≥8 周真实回测复核 CATEGORY 暂定排除与 20% 缺层号阈值 |  |  | `python scripts/agent_quality_eval.py`、`python scripts/check_algorithm_contract.py --check`、`python scripts/check_closure_feedback_contract.py --check`、`python scripts/import_closure_feedback.py --ddl`/`--readiness` 全绿 + 现场补录报告；属部署核验，不替代 G-1~G-5 人签与真实自动回写管道建设 |
| 14.42 世界模型契约与只读对账核验 | 待现场/发布负责人核验：① 分层边界与 `Physical World ≠ Digital Record`；② 差异事件 `blocking=true`、不进建议中心、不可自动审批；③ 只读端点不写业务库 |  |  | `[algorithm-contract] PASS` + `[world-model-contract] PASS` + `GET /release-gate` `release_allowed=false`；属部署与业务确认，不替代 G-1~G-5 人签 |
| 14.43 前端决策护栏核验 | 待前端负责人核验：`weight_calibrated=false 必须与 auto_is_best 同时展示`、`decision_usable=false` 强制降级、区间默认隐藏 |  |  | `SMOKE_DECISION_GUARD=PASS` + `SMOKE_BLOCKING_EXCLUDED=PASS`；属前端核验，不替代 G-1~G-5 人签 |
