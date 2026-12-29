# G-1 现场签字模板：单账号知情接受 / 审计列拆分

- 门禁真源：`config/release_gate.json::gates[id=G-1]`
- 签字角色：客户信息安全/合规负责人（路径 B 另需 WMS 后端负责人）
- 受控归档路径（填写后与 `config/release_gate.json::G-1.evidence_ref` 保持一致）：`controlled://acceptance/G-1/signoff.pdf`

## 路径 A：本期单账号口径知情接受

客户确认并书面接受以下边界（真源 `config/auth_scope.yaml`）：

| 项 | 当前事实 | 客户确认 |
|---|---|---|
| 权限模式 | `auth_mode=single_service_account`，不做用户级权限校验 | ☐ 知悉并接受 |
| 写库凭证 | `WMS_API_TOKEN` 服务账号令牌 + 审批留痕 | ☐ 知悉并接受 |
| 操作人身份 | `operator_identity=self_declared_unverified`，`approval_identity_trust=unverified_claimed_only` | ☐ 知悉并接受 |
| 审计字段 | `operator_claimed` / `service_account` / `warehouse_scope` / `query_scope` / `decision_timezone` | ☐ 知悉并接受 |
| 范围外 | 多账号模式属范围外，切换 `WMS_AUTH_MODE=multi_account` 即触发 M-1 恒 BLOCKED（签字不可替代） | ☐ 知悉并接受 |

## 路径 B：多账号升级（仅当客户要求用户级隔离时适用）

- WMS 后端审计表物理拆分 `approver_claimed` / `approver_verified` 两列；
- 由独立账号写入 `approver_verified`，附 schema 变更脚本 + 独立账号联调记录；
- 同时满足 M-1 的 RBAC/ABAC 行级策略、SQL Adapter 强制 user/role/warehouse scope、越权测试与审计字段联调。

## 签字栏（由对应角色手工填写；AI 不得代填）

| 字段 | 填写 |
|---|---|
| 选择路径 | A / B |
| 签字人姓名（`signed_by`） | |
| 职务 / 部门 | |
| 签字时间（`signed_at`） | |
| 受控证据路径（`evidence_ref`） | |
| 证据文件 SHA-256（`evidence_sha256`，本机可读时必填） | |
| 客户意见 / 附加条件 | |
