-- AI 建议确认执行工单（业务库 admin_wms_biz）
-- 用途：预测/预警/异常/路径/维护等无直接业务单据的建议，确认后真实落库为待处理工单。
-- 幂等：uk_wms_ai_execution_idem(idem_key) 保证重复确认不产生重复工单。
-- 执行方式：mysql -h 127.0.0.1 -P 3306 -u root -p admin_wms_biz < sql/ai_execution_order.sql

CREATE TABLE IF NOT EXISTS `wms_ai_execution_order` (
  `id` bigint NOT NULL COMMENT '主键Id（EntityBase 雪花ID）',
  `order_no` varchar(32) NOT NULL COMMENT '执行单号',
  `idem_key` varchar(128) NOT NULL COMMENT '幂等键：suggestionId:executionType:业务键',
  `suggestion_id` bigint NOT NULL COMMENT 'AI建议ID',
  `suggestion_type` varchar(64) NOT NULL COMMENT '建议类型',
  `execution_type` varchar(64) NOT NULL COMMENT '执行类型',
  `status` varchar(20) NOT NULL DEFAULT '待处理' COMMENT '工单状态',
  `warehouse_id` bigint NULL DEFAULT NULL COMMENT '仓库ID',
  `sku_code` varchar(64) NULL DEFAULT NULL COMMENT '物料编码',
  `qty` decimal(10,2) NULL DEFAULT NULL COMMENT '建议数量',
  `payload_json` text NULL COMMENT '结构化建议内容JSON',
  `created_by` varchar(64) NULL DEFAULT NULL COMMENT '创建人',
  `remark` varchar(255) NULL DEFAULT NULL COMMENT '备注',
  `create_time` datetime NULL DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime NULL DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint NULL DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) NULL DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint NULL DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) NULL DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_wms_ai_execution_idem`(`idem_key` ASC) USING BTREE,
  UNIQUE INDEX `uk_wms_ai_execution_order_no`(`order_no` ASC) USING BTREE,
  INDEX `idx_wms_ai_execution_suggestion`(`suggestion_id` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = 'AI建议确认执行工单' ROW_FORMAT = Dynamic;
