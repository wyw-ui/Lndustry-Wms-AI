# 建议去重：垃圾清理 + 大规模数据压测报告

生成时间：2026-12-11 14:58
执行脚本：`scripts/rebuild_audit_clean.py --apply --clean-only`（清理，历史一次性脚本已删除）、`scripts/massive_dedupe_test.py`（压测，保留）

## 背景

用户反馈建议列表仍有"跨天重复"。全量扫描真实库（95 行）发现根因：此前去重**只合并 pending 状态**，已 rejected/executed/failed 的历史快照仍在数据库跨天堆积——`suggest_waves` 41 条跨 5 天、`wms_recommend_pick` 11 条跨 2 天，全部 rejected。用户选择"同一业务对象无论状态只留最新一条"。

## 一、真实库垃圾清理

| 项目 | 数值 |
|---|---|
| 清理前总行数 | 95 |
| 删除的旧重复（每个身份只留 id 最大一条） | 55 条 |
| 一并删除的审批日志 | 120 条 |
| 清理后总行数 | **40** |
| 按身份重复数 | **0** |
| 备份 | `ai_suggestion_bak_20261211_145831` / `ai_approval_log_bak_20261211_145831` |

清理后 `suggest_waves` 从 41→3、`wms_recommend_pick` 从 11→2；每个类型、每个业务身份只保留最新一条。保留的 9 条 rejected/failed 是各自身份组里的最新记录（作为决策痕迹）。

## 二、大规模压测（独立库，不碰真实数据）

**规则**：14 种建议类型，每种 20 个业务对象 × 每对象 10 次快照 = 每种 200 次写入，共 **2800 次写入**。快照之间刻意变化：库位、评分、日期、字段完整度（中英文异构、有无 sku_id）、版本元信息、嵌套结构。去重后每种类型应恰好剩 20 条。

| 类型 | 写入 | 去重后 | 身份数 | 结果 |
|---|---|---|---|---|
| detect_anomalies | 200 | 20 | 20 | PASS |
| forecast_demand | 200 | 20 | 20 | PASS |
| forecast_labor | 200 | 20 | 20 | PASS |
| predict_fulfillment_risk | 200 | 20 | 20 | PASS |
| predict_maintenance | 200 | 20 | 20 | PASS |
| predict_stockout | 200 | 20 | 20 | PASS |
| suggest_locations | 200 | 20 | 20 | PASS |
| suggest_pick_path | 200 | 20 | 20 | PASS |
| suggest_replenishment | 200 | 20 | 20 | PASS |
| suggest_reslot（嵌套结构） | 200 | 20 | 20 | PASS |
| suggest_transfer | 200 | 20 | 20 | PASS |
| suggest_waves | 200 | 20 | 20 | PASS |
| wms_recommend_pick（中文字段） | 200 | 20 | 20 | PASS |
| wms_recommend_putaway（中英文异构） | 200 | 20 | 20 | PASS |
| **合计** | **2800** | **280** | **280** | **全部 PASS** |

结论：零跨天重复、零误合并、同身份 id 稳定、内容刷新到最新。

## 三、读取层保障（API 全局去重）

新增 `AuditStore.list_deduped()`：SQL 层按 `identity_hash` 分组取每组 `MAX(id)`（最新一条），与状态无关。`GET /suggestions` 改用它，从数据源头保证：

- 同身份跨天/跨状态只返回一条最新记录
- 不受 `limit` 截断影响（旧快照不再占用名额）
- 数据库记录与审计日志全部保留，仅展示层去重

真实库验证：

- 不带状态筛选：API 返回 26 条，重复身份 **0**
- `status=pending`：返回 17 条，重复身份 **0**

## 验证汇总

- 完整 pytest（当时历史批次）：213 passed；当前批次以 `437 passed, 1 warning` 为准
- 身份算法单元测试：10 passed（含嵌套结构、1000 对象零碰撞）
- 大规模压测：2800 写入 → 280 条，14/14 类型 PASS
- 真实库：40 行、按身份重复 0
- `git diff --check`、前端类型检查：通过
