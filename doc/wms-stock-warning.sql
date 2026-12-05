-- ============================================================================
-- WMS 分仓物料库存预警配置表（wms_item_stock_warning）
--
-- 【执行时机】发布新版本前执行一次（幂等，可重复执行）。
-- 【说明】
--   1. 表由 CodeFirst 启动时自动创建，下方语句供「不允许启动改表」的环境先建表使用；
--   2. 实体为 WmsItemStockWarning，CodeFirst 默认把驼峰表名转下划线（DbSettings.EnableUnderLine），
--      即实体表名 WmsItemStockWarning → 库内 wms_item_stock_warning；
--   3. 唯一键 uk_sku_warehouse：同一物料同一仓库只允许一条配置；
--   4. EntityBase 除 create_time/update_time 外还带 create_user_id/create_user_name/
--      update_user_id/update_user_name 四列，脚本按实体补齐，避免库结构与实体不一致；
--   5. status 口径沿用全站 StatusEnum：1 启用 / 2 停用（停用后不参与预警）。
-- 【预警口径】比较对象是该仓库该物料各批次合计的「可用库存」（qty − frozen_qty）：
--   可用 < min_stock → 低库存；max_stock 有值且可用 > max_stock → 超储；
--   min_stock = 0 表示不设下限，未配置或已停用不预警。
-- ============================================================================

CREATE TABLE IF NOT EXISTS `wms_item_stock_warning` (
  `id` bigint NOT NULL COMMENT '主键ID',
  `sku_id` bigint NOT NULL COMMENT '物料ID',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `min_stock` decimal(18, 4) NOT NULL DEFAULT '0' COMMENT '该仓库最低库存预警值',
  `max_stock` decimal(18, 4) DEFAULT NULL COMMENT '该仓库最高库存预警值',
  `status` tinyint(1) NOT NULL DEFAULT '1' COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_sku_warehouse` (`sku_id`, `warehouse_id`) COMMENT '同一物料同一仓库唯一',
  KEY `idx_stock_warning_wh` (`warehouse_id`)
) ENGINE = InnoDB
  DEFAULT CHARSET = utf8mb4 COMMENT ='分仓物料库存预警表';

-- 菜单与按钮权限随种子数据自动写入，无需手工 INSERT：
--   WmsMenuSeedData → 设备与配置 → 库存预警配置（/wms/basic/stockWarning）
--   默认租户 / 默认角色的菜单授权由 WmsTenantMenuSeedData / WmsRoleMenuSeedData 自动派生。

-- ----------------------------------------------------------------------------
-- 回滚：删除配置表（会丢失所有已配置的阈值，请先备份）
-- DROP TABLE IF EXISTS `wms_item_stock_warning`;
-- ----------------------------------------------------------------------------
