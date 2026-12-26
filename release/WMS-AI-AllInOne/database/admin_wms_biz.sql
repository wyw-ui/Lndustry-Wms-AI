-- WMS-AI 数据库幂等基线：admin_wms_biz
-- 生成时间：2026-12-24T03:50:46Z  源库版本：MySQL 8.4.10
-- 幂等规则：无 DROP 语句；CREATE TABLE IF NOT EXISTS；INSERT IGNORE INTO
-- 仅导结构的大表：无
-- 导入：mysql -h 127.0.0.1 -P 3306 -u root -p < {db}.sql


-- MySQL dump 10.13  Distrib 8.4.10, for Win64 (x86_64)
--
-- Host: 127.0.0.1    Database: admin_wms_biz
-- ------------------------------------------------------
-- Server version	8.4.10

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Current Database: `admin_wms_biz`
--

CREATE DATABASE /*!32312 IF NOT EXISTS*/ `admin_wms_biz` /*!40100 DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci */ /*!80016 DEFAULT ENCRYPTION='N' */;

USE `admin_wms_biz`;

--
-- Table structure for table `wms_ai_execution_order`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_ai_execution_order` (
  `id` bigint NOT NULL COMMENT '主键Id（EntityBase 雪花ID）',
  `order_no` varchar(32) NOT NULL COMMENT '执行单号',
  `idem_key` varchar(128) NOT NULL COMMENT '幂等键：suggestionId:executionType:业务键',
  `suggestion_id` bigint NOT NULL COMMENT 'AI建议ID',
  `suggestion_type` varchar(64) NOT NULL COMMENT '建议类型',
  `execution_type` varchar(64) NOT NULL COMMENT '执行类型',
  `status` varchar(20) NOT NULL DEFAULT '待处理' COMMENT '工单状态',
  `warehouse_id` bigint DEFAULT NULL COMMENT '仓库ID',
  `sku_code` varchar(64) DEFAULT NULL COMMENT '物料编码',
  `qty` decimal(10,2) DEFAULT NULL COMMENT '建议数量',
  `payload_json` text COMMENT '结构化建议内容JSON',
  `created_by` varchar(64) DEFAULT NULL COMMENT '创建人',
  `remark` varchar(255) DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_wms_ai_execution_idem` (`idem_key`) USING BTREE,
  UNIQUE KEY `uk_wms_ai_execution_order_no` (`order_no`) USING BTREE,
  KEY `idx_wms_ai_execution_suggestion` (`suggestion_id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='AI建议确认执行工单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_ai_execution_order`
--

/*!40000 ALTER TABLE `wms_ai_execution_order` DISABLE KEYS */;
INSERT IGNORE INTO `wms_ai_execution_order` VALUES (878823795601477,'AIE20261208172312707168','361:replenishment_order:suggestion-361',361,'suggest_replenishment','replenishment_order','待处理',NULL,'suggestion-361',NULL,'{\"suggestionId\":361,\"suggestionType\":\"suggest_replenishment\",\"executionType\":\"replenishment_order\",\"source\":\"ai-copilot\",\"summary\":\"\\u8865\\u8D27\\u5EFA\\u8BAE \\u00B7 1 \\u6761\\u7ED3\\u679C\",\"content\":{\"ok\":true,\"tool\":\"suggest_replenishment\",\"data\":[{\"sku_code\":\"AI-MOTOR-01\",\"suggested_qty\":\"0.00\",\"available_qty\":\"835.00\",\"forecast_window_qty\":\"788.63\",\"lead_time_days\":3,\"trigger\":\"\\u5E93\\u5B58\\u5145\\u8DB3\",\"threshold_min_stock\":\"200.0000\",\"warehouse_code\":\"ck1\"}],\"count\":1,\"error\":null,\"meta\":{\"sku_filter\":\"AI-MOTOR-01\",\"warehouse_filter\":null,\"requires_confirmation\":true}},\"confirmedAt\":\"2026-12-08T09:23:12.622Z\"}','AI Copilot 测评台','AI Copilot 建议 #361 确认生成补货执行单','2026-12-08 17:23:13',NULL,1300000000101,'超级管理员',NULL,NULL),(878823882100805,'AIE20261208172333852733','359:replenishment_order:suggestion-359',359,'suggest_replenishment','replenishment_order','待处理',NULL,'suggestion-359',NULL,'{\"suggestionId\":359,\"suggestionType\":\"suggest_replenishment\",\"executionType\":\"replenishment_order\",\"source\":\"ai-copilot\",\"summary\":\"\\u8865\\u8D27\\u5EFA\\u8BAE \\u00B7 1 \\u6761\\u7ED3\\u679C\",\"content\":{\"ok\":true,\"tool\":\"suggest_replenishment\",\"data\":[{\"sku_code\":\"AI-MOTOR-01\",\"suggested_qty\":\"0.00\",\"available_qty\":\"835.00\",\"forecast_window_qty\":\"788.63\",\"lead_time_days\":3,\"trigger\":\"\\u5E93\\u5B58\\u5145\\u8DB3\",\"threshold_min_stock\":\"200.0000\",\"warehouse_code\":\"ck1\"}],\"count\":1,\"error\":null,\"meta\":{\"sku_filter\":\"AI-MOTOR-01\",\"warehouse_filter\":null,\"requires_confirmation\":true}},\"confirmedAt\":\"2026-12-08T09:23:33.789Z\"}','AI Copilot 测评台','AI Copilot 建议 #359 确认生成补货执行单','2026-12-08 17:23:34',NULL,1300000000101,'超级管理员',NULL,NULL),(879226724556869,'AIE20261209204244010905','518:pick_path_order:suggestion-518',518,'suggest_pick_path','pick_path_order','待处理',NULL,'suggestion-518',NULL,'{\"suggestionId\":518,\"suggestionType\":\"suggest_pick_path\",\"executionType\":\"pick_path_order\",\"source\":\"ai-copilot\",\"summary\":\"\\u6CE2\\u6B21\\u53F7\\uFF1A\\u5168\\u90E8\\u5F85\\u62E3\\u4EFB\\u52A1\\uFF0C\\u7B2C1\\u9879\\uFF1A1-1-2-1\",\"content\":{\"ok\":true,\"tool\":\"suggest_pick_path\",\"data\":{\"wave_no\":\"\\u5168\\u90E8\\u5F85\\u62E3\\u4EFB\\u52A1\",\"routing_strategy\":\"NEAREST\",\"ordered_locations\":[\"1-1-2-1\",\"1-1-1-2\",\"1-2-4-1\",\"1-2-1-2\"],\"stop_count\":4,\"estimated_distance\":{\"value\":1,\"unit\":\"\\u5750\\u6807\\u683C\",\"note\":\"\\u5E93\\u4F4D\\u884C\\u5217\\u5750\\u6807 row_no/col_no \\u7684\\u6B27\\u6C0F\\u8DDD\\u79BB\\uFF0C\\u975E\\u7269\\u7406\\u7C73\\u6570\\uFF1B\\u6362\\u7B97\\u6210\\u7C73\\u9700\\u4E58\\u4EE5\\u6BCF\\u683C\\u5B9E\\u9645\\u95F4\\u8DDD\\uFF0C\\u5F53\\u524D\\u6570\\u636E\\u65E0\\u6807\\u5B9A\"},\"estimated_minutes\":{\"value\":9.5,\"unit\":\"\\u5206\\u949F\"},\"congestion_factor\":\"\\u5386\\u53F2\\u4EFB\\u52A1\\u5BC6\\u5EA6 3 \\u6761/\\u5F53\\u524D\\u5FEB\\u7167\\uFF0C\\u6309 1.0 \\u57FA\\u51C6\\u4F30\\u7B97\",\"device_availability\":\"\\u975E\\u8FD0\\u884C\\u8BBE\\u5907 0 \\u53F0\\uFF0C\\u5DF2\\u8BA1\\u5165\\u8DEF\\u5F84\\u505C\\u7559\\u65F6\\u95F4\",\"method\":\"\\u542F\\u53D1\\u5F0F\\u6700\\u8FD1\\u90BB\\uFF08TSP greedy\\uFF09\\uFF0C\\u672A\\u5F3A\\u5236\\u901A\\u9053\\u5355\\u5411\\u904D\\u5386\\uFF0C\\u53EF\\u80FD\\u5B58\\u5728\\u5C40\\u90E8\\u56DE\\u5934\\u8DEF\\uFF0C\\u5EFA\\u8BAE\\u7ED3\\u5408\\u524D\\u7F6E\\u533A\\u590D\\u6838\\uFF1B\\u62E5\\u5835\\u7528\\u5386\\u53F2\\u4EFB\\u52A1\\u5BC6\\u5EA6\\u8FD1\\u4F3C\\uFF0C\\u8BBE\\u5907\\u53EF\\u7528\\u6027\\u7528\\u8BBE\\u5907\\u72B6\\u6001\\u8FD1\\u4F3C\"},\"count\":null,\"error\":null,\"meta\":{\"requires_confirmation\":true,\"basis\":\"\\u5E93\\u4F4D\\u5750\\u6807 \\u002B \\u5386\\u53F2\\u4EFB\\u52A1\\u5BC6\\u5EA6 \\u002B \\u8BBE\\u5907\\u72B6\\u6001\",\"routing_strategy\":\"NEAREST\"}},\"confirmedAt\":\"2026-12-09T12:42:43.878Z\"}','AI Copilot 测评台','AI Copilot 建议 #518 确认生成拣货路径执行单','2026-12-09 20:42:44',NULL,1300000000101,'超级管理员',NULL,NULL),(879231591641157,'AIE20261209210232317167','482:check_order_created:suggestion-482',482,'suggest_stocktake','check_order_created','待处理',NULL,'suggestion-482',NULL,'{\"suggestionId\":482,\"suggestionType\":\"suggest_stocktake\",\"executionType\":\"check_order_created\",\"source\":\"ai-copilot\",\"summary\":\"\\u76D8\\u70B9\\u5EFA\\u8BAE \\u00B7 1 \\u6761\\u7ED3\\u679C\",\"content\":{\"data\":[{\"check_order_id\":990000000000821}]},\"confirmedAt\":\"2026-12-09T13:02:32.262Z\"}','AI Copilot 测评台','AI Copilot 建议 #482 确认生成盘点执行单','2026-12-09 21:02:32',NULL,1300000000101,'超级管理员',NULL,NULL),(879253491707973,'AIE20261209223139010954','685:demand_followup_order:suggestion-685',685,'forecast_demand','demand_followup_order','待处理',NULL,'suggestion-685',NULL,'{\"suggestionId\":685,\"suggestionType\":\"forecast_demand\",\"executionType\":\"demand_followup_order\",\"source\":\"ai-copilot\",\"summary\":\"\\u9700\\u6C42\\u9884\\u6D4B \\u00B7 1 \\u6761\\u7ED3\\u679C\",\"content\":{\"ok\":true,\"tool\":\"forecast_demand\",\"data\":[{\"sku_id\":990000000000201,\"sku_code\":\"AI-MOTOR-01\",\"sample_days\":22,\"historical_out_qty\":\"1060.0000\",\"avg_daily_demand\":\"48.18\",\"trend_pct\":\"200.0\",\"horizon_days\":7,\"forecast_qty\":\"1011.82\",\"confidence_low\":\"809.45\",\"confidence_high\":\"1214.18\",\"method\":\"\\u6309\\u65E5\\u805A\\u5408\\u51FA\\u5E93\\u91CF \\u002B \\u524D\\u540E\\u534A\\u6BB5\\u79FB\\u52A8\\u5E73\\u5747 \\u002B \\u5E73\\u6ED1\\u8D8B\\u52BF\\uFF08\\u5206\\u6BCD early\\u002B1.0\\uFF0C\\u94B3\\u5236 [-0.9,2.0]\\uFF0C\\u533A\\u95F4 [0.8,1.2]\\uFF09\",\"method_display\":\"\\u4F9D\\u636E\\u5386\\u53F2\\u51FA\\u5E93\\u91CF\\u4E0E\\u8FD1\\u671F\\u9700\\u6C42\\u53D8\\u5316\\u4F30\\u7B97\\uFF0C\\u5E76\\u7ED9\\u51FA\\u53EF\\u80FD\\u7684\\u7528\\u91CF\\u8303\\u56F4\\uFF1B\\u4EC5\\u4F9B\\u5907\\u8D27\\u53C2\\u8003\\u3002\"}],\"count\":1,\"error\":null,\"meta\":{\"sku_filter\":\"AI-MOTOR-01\",\"requires_confirmation\":true}},\"confirmedAt\":\"2026-12-09T14:31:38.890Z\"}','AI Copilot 测评台','AI Copilot 建议 #685 确认生成需求预测跟进单','2026-12-09 22:31:39',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_ai_execution_order` ENABLE KEYS */;

--
-- Table structure for table `wms_aisle`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_aisle` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '所属仓库Id',
  `code` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '巷道编码，仓库内唯一',
  `name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '巷道名称',
  `row_no` int DEFAULT NULL COMMENT '仓库平面图X坐标，排/行号',
  `col_no` int DEFAULT NULL COMMENT '仓库平面图Y坐标，列号',
  `stacker_device_id` bigint DEFAULT NULL COMMENT '绑定的堆垛机设备Id',
  `related_row_no` int DEFAULT NULL COMMENT '关联排号，指向同仓库另一条巷道的排号',
  `length` decimal(12,3) DEFAULT NULL COMMENT '巷道长度，可选',
  `width` decimal(12,3) DEFAULT NULL COMMENT '巷道宽度，可选',
  `status` tinyint NOT NULL COMMENT '状态：1启用，0停用',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_aisle_wh_code` (`warehouse_id`,`code`) USING BTREE,
  UNIQUE KEY `uk_aisle_id_wh` (`id`,`warehouse_id`) USING BTREE,
  KEY `idx_aisle_wh_status` (`warehouse_id`,`status`) USING BTREE,
  KEY `index_wms_aisle_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS物理巷道表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_aisle`
--

/*!40000 ALTER TABLE `wms_aisle` DISABLE KEYS */;
INSERT IGNORE INTO `wms_aisle` VALUES (870236382744645,870236199186501,'a01','巷道1',1,NULL,870236843397189,2,10.000,3.000,1,NULL,'2026-11-14 11:00:56','2026-11-14 11:03:56',1300000000101,'超级管理员',1300000000101,'超级管理员'),(870236506947653,870236199186501,'a02','巷道2',2,NULL,NULL,NULL,10.000,3.000,1,NULL,'2026-11-14 11:01:27','2026-11-14 11:04:50',1300000000101,'超级管理员',1300000000101,'超级管理员'),(871988313030725,871988214767685,'1hd_fudn9g','巷道1',1,NULL,871988534255685,2,20.000,3.000,1,NULL,'2026-11-19 09:49:34','2026-11-19 09:50:45',1300000000101,'超级管理员',1300000000101,'超级管理员'),(871988411539525,871988214767685,'2hd_mpjld6','巷道2',2,NULL,NULL,NULL,20.000,3.000,1,NULL,'2026-11-19 09:49:58',NULL,1300000000101,'超级管理员',NULL,NULL),(879426453123141,871988214767685,'AI-AISLE-RETEST-01','AI重测巷道已修改',3,4,NULL,NULL,25.000,2.000,1,'AI修改通过','2026-12-10 10:15:26','2026-12-10 10:17:49',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879477263847493,879474594844741,'AI-NATIVE-AISLE-01','AI原生巷道01已修改',1,1,NULL,NULL,10.000,2.000,1,'AI巷道修改测试','2026-12-10 13:42:11','2026-12-10 13:43:17',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_aisle` ENABLE KEYS */;

--
-- Table structure for table `wms_batch`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_batch` (
  `id` bigint NOT NULL COMMENT '批次主键',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `sku_id` bigint NOT NULL COMMENT 'SKU ID',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号',
  `supplier_id` bigint DEFAULT NULL COMMENT '供应商ID，可选',
  `production_date` date DEFAULT NULL COMMENT '生产日期',
  `expiry_date` date DEFAULT NULL COMMENT '失效日期',
  `inbound_date` date DEFAULT NULL COMMENT '首次入库日期',
  `attributes` json DEFAULT NULL COMMENT '批次扩展属性',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_batch_wh_sku_no` (`warehouse_id`,`sku_id`,`batch_no`) USING BTREE,
  KEY `index_wms_batch_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='批次主数据；批次绑定SKU和仓库';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_batch`
--

/*!40000 ALTER TABLE `wms_batch` DISABLE KEYS */;
INSERT IGNORE INTO `wms_batch` VALUES (879095054098501,870236199186501,990000000000202,'B-20261209-0001',NULL,NULL,NULL,NULL,NULL,NULL,'2026-12-09 11:46:58',NULL,1300000000101,'超级管理员',NULL,NULL),(879444444180549,871988214767685,879442520801349,'AI-BATCH-RETEST-01',879443931803717,'2026-12-01','2028-12-01',NULL,NULL,'AI批次修改通过','2026-12-10 11:28:38','2026-12-10 11:29:14',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879488871096389,879415951192133,990000000000201,'AI-NATIVE-BATCH-03',879484168941637,'2026-12-01','2028-12-01',NULL,NULL,'AI原生批次修改测试','2026-12-10 14:29:25','2026-12-10 14:31:08',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879509714743365,879415951192133,990000000000201,'B-20261210-0001',NULL,NULL,NULL,NULL,NULL,NULL,'2026-12-10 15:54:13',NULL,1300000000101,'超级管理员',NULL,NULL),(990000000000401,870236199186501,990000000000201,'AI-BATCH-01',NULL,'2026-12-07','2027-06-05','2026-12-07','{}','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000402,870236199186501,990000000000202,'AI-BATCH-02',NULL,'2026-12-07','2027-06-05','2026-12-07','{}','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000403,870236199186501,990000000000203,'AI-BATCH-03',NULL,'2026-12-07','2027-06-05','2026-12-07','{}','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_batch` ENABLE KEYS */;

--
-- Table structure for table `wms_batch_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_batch_bak_20261207` (
  `id` bigint NOT NULL COMMENT '批次主键',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `sku_id` bigint NOT NULL COMMENT 'SKU ID',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号',
  `supplier_id` bigint DEFAULT NULL COMMENT '供应商ID，可选',
  `production_date` date DEFAULT NULL COMMENT '生产日期',
  `expiry_date` date DEFAULT NULL COMMENT '失效日期',
  `inbound_date` date DEFAULT NULL COMMENT '首次入库日期',
  `attributes` json DEFAULT NULL COMMENT '批次扩展属性',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_batch_bak_20261207`
--

/*!40000 ALTER TABLE `wms_batch_bak_20261207` DISABLE KEYS */;
/*!40000 ALTER TABLE `wms_batch_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_brand`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_brand` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '品牌名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '品牌编码',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_brand_C` (`code`) USING BTREE,
  KEY `index_wms_brand_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS品牌表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_brand`
--

/*!40000 ALTER TABLE `wms_brand` DISABLE KEYS */;
INSERT IGNORE INTO `wms_brand` VALUES (870292139094085,'西门子','ximenzi',100,'',1,'2026-11-14 14:47:49','2026-12-09 14:27:42',1300000000101,'超级管理员',1300000000101,'超级管理员'),(870292191416389,'发那科','发那科',100,'',1,'2026-11-14 14:48:02',NULL,1300000000101,'超级管理员',NULL,NULL),(879443350990917,'AI重测品牌已修改','AI-BRAND-RETEST-01',20,'AI品牌修改通过',1,'2026-12-10 11:24:11','2026-12-10 11:24:52',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879482564202565,'AI原生品牌01已修改','AI-NATIVE-BRAND-01',1,'AI原生品牌修改测试',1,'2026-12-10 14:03:45','2026-12-10 14:07:56',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_brand` ENABLE KEYS */;

--
-- Table structure for table `wms_check_order`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_check_order` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '盘点单号',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '盘点名称',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `scope` int NOT NULL COMMENT '盘点范围：1全仓盘点 2指定库区 3指定库位',
  `zone_id` bigint DEFAULT NULL COMMENT '指定库区Id',
  `status` int NOT NULL COMMENT '状态：1待盘点 2盘点中 3待差异处理 9已完成 0已取消',
  `item_count` int NOT NULL COMMENT '明细条数',
  `input_count` int NOT NULL COMMENT '已录入条数3',
  `finish_time` datetime DEFAULT NULL COMMENT '完成时间',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_check_order_N` (`order_no`) USING BTREE,
  KEY `index_wms_check_order_D` (`is_delete`) USING BTREE,
  KEY `index_wms_check_order_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_check_order_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS盘点单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_check_order`
--

/*!40000 ALTER TABLE `wms_check_order` DISABLE KEYS */;
INSERT IGNORE INTO `wms_check_order` VALUES (876248092799045,'','AI矩阵盘点96816549改',870236199186501,1,NULL,2,0,0,'2026-12-01 10:42:39','',0,NULL,'2026-12-01 10:42:39','2026-12-09 19:42:46',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248136396869,'PD-20261201-0002','库位盘点-1-2-1-2',870236199186501,3,NULL,9,2,2,'2026-12-01 10:42:50','库位看板盘点',0,NULL,'2026-12-01 10:42:50',NULL,1300000000101,'超级管理员',NULL,NULL),(876248192933957,'PD-20261201-0003','库位盘点-2-1-4-2',870236199186501,3,NULL,9,2,2,'2026-12-01 10:43:04','库位看板盘点',0,NULL,'2026-12-01 10:43:03',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113145925,'PD-20261202-0001','44',870236199186501,1,NULL,2,6,1,NULL,'',0,NULL,'2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(990000000000821,'AI-PD-001','AI模拟盘点1',870236199186501,1,NULL,2,5,3,NULL,'AI-SEED-20261207',0,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000822,'AI-PD-002','AI模拟盘点2',870236199186501,1,NULL,9,4,4,NULL,'AI-SEED-20261207',0,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_check_order` ENABLE KEYS */;

--
-- Table structure for table `wms_check_order_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_check_order_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '盘点单号',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '盘点名称',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `scope` int NOT NULL COMMENT '盘点范围：1全仓盘点 2指定库区 3指定库位',
  `zone_id` bigint DEFAULT NULL COMMENT '指定库区Id',
  `status` int NOT NULL COMMENT '状态：1待盘点 2盘点中 3待差异处理 9已完成 0已取消',
  `item_count` int NOT NULL COMMENT '明细条数',
  `input_count` int NOT NULL COMMENT '已录入条数3',
  `finish_time` datetime DEFAULT NULL COMMENT '完成时间',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_check_order_bak_20261207`
--

/*!40000 ALTER TABLE `wms_check_order_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_check_order_bak_20261207` VALUES (876248092799045,'PD-20261201-0001','库位盘点-1-2-4-1',870236199186501,3,NULL,9,2,2,'2026-12-01 10:42:39','库位看板盘点',0,NULL,'2026-12-01 10:42:39',NULL,1300000000101,'超级管理员',NULL,NULL),(876248136396869,'PD-20261201-0002','库位盘点-1-2-1-2',870236199186501,3,NULL,9,2,2,'2026-12-01 10:42:50','库位看板盘点',0,NULL,'2026-12-01 10:42:50',NULL,1300000000101,'超级管理员',NULL,NULL),(876248192933957,'PD-20261201-0003','库位盘点-2-1-4-2',870236199186501,3,NULL,9,2,2,'2026-12-01 10:43:04','库位看板盘点',0,NULL,'2026-12-01 10:43:03',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113145925,'PD-20261202-0001','44',870236199186501,1,NULL,2,6,0,NULL,'',0,NULL,'2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_check_order_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_check_order_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_check_order_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `check_order_id` bigint NOT NULL COMMENT '盘点单Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `location_id` bigint NOT NULL COMMENT '库位Id',
  `location_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位编码',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `book_qty` decimal(18,4) NOT NULL COMMENT '账面数量',
  `real_qty` decimal(18,4) DEFAULT NULL COMMENT '实盘数量',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_check_order_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS盘点单明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_check_order_detail`
--

/*!40000 ALTER TABLE `wms_check_order_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_check_order_detail` VALUES (876248092889157,876248092799045,870291861184581,870237539823690,'1-2-4-1','','1-2-4-1',0.0000,10.0000,'','2026-12-01 10:42:39','2026-12-01 10:42:39',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248092905541,876248092799045,870291518697541,870237539823690,'1-2-4-1','','1-2-4-1',0.0000,10.0000,'','2026-12-01 10:42:39','2026-12-01 10:42:39',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248136433733,876248136396869,870300412358725,870237539823685,'1-2-1-2','','1-2-1-2',0.0000,10.0000,'','2026-12-01 10:42:50','2026-12-01 10:42:50',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248136433734,876248136396869,870291861184581,870237539823685,'1-2-1-2','','1-2-1-2',0.0000,10.0000,'','2026-12-01 10:42:50','2026-12-01 10:42:50',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248192979013,876248192933957,870237067264069,870237539840074,'2-1-4-2','','2-1-4-2',0.0000,100.0000,'','2026-12-01 10:43:04','2026-12-01 10:43:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248192983109,876248192933957,870300412358725,870237539840074,'2-1-4-2','','2-1-4-2',0.0000,100.0000,'','2026-12-01 10:43:04','2026-12-01 10:43:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113289285,876604113145925,870291861184581,870237539823690,'1-2-4-1','','1-2-4-1',10.0000,10.0000,'','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113301573,876604113145925,870291518697541,870237539823690,'1-2-4-1','','1-2-4-1',10.0000,NULL,'','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113305669,876604113145925,870237067264069,870237539819589,'1-1-2-1','','2-1-4-2',90.0000,NULL,'','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113305670,876604113145925,870300412358725,870237539819589,'1-1-2-1','','2-1-4-2',110.0000,NULL,'','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113305671,876604113145925,870291861184581,870237539819589,'1-1-2-1','','2-1-4-2',10.0000,NULL,'','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113309765,876604113145925,870291518697541,870237539819589,'1-1-2-1','','2-1-4-2',10.0000,NULL,'','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113309766,876604113145925,0,870237539823687,'1-2-2-2','','1-2-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113309767,876604113145925,0,870237539823691,'1-2-4-2','','1-2-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113313861,876604113145925,0,870237539823692,'1-3-1-1','','1-3-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113313862,876604113145925,0,870237539823693,'1-3-1-2','','1-3-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113313863,876604113145925,0,870237539827781,'1-3-2-1','','1-3-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113313864,876604113145925,0,870237539827782,'1-3-2-2','','1-3-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113317957,876604113145925,0,870237539827783,'1-3-3-1','','1-3-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113317958,876604113145925,0,870237539827784,'1-3-3-2','','1-3-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113317959,876604113145925,0,870237539827785,'1-3-4-1','','1-3-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113322053,876604113145925,0,870237539827786,'1-3-4-2','','1-3-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113322054,876604113145925,0,870237539827787,'1-4-1-1','','1-4-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113322055,876604113145925,0,870237539827788,'1-4-1-2','','1-4-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113322056,876604113145925,0,870237539831877,'1-4-2-1','','1-4-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113326149,876604113145925,0,870237539831878,'1-4-2-2','','1-4-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113326150,876604113145925,0,870237539831879,'1-4-3-1','','1-4-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113326151,876604113145925,0,870237539831880,'1-4-3-2','','1-4-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113330245,876604113145925,0,870237539831881,'1-4-4-1','','1-4-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113330246,876604113145925,0,870237539831882,'1-4-4-2','','1-4-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113330247,876604113145925,0,870237539831883,'1-5-1-1','','1-5-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113330248,876604113145925,0,870237539835973,'1-5-1-2','','1-5-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113334341,876604113145925,0,870237539835974,'1-5-2-1','','1-5-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113334342,876604113145925,0,870237539835975,'1-5-2-2','','1-5-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113338437,876604113145925,0,870237539835976,'1-5-3-1','','1-5-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113338438,876604113145925,0,870237539835977,'1-5-3-2','','1-5-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113338439,876604113145925,0,870237539835978,'1-5-4-1','','1-5-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113342533,876604113145925,0,870237539835979,'1-5-4-2','','1-5-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113342534,876604113145925,0,870237539835980,'2-1-1-1','','1-2-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113342535,876604113145925,0,870237539835981,'2-1-1-2','','2-1-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113346629,876604113145925,0,870237539840070,'2-1-2-2','','2-1-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113346630,876604113145925,0,870237539840072,'2-1-3-2','','2-1-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113346631,876604113145925,0,870237539840075,'2-2-1-1','','2-2-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113350725,876604113145925,0,870237539840076,'2-2-1-2','','2-2-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113350726,876604113145925,0,870237539840077,'2-2-2-1','','2-2-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113350727,876604113145925,0,870237539840078,'2-2-2-2','','2-2-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113354821,876604113145925,0,870237539840079,'2-2-3-1','','2-2-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113354822,876604113145925,0,870237539840080,'2-2-3-2','','2-2-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113354823,876604113145925,0,870237539840081,'2-2-4-1','','2-2-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113358917,876604113145925,0,870237539840082,'2-2-4-2','','2-2-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113358918,876604113145925,0,870237539844165,'2-3-1-1','','2-3-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113358919,876604113145925,0,870237539844166,'2-3-1-2','','2-3-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113358920,876604113145925,0,870237539844167,'2-3-2-1','','2-3-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113363013,876604113145925,0,870237539844168,'2-3-2-2','','2-3-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113363014,876604113145925,0,870237539844169,'2-3-3-1','','2-3-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113363015,876604113145925,0,870237539844170,'2-3-3-2','','2-3-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113367109,876604113145925,0,870237539844171,'2-3-4-1','','2-3-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113367110,876604113145925,0,870237539844172,'2-3-4-2','','2-3-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113367111,876604113145925,0,870237539844173,'2-4-1-1','','2-4-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113367112,876604113145925,0,870237539848261,'2-4-1-2','','2-4-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113371205,876604113145925,0,870237539848262,'2-4-2-1','','2-4-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113371206,876604113145925,0,870237539848263,'2-4-2-2','','2-4-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113371207,876604113145925,0,870237539848264,'2-4-3-1','','2-4-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113375301,876604113145925,0,870237539848265,'2-4-3-2','','2-4-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113375302,876604113145925,0,870237539848266,'2-4-4-1','','2-4-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113375303,876604113145925,0,870237539848267,'2-4-4-2','','2-4-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113379397,876604113145925,0,870237539848268,'2-5-1-1','','2-5-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113379398,876604113145925,0,870237539852357,'2-5-1-2','','2-5-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113379399,876604113145925,0,870237539852358,'2-5-2-1','','2-5-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113379400,876604113145925,0,870237539852359,'2-5-2-2','','2-5-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113383493,876604113145925,0,870237539852360,'2-5-3-1','','2-5-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113383494,876604113145925,0,870237539852362,'2-5-4-1','','2-5-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113383495,876604113145925,0,870237539852363,'2-5-4-2','','2-5-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18','2026-12-11 08:53:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(990000000000831,990000000000821,990000000000201,990000000000101,'AI-LOC-01','AI-BATCH-01','AI-CTN-01',100.0000,92.0000,'AI-SEED-20261207',NULL,NULL,NULL,NULL,NULL,NULL),(990000000000832,990000000000821,990000000000202,990000000000102,'AI-LOC-02','AI-BATCH-02','AI-CTN-01',80.0000,80.0000,'AI-SEED-20261207',NULL,NULL,NULL,NULL,NULL,NULL),(990000000000833,990000000000822,990000000000203,990000000000103,'AI-LOC-03','AI-BATCH-03','AI-CTN-01',60.0000,58.0000,'AI-SEED-20261207',NULL,NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_check_order_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_check_order_detail_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_check_order_detail_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `check_order_id` bigint NOT NULL COMMENT '盘点单Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `location_id` bigint NOT NULL COMMENT '库位Id',
  `location_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位编码',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `book_qty` decimal(18,4) NOT NULL COMMENT '账面数量',
  `real_qty` decimal(18,4) DEFAULT NULL COMMENT '实盘数量',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_check_order_detail_bak_20261207`
--

/*!40000 ALTER TABLE `wms_check_order_detail_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_check_order_detail_bak_20261207` VALUES (876248092889157,876248092799045,870291861184581,870237539823690,'1-2-4-1','','1-2-4-1',0.0000,10.0000,'','2026-12-01 10:42:39','2026-12-01 10:42:39',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248092905541,876248092799045,870291518697541,870237539823690,'1-2-4-1','','1-2-4-1',0.0000,10.0000,'','2026-12-01 10:42:39','2026-12-01 10:42:39',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248136433733,876248136396869,870300412358725,870237539823685,'1-2-1-2','','1-2-1-2',0.0000,10.0000,'','2026-12-01 10:42:50','2026-12-01 10:42:50',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248136433734,876248136396869,870291861184581,870237539823685,'1-2-1-2','','1-2-1-2',0.0000,10.0000,'','2026-12-01 10:42:50','2026-12-01 10:42:50',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248192979013,876248192933957,870237067264069,870237539840074,'2-1-4-2','','2-1-4-2',0.0000,100.0000,'','2026-12-01 10:43:04','2026-12-01 10:43:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248192983109,876248192933957,870300412358725,870237539840074,'2-1-4-2','','2-1-4-2',0.0000,100.0000,'','2026-12-01 10:43:04','2026-12-01 10:43:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876604113289285,876604113145925,870291861184581,870237539823690,'1-2-4-1','','1-2-4-1',10.0000,NULL,'','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113301573,876604113145925,870291518697541,870237539823690,'1-2-4-1','','1-2-4-1',10.0000,NULL,'','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113305669,876604113145925,870237067264069,870237539819589,'1-1-2-1','','2-1-4-2',90.0000,NULL,'','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113305670,876604113145925,870300412358725,870237539819589,'1-1-2-1','','2-1-4-2',110.0000,NULL,'','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113305671,876604113145925,870291861184581,870237539819589,'1-1-2-1','','2-1-4-2',10.0000,NULL,'','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113309765,876604113145925,870291518697541,870237539819589,'1-1-2-1','','2-1-4-2',10.0000,NULL,'','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113309766,876604113145925,0,870237539823687,'1-2-2-2','','1-2-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113309767,876604113145925,0,870237539823691,'1-2-4-2','','1-2-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113313861,876604113145925,0,870237539823692,'1-3-1-1','','1-3-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113313862,876604113145925,0,870237539823693,'1-3-1-2','','1-3-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113313863,876604113145925,0,870237539827781,'1-3-2-1','','1-3-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113313864,876604113145925,0,870237539827782,'1-3-2-2','','1-3-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113317957,876604113145925,0,870237539827783,'1-3-3-1','','1-3-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113317958,876604113145925,0,870237539827784,'1-3-3-2','','1-3-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113317959,876604113145925,0,870237539827785,'1-3-4-1','','1-3-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113322053,876604113145925,0,870237539827786,'1-3-4-2','','1-3-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113322054,876604113145925,0,870237539827787,'1-4-1-1','','1-4-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113322055,876604113145925,0,870237539827788,'1-4-1-2','','1-4-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113322056,876604113145925,0,870237539831877,'1-4-2-1','','1-4-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113326149,876604113145925,0,870237539831878,'1-4-2-2','','1-4-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113326150,876604113145925,0,870237539831879,'1-4-3-1','','1-4-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113326151,876604113145925,0,870237539831880,'1-4-3-2','','1-4-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113330245,876604113145925,0,870237539831881,'1-4-4-1','','1-4-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113330246,876604113145925,0,870237539831882,'1-4-4-2','','1-4-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113330247,876604113145925,0,870237539831883,'1-5-1-1','','1-5-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113330248,876604113145925,0,870237539835973,'1-5-1-2','','1-5-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113334341,876604113145925,0,870237539835974,'1-5-2-1','','1-5-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113334342,876604113145925,0,870237539835975,'1-5-2-2','','1-5-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113338437,876604113145925,0,870237539835976,'1-5-3-1','','1-5-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113338438,876604113145925,0,870237539835977,'1-5-3-2','','1-5-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113338439,876604113145925,0,870237539835978,'1-5-4-1','','1-5-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113342533,876604113145925,0,870237539835979,'1-5-4-2','','1-5-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113342534,876604113145925,0,870237539835980,'2-1-1-1','','1-2-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113342535,876604113145925,0,870237539835981,'2-1-1-2','','2-1-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113346629,876604113145925,0,870237539840070,'2-1-2-2','','2-1-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113346630,876604113145925,0,870237539840072,'2-1-3-2','','2-1-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113346631,876604113145925,0,870237539840075,'2-2-1-1','','2-2-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113350725,876604113145925,0,870237539840076,'2-2-1-2','','2-2-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113350726,876604113145925,0,870237539840077,'2-2-2-1','','2-2-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113350727,876604113145925,0,870237539840078,'2-2-2-2','','2-2-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113354821,876604113145925,0,870237539840079,'2-2-3-1','','2-2-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113354822,876604113145925,0,870237539840080,'2-2-3-2','','2-2-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113354823,876604113145925,0,870237539840081,'2-2-4-1','','2-2-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113358917,876604113145925,0,870237539840082,'2-2-4-2','','2-2-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113358918,876604113145925,0,870237539844165,'2-3-1-1','','2-3-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113358919,876604113145925,0,870237539844166,'2-3-1-2','','2-3-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113358920,876604113145925,0,870237539844167,'2-3-2-1','','2-3-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113363013,876604113145925,0,870237539844168,'2-3-2-2','','2-3-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113363014,876604113145925,0,870237539844169,'2-3-3-1','','2-3-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113363015,876604113145925,0,870237539844170,'2-3-3-2','','2-3-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113367109,876604113145925,0,870237539844171,'2-3-4-1','','2-3-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113367110,876604113145925,0,870237539844172,'2-3-4-2','','2-3-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113367111,876604113145925,0,870237539844173,'2-4-1-1','','2-4-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113367112,876604113145925,0,870237539848261,'2-4-1-2','','2-4-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113371205,876604113145925,0,870237539848262,'2-4-2-1','','2-4-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113371206,876604113145925,0,870237539848263,'2-4-2-2','','2-4-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113371207,876604113145925,0,870237539848264,'2-4-3-1','','2-4-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113375301,876604113145925,0,870237539848265,'2-4-3-2','','2-4-3-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113375302,876604113145925,0,870237539848266,'2-4-4-1','','2-4-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113375303,876604113145925,0,870237539848267,'2-4-4-2','','2-4-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113379397,876604113145925,0,870237539848268,'2-5-1-1','','2-5-1-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113379398,876604113145925,0,870237539852357,'2-5-1-2','','2-5-1-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113379399,876604113145925,0,870237539852358,'2-5-2-1','','2-5-2-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113379400,876604113145925,0,870237539852359,'2-5-2-2','','2-5-2-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113383493,876604113145925,0,870237539852360,'2-5-3-1','','2-5-3-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113383494,876604113145925,0,870237539852362,'2-5-4-1','','2-5-4-1',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876604113383495,876604113145925,0,870237539852363,'2-5-4-2','','2-5-4-2',0.0000,NULL,'空托盘（0 库存，不录实盘）','2026-12-02 10:51:18',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_check_order_detail_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_container`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_container` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器名称',
  `container_type` int NOT NULL COMMENT '容器类型 1托盘2料箱3周转箱4铁笼',
  `load_weight` decimal(18,4) NOT NULL COMMENT '额定载重',
  `warehouse_id` bigint DEFAULT NULL COMMENT '当前所在仓库Id',
  `location_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '当前所在库位T',
  `status` int NOT NULL COMMENT '状态：1空闲 2使用中 3维修中 4已报废',
  `parent_container_id` bigint DEFAULT NULL COMMENT '父容器Id',
  `current_location_id` bigint DEFAULT NULL COMMENT '当前所在库位Id',
  `pre_location_id` bigint DEFAULT NULL COMMENT '上一个所在库位Id',
  `current_unit_qty` decimal(12,4) DEFAULT NULL COMMENT '当前装载数量',
  `max_unit_qty` decimal(12,4) DEFAULT NULL COMMENT '最大装载数量（件，0=不设上限）',
  `container_long` decimal(12,4) DEFAULT NULL COMMENT '容器长',
  `container_wide` decimal(12,4) DEFAULT NULL COMMENT '容器宽',
  `container_height` decimal(12,4) DEFAULT NULL COMMENT '容器高',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_container_C` (`code`) USING BTREE,
  KEY `idx_container_loc` (`current_location_id`) USING BTREE,
  KEY `index_wms_container_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS容器表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_container`
--

/*!40000 ALTER TABLE `wms_container` DISABLE KEYS */;
INSERT IGNORE INTO `wms_container` VALUES (870237649842245,'1-1-1-1','1 列1 层1 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539799109,0.0000,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649870917,'1-1-1-2','1 列1 层1 外侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539815493,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649875013,'1-1-2-1','1 列1 层2 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539819589,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649875014,'1-1-2-2','1 列1 层2 外侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539819590,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649875015,'1-1-3-1','1 列1 层3 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539819591,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649875016,'1-1-3-2','1 列1 层3 外侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539819592,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649879109,'1-1-4-1','1 列1 层4 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539819593,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649879110,'1-1-4-2','1 列1 层4 外侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539819594,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649879111,'1-2-1-1','1 列2 层1 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539819595,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649879112,'1-2-1-2','1 列2 层1 外侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539823685,0.0000,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649879113,'1-2-2-1','1 列2 层2 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539823686,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649879114,'1-2-2-2','1 列2 层2 外侧',1,1000.0000,870236199186501,'1-2-2-2',1,NULL,870237539823687,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649879115,'1-2-3-1','1 列2 层3 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539823688,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649883205,'1-2-3-2','1 列2 层3 外侧',1,1000.0000,870236199186501,'2-1-1-1',1,NULL,870237539835980,870237539823689,200.0000,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649883206,'1-2-4-1','1 列2 层4 内侧',1,1000.0000,870236199186501,'1-2-4-1',1,NULL,870237539823690,NULL,20.0000,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649883207,'1-2-4-2','1 列2 层4 外侧',1,1000.0000,870236199186501,'1-2-4-2',1,NULL,870237539823691,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649883208,'1-3-1-1','1 列3 层1 内侧',1,1000.0000,870236199186501,'1-3-1-1',1,NULL,870237539823692,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649883209,'1-3-1-2','1 列3 层1 外侧',1,1000.0000,870236199186501,'1-3-1-2',1,NULL,870237539823693,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649883210,'1-3-2-1','1 列3 层2 内侧',1,1000.0000,870236199186501,'1-3-2-1',1,NULL,870237539827781,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649883211,'1-3-2-2','1 列3 层2 外侧',1,1000.0000,870236199186501,'1-3-2-2',1,NULL,870237539827782,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649887301,'1-3-3-1','1 列3 层3 内侧',1,1000.0000,870236199186501,'1-3-3-1',1,NULL,870237539827783,NULL,3.0000,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649887302,'1-3-3-2','1 列3 层3 外侧',1,1000.0000,870236199186501,'1-3-3-2',1,NULL,870237539827784,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649887303,'1-3-4-1','1 列3 层4 内侧',1,1000.0000,870236199186501,'1-3-4-1',1,NULL,870237539827785,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649887304,'1-3-4-2','1 列3 层4 外侧',1,1000.0000,870236199186501,'1-3-4-2',1,NULL,870237539827786,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649887305,'1-4-1-1','1 列4 层1 内侧',1,1000.0000,870236199186501,'1-4-1-1',1,NULL,870237539827787,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649887306,'1-4-1-2','1 列4 层1 外侧',1,1000.0000,870236199186501,'1-4-1-2',1,NULL,870237539827788,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649887307,'1-4-2-1','1 列4 层2 内侧',1,1000.0000,870236199186501,'1-4-2-1',1,NULL,870237539831877,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649891397,'1-4-2-2','1 列4 层2 外侧',1,1000.0000,870236199186501,'1-4-2-2',1,NULL,870237539831878,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649891398,'1-4-3-1','1 列4 层3 内侧',1,1000.0000,870236199186501,'1-4-3-1',1,NULL,870237539831879,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649891399,'1-4-3-2','1 列4 层3 外侧',1,1000.0000,870236199186501,'1-4-3-2',1,NULL,870237539831880,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649891400,'1-4-4-1','1 列4 层4 内侧',1,1000.0000,870236199186501,'1-4-4-1',1,NULL,870237539831881,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649891401,'1-4-4-2','1 列4 层4 外侧',1,1000.0000,870236199186501,'1-4-4-2',1,NULL,870237539831882,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649891402,'1-5-1-1','1 列5 层1 内侧',1,1000.0000,870236199186501,'1-5-1-1',1,NULL,870237539831883,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649891403,'1-5-1-2','1 列5 层1 外侧',1,1000.0000,870236199186501,'1-5-1-2',1,NULL,870237539835973,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649895493,'1-5-2-1','1 列5 层2 内侧',1,1000.0000,870236199186501,'1-5-2-1',1,NULL,870237539835974,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649895494,'1-5-2-2','1 列5 层2 外侧',1,1000.0000,870236199186501,'1-5-2-2',1,NULL,870237539835975,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649895495,'1-5-3-1','1 列5 层3 内侧',1,1000.0000,870236199186501,'1-5-3-1',1,NULL,870237539835976,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649895496,'1-5-3-2','1 列5 层3 外侧',1,1000.0000,870236199186501,'1-5-3-2',1,NULL,870237539835977,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649895497,'1-5-4-1','1 列5 层4 内侧',1,1000.0000,870236199186501,'1-5-4-1',1,NULL,870237539835978,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649895498,'1-5-4-2','1 列5 层4 外侧',1,1000.0000,870236199186501,'1-5-4-2',1,NULL,870237539835979,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649895499,'2-1-1-1','2 列1 层1 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539835980,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649899589,'2-1-1-2','2 列1 层1 外侧',1,1000.0000,870236199186501,'2-1-1-2',1,NULL,870237539835981,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649899590,'2-1-2-1','2 列1 层2 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539840069,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649899591,'2-1-2-2','2 列1 层2 外侧',1,1000.0000,870236199186501,'2-1-2-2',1,NULL,870237539840070,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649899592,'2-1-3-1','2 列1 层3 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539840071,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649899593,'2-1-3-2','2 列1 层3 外侧',1,1000.0000,870236199186501,'2-1-3-2',1,NULL,870237539840072,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649899594,'2-1-4-1','2 列1 层4 内侧',1,1000.0000,870236199186501,'',1,NULL,NULL,870237539840073,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649899595,'2-1-4-2','2 列1 层4 外侧',1,1000.0000,870236199186501,'1-1-2-1',2,NULL,870237539819589,870237539840074,220.0000,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649903685,'2-2-1-1','2 列2 层1 内侧',1,1000.0000,870236199186501,'2-2-1-1',1,NULL,870237539840075,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649903686,'2-2-1-2','2 列2 层1 外侧',1,1000.0000,870236199186501,'2-2-1-2',1,NULL,870237539840076,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649903687,'2-2-2-1','2 列2 层2 内侧',1,1000.0000,870236199186501,'2-2-2-1',1,NULL,870237539840077,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649903688,'2-2-2-2','2 列2 层2 外侧',1,1000.0000,870236199186501,'2-2-2-2',1,NULL,870237539840078,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649903689,'2-2-3-1','2 列2 层3 内侧',1,1000.0000,870236199186501,'2-2-3-1',1,NULL,870237539840079,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649903690,'2-2-3-2','2 列2 层3 外侧',1,1000.0000,870236199186501,'2-2-3-2',1,NULL,870237539840080,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649907781,'2-2-4-1','2 列2 层4 内侧',1,1000.0000,870236199186501,'2-2-4-1',1,NULL,870237539840081,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649907782,'2-2-4-2','2 列2 层4 外侧',1,1000.0000,870236199186501,'2-2-4-2',1,NULL,870237539840082,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649907783,'2-3-1-1','2 列3 层1 内侧',1,1000.0000,870236199186501,'2-3-1-1',1,NULL,870237539844165,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649907784,'2-3-1-2','2 列3 层1 外侧',1,1000.0000,870236199186501,'2-3-1-2',1,NULL,870237539844166,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649907785,'2-3-2-1','2 列3 层2 内侧',1,1000.0000,870236199186501,'2-3-2-1',1,NULL,870237539844167,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649907786,'2-3-2-2','2 列3 层2 外侧',1,1000.0000,870236199186501,'2-3-2-2',1,NULL,870237539844168,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649907787,'2-3-3-1','2 列3 层3 内侧',1,1000.0000,870236199186501,'2-3-3-1',1,NULL,870237539844169,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649911877,'2-3-3-2','2 列3 层3 外侧',1,1000.0000,870236199186501,'2-3-3-2',1,NULL,870237539844170,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649911878,'2-3-4-1','2 列3 层4 内侧',1,1000.0000,870236199186501,'2-3-4-1',1,NULL,870237539844171,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649911879,'2-3-4-2','2 列3 层4 外侧',1,1000.0000,870236199186501,'2-3-4-2',1,NULL,870237539844172,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649911880,'2-4-1-1','2 列4 层1 内侧',1,1000.0000,870236199186501,'2-4-1-1',1,NULL,870237539844173,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649911881,'2-4-1-2','2 列4 层1 外侧',1,1000.0000,870236199186501,'2-4-1-2',1,NULL,870237539848261,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649911882,'2-4-2-1','2 列4 层2 内侧',1,1000.0000,870236199186501,'2-4-2-1',1,NULL,870237539848262,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649911883,'2-4-2-2','2 列4 层2 外侧',1,1000.0000,870236199186501,'2-4-2-2',1,NULL,870237539848263,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649915973,'2-4-3-1','2 列4 层3 内侧',1,1000.0000,870236199186501,'2-4-3-1',1,NULL,870237539848264,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649915974,'2-4-3-2','2 列4 层3 外侧',1,1000.0000,870236199186501,'2-4-3-2',1,NULL,870237539848265,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649915975,'2-4-4-1','2 列4 层4 内侧',1,1000.0000,870236199186501,'2-4-4-1',1,NULL,870237539848266,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649915976,'2-4-4-2','2 列4 层4 外侧',1,1000.0000,870236199186501,'2-4-4-2',1,NULL,870237539848267,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649915977,'2-5-1-1','2 列5 层1 内侧',1,1000.0000,870236199186501,'2-5-1-1',1,NULL,870237539848268,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649915978,'2-5-1-2','2 列5 层1 外侧',1,1000.0000,870236199186501,'2-5-1-2',1,NULL,870237539852357,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649920069,'2-5-2-1','2 列5 层2 内侧',1,1000.0000,870236199186501,'2-5-2-1',1,NULL,870237539852358,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649920070,'2-5-2-2','2 列5 层2 外侧',1,1000.0000,870236199186501,'2-5-2-2',1,NULL,870237539852359,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649920071,'2-5-3-1','2 列5 层3 内侧',1,1000.0000,870236199186501,'2-5-3-1',1,NULL,870237539852360,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06',NULL,1300000000101,'超级管理员',NULL,NULL),(870237649920072,'2-5-3-2','2 列5 层3 外侧',4,1000.0000,870236199186501,'',1,NULL,NULL,870237539852361,0.0000,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06','2026-11-14 11:17:32',1300000000101,'超级管理员',1300000000101,'超级管理员'),(870237649920073,'2-5-4-1','2 列5 层4 内侧',3,1000.0000,870236199186501,'2-5-4-1',1,NULL,870237539852362,NULL,NULL,NULL,NULL,NULL,NULL,'','2026-11-14 11:06:06','2026-11-14 11:17:27',1300000000101,'超级管理员',1300000000101,'超级管理员'),(870237649920074,'2-5-4-2','2 列5 层4 外侧',2,1000.0000,870236199186501,'2-5-4-2',1,NULL,870237539852363,NULL,NULL,NULL,1500.0000,2000.0000,1.0000,'','2026-11-14 11:06:06','2026-11-14 11:16:40',1300000000101,'超级管理员',1300000000101,'超级管理员'),(871988928319557,'1-1-1','1 列1 层1',1,1000.0000,871988214767685,'1-1-1',1,NULL,871988742180933,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928327749,'1-1-2','1 列1 层2',1,1000.0000,871988214767685,'1-1-2',1,NULL,871988742197317,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928331845,'1-1-3','1 列1 层3',1,1000.0000,871988214767685,'1-1-3',1,NULL,871988742197318,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928331846,'1-1-4','1 列1 层4',1,1000.0000,871988214767685,'2-1-4',1,NULL,871988742209609,871988742201413,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928335941,'1-2-1','1 列2 层1',1,1000.0000,871988214767685,'1-2-1',1,NULL,871988742201414,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928335942,'1-2-2','1 列2 层2',1,1000.0000,871988214767685,'1-2-2',1,NULL,871988742201415,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928335943,'1-2-3','1 列2 层3',1,1000.0000,871988214767685,'1-2-3',1,NULL,871988742201416,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928335944,'1-2-4','1 列2 层4',1,1000.0000,871988214767685,'1-2-4',1,NULL,871988742201417,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928335945,'1-3-1','1 列3 层1',1,1000.0000,871988214767685,'1-3-1',1,NULL,871988742201418,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928335946,'1-3-2','1 列3 层2',1,1000.0000,871988214767685,'1-3-2',1,NULL,871988742201419,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928335947,'1-3-3','1 列3 层3',1,1000.0000,871988214767685,'1-3-3',1,NULL,871988742201420,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928340037,'1-3-4','1 列3 层4',1,1000.0000,871988214767685,'1-3-4',1,NULL,871988742205509,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928340038,'1-4-1','1 列4 层1',1,1000.0000,871988214767685,'1-4-1',1,NULL,871988742205510,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928340039,'1-4-2','1 列4 层2',1,1000.0000,871988214767685,'1-4-2',1,NULL,871988742205511,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928340040,'1-4-3','1 列4 层3',1,1000.0000,871988214767685,'1-4-3',1,NULL,871988742205512,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928340041,'1-4-4','1 列4 层4',1,1000.0000,871988214767685,'1-4-4',1,NULL,871988742205513,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928340042,'1-5-1','1 列5 层1',1,1000.0000,871988214767685,'1-5-1',1,NULL,871988742205514,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928340043,'1-5-2','1 列5 层2',1,1000.0000,871988214767685,'1-5-2',1,NULL,871988742205515,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928344133,'1-5-3','1 列5 层3',1,1000.0000,871988214767685,'1-5-3',1,NULL,871988742205516,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988928344134,'1-5-4','1 列5 层4',1,1000.0000,871988214767685,'1-5-4',1,NULL,871988742209605,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:04',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969889861,'2-1-1','2 列1 层1',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969889862,'2-1-2','2 列1 层2',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969893957,'2-1-3','2 列1 层3',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969893958,'2-1-4','2 列1 层4',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969898053,'2-2-1','2 列2 层1',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969898054,'2-2-2','2 列2 层2',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969902149,'2-2-3','2 列2 层3',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969902150,'2-2-4','2 列2 层4',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969906245,'2-3-1','2 列3 层1',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969910341,'2-3-2','2 列3 层2',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969914437,'2-3-3','2 列3 层3',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969914438,'2-3-4','2 列3 层4',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969914439,'2-4-1','2 列4 层1',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969914440,'2-4-2','2 列4 层2',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969914441,'2-4-3','2 列4 层3',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969914442,'2-4-4','2 列4 层4',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969914443,'2-5-1','2 列5 层1',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969918533,'2-5-2','2 列5 层2',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969918534,'2-5-3','2 列5 层3',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(871988969918535,'2-5-4','2 列5 层4',1,1000.0000,871988214767685,'',1,NULL,NULL,NULL,NULL,NULL,3000.0000,3000.0000,3000.0000,'','2026-11-19 09:52:14',NULL,1300000000101,'超级管理员',NULL,NULL),(879436558590021,'AI-CONT-RETEST-01','AI重测托盘已修改',1,0.0000,871988214767685,'AI-LOC-RETEST-01',1,NULL,NULL,NULL,NULL,120.0000,NULL,NULL,NULL,'AI容器修改通过','2026-12-10 10:56:33','2026-12-10 11:00:10',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879478313455685,'AI-NATIVE-CTN-01','AI原生容器01已修改',1,0.0000,879474594844741,'AI-NATIVE-LOC-01',1,NULL,NULL,NULL,NULL,100.0000,NULL,NULL,NULL,'AI容器修改测试','2026-12-10 13:46:27','2026-12-10 13:47:29',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_container` ENABLE KEYS */;

--
-- Table structure for table `wms_container_content`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_container_content` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `container_id` bigint NOT NULL COMMENT '容器ID',
  `location_id` bigint DEFAULT NULL COMMENT '当前所在库位ID',
  `sku_id` bigint NOT NULL COMMENT 'SKU ID',
  `batch_id` bigint DEFAULT NULL COMMENT '批次ID',
  `quantity` decimal(18,4) NOT NULL COMMENT '装载数量',
  `locked_quantity` decimal(18,4) NOT NULL COMMENT '锁定数量',
  `quality_status` tinyint NOT NULL COMMENT '1-合格 2-待检 3-不合格 4-冻结',
  `source_order_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '来源单号',
  `status` tinyint NOT NULL COMMENT '1-在库 2-锁定 3-已清空',
  `unit` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '库存单位快照',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `idx_content_container` (`container_id`) USING BTREE,
  KEY `index_wms_container_content_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='容器装载明细（托盘/料箱内容物，原先只有 current_unit_qty 计数）';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_container_content`
--

/*!40000 ALTER TABLE `wms_container_content` DISABLE KEYS */;
INSERT IGNORE INTO `wms_container_content` VALUES (876248093356101,870237649883206,870237539823690,870291861184581,NULL,10.0000,5.0000,1,NULL,1,'个','2026-12-01 10:42:39',NULL,1300000000101,'超级管理员',NULL,NULL),(876248093675589,870237649883206,870237539823690,870291518697541,NULL,10.0000,8.0000,1,NULL,1,'个','2026-12-01 10:42:39',NULL,1300000000101,'超级管理员',NULL,NULL),(876248136523845,870237649879112,870237539823685,870300412358725,NULL,0.0000,0.0000,1,NULL,3,'个','2026-12-01 10:42:50',NULL,1300000000101,'超级管理员',NULL,NULL),(876248136564805,870237649879112,870237539823685,870291861184581,NULL,0.0000,0.0000,1,NULL,3,'个','2026-12-01 10:42:50',NULL,1300000000101,'超级管理员',NULL,NULL),(876248193212485,870237649899595,870237539819589,870237067264069,NULL,90.0000,0.0000,1,NULL,1,'个','2026-12-01 10:43:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876248193294405,870237649899595,870237539819589,870300412358725,NULL,110.0000,100.0000,1,'RW-20261201-0002',1,'个','2026-12-01 10:43:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876266937864261,870237649899595,870237539819589,870291861184581,NULL,10.0000,0.0000,1,'RW-20261201-0002',1,NULL,'2026-12-01 11:59:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876266937884741,870237649899595,870237539819589,870291518697541,NULL,10.0000,0.0000,1,'RW-20261201-0002',1,NULL,'2026-12-01 11:59:20',NULL,1300000000101,'超级管理员',NULL,NULL),(879439815168069,879436558590021,879435203616837,990000000000201,NULL,0.0000,0.0000,2,NULL,1,'箱','2026-12-10 11:09:48','2026-12-10 11:10:48',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879478777917509,879478313455685,879477719187525,879447249281093,NULL,0.0000,0.0000,1,'AI-NATIVE-SRC-01',1,'个','2026-12-10 13:48:21',NULL,1300000000101,'超级管理员',NULL,NULL),(990000000000951,870237649870917,870237539815493,990000000000201,NULL,200.0000,31.0000,1,'AI-7STEP-TEST',1,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000952,870237649870917,870237539815493,990000000000202,NULL,200.0000,26.0000,1,'AI-7STEP-TEST',1,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000953,870237649870917,870237539815493,990000000000203,NULL,200.0000,36.0000,1,'AI-7STEP-TEST',1,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_container_content` ENABLE KEYS */;

--
-- Table structure for table `wms_device`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_device` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `device_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '设备编码',
  `device_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '设备名称',
  `device_type` tinyint(1) NOT NULL COMMENT '设备类型 1-堆垛机 2-穿梭车 3-输送线 4-升降机 5-扫码设备',
  `warehouse_id` bigint NOT NULL COMMENT '所属仓库',
  `status` tinyint(1) NOT NULL COMMENT '状态 0-停用 1-正常 2-故障 3-维护中',
  `maintain_cycle` int DEFAULT NULL COMMENT '维保周期(天)',
  `last_maintain_time` datetime DEFAULT NULL COMMENT '上次维保时间',
  `next_maintain_time` int DEFAULT NULL COMMENT '提醒天数',
  `device_ip` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '设备通讯IP',
  `port` int DEFAULT NULL COMMENT '通讯端口',
  `protocol_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '通讯协议 OPC UA/TCP/Modbus',
  `current_x` int DEFAULT NULL COMMENT '前X坐标，用于匹配算法计算距离最近设备',
  `current_y` int DEFAULT NULL COMMENT '当前Y坐标',
  `current_z` int DEFAULT NULL COMMENT '当前Z坐标',
  `priority` int DEFAULT NULL COMMENT '设备自身优先级，避让算法中高优先级设备可要求低优先级让路',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `wcs_device_pk` (`device_code`) USING BTREE,
  KEY `index_wms_device_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='立库WCS设备档案表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_device`
--

/*!40000 ALTER TABLE `wms_device` DISABLE KEYS */;
INSERT IGNORE INTO `wms_device` VALUES (870236843397189,'device1','垛机1',1,870236199186501,1,180,'2026-12-09 19:42:41',NULL,NULL,NULL,NULL,NULL,NULL,NULL,100,'2026-11-14 11:02:49',NULL,1300000000101,'超级管理员',NULL,NULL),(870292475363397,'dev2','堆垛机2',1,870236199186501,1,180,'2026-11-18 16:59:28',NULL,NULL,NULL,NULL,NULL,NULL,NULL,100,'2026-11-14 14:49:11',NULL,1300000000101,'超级管理员',NULL,NULL),(871988534255685,'dj_tp8r1r','剁机',1,871988214767685,1,180,'2026-11-19 09:50:28',7,NULL,NULL,NULL,NULL,NULL,NULL,100,'2026-11-19 09:50:28',NULL,1300000000101,'超级管理员',NULL,NULL),(879449064779845,'AI-DEV-1210-01','AI测试堆垛机已修改',1,871988214767685,1,45,'2026-12-10 12:32:34',NULL,'192.168.3.201',5000,'TCP',NULL,NULL,NULL,8,'2026-12-10 11:47:26','2026-12-10 11:50:00',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879470264868933,'AI-NATIVE-DEV-03','AI原生表单修改成功',1,871988214767685,1,45,'2026-12-10 13:13:42',NULL,'',NULL,'',NULL,NULL,NULL,1,'2026-12-10 13:13:42','2026-12-10 13:16:16',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879489843015749,'AI-NATIVE-DEV-01','AI原生设备01已修改',1,879415951192133,1,45,'2026-12-10 15:00:09',NULL,'192.168.1.101',503,'ModbusTCP',NULL,NULL,NULL,1,'2026-12-10 14:33:22','2026-12-10 14:35:37',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_device` ENABLE KEYS */;

--
-- Table structure for table `wms_device_maintenance_record`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_device_maintenance_record` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `record_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '维护单号',
  `device_id` bigint NOT NULL COMMENT '设备ID',
  `maintenance_type` tinyint NOT NULL COMMENT '维护类型：1保养 2维修 3点检 4校准',
  `title` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '标题/故障简述',
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '详细描述',
  `status` tinyint NOT NULL COMMENT '状态：1待处理 2处理中 3完成 4取消',
  `report_time` datetime NOT NULL COMMENT '报修/发起时间',
  `start_time` datetime DEFAULT NULL COMMENT '开始处理',
  `end_time` datetime DEFAULT NULL COMMENT '处理完成',
  `assignee_id` bigint DEFAULT NULL COMMENT '处理人',
  `solution` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '处理措施',
  `labor_minutes` int NOT NULL COMMENT '工时(分钟)',
  `total_cost` decimal(12,2) NOT NULL COMMENT '总成本',
  `parts_json` json DEFAULT NULL COMMENT '备件',
  `attachments_json` json DEFAULT NULL COMMENT '附件',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_record_no` (`record_no`) USING BTREE,
  KEY `idx_device_time` (`device_id`,`report_time`) USING BTREE,
  KEY `idx_status_time` (`status`,`report_time`) USING BTREE,
  KEY `index_wms_device_maintenance_record_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='设备维护记录';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_device_maintenance_record`
--

/*!40000 ALTER TABLE `wms_device_maintenance_record` DISABLE KEYS */;
INSERT IGNORE INTO `wms_device_maintenance_record` VALUES (871735273005125,'SB-20261118-0001',870236843397189,1,'保养设备','设备定期保养',3,'2026-11-18 16:38:43','2026-11-18 16:38:59','2026-11-18 16:40:15',1300000000111,NULL,1,0.00,NULL,NULL,'2026-11-18 16:39:56','2026-11-18 16:44:30',1300000000101,'超级管理员',1300000000101,'超级管理员'),(871740240605253,'SB-20261118-0002',870292475363397,1,'2',NULL,1,'2026-11-18 16:59:28','2026-11-18 00:00:00','2026-11-19 00:00:00',1300000000115,NULL,1440,5.00,'[{\"qty\": 1, \"code\": \"1\", \"name\": \"轴承\", \"price\": 5}]',NULL,'2026-11-18 17:00:09',NULL,1300000000101,'超级管理员',NULL,NULL),(879460155936837,'DEV-20261210-0001',879449064779845,2,'AI测试维护单已修改','AI真实测试',1,'2026-12-10 12:32:34',NULL,NULL,1300000000112,'已更换电机',0,0.00,NULL,NULL,'2026-12-10 12:32:34','2026-12-10 12:33:18',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879496650973253,'DEV-20261210-0002',879489843015749,1,'AI原生设备保养01已修改','AI原生表单测试',1,'2026-12-10 15:00:09',NULL,NULL,NULL,'清洁设备',0,0.00,NULL,NULL,'2026-12-10 15:01:04','2026-12-10 15:04:10',1300000000101,'超级管理员',1300000000101,'超级管理员'),(990000000000801,'AI-MNT-001',870236843397189,1,'AI模拟维护-1','AI-SEED-20261207',3,'2026-11-02 19:56:58',NULL,NULL,NULL,NULL,60,100.00,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000802,'AI-MNT-002',870292475363397,2,'AI模拟维护-2','AI-SEED-20261207',3,'2026-09-28 19:56:58',NULL,NULL,NULL,NULL,75,125.00,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000803,'AI-MNT-003',871988534255685,3,'AI模拟维护-3','AI-SEED-20261207',3,'2026-08-24 19:56:58',NULL,NULL,NULL,NULL,90,150.00,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000804,'AI-MNT-004',870236843397189,1,'AI模拟维护-4','AI-SEED-20261207',3,'2026-07-20 19:56:58',NULL,NULL,NULL,NULL,105,175.00,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000805,'AI-MNT-005',870292475363397,2,'AI模拟维护-5','AI-SEED-20261207',3,'2026-06-15 19:56:58',NULL,NULL,NULL,NULL,120,200.00,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000806,'AI-MNT-006',871988534255685,3,'AI模拟维护-6','AI-SEED-20261207',3,'2026-05-11 19:56:58',NULL,NULL,NULL,NULL,135,225.00,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000807,'AI-MNT-007',870236843397189,1,'AI模拟维护-7','AI-SEED-20261207',3,'2026-04-06 19:56:58',NULL,NULL,NULL,NULL,150,250.00,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000808,'AI-MNT-008',870292475363397,2,'AI模拟维护-8','AI-SEED-20261207',3,'2026-03-02 19:56:58',NULL,NULL,NULL,NULL,165,275.00,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_device_maintenance_record` ENABLE KEYS */;

--
-- Table structure for table `wms_device_maintenance_record_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_device_maintenance_record_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `record_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '维护单号',
  `device_id` bigint NOT NULL COMMENT '设备ID',
  `maintenance_type` tinyint NOT NULL COMMENT '维护类型：1保养 2维修 3点检 4校准',
  `title` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '标题/故障简述',
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '详细描述',
  `status` tinyint NOT NULL COMMENT '状态：1待处理 2处理中 3完成 4取消',
  `report_time` datetime NOT NULL COMMENT '报修/发起时间',
  `start_time` datetime DEFAULT NULL COMMENT '开始处理',
  `end_time` datetime DEFAULT NULL COMMENT '处理完成',
  `assignee_id` bigint DEFAULT NULL COMMENT '处理人',
  `solution` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '处理措施',
  `labor_minutes` int NOT NULL COMMENT '工时(分钟)',
  `total_cost` decimal(12,2) NOT NULL COMMENT '总成本',
  `parts_json` json DEFAULT NULL COMMENT '备件',
  `attachments_json` json DEFAULT NULL COMMENT '附件',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_device_maintenance_record_bak_20261207`
--

/*!40000 ALTER TABLE `wms_device_maintenance_record_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_device_maintenance_record_bak_20261207` VALUES (871735273005125,'SB-20261118-0001',870236843397189,1,'保养设备','设备定期保养',3,'2026-11-18 16:38:43','2026-11-18 16:38:59','2026-11-18 16:40:15',1300000000111,NULL,1,0.00,NULL,NULL,'2026-11-18 16:39:56','2026-11-18 16:44:30',1300000000101,'超级管理员',1300000000101,'超级管理员'),(871740240605253,'SB-20261118-0002',870292475363397,1,'2',NULL,1,'2026-11-18 16:59:28','2026-11-18 00:00:00','2026-11-19 00:00:00',1300000000115,NULL,1440,5.00,'[{\"qty\": 1, \"code\": \"1\", \"name\": \"轴承\", \"price\": 5}]',NULL,'2026-11-18 17:00:09',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_device_maintenance_record_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_encoding_rule`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_encoding_rule` (
  `id` bigint NOT NULL COMMENT '主键',
  `create_time` datetime NOT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `biz_code` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '业务对象唯一标识，如 INBOUND_ORDER、LOCATION',
  `rule_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '规则名称',
  `scene_type` tinyint NOT NULL COMMENT '场景：1库位 2入库单 3出库单 4波次 9其他',
  `warehouse_type` tinyint DEFAULT NULL COMMENT '库位模板：1仓库模板 2库区模板；scene_type=1时有效',
  `section_symbol` varchar(5) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '段间统一分隔符',
  `segment_config` json NOT NULL COMMENT '分段配置数组，见示例',
  `status` tinyint NOT NULL COMMENT '状态：1启用 0停用',
  `remark` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `is_delete` tinyint NOT NULL COMMENT '逻辑删除',
  `seq_current_value` bigint NOT NULL COMMENT '流水当前值',
  `seq_step` int NOT NULL COMMENT '流水步长',
  `seq_init_value` bigint NOT NULL COMMENT '流水初始值',
  `seq_length` int NOT NULL COMMENT '流水位数，不足左补0',
  `seq_reset_type` tinyint NOT NULL COMMENT '重置周期：0不重置 1按日 2按月 3按年',
  `seq_last_reset_time` datetime DEFAULT NULL COMMENT '上次重置时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_object_active` (`biz_code`,`is_delete`) USING BTREE,
  KEY `idx_scene` (`scene_type`,`warehouse_type`,`status`) USING BTREE,
  KEY `index_wms_encoding_rule_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS编码规则表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_encoding_rule`
--

/*!40000 ALTER TABLE `wms_encoding_rule` DISABLE KEYS */;
INSERT IGNORE INTO `wms_encoding_rule` VALUES (1300000000861,'2026-10-30 00:00:00','2026-12-10 15:54:13','BATCH_NO','批次号规则-日期流水',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"B\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'批次号默认生成规则（批次档案留空时自动生成）',0,1,1,1,4,1,'2026-12-10 15:54:13',NULL,NULL,NULL,NULL),(1300000000862,'2026-10-30 00:00:00','2026-12-10 15:35:22','INBOUND_RESERVE','入库预约单-日期流水',2,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"RKYY\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'入库预约单默认生成规则（新建不填单号时自动生成）',0,1,1,1,4,1,'2026-12-10 15:35:22',NULL,NULL,NULL,NULL),(1300000000863,'2026-10-30 00:00:00','2026-12-10 15:54:13','INBOUND_ORDER','入库单-日期流水',2,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"RK\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'入库单默认生成规则（新建/预约转单时自动生成）',0,1,1,1,4,1,'2026-12-10 15:54:13',NULL,NULL,NULL,NULL),(1300000000864,'2026-10-30 00:00:00','2026-12-05 08:40:23','QC_ORDER','质检单-日期流水',2,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"ZJ\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'质检单默认生成规则（收货质检时自动生成）',0,0,1,1,4,1,NULL,NULL,NULL,NULL,NULL),(1300000000865,'2026-10-30 00:00:00','2026-12-11 09:09:50','PUTAWAY_TASK','上架任务-日期流水',2,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"SJ\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'上架任务默认生成规则（免检/质检合格上架时自动生成）',0,2,1,1,4,1,'2026-12-11 08:34:24',NULL,NULL,NULL,NULL),(1300000000866,'2026-10-30 00:00:00','2026-12-09 19:42:44','OUTBOUND_RESERVE','出库预约单-日期流水',3,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"CKYY\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'出库预约单默认生成规则（新建不填单号时自动生成）',0,6,1,1,4,1,'2026-12-09 14:24:51',NULL,NULL,NULL,NULL),(1300000000867,'2026-10-30 00:00:00','2026-12-10 16:44:56','OUTBOUND_ORDER','出库订单-日期流水',3,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"CK\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'出库订单默认生成规则（新建/预约转单时自动生成）',0,1,1,1,4,1,'2026-12-10 16:44:56',NULL,NULL,NULL,NULL),(1300000000868,'2026-10-30 00:00:00','2026-12-09 16:47:00','WAVE_NO','波次-日期流水',4,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"BC\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'波次默认生成规则（加入波次时自动生成）',0,3,1,1,4,1,'2026-12-09 08:59:32',NULL,NULL,NULL,NULL),(1300000000869,'2026-10-30 00:00:00','2026-12-05 08:40:23','PICK_TASK','拣货任务-日期流水',3,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"JH\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'拣货任务默认生成规则（波次下发拣货时自动生成）',0,0,1,1,4,1,NULL,NULL,NULL,NULL,NULL),(1300000000870,'2026-10-30 00:00:00','2026-12-05 08:40:23','RECHECK_ORDER','复核单-日期流水',3,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"FH\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'复核单默认生成规则（拣货任务确认后生成，一任务一单）',0,0,1,1,4,1,NULL,NULL,NULL,NULL,NULL),(1300000000871,'2026-10-30 00:00:00','2026-12-09 19:41:58','MOVEMENT_ORDER','库存操作单-日期流水',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"KZ\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'库存操作单默认生成规则（移库/台账快捷操作时自动生成）',0,2,1,1,4,1,'2026-12-09 19:41:29',NULL,NULL,NULL,NULL),(1300000000872,'2026-10-30 00:00:00','2026-12-05 08:40:23','CHECK_ORDER','盘点单-日期流水',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"PD\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'盘点单默认生成规则（新建不填单号时自动生成）',0,0,1,1,4,1,NULL,NULL,NULL,NULL,NULL),(1300000000873,'2026-10-30 00:00:00','2026-12-11 09:10:57','TASK_NO','统一任务单号-日期流水',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"RW\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'统一任务单号默认生成规则（双写镜像任务时自动生成）',0,2,1,1,4,1,'2026-12-11 08:46:51',NULL,NULL,NULL,NULL),(1300000000874,'2026-10-30 00:00:00','2026-12-09 19:42:47','SN_NO','序列号-日期流水',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"SN\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'序列号默认生成规则（SN 物料收货未录入时自动生成）',0,6,1,1,6,1,'2026-12-09 19:41:43',NULL,NULL,NULL,NULL),(1300000000875,'2026-10-30 00:00:00','2026-12-10 15:01:04','DEVICE_MAINTENANCE','设备维护单-日期流水',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"DEV\"}, {\"type\": \"DATE\", \"format\": \"yyyyMMdd\"}, {\"type\": \"SEQ\"}]',1,'设备维护单默认生成规则（新增未填维护单号时自动生成）',0,2,1,1,4,1,'2026-12-10 12:32:34',NULL,NULL,NULL,NULL),(879210647916613,'2026-12-09 19:37:19','2026-12-09 19:37:19','AI_RULE_96816222','AI矩阵规则96816222改',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"AI\"}, {\"type\": \"SEQ\"}]',1,NULL,1,0,1,1,6,0,NULL,1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211269271621,'2026-12-09 19:39:51','2026-12-09 19:39:51','AI_RULE_96816379','AI矩阵规则96816379改',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"AI\"}, {\"type\": \"SEQ\"}]',1,NULL,1,0,1,1,6,0,NULL,1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211702054981,'2026-12-09 19:41:36','2026-12-09 19:41:37','AI_RULE_96816484','AI矩阵规则96816484改',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"AI\"}, {\"type\": \"SEQ\"}]',1,NULL,1,0,1,1,6,0,NULL,1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211819397189,'2026-12-09 19:42:05','2026-12-09 19:42:05','AI_RULE_96816514','AI矩阵规则96816514改',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"AI\"}, {\"type\": \"SEQ\"}]',1,NULL,1,0,1,1,6,0,NULL,1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211961122885,'2026-12-09 19:42:40','2026-12-09 19:42:40','AI_RULE_96816549','AI矩阵规则96816549改',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"AI\"}, {\"type\": \"SEQ\"}]',1,NULL,1,0,1,1,6,0,NULL,1300000000101,'超级管理员',1300000000101,'超级管理员'),(879451503497285,'2026-12-10 11:57:22','2026-12-10 11:57:22','AI_RULE_1210_01','AI测试编码规则',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"AI\"}, {\"type\": \"SEQ\"}]',1,'AI编码规则测试',0,0,1,1,4,0,NULL,1300000000101,'超级管理员',NULL,NULL),(879453538127941,'2026-12-10 12:05:38','2026-12-10 12:07:20','AI_RULE_1210_02','AI测试编码规则2已修改',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"AI\"}, {\"type\": \"SEQ\"}]',1,'AI编码规则修改通过2',0,0,1,1,5,0,NULL,1300000000101,'超级管理员',1300000000101,'超级管理员'),(879493318172741,'2026-12-10 14:47:30','2026-12-10 14:49:56','AI-NATIVE-CODE-01','AI原生编码规则01已修改',9,NULL,'-','[{\"type\": \"FIXED\", \"value\": \"AI\"}, {\"type\": \"SEQ\"}]',1,'AI原生编码规则修改测试',0,0,1,1,8,0,NULL,1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_encoding_rule` ENABLE KEYS */;

--
-- Table structure for table `wms_inbound_order`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inbound_order` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '入库单号',
  `reserve_id` bigint DEFAULT NULL COMMENT '来源预约单Id',
  `reserve_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源预约单号',
  `type` int NOT NULL COMMENT '入库类型：1采购入库 2退货入库 3调拨入库 4归还入库 5生产入库 6其他入库',
  `merchant_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源方名称T',
  `warehouse_id` bigint NOT NULL COMMENT '收货仓库Id',
  `receiver_user_id` bigint DEFAULT NULL COMMENT '收货员Id',
  `receiver_user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '收货员姓名T',
  `need_qc` tinyint(1) NOT NULL COMMENT '是否需要质检',
  `status` int NOT NULL COMMENT '状态：1待收货 2收货中 3待质检 4待上架 9已完成 0已取消',
  `receive_time` datetime DEFAULT NULL COMMENT '开始收货时间T',
  `finish_time` datetime DEFAULT NULL COMMENT '完成时间',
  `cancel_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '取消原因',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_inbound_order_N` (`order_no`) USING BTREE,
  KEY `index_wms_inbound_order_D` (`is_delete`) USING BTREE,
  KEY `index_wms_inbound_order_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_inbound_order_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS入库单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inbound_order`
--

/*!40000 ALTER TABLE `wms_inbound_order` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inbound_order` VALUES (876255181213765,'RK-20261201-0001',876252374814789,'RKYY-20261201-0001',1,'阿里巴巴',870236199186501,NULL,'',0,9,'2026-12-01 11:12:04','2026-12-01 11:59:20','','',0,NULL,'2026-12-01 11:11:30',NULL,1300000000101,'超级管理员',NULL,NULL),(876256749105221,'RK-20261201-0002',NULL,'',1,'',870236199186501,NULL,'',0,1,NULL,NULL,'','',0,NULL,'2026-12-01 11:17:52',NULL,1300000000101,'超级管理员',NULL,NULL),(876256750321733,'RK-20261201-0003',NULL,'',1,'',870236199186501,NULL,'',0,4,'2026-12-01 11:18:18',NULL,'','',0,NULL,'2026-12-01 11:17:53',NULL,1300000000101,'超级管理员',NULL,NULL),(876587944714309,'RK-20261202-0001',NULL,'',1,'阿里巴巴',870236199186501,NULL,'',0,4,'2026-12-02 09:45:35',NULL,'','',0,NULL,'2026-12-02 09:45:31',NULL,1300000000101,'超级管理员',NULL,NULL),(876588764131397,'RK-20261202-0002',NULL,'',1,'腾讯',870236199186501,NULL,'',0,4,'2026-12-02 09:49:06',NULL,'','',0,NULL,'2026-12-02 09:48:51',NULL,1300000000101,'超级管理员',NULL,NULL),(879095053393989,'RK-20261209-0001',NULL,'',1,'',870236199186501,NULL,'',1,1,NULL,NULL,'','',0,NULL,'2026-12-09 11:46:58',NULL,1300000000101,'超级管理员',NULL,NULL),(879210592079941,'RK-20261209-0002',NULL,'',1,'AI矩阵测试',870236199186501,NULL,'',1,1,NULL,NULL,'','',1,NULL,'2026-12-09 19:37:05','2026-12-09 19:37:06',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211232194629,'RK-20261209-0003',NULL,'',1,'AI矩阵测试',870236199186501,NULL,'',1,1,NULL,NULL,'','',1,NULL,'2026-12-09 19:39:42','2026-12-09 19:39:42',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211665735749,'RK-20261209-0004',NULL,'',1,'AI矩阵测试',870236199186501,NULL,'',1,1,NULL,NULL,'','',1,NULL,'2026-12-09 19:41:28','2026-12-09 19:41:28',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211784736837,'RK-20261209-0005',NULL,'',1,'AI矩阵测试',870236199186501,NULL,'',1,1,NULL,NULL,'','',1,NULL,'2026-12-09 19:41:57','2026-12-09 19:41:57',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211927896133,'RK-20261209-0006',NULL,'',1,'AI矩阵测试',870236199186501,NULL,'',1,1,NULL,NULL,'','',1,NULL,'2026-12-09 19:42:32','2026-12-09 19:42:32',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879509714595909,'RK-20261210-0001',NULL,'',1,'AI原生供应商01已修改',879415951192133,NULL,'',0,4,'2026-12-11 08:34:24',NULL,'','AI原生表单修改测试',0,NULL,'2026-12-10 15:54:13','2026-12-10 15:57:46',1300000000101,'超级管理员',1300000000101,'超级管理员'),(990000000000841,'AI-RK-001',NULL,'',1,'AI模拟供应商',870236199186501,NULL,'AI收货员',0,9,NULL,NULL,'','AI-SEED-20261207',0,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000842,'AI-RK-002',NULL,'',1,'AI模拟供应商',870236199186501,NULL,'AI收货员',0,4,NULL,NULL,'','AI-SEED-20261207',0,NULL,NULL,'2026-12-11 09:09:50',NULL,NULL,1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_inbound_order` ENABLE KEYS */;

--
-- Table structure for table `wms_inbound_order_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inbound_order_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '入库单号',
  `reserve_id` bigint DEFAULT NULL COMMENT '来源预约单Id',
  `reserve_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源预约单号',
  `type` int NOT NULL COMMENT '入库类型：1采购入库 2退货入库 3调拨入库 4归还入库 5生产入库 6其他入库',
  `merchant_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源方名称T',
  `warehouse_id` bigint NOT NULL COMMENT '收货仓库Id',
  `receiver_user_id` bigint DEFAULT NULL COMMENT '收货员Id',
  `receiver_user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '收货员姓名T',
  `need_qc` tinyint(1) NOT NULL COMMENT '是否需要质检',
  `status` int NOT NULL COMMENT '状态：1待收货 2收货中 3待质检 4待上架 9已完成 0已取消',
  `receive_time` datetime DEFAULT NULL COMMENT '开始收货时间T',
  `finish_time` datetime DEFAULT NULL COMMENT '完成时间',
  `cancel_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '取消原因',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inbound_order_bak_20261207`
--

/*!40000 ALTER TABLE `wms_inbound_order_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inbound_order_bak_20261207` VALUES (876255181213765,'RK-20261201-0001',876252374814789,'RKYY-20261201-0001',1,'阿里巴巴',870236199186501,NULL,'',0,9,'2026-12-01 11:12:04','2026-12-01 11:59:20','','',0,NULL,'2026-12-01 11:11:30',NULL,1300000000101,'超级管理员',NULL,NULL),(876256749105221,'RK-20261201-0002',NULL,'',1,'',870236199186501,NULL,'',0,1,NULL,NULL,'','',0,NULL,'2026-12-01 11:17:52',NULL,1300000000101,'超级管理员',NULL,NULL),(876256750321733,'RK-20261201-0003',NULL,'',1,'',870236199186501,NULL,'',0,4,'2026-12-01 11:18:18',NULL,'','',0,NULL,'2026-12-01 11:17:53',NULL,1300000000101,'超级管理员',NULL,NULL),(876587944714309,'RK-20261202-0001',NULL,'',1,'阿里巴巴',870236199186501,NULL,'',0,4,'2026-12-02 09:45:35',NULL,'','',0,NULL,'2026-12-02 09:45:31',NULL,1300000000101,'超级管理员',NULL,NULL),(876588764131397,'RK-20261202-0002',NULL,'',1,'腾讯',870236199186501,NULL,'',0,4,'2026-12-02 09:49:06',NULL,'','',0,NULL,'2026-12-02 09:48:51',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_inbound_order_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_inbound_order_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inbound_order_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_id` bigint NOT NULL COMMENT '入库单Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `expect_qty` decimal(18,4) NOT NULL COMMENT '应收数量',
  `recv_qty` decimal(18,4) NOT NULL COMMENT '实收数量',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `production_date` datetime DEFAULT NULL COMMENT '生产日期',
  `expire_date` datetime DEFAULT NULL COMMENT '有效期至',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `source_location_id` bigint DEFAULT NULL COMMENT '收货暂存库位Id',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_inbound_order_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS入库单明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inbound_order_detail`
--

/*!40000 ALTER TABLE `wms_inbound_order_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inbound_order_detail` VALUES (876255181275205,876255181213765,870300412358725,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:11:30','2026-12-01 11:12:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876255181283397,876255181213765,870291861184581,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:11:30','2026-12-01 11:12:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876255181283398,876255181213765,870291518697541,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:11:30','2026-12-01 11:12:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876256749133893,876256749105221,870300412358725,10.0000,0.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:17:52',NULL,1300000000101,'超级管理员',NULL,NULL),(876256750338117,876256750321733,870300412358725,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:17:53','2026-12-01 11:18:18',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876587944792133,876587944714309,870300412358725,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:45:31','2026-12-02 09:45:35',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876587944800325,876587944714309,870291861184581,30.0000,30.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:45:31','2026-12-02 09:45:35',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876588764164165,876588764131397,870291518697541,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:48:51','2026-12-02 09:49:06',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876588764164166,876588764131397,870291861184581,30.0000,30.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:48:51','2026-12-02 09:49:06',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876588764164167,876588764131397,870237067264069,20.0000,20.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:48:51','2026-12-02 09:49:06',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879095054282821,879095053393989,990000000000202,100.0000,0.0000,'B-20261209-0001',NULL,NULL,'',NULL,'','2026-12-09 11:46:58',NULL,1300000000101,'超级管理员',NULL,NULL),(879210593030213,879210592079941,870291861184581,1.0000,0.0000,'',NULL,NULL,'',NULL,'','2026-12-09 19:37:06',NULL,1300000000101,'超级管理员',NULL,NULL),(879211232657477,879211232194629,870291861184581,1.0000,0.0000,'',NULL,NULL,'',NULL,'','2026-12-09 19:39:42',NULL,1300000000101,'超级管理员',NULL,NULL),(879211666157637,879211665735749,870291861184581,1.0000,0.0000,'',NULL,NULL,'',NULL,'','2026-12-09 19:41:28',NULL,1300000000101,'超级管理员',NULL,NULL),(879211785175109,879211784736837,870291861184581,1.0000,0.0000,'',NULL,NULL,'',NULL,'','2026-12-09 19:41:57',NULL,1300000000101,'超级管理员',NULL,NULL),(879211928285253,879211927896133,870291861184581,1.0000,0.0000,'',NULL,NULL,'',NULL,'','2026-12-09 19:42:32',NULL,1300000000101,'超级管理员',NULL,NULL),(879510583734341,879509714595909,990000000000201,50.0000,50.0000,'B-20261210-0001',NULL,NULL,'',NULL,'','2026-12-10 15:54:13','2026-12-11 08:34:24',1300000000101,'超级管理员',1300000000101,'超级管理员'),(990000000000851,990000000000841,990000000000201,200.0000,185.0000,'AI-BATCH-01',NULL,NULL,'AI-CTN-01',NULL,'AI-SEED-20261207',NULL,NULL,NULL,NULL,NULL,NULL),(990000000000852,990000000000841,990000000000202,100.0000,100.0000,'AI-BATCH-02',NULL,NULL,'AI-CTN-01',NULL,'AI-SEED-20261207',NULL,NULL,NULL,NULL,NULL,NULL),(990000000000853,990000000000842,990000000000203,50.0000,45.0000,'AI-BATCH-03',NULL,NULL,'AI-CTN-01',NULL,'AI-SEED-20261207',NULL,NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_inbound_order_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_inbound_order_detail_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inbound_order_detail_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_id` bigint NOT NULL COMMENT '入库单Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `expect_qty` decimal(18,4) NOT NULL COMMENT '应收数量',
  `recv_qty` decimal(18,4) NOT NULL COMMENT '实收数量',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `production_date` datetime DEFAULT NULL COMMENT '生产日期',
  `expire_date` datetime DEFAULT NULL COMMENT '有效期至',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `source_location_id` bigint DEFAULT NULL COMMENT '收货暂存库位Id',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inbound_order_detail_bak_20261207`
--

/*!40000 ALTER TABLE `wms_inbound_order_detail_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inbound_order_detail_bak_20261207` VALUES (876255181275205,876255181213765,870300412358725,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:11:30','2026-12-01 11:12:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876255181283397,876255181213765,870291861184581,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:11:30','2026-12-01 11:12:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876255181283398,876255181213765,870291518697541,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:11:30','2026-12-01 11:12:04',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876256749133893,876256749105221,870300412358725,10.0000,0.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:17:52',NULL,1300000000101,'超级管理员',NULL,NULL),(876256750338117,876256750321733,870300412358725,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-01 11:17:53','2026-12-01 11:18:18',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876587944792133,876587944714309,870300412358725,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:45:31','2026-12-02 09:45:35',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876587944800325,876587944714309,870291861184581,30.0000,30.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:45:31','2026-12-02 09:45:35',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876588764164165,876588764131397,870291518697541,10.0000,10.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:48:51','2026-12-02 09:49:06',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876588764164166,876588764131397,870291861184581,30.0000,30.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:48:51','2026-12-02 09:49:06',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876588764164167,876588764131397,870237067264069,20.0000,20.0000,'',NULL,NULL,'',NULL,'','2026-12-02 09:48:51','2026-12-02 09:49:06',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_inbound_order_detail_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_inbound_reserve`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inbound_reserve` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '预约单号',
  `type` int NOT NULL COMMENT '入库类型：1采购入库 2退货入库 3调拨入库 4归还入库 5生产入库 6其他入库',
  `merchant_id` bigint DEFAULT NULL COMMENT '来源方Id',
  `merchant_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源方名称T',
  `source_order_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '关联单据号T',
  `expect_time` datetime DEFAULT NULL COMMENT '预计到货时间',
  `warehouse_id` bigint NOT NULL COMMENT '收货仓库Id',
  `priority` int NOT NULL COMMENT '优先级：1高 2中 3低',
  `need_qc` tinyint(1) NOT NULL COMMENT '是否需要质检',
  `status` int NOT NULL COMMENT '状态：1待审核 2已通过 3已驳回 4已转入库单 5已取消',
  `cancel_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '驳回或取消原因T',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_inbound_reserve_N` (`order_no`) USING BTREE,
  KEY `index_wms_inbound_reserve_D` (`is_delete`) USING BTREE,
  KEY `index_wms_inbound_reserve_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_inbound_reserve_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS入库预约单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inbound_reserve`
--

/*!40000 ALTER TABLE `wms_inbound_reserve` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inbound_reserve` VALUES (876252374814789,'RKYY-20261201-0001',1,870292363206725,'阿里巴巴','',NULL,870236199186501,2,0,4,'已通过审核','',0,NULL,'2026-12-01 11:00:04',NULL,1300000000101,'超级管理员',NULL,NULL),(879210661158981,'RKYY-20261209-0001',1,NULL,'','',NULL,870236199186501,2,1,1,'','',1,NULL,'2026-12-09 19:37:22','2026-12-09 19:37:23',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211281096773,'RKYY-20261209-0002',1,NULL,'','',NULL,870236199186501,2,1,1,'','',1,NULL,'2026-12-09 19:39:54','2026-12-09 19:39:54',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211711553605,'RKYY-20261209-0003',1,NULL,'','',NULL,870236199186501,2,1,1,'','',1,NULL,'2026-12-09 19:41:39','2026-12-09 19:41:39',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211829329989,'RKYY-20261209-0004',1,NULL,'','',NULL,870236199186501,2,1,1,'','',1,NULL,'2026-12-09 19:42:08','2026-12-09 19:42:08',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211970846789,'RKYY-20261209-0005',1,NULL,'','',NULL,870236199186501,2,1,1,'','',1,NULL,'2026-12-09 19:42:42','2026-12-09 19:42:42',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879505078517829,'RKYY-20261210-0001',1,879484168941637,'','','2026-12-15 00:00:00',879415951192133,2,1,1,'','AI原生表单修改测试',0,NULL,'2026-12-10 15:35:22','2026-12-10 15:37:52',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_inbound_reserve` ENABLE KEYS */;

--
-- Table structure for table `wms_inbound_reserve_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inbound_reserve_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `reserve_id` bigint NOT NULL COMMENT '预约单Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `expect_qty` decimal(18,4) NOT NULL COMMENT '预期数量',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_inbound_reserve_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS入库预约单明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inbound_reserve_detail`
--

/*!40000 ALTER TABLE `wms_inbound_reserve_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inbound_reserve_detail` VALUES (876252374872133,876252374814789,870300412358725,10.0000,'','2026-12-01 11:00:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876252374896709,876252374814789,870291861184581,10.0000,'','2026-12-01 11:00:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876252374904901,876252374814789,870291518697541,10.0000,'','2026-12-01 11:00:04',NULL,1300000000101,'超级管理员',NULL,NULL),(879210661892165,879210661158981,870291861184581,1.0000,'','2026-12-09 19:37:23',NULL,1300000000101,'超级管理员',NULL,NULL),(879211281567813,879211281096773,870291861184581,1.0000,'','2026-12-09 19:39:54',NULL,1300000000101,'超级管理员',NULL,NULL),(879211711889477,879211711553605,870291861184581,1.0000,'','2026-12-09 19:41:39',NULL,1300000000101,'超级管理员',NULL,NULL),(879211829678149,879211829329989,870291861184581,1.0000,'','2026-12-09 19:42:08',NULL,1300000000101,'超级管理员',NULL,NULL),(879211971153989,879211970846789,870291861184581,1.0000,'','2026-12-09 19:42:42',NULL,1300000000101,'超级管理员',NULL,NULL),(879505078562885,879505078517829,990000000000201,100.0000,'','2026-12-10 15:35:22',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_inbound_reserve_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_inbound_wave`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inbound_wave` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `wave_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '波次号',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '波次名称',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `strategy_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '波次策略码',
  `strategy_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '波次策略名称',
  `auto_flag` tinyint(1) NOT NULL COMMENT '是否自动成波',
  `status` int NOT NULL COMMENT '状态：0作废 1待成波 2待下发 3下发中 9完成',
  `order_count` int NOT NULL COMMENT '入库单数',
  `total_qty` decimal(18,4) NOT NULL COMMENT '实收数量合计',
  `detail_count` int NOT NULL COMMENT '明细行数合计',
  `max_order_count` int DEFAULT NULL COMMENT '最大订单数',
  `max_qty` decimal(18,4) DEFAULT NULL COMMENT '最大数量',
  `auto_issue_time` datetime DEFAULT NULL COMMENT '自动下发时间',
  `finish_time` datetime DEFAULT NULL COMMENT '完成时间',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_inbound_wave_N` (`wave_no`) USING BTREE,
  KEY `index_wms_inbound_wave_CT` (`create_time`) USING BTREE,
  KEY `index_wms_inbound_wave_D` (`is_delete`) USING BTREE,
  KEY `index_wms_inbound_wave_DT` (`delete_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS入库波次';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inbound_wave`
--

/*!40000 ALTER TABLE `wms_inbound_wave` DISABLE KEYS */;
/*!40000 ALTER TABLE `wms_inbound_wave` ENABLE KEYS */;

--
-- Table structure for table `wms_inventory`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inventory` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号',
  `qty` decimal(18,4) NOT NULL COMMENT '库存总数',
  `frozen_qty` decimal(18,4) NOT NULL COMMENT '冻结数量',
  `locked_qty` decimal(18,4) NOT NULL COMMENT '锁定数量',
  `last_in_time` datetime DEFAULT NULL COMMENT '最近入库时间',
  `last_out_time` datetime DEFAULT NULL COMMENT '最近出库时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_inventory_U` (`warehouse_id`,`sku_id`,`batch_no`) USING BTREE,
  KEY `idx_inv_sku` (`sku_id`) USING BTREE,
  KEY `index_wms_inventory_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS库存表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inventory`
--

/*!40000 ALTER TABLE `wms_inventory` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inventory` VALUES (876248093556805,870236199186501,870291861184581,'',20.0000,0.0000,5.0000,'2026-12-02 09:49:06','2026-12-01 11:24:16','2026-12-01 10:42:39','2026-12-02 10:52:13',1300000000101,'超级管理员',NULL,NULL),(876248093716549,870236199186501,870291518697541,'',20.0000,0.0000,19.0000,'2026-12-02 09:49:06','2026-12-01 11:04:22','2026-12-01 10:42:39','2026-12-02 10:52:13',1300000000101,'超级管理员',NULL,NULL),(876248136540229,870236199186501,870300412358725,'',110.0000,0.0000,100.0000,'2026-12-02 09:45:35','2026-12-01 11:04:24','2026-12-01 10:42:50','2026-12-02 10:52:13',1300000000101,'超级管理员',NULL,NULL),(876248193261637,870236199186501,870237067264069,'',90.0000,5.0000,20.0000,'2026-12-02 09:49:06','2026-12-01 10:45:53','2026-12-01 10:43:04','2026-12-02 15:34:30',1300000000101,'超级管理员',NULL,NULL),(879750057357381,870236199186501,990000000000201,'',200.0000,0.0000,0.0000,'2026-12-11 08:12:11',NULL,'2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057373765,870236199186501,990000000000202,'',200.0000,0.0000,0.0000,'2026-12-11 08:12:11',NULL,'2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057377861,870236199186501,990000000000203,'',200.0000,0.0000,0.0000,'2026-12-11 08:12:11',NULL,'2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879755516960837,879415951192133,990000000000201,'B-20261210-0001',0.0000,0.0000,0.0000,'2026-12-11 08:34:24',NULL,'2026-12-11 08:34:24','2026-12-23 09:06:54',1300000000101,'超级管理员',NULL,NULL),(990000000000301,870236199186501,990000000000201,'AI-BATCH-01',0.0000,10.0000,5.0000,'2026-12-07 19:56:58','2026-12-07 19:56:58','2026-12-07 19:56:58','2026-12-11 08:12:11',NULL,NULL,NULL,NULL),(990000000000302,870236199186501,990000000000202,'AI-BATCH-02',0.0000,11.0000,6.0000,'2026-12-07 19:56:58','2026-12-07 19:56:58','2026-12-07 19:56:58','2026-12-11 08:12:11',NULL,NULL,NULL,NULL),(990000000000303,870236199186501,990000000000203,'AI-BATCH-03',0.0000,12.0000,7.0000,'2026-12-07 19:56:58','2026-12-07 19:56:58','2026-12-07 19:56:58','2026-12-11 08:12:11',NULL,NULL,NULL,NULL),(990000000000891,871988214767685,990000000000201,'AI-BATCH-01',0.0000,0.0000,0.0000,NULL,NULL,'2026-12-07 19:56:58','2026-12-11 08:12:11',NULL,NULL,NULL,NULL),(990000000000892,870272194973765,990000000000201,'AI-BATCH-01',0.0000,0.0000,0.0000,NULL,NULL,'2026-12-07 19:56:58','2026-12-11 08:12:11',NULL,NULL,NULL,NULL),(990000000000893,871988214767685,990000000000202,'AI-BATCH-02',0.0000,0.0000,0.0000,NULL,NULL,'2026-12-07 19:56:58','2026-12-11 08:12:11',NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_inventory` ENABLE KEYS */;

--
-- Table structure for table `wms_inventory_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inventory_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号',
  `qty` decimal(18,4) NOT NULL COMMENT '库存总数',
  `frozen_qty` decimal(18,4) NOT NULL COMMENT '冻结数量',
  `locked_qty` decimal(18,4) NOT NULL COMMENT '锁定数量',
  `last_in_time` datetime DEFAULT NULL COMMENT '最近入库时间',
  `last_out_time` datetime DEFAULT NULL COMMENT '最近出库时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inventory_bak_20261207`
--

/*!40000 ALTER TABLE `wms_inventory_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inventory_bak_20261207` VALUES (876248093556805,870236199186501,870291861184581,'',20.0000,0.0000,5.0000,'2026-12-02 09:49:06','2026-12-01 11:24:16','2026-12-01 10:42:39','2026-12-02 10:52:13',1300000000101,'超级管理员',NULL,NULL),(876248093716549,870236199186501,870291518697541,'',20.0000,0.0000,19.0000,'2026-12-02 09:49:06','2026-12-01 11:04:22','2026-12-01 10:42:39','2026-12-02 10:52:13',1300000000101,'超级管理员',NULL,NULL),(876248136540229,870236199186501,870300412358725,'',110.0000,0.0000,100.0000,'2026-12-02 09:45:35','2026-12-01 11:04:24','2026-12-01 10:42:50','2026-12-02 10:52:13',1300000000101,'超级管理员',NULL,NULL),(876248193261637,870236199186501,870237067264069,'',90.0000,5.0000,20.0000,'2026-12-02 09:49:06','2026-12-01 10:45:53','2026-12-01 10:43:04','2026-12-02 15:34:30',1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_inventory_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_inventory_history`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inventory_history` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `location_id` bigint NOT NULL COMMENT '库位Id',
  `location_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位编码',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `oper_type` int NOT NULL COMMENT '操作类型：1采购入库 2退货入库 3生产入库 4其他入库 5销售出库 6领料出库 7调拨出库 8其他出库 9移库 10盘盈 11盘亏 12损益调整 13冻结 14解冻',
  `direction` int NOT NULL COMMENT '方向：1入库 2出库',
  `change_qty` decimal(18,4) NOT NULL COMMENT '变化数量',
  `change_frozen_qty` decimal(18,4) NOT NULL COMMENT '冻结变化',
  `before_qty` decimal(18,4) NOT NULL COMMENT '变动前总数',
  `after_qty` decimal(18,4) NOT NULL COMMENT '变动后总数',
  `after_frozen_qty` decimal(18,4) NOT NULL COMMENT '变动后冻结数',
  `biz_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源单据类型',
  `biz_id` bigint DEFAULT NULL COMMENT '来源单据Id',
  `biz_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源单号',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_inventory_history_BT` (`biz_no`) USING BTREE,
  KEY `index_wms_inventory_history_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS库存流水';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inventory_history`
--

/*!40000 ALTER TABLE `wms_inventory_history` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inventory_history` VALUES (876248093626437,870236199186501,870237539823690,'1-2-4-1',870291861184581,'','1-2-4-1',10,1,10.0000,0.0000,0.0000,10.0000,0.0000,'盘点单',876248092799045,'PD-20261201-0001','盘点差异入账（账面 0.0000 / 实盘 10.0000）','2026-12-01 10:42:39',NULL,1300000000101,'超级管理员',NULL,NULL),(876248093749317,870236199186501,870237539823690,'1-2-4-1',870291518697541,'','1-2-4-1',10,1,10.0000,0.0000,0.0000,10.0000,0.0000,'盘点单',876248092799045,'PD-20261201-0001','盘点差异入账（账面 0.0000 / 实盘 10.0000）','2026-12-01 10:42:39',NULL,1300000000101,'超级管理员',NULL,NULL),(876248136552517,870236199186501,870237539823685,'1-2-1-2',870300412358725,'','1-2-1-2',10,1,10.0000,0.0000,0.0000,10.0000,0.0000,'盘点单',876248136396869,'PD-20261201-0002','盘点差异入账（账面 0.0000 / 实盘 10.0000）','2026-12-01 10:42:50',NULL,1300000000101,'超级管理员',NULL,NULL),(876248136597573,870236199186501,870237539823685,'1-2-1-2',870291861184581,'','1-2-1-2',10,1,10.0000,0.0000,10.0000,20.0000,0.0000,'盘点单',876248136396869,'PD-20261201-0002','盘点差异入账（账面 0.0000 / 实盘 10.0000）','2026-12-01 10:42:50',NULL,1300000000101,'超级管理员',NULL,NULL),(876248193282117,870236199186501,870237539840074,'2-1-4-2',870237067264069,'','2-1-4-2',10,1,100.0000,0.0000,0.0000,100.0000,0.0000,'盘点单',876248192933957,'PD-20261201-0003','盘点差异入账（账面 0.0000 / 实盘 100.0000）','2026-12-01 10:43:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876248193331269,870236199186501,870237539840074,'2-1-4-2',870300412358725,'','2-1-4-2',10,1,100.0000,0.0000,10.0000,110.0000,0.0000,'盘点单',876248192933957,'PD-20261201-0003','盘点差异入账（账面 0.0000 / 实盘 100.0000）','2026-12-01 10:43:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876248497188933,870236199186501,0,'',870237067264069,'','',5,2,-10.0000,0.0000,100.0000,90.0000,0.0000,'出库订单审核',876248387973189,'CK-20261201-0001','审核扣减（出库预留，订单 CK-20261201-0001）','2026-12-01 10:44:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876248887021637,870236199186501,0,'',870237067264069,'','',5,2,-90.0000,0.0000,90.0000,0.0000,0.0000,'出库订单审核',876248855318597,'CK-20261201-0002','审核扣减（出库预留，订单 CK-20261201-0002）','2026-12-01 10:45:53',NULL,1300000000101,'超级管理员',NULL,NULL),(876252246528069,870236199186501,0,'',870291518697541,'','',5,2,-1.0000,0.0000,10.0000,9.0000,0.0000,'出库订单审核',876252234031173,'CK-20261201-0003','审核扣减（出库预留，订单 CK-20261201-0003）','2026-12-01 10:59:33',NULL,1300000000101,'超级管理员',NULL,NULL),(876252683898949,870236199186501,0,'',870300412358725,'','',5,2,-1.0000,0.0000,110.0000,109.0000,0.0000,'出库订单审核',876252666302533,'CK-20261201-0004','审核扣减（出库预留，订单 CK-20261201-0004）','2026-12-01 11:01:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876253185306693,870236199186501,0,'',870291518697541,'','',10,1,1.0000,0.0000,9.0000,10.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110322','按装载明细（Quantity - LockedQuantity）刷新统计：9.0000 → 10.0000','2026-12-01 11:03:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253185327173,870236199186501,0,'',870300412358725,'','',10,1,1.0000,0.0000,109.0000,110.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110322','按装载明细（Quantity - LockedQuantity）刷新统计：109.0000 → 110.0000','2026-12-01 11:03:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253185351749,870236199186501,0,'',870237067264069,'','',10,1,90.0000,0.0000,0.0000,90.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110322','按装载明细（Quantity - LockedQuantity）刷新统计：0.0000 → 90.0000','2026-12-01 11:03:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253428023365,870236199186501,0,'',870291518697541,'','',5,2,-8.0000,0.0000,10.0000,2.0000,0.0000,'出库订单审核',876253147562053,'CK-20261201-0006','审核扣减（出库预留，订单 CK-20261201-0006）','2026-12-01 11:04:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253428039749,870236199186501,0,'',870291861184581,'','',5,2,-15.0000,0.0000,20.0000,5.0000,0.0000,'出库订单审核',876253147562053,'CK-20261201-0006','审核扣减（出库预留，订单 CK-20261201-0006）','2026-12-01 11:04:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253438009413,870236199186501,0,'',870300412358725,'','',5,2,-110.0000,0.0000,110.0000,0.0000,0.0000,'出库订单审核',876253282533445,'CK-20261201-0007','审核扣减（出库预留，订单 CK-20261201-0007）','2026-12-01 11:04:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876253607215173,870236199186501,0,'',870291861184581,'','',10,1,15.0000,0.0000,5.0000,20.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110505','按装载明细（Quantity - LockedQuantity）刷新统计：5.0000 → 20.0000','2026-12-01 11:05:05',NULL,1300000000101,'超级管理员',NULL,NULL),(876253607239749,870236199186501,0,'',870291518697541,'','',10,1,8.0000,0.0000,2.0000,10.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110505','按装载明细（Quantity - LockedQuantity）刷新统计：2.0000 → 10.0000','2026-12-01 11:05:05',NULL,1300000000101,'超级管理员',NULL,NULL),(876253607256133,870236199186501,0,'',870300412358725,'','',10,1,110.0000,0.0000,0.0000,110.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110505','按装载明细（Quantity - LockedQuantity）刷新统计：0.0000 → 110.0000','2026-12-01 11:05:05',NULL,1300000000101,'超级管理员',NULL,NULL),(876255321153605,870236199186501,0,'',870300412358725,'','',1,1,10.0000,0.0000,110.0000,120.0000,0.0000,'入库',876255181213765,'RK-20261201-0001','收货入库（库位待上架策略分配）','2026-12-01 11:12:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876255321169989,870236199186501,0,'',870291861184581,'','',1,1,10.0000,0.0000,20.0000,30.0000,0.0000,'入库',876255181213765,'RK-20261201-0001','收货入库（库位待上架策略分配）','2026-12-01 11:12:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876255321182277,870236199186501,0,'',870291518697541,'','',1,1,10.0000,0.0000,10.0000,20.0000,0.0000,'入库',876255181213765,'RK-20261201-0001','收货入库（库位待上架策略分配）','2026-12-01 11:12:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876256855101509,870236199186501,0,'',870300412358725,'','',1,1,10.0000,0.0000,120.0000,130.0000,0.0000,'入库',876256750321733,'RK-20261201-0003','收货入库（库位待上架策略分配）','2026-12-01 11:18:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876258321600581,870236199186501,0,'',870291861184581,'','',5,2,-20.0000,0.0000,30.0000,10.0000,0.0000,'出库订单审核',876254025146437,'CK-20261201-0009','审核扣减（出库预留，订单 CK-20261201-0009）','2026-12-01 11:24:16',NULL,1300000000101,'超级管理员',NULL,NULL),(876260448366661,870236199186501,0,'',870291518697541,'','',11,2,-18.0000,0.0000,20.0000,2.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201113255','按装载明细（Quantity - LockedQuantity）刷新统计：20.0000 → 2.0000','2026-12-01 11:32:56',NULL,1300000000101,'超级管理员',NULL,NULL),(876260448374853,870236199186501,0,'',870291861184581,'','',11,2,-5.0000,0.0000,10.0000,5.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201113255','按装载明细（Quantity - LockedQuantity）刷新统计：10.0000 → 5.0000','2026-12-01 11:32:56',NULL,1300000000101,'超级管理员',NULL,NULL),(876260448383045,870236199186501,0,'',870300412358725,'','',11,2,-130.0000,0.0000,130.0000,0.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201113255','按装载明细（Quantity - LockedQuantity）刷新统计：130.0000 → 0','2026-12-01 11:32:56',NULL,1300000000101,'超级管理员',NULL,NULL),(876266937954373,870236199186501,870237539819589,'1-1-2-1',870300412358725,'','2-1-4-2',4,1,0.0000,0.0000,10.0000,10.0000,0.0000,'上架入库',876255181213765,'RK-20261201-0001','上架任务 RW-20261201-0002 完成落位（总库存已在收货时入账）','2026-12-01 11:59:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876266937983045,870236199186501,870237539819589,'1-1-2-1',870291861184581,'','2-1-4-2',4,1,0.0000,0.0000,15.0000,15.0000,0.0000,'上架入库',876255181213765,'RK-20261201-0001','上架任务 RW-20261201-0002 完成落位（总库存已在收货时入账）','2026-12-01 11:59:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876266938007621,870236199186501,870237539819589,'1-1-2-1',870291518697541,'','2-1-4-2',4,1,0.0000,0.0000,12.0000,12.0000,0.0000,'上架入库',876255181213765,'RK-20261201-0001','上架任务 RW-20261201-0002 完成落位（总库存已在收货时入账）','2026-12-01 11:59:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876586932363333,870236199186501,0,'',870237067264069,'','',15,1,0.0000,0.0000,90.0000,90.0000,0.0000,'出库订单审核',876586905960517,'CK-20261202-0001','审核锁定（出库锁定，订单 CK-20261202-0001）','2026-12-02 09:41:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876587466412101,870236199186501,0,'',870291518697541,'','',15,1,0.0000,0.0000,12.0000,12.0000,0.0000,'出库订单审核',876587367104581,'CK-20261202-0002','审核锁定（出库锁定，订单 CK-20261202-0002）','2026-12-02 09:43:34',NULL,1300000000101,'超级管理员',NULL,NULL),(876587961983045,870236199186501,0,'',870300412358725,'','',1,1,10.0000,0.0000,10.0000,20.0000,0.0000,'入库',876587944714309,'RK-20261202-0001','收货入库（库位待上架策略分配）','2026-12-02 09:45:35',NULL,1300000000101,'超级管理员',NULL,NULL),(876587962007621,870236199186501,0,'',870291861184581,'','',1,1,30.0000,0.0000,15.0000,45.0000,0.0000,'入库',876587944714309,'RK-20261202-0001','收货入库（库位待上架策略分配）','2026-12-02 09:45:35',NULL,1300000000101,'超级管理员',NULL,NULL),(876588828438597,870236199186501,0,'',870291518697541,'','',1,1,10.0000,0.0000,12.0000,22.0000,0.0000,'入库',876588764131397,'RK-20261202-0002','收货入库（库位待上架策略分配）','2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(876588828467269,870236199186501,0,'',870291861184581,'','',1,1,30.0000,0.0000,45.0000,75.0000,0.0000,'入库',876588764131397,'RK-20261202-0002','收货入库（库位待上架策略分配）','2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(876588828479557,870236199186501,0,'',870237067264069,'','',1,1,20.0000,0.0000,90.0000,110.0000,0.0000,'入库',876588764131397,'RK-20261202-0002','收货入库（库位待上架策略分配）','2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(876599363854405,870236199186501,0,'',870291518697541,'','',15,1,0.0000,0.0000,22.0000,22.0000,0.0000,'出库订单审核',876253408047173,'CK-20261201-0008','审核锁定（出库锁定，订单 CK-20261201-0008）','2026-12-02 10:31:59',NULL,1300000000101,'超级管理员',NULL,NULL),(876604337311813,870236199186501,0,'',870291861184581,'','',11,2,-55.0000,0.0000,75.0000,20.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261202105212','按装载明细（Quantity）刷新统计：75.0000 → 20.0000','2026-12-02 10:52:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876604337336389,870236199186501,0,'',870291518697541,'','',11,2,-2.0000,0.0000,22.0000,20.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261202105212','按装载明细（Quantity）刷新统计：22.0000 → 20.0000','2026-12-02 10:52:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876604337348677,870236199186501,0,'',870300412358725,'','',10,1,90.0000,0.0000,20.0000,110.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261202105212','按装载明细（Quantity）刷新统计：20.0000 → 110.0000','2026-12-02 10:52:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876604337360965,870236199186501,0,'',870237067264069,'','',11,2,-20.0000,0.0000,110.0000,90.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261202105212','按装载明细（Quantity）刷新统计：110.0000 → 90.0000','2026-12-02 10:52:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876673712336965,870236199186501,0,'',870237067264069,'','',13,2,0.0000,5.0000,90.0000,90.0000,5.0000,'库存操作',876673712242757,'KZ-20261202-0001','','2026-12-02 15:34:30',NULL,1300000000101,'超级管理员',NULL,NULL),(878501641896005,870236199186501,0,'',990000000000201,'AI-BATCH-01','',11,2,-500.0000,0.0000,500.0000,0.0000,10.0000,'库存刷新统计',NULL,'INV-REFRESH-20261207193221','按装载明细（Quantity）刷新统计：500.0000 → 0','2026-12-07 19:32:22',NULL,1300000000101,'超级管理员',NULL,NULL),(878501641957445,870236199186501,0,'',990000000000202,'AI-BATCH-02','',11,2,-400.0000,0.0000,400.0000,0.0000,11.0000,'库存刷新统计',NULL,'INV-REFRESH-20261207193221','按装载明细（Quantity）刷新统计：400.0000 → 0','2026-12-07 19:32:22',NULL,1300000000101,'超级管理员',NULL,NULL),(878501641986117,870236199186501,0,'',990000000000203,'AI-BATCH-03','',11,2,-300.0000,0.0000,300.0000,0.0000,12.0000,'库存刷新统计',NULL,'INV-REFRESH-20261207193221','按装载明细（Quantity）刷新统计：300.0000 → 0','2026-12-07 19:32:22',NULL,1300000000101,'超级管理员',NULL,NULL),(878501642010693,871988214767685,0,'',990000000000201,'AI-BATCH-01','',11,2,-300.0000,0.0000,300.0000,0.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261207193221','按装载明细（Quantity）刷新统计：300.0000 → 0','2026-12-07 19:32:22',NULL,1300000000101,'超级管理员',NULL,NULL),(878501642027077,870272194973765,0,'',990000000000201,'AI-BATCH-01','',11,2,-50.0000,0.0000,50.0000,0.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261207193221','按装载明细（Quantity）刷新统计：50.0000 → 0','2026-12-07 19:32:22',NULL,1300000000101,'超级管理员',NULL,NULL),(878501642047557,871988214767685,0,'',990000000000202,'AI-BATCH-02','',11,2,-20.0000,0.0000,20.0000,0.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261207193221','按装载明细（Quantity）刷新统计：20.0000 → 0','2026-12-07 19:32:22',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057013317,870236199186501,0,'',990000000000201,'AI-BATCH-01','',11,2,-500.0000,0.0000,500.0000,0.0000,10.0000,'库存刷新统计',NULL,'INV-REFRESH-20261211081210','按装载明细（Quantity）刷新统计：500.0000 → 0','2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057115717,870236199186501,0,'',990000000000202,'AI-BATCH-02','',11,2,-400.0000,0.0000,400.0000,0.0000,11.0000,'库存刷新统计',NULL,'INV-REFRESH-20261211081210','按装载明细（Quantity）刷新统计：400.0000 → 0','2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057160773,870236199186501,0,'',990000000000203,'AI-BATCH-03','',11,2,-300.0000,0.0000,300.0000,0.0000,12.0000,'库存刷新统计',NULL,'INV-REFRESH-20261211081210','按装载明细（Quantity）刷新统计：300.0000 → 0','2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057209925,871988214767685,0,'',990000000000201,'AI-BATCH-01','',11,2,-300.0000,0.0000,300.0000,0.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261211081210','按装载明细（Quantity）刷新统计：300.0000 → 0','2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057234501,870272194973765,0,'',990000000000201,'AI-BATCH-01','',11,2,-50.0000,0.0000,50.0000,0.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261211081210','按装载明细（Quantity）刷新统计：50.0000 → 0','2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057267269,871988214767685,0,'',990000000000202,'AI-BATCH-02','',11,2,-20.0000,0.0000,20.0000,0.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261211081210','按装载明细（Quantity）刷新统计：20.0000 → 0','2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057398341,870236199186501,0,'',990000000000201,'','',10,1,200.0000,0.0000,0.0000,200.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261211081210','按装载明细（Quantity）刷新统计：0 → 200.0000','2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057414725,870236199186501,0,'',990000000000202,'','',10,1,200.0000,0.0000,0.0000,200.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261211081210','按装载明细（Quantity）刷新统计：0 → 200.0000','2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879750057431109,870236199186501,0,'',990000000000203,'','',10,1,200.0000,0.0000,0.0000,200.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261211081210','按装载明细（Quantity）刷新统计：0 → 200.0000','2026-12-11 08:12:11',NULL,1300000000101,'超级管理员',NULL,NULL),(879755517055045,879415951192133,0,'',990000000000201,'B-20261210-0001','',1,1,50.0000,0.0000,0.0000,50.0000,0.0000,'入库',879509714595909,'RK-20261210-0001','收货入库（库位待上架策略分配）','2026-12-11 08:34:24',NULL,1300000000101,'超级管理员',NULL,NULL),(884010239340613,879415951192133,0,'',990000000000201,'B-20261210-0001','',11,2,-50.0000,0.0000,50.0000,0.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261223090654','按装载明细（Quantity）刷新统计：50.0000 → 0','2026-12-23 09:06:54',NULL,1300000000101,'超级管理员',NULL,NULL),(990000000000501,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,5.0000,0.0000,500.0000,495.0000,0.0000,'SALES_OUT',NULL,'AI-W1-1','AI-SEED-20261207','2026-10-12 00:00:00','2026-10-12 00:00:00',NULL,NULL,NULL,NULL),(990000000000502,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,6.0000,0.0000,500.0000,494.0000,0.0000,'SALES_OUT',NULL,'AI-W1-2','AI-SEED-20261207','2026-10-13 00:00:00','2026-10-13 00:00:00',NULL,NULL,NULL,NULL),(990000000000503,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,7.0000,0.0000,500.0000,493.0000,0.0000,'SALES_OUT',NULL,'AI-W1-3','AI-SEED-20261207','2026-10-14 00:00:00','2026-10-14 00:00:00',NULL,NULL,NULL,NULL),(990000000000504,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,6.0000,0.0000,400.0000,394.0000,0.0000,'SALES_OUT',NULL,'AI-W1-1','AI-SEED-20261207','2026-10-12 00:00:00','2026-10-12 00:00:00',NULL,NULL,NULL,NULL),(990000000000505,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,7.0000,0.0000,400.0000,393.0000,0.0000,'SALES_OUT',NULL,'AI-W1-2','AI-SEED-20261207','2026-10-13 00:00:00','2026-10-13 00:00:00',NULL,NULL,NULL,NULL),(990000000000506,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,8.0000,0.0000,400.0000,392.0000,0.0000,'SALES_OUT',NULL,'AI-W1-3','AI-SEED-20261207','2026-10-14 00:00:00','2026-10-14 00:00:00',NULL,NULL,NULL,NULL),(990000000000507,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,7.0000,0.0000,300.0000,293.0000,0.0000,'SALES_OUT',NULL,'AI-W1-1','AI-SEED-20261207','2026-10-12 00:00:00','2026-10-12 00:00:00',NULL,NULL,NULL,NULL),(990000000000508,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,8.0000,0.0000,300.0000,292.0000,0.0000,'SALES_OUT',NULL,'AI-W1-2','AI-SEED-20261207','2026-10-13 00:00:00','2026-10-13 00:00:00',NULL,NULL,NULL,NULL),(990000000000509,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,9.0000,0.0000,300.0000,291.0000,0.0000,'SALES_OUT',NULL,'AI-W1-3','AI-SEED-20261207','2026-10-14 00:00:00','2026-10-14 00:00:00',NULL,NULL,NULL,NULL),(990000000000510,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,6.0000,0.0000,500.0000,494.0000,0.0000,'SALES_OUT',NULL,'AI-W2-1','AI-SEED-20261207','2026-10-19 00:00:00','2026-10-19 00:00:00',NULL,NULL,NULL,NULL),(990000000000511,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,7.0000,0.0000,500.0000,493.0000,0.0000,'SALES_OUT',NULL,'AI-W2-2','AI-SEED-20261207','2026-10-20 00:00:00','2026-10-20 00:00:00',NULL,NULL,NULL,NULL),(990000000000512,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,8.0000,0.0000,500.0000,492.0000,0.0000,'SALES_OUT',NULL,'AI-W2-3','AI-SEED-20261207','2026-10-21 00:00:00','2026-10-21 00:00:00',NULL,NULL,NULL,NULL),(990000000000513,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,7.0000,0.0000,400.0000,393.0000,0.0000,'SALES_OUT',NULL,'AI-W2-1','AI-SEED-20261207','2026-10-19 00:00:00','2026-10-19 00:00:00',NULL,NULL,NULL,NULL),(990000000000514,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,8.0000,0.0000,400.0000,392.0000,0.0000,'SALES_OUT',NULL,'AI-W2-2','AI-SEED-20261207','2026-10-20 00:00:00','2026-10-20 00:00:00',NULL,NULL,NULL,NULL),(990000000000515,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,9.0000,0.0000,400.0000,391.0000,0.0000,'SALES_OUT',NULL,'AI-W2-3','AI-SEED-20261207','2026-10-21 00:00:00','2026-10-21 00:00:00',NULL,NULL,NULL,NULL),(990000000000516,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,8.0000,0.0000,300.0000,292.0000,0.0000,'SALES_OUT',NULL,'AI-W2-1','AI-SEED-20261207','2026-10-19 00:00:00','2026-10-19 00:00:00',NULL,NULL,NULL,NULL),(990000000000517,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,9.0000,0.0000,300.0000,291.0000,0.0000,'SALES_OUT',NULL,'AI-W2-2','AI-SEED-20261207','2026-10-20 00:00:00','2026-10-20 00:00:00',NULL,NULL,NULL,NULL),(990000000000518,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,10.0000,0.0000,300.0000,290.0000,0.0000,'SALES_OUT',NULL,'AI-W2-3','AI-SEED-20261207','2026-10-21 00:00:00','2026-10-21 00:00:00',NULL,NULL,NULL,NULL),(990000000000519,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,7.0000,0.0000,500.0000,493.0000,0.0000,'SALES_OUT',NULL,'AI-W3-1','AI-SEED-20261207','2026-10-26 00:00:00','2026-10-26 00:00:00',NULL,NULL,NULL,NULL),(990000000000520,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,8.0000,0.0000,500.0000,492.0000,0.0000,'SALES_OUT',NULL,'AI-W3-2','AI-SEED-20261207','2026-10-27 00:00:00','2026-10-27 00:00:00',NULL,NULL,NULL,NULL),(990000000000521,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,9.0000,0.0000,500.0000,491.0000,0.0000,'SALES_OUT',NULL,'AI-W3-3','AI-SEED-20261207','2026-10-28 00:00:00','2026-10-28 00:00:00',NULL,NULL,NULL,NULL),(990000000000522,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,8.0000,0.0000,400.0000,392.0000,0.0000,'SALES_OUT',NULL,'AI-W3-1','AI-SEED-20261207','2026-10-26 00:00:00','2026-10-26 00:00:00',NULL,NULL,NULL,NULL),(990000000000523,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,9.0000,0.0000,400.0000,391.0000,0.0000,'SALES_OUT',NULL,'AI-W3-2','AI-SEED-20261207','2026-10-27 00:00:00','2026-10-27 00:00:00',NULL,NULL,NULL,NULL),(990000000000524,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,10.0000,0.0000,400.0000,390.0000,0.0000,'SALES_OUT',NULL,'AI-W3-3','AI-SEED-20261207','2026-10-28 00:00:00','2026-10-28 00:00:00',NULL,NULL,NULL,NULL),(990000000000525,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,9.0000,0.0000,300.0000,291.0000,0.0000,'SALES_OUT',NULL,'AI-W3-1','AI-SEED-20261207','2026-10-26 00:00:00','2026-10-26 00:00:00',NULL,NULL,NULL,NULL),(990000000000526,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,10.0000,0.0000,300.0000,290.0000,0.0000,'SALES_OUT',NULL,'AI-W3-2','AI-SEED-20261207','2026-10-27 00:00:00','2026-10-27 00:00:00',NULL,NULL,NULL,NULL),(990000000000527,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,11.0000,0.0000,300.0000,289.0000,0.0000,'SALES_OUT',NULL,'AI-W3-3','AI-SEED-20261207','2026-10-28 00:00:00','2026-10-28 00:00:00',NULL,NULL,NULL,NULL),(990000000000528,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,8.0000,0.0000,500.0000,492.0000,0.0000,'SALES_OUT',NULL,'AI-W4-1','AI-SEED-20261207','2026-11-02 00:00:00','2026-11-02 00:00:00',NULL,NULL,NULL,NULL),(990000000000529,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,9.0000,0.0000,500.0000,491.0000,0.0000,'SALES_OUT',NULL,'AI-W4-2','AI-SEED-20261207','2026-11-03 00:00:00','2026-11-03 00:00:00',NULL,NULL,NULL,NULL),(990000000000530,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,10.0000,0.0000,500.0000,490.0000,0.0000,'SALES_OUT',NULL,'AI-W4-3','AI-SEED-20261207','2026-11-04 00:00:00','2026-11-04 00:00:00',NULL,NULL,NULL,NULL),(990000000000531,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,9.0000,0.0000,400.0000,391.0000,0.0000,'SALES_OUT',NULL,'AI-W4-1','AI-SEED-20261207','2026-11-02 00:00:00','2026-11-02 00:00:00',NULL,NULL,NULL,NULL),(990000000000532,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,10.0000,0.0000,400.0000,390.0000,0.0000,'SALES_OUT',NULL,'AI-W4-2','AI-SEED-20261207','2026-11-03 00:00:00','2026-11-03 00:00:00',NULL,NULL,NULL,NULL),(990000000000533,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,11.0000,0.0000,400.0000,389.0000,0.0000,'SALES_OUT',NULL,'AI-W4-3','AI-SEED-20261207','2026-11-04 00:00:00','2026-11-04 00:00:00',NULL,NULL,NULL,NULL),(990000000000534,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,10.0000,0.0000,300.0000,290.0000,0.0000,'SALES_OUT',NULL,'AI-W4-1','AI-SEED-20261207','2026-11-02 00:00:00','2026-11-02 00:00:00',NULL,NULL,NULL,NULL),(990000000000535,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,11.0000,0.0000,300.0000,289.0000,0.0000,'SALES_OUT',NULL,'AI-W4-2','AI-SEED-20261207','2026-11-03 00:00:00','2026-11-03 00:00:00',NULL,NULL,NULL,NULL),(990000000000536,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,12.0000,0.0000,300.0000,288.0000,0.0000,'SALES_OUT',NULL,'AI-W4-3','AI-SEED-20261207','2026-11-04 00:00:00','2026-11-04 00:00:00',NULL,NULL,NULL,NULL),(990000000000537,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,9.0000,0.0000,500.0000,491.0000,0.0000,'SALES_OUT',NULL,'AI-W5-1','AI-SEED-20261207','2026-11-09 00:00:00','2026-11-09 00:00:00',NULL,NULL,NULL,NULL),(990000000000538,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,10.0000,0.0000,500.0000,490.0000,0.0000,'SALES_OUT',NULL,'AI-W5-2','AI-SEED-20261207','2026-11-10 00:00:00','2026-11-10 00:00:00',NULL,NULL,NULL,NULL),(990000000000539,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,11.0000,0.0000,500.0000,489.0000,0.0000,'SALES_OUT',NULL,'AI-W5-3','AI-SEED-20261207','2026-11-11 00:00:00','2026-11-11 00:00:00',NULL,NULL,NULL,NULL),(990000000000540,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,10.0000,0.0000,400.0000,390.0000,0.0000,'SALES_OUT',NULL,'AI-W5-1','AI-SEED-20261207','2026-11-09 00:00:00','2026-11-09 00:00:00',NULL,NULL,NULL,NULL),(990000000000541,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,11.0000,0.0000,400.0000,389.0000,0.0000,'SALES_OUT',NULL,'AI-W5-2','AI-SEED-20261207','2026-11-10 00:00:00','2026-11-10 00:00:00',NULL,NULL,NULL,NULL),(990000000000542,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,12.0000,0.0000,400.0000,388.0000,0.0000,'SALES_OUT',NULL,'AI-W5-3','AI-SEED-20261207','2026-11-11 00:00:00','2026-11-11 00:00:00',NULL,NULL,NULL,NULL),(990000000000543,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,11.0000,0.0000,300.0000,289.0000,0.0000,'SALES_OUT',NULL,'AI-W5-1','AI-SEED-20261207','2026-11-09 00:00:00','2026-11-09 00:00:00',NULL,NULL,NULL,NULL),(990000000000544,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,12.0000,0.0000,300.0000,288.0000,0.0000,'SALES_OUT',NULL,'AI-W5-2','AI-SEED-20261207','2026-11-10 00:00:00','2026-11-10 00:00:00',NULL,NULL,NULL,NULL),(990000000000545,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,13.0000,0.0000,300.0000,287.0000,0.0000,'SALES_OUT',NULL,'AI-W5-3','AI-SEED-20261207','2026-11-11 00:00:00','2026-11-11 00:00:00',NULL,NULL,NULL,NULL),(990000000000546,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,10.0000,0.0000,500.0000,490.0000,0.0000,'SALES_OUT',NULL,'AI-W6-1','AI-SEED-20261207','2026-11-16 00:00:00','2026-11-16 00:00:00',NULL,NULL,NULL,NULL),(990000000000547,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,11.0000,0.0000,500.0000,489.0000,0.0000,'SALES_OUT',NULL,'AI-W6-2','AI-SEED-20261207','2026-11-17 00:00:00','2026-11-17 00:00:00',NULL,NULL,NULL,NULL),(990000000000548,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,12.0000,0.0000,500.0000,488.0000,0.0000,'SALES_OUT',NULL,'AI-W6-3','AI-SEED-20261207','2026-11-18 00:00:00','2026-11-18 00:00:00',NULL,NULL,NULL,NULL),(990000000000549,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,11.0000,0.0000,400.0000,389.0000,0.0000,'SALES_OUT',NULL,'AI-W6-1','AI-SEED-20261207','2026-11-16 00:00:00','2026-11-16 00:00:00',NULL,NULL,NULL,NULL),(990000000000550,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,12.0000,0.0000,400.0000,388.0000,0.0000,'SALES_OUT',NULL,'AI-W6-2','AI-SEED-20261207','2026-11-17 00:00:00','2026-11-17 00:00:00',NULL,NULL,NULL,NULL),(990000000000551,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,13.0000,0.0000,400.0000,387.0000,0.0000,'SALES_OUT',NULL,'AI-W6-3','AI-SEED-20261207','2026-11-18 00:00:00','2026-11-18 00:00:00',NULL,NULL,NULL,NULL),(990000000000552,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,12.0000,0.0000,300.0000,288.0000,0.0000,'SALES_OUT',NULL,'AI-W6-1','AI-SEED-20261207','2026-11-16 00:00:00','2026-11-16 00:00:00',NULL,NULL,NULL,NULL),(990000000000553,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,13.0000,0.0000,300.0000,287.0000,0.0000,'SALES_OUT',NULL,'AI-W6-2','AI-SEED-20261207','2026-11-17 00:00:00','2026-11-17 00:00:00',NULL,NULL,NULL,NULL),(990000000000554,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,14.0000,0.0000,300.0000,286.0000,0.0000,'SALES_OUT',NULL,'AI-W6-3','AI-SEED-20261207','2026-11-18 00:00:00','2026-11-18 00:00:00',NULL,NULL,NULL,NULL),(990000000000555,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,11.0000,0.0000,500.0000,489.0000,0.0000,'SALES_OUT',NULL,'AI-W7-1','AI-SEED-20261207','2026-11-23 00:00:00','2026-11-23 00:00:00',NULL,NULL,NULL,NULL),(990000000000556,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,12.0000,0.0000,500.0000,488.0000,0.0000,'SALES_OUT',NULL,'AI-W7-2','AI-SEED-20261207','2026-11-24 00:00:00','2026-11-24 00:00:00',NULL,NULL,NULL,NULL),(990000000000557,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,13.0000,0.0000,500.0000,487.0000,0.0000,'SALES_OUT',NULL,'AI-W7-3','AI-SEED-20261207','2026-11-25 00:00:00','2026-11-25 00:00:00',NULL,NULL,NULL,NULL),(990000000000558,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,12.0000,0.0000,400.0000,388.0000,0.0000,'SALES_OUT',NULL,'AI-W7-1','AI-SEED-20261207','2026-11-23 00:00:00','2026-11-23 00:00:00',NULL,NULL,NULL,NULL),(990000000000559,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,13.0000,0.0000,400.0000,387.0000,0.0000,'SALES_OUT',NULL,'AI-W7-2','AI-SEED-20261207','2026-11-24 00:00:00','2026-11-24 00:00:00',NULL,NULL,NULL,NULL),(990000000000560,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,14.0000,0.0000,400.0000,386.0000,0.0000,'SALES_OUT',NULL,'AI-W7-3','AI-SEED-20261207','2026-11-25 00:00:00','2026-11-25 00:00:00',NULL,NULL,NULL,NULL),(990000000000561,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,13.0000,0.0000,300.0000,287.0000,0.0000,'SALES_OUT',NULL,'AI-W7-1','AI-SEED-20261207','2026-11-23 00:00:00','2026-11-23 00:00:00',NULL,NULL,NULL,NULL),(990000000000562,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,14.0000,0.0000,300.0000,286.0000,0.0000,'SALES_OUT',NULL,'AI-W7-2','AI-SEED-20261207','2026-11-24 00:00:00','2026-11-24 00:00:00',NULL,NULL,NULL,NULL),(990000000000563,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,15.0000,0.0000,300.0000,285.0000,0.0000,'SALES_OUT',NULL,'AI-W7-3','AI-SEED-20261207','2026-11-25 00:00:00','2026-11-25 00:00:00',NULL,NULL,NULL,NULL),(990000000000564,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,12.0000,0.0000,500.0000,488.0000,0.0000,'SALES_OUT',NULL,'AI-W8-1','AI-SEED-20261207','2026-11-30 00:00:00','2026-11-30 00:00:00',NULL,NULL,NULL,NULL),(990000000000565,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,13.0000,0.0000,500.0000,487.0000,0.0000,'SALES_OUT',NULL,'AI-W8-2','AI-SEED-20261207','2026-12-01 00:00:00','2026-12-01 00:00:00',NULL,NULL,NULL,NULL),(990000000000566,870236199186501,990000000000101,'AI-LOC-01',990000000000201,'AI-BATCH-01','AI-CTN-01',5,-1,14.0000,0.0000,500.0000,486.0000,0.0000,'SALES_OUT',NULL,'AI-W8-3','AI-SEED-20261207','2026-12-02 00:00:00','2026-12-02 00:00:00',NULL,NULL,NULL,NULL),(990000000000567,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,13.0000,0.0000,400.0000,387.0000,0.0000,'SALES_OUT',NULL,'AI-W8-1','AI-SEED-20261207','2026-11-30 00:00:00','2026-11-30 00:00:00',NULL,NULL,NULL,NULL),(990000000000568,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,14.0000,0.0000,400.0000,386.0000,0.0000,'SALES_OUT',NULL,'AI-W8-2','AI-SEED-20261207','2026-12-01 00:00:00','2026-12-01 00:00:00',NULL,NULL,NULL,NULL),(990000000000569,870236199186501,990000000000102,'AI-LOC-02',990000000000202,'AI-BATCH-02','AI-CTN-01',5,-1,15.0000,0.0000,400.0000,385.0000,0.0000,'SALES_OUT',NULL,'AI-W8-3','AI-SEED-20261207','2026-12-02 00:00:00','2026-12-02 00:00:00',NULL,NULL,NULL,NULL),(990000000000570,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,14.0000,0.0000,300.0000,286.0000,0.0000,'SALES_OUT',NULL,'AI-W8-1','AI-SEED-20261207','2026-11-30 00:00:00','2026-11-30 00:00:00',NULL,NULL,NULL,NULL),(990000000000571,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,15.0000,0.0000,300.0000,285.0000,0.0000,'SALES_OUT',NULL,'AI-W8-2','AI-SEED-20261207','2026-12-01 00:00:00','2026-12-01 00:00:00',NULL,NULL,NULL,NULL),(990000000000572,870236199186501,990000000000103,'AI-LOC-03',990000000000203,'AI-BATCH-03','AI-CTN-01',5,-1,16.0000,0.0000,300.0000,284.0000,0.0000,'SALES_OUT',NULL,'AI-W8-3','AI-SEED-20261207','2026-12-02 00:00:00','2026-12-02 00:00:00',NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_inventory_history` ENABLE KEYS */;

--
-- Table structure for table `wms_inventory_history_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inventory_history_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `location_id` bigint NOT NULL COMMENT '库位Id',
  `location_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位编码',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `oper_type` int NOT NULL COMMENT '操作类型：1采购入库 2退货入库 3生产入库 4其他入库 5销售出库 6领料出库 7调拨出库 8其他出库 9移库 10盘盈 11盘亏 12损益调整 13冻结 14解冻',
  `direction` int NOT NULL COMMENT '方向：1入库 2出库',
  `change_qty` decimal(18,4) NOT NULL COMMENT '变化数量',
  `change_frozen_qty` decimal(18,4) NOT NULL COMMENT '冻结变化',
  `before_qty` decimal(18,4) NOT NULL COMMENT '变动前总数',
  `after_qty` decimal(18,4) NOT NULL COMMENT '变动后总数',
  `after_frozen_qty` decimal(18,4) NOT NULL COMMENT '变动后冻结数',
  `biz_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源单据类型',
  `biz_id` bigint DEFAULT NULL COMMENT '来源单据Id',
  `biz_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源单号',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inventory_history_bak_20261207`
--

/*!40000 ALTER TABLE `wms_inventory_history_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_inventory_history_bak_20261207` VALUES (876248093626437,870236199186501,870237539823690,'1-2-4-1',870291861184581,'','1-2-4-1',10,1,10.0000,0.0000,0.0000,10.0000,0.0000,'盘点单',876248092799045,'PD-20261201-0001','盘点差异入账（账面 0.0000 / 实盘 10.0000）','2026-12-01 10:42:39',NULL,1300000000101,'超级管理员',NULL,NULL),(876248093749317,870236199186501,870237539823690,'1-2-4-1',870291518697541,'','1-2-4-1',10,1,10.0000,0.0000,0.0000,10.0000,0.0000,'盘点单',876248092799045,'PD-20261201-0001','盘点差异入账（账面 0.0000 / 实盘 10.0000）','2026-12-01 10:42:39',NULL,1300000000101,'超级管理员',NULL,NULL),(876248136552517,870236199186501,870237539823685,'1-2-1-2',870300412358725,'','1-2-1-2',10,1,10.0000,0.0000,0.0000,10.0000,0.0000,'盘点单',876248136396869,'PD-20261201-0002','盘点差异入账（账面 0.0000 / 实盘 10.0000）','2026-12-01 10:42:50',NULL,1300000000101,'超级管理员',NULL,NULL),(876248136597573,870236199186501,870237539823685,'1-2-1-2',870291861184581,'','1-2-1-2',10,1,10.0000,0.0000,10.0000,20.0000,0.0000,'盘点单',876248136396869,'PD-20261201-0002','盘点差异入账（账面 0.0000 / 实盘 10.0000）','2026-12-01 10:42:50',NULL,1300000000101,'超级管理员',NULL,NULL),(876248193282117,870236199186501,870237539840074,'2-1-4-2',870237067264069,'','2-1-4-2',10,1,100.0000,0.0000,0.0000,100.0000,0.0000,'盘点单',876248192933957,'PD-20261201-0003','盘点差异入账（账面 0.0000 / 实盘 100.0000）','2026-12-01 10:43:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876248193331269,870236199186501,870237539840074,'2-1-4-2',870300412358725,'','2-1-4-2',10,1,100.0000,0.0000,10.0000,110.0000,0.0000,'盘点单',876248192933957,'PD-20261201-0003','盘点差异入账（账面 0.0000 / 实盘 100.0000）','2026-12-01 10:43:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876248497188933,870236199186501,0,'',870237067264069,'','',5,2,-10.0000,0.0000,100.0000,90.0000,0.0000,'出库订单审核',876248387973189,'CK-20261201-0001','审核扣减（出库预留，订单 CK-20261201-0001）','2026-12-01 10:44:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876248887021637,870236199186501,0,'',870237067264069,'','',5,2,-90.0000,0.0000,90.0000,0.0000,0.0000,'出库订单审核',876248855318597,'CK-20261201-0002','审核扣减（出库预留，订单 CK-20261201-0002）','2026-12-01 10:45:53',NULL,1300000000101,'超级管理员',NULL,NULL),(876252246528069,870236199186501,0,'',870291518697541,'','',5,2,-1.0000,0.0000,10.0000,9.0000,0.0000,'出库订单审核',876252234031173,'CK-20261201-0003','审核扣减（出库预留，订单 CK-20261201-0003）','2026-12-01 10:59:33',NULL,1300000000101,'超级管理员',NULL,NULL),(876252683898949,870236199186501,0,'',870300412358725,'','',5,2,-1.0000,0.0000,110.0000,109.0000,0.0000,'出库订单审核',876252666302533,'CK-20261201-0004','审核扣减（出库预留，订单 CK-20261201-0004）','2026-12-01 11:01:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876253185306693,870236199186501,0,'',870291518697541,'','',10,1,1.0000,0.0000,9.0000,10.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110322','按装载明细（Quantity - LockedQuantity）刷新统计：9.0000 → 10.0000','2026-12-01 11:03:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253185327173,870236199186501,0,'',870300412358725,'','',10,1,1.0000,0.0000,109.0000,110.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110322','按装载明细（Quantity - LockedQuantity）刷新统计：109.0000 → 110.0000','2026-12-01 11:03:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253185351749,870236199186501,0,'',870237067264069,'','',10,1,90.0000,0.0000,0.0000,90.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110322','按装载明细（Quantity - LockedQuantity）刷新统计：0.0000 → 90.0000','2026-12-01 11:03:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253428023365,870236199186501,0,'',870291518697541,'','',5,2,-8.0000,0.0000,10.0000,2.0000,0.0000,'出库订单审核',876253147562053,'CK-20261201-0006','审核扣减（出库预留，订单 CK-20261201-0006）','2026-12-01 11:04:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253428039749,870236199186501,0,'',870291861184581,'','',5,2,-15.0000,0.0000,20.0000,5.0000,0.0000,'出库订单审核',876253147562053,'CK-20261201-0006','审核扣减（出库预留，订单 CK-20261201-0006）','2026-12-01 11:04:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253438009413,870236199186501,0,'',870300412358725,'','',5,2,-110.0000,0.0000,110.0000,0.0000,0.0000,'出库订单审核',876253282533445,'CK-20261201-0007','审核扣减（出库预留，订单 CK-20261201-0007）','2026-12-01 11:04:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876253607215173,870236199186501,0,'',870291861184581,'','',10,1,15.0000,0.0000,5.0000,20.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110505','按装载明细（Quantity - LockedQuantity）刷新统计：5.0000 → 20.0000','2026-12-01 11:05:05',NULL,1300000000101,'超级管理员',NULL,NULL),(876253607239749,870236199186501,0,'',870291518697541,'','',10,1,8.0000,0.0000,2.0000,10.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110505','按装载明细（Quantity - LockedQuantity）刷新统计：2.0000 → 10.0000','2026-12-01 11:05:05',NULL,1300000000101,'超级管理员',NULL,NULL),(876253607256133,870236199186501,0,'',870300412358725,'','',10,1,110.0000,0.0000,0.0000,110.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201110505','按装载明细（Quantity - LockedQuantity）刷新统计：0.0000 → 110.0000','2026-12-01 11:05:05',NULL,1300000000101,'超级管理员',NULL,NULL),(876255321153605,870236199186501,0,'',870300412358725,'','',1,1,10.0000,0.0000,110.0000,120.0000,0.0000,'入库',876255181213765,'RK-20261201-0001','收货入库（库位待上架策略分配）','2026-12-01 11:12:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876255321169989,870236199186501,0,'',870291861184581,'','',1,1,10.0000,0.0000,20.0000,30.0000,0.0000,'入库',876255181213765,'RK-20261201-0001','收货入库（库位待上架策略分配）','2026-12-01 11:12:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876255321182277,870236199186501,0,'',870291518697541,'','',1,1,10.0000,0.0000,10.0000,20.0000,0.0000,'入库',876255181213765,'RK-20261201-0001','收货入库（库位待上架策略分配）','2026-12-01 11:12:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876256855101509,870236199186501,0,'',870300412358725,'','',1,1,10.0000,0.0000,120.0000,130.0000,0.0000,'入库',876256750321733,'RK-20261201-0003','收货入库（库位待上架策略分配）','2026-12-01 11:18:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876258321600581,870236199186501,0,'',870291861184581,'','',5,2,-20.0000,0.0000,30.0000,10.0000,0.0000,'出库订单审核',876254025146437,'CK-20261201-0009','审核扣减（出库预留，订单 CK-20261201-0009）','2026-12-01 11:24:16',NULL,1300000000101,'超级管理员',NULL,NULL),(876260448366661,870236199186501,0,'',870291518697541,'','',11,2,-18.0000,0.0000,20.0000,2.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201113255','按装载明细（Quantity - LockedQuantity）刷新统计：20.0000 → 2.0000','2026-12-01 11:32:56',NULL,1300000000101,'超级管理员',NULL,NULL),(876260448374853,870236199186501,0,'',870291861184581,'','',11,2,-5.0000,0.0000,10.0000,5.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201113255','按装载明细（Quantity - LockedQuantity）刷新统计：10.0000 → 5.0000','2026-12-01 11:32:56',NULL,1300000000101,'超级管理员',NULL,NULL),(876260448383045,870236199186501,0,'',870300412358725,'','',11,2,-130.0000,0.0000,130.0000,0.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261201113255','按装载明细（Quantity - LockedQuantity）刷新统计：130.0000 → 0','2026-12-01 11:32:56',NULL,1300000000101,'超级管理员',NULL,NULL),(876266937954373,870236199186501,870237539819589,'1-1-2-1',870300412358725,'','2-1-4-2',4,1,0.0000,0.0000,10.0000,10.0000,0.0000,'上架入库',876255181213765,'RK-20261201-0001','上架任务 RW-20261201-0002 完成落位（总库存已在收货时入账）','2026-12-01 11:59:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876266937983045,870236199186501,870237539819589,'1-1-2-1',870291861184581,'','2-1-4-2',4,1,0.0000,0.0000,15.0000,15.0000,0.0000,'上架入库',876255181213765,'RK-20261201-0001','上架任务 RW-20261201-0002 完成落位（总库存已在收货时入账）','2026-12-01 11:59:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876266938007621,870236199186501,870237539819589,'1-1-2-1',870291518697541,'','2-1-4-2',4,1,0.0000,0.0000,12.0000,12.0000,0.0000,'上架入库',876255181213765,'RK-20261201-0001','上架任务 RW-20261201-0002 完成落位（总库存已在收货时入账）','2026-12-01 11:59:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876586932363333,870236199186501,0,'',870237067264069,'','',15,1,0.0000,0.0000,90.0000,90.0000,0.0000,'出库订单审核',876586905960517,'CK-20261202-0001','审核锁定（出库锁定，订单 CK-20261202-0001）','2026-12-02 09:41:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876587466412101,870236199186501,0,'',870291518697541,'','',15,1,0.0000,0.0000,12.0000,12.0000,0.0000,'出库订单审核',876587367104581,'CK-20261202-0002','审核锁定（出库锁定，订单 CK-20261202-0002）','2026-12-02 09:43:34',NULL,1300000000101,'超级管理员',NULL,NULL),(876587961983045,870236199186501,0,'',870300412358725,'','',1,1,10.0000,0.0000,10.0000,20.0000,0.0000,'入库',876587944714309,'RK-20261202-0001','收货入库（库位待上架策略分配）','2026-12-02 09:45:35',NULL,1300000000101,'超级管理员',NULL,NULL),(876587962007621,870236199186501,0,'',870291861184581,'','',1,1,30.0000,0.0000,15.0000,45.0000,0.0000,'入库',876587944714309,'RK-20261202-0001','收货入库（库位待上架策略分配）','2026-12-02 09:45:35',NULL,1300000000101,'超级管理员',NULL,NULL),(876588828438597,870236199186501,0,'',870291518697541,'','',1,1,10.0000,0.0000,12.0000,22.0000,0.0000,'入库',876588764131397,'RK-20261202-0002','收货入库（库位待上架策略分配）','2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(876588828467269,870236199186501,0,'',870291861184581,'','',1,1,30.0000,0.0000,45.0000,75.0000,0.0000,'入库',876588764131397,'RK-20261202-0002','收货入库（库位待上架策略分配）','2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(876588828479557,870236199186501,0,'',870237067264069,'','',1,1,20.0000,0.0000,90.0000,110.0000,0.0000,'入库',876588764131397,'RK-20261202-0002','收货入库（库位待上架策略分配）','2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(876599363854405,870236199186501,0,'',870291518697541,'','',15,1,0.0000,0.0000,22.0000,22.0000,0.0000,'出库订单审核',876253408047173,'CK-20261201-0008','审核锁定（出库锁定，订单 CK-20261201-0008）','2026-12-02 10:31:59',NULL,1300000000101,'超级管理员',NULL,NULL),(876604337311813,870236199186501,0,'',870291861184581,'','',11,2,-55.0000,0.0000,75.0000,20.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261202105212','按装载明细（Quantity）刷新统计：75.0000 → 20.0000','2026-12-02 10:52:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876604337336389,870236199186501,0,'',870291518697541,'','',11,2,-2.0000,0.0000,22.0000,20.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261202105212','按装载明细（Quantity）刷新统计：22.0000 → 20.0000','2026-12-02 10:52:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876604337348677,870236199186501,0,'',870300412358725,'','',10,1,90.0000,0.0000,20.0000,110.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261202105212','按装载明细（Quantity）刷新统计：20.0000 → 110.0000','2026-12-02 10:52:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876604337360965,870236199186501,0,'',870237067264069,'','',11,2,-20.0000,0.0000,110.0000,90.0000,0.0000,'库存刷新统计',NULL,'INV-REFRESH-20261202105212','按装载明细（Quantity）刷新统计：110.0000 → 90.0000','2026-12-02 10:52:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876673712336965,870236199186501,0,'',870237067264069,'','',13,2,0.0000,5.0000,90.0000,90.0000,5.0000,'库存操作',876673712242757,'KZ-20261202-0001','','2026-12-02 15:34:30',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_inventory_history_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_inventory_sn`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_inventory_sn` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号',
  `sn_code` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '序列号',
  `status` int NOT NULL COMMENT '状态：1在库 2已出库',
  `inbound_order_id` bigint DEFAULT NULL COMMENT '入库单Id',
  `inbound_order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '入库单号',
  `inbound_time` datetime DEFAULT NULL COMMENT '入库时间',
  `outbound_order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '出库单号',
  `outbound_time` datetime DEFAULT NULL COMMENT '出库时间',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_inv_sn_wh_sku_code` (`warehouse_id`,`sku_id`,`sn_code`) USING BTREE,
  KEY `idx_inv_sn_sku` (`sku_id`) USING BTREE,
  KEY `index_wms_inventory_sn_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS库存序列号台账';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_inventory_sn`
--

/*!40000 ALTER TABLE `wms_inventory_sn` DISABLE KEYS */;
/*!40000 ALTER TABLE `wms_inventory_sn` ENABLE KEYS */;

--
-- Table structure for table `wms_item_category`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_item_category` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `parent_id` bigint NOT NULL COMMENT '父级Id',
  `level` int NOT NULL COMMENT '层级',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '类型编码',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '类型名称',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_item_category_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS物料类型表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_item_category`
--

/*!40000 ALTER TABLE `wms_item_category` DISABLE KEYS */;
INSERT IGNORE INTO `wms_item_category` VALUES (870236939767877,0,1,'dq','电器',100,'','2026-11-14 11:03:12',NULL,1300000000101,'超级管理员',NULL,NULL),(870291609493573,0,1,'jixie','机械',100,'','2026-11-14 14:45:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870291757121605,870291609493573,2,'cilun','齿轮',100,'','2026-11-14 14:46:16',NULL,1300000000101,'超级管理员',NULL,NULL),(870297207472197,0,1,'JX','机械',100,'','2026-11-14 15:08:26',NULL,1300000000101,'超级管理员',NULL,NULL),(879447178457157,0,1,'aiczdflyz_1k5c1a','AI自动分类验证C',100,'AI自动创建','2026-12-10 11:39:46',NULL,1300000000101,'超级管理员',NULL,NULL),(879481230458949,0,1,'aizdfl_57m0dh','AI自动分类',100,'AI自动创建','2026-12-10 13:58:19',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_item_category` ENABLE KEYS */;

--
-- Table structure for table `wms_item_sku`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_item_sku` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '物料编码',
  `name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '物料名称',
  `category_id` bigint NOT NULL COMMENT '物料类型Id',
  `brand_id` bigint DEFAULT NULL COMMENT '品牌Id',
  `barcode` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '条码',
  `spec` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '规格型号',
  `unit` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '单位',
  `price` decimal(18,4) NOT NULL COMMENT '参考单价T',
  `weight` decimal(18,4) NOT NULL COMMENT '单件重量',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  `is_batch_manage` tinyint(1) NOT NULL COMMENT '是否启用批次管理(0否 1是)',
  `is_sn_manage` tinyint(1) NOT NULL COMMENT '是否启用SN序列号管理(0否 1是)',
  `shelf_life_days` int DEFAULT NULL COMMENT '保质期天数',
  `length` decimal(10,2) DEFAULT NULL COMMENT '长(mm)',
  `width` decimal(10,2) DEFAULT NULL COMMENT '宽(mm)',
  `height` decimal(10,2) DEFAULT NULL COMMENT '高(mm)',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_item_sku_C` (`code`) USING BTREE,
  KEY `index_wms_item_sku_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS物料表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_item_sku`
--

/*!40000 ALTER TABLE `wms_item_sku` DISABLE KEYS */;
INSERT IGNORE INTO `wms_item_sku` VALUES (870237067264069,'sku1','电机',870236939767877,NULL,'1','100','个',0.0000,100.0000,'',1,'2026-11-14 11:03:44',NULL,1300000000101,'超级管理员',NULL,NULL,0,0,NULL,NULL,NULL,NULL),(870291518697541,'dengju','灯具',870236939767877,NULL,'','dengju','个',10.0000,0.0000,'',1,'2026-11-14 14:45:17','2026-12-09 22:45:21',1300000000101,'超级管理员',1300000000101,'超级管理员',0,0,NULL,NULL,NULL,NULL),(870291861184581,'dacilun','大齿轮',870291757121605,NULL,'','50','个',0.0000,0.0000,'',1,'2026-11-14 14:46:41','2026-11-14 14:47:22',1300000000101,'超级管理员',1300000000101,'超级管理员',0,0,NULL,NULL,NULL,NULL),(870291995234373,'xiaochilun','小齿轮',870291757121605,NULL,'','20','个',0.0000,10.0000,'',1,'2026-11-14 14:47:14',NULL,1300000000101,'超级管理员',NULL,NULL,0,0,NULL,NULL,NULL,NULL),(870300412358725,'456','meihao ',870236939767877,870292139094085,'','','个',2.0000,3.0000,'',1,'2026-11-14 15:21:29',NULL,1300000000101,'超级管理员',NULL,NULL,0,0,NULL,NULL,NULL,NULL),(879442520801349,'AI-SKU-RETEST-01','AI重测物料已修改',870291757121605,NULL,'AI-BAR-01','AI-SPEC-02','个',19.9000,0.0000,'AI物料修改通过',1,'2026-12-10 11:20:49','2026-12-10 11:21:45',1300000000101,'超级管理员',1300000000101,'超级管理员',0,0,NULL,NULL,NULL,NULL),(879447249281093,'aiczdflwl_9rtoji','AI自动分类物料C',879447178457157,NULL,'','TEST-SPEC-C','个',0.0000,0.0000,'AI自动分类测试',1,'2026-12-10 11:40:03',NULL,1300000000101,'超级管理员',NULL,NULL,0,0,NULL,NULL,NULL,NULL),(879481361449029,'AI-NATIVE-SKU-01','AI原生测试物料已修改',879481230458949,NULL,'AI-NATIVE-BAR-01','AI-SPEC-01','个',12.5000,0.0000,'AI物料修改测试',1,'2026-12-10 13:58:51','2026-12-10 13:59:52',1300000000101,'超级管理员',1300000000101,'超级管理员',0,0,NULL,NULL,NULL,NULL),(990000000000201,'AI-MOTOR-01','AI模拟电机',870236939767877,NULL,'AI-MOTOR-01','AI-SPEC','件',100.0000,12.5000,'AI-SEED-20261207',1,'2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL,1,0,180,0.40,0.30,0.25),(990000000000202,'AI-BATTERY-01','AI模拟电池',870236939767877,NULL,'AI-BATTERY-01','AI-SPEC','件',100.0000,2.2000,'AI-SEED-20261207',1,'2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL,1,0,365,0.20,0.15,0.10),(990000000000203,'AI-GEAR-01','AI模拟齿轮',870236939767877,NULL,'AI-GEAR-01','AI-SPEC','件',100.0000,1.1000,'AI-SEED-20261207',1,'2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL,0,0,0,0.15,0.15,0.08);
/*!40000 ALTER TABLE `wms_item_sku` ENABLE KEYS */;

--
-- Table structure for table `wms_item_sku_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_item_sku_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '物料编码',
  `name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '物料名称',
  `category_id` bigint NOT NULL COMMENT '物料类型Id',
  `brand_id` bigint DEFAULT NULL COMMENT '品牌Id',
  `barcode` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '条码',
  `spec` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '规格型号',
  `unit` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '单位',
  `price` decimal(18,4) NOT NULL COMMENT '参考单价T',
  `weight` decimal(18,4) NOT NULL COMMENT '单件重量',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  `is_batch_manage` tinyint(1) NOT NULL COMMENT '是否启用批次管理(0否 1是)',
  `is_sn_manage` tinyint(1) NOT NULL COMMENT '是否启用SN序列号管理(0否 1是)',
  `shelf_life_days` int DEFAULT NULL COMMENT '保质期天数',
  `length` decimal(10,2) DEFAULT NULL COMMENT '长(mm)',
  `width` decimal(10,2) DEFAULT NULL COMMENT '宽(mm)',
  `height` decimal(10,2) DEFAULT NULL COMMENT '高(mm)'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_item_sku_bak_20261207`
--

/*!40000 ALTER TABLE `wms_item_sku_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_item_sku_bak_20261207` VALUES (870237067264069,'sku1','电机',870236939767877,NULL,'1','100','个',0.0000,100.0000,'',1,'2026-11-14 11:03:44',NULL,1300000000101,'超级管理员',NULL,NULL,0,0,NULL,NULL,NULL,NULL),(870291518697541,'dengju','灯具',870236939767877,NULL,'','','个',10.0000,10.0000,'',1,'2026-11-14 14:45:17',NULL,1300000000101,'超级管理员',NULL,NULL,0,0,NULL,NULL,NULL,NULL),(870291861184581,'dacilun','大齿轮',870291757121605,NULL,'','50','个',0.0000,0.0000,'',1,'2026-11-14 14:46:41','2026-11-14 14:47:22',1300000000101,'超级管理员',1300000000101,'超级管理员',0,0,NULL,NULL,NULL,NULL),(870291995234373,'xiaochilun','小齿轮',870291757121605,NULL,'','20','个',0.0000,10.0000,'',1,'2026-11-14 14:47:14',NULL,1300000000101,'超级管理员',NULL,NULL,0,0,NULL,NULL,NULL,NULL),(870300412358725,'456','meihao ',870236939767877,870292139094085,'','','个',2.0000,3.0000,'',1,'2026-11-14 15:21:29',NULL,1300000000101,'超级管理员',NULL,NULL,0,0,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_item_sku_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_item_stock_warning`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_item_stock_warning` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `min_stock` decimal(18,4) NOT NULL COMMENT '该仓库最低库存预警值',
  `max_stock` decimal(18,4) DEFAULT NULL COMMENT '该仓库最高库存预警值',
  `status` tinyint(1) NOT NULL COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_sku_warehouse` (`sku_id`,`warehouse_id`) USING BTREE,
  KEY `idx_stock_warning_wh` (`warehouse_id`) USING BTREE,
  KEY `index_wms_item_stock_warning_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='分仓物料库存预警表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_item_stock_warning`
--

/*!40000 ALTER TABLE `wms_item_stock_warning` DISABLE KEYS */;
INSERT IGNORE INTO `wms_item_stock_warning` VALUES (876599137058885,870237067264069,870236199186501,0.0000,NULL,1,'2026-12-02 10:31:03',NULL,1300000000101,'超级管理员',NULL,NULL),(879454767304773,990000000000201,871988214767685,20.0000,200.0000,1,'2026-12-10 12:10:39','2026-12-10 12:28:47',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879494530572357,990000000000201,879415951192133,20.0000,200.0000,1,'2026-12-10 14:52:26','2026-12-10 14:55:23',1300000000101,'超级管理员',1300000000101,'超级管理员'),(990000000000881,990000000000201,870236199186501,200.0000,1000.0000,1,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000882,990000000000202,870236199186501,150.0000,800.0000,1,NULL,NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_item_stock_warning` ENABLE KEYS */;

--
-- Table structure for table `wms_item_stock_warning_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_item_stock_warning_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `min_stock` decimal(18,4) NOT NULL COMMENT '该仓库最低库存预警值',
  `max_stock` decimal(18,4) DEFAULT NULL COMMENT '该仓库最高库存预警值',
  `status` tinyint(1) NOT NULL COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_item_stock_warning_bak_20261207`
--

/*!40000 ALTER TABLE `wms_item_stock_warning_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_item_stock_warning_bak_20261207` VALUES (876599137058885,870237067264069,870236199186501,0.0000,NULL,1,'2026-12-02 10:31:03',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_item_stock_warning_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_location`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_location` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '所属仓库Id',
  `aisle_id` bigint NOT NULL COMMENT '所属物理巷道Id',
  `zone_id` bigint DEFAULT NULL COMMENT '所属库区Id，NULL表示未划分库区',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位编码，仓库内唯一',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '库位名称',
  `location_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位类型：PALLET托盘位/BOX箱位/FLOOR地堆/PICK拣选位/CACHE缓存库位',
  `row_no` int DEFAULT NULL COMMENT '巷道内排号，行号',
  `col_no` int DEFAULT NULL COMMENT '巷道内列号',
  `layer_no` int DEFAULT NULL COMMENT '层号',
  `depth_no` tinyint DEFAULT NULL COMMENT '前后位：1=前位,2=后位',
  `depth_type` enum('1','2') CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '是否双深位：1=双深,2=单深',
  `max_weight` decimal(12,3) DEFAULT NULL COMMENT '最大承重，可选',
  `max_volume` decimal(12,3) DEFAULT NULL COMMENT '最大容积，可选',
  `status` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位状态：AVAILABLE可用/DISABLED禁用/LOCKED锁定',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_location_wh_code` (`warehouse_id`,`code`) USING BTREE,
  UNIQUE KEY `uk_location_id_wh` (`id`,`warehouse_id`) USING BTREE,
  KEY `index_wms_location_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS库位表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_location`
--

/*!40000 ALTER TABLE `wms_location` DISABLE KEYS */;
INSERT IGNORE INTO `wms_location` VALUES (870237539799109,870236199186501,870236382744645,NULL,'1-1-1-1','1 列1 层1 内侧','CACHE',1,1,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39','2026-11-17 11:37:21',1300000000101,'超级管理员',1300000000101,'超级管理员'),(870237539815493,870236199186501,870236382744645,NULL,'1-1-1-2','1 列1 层1 外侧','PALLET',1,1,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819589,870236199186501,870236382744645,NULL,'1-1-2-1','1 列1 层2 内侧','PALLET',1,1,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819590,870236199186501,870236382744645,NULL,'1-1-2-2','1 列1 层2 外侧','PALLET',1,1,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819591,870236199186501,870236382744645,NULL,'1-1-3-1','1 列1 层3 内侧','PALLET',1,1,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819592,870236199186501,870236382744645,NULL,'1-1-3-2','1 列1 层3 外侧','PALLET',1,1,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819593,870236199186501,870236382744645,NULL,'1-1-4-1','1 列1 层4 内侧','PALLET',1,1,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819594,870236199186501,870236382744645,NULL,'1-1-4-2','1 列1 层4 外侧','PALLET',1,1,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819595,870236199186501,870236382744645,NULL,'1-2-1-1','1 列2 层1 内侧','PALLET',1,2,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823685,870236199186501,870236382744645,NULL,'1-2-1-2','1 列2 层1 外侧','PALLET',1,2,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823686,870236199186501,870236382744645,NULL,'1-2-2-1','1 列2 层2 内侧','PALLET',1,2,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823687,870236199186501,870236382744645,NULL,'1-2-2-2','1 列2 层2 外侧','PALLET',1,2,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823688,870236199186501,870236382744645,NULL,'1-2-3-1','1 列2 层3 内侧','PALLET',1,2,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823689,870236199186501,870236382744645,NULL,'1-2-3-2','1 列2 层3 外侧','PALLET',1,2,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823690,870236199186501,870236382744645,NULL,'1-2-4-1','1 列2 层4 内侧','PALLET',1,2,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823691,870236199186501,870236382744645,NULL,'1-2-4-2','1 列2 层4 外侧','PALLET',1,2,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823692,870236199186501,870236382744645,NULL,'1-3-1-1','1 列3 层1 内侧','PALLET',1,3,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823693,870236199186501,870236382744645,NULL,'1-3-1-2','1 列3 层1 外侧','PALLET',1,3,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827781,870236199186501,870236382744645,NULL,'1-3-2-1','1 列3 层2 内侧','PALLET',1,3,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827782,870236199186501,870236382744645,NULL,'1-3-2-2','1 列3 层2 外侧','PALLET',1,3,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827783,870236199186501,870236382744645,NULL,'1-3-3-1','1 列3 层3 内侧','PALLET',1,3,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827784,870236199186501,870236382744645,NULL,'1-3-3-2','1 列3 层3 外侧','PALLET',1,3,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827785,870236199186501,870236382744645,NULL,'1-3-4-1','1 列3 层4 内侧','PALLET',1,3,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827786,870236199186501,870236382744645,NULL,'1-3-4-2','1 列3 层4 外侧','PALLET',1,3,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827787,870236199186501,870236382744645,NULL,'1-4-1-1','1 列4 层1 内侧','PALLET',1,4,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827788,870236199186501,870236382744645,NULL,'1-4-1-2','1 列4 层1 外侧','PALLET',1,4,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831877,870236199186501,870236382744645,NULL,'1-4-2-1','1 列4 层2 内侧','PALLET',1,4,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831878,870236199186501,870236382744645,NULL,'1-4-2-2','1 列4 层2 外侧','PALLET',1,4,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831879,870236199186501,870236382744645,NULL,'1-4-3-1','1 列4 层3 内侧','PALLET',1,4,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831880,870236199186501,870236382744645,NULL,'1-4-3-2','1 列4 层3 外侧','PALLET',1,4,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831881,870236199186501,870236382744645,NULL,'1-4-4-1','1 列4 层4 内侧','PALLET',1,4,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831882,870236199186501,870236382744645,NULL,'1-4-4-2','1 列4 层4 外侧','PALLET',1,4,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831883,870236199186501,870236382744645,NULL,'1-5-1-1','1 列5 层1 内侧','PALLET',1,5,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835973,870236199186501,870236382744645,NULL,'1-5-1-2','1 列5 层1 外侧','PALLET',1,5,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835974,870236199186501,870236382744645,NULL,'1-5-2-1','1 列5 层2 内侧','PALLET',1,5,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835975,870236199186501,870236382744645,NULL,'1-5-2-2','1 列5 层2 外侧','PALLET',1,5,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835976,870236199186501,870236382744645,NULL,'1-5-3-1','1 列5 层3 内侧','PALLET',1,5,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835977,870236199186501,870236382744645,NULL,'1-5-3-2','1 列5 层3 外侧','PALLET',1,5,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835978,870236199186501,870236382744645,NULL,'1-5-4-1','1 列5 层4 内侧','PALLET',1,5,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835979,870236199186501,870236382744645,NULL,'1-5-4-2','1 列5 层4 外侧','PALLET',1,5,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835980,870236199186501,870236506947653,NULL,'2-1-1-1','2 列1 层1 内侧','PALLET',2,1,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835981,870236199186501,870236506947653,NULL,'2-1-1-2','2 列1 层1 外侧','PALLET',2,1,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840069,870236199186501,870236506947653,NULL,'2-1-2-1','2 列1 层2 内侧','PALLET',2,1,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840070,870236199186501,870236506947653,NULL,'2-1-2-2','2 列1 层2 外侧','PALLET',2,1,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840071,870236199186501,870236506947653,NULL,'2-1-3-1','2 列1 层3 内侧','PALLET',2,1,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840072,870236199186501,870236506947653,NULL,'2-1-3-2','2 列1 层3 外侧','PALLET',2,1,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840073,870236199186501,870236506947653,NULL,'2-1-4-1','2 列1 层4 内侧','PALLET',2,1,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840074,870236199186501,870236506947653,NULL,'2-1-4-2','2 列1 层4 外侧','PALLET',2,1,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840075,870236199186501,870236506947653,NULL,'2-2-1-1','2 列2 层1 内侧','PALLET',2,2,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840076,870236199186501,870236506947653,NULL,'2-2-1-2','2 列2 层1 外侧','PALLET',2,2,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840077,870236199186501,870236506947653,NULL,'2-2-2-1','2 列2 层2 内侧','PALLET',2,2,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840078,870236199186501,870236506947653,NULL,'2-2-2-2','2 列2 层2 外侧','PALLET',2,2,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840079,870236199186501,870236506947653,NULL,'2-2-3-1','2 列2 层3 内侧','PALLET',2,2,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840080,870236199186501,870236506947653,NULL,'2-2-3-2','2 列2 层3 外侧','PALLET',2,2,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840081,870236199186501,870236506947653,NULL,'2-2-4-1','2 列2 层4 内侧','PALLET',2,2,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840082,870236199186501,870236506947653,NULL,'2-2-4-2','2 列2 层4 外侧','PALLET',2,2,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844165,870236199186501,870236506947653,NULL,'2-3-1-1','2 列3 层1 内侧','PALLET',2,3,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844166,870236199186501,870236506947653,NULL,'2-3-1-2','2 列3 层1 外侧','PALLET',2,3,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844167,870236199186501,870236506947653,NULL,'2-3-2-1','2 列3 层2 内侧','PALLET',2,3,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844168,870236199186501,870236506947653,NULL,'2-3-2-2','2 列3 层2 外侧','PALLET',2,3,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844169,870236199186501,870236506947653,NULL,'2-3-3-1','2 列3 层3 内侧','PALLET',2,3,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844170,870236199186501,870236506947653,NULL,'2-3-3-2','2 列3 层3 外侧','PALLET',2,3,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844171,870236199186501,870236506947653,NULL,'2-3-4-1','2 列3 层4 内侧','PALLET',2,3,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844172,870236199186501,870236506947653,NULL,'2-3-4-2','2 列3 层4 外侧','PALLET',2,3,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844173,870236199186501,870236506947653,NULL,'2-4-1-1','2 列4 层1 内侧','PALLET',2,4,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848261,870236199186501,870236506947653,NULL,'2-4-1-2','2 列4 层1 外侧','PALLET',2,4,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848262,870236199186501,870236506947653,NULL,'2-4-2-1','2 列4 层2 内侧','PALLET',2,4,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848263,870236199186501,870236506947653,NULL,'2-4-2-2','2 列4 层2 外侧','PALLET',2,4,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848264,870236199186501,870236506947653,NULL,'2-4-3-1','2 列4 层3 内侧','PALLET',2,4,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848265,870236199186501,870236506947653,NULL,'2-4-3-2','2 列4 层3 外侧','PALLET',2,4,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848266,870236199186501,870236506947653,NULL,'2-4-4-1','2 列4 层4 内侧','PALLET',2,4,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848267,870236199186501,870236506947653,NULL,'2-4-4-2','2 列4 层4 外侧','PALLET',2,4,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848268,870236199186501,870236506947653,NULL,'2-5-1-1','2 列5 层1 内侧','PALLET',2,5,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852357,870236199186501,870236506947653,NULL,'2-5-1-2','2 列5 层1 外侧','PALLET',2,5,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852358,870236199186501,870236506947653,NULL,'2-5-2-1','2 列5 层2 内侧','PALLET',2,5,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852359,870236199186501,870236506947653,NULL,'2-5-2-2','2 列5 层2 外侧','PALLET',2,5,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852360,870236199186501,870236506947653,NULL,'2-5-3-1','2 列5 层3 内侧','PALLET',2,5,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852361,870236199186501,870236506947653,NULL,'2-5-3-2','2 列5 层3 外侧','PALLET',2,5,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852362,870236199186501,870236506947653,NULL,'2-5-4-1','2 列5 层4 内侧','PALLET',2,5,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852363,870236199186501,870236506947653,NULL,'2-5-4-2','2 列5 层4 外侧','PALLET',2,5,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742180933,871988214767685,871988313030725,NULL,'1-1-1','1 列1 层1','PALLET',1,1,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742197317,871988214767685,871988313030725,NULL,'1-1-2','1 列1 层2','PALLET',1,1,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742197318,871988214767685,871988313030725,NULL,'1-1-3','1 列1 层3','PALLET',1,1,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201413,871988214767685,871988313030725,NULL,'1-1-4','1 列1 层4','PALLET',1,1,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201414,871988214767685,871988313030725,NULL,'1-2-1','1 列2 层1','PALLET',1,2,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201415,871988214767685,871988313030725,NULL,'1-2-2','1 列2 层2','PALLET',1,2,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201416,871988214767685,871988313030725,NULL,'1-2-3','1 列2 层3','PALLET',1,2,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201417,871988214767685,871988313030725,NULL,'1-2-4','1 列2 层4','PALLET',1,2,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201418,871988214767685,871988313030725,NULL,'1-3-1','1 列3 层1','PALLET',1,3,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201419,871988214767685,871988313030725,NULL,'1-3-2','1 列3 层2','PALLET',1,3,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201420,871988214767685,871988313030725,NULL,'1-3-3','1 列3 层3','PALLET',1,3,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205509,871988214767685,871988313030725,NULL,'1-3-4','1 列3 层4','PALLET',1,3,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205510,871988214767685,871988313030725,NULL,'1-4-1','1 列4 层1','PALLET',1,4,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205511,871988214767685,871988313030725,NULL,'1-4-2','1 列4 层2','PALLET',1,4,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205512,871988214767685,871988313030725,NULL,'1-4-3','1 列4 层3','PALLET',1,4,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205513,871988214767685,871988313030725,NULL,'1-4-4','1 列4 层4','PALLET',1,4,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205514,871988214767685,871988313030725,NULL,'1-5-1','1 列5 层1','PALLET',1,5,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205515,871988214767685,871988313030725,NULL,'1-5-2','1 列5 层2','PALLET',1,5,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205516,871988214767685,871988313030725,NULL,'1-5-3','1 列5 层3','PALLET',1,5,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209605,871988214767685,871988313030725,NULL,'1-5-4','1 列5 层4','PALLET',1,5,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209606,871988214767685,871988411539525,NULL,'2-1-1','2 列1 层1','PALLET',2,1,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209607,871988214767685,871988411539525,NULL,'2-1-2','2 列1 层2','PALLET',2,1,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209608,871988214767685,871988411539525,NULL,'2-1-3','2 列1 层3','PALLET',2,1,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209609,871988214767685,871988411539525,NULL,'2-1-4','2 列1 层4','PALLET',2,1,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209610,871988214767685,871988411539525,NULL,'2-2-1','2 列2 层1','PALLET',2,2,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209611,871988214767685,871988411539525,NULL,'2-2-2','2 列2 层2','PALLET',2,2,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209612,871988214767685,871988411539525,NULL,'2-2-3','2 列2 层3','PALLET',2,2,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213701,871988214767685,871988411539525,NULL,'2-2-4','2 列2 层4','PALLET',2,2,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213702,871988214767685,871988411539525,NULL,'2-3-1','2 列3 层1','PALLET',2,3,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213703,871988214767685,871988411539525,NULL,'2-3-2','2 列3 层2','PALLET',2,3,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213704,871988214767685,871988411539525,NULL,'2-3-3','2 列3 层3','PALLET',2,3,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213705,871988214767685,871988411539525,NULL,'2-3-4','2 列3 层4','PALLET',2,3,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213706,871988214767685,871988411539525,NULL,'2-4-1','2 列4 层1','PALLET',2,4,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213707,871988214767685,871988411539525,NULL,'2-4-2','2 列4 层2','PALLET',2,4,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217797,871988214767685,871988411539525,NULL,'2-4-3','2 列4 层3','PALLET',2,4,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217798,871988214767685,871988411539525,NULL,'2-4-4','2 列4 层4','PALLET',2,4,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217799,871988214767685,871988411539525,NULL,'2-5-1','2 列5 层1','PALLET',2,5,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217800,871988214767685,871988411539525,NULL,'2-5-2','2 列5 层2','PALLET',2,5,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217801,871988214767685,871988411539525,NULL,'2-5-3','2 列5 层3','PALLET',2,5,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217802,871988214767685,871988411539525,NULL,'2-5-4','2 列5 层4','PALLET',2,5,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(879435203616837,871988214767685,879426453123141,NULL,'AI-LOC-RETEST-01',NULL,'PALLET',NULL,NULL,NULL,1,'2',NULL,NULL,'AVAILABLE','AI库位修改通过','2026-12-10 10:51:02','2026-12-10 10:52:44',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879477719187525,879474594844741,879477263847493,879476853887045,'AI-NATIVE-LOC-01',NULL,'PALLET',NULL,NULL,NULL,1,'2',NULL,NULL,'AVAILABLE','AI库位修改测试','2026-12-10 13:44:02','2026-12-10 13:45:35',1300000000101,'超级管理员',1300000000101,'超级管理员'),(990000000000101,870236199186501,870236382744645,990000000000001,'AI-LOC-01','AI模拟库位1','PICK',1,1,1,1,'1',500.000,2.000,'AVAILABLE','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000102,870236199186501,870236382744645,990000000000001,'AI-LOC-02','AI模拟库位2','PICK',2,2,1,1,'1',500.000,2.000,'AVAILABLE','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000103,870236199186501,870236382744645,990000000000001,'AI-LOC-03','AI模拟库位3','PICK',3,3,1,1,'1',500.000,2.000,'AVAILABLE','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000104,870236199186501,870236382744645,990000000000001,'AI-LOC-04','AI模拟库位4','PICK',4,4,1,1,'1',500.000,2.000,'AVAILABLE','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000105,870236199186501,870236382744645,990000000000001,'AI-LOC-05','AI模拟库位5','PICK',5,5,1,1,'1',500.000,2.000,'AVAILABLE','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000106,870236199186501,870236382744645,990000000000001,'AI-LOC-06','AI模拟库位6','PICK',6,6,1,1,'1',500.000,2.000,'AVAILABLE','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_location` ENABLE KEYS */;

--
-- Table structure for table `wms_location_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_location_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '所属仓库Id',
  `aisle_id` bigint NOT NULL COMMENT '所属物理巷道Id',
  `zone_id` bigint DEFAULT NULL COMMENT '所属库区Id，NULL表示未划分库区',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位编码，仓库内唯一',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '库位名称',
  `location_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位类型：PALLET托盘位/BOX箱位/FLOOR地堆/PICK拣选位/CACHE缓存库位',
  `row_no` int DEFAULT NULL COMMENT '巷道内排号，行号',
  `col_no` int DEFAULT NULL COMMENT '巷道内列号',
  `layer_no` int DEFAULT NULL COMMENT '层号',
  `depth_no` tinyint DEFAULT NULL COMMENT '前后位：1=前位,2=后位',
  `depth_type` enum('1','2') CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '是否双深位：1=双深,2=单深',
  `max_weight` decimal(12,3) DEFAULT NULL COMMENT '最大承重，可选',
  `max_volume` decimal(12,3) DEFAULT NULL COMMENT '最大容积，可选',
  `status` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位状态：AVAILABLE可用/DISABLED禁用/LOCKED锁定',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_location_bak_20261207`
--

/*!40000 ALTER TABLE `wms_location_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_location_bak_20261207` VALUES (870237539799109,870236199186501,870236382744645,NULL,'1-1-1-1','1 列1 层1 内侧','CACHE',1,1,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39','2026-11-17 11:37:21',1300000000101,'超级管理员',1300000000101,'超级管理员'),(870237539815493,870236199186501,870236382744645,NULL,'1-1-1-2','1 列1 层1 外侧','PALLET',1,1,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819589,870236199186501,870236382744645,NULL,'1-1-2-1','1 列1 层2 内侧','PALLET',1,1,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819590,870236199186501,870236382744645,NULL,'1-1-2-2','1 列1 层2 外侧','PALLET',1,1,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819591,870236199186501,870236382744645,NULL,'1-1-3-1','1 列1 层3 内侧','PALLET',1,1,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819592,870236199186501,870236382744645,NULL,'1-1-3-2','1 列1 层3 外侧','PALLET',1,1,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819593,870236199186501,870236382744645,NULL,'1-1-4-1','1 列1 层4 内侧','PALLET',1,1,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819594,870236199186501,870236382744645,NULL,'1-1-4-2','1 列1 层4 外侧','PALLET',1,1,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539819595,870236199186501,870236382744645,NULL,'1-2-1-1','1 列2 层1 内侧','PALLET',1,2,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823685,870236199186501,870236382744645,NULL,'1-2-1-2','1 列2 层1 外侧','PALLET',1,2,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823686,870236199186501,870236382744645,NULL,'1-2-2-1','1 列2 层2 内侧','PALLET',1,2,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823687,870236199186501,870236382744645,NULL,'1-2-2-2','1 列2 层2 外侧','PALLET',1,2,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823688,870236199186501,870236382744645,NULL,'1-2-3-1','1 列2 层3 内侧','PALLET',1,2,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823689,870236199186501,870236382744645,NULL,'1-2-3-2','1 列2 层3 外侧','PALLET',1,2,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823690,870236199186501,870236382744645,NULL,'1-2-4-1','1 列2 层4 内侧','PALLET',1,2,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823691,870236199186501,870236382744645,NULL,'1-2-4-2','1 列2 层4 外侧','PALLET',1,2,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823692,870236199186501,870236382744645,NULL,'1-3-1-1','1 列3 层1 内侧','PALLET',1,3,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539823693,870236199186501,870236382744645,NULL,'1-3-1-2','1 列3 层1 外侧','PALLET',1,3,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827781,870236199186501,870236382744645,NULL,'1-3-2-1','1 列3 层2 内侧','PALLET',1,3,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827782,870236199186501,870236382744645,NULL,'1-3-2-2','1 列3 层2 外侧','PALLET',1,3,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827783,870236199186501,870236382744645,NULL,'1-3-3-1','1 列3 层3 内侧','PALLET',1,3,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827784,870236199186501,870236382744645,NULL,'1-3-3-2','1 列3 层3 外侧','PALLET',1,3,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827785,870236199186501,870236382744645,NULL,'1-3-4-1','1 列3 层4 内侧','PALLET',1,3,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827786,870236199186501,870236382744645,NULL,'1-3-4-2','1 列3 层4 外侧','PALLET',1,3,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827787,870236199186501,870236382744645,NULL,'1-4-1-1','1 列4 层1 内侧','PALLET',1,4,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539827788,870236199186501,870236382744645,NULL,'1-4-1-2','1 列4 层1 外侧','PALLET',1,4,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831877,870236199186501,870236382744645,NULL,'1-4-2-1','1 列4 层2 内侧','PALLET',1,4,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831878,870236199186501,870236382744645,NULL,'1-4-2-2','1 列4 层2 外侧','PALLET',1,4,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831879,870236199186501,870236382744645,NULL,'1-4-3-1','1 列4 层3 内侧','PALLET',1,4,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831880,870236199186501,870236382744645,NULL,'1-4-3-2','1 列4 层3 外侧','PALLET',1,4,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831881,870236199186501,870236382744645,NULL,'1-4-4-1','1 列4 层4 内侧','PALLET',1,4,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831882,870236199186501,870236382744645,NULL,'1-4-4-2','1 列4 层4 外侧','PALLET',1,4,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539831883,870236199186501,870236382744645,NULL,'1-5-1-1','1 列5 层1 内侧','PALLET',1,5,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835973,870236199186501,870236382744645,NULL,'1-5-1-2','1 列5 层1 外侧','PALLET',1,5,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835974,870236199186501,870236382744645,NULL,'1-5-2-1','1 列5 层2 内侧','PALLET',1,5,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835975,870236199186501,870236382744645,NULL,'1-5-2-2','1 列5 层2 外侧','PALLET',1,5,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835976,870236199186501,870236382744645,NULL,'1-5-3-1','1 列5 层3 内侧','PALLET',1,5,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835977,870236199186501,870236382744645,NULL,'1-5-3-2','1 列5 层3 外侧','PALLET',1,5,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835978,870236199186501,870236382744645,NULL,'1-5-4-1','1 列5 层4 内侧','PALLET',1,5,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835979,870236199186501,870236382744645,NULL,'1-5-4-2','1 列5 层4 外侧','PALLET',1,5,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835980,870236199186501,870236506947653,NULL,'2-1-1-1','2 列1 层1 内侧','PALLET',2,1,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539835981,870236199186501,870236506947653,NULL,'2-1-1-2','2 列1 层1 外侧','PALLET',2,1,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840069,870236199186501,870236506947653,NULL,'2-1-2-1','2 列1 层2 内侧','PALLET',2,1,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840070,870236199186501,870236506947653,NULL,'2-1-2-2','2 列1 层2 外侧','PALLET',2,1,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840071,870236199186501,870236506947653,NULL,'2-1-3-1','2 列1 层3 内侧','PALLET',2,1,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840072,870236199186501,870236506947653,NULL,'2-1-3-2','2 列1 层3 外侧','PALLET',2,1,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840073,870236199186501,870236506947653,NULL,'2-1-4-1','2 列1 层4 内侧','PALLET',2,1,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840074,870236199186501,870236506947653,NULL,'2-1-4-2','2 列1 层4 外侧','PALLET',2,1,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840075,870236199186501,870236506947653,NULL,'2-2-1-1','2 列2 层1 内侧','PALLET',2,2,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840076,870236199186501,870236506947653,NULL,'2-2-1-2','2 列2 层1 外侧','PALLET',2,2,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840077,870236199186501,870236506947653,NULL,'2-2-2-1','2 列2 层2 内侧','PALLET',2,2,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840078,870236199186501,870236506947653,NULL,'2-2-2-2','2 列2 层2 外侧','PALLET',2,2,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840079,870236199186501,870236506947653,NULL,'2-2-3-1','2 列2 层3 内侧','PALLET',2,2,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840080,870236199186501,870236506947653,NULL,'2-2-3-2','2 列2 层3 外侧','PALLET',2,2,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840081,870236199186501,870236506947653,NULL,'2-2-4-1','2 列2 层4 内侧','PALLET',2,2,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539840082,870236199186501,870236506947653,NULL,'2-2-4-2','2 列2 层4 外侧','PALLET',2,2,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844165,870236199186501,870236506947653,NULL,'2-3-1-1','2 列3 层1 内侧','PALLET',2,3,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844166,870236199186501,870236506947653,NULL,'2-3-1-2','2 列3 层1 外侧','PALLET',2,3,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844167,870236199186501,870236506947653,NULL,'2-3-2-1','2 列3 层2 内侧','PALLET',2,3,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844168,870236199186501,870236506947653,NULL,'2-3-2-2','2 列3 层2 外侧','PALLET',2,3,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844169,870236199186501,870236506947653,NULL,'2-3-3-1','2 列3 层3 内侧','PALLET',2,3,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844170,870236199186501,870236506947653,NULL,'2-3-3-2','2 列3 层3 外侧','PALLET',2,3,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844171,870236199186501,870236506947653,NULL,'2-3-4-1','2 列3 层4 内侧','PALLET',2,3,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844172,870236199186501,870236506947653,NULL,'2-3-4-2','2 列3 层4 外侧','PALLET',2,3,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539844173,870236199186501,870236506947653,NULL,'2-4-1-1','2 列4 层1 内侧','PALLET',2,4,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848261,870236199186501,870236506947653,NULL,'2-4-1-2','2 列4 层1 外侧','PALLET',2,4,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848262,870236199186501,870236506947653,NULL,'2-4-2-1','2 列4 层2 内侧','PALLET',2,4,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848263,870236199186501,870236506947653,NULL,'2-4-2-2','2 列4 层2 外侧','PALLET',2,4,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848264,870236199186501,870236506947653,NULL,'2-4-3-1','2 列4 层3 内侧','PALLET',2,4,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848265,870236199186501,870236506947653,NULL,'2-4-3-2','2 列4 层3 外侧','PALLET',2,4,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848266,870236199186501,870236506947653,NULL,'2-4-4-1','2 列4 层4 内侧','PALLET',2,4,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848267,870236199186501,870236506947653,NULL,'2-4-4-2','2 列4 层4 外侧','PALLET',2,4,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539848268,870236199186501,870236506947653,NULL,'2-5-1-1','2 列5 层1 内侧','PALLET',2,5,1,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852357,870236199186501,870236506947653,NULL,'2-5-1-2','2 列5 层1 外侧','PALLET',2,5,1,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852358,870236199186501,870236506947653,NULL,'2-5-2-1','2 列5 层2 内侧','PALLET',2,5,2,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852359,870236199186501,870236506947653,NULL,'2-5-2-2','2 列5 层2 外侧','PALLET',2,5,2,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852360,870236199186501,870236506947653,NULL,'2-5-3-1','2 列5 层3 内侧','PALLET',2,5,3,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852361,870236199186501,870236506947653,NULL,'2-5-3-2','2 列5 层3 外侧','PALLET',2,5,3,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852362,870236199186501,870236506947653,NULL,'2-5-4-1','2 列5 层4 内侧','PALLET',2,5,4,1,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(870237539852363,870236199186501,870236506947653,NULL,'2-5-4-2','2 列5 层4 外侧','PALLET',2,5,4,2,'1',2000.000,8.000,'AVAILABLE','','2026-11-14 11:05:39',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742180933,871988214767685,871988313030725,NULL,'1-1-1','1 列1 层1','PALLET',1,1,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742197317,871988214767685,871988313030725,NULL,'1-1-2','1 列1 层2','PALLET',1,1,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742197318,871988214767685,871988313030725,NULL,'1-1-3','1 列1 层3','PALLET',1,1,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201413,871988214767685,871988313030725,NULL,'1-1-4','1 列1 层4','PALLET',1,1,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201414,871988214767685,871988313030725,NULL,'1-2-1','1 列2 层1','PALLET',1,2,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201415,871988214767685,871988313030725,NULL,'1-2-2','1 列2 层2','PALLET',1,2,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201416,871988214767685,871988313030725,NULL,'1-2-3','1 列2 层3','PALLET',1,2,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201417,871988214767685,871988313030725,NULL,'1-2-4','1 列2 层4','PALLET',1,2,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201418,871988214767685,871988313030725,NULL,'1-3-1','1 列3 层1','PALLET',1,3,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201419,871988214767685,871988313030725,NULL,'1-3-2','1 列3 层2','PALLET',1,3,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742201420,871988214767685,871988313030725,NULL,'1-3-3','1 列3 层3','PALLET',1,3,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205509,871988214767685,871988313030725,NULL,'1-3-4','1 列3 层4','PALLET',1,3,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205510,871988214767685,871988313030725,NULL,'1-4-1','1 列4 层1','PALLET',1,4,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205511,871988214767685,871988313030725,NULL,'1-4-2','1 列4 层2','PALLET',1,4,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205512,871988214767685,871988313030725,NULL,'1-4-3','1 列4 层3','PALLET',1,4,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205513,871988214767685,871988313030725,NULL,'1-4-4','1 列4 层4','PALLET',1,4,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205514,871988214767685,871988313030725,NULL,'1-5-1','1 列5 层1','PALLET',1,5,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205515,871988214767685,871988313030725,NULL,'1-5-2','1 列5 层2','PALLET',1,5,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742205516,871988214767685,871988313030725,NULL,'1-5-3','1 列5 层3','PALLET',1,5,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209605,871988214767685,871988313030725,NULL,'1-5-4','1 列5 层4','PALLET',1,5,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209606,871988214767685,871988411539525,NULL,'2-1-1','2 列1 层1','PALLET',2,1,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209607,871988214767685,871988411539525,NULL,'2-1-2','2 列1 层2','PALLET',2,1,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209608,871988214767685,871988411539525,NULL,'2-1-3','2 列1 层3','PALLET',2,1,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209609,871988214767685,871988411539525,NULL,'2-1-4','2 列1 层4','PALLET',2,1,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209610,871988214767685,871988411539525,NULL,'2-2-1','2 列2 层1','PALLET',2,2,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209611,871988214767685,871988411539525,NULL,'2-2-2','2 列2 层2','PALLET',2,2,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742209612,871988214767685,871988411539525,NULL,'2-2-3','2 列2 层3','PALLET',2,2,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213701,871988214767685,871988411539525,NULL,'2-2-4','2 列2 层4','PALLET',2,2,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213702,871988214767685,871988411539525,NULL,'2-3-1','2 列3 层1','PALLET',2,3,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213703,871988214767685,871988411539525,NULL,'2-3-2','2 列3 层2','PALLET',2,3,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213704,871988214767685,871988411539525,NULL,'2-3-3','2 列3 层3','PALLET',2,3,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213705,871988214767685,871988411539525,NULL,'2-3-4','2 列3 层4','PALLET',2,3,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213706,871988214767685,871988411539525,NULL,'2-4-1','2 列4 层1','PALLET',2,4,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742213707,871988214767685,871988411539525,NULL,'2-4-2','2 列4 层2','PALLET',2,4,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217797,871988214767685,871988411539525,NULL,'2-4-3','2 列4 层3','PALLET',2,4,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217798,871988214767685,871988411539525,NULL,'2-4-4','2 列4 层4','PALLET',2,4,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217799,871988214767685,871988411539525,NULL,'2-5-1','2 列5 层1','PALLET',2,5,1,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217800,871988214767685,871988411539525,NULL,'2-5-2','2 列5 层2','PALLET',2,5,2,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217801,871988214767685,871988411539525,NULL,'2-5-3','2 列5 层3','PALLET',2,5,3,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL),(871988742217802,871988214767685,871988411539525,NULL,'2-5-4','2 列5 层4','PALLET',2,5,4,1,'2',NULL,NULL,'AVAILABLE','','2026-11-19 09:51:19',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_location_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_location_reservation`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_location_reservation` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `location_id` bigint NOT NULL COMMENT '库位ID',
  `task_id` bigint NOT NULL COMMENT '占用任务ID',
  `task_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '任务号(冗余,便于排查)',
  `reserve_type` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '占用类型:Inbound(入库目标位)/Outbound(出库源位)/Move(移库)/Count(盘点冻结)',
  `reserved_qty` decimal(18,4) NOT NULL COMMENT '预占数量(出库=预占件数,入库=占用容量)',
  `status` tinyint NOT NULL COMMENT '状态:0预占 1已消耗(任务完成) 2已释放(取消) 3已过期',
  `expire_time` datetime DEFAULT NULL COMMENT '预占过期时间,超时由定时任务释放',
  `released_time` datetime DEFAULT NULL COMMENT '实际释放时间',
  `created_by` bigint DEFAULT NULL COMMENT '创建人ID',
  `created_time` datetime NOT NULL COMMENT '创建时间',
  `updated_time` datetime NOT NULL COMMENT '更新时间',
  `remark` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_loc_task` (`location_id`,`task_id`) USING BTREE,
  KEY `idx_task` (`task_id`) USING BTREE,
  KEY `idx_status_expire` (`status`,`expire_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS库位预占用表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_location_reservation`
--

/*!40000 ALTER TABLE `wms_location_reservation` DISABLE KEYS */;
INSERT IGNORE INTO `wms_location_reservation` VALUES (876256961310789,870236199186501,870237539819591,876256961282117,'RW-20261201-0003','Inbound',10.0000,3,'2026-12-04 11:18:44','2026-12-05 09:00:00',1300000000101,'2026-12-01 11:18:44','2026-12-01 11:18:44','上架确认库位设备任务：SJ-20261201-0002 / 库位 1-1-3-1'),(876259289071685,870236199186501,870237539823690,876259288993861,'RW-20261201-0004','Outbound',13.0000,3,'2026-12-04 11:28:13','2026-12-05 09:00:00',1300000000101,'2026-12-01 11:28:13','2026-12-01 11:28:13','波次出库任务，库位 870237539823690 托盘 1-2-4-1'),(876259289194565,870236199186501,870237539840074,876259289129029,'RW-20261201-0006','Outbound',100.0000,3,'2026-12-04 11:28:13','2026-12-05 09:00:00',1300000000101,'2026-12-01 11:28:13','2026-12-01 11:28:13','波次出库任务，库位 870237539840074 托盘 2-1-4-2'),(876588029141061,870236199186501,870237539819593,876588028874821,'RW-20261202-0001','Inbound',40.0000,3,'2026-12-05 09:45:51','2026-12-07 20:00:00',1300000000101,'2026-12-02 09:45:51','2026-12-02 09:45:51','上架确认库位设备任务：SJ-20261202-0001 / 库位 1-1-4-1'),(878743125880901,870236199186501,870237539823690,878743125286981,'RW-20261208-0001','Outbound',0.0000,3,'2026-12-11 11:54:58','2026-12-11 12:00:00',1300000000101,'2026-12-08 11:54:58','2026-12-08 11:54:58',''),(879758577385541,870236199186501,870237539815493,879758576627781,'RW-20261211-0001','Outbound',93.0000,3,'2026-12-14 08:46:51','2026-12-18 14:00:00',1300000000101,'2026-12-11 08:46:51','2026-12-11 08:46:51','波次出库任务，库位 870237539815493 托盘 1-1-1-2'),(879764500471877,870236199186501,870237539819590,879764500258885,'RW-20261211-0002','Inbound',10.0000,3,'2026-12-14 09:10:57','2026-12-18 14:00:00',1300000000101,'2026-12-11 09:10:57','2026-12-11 09:10:57','上架确认库位设备任务：SJ-AI-TEST-001 / 库位 1-1-2-2');
/*!40000 ALTER TABLE `wms_location_reservation` ENABLE KEYS */;

--
-- Table structure for table `wms_merchant`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_merchant` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '单位名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '单位编码',
  `type` int NOT NULL COMMENT '单位类型：1供应商 2客户 3供应商及客户',
  `contact_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '联系人T',
  `contact_phone` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '联系电话',
  `address` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '详细地址',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_merchant_C` (`code`) USING BTREE,
  KEY `index_wms_merchant_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS往来单位表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_merchant`
--

/*!40000 ALTER TABLE `wms_merchant` DISABLE KEYS */;
INSERT IGNORE INTO `wms_merchant` VALUES (870292308566085,'腾讯','腾讯',1,'','','深圳',100,'',1,'2026-11-14 14:48:30',NULL,1300000000101,'超级管理员',NULL,NULL),(870292363206725,'阿里巴巴','alibaba',1,'','','杭州',100,'',1,'2026-11-14 14:48:44',NULL,1300000000101,'超级管理员',NULL,NULL),(879443931803717,'AI重测供应商已修改','AI-MERCHANT-RETEST-01',1,'AI联系人已修改','13800000001','AI测试地址',100,'AI往来单位修改通过',1,'2026-12-10 11:26:33','2026-12-10 11:27:39',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879484168941637,'AI原生供应商01已修改','AI-NATIVE-MERCHANT-01',1,'王五','13800000001','AI测试地址',100,'AI原生往来单位修改测试',1,'2026-12-10 14:10:17','2026-12-10 14:13:04',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_merchant` ENABLE KEYS */;

--
-- Table structure for table `wms_movement_order`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_movement_order` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '操作单号',
  `type` int NOT NULL COMMENT '操作类型：1移库 2调拨 3冻结 4解冻 5损益调整',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `status` int NOT NULL COMMENT '状态：1待执行 2待审核 9已完成 0已取消',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '操作说明',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_movement_order_N` (`order_no`) USING BTREE,
  KEY `index_wms_movement_order_D` (`is_delete`) USING BTREE,
  KEY `index_wms_movement_order_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_movement_order_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS库存操作单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_movement_order`
--

/*!40000 ALTER TABLE `wms_movement_order` DISABLE KEYS */;
INSERT IGNORE INTO `wms_movement_order` VALUES (876673712242757,'KZ-20261202-0001',3,870236199186501,9,'',0,NULL,'2026-12-02 15:34:30',NULL,1300000000101,'超级管理员',NULL,NULL),(879211673219141,'',1,870236199186501,9,'AI矩阵测试改',1,NULL,'2026-12-09 19:41:29','2026-12-09 19:41:30',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211789602885,'KZ-20261209-0002',1,870236199186501,2,'AI矩阵测试',1,NULL,'2026-12-09 19:41:58',NULL,1300000000101,'超级管理员',NULL,NULL),(879211933052997,'YK-AI-96816549',1,870236199186501,9,'AI移库修改测试',0,NULL,'2026-12-09 19:42:33','2026-12-10 17:14:39',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_movement_order` ENABLE KEYS */;

--
-- Table structure for table `wms_movement_order_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_movement_order_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_id` bigint NOT NULL COMMENT '操作单Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `location_id` bigint NOT NULL COMMENT '库位Id',
  `target_location_id` bigint DEFAULT NULL COMMENT '目标库位Id',
  `qty` decimal(18,4) NOT NULL COMMENT '数量',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_movement_order_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS库存操作单明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_movement_order_detail`
--

/*!40000 ALTER TABLE `wms_movement_order_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_movement_order_detail` VALUES (876673712357445,876673712242757,870237067264069,'','',0,NULL,5.0000,'','2026-12-02 15:34:30',NULL,1300000000101,'超级管理员',NULL,NULL),(879211673272389,879211673219141,870237067264069,'','2-1-4-2',870237539819589,870237539799109,90.0000,'','2026-12-09 19:41:29',NULL,1300000000101,'超级管理员',NULL,NULL),(879211673292869,879211673219141,870300412358725,'','2-1-4-2',870237539819589,870237539799109,110.0000,'','2026-12-09 19:41:29',NULL,1300000000101,'超级管理员',NULL,NULL),(879211673301061,879211673219141,870291861184581,'','2-1-4-2',870237539819589,870237539799109,10.0000,'','2026-12-09 19:41:29',NULL,1300000000101,'超级管理员',NULL,NULL),(879211673301062,879211673219141,870291518697541,'','2-1-4-2',870237539819589,870237539799109,10.0000,'','2026-12-09 19:41:29',NULL,1300000000101,'超级管理员',NULL,NULL),(879211789615173,879211789602885,870237067264069,'','2-1-4-2',870237539819589,870237539799109,90.0000,'','2026-12-09 19:41:58',NULL,1300000000101,'超级管理员',NULL,NULL),(879211789615174,879211789602885,870300412358725,'','2-1-4-2',870237539819589,870237539799109,110.0000,'','2026-12-09 19:41:58',NULL,1300000000101,'超级管理员',NULL,NULL),(879211789619269,879211789602885,870291861184581,'','2-1-4-2',870237539819589,870237539799109,10.0000,'','2026-12-09 19:41:58',NULL,1300000000101,'超级管理员',NULL,NULL),(879211789619270,879211789602885,870291518697541,'','2-1-4-2',870237539819589,870237539799109,10.0000,'','2026-12-09 19:41:58',NULL,1300000000101,'超级管理员',NULL,NULL),(879211933069381,879211933052997,870237067264069,'','2-1-4-2',870237539819589,870237539799109,90.0000,'','2026-12-09 19:42:33',NULL,1300000000101,'超级管理员',NULL,NULL),(879211933073477,879211933052997,870300412358725,'','2-1-4-2',870237539819589,870237539799109,110.0000,'','2026-12-09 19:42:33',NULL,1300000000101,'超级管理员',NULL,NULL),(879211933073478,879211933052997,870291861184581,'','2-1-4-2',870237539819589,870237539799109,10.0000,'','2026-12-09 19:42:33',NULL,1300000000101,'超级管理员',NULL,NULL),(879211933077573,879211933052997,870291518697541,'','2-1-4-2',870237539819589,870237539799109,10.0000,'','2026-12-09 19:42:33',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_movement_order_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_outbound_order`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_outbound_order` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '出库订单',
  `reserve_id` bigint DEFAULT NULL COMMENT '来源预约单Id',
  `reserve_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源预约单号',
  `type` int NOT NULL COMMENT '出库类型：1销售出库 2退货出库 3调拨出库 4领料出库 5其他出库',
  `merchant_id` bigint DEFAULT NULL COMMENT '收货方Id',
  `merchant_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '收货方名称T',
  `address` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '收货地址',
  `warehouse_id` bigint NOT NULL COMMENT '出库仓库Id',
  `wave_id` bigint DEFAULT NULL COMMENT '所属波次Id',
  `status` int NOT NULL COMMENT '状态：1待审核 2已审核 3已加波次 4拣货中 5待复核 6出库任务已创建 9已出库 0已作废',
  `priority` int NOT NULL COMMENT '优先级：1高 2中 3低',
  `plan_time` datetime DEFAULT NULL COMMENT '计划出库时间',
  `ship_time` datetime DEFAULT NULL COMMENT '实际出库时间',
  `cancel_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '作废原因',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  `ai_carrier_code` varchar(64) DEFAULT NULL COMMENT 'AI 模拟数据：承运商编码，20261207',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_outbound_order_N` (`order_no`) USING BTREE,
  KEY `index_wms_outbound_order_D` (`is_delete`) USING BTREE,
  KEY `index_wms_outbound_order_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_outbound_order_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS出库订单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_outbound_order`
--

/*!40000 ALTER TABLE `wms_outbound_order` DISABLE KEYS */;
INSERT IGNORE INTO `wms_outbound_order` VALUES (876248387973189,'CK-20261201-0001',NULL,'',1,870292363206725,'阿里巴巴','杭州',870236199186501,876248497561669,9,2,NULL,'2026-12-01 11:34:39','','',0,NULL,'2026-12-01 10:43:51',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876248855318597,'CK-20261201-0002',NULL,'',1,NULL,'','',870236199186501,876248887148613,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 10:45:45',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876252234031173,'CK-20261201-0003',NULL,'',1,NULL,'','',870236199186501,876248887148613,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 10:59:30',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876252666302533,'CK-20261201-0004',NULL,'',1,NULL,'','',870236199186501,876248887148613,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:01:16',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876252952842309,'CK-20261201-0005',NULL,'',1,NULL,'','',870236199186501,NULL,0,2,NULL,NULL,'不好','',0,NULL,'2026-12-01 11:02:26',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876253147562053,'CK-20261201-0006',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876253428133957,6,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:03:13',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876253282533445,'CK-20261201-0007',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876253428133957,6,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:03:46',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876253408047173,'CK-20261201-0008',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876586932731973,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:04:17',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876254025146437,'CK-20261201-0009',NULL,'',1,NULL,'','',870236199186501,876248887148613,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:06:47',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876586905960517,'CK-20261202-0001',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876586932731973,3,2,NULL,NULL,'','',0,NULL,'2026-12-02 09:41:17',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(876587367104581,'CK-20261202-0002',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876586932731973,3,2,NULL,NULL,'','',0,NULL,'2026-12-02 09:43:10',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(879210603958341,'CK-20261209-0001',NULL,'',1,NULL,'AI矩阵测试','',870236199186501,NULL,1,2,NULL,NULL,'','',0,NULL,'2026-12-09 19:37:08','2026-12-09 19:37:09',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL),(879211235344453,'CK-20261209-0002',NULL,'',1,NULL,'AI矩阵测试','',870236199186501,NULL,1,2,NULL,NULL,'','',0,NULL,'2026-12-09 19:39:43','2026-12-09 19:39:43',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL),(879211670458437,'CK-20261209-0003',NULL,'',1,NULL,'AI矩阵测试','',870236199186501,NULL,1,2,NULL,NULL,'','',0,NULL,'2026-12-09 19:41:29','2026-12-09 19:41:29',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL),(879211787198533,'CK-20261209-0004',NULL,'',1,NULL,'AI矩阵测试','',870236199186501,NULL,1,2,NULL,NULL,'','',0,NULL,'2026-12-09 19:41:57','2026-12-09 19:41:57',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL),(879211930312773,'CK-20261209-0005',NULL,'',1,NULL,'AI矩阵测试','',870236199186501,NULL,1,2,NULL,NULL,'','',0,NULL,'2026-12-09 19:42:32','2026-12-09 19:42:32',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL),(879522177445957,'CK-20261210-0001',NULL,'',1,NULL,'AI测试客户','',870236199186501,NULL,1,2,NULL,NULL,'','AI原生表单修改测试',0,NULL,'2026-12-10 16:44:56','2026-12-10 16:54:24',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL),(990000000000601,'AI-ORD-001',NULL,'',1,NULL,'AI模拟客户','AI模拟地址',870236199186501,879168791658565,6,2,NULL,NULL,'','AI-SEED-20261207',0,NULL,'2026-12-07 19:56:58','2026-12-09 16:46:59',NULL,NULL,NULL,NULL,'AI-CARRIER-SF'),(990000000000602,'AI-ORD-002',NULL,'',1,NULL,'AI模拟客户','AI模拟地址',870236199186501,879168791658565,6,2,NULL,NULL,'','AI-SEED-20261207',0,NULL,'2026-12-07 19:56:58','2026-12-09 16:46:59',NULL,NULL,NULL,NULL,'AI-CARRIER-JD'),(990000000000603,'AI-ORD-003',NULL,'',1,NULL,'AI模拟客户','AI模拟地址',870236199186501,879168791658565,6,2,NULL,NULL,'','AI-SEED-20261207',0,NULL,'2026-12-07 19:56:58','2026-12-09 16:46:59',NULL,NULL,NULL,NULL,'AI-CARRIER-EMS'),(990000000000861,'AI-DLY-001',NULL,'',1,NULL,'AI延迟客户','AI地址',870236199186501,NULL,9,1,'2026-12-04 19:56:58','2026-12-06 19:56:58','','AI-SEED-20261207',0,NULL,'2026-12-03 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL,'AI-CARRIER-SF'),(990000000000862,'AI-DLY-002',NULL,'',1,NULL,'AI延迟客户','AI地址',870236199186501,NULL,9,2,'2026-12-05 19:56:58','2026-12-06 13:56:58','','AI-SEED-20261207',0,NULL,'2026-12-04 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL,'AI-CARRIER-JD');
/*!40000 ALTER TABLE `wms_outbound_order` ENABLE KEYS */;

--
-- Table structure for table `wms_outbound_order_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_outbound_order_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '出库订单',
  `reserve_id` bigint DEFAULT NULL COMMENT '来源预约单Id',
  `reserve_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '来源预约单号',
  `type` int NOT NULL COMMENT '出库类型：1销售出库 2退货出库 3调拨出库 4领料出库 5其他出库',
  `merchant_id` bigint DEFAULT NULL COMMENT '收货方Id',
  `merchant_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '收货方名称T',
  `address` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '收货地址',
  `warehouse_id` bigint NOT NULL COMMENT '出库仓库Id',
  `wave_id` bigint DEFAULT NULL COMMENT '所属波次Id',
  `status` int NOT NULL COMMENT '状态：1待审核 2已审核 3已加波次 4拣货中 5待复核 6出库任务已创建 9已出库 0已作废',
  `priority` int NOT NULL COMMENT '优先级：1高 2中 3低',
  `plan_time` datetime DEFAULT NULL COMMENT '计划出库时间',
  `ship_time` datetime DEFAULT NULL COMMENT '实际出库时间',
  `cancel_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '作废原因',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_outbound_order_bak_20261207`
--

/*!40000 ALTER TABLE `wms_outbound_order_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_outbound_order_bak_20261207` VALUES (876248387973189,'CK-20261201-0001',NULL,'',1,870292363206725,'阿里巴巴','杭州',870236199186501,876248497561669,9,2,NULL,'2026-12-01 11:34:39','','',0,NULL,'2026-12-01 10:43:51',NULL,1300000000101,'超级管理员',NULL,NULL),(876248855318597,'CK-20261201-0002',NULL,'',1,NULL,'','',870236199186501,876248887148613,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 10:45:45',NULL,1300000000101,'超级管理员',NULL,NULL),(876252234031173,'CK-20261201-0003',NULL,'',1,NULL,'','',870236199186501,876248887148613,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 10:59:30',NULL,1300000000101,'超级管理员',NULL,NULL),(876252666302533,'CK-20261201-0004',NULL,'',1,NULL,'','',870236199186501,876248887148613,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:01:16',NULL,1300000000101,'超级管理员',NULL,NULL),(876252952842309,'CK-20261201-0005',NULL,'',1,NULL,'','',870236199186501,NULL,0,2,NULL,NULL,'不好','',0,NULL,'2026-12-01 11:02:26',NULL,1300000000101,'超级管理员',NULL,NULL),(876253147562053,'CK-20261201-0006',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876253428133957,6,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:03:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876253282533445,'CK-20261201-0007',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876253428133957,6,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:03:46',NULL,1300000000101,'超级管理员',NULL,NULL),(876253408047173,'CK-20261201-0008',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876586932731973,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:04:17',NULL,1300000000101,'超级管理员',NULL,NULL),(876254025146437,'CK-20261201-0009',NULL,'',1,NULL,'','',870236199186501,876248887148613,3,2,NULL,NULL,'','',0,NULL,'2026-12-01 11:06:47',NULL,1300000000101,'超级管理员',NULL,NULL),(876586905960517,'CK-20261202-0001',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876586932731973,3,2,NULL,NULL,'','',0,NULL,'2026-12-02 09:41:17',NULL,1300000000101,'超级管理员',NULL,NULL),(876587367104581,'CK-20261202-0002',NULL,'',1,870292308566085,'腾讯','深圳',870236199186501,876586932731973,3,2,NULL,NULL,'','',0,NULL,'2026-12-02 09:43:10',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_outbound_order_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_outbound_order_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_outbound_order_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_id` bigint NOT NULL COMMENT '出库订单Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `expect_qty` decimal(18,4) NOT NULL COMMENT '应收数量',
  `picked_qty` decimal(18,4) NOT NULL COMMENT '已拣数量',
  `recheck_qty` decimal(18,4) NOT NULL COMMENT '已复核数量',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_outbound_order_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS出库订单明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_outbound_order_detail`
--

/*!40000 ALTER TABLE `wms_outbound_order_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_outbound_order_detail` VALUES (876248388005957,876248387973189,870237067264069,10.0000,10.0000,10.0000,'','','2026-12-01 10:43:51','2026-12-01 11:34:39',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248855334981,876248855318597,870237067264069,90.0000,0.0000,0.0000,'','','2026-12-01 10:45:45',NULL,1300000000101,'超级管理员',NULL,NULL),(876252234088517,876252234031173,870291518697541,1.0000,0.0000,0.0000,'','','2026-12-01 10:59:30',NULL,1300000000101,'超级管理员',NULL,NULL),(876252666314821,876252666302533,870300412358725,1.0000,0.0000,0.0000,'','','2026-12-01 11:01:16',NULL,1300000000101,'超级管理员',NULL,NULL),(876252952858693,876252952842309,870291518697541,1.0000,0.0000,0.0000,'','','2026-12-01 11:02:26',NULL,1300000000101,'超级管理员',NULL,NULL),(876253147578437,876253147562053,870291518697541,8.0000,0.0000,0.0000,'','','2026-12-01 11:03:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876253147578438,876253147562053,870291861184581,15.0000,0.0000,0.0000,'','','2026-12-01 11:03:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876253282549829,876253282533445,870300412358725,110.0000,0.0000,0.0000,'','','2026-12-01 11:03:46',NULL,1300000000101,'超级管理员',NULL,NULL),(876253408067653,876253408047173,870291518697541,10.0000,0.0000,0.0000,'','','2026-12-01 11:04:17',NULL,1300000000101,'超级管理员',NULL,NULL),(876254025158725,876254025146437,870291861184581,20.0000,0.0000,0.0000,'','','2026-12-01 11:06:47',NULL,1300000000101,'超级管理员',NULL,NULL),(876586906009669,876586905960517,870237067264069,20.0000,0.0000,0.0000,'','','2026-12-02 09:41:17',NULL,1300000000101,'超级管理员',NULL,NULL),(876587367141445,876587367104581,870291518697541,1.0000,0.0000,0.0000,'','','2026-12-02 09:43:10',NULL,1300000000101,'超级管理员',NULL,NULL),(879210604765253,879210603958341,870291861184581,1.0000,0.0000,0.0000,'','','2026-12-09 19:37:09',NULL,1300000000101,'超级管理员',NULL,NULL),(879211235913797,879211235344453,870291861184581,1.0000,0.0000,0.0000,'','','2026-12-09 19:39:43',NULL,1300000000101,'超级管理员',NULL,NULL),(879211670900805,879211670458437,870291861184581,1.0000,0.0000,0.0000,'','','2026-12-09 19:41:29',NULL,1300000000101,'超级管理员',NULL,NULL),(879211787616325,879211787198533,870291861184581,1.0000,0.0000,0.0000,'','','2026-12-09 19:41:57',NULL,1300000000101,'超级管理员',NULL,NULL),(879211930751045,879211930312773,870291861184581,1.0000,0.0000,0.0000,'','','2026-12-09 19:42:32',NULL,1300000000101,'超级管理员',NULL,NULL),(879524501704773,879522177445957,990000000000201,30.0000,0.0000,0.0000,'','','2026-12-10 16:54:24',NULL,1300000000101,'超级管理员',NULL,NULL),(990000000000701,990000000000601,990000000000201,10.0000,0.0000,0.0000,'AI-BATCH-01','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000702,990000000000601,990000000000202,11.0000,0.0000,0.0000,'AI-BATCH-02','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000703,990000000000602,990000000000202,15.0000,0.0000,0.0000,'AI-BATCH-02','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000704,990000000000602,990000000000203,16.0000,0.0000,0.0000,'AI-BATCH-03','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000705,990000000000603,990000000000203,20.0000,0.0000,0.0000,'AI-BATCH-03','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL),(990000000000706,990000000000603,990000000000201,21.0000,0.0000,0.0000,'AI-BATCH-01','AI-SEED-20261207','2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_outbound_order_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_outbound_order_detail_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_outbound_order_detail_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_id` bigint NOT NULL COMMENT '出库订单Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `expect_qty` decimal(18,4) NOT NULL COMMENT '应收数量',
  `picked_qty` decimal(18,4) NOT NULL COMMENT '已拣数量',
  `recheck_qty` decimal(18,4) NOT NULL COMMENT '已复核数量',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_outbound_order_detail_bak_20261207`
--

/*!40000 ALTER TABLE `wms_outbound_order_detail_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_outbound_order_detail_bak_20261207` VALUES (876248388005957,876248387973189,870237067264069,10.0000,10.0000,10.0000,'','','2026-12-01 10:43:51','2026-12-01 11:34:39',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248855334981,876248855318597,870237067264069,90.0000,0.0000,0.0000,'','','2026-12-01 10:45:45',NULL,1300000000101,'超级管理员',NULL,NULL),(876252234088517,876252234031173,870291518697541,1.0000,0.0000,0.0000,'','','2026-12-01 10:59:30',NULL,1300000000101,'超级管理员',NULL,NULL),(876252666314821,876252666302533,870300412358725,1.0000,0.0000,0.0000,'','','2026-12-01 11:01:16',NULL,1300000000101,'超级管理员',NULL,NULL),(876252952858693,876252952842309,870291518697541,1.0000,0.0000,0.0000,'','','2026-12-01 11:02:26',NULL,1300000000101,'超级管理员',NULL,NULL),(876253147578437,876253147562053,870291518697541,8.0000,0.0000,0.0000,'','','2026-12-01 11:03:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876253147578438,876253147562053,870291861184581,15.0000,0.0000,0.0000,'','','2026-12-01 11:03:13',NULL,1300000000101,'超级管理员',NULL,NULL),(876253282549829,876253282533445,870300412358725,110.0000,0.0000,0.0000,'','','2026-12-01 11:03:46',NULL,1300000000101,'超级管理员',NULL,NULL),(876253408067653,876253408047173,870291518697541,10.0000,0.0000,0.0000,'','','2026-12-01 11:04:17',NULL,1300000000101,'超级管理员',NULL,NULL),(876254025158725,876254025146437,870291861184581,20.0000,0.0000,0.0000,'','','2026-12-01 11:06:47',NULL,1300000000101,'超级管理员',NULL,NULL),(876586906009669,876586905960517,870237067264069,20.0000,0.0000,0.0000,'','','2026-12-02 09:41:17',NULL,1300000000101,'超级管理员',NULL,NULL),(876587367141445,876587367104581,870291518697541,1.0000,0.0000,0.0000,'','','2026-12-02 09:43:10',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_outbound_order_detail_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_outbound_reserve`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_outbound_reserve` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '预约单号',
  `type` int NOT NULL COMMENT '出库类型：1销售出库 2退货出库 3调拨出库 4领料出库 5其他出库',
  `merchant_id` bigint DEFAULT NULL COMMENT '收货方Id',
  `merchant_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '收货方名称T',
  `source_order_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '关联单据号T',
  `address` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '收货地址',
  `plan_time` datetime DEFAULT NULL COMMENT '计划出库时间',
  `warehouse_id` bigint NOT NULL COMMENT '出库仓库Id',
  `priority` int NOT NULL COMMENT '优先级：1高 2中 3低',
  `status` int NOT NULL COMMENT '状态：1待审核 2已通过 3已驳回 4已转订单 5已取消',
  `cancel_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '驳回或取消原因T',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_outbound_reserve_N` (`order_no`) USING BTREE,
  KEY `index_wms_outbound_reserve_D` (`is_delete`) USING BTREE,
  KEY `index_wms_outbound_reserve_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_outbound_reserve_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS出库预约单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_outbound_reserve`
--

/*!40000 ALTER TABLE `wms_outbound_reserve` DISABLE KEYS */;
INSERT IGNORE INTO `wms_outbound_reserve` VALUES (879133854556229,'CKYY-20261209-0001',1,NULL,'','','',NULL,870236199186501,2,1,'','AI验收基准数据（用于复现修改测试）',0,NULL,'2026-12-09 14:24:51',NULL,1300000000101,'超级管理员',NULL,NULL),(879210671587397,'CKYY-20261209-0002',1,NULL,'','','',NULL,870236199186501,2,1,'','',1,NULL,'2026-12-09 19:37:25','2026-12-09 19:37:25',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211288805445,'CKYY-20261209-0003',1,NULL,'','','',NULL,870236199186501,2,1,'','',1,NULL,'2026-12-09 19:39:56','2026-12-09 19:39:56',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211718377541,'CKYY-20261209-0004',1,NULL,'','','',NULL,870236199186501,2,1,'','',1,NULL,'2026-12-09 19:41:40','2026-12-09 19:41:41',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211837653061,'CKYY-20261209-0005',1,NULL,'','','',NULL,870236199186501,2,1,'','',1,NULL,'2026-12-09 19:42:10','2026-12-09 19:42:10',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211978670149,'CKYY-20261209-0006',1,NULL,'','','',NULL,870236199186501,2,1,'','',1,NULL,'2026-12-09 19:42:44','2026-12-09 19:42:44',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_outbound_reserve` ENABLE KEYS */;

--
-- Table structure for table `wms_outbound_reserve_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_outbound_reserve_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `reserve_id` bigint NOT NULL COMMENT '预约单Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `expect_qty` decimal(18,4) NOT NULL COMMENT '预期数量',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_outbound_reserve_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS出库预约单明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_outbound_reserve_detail`
--

/*!40000 ALTER TABLE `wms_outbound_reserve_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_outbound_reserve_detail` VALUES (879133854654533,879133854556229,870237067264069,10.0000,'','','2026-12-09 14:24:51',NULL,1300000000101,'超级管理员',NULL,NULL),(879210672562245,879210671587397,870291861184581,1.0000,'','','2026-12-09 19:37:25',NULL,1300000000101,'超级管理员',NULL,NULL),(879211289190469,879211288805445,870291861184581,1.0000,'','','2026-12-09 19:39:56',NULL,1300000000101,'超级管理员',NULL,NULL),(879211718721605,879211718377541,870291861184581,1.0000,'','','2026-12-09 19:41:41',NULL,1300000000101,'超级管理员',NULL,NULL),(879211838029893,879211837653061,870291861184581,1.0000,'','','2026-12-09 19:42:10',NULL,1300000000101,'超级管理员',NULL,NULL),(879211979046981,879211978670149,870291861184581,1.0000,'','','2026-12-09 19:42:44',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_outbound_reserve_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_pick_task`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_pick_task` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '拣货任务单号',
  `outbound_order_id` bigint NOT NULL COMMENT '关联出库订单Id',
  `outbound_order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '关联出库订单号',
  `wave_id` bigint NOT NULL COMMENT '波次Id',
  `source_task_id` bigint NOT NULL DEFAULT '0' COMMENT '来源出库设备任务Id',
  `wave_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '波次',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `picker_user_id` bigint DEFAULT NULL COMMENT '拣货员Id',
  `picker_user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '拣货员姓名T',
  `status` int NOT NULL COMMENT '状态：1待拣货 2拣货中 3有异常 4短拣完成 5待出库 9已完成 0已作废',
  `abnormal_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '异常说明',
  `finish_time` datetime DEFAULT NULL COMMENT '完成时间',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_pick_task_N` (`order_no`) USING BTREE,
  KEY `index_wms_pick_task_D` (`is_delete`) USING BTREE,
  KEY `index_wms_pick_task_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_pick_task_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS拣货任务';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_pick_task`
--

/*!40000 ALTER TABLE `wms_pick_task` DISABLE KEYS */;
INSERT IGNORE INTO `wms_pick_task` VALUES (876248497279045,'JH-20261201-0001',876248387973189,'CK-20261201-0001',876248497561669,0,'BC-20261201-0001',870236199186501,1300000000101,'超级管理员',9,'','2026-12-01 11:33:34','出库订单 CK-20261201-0001 审核通过生成（待出库）',0,NULL,'2026-12-01 10:44:18','2026-12-01 11:33:34',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876248887070789,'JH-20261201-0002',876248855318597,'CK-20261201-0002',0,0,'',870236199186501,NULL,'',5,'',NULL,'出库订单 CK-20261201-0002 审核通过生成（待出库）',0,NULL,'2026-12-01 10:45:53',NULL,1300000000101,'超级管理员',NULL,NULL),(876252246573125,'JH-20261201-0003',876252234031173,'CK-20261201-0003',0,0,'',870236199186501,NULL,'',5,'',NULL,'出库订单 CK-20261201-0003 审核通过生成（待出库）',0,NULL,'2026-12-01 10:59:33',NULL,1300000000101,'超级管理员',NULL,NULL),(876252683935813,'JH-20261201-0004',876252666302533,'CK-20261201-0004',0,0,'',870236199186501,NULL,'',5,'',NULL,'出库订单 CK-20261201-0004 审核通过生成（待出库）',0,NULL,'2026-12-01 11:01:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876253428072517,'JH-20261201-0005',876253147562053,'CK-20261201-0006',0,0,'',870236199186501,NULL,'',5,'',NULL,'出库订单 CK-20261201-0006 审核通过生成（待出库）',0,NULL,'2026-12-01 11:04:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253438095429,'JH-20261201-0006',876253282533445,'CK-20261201-0007',0,0,'',870236199186501,NULL,'',5,'',NULL,'出库订单 CK-20261201-0007 审核通过生成（待出库）',0,NULL,'2026-12-01 11:04:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876258321621061,'JH-20261201-0007',876254025146437,'CK-20261201-0009',0,0,'',870236199186501,NULL,'',5,'',NULL,'出库订单 CK-20261201-0009 审核通过生成（待出库）',0,NULL,'2026-12-01 11:24:16',NULL,1300000000101,'超级管理员',NULL,NULL),(876586932486213,'JH-20261202-0001',876586905960517,'CK-20261202-0001',0,0,'',870236199186501,NULL,'',5,'',NULL,'出库订单 CK-20261202-0001 审核通过生成（待出库）',0,NULL,'2026-12-02 09:41:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876587466514501,'JH-20261202-0002',876587367104581,'CK-20261202-0002',0,0,'',870236199186501,NULL,'',5,'',NULL,'出库订单 CK-20261202-0002 审核通过生成（待出库）',0,NULL,'2026-12-02 09:43:34',NULL,1300000000101,'超级管理员',NULL,NULL),(876599364096069,'JH-20261202-0003',876253408047173,'CK-20261201-0008',0,0,'',870236199186501,NULL,'',5,'',NULL,'出库订单 CK-20261201-0008 审核通过生成（待出库）',0,NULL,'2026-12-02 10:31:59',NULL,1300000000101,'超级管理员',NULL,NULL),(879210679242821,'',876248387973189,'',0,0,'',870236199186501,NULL,'',5,'',NULL,'',1,NULL,'2026-12-09 19:37:27','2026-12-09 19:37:27',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211723276357,'JHT-AI-96816484',876248387973189,'',0,0,'',870236199186501,NULL,'',5,'',NULL,'',1,NULL,'2026-12-09 19:41:42','2026-12-09 19:41:42',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211842150469,'JHT-AI-96816514',876248387973189,'',0,0,'',870236199186501,NULL,'',5,'',NULL,'',1,NULL,'2026-12-09 19:42:11','2026-12-09 19:42:11',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211983134789,'JHT-AI-96816549',876248387973189,'',0,0,'',870236199186501,NULL,'',5,'',NULL,'',1,NULL,'2026-12-09 19:42:45','2026-12-09 19:42:45',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879525759561797,'JHT-AI-1210-01',879522177445957,'',0,0,'',870236199186501,NULL,'',5,'',NULL,'AI拣货已修改',0,NULL,'2026-12-10 16:59:31','2026-12-10 17:02:27',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_pick_task` ENABLE KEYS */;

--
-- Table structure for table `wms_pick_task_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_pick_task_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `task_id` bigint NOT NULL COMMENT '拣货任务Id',
  `outbound_order_id` bigint NOT NULL COMMENT '出库订单Id',
  `order_detail_id` bigint NOT NULL COMMENT '出库订单明细Id',
  `outbound_order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '出库订单',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `location_id` bigint NOT NULL COMMENT '拣货库位Id',
  `location_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '拣货库位编码',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `expect_qty` decimal(18,4) NOT NULL COMMENT '应拣数量',
  `actual_qty` decimal(18,4) NOT NULL COMMENT '实拣数量',
  `status` int NOT NULL COMMENT '拣货明细状态：1待拣货 9已完成',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_pick_task_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS拣货任务明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_pick_task_detail`
--

/*!40000 ALTER TABLE `wms_pick_task_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_pick_task_detail` VALUES (876248497299525,876248497279045,876248387973189,876248388005957,'CK-20261201-0001',870237067264069,'',870237539840074,'2-1-4-2','2-1-4-2',10.0000,10.0000,9,'','2026-12-01 10:44:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876248887078981,876248887070789,876248855318597,876248855334981,'CK-20261201-0002',870237067264069,'',0,'','',90.0000,0.0000,1,'','2026-12-01 10:45:53',NULL,1300000000101,'超级管理员',NULL,NULL),(876252246581317,876252246573125,876252234031173,876252234088517,'CK-20261201-0003',870291518697541,'',0,'','',1.0000,0.0000,1,'','2026-12-01 10:59:33',NULL,1300000000101,'超级管理员',NULL,NULL),(876252683939909,876252683935813,876252666302533,876252666314821,'CK-20261201-0004',870300412358725,'',0,'','',1.0000,0.0000,1,'','2026-12-01 11:01:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876253428072518,876253428072517,876253147562053,876253147578437,'CK-20261201-0006',870291518697541,'',0,'','',8.0000,0.0000,1,'','2026-12-01 11:04:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253428076613,876253428072517,876253147562053,876253147578438,'CK-20261201-0006',870291861184581,'',0,'','',15.0000,0.0000,1,'','2026-12-01 11:04:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253438103621,876253438095429,876253282533445,876253282549829,'CK-20261201-0007',870300412358725,'',0,'','',110.0000,0.0000,1,'','2026-12-01 11:04:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876258321625157,876258321621061,876254025146437,876254025158725,'CK-20261201-0009',870291861184581,'',0,'','',20.0000,0.0000,1,'','2026-12-01 11:24:16',NULL,1300000000101,'超级管理员',NULL,NULL),(876586932506693,876586932486213,876586905960517,876586906009669,'CK-20261202-0001',870237067264069,'',0,'','',20.0000,0.0000,1,'','2026-12-02 09:41:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876587466547269,876587466514501,876587367104581,876587367141445,'CK-20261202-0002',870291518697541,'',0,'','',1.0000,0.0000,1,'','2026-12-02 09:43:34',NULL,1300000000101,'超级管理员',NULL,NULL),(876599364112453,876599364096069,876253408047173,876253408067653,'CK-20261201-0008',870291518697541,'',0,'','',10.0000,0.0000,1,'','2026-12-02 10:31:59',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_pick_task_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_putaway_task`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_putaway_task` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '上架任务单号',
  `inbound_order_id` bigint NOT NULL COMMENT '入库单Id',
  `inbound_order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '入库单号',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `operator_user_id` bigint DEFAULT NULL COMMENT '执行人Id',
  `operator_user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '执行人姓名T',
  `status` int NOT NULL COMMENT '状态：1待下发 2上架中 9已完成 0已终止',
  `finish_time` datetime DEFAULT NULL COMMENT '完成时间',
  `cancel_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '终止原因',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_putaway_task_N` (`order_no`) USING BTREE,
  KEY `index_wms_putaway_task_D` (`is_delete`) USING BTREE,
  KEY `index_wms_putaway_task_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_putaway_task_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS上架任务';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_putaway_task`
--

/*!40000 ALTER TABLE `wms_putaway_task` DISABLE KEYS */;
INSERT IGNORE INTO `wms_putaway_task` VALUES (876255321292869,'SJ-20261201-0001',876255181213765,'RK-20261201-0001',870236199186501,1300000000101,'超级管理员',9,'2026-12-01 11:59:20','','',0,NULL,'2026-12-01 11:12:04',NULL,1300000000101,'超级管理员',NULL,NULL),(876256855121989,'SJ-20261201-0002',876256750321733,'RK-20261201-0003',870236199186501,1300000000101,'超级管理员',2,NULL,'','',0,NULL,'2026-12-01 11:18:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876587962097733,'SJ-20261202-0001',876587944714309,'RK-20261202-0001',870236199186501,1300000000101,'超级管理员',2,NULL,'','',0,NULL,'2026-12-02 09:45:35',NULL,1300000000101,'超级管理员',NULL,NULL),(876588828500037,'SJ-20261202-0002',876588764131397,'RK-20261202-0002',870236199186501,NULL,'',1,NULL,'','',0,NULL,'2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(879210667835461,'',876255181213765,'',870236199186501,NULL,'',1,NULL,'','',1,NULL,'2026-12-09 19:37:24','2026-12-09 19:37:24',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211716157509,'SJ-AI-96816484',876255181213765,'',870236199186501,NULL,'',1,NULL,'','',1,NULL,'2026-12-09 19:41:40','2026-12-09 19:41:40',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211835273285,'SJ-AI-96816514',876255181213765,'',870236199186501,NULL,'',1,NULL,'','',1,NULL,'2026-12-09 19:42:09','2026-12-09 19:42:09',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211976335429,'SJ-AI-96816549',876255181213765,'',870236199186501,NULL,'',1,NULL,'','',1,NULL,'2026-12-09 19:42:43','2026-12-09 19:42:44',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879512819318853,'SJ-AI-20261210-001',879509714595909,'',879415951192133,NULL,'',1,NULL,'','AI上架修改测试',0,NULL,'2026-12-10 16:06:51','2026-12-10 17:17:51',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879755517501509,'SJ-20261211-0001',879509714595909,'RK-20261210-0001',879415951192133,NULL,'',1,NULL,'','',0,NULL,'2026-12-11 08:34:24',NULL,1300000000101,'超级管理员',NULL,NULL),(879764226879557,'SJ-20261211-0002',990000000000842,'AI-RK-002',870236199186501,NULL,'',1,NULL,'','',0,NULL,'2026-12-11 09:09:50',NULL,1300000000101,'超级管理员',NULL,NULL),(990000000000931,'SJ-AI-TEST-001',876256750321733,'RK-20261201-0003',870236199186501,1300000000101,'超级管理员',2,NULL,'','AI 补充上架测试数据',0,NULL,'2026-12-11 09:05:31','2026-12-11 09:05:31',1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_putaway_task` ENABLE KEYS */;

--
-- Table structure for table `wms_putaway_task_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_putaway_task_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `task_id` bigint NOT NULL COMMENT '上架任务Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '容器编码',
  `qty` decimal(18,4) NOT NULL COMMENT '上架数量',
  `from_location_id` bigint NOT NULL COMMENT '源库位Id',
  `to_location_id` bigint DEFAULT NULL COMMENT '目标库位Id',
  `to_location_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '目标库位编码',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_putaway_task_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS上架任务明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_putaway_task_detail`
--

/*!40000 ALTER TABLE `wms_putaway_task_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_putaway_task_detail` VALUES (876255321333829,876255321292869,870300412358725,'','2-1-4-2',10.0000,0,870237539819589,'1-1-2-1','库位分配 → 1-1-2-1','2026-12-01 11:12:04','2026-12-01 11:13:53',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876255321362501,876255321292869,870291861184581,'','2-1-4-2',10.0000,0,870237539819589,'1-1-2-1','库位分配 → 1-1-2-1','2026-12-01 11:12:04','2026-12-01 11:13:53',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876255321370693,876255321292869,870291518697541,'','2-1-4-2',10.0000,0,870237539819589,'1-1-2-1','库位分配 → 1-1-2-1','2026-12-01 11:12:04','2026-12-01 11:13:53',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876256855134277,876256855121989,870300412358725,'','',10.0000,0,870237539819591,'1-1-3-1','库位分配 → 1-1-3-1','2026-12-01 11:18:18','2026-12-01 11:18:44',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876587962126405,876587962097733,870300412358725,'','',10.0000,0,870237539819593,'1-1-4-1','库位分配 → 1-1-4-1','2026-12-02 09:45:35','2026-12-02 09:45:51',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876587962134597,876587962097733,870291861184581,'','',30.0000,0,870237539819593,'1-1-4-1','库位分配 → 1-1-4-1','2026-12-02 09:45:35','2026-12-02 09:45:51',1300000000101,'超级管理员',1300000000101,'超级管理员'),(876588828504133,876588828500037,870291518697541,'','',10.0000,0,NULL,'','收货生成上架任务','2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(876588828508229,876588828500037,870291861184581,'','',30.0000,0,NULL,'','收货生成上架任务','2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(876588828512325,876588828500037,870237067264069,'','',20.0000,0,NULL,'','收货生成上架任务','2026-12-02 09:49:06',NULL,1300000000101,'超级管理员',NULL,NULL),(879755517644869,879755517501509,990000000000201,'B-20261210-0001','',50.0000,0,NULL,'','收货生成上架任务','2026-12-11 08:34:24',NULL,1300000000101,'超级管理员',NULL,NULL),(879764226928709,879764226879557,990000000000203,'AI-BATCH-03','AI-CTN-01',45.0000,0,NULL,'','质检合格上架','2026-12-11 09:09:50',NULL,1300000000101,'超级管理员',NULL,NULL),(990000000000932,990000000000931,990000000000201,'B-AI-TEST-001','',10.0000,0,870237539819590,'1-1-2-2','库位分配 → 1-1-2-2','2026-12-11 09:05:31','2026-12-11 09:10:57',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_putaway_task_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_qc_order`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_qc_order` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '质检单号',
  `inbound_order_id` bigint NOT NULL COMMENT '入库单Id',
  `inbound_order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '入库单号',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `inspector_user_id` bigint DEFAULT NULL COMMENT '质检员Id',
  `inspector_user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '质检员姓名T',
  `result` int DEFAULT NULL COMMENT '质检结果：1合格 2不合格 3部分合格',
  `defect_handle` int DEFAULT NULL COMMENT '不合格处理方式：1冻结待处理 2报废 3退回供应商 4让步接收',
  `status` int NOT NULL COMMENT '状态：1待质检 2质检中 3已合格 4已不合格 0已取消',
  `qc_time` datetime DEFAULT NULL COMMENT '质检时间',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_qc_order_N` (`order_no`) USING BTREE,
  KEY `index_wms_qc_order_D` (`is_delete`) USING BTREE,
  KEY `index_wms_qc_order_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_qc_order_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS质检单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_qc_order`
--

/*!40000 ALTER TABLE `wms_qc_order` DISABLE KEYS */;
INSERT IGNORE INTO `wms_qc_order` VALUES (879133828681797,'',876255181213765,'',870236199186501,NULL,'',1,NULL,2,NULL,'AI验收基准数据（用于复现修改测试）',0,NULL,'2026-12-09 14:24:44',NULL,1300000000101,'超级管理员',NULL,NULL),(879211284197445,'QC-AI-96816379',876255181213765,'',870236199186501,NULL,'',1,NULL,1,NULL,'',1,NULL,'2026-12-09 19:39:54','2026-12-09 19:39:55',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211713671237,'QC-AI-96816484',876255181213765,'',870236199186501,NULL,'',1,NULL,1,NULL,'',1,NULL,'2026-12-09 19:41:39','2026-12-09 19:41:39',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211832352837,'QC-AI-96816514',876255181213765,'',870236199186501,NULL,'',1,NULL,1,NULL,'',1,NULL,'2026-12-09 19:42:08','2026-12-09 19:42:08',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211973369925,'QC-AI-96816549',876255181213765,'',870236199186501,NULL,'',1,NULL,1,NULL,'',1,NULL,'2026-12-09 19:42:43','2026-12-09 19:42:43',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879512138195013,'QC-AI-20261210-001',879509714595909,'',879415951192133,NULL,'',1,1,2,NULL,'AI原生表单测试',0,NULL,'2026-12-10 16:04:05',NULL,1300000000101,'超级管理员',NULL,NULL),(990000000000933,'QC-AI-TEST-002',990000000000842,'AI-RK-002',870236199186501,1300000000101,'超级管理员',1,NULL,3,'2026-12-11 09:09:50','AI 补充质检提交测试',0,NULL,'2026-12-11 09:08:55','2026-12-11 09:08:55',1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_qc_order` ENABLE KEYS */;

--
-- Table structure for table `wms_qc_order_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_qc_order_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `qc_order_id` bigint NOT NULL COMMENT '质检单Id',
  `inbound_order_detail_id` bigint NOT NULL COMMENT '入库单明细Id',
  `sku_id` bigint NOT NULL COMMENT '物料Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号T',
  `send_qty` decimal(18,4) NOT NULL COMMENT '送检数量',
  `pass_qty` decimal(18,4) NOT NULL COMMENT '合格数量',
  `fail_qty` decimal(18,4) NOT NULL COMMENT '不合格数量T',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_qc_order_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS质检单明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_qc_order_detail`
--

/*!40000 ALTER TABLE `wms_qc_order_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_qc_order_detail` VALUES (990000000000930,879512138195013,879510583734341,990000000000201,'B-20261210-0001',50.0000,0.0000,0.0000,'AI 补充测试数据','2026-12-11 09:05:31','2026-12-11 09:05:31',1300000000101,'超级管理员',NULL,NULL),(990000000000934,990000000000933,990000000000853,990000000000203,'AI-BATCH-03',45.0000,45.0000,0.0000,'AI 补充质检明细','2026-12-11 09:08:55','2026-12-11 09:09:50',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_qc_order_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_recheck_order`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_recheck_order` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '复核单号',
  `outbound_order_id` bigint NOT NULL COMMENT '出库订单Id',
  `outbound_order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '出库订单',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `checker_user_id` bigint DEFAULT NULL COMMENT '复核员Id',
  `checker_user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '复核员姓名T',
  `package_count` int NOT NULL COMMENT '包裹数量',
  `total_weight` decimal(18,4) NOT NULL COMMENT '总重量T',
  `express_type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '物流方式',
  `express_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '物流单号',
  `status` int NOT NULL COMMENT '状态：1待复核 2复核中 9已出库 0已取消',
  `ship_time` datetime DEFAULT NULL COMMENT '出库时间',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_recheck_order_N` (`order_no`) USING BTREE,
  KEY `index_wms_recheck_order_D` (`is_delete`) USING BTREE,
  KEY `index_wms_recheck_order_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_recheck_order_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS复核包装单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_recheck_order`
--

/*!40000 ALTER TABLE `wms_recheck_order` DISABLE KEYS */;
INSERT IGNORE INTO `wms_recheck_order` VALUES (876260630048837,'FH-20261201-0001',876248387973189,'CK-20261201-0001',870236199186501,NULL,'',1,1000.0000,'顺丰','',9,'2026-12-01 11:34:39','',0,NULL,'2026-12-01 11:33:40',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_recheck_order` ENABLE KEYS */;

--
-- Table structure for table `wms_strategy`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_strategy` (
  `id` bigint NOT NULL COMMENT '主键',
  `create_time` datetime NOT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  `warehouse_id` bigint NOT NULL COMMENT '所属仓库ID',
  `warehouse_code` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '仓库编码（快照）',
  `warehouse_name` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '仓库名称（快照）',
  `strategy_code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '策略编码，如 PUTAWAY_NORMAL',
  `strategy_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '策略名称，如 上架策略-常规',
  `strategy_type` tinyint NOT NULL COMMENT '策略类型：1出库 2入库 3复核 4波次 5分配 9兜底',
  `priority` int NOT NULL COMMENT '执行优先级，越小越优先',
  `forbid_zone_ids` json DEFAULT NULL COMMENT '禁止存放库区ID列表',
  `location_type_limit` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '库位类型限制，如 PALLET,BOX,FLOOR',
  `allocation_rule` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '分配规则：入库 FIXED_LOCATION/EMPTY_LOCATION/NEAREST/MERGE/ATTRIBUTE_MATCH/PALLET_STACK；出库 PALLET_FIRST/FIFO/FEFO/LIFO/WAVE_BATCH/REPLENISH_FIRST',
  `sort_order` int NOT NULL COMMENT '前端展示排序',
  `status` tinyint NOT NULL COMMENT '启用状态 0停用1启用',
  `remark` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `is_delete` tinyint NOT NULL COMMENT '逻辑删除',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_wh_code` (`warehouse_id`,`strategy_code`) USING BTREE,
  KEY `index_wms_strategy_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS通用策略表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_strategy`
--

/*!40000 ALTER TABLE `wms_strategy` DISABLE KEYS */;
INSERT IGNORE INTO `wms_strategy` VALUES (1300000000871,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PUTAWAY_FIXED','入库策略-固定库位',2,130,NULL,NULL,'FIXED_LOCATION',130,1,'① 可选库位；② 不叠加额外规则键，直接按基础序「可用状态→排→列→层→编码→Id」确定性落位；③ 同一物料恒定命中同一库位。将来接 SKU↔库位绑定表只需改本类',0),(1300000000872,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PUTAWAY_EMPTY','入库策略-空库位',2,100,NULL,NULL,'EMPTY_LOCATION',100,1,'默认策略。① 可选库位；② 空位三档：无托盘空位→有托盘无货→已有货的未满位；③ 同档按剩余可放件数降序；④ 基础序兜底。优先全新空位，避免同库位混放多品',0),(1300000000873,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PUTAWAY_NEAREST','入库策略-就近邻近',2,110,NULL,NULL,'NEAREST',110,1,'① 可选库位；② 巷道行走代价 AisleWeight 升序（=排×1000+列×10+前后位，越小越近）；③ 低层优先；④ 剩余可承载重量降序（不限视为最大）；⑤ 基础序兜底',0),(1300000000874,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PUTAWAY_MERGE','入库策略-合并混放',2,120,NULL,NULL,'MERGE',120,1,'① 可选库位；② 已有同 SKU 的库位优先；③ 同品在库数量降序（同品集中）；④ 已有货优先于空位；⑤ 基础序兜底。同品聚拢，出库拣货少走位',0),(1300000000875,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PUTAWAY_ATTRIBUTE','入库策略-属性匹配',2,140,NULL,NULL,'ATTRIBUTE_MATCH',140,1,'① 可选库位；② 同规格托盘优先（库位已有物料规格=本次物料规格）；③ 库位类型匹配物料单位（托/箱→PALLET/BOX，其余→FLOOR）；④ 承重满足优先；⑤ 基础序兜底',0),(1300000000876,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PUTAWAY_PALLET','入库策略-托盘散堆',2,150,NULL,NULL,'PALLET_STACK',150,1,'① 可选库位；② 库位类型 PALLET→BOX→FLOOR→其它；③ 基础序兜底。整托上架优先托盘位，避免整托货被拆到地堆',0),(1300000000877,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PICK_FIFO','出库策略-先进先出',1,100,NULL,NULL,'FIFO',100,1,'① 装载/入库时间升序（空时间视为最早）；② Id 升序兜底。先入库的托盘先出',0),(1300000000878,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PICK_FEFO','出库策略-先到期先出',1,110,NULL,NULL,'FEFO',110,1,'① 批次失效日期升序（无到期日/无批次排最后）；② 装载时间升序；③ Id 兜底。效期近的先出，适合食品/医药',0),(1300000000879,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PICK_LIFO','出库策略-后进先出',1,120,NULL,NULL,'LIFO',120,1,'① 装载时间降序；② Id 降序；③ 基类 Id 兜底序。最新入库的托盘先出，适合堆叠存放',0),(1300000000880,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PICK_WAVE','出库策略-波次拣选',1,130,NULL,NULL,'WAVE_BATCH',130,1,'① 库位编码升序聚簇（无库位编码排最后）；② 同库位内装载时间升序（FIFO）；③ Id 兜底。同库位一次拣完，减少往返',0),(1300000000881,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PICK_REPLENISH','出库策略-补货清空优先',1,140,NULL,NULL,'REPLENISH_FIRST',140,1,'① 剩余可用量升序（Quantity−LockedQuantity，尾货先清空）；② 装载时间升序；③ Id 兜底。适合货位紧张、快速腾出货位',0),(1300000000882,'2026-11-05 00:00:00','2026-11-05 00:00:00',NULL,NULL,NULL,NULL,0,'GLOBAL','全局模板','PICK_PALLET_FIRST','出库策略-整托优先（默认）',1,50,NULL,NULL,'PALLET_FIRST',50,1,'默认策略。① 单托盘可用量≥本明细需求量的行优先；② 多个够用托盘按装载时间升序（FIFO）；③ 可用量降序；④ Id 兜底。叠加最少任务优化后，同规格尽量同库位出库',0),(870308420059205,'2026-11-14 15:54:04','2026-12-02 14:05:56',1300000000101,'超级管理员',NULL,NULL,870236199186501,'ck1','仓库1','111','测试策略',2,100,NULL,NULL,'NEAREST',100,1,NULL,1),(879210644369477,'2026-12-09 19:37:18','2026-12-09 19:37:18',1300000000101,'超级管理员',1300000000101,'超级管理员',870236199186501,'ck1','仓库1','AI-STRATEGY-96816222','AI矩阵策略96816222改',1,1,NULL,NULL,'PALLET_FIRST',0,1,NULL,1),(879211266793541,'2026-12-09 19:39:50','2026-12-09 19:39:50',1300000000101,'超级管理员',1300000000101,'超级管理员',870236199186501,'ck1','仓库1','AI-STRATEGY-96816379','AI矩阵策略96816379改',1,1,NULL,NULL,'PALLET_FIRST',0,1,NULL,1),(879211699290181,'2026-12-09 19:41:36','2026-12-09 19:41:36',1300000000101,'超级管理员',1300000000101,'超级管理员',870236199186501,'ck1','仓库1','AI-STRATEGY-96816484','AI矩阵策略96816484改',1,1,NULL,NULL,'PALLET_FIRST',0,1,NULL,1),(879211816988741,'2026-12-09 19:42:05','2026-12-09 19:42:05',1300000000101,'超级管理员',1300000000101,'超级管理员',870236199186501,'ck1','仓库1','AI-STRATEGY-96816514','AI矩阵策略96816514改',1,1,NULL,NULL,'PALLET_FIRST',0,1,NULL,1),(879211959140421,'2026-12-09 19:42:39','2026-12-09 19:42:39',1300000000101,'超级管理员',1300000000101,'超级管理员',870236199186501,'ck1','仓库1','AI-STRATEGY-96816549','AI矩阵策略96816549改',1,1,NULL,NULL,'PALLET_FIRST',0,1,NULL,1),(879451020013637,'2026-12-10 11:55:24','2026-12-10 11:56:22',1300000000101,'超级管理员',1300000000101,'超级管理员',871988214767685,'ck2','仓库2','AI-STRAT-1210-02','AI测试出库策略2已修改',1,6,NULL,NULL,'PALLET_FIRST',0,1,'AI策略修改通过',0),(879490951868485,'2026-12-10 14:37:53','2026-12-10 14:43:59',1300000000101,'超级管理员',1300000000101,'超级管理员',879415951192133,'AI-TEST-WH-01','AI测试仓已修改','AI-NATIVE-STRATEGY-01','AI原生策略01已修改',1,3,NULL,NULL,'PALLET_FIRST',0,1,'AI原生表单测试',0);
/*!40000 ALTER TABLE `wms_strategy` ENABLE KEYS */;

--
-- Table structure for table `wms_task`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_task` (
  `id` bigint NOT NULL COMMENT '主键ID',
  `create_time` datetime NOT NULL COMMENT '创建时间',
  `task_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '任务单号',
  `order_type` tinyint DEFAULT NULL COMMENT '订单任务类型 1-入库;2-出库;3-移库;4-盘库;5-入库任务；6-出库任务；7移库任务',
  `order_id` bigint DEFAULT NULL COMMENT '业务单据Id(波次链路为0)',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `wave_id` bigint NOT NULL COMMENT '波次Id',
  `wave_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '波次单号',
  `related_task_id` bigint DEFAULT NULL COMMENT '关联任务id 入库上架任务对应上架任务id',
  `executor_user_id` bigint DEFAULT NULL COMMENT '执行人Id',
  `executor_user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '执行人姓名',
  `finish_time` datetime DEFAULT NULL COMMENT '完成时间',
  `abnormal_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '异常说明',
  `opt_type` tinyint DEFAULT NULL COMMENT '操作类型 0-入库;1-出库; 3移库',
  `source_warehouse_id` bigint DEFAULT NULL COMMENT '源所属仓库',
  `source_location_id` bigint DEFAULT NULL COMMENT '源所属库位ID',
  `target_warehouse_id` bigint DEFAULT NULL COMMENT '目标所属仓库',
  `target_location_id` bigint DEFAULT NULL COMMENT '目标所属库位ID',
  `target_row_no` int NOT NULL COMMENT '目标货架行号 （X轴）',
  `target_col_no` int NOT NULL COMMENT '目标货架列号 （Y轴）',
  `target_layer_no` int NOT NULL COMMENT '目标货架层号 （Z轴）',
  `source_row_no` int NOT NULL COMMENT '源货架行号 （X轴）',
  `source_col_no` int NOT NULL COMMENT '源货架列号 （Y轴）',
  `source_layer_no` int NOT NULL COMMENT '源货架层号 （Z轴）',
  `depth_no` int DEFAULT NULL COMMENT '前后位：1=前位,2=后位',
  `quantity` decimal(10,0) DEFAULT NULL COMMENT '搬运数量',
  `sort_order` int NOT NULL COMMENT '任务排序权重/序号，数值越小优先级越高',
  `task_data` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '任务扩展数据(JSON字符串)',
  `status` tinyint NOT NULL COMMENT '任务状态：0待定,1-待处理;2-执行中;3-设备操作已完成; 4-回调执行完; 5-设备操作执行失败 ;6操作失败待处理;7重新执行;',
  `is_settled` tinyint(1) NOT NULL DEFAULT '0' COMMENT '业务台账是否已收口',
  `remark` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  `link_type` tinyint DEFAULT NULL COMMENT '任务来源链路 0未知;1波次;2订单直发;3看板快捷;4入库单;5移库单',
  `wait_for_task_id` bigint DEFAULT NULL COMMENT '等待的前置任务Id',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_task_no` (`task_no`) USING BTREE,
  KEY `idx_task_src_status` (`source_location_id`,`status`) USING BTREE,
  KEY `idx_task_tgt_status` (`target_location_id`,`status`) USING BTREE,
  KEY `index_wms_task_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS统一任务';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_task`
--

/*!40000 ALTER TABLE `wms_task` DISABLE KEYS */;
INSERT IGNORE INTO `wms_task` VALUES (876248784289861,'2026-12-01 10:45:28','RW-20261201-0001',6,0,870236199186501,876248497561669,'BC-20261201-0001',NULL,NULL,'','2026-12-01 11:10:38','',1,NULL,870237539840074,NULL,NULL,0,0,0,2,1,4,2,10,0,'{\"id\":876248784289861,\"scol_num\":1,\"slayer_num\":4,\"srow_num\":2,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',4,1,'波次出库任务，库位 870237539840074 托盘 2-1-4-2',NULL,1300000000101,'超级管理员',NULL,NULL,1,NULL),(876255767760965,'2026-12-01 11:13:53','RW-20261201-0002',5,876255181213765,870236199186501,0,'',876255321292869,1300000000101,'超级管理员','2026-12-01 11:59:20','',0,870236199186501,NULL,870236199186501,870237539819589,1,1,2,0,0,0,1,30,0,'{\"id\":876255767760965,\"scol_num\":0,\"slayer_num\":0,\"srow_num\":0,\"tcol_num\":1,\"tlayer_num\":2,\"trow_num\":1}',4,1,'上架确认库位设备任务：SJ-20261201-0001 / 库位 1-1-2-1',NULL,1300000000101,'超级管理员',NULL,NULL,4,NULL),(876256961282117,'2026-12-01 11:18:44','RW-20261201-0003',5,876256750321733,870236199186501,0,'',876256855121989,1300000000101,'超级管理员',NULL,'',0,870236199186501,NULL,870236199186501,870237539819591,1,1,3,0,0,0,1,10,0,'{\"id\":876256961282117,\"scol_num\":0,\"slayer_num\":0,\"srow_num\":0,\"tcol_num\":1,\"tlayer_num\":3,\"trow_num\":1}',1,0,'上架确认库位设备任务：SJ-20261201-0002 / 库位 1-1-3-1',NULL,1300000000101,'超级管理员',NULL,NULL,4,NULL),(876259288993861,'2026-12-01 11:28:12','RW-20261201-0004',6,0,870236199186501,876253428133957,'BC-20261201-0003',NULL,NULL,'',NULL,'',1,NULL,870237539823690,NULL,NULL,0,0,0,1,2,4,1,13,0,'{\"id\":876259288993861,\"scol_num\":2,\"slayer_num\":4,\"srow_num\":1,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',1,0,'波次出库任务，库位 870237539823690 托盘 1-2-4-1',NULL,1300000000101,'超级管理员',NULL,NULL,1,NULL),(876259289071686,'2026-12-01 11:28:13','RW-20261201-0005',6,0,870236199186501,876253428133957,'BC-20261201-0003',NULL,NULL,'','2026-12-01 11:32:55','',1,NULL,870237539823685,NULL,NULL,0,0,0,1,2,1,2,20,0,'{\"id\":876259289071686,\"scol_num\":2,\"slayer_num\":1,\"srow_num\":1,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',4,1,'波次出库任务，库位 870237539823685 托盘 1-2-1-2',NULL,1300000000101,'超级管理员',NULL,NULL,1,NULL),(876259289129029,'2026-12-01 11:28:13','RW-20261201-0006',6,0,870236199186501,876253428133957,'BC-20261201-0003',NULL,NULL,'',NULL,'',1,NULL,870237539840074,NULL,NULL,0,0,0,2,1,4,2,100,0,'{\"id\":876259289129029,\"scol_num\":1,\"slayer_num\":4,\"srow_num\":2,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',2,0,'波次出库任务，库位 870237539840074 托盘 2-1-4-2',NULL,1300000000101,'超级管理员',NULL,NULL,1,NULL),(876588028874821,'2026-12-02 09:45:51','RW-20261202-0001',5,876587944714309,870236199186501,0,'',876587962097733,1300000000101,'超级管理员',NULL,'',0,870236199186501,NULL,870236199186501,870237539819593,1,1,4,0,0,0,1,40,0,'{\"id\":876588028874821,\"scol_num\":0,\"slayer_num\":0,\"srow_num\":0,\"tcol_num\":1,\"tlayer_num\":4,\"trow_num\":1}',1,0,'上架确认库位设备任务：SJ-20261202-0001 / 库位 1-1-4-1',NULL,1300000000101,'超级管理员',NULL,NULL,4,NULL),(878743125286981,'2026-12-08 11:54:58','RW-20261208-0001',6,NULL,870236199186501,0,'',NULL,NULL,'',NULL,'',1,870236199186501,870237539823690,870236199186501,NULL,0,0,0,1,2,4,1,0,0,'{\"id\":878743125286981,\"scol_num\":2,\"slayer_num\":4,\"srow_num\":1,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',3,0,'',NULL,1300000000101,'超级管理员',NULL,NULL,0,NULL),(879758576627781,'2026-12-11 08:46:51','RW-20261211-0001',6,0,870236199186501,879168791658565,'BC-20261209-0003',NULL,NULL,'',NULL,'',1,NULL,870237539815493,NULL,NULL,0,0,0,1,1,1,2,93,0,'{\"id\":879758576627781,\"scol_num\":1,\"slayer_num\":1,\"srow_num\":1,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',1,0,'波次出库任务，库位 870237539815493 托盘 1-1-1-2',NULL,1300000000101,'超级管理员',NULL,NULL,1,NULL),(879764500258885,'2026-12-11 09:10:57','RW-20261211-0002',5,876256750321733,870236199186501,0,'',990000000000931,1300000000101,'超级管理员',NULL,'',0,870236199186501,NULL,870236199186501,870237539819590,1,1,2,0,0,0,2,10,0,'{\"id\":879764500258885,\"scol_num\":0,\"slayer_num\":0,\"srow_num\":0,\"tcol_num\":1,\"tlayer_num\":2,\"trow_num\":1}',1,0,'上架确认库位设备任务：SJ-AI-TEST-001 / 库位 1-1-2-2',NULL,1300000000101,'超级管理员',NULL,NULL,4,NULL),(990000000000871,'2026-12-05 19:56:58','AI-TK-001',NULL,990000000000861,870236199186501,0,'AI-WAVE',NULL,NULL,'AI工程师',NULL,'堆垛机定位超时',NULL,NULL,NULL,NULL,NULL,2,2,1,1,1,1,NULL,NULL,1,NULL,6,0,'AI-SEED-20261207',NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000872,'2026-12-06 19:56:58','AI-TK-002',NULL,990000000000862,870236199186501,0,'AI-WAVE',NULL,NULL,'AI工程师',NULL,'输送线拥堵',NULL,NULL,NULL,NULL,NULL,3,3,2,1,2,1,NULL,NULL,2,NULL,1,0,'AI-SEED-20261207',NULL,NULL,NULL,NULL,NULL,NULL,NULL),(990000000000873,'2026-12-06 19:56:58','AI-TK-003',NULL,NULL,870236199186501,0,'AI-WAVE',NULL,NULL,'AI工程师',NULL,'',NULL,NULL,NULL,NULL,NULL,4,4,1,2,1,1,NULL,NULL,3,NULL,4,1,'AI-SEED-20261207',NULL,NULL,NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_task` ENABLE KEYS */;

--
-- Table structure for table `wms_task_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_task_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键ID',
  `create_time` datetime NOT NULL COMMENT '创建时间',
  `task_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '任务单号',
  `order_type` tinyint DEFAULT NULL COMMENT '订单任务类型 1-入库;2-出库;3-移库;4-盘库;5-入库任务；6-出库任务；7移库任务',
  `order_id` bigint DEFAULT NULL COMMENT '业务单据Id(波次链路为0)',
  `warehouse_id` bigint NOT NULL COMMENT '仓库Id',
  `wave_id` bigint NOT NULL COMMENT '波次Id',
  `wave_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '波次单号',
  `related_task_id` bigint DEFAULT NULL COMMENT '关联任务id 入库上架任务对应上架任务id',
  `executor_user_id` bigint DEFAULT NULL COMMENT '执行人Id',
  `executor_user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '执行人姓名',
  `finish_time` datetime DEFAULT NULL COMMENT '完成时间',
  `abnormal_reason` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '异常说明',
  `opt_type` tinyint DEFAULT NULL COMMENT '操作类型 0-入库;1-出库; 3移库',
  `source_warehouse_id` bigint DEFAULT NULL COMMENT '源所属仓库',
  `source_location_id` bigint DEFAULT NULL COMMENT '源所属库位ID',
  `target_warehouse_id` bigint DEFAULT NULL COMMENT '目标所属仓库',
  `target_location_id` bigint DEFAULT NULL COMMENT '目标所属库位ID',
  `target_row_no` int NOT NULL COMMENT '目标货架行号 （X轴）',
  `target_col_no` int NOT NULL COMMENT '目标货架列号 （Y轴）',
  `target_layer_no` int NOT NULL COMMENT '目标货架层号 （Z轴）',
  `source_row_no` int NOT NULL COMMENT '源货架行号 （X轴）',
  `source_col_no` int NOT NULL COMMENT '源货架列号 （Y轴）',
  `source_layer_no` int NOT NULL COMMENT '源货架层号 （Z轴）',
  `depth_no` int DEFAULT NULL COMMENT '前后位：1=前位,2=后位',
  `quantity` decimal(10,0) DEFAULT NULL COMMENT '搬运数量',
  `sort_order` int NOT NULL COMMENT '任务排序权重/序号，数值越小优先级越高',
  `task_data` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '任务扩展数据(JSON字符串)',
  `status` tinyint NOT NULL COMMENT '任务状态：0待定,1-待处理;2-执行中;3-设备操作已完成; 4-回调执行完; 5-设备操作执行失败 ;6操作失败待处理;7重新执行;',
  `is_settled` tinyint(1) NOT NULL DEFAULT '0' COMMENT '业务台账是否已收口',
  `remark` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  `link_type` tinyint DEFAULT NULL COMMENT '任务来源链路 0未知;1波次;2订单直发;3看板快捷;4入库单;5移库单',
  `wait_for_task_id` bigint DEFAULT NULL COMMENT '等待的前置任务Id'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_task_bak_20261207`
--

/*!40000 ALTER TABLE `wms_task_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_task_bak_20261207` VALUES (876248784289861,'2026-12-01 10:45:28','RW-20261201-0001',6,0,870236199186501,876248497561669,'BC-20261201-0001',NULL,NULL,'','2026-12-01 11:10:38','',1,NULL,870237539840074,NULL,NULL,0,0,0,2,1,4,2,10,0,'{\"id\":876248784289861,\"scol_num\":1,\"slayer_num\":4,\"srow_num\":2,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',4,1,'波次出库任务，库位 870237539840074 托盘 2-1-4-2',NULL,1300000000101,'超级管理员',NULL,NULL,1,NULL),(876255767760965,'2026-12-01 11:13:53','RW-20261201-0002',5,876255181213765,870236199186501,0,'',876255321292869,1300000000101,'超级管理员','2026-12-01 11:59:20','',0,870236199186501,NULL,870236199186501,870237539819589,1,1,2,0,0,0,1,30,0,'{\"id\":876255767760965,\"scol_num\":0,\"slayer_num\":0,\"srow_num\":0,\"tcol_num\":1,\"tlayer_num\":2,\"trow_num\":1}',4,1,'上架确认库位设备任务：SJ-20261201-0001 / 库位 1-1-2-1',NULL,1300000000101,'超级管理员',NULL,NULL,4,NULL),(876256961282117,'2026-12-01 11:18:44','RW-20261201-0003',5,876256750321733,870236199186501,0,'',876256855121989,1300000000101,'超级管理员',NULL,'',0,870236199186501,NULL,870236199186501,870237539819591,1,1,3,0,0,0,1,10,0,'{\"id\":876256961282117,\"scol_num\":0,\"slayer_num\":0,\"srow_num\":0,\"tcol_num\":1,\"tlayer_num\":3,\"trow_num\":1}',1,0,'上架确认库位设备任务：SJ-20261201-0002 / 库位 1-1-3-1',NULL,1300000000101,'超级管理员',NULL,NULL,4,NULL),(876259288993861,'2026-12-01 11:28:12','RW-20261201-0004',6,0,870236199186501,876253428133957,'BC-20261201-0003',NULL,NULL,'',NULL,'',1,NULL,870237539823690,NULL,NULL,0,0,0,1,2,4,1,13,0,'{\"id\":876259288993861,\"scol_num\":2,\"slayer_num\":4,\"srow_num\":1,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',1,0,'波次出库任务，库位 870237539823690 托盘 1-2-4-1',NULL,1300000000101,'超级管理员',NULL,NULL,1,NULL),(876259289071686,'2026-12-01 11:28:13','RW-20261201-0005',6,0,870236199186501,876253428133957,'BC-20261201-0003',NULL,NULL,'','2026-12-01 11:32:55','',1,NULL,870237539823685,NULL,NULL,0,0,0,1,2,1,2,20,0,'{\"id\":876259289071686,\"scol_num\":2,\"slayer_num\":1,\"srow_num\":1,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',4,1,'波次出库任务，库位 870237539823685 托盘 1-2-1-2',NULL,1300000000101,'超级管理员',NULL,NULL,1,NULL),(876259289129029,'2026-12-01 11:28:13','RW-20261201-0006',6,0,870236199186501,876253428133957,'BC-20261201-0003',NULL,NULL,'',NULL,'',1,NULL,870237539840074,NULL,NULL,0,0,0,2,1,4,2,100,0,'{\"id\":876259289129029,\"scol_num\":1,\"slayer_num\":4,\"srow_num\":2,\"tcol_num\":0,\"tlayer_num\":0,\"trow_num\":0}',2,0,'波次出库任务，库位 870237539840074 托盘 2-1-4-2',NULL,1300000000101,'超级管理员',NULL,NULL,1,NULL),(876588028874821,'2026-12-02 09:45:51','RW-20261202-0001',5,876587944714309,870236199186501,0,'',876587962097733,1300000000101,'超级管理员',NULL,'',0,870236199186501,NULL,870236199186501,870237539819593,1,1,4,0,0,0,1,40,0,'{\"id\":876588028874821,\"scol_num\":0,\"slayer_num\":0,\"srow_num\":0,\"tcol_num\":1,\"tlayer_num\":4,\"trow_num\":1}',1,0,'上架确认库位设备任务：SJ-20261202-0001 / 库位 1-1-4-1',NULL,1300000000101,'超级管理员',NULL,NULL,4,NULL);
/*!40000 ALTER TABLE `wms_task_bak_20261207` ENABLE KEYS */;

--
-- Table structure for table `wms_task_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_task_detail` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '主键ID',
  `create_time` datetime NOT NULL COMMENT '创建时间',
  `task_id` bigint NOT NULL COMMENT '关联 wms_task 的主键ID',
  `sku_id` bigint NOT NULL COMMENT '物料ID',
  `detail_order_id` bigint DEFAULT NULL COMMENT '来源订单id',
  `order_detail_id` bigint NOT NULL COMMENT '来源订单明细Id',
  `batch_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '批次号',
  `container_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '容器编码',
  `warehouse_id` bigint DEFAULT NULL COMMENT '所属仓库',
  `location_id` bigint DEFAULT NULL COMMENT '所属仓库ID',
  `location_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库位编码',
  `to_location_id` bigint NOT NULL COMMENT '目标库位Id',
  `to_location_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '目标库位编码',
  `spec_desc` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '规格描述',
  `quantity` decimal(18,4) NOT NULL COMMENT '明细数量',
  `actual_qty` decimal(18,4) NOT NULL COMMENT '实际数量',
  `remark` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `idx_task_id` (`task_id`) USING BTREE,
  KEY `index_wms_task_detail_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=24 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS统一任务明细';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_task_detail`
--

/*!40000 ALTER TABLE `wms_task_detail` DISABLE KEYS */;
INSERT IGNORE INTO `wms_task_detail` VALUES (1,'2026-12-01 10:45:28',876248784289861,870237067264069,876248387973189,876248388005957,'','2-1-4-2',870236199186501,870237539840074,'2-1-4-2',0,'ZERO',NULL,10.0000,10.0000,'',NULL,1300000000101,'超级管理员',NULL,NULL),(2,'2026-12-01 11:13:53',876255767760965,870300412358725,876255181213765,876255321333829,'','2-1-4-2',870236199186501,0,'ZERO',870237539819589,'1-1-2-1','',10.0000,10.0000,'库位分配 → 1-1-2-1',NULL,1300000000101,'超级管理员',NULL,NULL),(3,'2026-12-01 11:13:53',876255767760965,870291861184581,876255181213765,876255321362501,'','2-1-4-2',870236199186501,0,'ZERO',870237539819589,'1-1-2-1','50',10.0000,10.0000,'库位分配 → 1-1-2-1',NULL,1300000000101,'超级管理员',NULL,NULL),(4,'2026-12-01 11:13:53',876255767760965,870291518697541,876255181213765,876255321370693,'','2-1-4-2',870236199186501,0,'ZERO',870237539819589,'1-1-2-1','',10.0000,10.0000,'库位分配 → 1-1-2-1',NULL,1300000000101,'超级管理员',NULL,NULL),(5,'2026-12-01 11:18:44',876256961282117,870300412358725,876256750321733,876256855134277,'','PRW-20261201-0003',870236199186501,0,'ZERO',870237539819591,'1-1-3-1','',10.0000,0.0000,'库位分配 → 1-1-3-1',NULL,1300000000101,'超级管理员',NULL,NULL),(6,'2026-12-01 11:28:13',876259288993861,870291518697541,876253147562053,876253147578437,'','1-2-4-1',870236199186501,870237539823690,'1-2-4-1',0,'ZERO',NULL,8.0000,0.0000,'',NULL,1300000000101,'超级管理员',NULL,NULL),(7,'2026-12-01 11:28:13',876259288993861,870291861184581,876253147562053,876253147578438,'','1-2-4-1',870236199186501,870237539823690,'1-2-4-1',0,'ZERO',NULL,5.0000,0.0000,'',NULL,1300000000101,'超级管理员',NULL,NULL),(8,'2026-12-01 11:28:13',876259289071686,870291861184581,876253147562053,876253147578438,'','1-2-1-2',870236199186501,870237539823685,'1-2-1-2',0,'ZERO',NULL,10.0000,10.0000,'',NULL,1300000000101,'超级管理员',NULL,NULL),(9,'2026-12-01 11:28:13',876259289071686,870300412358725,876253282533445,876253282549829,'','1-2-1-2',870236199186501,870237539823685,'1-2-1-2',0,'ZERO',NULL,10.0000,10.0000,'',NULL,1300000000101,'超级管理员',NULL,NULL),(10,'2026-12-01 11:28:13',876259289129029,870300412358725,876253282533445,876253282549829,'','2-1-4-2',870236199186501,870237539840074,'2-1-4-2',0,'ZERO',NULL,100.0000,0.0000,'',NULL,1300000000101,'超级管理员',NULL,NULL),(11,'2026-12-02 09:45:51',876588028874821,870300412358725,876587944714309,876587962126405,'',NULL,870236199186501,0,'ZERO',870237539819593,'1-1-4-1','',10.0000,0.0000,'库位分配 → 1-1-4-1',NULL,1300000000101,'超级管理员',NULL,NULL),(12,'2026-12-02 09:45:51',876588028874821,870291861184581,876587944714309,876587962134597,'',NULL,870236199186501,0,'ZERO',870237539819593,'1-1-4-1','50',30.0000,0.0000,'库位分配 → 1-1-4-1',NULL,1300000000101,'超级管理员',NULL,NULL),(13,'2026-12-08 11:54:58',878743125286981,0,NULL,0,'','1-2-4-1',870236199186501,870237539823690,'1-2-4-1',0,'ZERO',NULL,0.0000,0.0000,NULL,NULL,1300000000101,'超级管理员',NULL,NULL),(20,'2026-12-11 08:46:51',879758576627781,990000000000201,990000000000601,990000000000701,'','1-1-1-2',870236199186501,870237539815493,'1-1-1-2',0,'ZERO',NULL,31.0000,0.0000,'同规格合并 2 行（订单明细Id 990000000000701 起）',NULL,1300000000101,'超级管理员',NULL,NULL),(21,'2026-12-11 08:46:51',879758576627781,990000000000202,990000000000601,990000000000702,'','1-1-1-2',870236199186501,870237539815493,'1-1-1-2',0,'ZERO',NULL,26.0000,0.0000,'同规格合并 2 行（订单明细Id 990000000000702 起）',NULL,1300000000101,'超级管理员',NULL,NULL),(22,'2026-12-11 08:46:51',879758576627781,990000000000203,990000000000602,990000000000704,'','1-1-1-2',870236199186501,870237539815493,'1-1-1-2',0,'ZERO',NULL,36.0000,0.0000,'同规格合并 2 行（订单明细Id 990000000000704 起）',NULL,1300000000101,'超级管理员',NULL,NULL),(23,'2026-12-11 09:10:57',879764500258885,990000000000201,876256750321733,990000000000932,'B-AI-TEST-001',NULL,870236199186501,0,'ZERO',870237539819590,'1-1-2-2','AI-SPEC',10.0000,0.0000,'库位分配 → 1-1-2-2',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_task_detail` ENABLE KEYS */;

--
-- Table structure for table `wms_warehouse`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_warehouse` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '仓库名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '仓库编码',
  `type` int NOT NULL COMMENT '仓库类型：1原料库 2半成品库 3成品库 4退货库',
  `address` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '仓库地址',
  `contact_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '负责人T',
  `contact_phone` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '联系电话',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  `contact_user_id` bigint DEFAULT NULL COMMENT '负责人系统用户Id',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_warehouse_C` (`code`) USING BTREE,
  KEY `index_wms_warehouse_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS仓库表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_warehouse`
--

/*!40000 ALTER TABLE `wms_warehouse` DISABLE KEYS */;
INSERT IGNORE INTO `wms_warehouse` VALUES (870236199186501,'仓库1','ck1',1,'','','',100,'',1,'2026-11-14 11:00:12',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(870272194973765,'测试一','123',1,'','','',100,'',1,'2026-11-14 13:26:40',NULL,1300000000101,'超级管理员',NULL,NULL,NULL),(871988214767685,'仓库2','ck2',3,'中关村b','其他','18012345673',100,'',1,'2026-11-19 09:49:10',NULL,1300000000101,'超级管理员',NULL,NULL,1300000000115),(879415951192133,'AI测试仓已修改','AI-TEST-WH-01',1,'','','',100,'测试通过',1,'2026-12-10 09:32:42','2026-12-10 09:35:48',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL),(879474594844741,'AI原生表单测试仓已修改','AI-NATIVE-WH-01',1,'','','',100,'AI全量修改测试',1,'2026-12-10 13:31:19','2026-12-10 13:38:03',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL),(879534162083909,'AI仓库重测','AI-WH-RETEST',1,'','','',100,'仓库截图复核',1,'2026-12-10 17:33:42',NULL,1300000000101,'超级管理员',NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_warehouse` ENABLE KEYS */;

--
-- Table structure for table `wms_wave`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_wave` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `order_no` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '出库波次号，编码规则生成且唯一；用于波次查询与展示，不等同出库单号',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '波次名称；人工建波为自定义名称，自动成波为策略分组键',
  `warehouse_id` bigint NOT NULL COMMENT '所属仓库ID；一个波次只能包含同仓库出库订单',
  `order_count` int NOT NULL COMMENT '波次包含的出库订单数；新建波次和自动追加订单时累加',
  `status` int NOT NULL COMMENT '波次状态：0已作废，1待拣货，2拣货中，9已完成',
  `issue_time` datetime DEFAULT NULL COMMENT '出库设备任务创建时间；Issue下发时写入，为空表示未下发',
  `finish_time` datetime DEFAULT NULL COMMENT '波次完成时间；全部拣货复核完成后写入，为空表示未结案',
  `task_count` int NOT NULL DEFAULT '0' COMMENT '本波次出库设备任务总数，按库位+托盘分组统计；与已完成数比较判断是否全部完成',
  `done_task_count` int NOT NULL DEFAULT '0' COMMENT '已完成结算的出库设备任务数；每个设备任务完成时原子加1，无装载行也计数',
  `pick_task_created` tinyint(1) NOT NULL DEFAULT '0' COMMENT '是否已激活拣货任务：0否，1是；全部设备任务完成后置1，保证只激活一次',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注，记录人工补充说明或作废原因等',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  `strategy_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '自动成波策略码（WAVE_FIFO/WAVE_CUSTOMER）；人工建波为空，追溯用不参与运行计算',
  `strategy_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '自动成波策略名称快照，取配置模板名称；人工建波为空，追溯用',
  `auto_flag` tinyint(1) NOT NULL DEFAULT '0' COMMENT '是否自动成波：0人工建波，1审核后或补偿任务自动成波；默认0',
  `max_order_count` int DEFAULT NULL COMMENT '成波时单波最大订单数快照；取策略配置，0不限，追溯用不参与运行计算',
  `max_qty` decimal(18,4) DEFAULT NULL COMMENT '成波时单波最大数量快照，按应收数量合计口径；0不限，追溯用不参与运行计算',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_wave_N` (`order_no`) USING BTREE,
  KEY `index_wms_wave_D` (`is_delete`) USING BTREE,
  KEY `index_wms_wave_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_wave_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS出库波次';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_wave`
--

/*!40000 ALTER TABLE `wms_wave` DISABLE KEYS */;
INSERT IGNORE INTO `wms_wave` VALUES (876248497561669,'BC-20261201-0001','阿里巴巴',870236199186501,1,9,'2026-12-01 10:45:28','2026-12-01 11:33:34',1,1,1,'',0,NULL,'2026-12-01 10:44:18',NULL,1300000000101,'超级管理员',NULL,NULL,'WAVE_CUSTOMER','出库波次-客户聚合模板',1,50,0.0000),(876248887148613,'BC-20261201-0002','未维护客户',870236199186501,4,1,NULL,NULL,0,0,0,'',0,NULL,'2026-12-01 10:45:53',NULL,1300000000101,'超级管理员',NULL,NULL,'WAVE_CUSTOMER','出库波次-客户聚合模板',1,50,0.0000),(876253428133957,'BC-20261201-0003','腾讯',870236199186501,2,2,'2026-12-01 11:28:12',NULL,3,1,0,'',0,NULL,'2026-12-01 11:04:22',NULL,1300000000101,'超级管理员',NULL,NULL,'WAVE_CUSTOMER','出库波次-客户聚合模板',1,50,0.0000),(876586932731973,'BC-20261202-0001','腾讯',870236199186501,3,1,NULL,NULL,0,0,0,'',0,NULL,'2026-12-02 09:41:24',NULL,1300000000101,'超级管理员',NULL,NULL,'WAVE_CUSTOMER','出库波次-客户聚合模板',1,50,0.0000),(879168791658565,'BC-20261209-0003','AI模拟客户',870236199186501,3,2,'2026-12-11 08:46:50',NULL,1,0,0,'',0,NULL,'2026-12-09 16:47:00',NULL,NULL,NULL,NULL,NULL,'WAVE_CUSTOMER','出库波次-客户聚合模板',1,50,0.0000),(879210675957829,'','AI矩阵波次96816222改',870236199186501,0,1,NULL,NULL,0,0,0,'',1,NULL,'2026-12-09 19:37:26','2026-12-09 19:37:26',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL,NULL,0,NULL,NULL),(879211720978501,'BC-AI-96816484','AI矩阵波次96816484改',870236199186501,0,1,NULL,NULL,0,0,0,'',1,NULL,'2026-12-09 19:41:41','2026-12-09 19:41:41',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL,NULL,0,NULL,NULL),(879211839852613,'BC-AI-96816514','AI矩阵波次96816514改',870236199186501,0,1,NULL,NULL,0,0,0,'',1,NULL,'2026-12-09 19:42:10','2026-12-09 19:42:10',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL,NULL,0,NULL,NULL),(879211980980293,'BC-AI-96816549','AI矩阵波次96816549改',870236199186501,0,1,NULL,NULL,0,0,0,'',1,NULL,'2026-12-09 19:42:45','2026-12-09 19:42:45',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL,NULL,0,NULL,NULL),(879525275017285,'BC-AI-1210-01','AI波次已修改',870236199186501,0,1,NULL,NULL,0,0,0,'AI波次修改测试',0,NULL,'2026-12-10 16:57:32','2026-12-10 16:58:33',1300000000101,'超级管理员',1300000000101,'超级管理员',NULL,NULL,0,20,NULL);
/*!40000 ALTER TABLE `wms_wave` ENABLE KEYS */;

--
-- Table structure for table `wms_wave_order`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_wave_order` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `wave_id` bigint NOT NULL COMMENT '波次ID',
  `outbound_order_id` bigint NOT NULL COMMENT '出库单ID',
  `sort_position` int DEFAULT NULL COMMENT '在分播墙上的格口号',
  `status` int NOT NULL COMMENT '状态: 1已到货、2已拣选、3已分类、4已打包、5已取消',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `uk_wave_order` (`wave_id`,`outbound_order_id`) USING BTREE,
  KEY `idx_order` (`outbound_order_id`) USING BTREE,
  KEY `idx_wave_status` (`wave_id`,`status`) USING BTREE,
  KEY `index_wms_wave_order_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='波次-订单关联表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_wave_order`
--

/*!40000 ALTER TABLE `wms_wave_order` DISABLE KEYS */;
INSERT IGNORE INTO `wms_wave_order` VALUES (1300000000851,861753808044101,861752770015301,1,1,'2026-10-28 00:00:00',NULL,NULL,NULL,NULL,NULL),(876248497619013,876248497561669,876248387973189,1,1,'2026-12-01 10:44:18',NULL,1300000000101,'超级管理员',NULL,NULL),(876248887164997,876248887148613,876248855318597,1,1,'2026-12-01 10:45:53',NULL,1300000000101,'超级管理员',NULL,NULL),(876252246679621,876248887148613,876252234031173,2,1,'2026-12-01 10:59:33',NULL,1300000000101,'超级管理员',NULL,NULL),(876252684025925,876248887148613,876252666302533,3,1,'2026-12-01 11:01:20',NULL,1300000000101,'超级管理员',NULL,NULL),(876253428150341,876253428133957,876253147562053,1,1,'2026-12-01 11:04:22',NULL,1300000000101,'超级管理员',NULL,NULL),(876253438324805,876253428133957,876253282533445,2,1,'2026-12-01 11:04:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876258321678405,876248887148613,876254025146437,4,1,'2026-12-01 11:24:16',NULL,1300000000101,'超级管理员',NULL,NULL),(876586932805701,876586932731973,876586905960517,1,1,'2026-12-02 09:41:24',NULL,1300000000101,'超级管理员',NULL,NULL),(876587466809413,876586932731973,876587367104581,2,1,'2026-12-02 09:43:34',NULL,1300000000101,'超级管理员',NULL,NULL),(876599364419653,876586932731973,876253408047173,3,1,'2026-12-02 10:31:59',NULL,1300000000101,'超级管理员',NULL,NULL),(879168791773253,879168791658565,990000000000601,1,1,'2026-12-09 16:47:00',NULL,NULL,NULL,NULL,NULL),(879168791773254,879168791658565,990000000000602,2,1,'2026-12-09 16:47:00',NULL,NULL,NULL,NULL,NULL),(879168791777349,879168791658565,990000000000603,3,1,'2026-12-09 16:47:00',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_wave_order` ENABLE KEYS */;

--
-- Table structure for table `wms_wave_strategy_config`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_wave_strategy_config` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '适用仓库ID，0=全局模板',
  `strategy_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '波次策略码（WAVE_FIFO/WAVE_CUSTOMER）',
  `strategy_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '策略名称（成波时写入波次快照）',
  `priority` int NOT NULL COMMENT '优先级，越小越优先命中',
  `max_order_count` int NOT NULL DEFAULT '0' COMMENT '单波最大订单数，0=不限',
  `max_qty` decimal(18,4) NOT NULL DEFAULT '0.0000' COMMENT '单波最大数量，0=不限',
  `status` tinyint NOT NULL DEFAULT '1' COMMENT '启用状态 0停用 1启用',
  `sort_order` int NOT NULL DEFAULT '0' COMMENT '展示排序',
  `rule_params_json` varchar(2048) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '规则扩展参数JSON（排除SKU/分类、订单结构模式）',
  `remark` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '模板说明',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_wms_wave_strategy_config_WC` (`warehouse_id`,`strategy_code`) USING BTREE,
  KEY `index_wms_wave_strategy_config_D` (`is_delete`) USING BTREE,
  KEY `index_wms_wave_strategy_config_DT` (`delete_time`) USING BTREE,
  KEY `index_wms_wave_strategy_config_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS出库波次策略配置';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_wave_strategy_config`
--

/*!40000 ALTER TABLE `wms_wave_strategy_config` DISABLE KEYS */;
INSERT IGNORE INTO `wms_wave_strategy_config` VALUES (1300000000891,0,'WAVE_FIFO','出库波次-先进先出（兜底模板）',100,50,0.0000,1,100,'{\"excludeSkuIds\":[],\"excludeCategoryIds\":[],\"structureMode\":\"ALL\"}','① 分组：已审核未入波出库单按计划出库时间升序，先到先成波；② 容量：单波最多50单、数量不限；③ 成波后按人工同口径推荐库位、创建出库设备任务。',0,NULL,'2026-11-24 00:00:00','2026-11-24 00:00:00',NULL,NULL,NULL,NULL),(1300000000892,0,'WAVE_CUSTOMER','出库波次-客户聚合模板',50,50,0.0000,1,50,'{\"excludeSkuIds\":[],\"excludeCategoryIds\":[],\"structureMode\":\"ALL\"}','① 分组：同客户（收货方）出库单优先成同一波，组内按计划出库时间升序；② 容量：单波最多50单；③ 成波后按人工同口径推荐库位、创建出库设备任务。',0,NULL,'2026-11-24 00:00:00','2026-11-24 00:00:00',NULL,NULL,NULL,NULL),(1300000000893,0,'WAVE_ORDER_STRUCTURE','出库波次-订单结构分层模板',200,50,0.0000,1,200,'{\"excludeSkuIds\":[],\"excludeCategoryIds\":[],\"structureMode\":\"ALL\"}','① 过滤：命中排除SKU/排除分类的订单整单不进自动波次；② 分组：单品单件/单品多件/多品分别成波；③ 默认停用，启用后请按仓库调整优先级。',0,NULL,'2026-11-24 00:00:00','2026-11-24 00:00:00',NULL,NULL,NULL,NULL),(1300000000894,0,'WAVE_SKU_OVERLAP','出库波次-SKU重合聚合模板',210,50,0.0000,1,210,'{\"excludeSkuIds\":[],\"excludeCategoryIds\":[],\"structureMode\":\"ALL\"}','① 过滤：命中排除SKU/排除分类的订单整单不进自动波次；② 分组：订单间有相同SkuId即聚合同波，优先追加已有同SKU自动波次；③ 默认停用。',0,NULL,'2026-11-24 00:00:00','2026-11-24 00:00:00',NULL,NULL,NULL,NULL),(879210657816645,870236199186501,'WAVE_FIFO','AI矩阵波次策略96816222改',1,0,0.0000,1,0,NULL,NULL,1,NULL,'2026-12-09 19:37:22','2026-12-09 19:37:22',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211278549061,870236199186501,'WAVE_FIFO','AI矩阵波次策略96816379改',1,0,0.0000,1,0,NULL,NULL,1,NULL,'2026-12-09 19:39:53','2026-12-09 19:39:53',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211709567045,870236199186501,'WAVE_FIFO','AI矩阵波次策略96816484改',1,0,0.0000,1,0,NULL,NULL,1,NULL,'2026-12-09 19:41:38','2026-12-09 19:41:38',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211827073093,870236199186501,'WAVE_FIFO','AI矩阵波次策略96816514改',1,0,0.0000,1,0,NULL,NULL,1,NULL,'2026-12-09 19:42:07','2026-12-09 19:42:07',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879211968598085,870236199186501,'WAVE_FIFO','AI矩阵波次策略96816549改',1,0,0.0000,1,0,NULL,NULL,1,NULL,'2026-12-09 19:42:42','2026-12-09 19:42:42',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879460604997701,871988214767685,'WAVE_FIFO','AI测试波次策略',5,80,800.0000,1,0,NULL,'AI波次配置修改通过',0,NULL,'2026-12-10 12:34:24','2026-12-10 12:44:41',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879498289414213,879415951192133,'WAVE_FIFO','AI原生波次策略01已修改',1,80,500.0000,1,0,'{\"excludeSkuIds\":[],\"excludeCategoryIds\":[],\"structureMode\":\"ALL\"}','AI原生波次配置修改测试',0,NULL,'2026-12-10 15:07:44','2026-12-10 15:11:31',1300000000101,'超级管理员',1300000000101,'超级管理员');
/*!40000 ALTER TABLE `wms_wave_strategy_config` ENABLE KEYS */;

--
-- Table structure for table `wms_zone`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_zone` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '所属仓库Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库区名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库区编码',
  `type` int NOT NULL COMMENT '库区类型：1存储区 2拣货区 3收货暂存区 4发货暂存区 5不良品区',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_wms_zone_C` (`code`) USING BTREE,
  KEY `index_wms_zone_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='WMS库区表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_zone`
--

/*!40000 ALTER TABLE `wms_zone` DISABLE KEYS */;
INSERT IGNORE INTO `wms_zone` VALUES (870273181069381,870236199186501,'测试库区','A01',1,100,'',1,'2026-11-14 13:30:40','2026-12-09 14:27:42',1300000000101,'超级管理员',1300000000101,'超级管理员'),(870287901691973,870236199186501,'测试一区','A05',1,100,'',1,'2026-11-14 14:30:34',NULL,1300000000101,'超级管理员',NULL,NULL),(879137179029573,870236199186501,'AI全链路演示库区-已修改','AI-DEMO-Z-98300',1,100,'',1,'2026-12-09 14:38:22','2026-12-09 14:38:23',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879417579143237,879415951192133,'AI测试库区已修改','AI-TEST-ZONE-01',1,100,'库区修改通过',1,'2026-12-10 09:39:19','2026-12-10 09:40:26',1300000000101,'超级管理员',1300000000101,'超级管理员'),(879476853887045,879474594844741,'AI原生库区01已修改','AI-NATIVE-ZONE-01',1,100,'AI库区修改测试',1,'2026-12-10 13:40:31','2026-12-10 13:41:20',1300000000101,'超级管理员',1300000000101,'超级管理员'),(990000000000001,870236199186501,'AI模拟拣货区','AI-PICK-ZONE',2,99,'AI-SEED-20261207',1,'2026-12-07 19:56:58','2026-12-07 19:56:58',NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `wms_zone` ENABLE KEYS */;

--
-- Table structure for table `wms_zone_bak_20261207`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `wms_zone_bak_20261207` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `warehouse_id` bigint NOT NULL COMMENT '所属仓库Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库区名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '库区编码',
  `type` int NOT NULL COMMENT '库区类型：1存储区 2拣货区 3收货暂存区 4发货暂存区 5不良品区',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态：1启用 2停用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `wms_zone_bak_20261207`
--

/*!40000 ALTER TABLE `wms_zone_bak_20261207` DISABLE KEYS */;
INSERT IGNORE INTO `wms_zone_bak_20261207` VALUES (870273181069381,870236199186501,'测试库区','A01',1,100,'',1,'2026-11-14 13:30:40',NULL,1300000000101,'超级管理员',NULL,NULL),(870287901691973,870236199186501,'测试一区','A05',1,100,'',1,'2026-11-14 14:30:34',NULL,1300000000101,'超级管理员',NULL,NULL);
/*!40000 ALTER TABLE `wms_zone_bak_20261207` ENABLE KEYS */;

--
-- Dumping events for database 'admin_wms_biz'
--

--
-- Dumping routines for database 'admin_wms_biz'
--
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-24 11:50:50
