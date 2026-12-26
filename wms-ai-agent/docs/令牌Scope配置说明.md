# 令牌 Scope 配置说明（服务账号能力边界）

> 2026-12-22 补。本说明与《生产化改造交付说明》§决策 1 配套，**不改变现场单账号口径**。
> 核心边界：scope 是**服务账号能力边界**（令牌能调哪些端点、哪些仓库），不是用户身份权限；现场仍只有一个账号、审批只留痕、不做用户级权限校验与双人复核。

## 1. 鉴权能力现状（已落地）

`app/security.py` 从 `config/api-contract.json` 推导 49 个端点的最低角色（29 read / 6 write / 5 approve / 5 admin / 2 write-audit-only / 1 write-preview / 1 write-simulation；第 38 轮新增 `/metrics/catalog`、`/calibration`、`/suggestions/{id}/rollback-capability`、`/analytics/roi/ab-significance`（第 39 轮已逐条验证契约与 ACL 角色一致）），按段模板匹配并取最高角色：

- `AI_AUTH_MODE=static` 时，`AI_API_TOKENS` 支持每个令牌配置 `id`、`roles`、`warehouses`、`user`；
- 角色不足返回 **403**，令牌无效返回 **401**；
- **仓库白名单运行时强制（第 49 轮 fail-closed）**：`warehouses` **必须显式声明非空**；空白名单不再等价「服务级全仓」——`EXECUTION_MODE=api` 启动校验直接拒绝未声明仓码的静态令牌，鉴权中间件对空 `warehouses` 的 principal 直接返回 **403**（`Principal.allows_warehouse` 与 `merge_query_scope()` 同步 fail-closed）；非空时 header `X-Warehouse-Code` 或 query `warehouse_code`/`warehouseCodes` 显式越权直接 **403**，JSON body 中的仓库范围由 `merge_query_scope()` 取交集，并在 `query_scope_var` SQL 层强制过滤，请求体无法自行扩大权限；
- 每次鉴权通过注入 `request.state.audit_context = {token_id, request_id, client_ip, roles, warehouses}`，响应头带 `X-Request-Id`，审批执行时落库到 `execution_result.audit_context`；
- **结论**：scope 是服务账号能力边界的运行时访问控制（角色 403 + 仓库越权 403 + 数据层交集过滤），不是用户身份级 RBAC；单账号口径不变。
- `EXECUTION_MODE=api` 要求 `AI_AUTH_MODE` 为 `static` 或 `backend`，否则拒绝启动。

### 读/写 token 分离配置示例（static 模式）

```json
{
  "wms-read-<token>": {
    "id": "ai-readonly", "user": "ai-service",
    "roles": ["read"], "warehouses": ["WH1", "WH2"]
  },
  "wms-write-<token>": {
    "id": "ai-write", "user": "ai-service",
    "roles": ["read", "write", "approve"], "warehouses": ["WH1", "WH2"]
  },
  "wms-admin-<token>": {
    "id": "ai-admin", "user": "ai-service",
    "roles": ["read", "write", "approve", "admin"], "warehouses": ["WH1", "WH2"]
  }
}
```

- 只读巡检、查询、报表、前端只读入口使用 `wms-read-*`；`/metrics*` 仅 `ai-admin` 可用。
- 写执行、审批留痕入口使用 `wms-write-*`；`WMS_API_TOKEN`（AI 服务调 Admin.NET 写接口的令牌）单独配置并与 `ai-write` 分离，不复用前端令牌。
- 仓库白名单按现场实际仓码填写，**必须非空**；不填或空数组在 `EXECUTION_MODE=api` 拒绝启动、在鉴权运行时返回 403（第 49 轮由 fail-open 收紧为 fail-closed，避免现场忘配即全仓可写）。

## 2. AI 服务调用 WMS API 的全部执行映射点

真源：`config/api-contract.json` 的 `executionMappings`（12 类建议）；`config/execution.api_realtime.yaml` 为 api 真实回写联调专用配置，全部写端点用 `contract_ref` 解析，AI 永不直调 `wmsInventory.refreshTotal`。

