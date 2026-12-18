# OCR 真实数据样本准确率报告

- 数据来源：真实 MySQL 入库单/出库单字段；金额与发票号为派生测试值（真实库无金额字段）
- 样本类型：按单据版式渲染的打印体图片，**不是现场拍照/手写单据**
- 准确率口径：字段值完全一致算命中，只验证 OCR + 字段抽取规则链路
- 字段级准确率：100.0%（32/32）

## 一致场景（同一真实入库单数据）

- 三单核对结论：pass（拦截 0 项，需复核 0 项）
- 样本图片：case1_receipt.png、case1_shipment.png、case1_invoice.png

- receipt 抽取：{"doc_no": "RK-20261210-0001", "date": "2026-12-11", "sku_code": "AI-MOTOR-01", "sku_name": "AI模拟电机", "quantity": "50"}
- shipment 抽取：{"doc_no": "RK-20261210-0001", "date": "2026-12-11", "sku_code": "AI-MOTOR-01", "sku_name": "AI模拟电机", "quantity": "50", "amount": "625.00"}
- invoice 抽取：{"doc_no": "FP-RK-20261210-0001", "date": "2026-12-11", "sku_code": "AI-MOTOR-01", "sku_name": "AI模拟电机", "amount": "625.00"}

## 差异拦截场景（收货单与真实出库单混用）

- 三单核对结论：block（拦截 2 项，需复核 0 项）
- 样本图片：case2_receipt.png、case2_shipment.png、case2_invoice.png

- receipt 抽取：{"doc_no": "RK-20261210-0001", "date": "2026-12-11", "sku_code": "AI-MOTOR-01", "sku_name": "AI模拟电机", "quantity": "50"}
- shipment 抽取：{"doc_no": "CK-20261201-0001", "date": "2026-12-01", "sku_code": "sku1", "sku_name": "电机", "quantity": "10", "amount": "99.00"}
- invoice 抽取：{"doc_no": "FP-CK-20261201-0001", "date": "2026-12-01", "sku_code": "sku1", "sku_name": "电机", "amount": "99.00"}

## 边界

- 现场拍照、手写、褶皱、光照、印章遮挡等场景未覆盖，不得用本报告承诺现场准确率。
