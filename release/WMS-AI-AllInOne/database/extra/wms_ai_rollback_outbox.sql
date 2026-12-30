-- 路径 A 事务性发件箱：业务库本地事务内的回滚幂等占位 / outbox 事件表
-- 目标库：业务库（admin_wms_biz，与 _business_kwargs 指向同一库）
-- 用途：
--   1. uk_suggestion_action(suggestion_id, action) 在业务库本地事务内挡住「业务已 commit、
--      审计未记录」窗口内的重复回滚，防止覆盖期间发生的新业务变更；
--   2. status='pending' 的 outbox 行由至少一次投递中继同步到审计库（请求内同步尝试 +
--      独立中继补投），审计侧 approval_log(suggestion_id, action='rollback') 幂等兜底。
-- 说明：本表是 AI 侧事务协调表，不是业务数据表，不违反「AI 不直接改业务表」原则。
-- 执行方式：mysql -h 127.0.0.1 -P 3306 -u root -p admin_wms_biz < wms_ai_rollback_outbox.sql

CREATE TABLE IF NOT EXISTS `wms_ai_rollback_outbox` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '主键Id',
  `suggestion_id` bigint NOT NULL COMMENT 'AI建议ID',
  `action` varchar(32) NOT NULL COMMENT '动作，固定 rollback',
  `payload_json` text NOT NULL COMMENT '回滚事件载荷：actor/note/from_status/applied',
  `status` varchar(24) NOT NULL DEFAULT 'pending' COMMENT '投递状态：pending/delivered',
  `attempts` int NOT NULL DEFAULT 0 COMMENT '投递尝试次数',
  `last_error` text NULL COMMENT '最近一次投递失败原因',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `delivered_at` datetime NULL DEFAULT NULL COMMENT '投递完成时间',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_suggestion_action`(`suggestion_id` ASC, `action` ASC) USING BTREE,
  INDEX `idx_status_created`(`status` ASC, `created_at` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = 'AI回滚事务性发件箱' ROW_FORMAT = Dynamic;
