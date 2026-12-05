-- ============================================================================
-- WMS P0 升级脚本：批次「方案 A」+ 库存 SN 台账
--
-- 【执行时机】发布新版本前执行一次（幂等，可重复执行）。
-- 【背景】
--   1. 新增 is_batch_manage / is_sn_manage / shelf_life_days 时，历史物料全部默认 0，
--      但历史业务实际上一直按批次运行（入库保存/收货/快捷入库都会生成批次号并建档）。
--      若直接按 0 运行「方案 A」，新入库会落到空批次，与历史批次库存分裂成两行，库存碎片化。
--   2. wms_inventory_sn（序列号台账）由 CodeFirst 在启动时自动建表；
--      下方附手工建表语句，仅供「不允许启动改表」的环境先建表使用。
--
-- 【方案 A 语义（本次代码已实现）】
--   is_batch_manage = 1：批次号必填/留空自动生成，并保证批次档案存在；
--   is_batch_manage = 0：允许空批次，空批次不建档案；手工填了批次号仍保留并建档。
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. 历史物料回填「启用批次管理」
--    业务口径：现有物料历史上一律按批次记账，统一置 1，避免新入库进入空批次。
--    若确认某些物料从未使用批次，可先按下方「核对查询」排除，再执行 UPDATE。
-- ----------------------------------------------------------------------------
UPDATE wms_item_sku
SET is_batch_manage = 1
WHERE is_batch_manage = 0;

-- 1.1 核对查询：每个物料已有的批次档案与在库数量（执行前可先跑一遍，确认回填范围）
-- SELECT s.id, s.code, s.name,
--        COUNT(DISTINCT b.id) AS batch_count,
--        IFNULL(SUM(i.qty), 0) AS stock_qty
-- FROM wms_item_sku s
-- LEFT JOIN wms_batch b ON b.sku_id = s.id
-- LEFT JOIN wms_inventory i ON i.sku_id = s.id AND i.qty > 0
-- GROUP BY s.id, s.code, s.name
-- ORDER BY batch_count DESC, stock_qty DESC;

-- 1.2 回填结果核对：应无 0（除有意保留的非批次物料）
-- SELECT id, code, name, is_batch_manage, is_sn_manage, shelf_life_days
-- FROM wms_item_sku
-- WHERE is_batch_manage = 0;

-- ⚠️ 回滚（仅回填批次开关）：UPDATE wms_item_sku SET is_batch_manage = 0;
--    注意：回滚会导致新入库走空批次，与历史批次库存分裂，非必要不要执行。

-- ----------------------------------------------------------------------------
-- 2. 库存序列号台账（CodeFirst 会自动建表，以下语句可按需手工执行）
--    唯一键：同仓库 + 同物料下序列号唯一；状态：1 在库 / 2 已出库。
--    序列号编码规则（biz_code = SN_NO，前缀 SN、日期 + 6 位流水）随种子自动写入，只增不改；
--    如需改前缀/位数/重置周期，上线后到「设备 → 编码规则」页调整，不要手工 UPDATE 种子行。
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `wms_inventory_sn` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) NOT NULL DEFAULT '' COMMENT '批次号',
  `sn_code` varchar(128) NOT NULL COMMENT '序列号',
  `status` int NOT NULL DEFAULT 1 COMMENT '状态：1在库 2已出库',
  `inbound_order_id` bigint NULL COMMENT '入库单Id',
  `inbound_order_no` varchar(32) NOT NULL DEFAULT '' COMMENT '入库单号',
  `inbound_time` datetime NULL COMMENT '入库时间',
  `outbound_order_no` varchar(32) NOT NULL DEFAULT '' COMMENT '出库单号',
  `outbound_time` datetime NULL COMMENT '出库时间',
  `remark` varchar(256) NOT NULL DEFAULT '' COMMENT '备注',
  `create_time` datetime NULL COMMENT '创建时间',
  `update_time` datetime NULL COMMENT '更新时间',
  `create_user_id` bigint NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) NULL COMMENT '创建者姓名',
  `update_user_id` bigint NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_inv_sn_wh_sku_code` (`warehouse_id`, `sku_id`, `sn_code`),
  KEY `idx_inv_sn_sku` (`sku_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='WMS库存序列号台账';