| 建议类型 | WMS 端点 | 幂等口径 |
|---|---|---|
| `suggest_waves` | `wmsWave.addWave`, `wmsWave.issue` | 重复确认前先查 execution-trace / 执行单；**业务级去重，未接统一 Idempotency-Key** |
| `suggest_locations` | `wmsRack3D.createTask` | locationId+containerCode+建议ID去重；业务级 |
| `suggest_reslot` | `wmsRack3D.createTask` | from+to+建议ID去重；业务级 |
| `suggest_replenishment` | `wmsAiExecution.create` | `idemKey=suggestionId:actionType:skuCode`；**统一 Idempotency-Key + 读回** |
| `predict_stockout` | `wmsAiExecution.create` | 同上 |
| `suggest_transfer` | `wmsAiExecution.create` | 同上 |
| `forecast_demand` | `wmsAiExecution.create` | `idemKey=suggestionId:actionType` |
| `forecast_labor` | `wmsAiExecution.create` | `idemKey=suggestionId:actionType` |
| `detect_anomalies` | `wmsAiExecution.create` | `idemKey=suggestionId:actionType:docNo` |
| `predict_fulfillment_risk` | `wmsAiExecution.create` | `idemKey=suggestionId:actionType:orderNo` |
| `predict_maintenance` | `wmsAiExecution.create` | `idemKey=suggestionId:actionType:deviceCode` |
| `suggest_pick_path` | `wmsAiExecution.create` | `idemKey=suggestionId:actionType:waveNo` |

**不得混为一谈**：`wmsAiExecution.create` 已具备统一 `Idempotency-Key` + 按建议读回；`wmsWave.addWave / issue` 与 `wmsRack3D.createTask` 仅为业务级去重；`wmsInventory.refreshTotal` 是覆盖重算、非幂等空操作，AI 永不直接调用，调用前须备份 `wms_inventory`。文档与 UI 不得把「业务级去重」宣传成「通用幂等」。

## 3. 写入护栏与 scope 的衔接

- 所有写映射须经 `GET /suggestions/{id}?preview=1` 干跑（13 项清单、只读 precheck、`pending_field` 不视为通过），再经人工审批端点执行；
- `ApiExecutor` 写前执行 precheck → 幂等拦截 → 按 suggestion_id 读回 → 执行前快照 → **postcheck 读回端点校验（第 49 轮 fail-closed：api 模式缺 postcheck 禁止启动，执行器写前直接拒绝写库）** → 写请求 → 执行后 postcheck 读回；`config/execution.api_realtime.yaml` 已为全局与三个直写映射配置 `contract_ref` 读回端点；
- `/chat` 27 个工具全只读，approve/rollback/cancel/retry 不进 LLM 工具集；
- 审计记录须能关联 `token_id` / `request_id` / `client_ip` / `suggestion_id` / 参数快照 / 前后快照，现场可与 ERP/WMS 单据交叉核对。

## 4. 验收用例

| # | 用例 | 期望 |
|---|---|---|
| 1 | `wms-read-*` 调任一 write / approve / admin 端点 | 403 |
| 2 | `wms-admin-*` 调 `/metrics` | 200；`wms-write-*` 调 `/metrics` | 403 |
| 3 | `warehouses=["WH1"]` 的令牌请求 `warehouse_codes=["WH2"]` | 结果被限制在 WH1，不得越权 |
| 3a | `warehouses=["WH01"]` 的令牌带 `X-Warehouse-Code: WH99` 或 `?warehouse_code=WH99` | **403**（`test_read_write_token_scope_and_audit_context` 锁定） |
| 4 | 读 token 调 `POST /events/ingest` | 403（该端点 risk=write） |
| 5 | 审批后 `execution_result.audit_context` 含 `token_id/request_id/client_ip/roles/warehouses`，且响应头 `X-Request-Id` 一致 | 可追溯（`test_approve_persists_token_audit_context` 锁定） |
| 6 | read token 读 `/suggestions/{id}/log`、`/execution-traces`、`/suggestions/{id}/execution-trace` | `audit_context.token_id` 打码、`client_ip` 隐藏；approve/admin 完整（`test_audit_context_is_redacted_for_read` 锁定） |
| 7 | 现场部署检查 `AI_API_TOKENS` | 至少三个**独立** token，不得单 token 配 read+write+admin 多角色；每个 token 的 `warehouses` 必须非空；读 token 调写端点 403、写 token 调 admin 端点 403，现场截图留证 |
| 8 | `EXECUTION_MODE=api` 且令牌 `warehouses` 为空/缺省 | 启动校验失败；绕过启动校验直调鉴权中间件返回 403（`test_warehouse_whitelist_empty_fail_closed` 锁定） |
| 9 | `EXECUTION_MODE=api` 且某写映射缺 postcheck | 启动校验 `StartupConfigError`；执行器写前拒绝写库并返回 `postcheck_fail_closed=true`（`test_postcheck_missing_fail_closed` 锁定） |

> 单账号现场下 token 分离是**服务账号能力边界**（避免读凭据泄露即获得写权限），不是用户身份级 RBAC；现场单账号口径不变。若现场未来改为多账号，须重新启用用户级权限校验与审批人身份认证，属于另立范围。
