# G-2 现场联调模板：addWave / issue / createTask 后端唯一键

- 门禁真源：`config/release_gate.json::gates[id=G-2]`
- 责任角色：WMS 后端负责人 + 客户代表
- 受控归档路径：`controlled://acceptance/G-2/backend_idempotency_report.pdf`
- AI 侧现状（**不得夸大**）：`api.idempotency.enabled=true`、`apply_contract_refs=["wmsAiExecution.create"]`、`api.execution_requires_backend_idempotency=false`（仅 `wmsAiExecution.create` 有 `Idempotency-Key` + `uk_wms_ai_execution_idem` + `bySuggestion` 读回；`refreshTotal` 禁止自动重试）。

## 1. 后端唯一键登记

| 端点 | 唯一键字段 / 索引 DDL | 冲突时返回 | 后端确认 |
|---|---|---|---|
| `wmsWave.addWave` | | | |
| `wmsWave.issue` | | | |
| `wmsRack3D.createTask` | | | |

## 2. 双实例并发 / 重启重放联调矩阵（现场逐条实测填写）

| 用例 | 端点 | 双实例并发同键 | 重启后重放 | 期望结果 | 实测结果 | 证据文件 / 时间 |
|---|---|---|---|---|---|---|
| 1 | `wmsWave.addWave` | ☐ | ☐ | 仅 1 条业务单据，无重复下发 | | |
| 2 | `wmsWave.issue` | ☐ | ☐ | 仅 1 条业务单据，无重复下发 | | |
| 3 | `wmsRack3D.createTask` | ☐ | ☐ | 仅 1 条业务单据，无重复下发 | | |
| 4 | `wmsAiExecution.create` | ☐ | ☐ | 超时 unknown / 读回命中即回放原工单 | | |

## 3. 配置口径决策（二选一）

- ☐ 后端唯一键联调通过 → 设 `api.execution_requires_backend_idempotency=true`；
- ☐ 暂不启用 → 保持 `false`，客户书面接受多实例重复下发风险（G-2 签字须写明该风险接受）。

## 4. 签字栏（AI 不得代填）

| 字段 | 填写 |
|---|---|
| WMS 后端负责人（`signed_by`） | |
| 客户代表 | |
| 签字时间（`signed_at`） | |
| 受控证据路径（`evidence_ref`） | |
| 联调结论 / 风险接受说明 | |
