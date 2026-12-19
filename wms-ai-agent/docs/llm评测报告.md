# WMS AI LLM 评测报告

> 与 `model_regression_matrix.yaml` 的 12 条定锚问法互补：本报告覆盖口语化/指代/歧义、意图分类器与防幻觉对抗集。
> 本地对抗集可无模型运行；泛化与意图集必须连接真实 LLM 才有效，未连接时明确标注「未实测」。

- 对抗集：10/10 = 100%，门槛 100%，结论 PASS

## 1. 防幻觉三层白名单对抗集（本地可执行）

| 用例 | 守卫 | 期望检出 | 实际检出 | 结果 |
|---|---|---|---|---|
| 数字幻觉_凭空数量 | has_hallucinated_number | 是 | 是 | PASS |
| 数字幻觉_千分位归一化 | has_hallucinated_number | 否 | 否 | PASS |
| 编码幻觉_编造SKU | has_hallucinated_entity | 是 | 是 | PASS |
| 编码白名单_用户问题里的编码 | has_hallucinated_entity | 否 | 否 | PASS |
| 编码白名单_多段库位 | has_hallucinated_entity | 否 | 否 | PASS |
| 状态矛盾_高风险说成低风险 | has_contradictory_status | 是 | 是 | PASS |
| 状态不误伤_降低风险 | has_contradictory_status | 否 | 否 | PASS |
| 状态一致_高风险说高风险 | has_contradictory_status | 否 | 否 | PASS |
| 状态矛盾_严重度高说成低 | has_contradictory_status | 是 | 是 | PASS |
| 数字不误伤_中文序数词 | has_hallucinated_number | 否 | 否 | PASS |

- 泛化集：主模型直选 14/20 = 70%；按生产路由语义兜底后 19/20 = 95%，门槛 75%
- 兜底仅覆盖「无工具调用 / 非法工具名」；「选错但工具名合法」在生产中不会被纠正。
- 样本量提示：20 条泛化问法仅作趋势参考，不构成准确率保证；现场验收前必须用客户 50-100 条真实问法重跑。
- 分类器准确率仅在触发兜底的子集内统计，不是全量问法准确率。
- 意图集：12/12 = 100%，门槛 80%

## 2. 泛化集（真实 LLM，生产路由语义）

| 问法 | 期望工具 | 主模型直选 | 直选分类 | 兜底后 | 结果 |
|---|---|---|---|---|---|
| K01 那个料还有多少能用？ | query_inventory | (无工具调用) | 无工具调用 | query_inventory | PASS |
| 刚才那个物料还能撑几天 | predict_stockout | (无工具调用) | 无工具调用 | predict_stockout | PASS |
| 帮我看看电池类的库存 | query_inventory | inventory_summary | 选错但合法 | inventory_summary | FAIL |
| 哪个仓的齿轮快没了 | predict_stockout | (无工具调用) | 无工具调用 | predict_stockout | PASS |
| 这两天要补多少货 | suggest_replenishment | suggest_replenishment | 直选正确 | suggest_replenishment | PASS |
| 电机放哪儿合适 | suggest_locations | suggest_locations | 直选正确 | suggest_locations | PASS |
| 波次怎么分比较好 | suggest_waves | suggest_waves | 直选正确 | suggest_waves | PASS |
| 拣货路线给一条 | suggest_pick_path | suggest_pick_path | 直选正确 | suggest_pick_path | PASS |
| 仓库里有哪些货架 | list_records | list_records | 直选正确 | list_records | PASS |
| 设备现在什么情况 | opcua_device_status | opcua_device_status | 直选正确 | opcua_device_status | PASS |
| 哪台机器该保养了 | predict_maintenance | predict_maintenance | 直选正确 | predict_maintenance | PASS |
| 今天单子会不会来不及 | predict_fulfillment_risk | predict_fulfillment_risk | 直选正确 | predict_fulfillment_risk | PASS |
| AI-BATTERY-01 七天要多少 | forecast_demand | forecast_demand | 直选正确 | forecast_demand | PASS |
| 从一号库位到二号库位怎么走 | suggest_pick_path | suggest_pick_path | 直选正确 | suggest_pick_path | PASS |
| 库存总量是多少 | inventory_summary | inventory_summary | 直选正确 | inventory_summary | PASS |
| 昨天动了哪些货 | stock_movements | stock_movements | 直选正确 | stock_movements | PASS |
| 不同仓库之间能不能调点货 | suggest_transfer | (无工具调用) | 无工具调用 | suggest_transfer | PASS |
| 最近有没有什么异常 | detect_anomalies | detect_anomalies | 直选正确 | detect_anomalies | PASS |
| 人手够不够 | forecast_labor | (无工具调用) | 无工具调用 | forecast_labor | PASS |
| 入库单 876256749105221 应该放哪个库位 | wms_recommend_putaway | wms_recommend_putaway | 直选正确 | wms_recommend_putaway | PASS |

