# G-4 现场签字模板：≥8 周真实历史回测 + 业务假设逐项确认

- 门禁真源：`config/release_gate.json::gates[id=G-4]`
- 责任角色：客户业务专家
- 受控归档路径：`controlled://acceptance/G-4/backtest_report.pdf` 与 `controlled://acceptance/G-4/assumptions_signoff.pdf`
- 当前本地证据仅为 14 天样例（movements 132，留出仅 3 SKU / 11 标签，`insufficient_power`、全局 `decision_usable=false`；WMAPE 18.7% / MAPE 21.5%，区间 pinball 1.572>1 仅经验包络），**不得替代现场 ≥8 周真实回测**。

## 1. ≥8 周真实历史回测登记

| 项 | 现场填写 |
|---|---|
| 数据时间范围（连续 ≥8 周） | |
| 数据导出时间 / 文件 SHA-256 | |
| 订单 / 库位 / SKU / 移动行数 | |
| 留出评估 SKU 数与标签数（须复核统计功效） | |
| WMAPE / MAPE / bias / pinball / 覆盖率 | |
| 回测脚本与版本 / 报告路径 | |
| 是否达到业务误差上限 | ☐ 是 ☐ 否（说明降级处置） |

## 2. 重点假设逐项确认（完整 55 项见 `docs/算法假设与业务确认清单.md` 第 7 节）

| 假设 | 现场确认结论 | 签字人 |
|---|---|---|
| `total_urgent` 大单量权重与 `large_batch_veto_threshold=50.0` | | |
| SAVINGS 保留正当性（连续 ≥2 个批次各自严格 >10% 才降级 `diagnostic_only`，非累计） | | |
| 物料命名规范与层号方向（`asrs_layer_direction`） | | |
| 业务日切 / 夜班跨日归属（`WMS_DECISION_TIMEZONE`） | | |
| 预测区间使用口径（经验包络非统计置信区间，不得作为补货决策依据） | | |
| 其余 50 项逐项确认（索引至清单第 7 节 1–55 签字表） | | |

## 3. 签字栏（AI 不得代填）

| 字段 | 填写 |
|---|---|
| 客户业务专家（`signed_by`） | |
| 职务 / 部门 | |
| 签字时间（`signed_at`） | |
| 受控证据路径（`evidence_ref`，与 G-4 共用） | |
| 结论与保留条件 | |
