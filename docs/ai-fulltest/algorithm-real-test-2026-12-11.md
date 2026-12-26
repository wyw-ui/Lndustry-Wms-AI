# 算法真实环境全量测试报告

- 执行时间：2026-12-11T13:30:24
- 测试入口：真实 `POST http://127.0.0.1:8100/chat`，真实 MySQL、真实 `qwen2.5:14b`；历史批次使用 WMS 登录 token，当前 api 写库口径为服务账号令牌 `WMS_API_TOKEN`
- 登录账号：superAdmin.NET；token：eyJhbGci...lJs8（已脱敏）
- 健康状态：ok；模型：qwen2.5:14b / ollama / `<LLM_BASE_URL 注入地址，已脱敏>`
- 汇总：{'total': 14, 'pass': 14, 'warn': 0, 'fail': 0}

## 逐项结果

| 状态 | 能力 | 预期工具 | 提问原文 | 实际命中 | 条数 | 耗时 | 问题 |
|---|---|---|---|---|---:|---:|---|
| PASS | 波次组合 | `suggest_waves` | 生成波次建议 | suggest_waves | 2 | 9.37s | 无 |
| PASS | 库位分配 | `suggest_locations` | 物料 AI-MOTOR-01 推荐上架库位 | suggest_locations | 5 | 4.45s | 无 |
| PASS | 货位优化 | `suggest_reslot` | 货位优化建议 | suggest_reslot | 5 | 11.99s | 无 |
| PASS | 需求预测 | `forecast_demand` | 预测未来7天需求 | forecast_demand | 1 | 2.81s | 无 |
| PASS | 缺货预测 | `predict_stockout` | 哪些物料会缺货 | predict_stockout | 1 | 3.43s | 无 |
| PASS | 补货建议 | `suggest_replenishment` | 生成补货建议 | suggest_replenishment | 1 | 4.51s | 无 |
| PASS | 跨仓调拨 | `suggest_transfer` | 跨仓调拨建议 | suggest_transfer | 1 | 4.76s | 无 |
| PASS | 人力预测 | `forecast_labor` | 人力需求预测 | forecast_labor | 1 | 4.81s | 无 |
| PASS | 异常检测 | `detect_anomalies` | 异常检测 | detect_anomalies | 50 | 19.82s | 无 |
| PASS | 履约风险 | `predict_fulfillment_risk` | 履约风险 | predict_fulfillment_risk | 2 | 5.93s | 无 |
| PASS | 设备维护 | `predict_maintenance` | 设备维护预测 | predict_maintenance | 5 | 20.35s | 无 |
| PASS | 拣货路径 | `suggest_pick_path` | 拣货路径怎么走 | suggest_pick_path | 1 | 5.82s | 无 |
| PASS | 后台上架最终推荐 | `wms_recommend_putaway` | 入库单876256749105221上架放哪个库位 | wms_recommend_putaway | 1 | 2.33s | 无 |
| PASS | 后台拣货最终推荐 | `wms_recommend_pick` | 波次876248887148613从哪个库位拣货 | wms_recommend_pick | 5 | 1.41s | 无 |

## 失败项

无。

## 需关注项

无。

## 判定口径

- PASS：意图命中目标算法工具，工具返回 ok=true，单条调用，无技术字段泄漏，且返回非空结果。
- WARN：算法真实执行成功但返回 0 条结果，通常是业务数据不足或过滤条件过严，需要业务确认，不等同于代码错误。
- FAIL：意图未命中、工具执行失败、返回状态异常、结果结构异常、回答泄漏技术字段或出现禁用表达。

## 前端展示核验

- 在已登录前端 AI Copilot 点击“预测未来7天需求”，正常返回中文预测结果与只读确认提示。
- 之前出现的“无法连接 AI 服务（8100）”已消失，建议中心同步出现对应建议记录。

完整原始证据（含每条工具参数、返回摘要、建议中心记录数）见同目录 JSON 文件。