## 2.1 泛化集直选失败分类与兜底适用范围

| 分类 | 条数 | 生产语义 |
|---|---|---|
| 直选正确 | 14 | 不触发分类器 |
| 选错但合法 | 1 | 生产中不触发分类器，计为失败 |
| 无工具调用 | 5 | 触发分类器，可纠正 |
| 非法工具名 | 0 | 触发分类器，可纠正 |
| 直选失败合计 | 6 | = 选错但合法 + 无工具调用 + 非法工具名 |
| 分类器实际触发 | 5 | 仅为可触发子集 |
| 分类器选对 | 5 | 触发兜底且命中期望工具 |
| 分类器选错 | 0 | 触发兜底但未命中期望工具 |
| 分类器无结论 | 0 | 触发兜底但输出不可用 |
| 样本量提示 | 20 | 20条仅作趋势参考，不构成准确率保证 |

> 旧版评测曾在「选错但工具名合法」时也调用分类器，因此得到 20/20；那不是生产行为。本报告的兜底命中率只代表「无调用/非法名」子集，选错合法工具必须算失败。

## 3. 意图分类器（真实 LLM）

| 问法 | 期望工具 | 分类器输出 | 直选分类 | 兜底后 | 结果 |
|---|---|---|---|---|---|
| 帮我看看 K01 那个料还有多少能用 | query_inventory | query_inventory | 直选正确 | query_inventory | PASS |
| 哪个物料快断货了 | predict_stockout | predict_stockout | 直选正确 | predict_stockout | PASS |
| 给我补货建议 | suggest_replenishment | suggest_replenishment | 直选正确 | suggest_replenishment | PASS |
| 这个货放哪个库位 | suggest_locations | suggest_locations | 直选正确 | suggest_locations | PASS |
| 波次怎么组合 | suggest_waves | suggest_waves | 直选正确 | suggest_waves | PASS |
| 走哪条拣货路线 | suggest_pick_path | suggest_pick_path | 直选正确 | suggest_pick_path | PASS |
| 未来七天需求预测 | forecast_demand | forecast_demand | 直选正确 | forecast_demand | PASS |
| 哪些订单有延迟风险 | predict_fulfillment_risk | predict_fulfillment_risk | 直选正确 | predict_fulfillment_risk | PASS |
| 设备什么时候保养 | predict_maintenance | predict_maintenance | 直选正确 | predict_maintenance | PASS |
| 设备实时状态 | opcua_device_status | opcua_device_status | 直选正确 | opcua_device_status | PASS |
| 物料档案有哪些 | list_records | list_records | 直选正确 | list_records | PASS |
| 每个物料库存汇总 | inventory_summary | inventory_summary | 直选正确 | inventory_summary | PASS |

## 4. 覆盖边界

- 定锚问法与泛化问法是两个集合：前者防回归，后者才反映真实口语化体验。
- 对抗集只覆盖数字、业务编码、风险/严重度状态三层；中文专名替换不做自动校验（误伤风险高）。
- 模型升级时必须同时跑 `model_regression.py` 与本脚本 `--live`，否则不得声称模型已验收。
