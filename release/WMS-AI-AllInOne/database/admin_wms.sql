-- WMS-AI 数据库幂等基线：admin_wms
-- 生成时间：2026-12-24T03:50:46Z  源库版本：MySQL 8.4.10
-- 幂等规则：无 DROP 语句；CREATE TABLE IF NOT EXISTS；INSERT IGNORE INTO
-- 仅导结构的大表：sys_log_op, sys_log_ex, sys_log_vis
-- 导入：mysql -h 127.0.0.1 -P 3306 -u root -p < {db}.sql


-- MySQL dump 10.13  Distrib 8.4.10, for Win64 (x86_64)
--
-- Host: 127.0.0.1    Database: admin_wms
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
-- Current Database: `admin_wms`
--

CREATE DATABASE /*!32312 IF NOT EXISTS*/ `admin_wms` /*!40100 DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci */ /*!80016 DEFAULT ENCRYPTION='N' */;

USE `admin_wms`;

--
-- Table structure for table `approval_flow`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `approval_flow` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `code` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编号',
  `name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `form_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '表单',
  `flow_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '流程',
  `status` int DEFAULT NULL COMMENT '状态',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `org_id` bigint DEFAULT NULL COMMENT '机构Id',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_approval_flow_D` (`is_delete`) USING BTREE,
  KEY `index_approval_flow_DT` (`delete_time`) USING BTREE,
  KEY `index_approval_flow_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='审批流程信息表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `approval_flow`
--

/*!40000 ALTER TABLE `approval_flow` DISABLE KEYS */;
/*!40000 ALTER TABLE `approval_flow` ENABLE KEYS */;

--
-- Table structure for table `approval_flow_record`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `approval_flow_record` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `form_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '表单名称',
  `form_status` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '表单状态',
  `form_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '表单触发',
  `form_result` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '表单结果',
  `flow_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '流程结构',
  `flow_result` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '流程结果',
  `org_id` bigint DEFAULT NULL COMMENT '机构Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_approval_flow_record_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='审批流流程记录';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `approval_flow_record`
--

/*!40000 ALTER TABLE `approval_flow_record` DISABLE KEYS */;
/*!40000 ALTER TABLE `approval_flow_record` ENABLE KEYS */;

--
-- Table structure for table `approval_form`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `approval_form` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `code` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编号',
  `name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '名称',
  `form_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '表单名称',
  `form_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '表单属性',
  `form_status` int DEFAULT NULL COMMENT '表单状态',
  `form_result` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '表单结果',
  `status` int DEFAULT NULL COMMENT '状态',
  `remark` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `org_id` bigint DEFAULT NULL COMMENT '机构Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_approval_form_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='审批流表单';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `approval_form`
--

/*!40000 ALTER TABLE `approval_form` DISABLE KEYS */;
/*!40000 ALTER TABLE `approval_form` ENABLE KEYS */;

--
-- Table structure for table `approval_form_record`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `approval_form_record` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `flow_id` bigint DEFAULT NULL COMMENT '流程Id',
  `form_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '表单名称',
  `form_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '表单类型',
  `form_status` varchar(11) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '表单状态',
  `form_before` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '修改前',
  `form_after` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '修改后',
  `form_result` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '表单结果',
  `org_id` bigint DEFAULT NULL COMMENT '机构Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_approval_form_record_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='审批流表单记录';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `approval_form_record`
--

/*!40000 ALTER TABLE `approval_form_record` DISABLE KEYS */;
/*!40000 ALTER TABLE `approval_form_record` ENABLE KEYS */;

--
-- Table structure for table `ding_talk_dept`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `ding_talk_dept` (
  `id` bigint NOT NULL COMMENT '部门id',
  `parent_id` bigint NOT NULL COMMENT '上级部门id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '部门名',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='钉钉部门表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `ding_talk_dept`
--

/*!40000 ALTER TABLE `ding_talk_dept` DISABLE KEYS */;
/*!40000 ALTER TABLE `ding_talk_dept` ENABLE KEYS */;

--
-- Table structure for table `ding_talk_user`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `ding_talk_user` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `sys_user_id` bigint NOT NULL COMMENT '系统用户Id',
  `ding_talk_user_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '钉钉用户id',
  `union_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT 'UnionId',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '用户名',
  `mobile` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '手机号码',
  `sex` int DEFAULT NULL COMMENT '性别',
  `avatar` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '头像',
  `job_number` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '工号',
  `dept_id` bigint DEFAULT NULL COMMENT '主部门Id',
  `dept` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '主部门',
  `position` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '职位',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_ding_talk_user_D` (`is_delete`) USING BTREE,
  KEY `index_ding_talk_user_DT` (`delete_time`) USING BTREE,
  KEY `index_ding_talk_user_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='钉钉用户表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `ding_talk_user`
--

/*!40000 ALTER TABLE `ding_talk_user` DISABLE KEYS */;
/*!40000 ALTER TABLE `ding_talk_user` ENABLE KEYS */;

--
-- Table structure for table `ding_talk_user_role`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `ding_talk_user_role` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `ding_talk_user_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '钉钉用户id',
  `group_id` bigint NOT NULL COMMENT '角色组id',
  `group_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '角色组名',
  `role_id` bigint NOT NULL COMMENT '角色id',
  `role_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '角色名',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_ding_talk_user_role_D` (`is_delete`) USING BTREE,
  KEY `index_ding_talk_user_role_DT` (`delete_time`) USING BTREE,
  KEY `index_ding_talk_user_role_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='钉钉角色表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `ding_talk_user_role`
--

/*!40000 ALTER TABLE `ding_talk_user_role` DISABLE KEYS */;
/*!40000 ALTER TABLE `ding_talk_user_role` ENABLE KEYS */;

--
-- Table structure for table `ding_talk_wokerflow_config`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `ding_talk_wokerflow_config` (
  `workflow_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '审批名',
  `process_code` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '审批单Id',
  PRIMARY KEY (`workflow_name`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='审批配置表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `ding_talk_wokerflow_config`
--

/*!40000 ALTER TABLE `ding_talk_wokerflow_config` DISABLE KEYS */;
/*!40000 ALTER TABLE `ding_talk_wokerflow_config` ENABLE KEYS */;

--
-- Table structure for table `ding_talk_wokerflow_log`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `ding_talk_wokerflow_log` (
  `instance_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '审批实例ID',
  `workflow_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '审批单号',
  `workflow_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '审批名',
  `title` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '审批标题',
  `originator_user_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '发起人userId',
  `approver_user_ids` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '审批人userId列表',
  `cc_user_ids` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '抄送人userId列表',
  `source_document` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '来源单据',
  `end_time` datetime DEFAULT NULL COMMENT '审批完成时间',
  `other_info` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '其他信息',
  `wms_return` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '回传结果',
  `status` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '审批状态',
  `task_id` bigint DEFAULT NULL COMMENT '任务ID',
  `result` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '审批结果',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  PRIMARY KEY (`instance_id`) USING BTREE,
  KEY `index_ding_talk_wokerflow_log_OSC` (`originator_user_id`,`status`,`create_time` DESC) USING BTREE,
  KEY `index_ding_talk_wokerflow_log_SC` (`status`,`create_time` DESC) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='钉钉审批日志';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `ding_talk_wokerflow_log`
--

/*!40000 ALTER TABLE `ding_talk_wokerflow_log` DISABLE KEYS */;
/*!40000 ALTER TABLE `ding_talk_wokerflow_log` ENABLE KEYS */;

--
-- Table structure for table `go_view_pro`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `go_view_pro` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `project_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '项目名称',
  `state_enum` int NOT NULL COMMENT '项目状态',
  `index_image` varchar(1024) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '预览图片Url',
  `remarks` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '项目备注',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_go_view_pro_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='GoView 项目表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `go_view_pro`
--

/*!40000 ALTER TABLE `go_view_pro` DISABLE KEYS */;
/*!40000 ALTER TABLE `go_view_pro` ENABLE KEYS */;

--
-- Table structure for table `go_view_pro_data`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `go_view_pro_data` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `content` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '项目内容',
  `index_image_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '预览图片',
  `back_ground_image_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '背景图片',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_go_view_pro_data_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='GoView 项目数据表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `go_view_pro_data`
--

/*!40000 ALTER TABLE `go_view_pro_data` DISABLE KEYS */;
/*!40000 ALTER TABLE `go_view_pro_data` ENABLE KEYS */;

--
-- Table structure for table `sys_alipay_auth_info`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_alipay_auth_info` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `app_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '商户AppId',
  `open_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '开放ID',
  `user_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '用户ID',
  `gender` int NOT NULL COMMENT '性别',
  `age` int NOT NULL COMMENT '年龄',
  `mobile` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '手机号',
  `display_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '显示名称',
  `nick_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '昵称',
  `user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '用户名',
  `avatar` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '头像',
  `email` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '邮箱',
  `user_nation` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '用户民族',
  `taobao_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '淘宝ID',
  `phone` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '电话',
  `person_birthday` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '生日',
  `profession` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '职业',
  `province` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '省份',
  `user_status` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '用户状态',
  `degree` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '学历',
  `user_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '用户类型',
  `zip` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '邮编',
  `address` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '地址',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_alipay_auth_info_U` (`user_id`) USING BTREE,
  KEY `index_sys_alipay_auth_info_T` (`open_id`) USING BTREE,
  KEY `index_sys_alipay_auth_info_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='支付宝授权记录表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_alipay_auth_info`
--

/*!40000 ALTER TABLE `sys_alipay_auth_info` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_alipay_auth_info` ENABLE KEYS */;

--
-- Table structure for table `sys_alipay_transaction`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_alipay_transaction` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `user_id` bigint NOT NULL COMMENT '用户Id',
  `trade_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '交易号',
  `out_trade_no` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '商户订单号',
  `total_amount` decimal(20,0) NOT NULL COMMENT '交易金额',
  `trade_status` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '交易状态',
  `finish_time` datetime DEFAULT NULL COMMENT '交易完成时间',
  `subject` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '交易标题',
  `body` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '交易描述',
  `buyer_logon_id` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '买家支付宝账号',
  `buyer_user_id` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '买家支付宝用户ID',
  `seller_user_id` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '卖家支付宝用户ID',
  `app_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '商户AppId',
  `extend_info` varchar(1024) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '交易扩展信息',
  `error_info` varchar(1024) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '交易扩展信息',
  `remark` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '交易备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_alipay_transaction_U` (`user_id`) USING BTREE,
  KEY `index_sys_alipay_transaction_T` (`trade_no`) USING BTREE,
  KEY `index_sys_alipay_transaction_O` (`out_trade_no`) USING BTREE,
  KEY `index_sys_alipay_transaction_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='支付宝交易记录表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_alipay_transaction`
--

/*!40000 ALTER TABLE `sys_alipay_transaction` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_alipay_transaction` ENABLE KEYS */;

--
-- Table structure for table `sys_code_gen`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_code_gen` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `author_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '作者姓名',
  `table_prefix` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '是否移除表前缀',
  `generate_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '生成方式',
  `config_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '库定位器名',
  `db_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '数据库库名',
  `db_type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '数据库类型',
  `connection_string` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '数据库链接',
  `table_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '数据库表名',
  `name_space` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '命名空间',
  `bus_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '业务名',
  `table_unique_config` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '表唯一字段配置',
  `generate_menu` tinyint(1) NOT NULL COMMENT '是否生成菜单',
  `menu_icon` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '菜单图标',
  `menu_pid` bigint DEFAULT NULL COMMENT '菜单编码',
  `page_path` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '页面目录',
  `print_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '支持打印类型',
  `print_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '打印模版名称',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_code_gen_B` (`bus_name`) USING BTREE,
  KEY `index_sys_code_gen_T` (`table_name`) USING BTREE,
  KEY `index_sys_code_gen_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='代码生成表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_code_gen`
--

/*!40000 ALTER TABLE `sys_code_gen` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_code_gen` ENABLE KEYS */;

--
-- Table structure for table `sys_code_gen_config`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_code_gen_config` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `code_gen_id` bigint NOT NULL COMMENT '主表Id',
  `column_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '字段名称',
  `column_key` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '主键',
  `property_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '属性名称',
  `column_length` int NOT NULL DEFAULT '0' COMMENT '字段数据长度',
  `column_comment` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '字段描述',
  `data_type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '数据库中类型',
  `net_type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT 'NET数据类型',
  `default_value` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '默认值',
  `effect_type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '作用类型',
  `fk_config_id` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '外键库标识',
  `fk_entity_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '外键实体名称',
  `fk_table_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '外键表名称',
  `fk_display_columns` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '外键显示字段',
  `fk_link_column_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '外键链接字段',
  `fk_column_net_type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '外键显示字段.NET类型',
  `pid_column` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '父级字段',
  `dict_type_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '字典编码',
  `query_type` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '查询方式',
  `whether_query` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '是否是查询条件',
  `whether_retract` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '列表是否缩进',
  `whether_required` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '是否必填',
  `whether_sortable` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '是否可排序',
  `whether_table` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '列表显示',
  `whether_add_update` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '增改',
  `whether_import` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '导入',
  `whether_common` varchar(8) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '是否通用字段',
  `order_no` int NOT NULL COMMENT '排序',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_code_gen_config_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='代码生成字段配置表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_code_gen_config`
--

/*!40000 ALTER TABLE `sys_code_gen_config` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_code_gen_config` ENABLE KEYS */;

--
-- Table structure for table `sys_config`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_config` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编码',
  `value` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '参数值',
  `sys_flag` int NOT NULL DEFAULT '1' COMMENT '是否是内置参数',
  `group_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '分组编码',
  `order_no` int NOT NULL DEFAULT '100' COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_sys_config_C` (`code`) USING BTREE,
  KEY `index_sys_config_N` (`name`) USING BTREE,
  KEY `index_sys_config_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统配置参数表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_config`
--

/*!40000 ALTER TABLE `sys_config` DISABLE KEYS */;
INSERT IGNORE INTO `sys_config` VALUES (1300000000101,'演示环境','sys_demo','False',1,'Default',10,'演示环境','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000111,'默认密码','sys_password','123456',1,'Default',20,'默认密码','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000121,'密码最大错误次数','sys_password_max_error_times','5',1,'Default',30,'允许密码最大输入错误次数','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000131,'日志保留天数','sys_log_retention_days','180',1,'Default',40,'日志保留天数（天）','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000141,'记录操作日志','sys_oplog','True',1,'Default',50,'是否记录操作日志','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000151,'单设备登录','sys_single_login','False',1,'Default',60,'是否开启单设备登录','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000152,'登入登出提醒','sys_login_out_reminder','False',1,'Default',60,'是否开启登入登出提醒','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000161,'登录二次验证','sys_second_ver','False',1,'Default',70,'是否开启登录二次验证','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000171,'图形验证码','sys_captcha','False',1,'Default',80,'是否开启图形验证码','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000172,'登录时隐藏租户','sys_hide_tenant_login','True',1,'Default',90,'登录时隐藏租户','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000181,'Token过期时间','sys_token_expire','10080',1,'Default',100,'Token过期时间（分钟）','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000191,'RefreshToken过期时间','sys_refresh_token_expire','20160',1,'Default',110,'刷新Token过期时间（分钟）（一般 refresh_token 的有效时间 > 2 * access_token 的有效时间）','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000201,'发送异常日志邮件','sys_error_mail','False',1,'Default',120,'是否发送异常日志邮件','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000211,'域登录验证','sys_domain_login','False',1,'Default',130,'是否开启域登录验证','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000221,'数据校验日志','sys_validation_log','True',1,'Default',140,'是否数据校验日志','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000231,'行政区域同步层级','sys_region_sync_level','3',1,'Default',150,'行政区域同步层级 1-省级,2-市级,3-区县级,4-街道级,5-村级','2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000241,'出库波次自动处理','wms_outbound_wave_auto_enabled','true',1,'Default',160,'关闭=现有人工流程；开启=按策略自动成波/自动下发出库设备任务','2026-11-24 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000242,'出库波次自动下发','wms_outbound_wave_auto_issue_enabled','true',1,'Default',161,'总开关开启后，波次达标是否自动推荐库位并创建出库设备任务','2026-11-24 00:00:00',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_config` ENABLE KEYS */;

--
-- Table structure for table `sys_dict_data`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_dict_data` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `dict_type_id` bigint NOT NULL COMMENT '字典类型Id',
  `label` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '显示文本',
  `value` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '值',
  `code` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编码',
  `name` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '名称',
  `tag_type` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '显示样式-标签颜色',
  `style_setting` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '显示样式-Style',
  `class_setting` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '显示样式-Class',
  `order_no` int NOT NULL DEFAULT '100' COMMENT '排序',
  `remark` varchar(2048) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `ext_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '拓展数据(保存业务功能的配置项)',
  `status` int NOT NULL DEFAULT '1' COMMENT '状态',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_sys_dict_data_TV` (`dict_type_id`,`value`) USING BTREE,
  KEY `index_sys_dict_data_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统字典值表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_dict_data`
--

/*!40000 ALTER TABLE `sys_dict_data` DISABLE KEYS */;
INSERT IGNORE INTO `sys_dict_data` VALUES (1300000000101,1300000000111,'输入框','Input',NULL,NULL,NULL,NULL,NULL,100,'输入框',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000102,1300000000111,'字典选择器','DictSelector',NULL,NULL,NULL,NULL,NULL,100,'字典选择器',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000103,1300000000111,'常量选择器','ConstSelector',NULL,NULL,NULL,NULL,NULL,100,'常量选择器',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000104,1300000000111,'枚举选择器','EnumSelector',NULL,NULL,NULL,NULL,NULL,100,'枚举选择器',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000105,1300000000111,'树选择器','ApiTreeSelector',NULL,NULL,NULL,NULL,NULL,100,'树选择器',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000106,1300000000111,'外键','ForeignKey',NULL,NULL,NULL,NULL,NULL,100,'外键',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000107,1300000000111,'数字输入框','InputNumber',NULL,NULL,NULL,NULL,NULL,100,'数字输入框',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000108,1300000000111,'时间选择','DatePicker',NULL,NULL,NULL,NULL,NULL,100,'时间选择',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000109,1300000000111,'文本域','InputTextArea',NULL,NULL,NULL,NULL,NULL,100,'文本域',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000110,1300000000111,'上传','Upload',NULL,NULL,NULL,NULL,NULL,100,'上传',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000111,1300000000111,'开关','Switch',NULL,NULL,NULL,NULL,NULL,100,'开关',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000112,1300000000111,'上传单文件','Upload_SingleFile',NULL,NULL,NULL,NULL,NULL,120,'上传单文件',NULL,1,'2026-10-28 17:17:24',NULL,NULL,NULL,NULL,NULL),(1300000000113,1300000000111,'富文本编辑器','Editor',NULL,NULL,NULL,NULL,NULL,130,'富文本编辑器',NULL,1,'2025-12-25 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000201,1300000000121,'等于','==',NULL,NULL,NULL,NULL,NULL,1,'等于',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000202,1300000000121,'模糊','like',NULL,NULL,NULL,NULL,NULL,1,'模糊',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000203,1300000000121,'大于','>',NULL,NULL,NULL,NULL,NULL,1,'大于',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000204,1300000000121,'小于','<',NULL,NULL,NULL,NULL,NULL,1,'小于',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000205,1300000000121,'不等于','!=',NULL,NULL,NULL,NULL,NULL,1,'不等于',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000206,1300000000121,'大于等于','>=',NULL,NULL,NULL,NULL,NULL,1,'大于等于',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000207,1300000000121,'小于等于','<=',NULL,NULL,NULL,NULL,NULL,1,'小于等于',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000208,1300000000121,'不为空','isNotNull',NULL,NULL,NULL,NULL,NULL,1,'不为空',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000209,1300000000121,'时间范围','~',NULL,NULL,NULL,NULL,NULL,1,'时间范围',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000301,1300000000131,'long','long',NULL,NULL,NULL,NULL,NULL,1,'long',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000302,1300000000131,'string','string',NULL,NULL,NULL,NULL,NULL,1,'string',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000303,1300000000131,'DateTime','DateTime',NULL,NULL,NULL,NULL,NULL,1,'DateTime',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000304,1300000000131,'bool','bool',NULL,NULL,NULL,NULL,NULL,1,'bool',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000305,1300000000131,'int','int',NULL,NULL,NULL,NULL,NULL,1,'int',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000306,1300000000131,'double','double',NULL,NULL,NULL,NULL,NULL,1,'double',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000307,1300000000131,'float','float',NULL,NULL,NULL,NULL,NULL,1,'float',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000308,1300000000131,'decimal','decimal',NULL,NULL,NULL,NULL,NULL,1,'decimal',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000309,1300000000131,'Guid','Guid',NULL,NULL,NULL,NULL,NULL,1,'Guid',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000310,1300000000131,'DateTimeOffset','DateTimeOffset',NULL,NULL,NULL,NULL,NULL,1,'DateTimeOffset',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000401,1300000000141,'下载压缩包','100',NULL,NULL,NULL,NULL,NULL,1,'下载压缩包',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000402,1300000000141,'下载压缩包(前端)','111',NULL,NULL,NULL,NULL,NULL,2,'下载压缩包(前端)',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000403,1300000000141,'下载压缩包(后端)','121',NULL,NULL,NULL,NULL,NULL,3,'下载压缩包(后端)',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000404,1300000000141,'生成到本项目','200',NULL,NULL,NULL,NULL,NULL,4,'生成到本项目',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000405,1300000000141,'生成到本项目(前端)','211',NULL,NULL,NULL,NULL,NULL,5,'生成到本项目(前端)',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000406,1300000000141,'生成到本项目(后端)','221',NULL,NULL,NULL,NULL,NULL,6,'生成到本项目(后端)',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000501,1300000000151,'EntityBaseId【基础实体Id】','EntityBaseId',NULL,NULL,NULL,NULL,NULL,1,'【基础实体Id】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000502,1300000000151,'EntityBase【基础实体】','EntityBase',NULL,NULL,NULL,NULL,NULL,1,'【基础实体】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000503,1300000000151,'EntityBaseDel【基础软删除实体】','EntityBaseDel',NULL,NULL,NULL,NULL,NULL,1,'【基础软删除实体】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000504,1300000000151,'EntityBaseOrg【机构实体】','EntityBaseOrg',NULL,NULL,NULL,NULL,NULL,1,'【机构实体】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000505,1300000000151,'EntityBaseOrgDel【机构软删除实体】','EntityBaseOrgDel',NULL,NULL,NULL,NULL,NULL,1,'【机构软删除实体】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000506,1300000000151,'EntityBaseTenantId【租户实体Id】','EntityBaseTenantId',NULL,NULL,NULL,NULL,NULL,1,'【租户实体Id】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000507,1300000000151,'EntityBaseTenant【租户实体】','EntityBaseTenant',NULL,NULL,NULL,NULL,NULL,1,'【租户实体】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000508,1300000000151,'EntityBaseTenantDel【租户软删除实体】','EntityBaseTenantDel',NULL,NULL,NULL,NULL,NULL,1,'【租户软删除实体】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000509,1300000000151,'EntityBaseTenantOrg【租户机构实体】','EntityBaseTenantOrg',NULL,NULL,NULL,NULL,NULL,1,'【租户机构实体】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000510,1300000000151,'EntityBaseTenantOrgDel【租户机构软删除实体】','EntityBaseTenantOrgDel',NULL,NULL,NULL,NULL,NULL,1,'【租户机构软删除实体】',NULL,1,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000601,1300000000161,'不需要','off',NULL,NULL,NULL,NULL,NULL,100,'不需要打印支持',NULL,1,'2023-12-04 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000602,1300000000161,'绑定打印模版','custom',NULL,NULL,NULL,NULL,NULL,101,'绑定打印模版',NULL,1,'2023-12-04 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000701,1300000000171,'集团','101',NULL,NULL,NULL,NULL,NULL,100,'集团',NULL,1,'2023-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000702,1300000000171,'公司','201',NULL,NULL,NULL,NULL,NULL,101,'公司',NULL,1,'2023-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000703,1300000000171,'部门','301',NULL,NULL,NULL,NULL,NULL,102,'部门',NULL,1,'2023-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000704,1300000000171,'区域','401',NULL,NULL,NULL,NULL,NULL,103,'区域',NULL,1,'2023-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000705,1300000000171,'组','501',NULL,NULL,NULL,NULL,NULL,104,'组',NULL,1,'2023-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000812,1300000000811,'托盘位','PALLET',NULL,NULL,'primary',NULL,NULL,100,'存放整托货物，上架推荐位取此类型',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000813,1300000000811,'箱位','BOX',NULL,NULL,'success',NULL,NULL,101,'存放料箱/纸箱',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000814,1300000000811,'地堆','FLOOR',NULL,NULL,'info',NULL,NULL,102,'地面堆存，收货暂存位取此类型',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000815,1300000000811,'拣选位','PICK',NULL,NULL,'warning',NULL,NULL,103,'摘果式拣选货位',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000816,1300000000811,'缓存库位','CACHE',NULL,NULL,'info',NULL,NULL,104,'立库出入库口/临时周转位，不作为上架推荐目标；占位托盘可先出库到此类型库位',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000822,1300000000821,'可用','AVAILABLE',NULL,NULL,'success',NULL,NULL,100,'正常参与上架/拣选',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000823,1300000000821,'禁用','DISABLED',NULL,NULL,'info',NULL,NULL,101,'不参与任何推荐',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000824,1300000000821,'锁定','LOCKED',NULL,NULL,'danger',NULL,NULL,102,'盘点/维修等临时锁定',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000832,1300000000831,'合格','PASS',NULL,NULL,'success',NULL,NULL,100,'质检通过，正常参与上架/拣选',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000833,1300000000831,'待检','HOLD',NULL,NULL,'warning',NULL,NULL,101,'暂扣待检，不参与分配',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000834,1300000000831,'不合格','NG',NULL,NULL,'danger',NULL,NULL,102,'质检不合格，转不良品区处理',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000842,1300000000841,'先进先出','FIFO',NULL,NULL,'primary',NULL,NULL,100,'按入库时间先后分配',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000843,1300000000841,'先到期先出','FEFO',NULL,NULL,'success',NULL,NULL,101,'按失效日期先后分配（效期管理）',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000844,1300000000841,'就近分配','NEAREST',NULL,NULL,'warning',NULL,NULL,102,'按距离目标库位最近分配（出入库动线最优）',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000845,1300000000841,'人工指定','MANUAL',NULL,NULL,'info',NULL,NULL,103,'由人工选择库位，不做自动推荐',NULL,1,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(864312710041669,901426632891,'会员','666','Member',NULL,NULL,NULL,NULL,676,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041670,901426632891,'普通账号','777','NormalUser',NULL,NULL,NULL,NULL,787,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041671,901426632891,'系统管理员','888','SysAdmin',NULL,NULL,NULL,NULL,898,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041672,901426632891,'超级管理员','999','SuperAdmin',NULL,NULL,NULL,NULL,1009,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041673,900025850608,'内存缓存','0','Memory',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041674,900025850608,'Redis缓存','1','Redis',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041675,901460010142,'身份证','0','IdCard',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041676,901460010142,'护照','1','PassportCard',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041677,901460010142,'出生证','2','BirthCard',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041678,901460010142,'港澳台通行证','3','GatCard',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041679,901460010142,'外国人居留证','4','ForeignCard',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041680,901460010142,'营业执照','5','License',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041681,901696707090,'MD5','0','MD5',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041682,901696707090,'SM2','1','SM2',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041683,901696707090,'SM4','2','SM4',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041684,901277327244,'其他','0','Level0',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041685,901277327244,'文盲','1','Level1',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041686,901277327244,'小学','2','Level2',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041687,901277327244,'初中','3','Level3',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041688,901277327244,'普通高中','4','Level4',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041689,901277327244,'技工学校','5','Level5',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041690,901277327244,'职业教育','6','Level6',NULL,NULL,NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041691,901277327244,'职业高中','7','Level7',NULL,NULL,NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041692,901277327244,'中等专科','8','Level8',NULL,NULL,NULL,NULL,18,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041693,901277327244,'大学专科','9','Level9',NULL,NULL,NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041694,901277327244,'大学本科','10','Level10',NULL,NULL,NULL,NULL,20,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041695,901277327244,'硕士研究生','11','Level11',NULL,NULL,NULL,NULL,21,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041696,901277327244,'博士研究生','12','Level12',NULL,NULL,NULL,NULL,22,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041697,901394042857,'其它','0','Other',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041698,901394042857,'增加','1','Add',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041699,901394042857,'删除','2','Delete',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041700,901394042857,'编辑','3','Edit',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041701,901394042857,'更新','4','Update',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041702,901394042857,'查询','5','Query',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041703,901394042857,'详情','6','Detail',NULL,NULL,NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041704,901394042857,'树','7','Tree',NULL,NULL,NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041705,901394042857,'导入','8','Import',NULL,NULL,NULL,NULL,18,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041706,901394042857,'导出','9','Export',NULL,NULL,NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041707,901394042857,'授权','10','Grant',NULL,NULL,NULL,NULL,20,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041708,901394042857,'强退','11','Force',NULL,NULL,NULL,NULL,21,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041709,901394042857,'清空','12','Clean',NULL,NULL,NULL,NULL,22,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041710,900886078622,'全部数据','1','All',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041711,900886078622,'本部门及以下数据','2','DeptChild',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041712,900886078622,'本部门数据','3','Dept',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041713,900886078622,'仅本人数据','4','Self',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041714,900886078622,'自定义数据','5','Define',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041715,901632068711,'单聊','0','SingleChat',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041716,901632068711,'群聊','1','GroupChat',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041717,900092839245,'从左到右','1','Ltr',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041718,900092839245,'从右到左','2','Rtl',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041719,900242555857,'BasicAuthentication','1','Basic',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041720,900242555857,'ApiKey','2','ApiKey',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041721,900242555857,'Base64ApiKey','3','Base64ApiKey',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041722,900242555857,'None','4','None',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041723,900601106611,'Logging','0','Logging',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041724,900601106611,'Business','1','Business',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041725,901952120918,'并且','0','And',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041726,901952120918,'或者','1','Or',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710041727,901952120918,'异或','2','Xor',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045765,902098465494,'等于','0','EQ',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045766,902098465494,'不等于','1','NEQ',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045767,902098465494,'小于','2','LT',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045768,902098465494,'小于等于','3','LTE',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045769,902098465494,'大于','4','GT',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045770,902098465494,'大于等于','5','GTE',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045771,902098465494,'开始包含','6','StartsWith',NULL,NULL,NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045772,902098465494,'末尾包含','7','EndsWith',NULL,NULL,NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045773,902098465494,'包含','8','Contains',NULL,NULL,NULL,NULL,18,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045774,900683932145,'未完成','0','UnFinish',NULL,'danger',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045775,900683932145,'已完成','1','Finish',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045776,900037915033,'未知','0','Unknown',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045777,900037915033,'男性','1','Male',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045778,900037915033,'女性','2','Female',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045779,901382342254,'已发布','1','Published',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045780,901382342254,'未发布','-1','UnPublish',NULL,NULL,NULL,NULL,9,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045781,901362501059,'HTTP \"GET\" method.','0','Get',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045782,901362501059,'HTTP \"POST\" method.','1','Post',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045783,901362501059,' HTTP \"PUT\" method.','2','Put',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045784,901362501059,'HTTP \"DELETE\" method.','3','Delete',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045785,901362501059,'HTTP \"PATCH\" method. ','4','Patch',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045786,901362501059,'HTTP \"HEAD\" method.','5','Head',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045787,901362501059,'HTTP \"OPTIONS\" method.','6','Options',NULL,NULL,NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045788,901362501059,' HTTP \"TRACE\" method.','7','Trace',NULL,NULL,NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045789,901362501059,'HTTP \"CONNECT\" method.','8','Connect',NULL,NULL,NULL,NULL,18,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045790,900399783383,'内置','0','BuiltIn',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045791,900399783383,'脚本','1','Script',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045792,900399783383,'HTTP请求','2','Http',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045793,900749106485,'在职','1','On',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045794,900749106485,'离职','2','Off',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045795,900749106485,'请假','3','Leave',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045796,900749106485,'其他','4','Other',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045797,901103067372,'PC模式','1','PC',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045798,901103067372,'APP','2','APP',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045799,900813757377,'PC登录','1','Login',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045800,900813757377,'PC退出','2','Logout',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045801,900813757377,'PC注册','3','Register',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045802,900702268820,'未婚','1','UnMarried',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045803,900702268820,'已婚','2','Married',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045804,900702268820,'离异','3','Divorce',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045805,900702268820,'再婚','4','Remarry',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045806,900702268820,'丧偶','5','Widowed',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045807,900702268820,'未知','6','None',NULL,NULL,NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045808,901205745245,'目录','1','Dir',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045809,901205745245,'菜单','2','Menu',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045810,901205745245,'按钮','3','Btn',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045811,900143604399,'消息','0','Info',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045812,900143604399,'成功','1','Success',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045813,900143604399,'警告','2','Warning',NULL,'warning',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045814,900143604399,'错误','3','Error',NULL,'danger',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045815,900676877585,'汉族','1','HanZu',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045816,900676877585,'壮族','2','ZhuangZu',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045817,900676877585,'满族','3','ManZu',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045818,900676877585,'回族','4','HuiZu',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045819,900676877585,'苗族','5','MiaoZu',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045820,900676877585,'维吾尔族','6','WeiWuErZu',NULL,NULL,NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045821,900676877585,'土家族','7','TuJiaZu',NULL,NULL,NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045822,900676877585,'彝族','8','YiZu',NULL,NULL,NULL,NULL,18,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710045823,900676877585,'蒙古族','9','MengGuZu',NULL,NULL,NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049861,900676877585,'藏族','10','ZangZu',NULL,NULL,NULL,NULL,20,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049862,900676877585,'布依族','11','BuYiZu',NULL,NULL,NULL,NULL,21,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049863,900676877585,'侗族','12','DongZu',NULL,NULL,NULL,NULL,22,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049864,900676877585,'瑶族','13','YaoZu',NULL,NULL,NULL,NULL,23,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049865,900676877585,'朝鲜族','14','ChaoXianZu',NULL,NULL,NULL,NULL,24,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049866,900676877585,'白族','15','BaiZu',NULL,NULL,NULL,NULL,25,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049867,900676877585,'哈尼族','16','HaNiZu',NULL,NULL,NULL,NULL,26,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049868,900676877585,'哈萨克族','17','HaSaKeZu',NULL,NULL,NULL,NULL,27,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049869,900676877585,'黎族','18','LiZu',NULL,NULL,NULL,NULL,28,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049870,900676877585,'傣族','19','DaiZu',NULL,NULL,NULL,NULL,29,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049871,900676877585,'畲族','20','SheZu',NULL,NULL,NULL,NULL,30,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049872,900676877585,'傈僳族','21','LiSuZu',NULL,NULL,NULL,NULL,31,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049873,900676877585,'仡佬族','22','GeLaoZu',NULL,NULL,NULL,NULL,32,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049874,900676877585,'拉祜族','23','LaHuZu',NULL,NULL,NULL,NULL,33,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049875,900676877585,'东乡族','24','DongXiangZu',NULL,NULL,NULL,NULL,34,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049876,900676877585,'纳西族','25','NaXiZu',NULL,NULL,NULL,NULL,35,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049877,900676877585,'景颇族','26','JingPoZu',NULL,NULL,NULL,NULL,36,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049878,900676877585,'柯尔克孜族','27','KeErKeZiZu',NULL,NULL,NULL,NULL,37,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049879,900676877585,'土族','28','TuZu',NULL,NULL,NULL,NULL,38,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049880,900676877585,'达斡尔族','29','DaWoErZu',NULL,NULL,NULL,NULL,39,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049881,900676877585,'仫佬族','30','MuLaoZu',NULL,NULL,NULL,NULL,40,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049882,900676877585,'羌族','31','QiangZu',NULL,NULL,NULL,NULL,41,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049883,900676877585,'布朗族','32','BuLangZu',NULL,NULL,NULL,NULL,42,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049884,900676877585,'撒拉族','33','SaLaZu',NULL,NULL,NULL,NULL,43,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049885,900676877585,'毛南族','34','MaoNanZu',NULL,NULL,NULL,NULL,44,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049886,900676877585,'仡族','35','GeZu',NULL,NULL,NULL,NULL,45,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049887,900676877585,'锡伯族','36','XiBoZu',NULL,NULL,NULL,NULL,46,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049888,900676877585,'阿昌族','37','AChangZu',NULL,NULL,NULL,NULL,47,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049889,900676877585,'普米族','38','PuMiZu',NULL,NULL,NULL,NULL,48,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049890,900676877585,'塔吉克族','39','TaJiKeZu',NULL,NULL,NULL,NULL,49,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049891,900676877585,'怒族','40','NuZu',NULL,NULL,NULL,NULL,50,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049892,900676877585,'乌孜别克族','41','WuZiBieKeZu',NULL,NULL,NULL,NULL,51,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049893,900676877585,'俄罗斯族','42','ELuoSiZu',NULL,NULL,NULL,NULL,52,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049894,900676877585,'鄂温克族','43','EwenKeZu',NULL,NULL,NULL,NULL,53,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049895,900676877585,'德昂族','44','DeAngZu',NULL,NULL,NULL,NULL,54,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049896,900676877585,'保安族','45','BaoAnZu',NULL,NULL,NULL,NULL,55,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049897,900676877585,'裕固族','46','YuGuZu',NULL,NULL,NULL,NULL,56,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049898,900676877585,'京族','47','JingZu',NULL,NULL,NULL,NULL,57,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049899,900676877585,'塔塔尔族','48','TaTaErZu',NULL,NULL,NULL,NULL,58,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049900,900676877585,'独龙族','49','DuLongZu',NULL,NULL,NULL,NULL,59,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049901,900676877585,'鄂伦春族','50','ELunChunZu',NULL,NULL,NULL,NULL,60,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049902,900676877585,'赫哲族','51','HeZheZu',NULL,NULL,NULL,NULL,61,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049903,900676877585,'门巴族','52','MenBaZu',NULL,NULL,NULL,NULL,62,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049904,900676877585,'珞巴族','53','LuoBaZu',NULL,NULL,NULL,NULL,63,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049905,900676877585,'高山族','54','GaoShanZu',NULL,NULL,NULL,NULL,64,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049906,900676877585,'佤族','55','WaZu',NULL,NULL,NULL,NULL,65,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049907,900676877585,'基诺族','56','JiNuoZu',NULL,NULL,NULL,NULL,66,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049908,900898751682,'草稿','0','DRAFT',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049909,900898751682,'发布','1','PUBLIC',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049910,900898751682,'撤回','2','CANCEL',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049911,900898751682,'删除','3','DELETED',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049912,900811705456,'通知','1','NOTICE',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049913,900811705456,'公告','2','ANNOUNCEMENT',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049914,901736303987,'未读','0','UNREAD',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049915,901736303987,'已读','1','READ',NULL,'info',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049916,902122706326,'CpuUsage','1','CpuUsage',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049917,902122706326,'MemoryUsage','2','MemoryUsage',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049918,902122706326,'GcCollections','3','GcCollections',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710049919,902122706326,'ThreadCount','4','ThreadCount',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053957,902122706326,'HandleCount','5','HandleCount',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053958,901096076395,'微信公众号','1','微信公众号',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053959,901096076395,'微信小程序','2','微信小程序',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053960,901096076395,'QQ','3','QQ',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053961,901096076395,'支付宝','4','Alipay',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053962,901096076395,'Gitee','5','Gitee',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053963,901391628403,'浏览器打印','1','Browser',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053964,901391628403,'客户端打印','2','Client',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053965,901793848359,'Run','0','Run',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053966,901793848359,'Get','1','Get',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053967,901793848359,'Post','2','Post',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053968,901793848359,'Put','3','Put',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053969,901793848359,'Delete','4','Delete',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053970,900211426270,'启用','1','Enable',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053971,900211426270,'停用','2','Disable',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053972,901048109414,'通知','1','Notice',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053973,901048109414,'短信','2','SMS',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053974,901048109414,'邮件','3','Email',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053975,901048109414,'微信','4','Wechat',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053976,901048109414,'钉钉','5','DingTalk',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053977,901048109414,'企业微信','7','WeChatWork',NULL,NULL,NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053978,901371906800,'ID隔离','0','Id',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053979,901371906800,'库隔离','1','Db',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053980,900456934591,'请求成功','0','请求成功',NULL,NULL,NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053981,900456934591,'工商数据返回_企业已注销','101','工商数据返回_企业已注销',NULL,NULL,NULL,NULL,111,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053982,900456934591,'工商数据返回_企业不存在或企业信息未更新','102','工商数据返回_企业不存在或企业信息未更新',NULL,NULL,NULL,NULL,112,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053983,900456934591,'工商数据返回_企业法定代表人姓名不一致','103','工商数据返回_企业法定代表人姓名不一致',NULL,NULL,NULL,NULL,113,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053984,900456934591,'工商数据返回_企业法定代表人身份证号码不一致','104','工商数据返回_企业法定代表人身份证号码不一致',NULL,NULL,NULL,NULL,114,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053985,900456934591,'法定代表人身份证号码_工商数据未更新_请5_15个工作日之后尝试','105','法定代表人身份证号码_工商数据未更新_请5_15个工作日之后尝试',NULL,NULL,NULL,NULL,115,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053986,900456934591,'工商数据返回_企业信息或法定代表人信息不一致','1000','工商数据返回_企业信息或法定代表人信息不一致',NULL,NULL,NULL,NULL,1010,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053987,900456934591,'对方不是粉丝','10700','对方不是粉丝',NULL,NULL,NULL,NULL,10710,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053988,900456934591,'发送消息失败_对方关闭了接收消息','10703','发送消息失败_对方关闭了接收消息',NULL,NULL,NULL,NULL,10713,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053989,900456934591,'发送消息失败_48小时内用户未互动','10706','发送消息失败_48小时内用户未互动',NULL,NULL,NULL,NULL,10716,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053990,900456934591,'POST参数非法','20002','POST参数非法',NULL,NULL,NULL,NULL,20012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053991,900456934591,'获取access_token时AppSecret错误或者access_token无效','40001','获取access_token时AppSecret错误或者access_token无效',NULL,NULL,NULL,NULL,40011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053992,900456934591,'不合法的凭证类型','40002','不合法的凭证类型',NULL,NULL,NULL,NULL,40012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053993,900456934591,'不合法的OpenID','40003','不合法的OpenID',NULL,NULL,NULL,NULL,40013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053994,900456934591,'不合法的媒体文件类型','40004','不合法的媒体文件类型',NULL,NULL,NULL,NULL,40014,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053995,900456934591,'不合法的文件类型','40005','不合法的文件类型',NULL,NULL,NULL,NULL,40015,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053996,900456934591,'不合法的文件大小','40006','不合法的文件大小',NULL,NULL,NULL,NULL,40016,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053997,900456934591,'不合法的媒体文件id','40007','不合法的媒体文件id',NULL,NULL,NULL,NULL,40017,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053998,900456934591,'不合法的消息类型_40008','40008','不合法的消息类型_40008',NULL,NULL,NULL,NULL,40018,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710053999,900456934591,'不合法的图片文件大小','40009','不合法的图片文件大小',NULL,NULL,NULL,NULL,40019,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054000,900456934591,'不合法的语音文件大小','40010','不合法的语音文件大小',NULL,NULL,NULL,NULL,40020,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054001,900456934591,'不合法的视频文件大小','40011','不合法的视频文件大小',NULL,NULL,NULL,NULL,40021,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054002,900456934591,'不合法的缩略图文件大小','40012','不合法的缩略图文件大小',NULL,NULL,NULL,NULL,40022,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054003,900456934591,'不合法的APPID','40013','不合法的APPID',NULL,NULL,NULL,NULL,40023,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054004,900456934591,'不合法的access_token','40014','不合法的access_token',NULL,NULL,NULL,NULL,40024,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054005,900456934591,'不合法的菜单类型','40015','不合法的菜单类型',NULL,NULL,NULL,NULL,40025,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054006,900456934591,'不合法的按钮个数1','40016','不合法的按钮个数1',NULL,NULL,NULL,NULL,40026,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054007,900456934591,'不合法的按钮个数2','40017','不合法的按钮个数2',NULL,NULL,NULL,NULL,40027,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054008,900456934591,'不合法的按钮名字长度','40018','不合法的按钮名字长度',NULL,NULL,NULL,NULL,40028,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054009,900456934591,'不合法的按钮KEY长度','40019','不合法的按钮KEY长度',NULL,NULL,NULL,NULL,40029,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054010,900456934591,'不合法的按钮URL长度','40020','不合法的按钮URL长度',NULL,NULL,NULL,NULL,40030,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054011,900456934591,'不合法的菜单版本号','40021','不合法的菜单版本号',NULL,NULL,NULL,NULL,40031,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054012,900456934591,'不合法的子菜单级数','40022','不合法的子菜单级数',NULL,NULL,NULL,NULL,40032,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054013,900456934591,'不合法的子菜单按钮个数','40023','不合法的子菜单按钮个数',NULL,NULL,NULL,NULL,40033,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054014,900456934591,'不合法的子菜单按钮类型','40024','不合法的子菜单按钮类型',NULL,NULL,NULL,NULL,40034,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710054015,900456934591,'不合法的子菜单按钮名字长度','40025','不合法的子菜单按钮名字长度',NULL,NULL,NULL,NULL,40035,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058053,900456934591,'不合法的子菜单按钮KEY长度','40026','不合法的子菜单按钮KEY长度',NULL,NULL,NULL,NULL,40036,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058054,900456934591,'不合法的子菜单按钮URL长度','40027','不合法的子菜单按钮URL长度',NULL,NULL,NULL,NULL,40037,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058055,900456934591,'不合法的自定义菜单使用用户','40028','不合法的自定义菜单使用用户',NULL,NULL,NULL,NULL,40038,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058056,900456934591,'不合法的oauth_code','40029','不合法的oauth_code',NULL,NULL,NULL,NULL,40039,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058057,900456934591,'不合法的refresh_token','40030','不合法的refresh_token',NULL,NULL,NULL,NULL,40040,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058058,900456934591,'不合法的openid列表','40031','不合法的openid列表',NULL,NULL,NULL,NULL,40041,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058059,900456934591,'不合法的openid列表长度','40032','不合法的openid列表长度',NULL,NULL,NULL,NULL,40042,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058060,900456934591,'不合法的请求字符不能包含uxxxx格式的字符','40033','不合法的请求字符不能包含uxxxx格式的字符',NULL,NULL,NULL,NULL,40043,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058061,900456934591,'不合法的参数','40035','不合法的参数',NULL,NULL,NULL,NULL,40045,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058062,900456934591,'template_id不正确','40037','template_id不正确',NULL,NULL,NULL,NULL,40047,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058063,900456934591,'不合法的请求格式','40038','不合法的请求格式',NULL,NULL,NULL,NULL,40048,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058064,900456934591,'不合法的URL长度','40039','不合法的URL长度',NULL,NULL,NULL,NULL,40049,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058065,900456934591,'不合法的分组id','40050','不合法的分组id',NULL,NULL,NULL,NULL,40060,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058066,900456934591,'分组名字不合法','40051','分组名字不合法',NULL,NULL,NULL,NULL,40061,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058067,900456934591,'输入参数有误','40097','输入参数有误',NULL,NULL,NULL,NULL,40107,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058068,900456934591,'appsecret不正确','40125','appsecret不正确',NULL,NULL,NULL,NULL,40135,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058069,900456934591,'调用接口的IP地址不在白名单中','40164','调用接口的IP地址不在白名单中',NULL,NULL,NULL,NULL,40174,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058070,900456934591,'参数path填写错误','40165','参数path填写错误',NULL,NULL,NULL,NULL,40175,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058071,900456934591,'小程序Appid不存在','40166','小程序Appid不存在',NULL,NULL,NULL,NULL,40176,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058072,900456934591,'参数query填写错误','40212','参数query填写错误',NULL,NULL,NULL,NULL,40222,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058073,900456934591,'缺少access_token参数','41001','缺少access_token参数',NULL,NULL,NULL,NULL,41011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058074,900456934591,'缺少appid参数','41002','缺少appid参数',NULL,NULL,NULL,NULL,41012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058075,900456934591,'缺少refresh_token参数','41003','缺少refresh_token参数',NULL,NULL,NULL,NULL,41013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058076,900456934591,'缺少secret参数','41004','缺少secret参数',NULL,NULL,NULL,NULL,41014,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058077,900456934591,'缺少多媒体文件数据','41005','缺少多媒体文件数据',NULL,NULL,NULL,NULL,41015,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058078,900456934591,'缺少media_id参数','41006','缺少media_id参数',NULL,NULL,NULL,NULL,41016,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058079,900456934591,'缺少子菜单数据','41007','缺少子菜单数据',NULL,NULL,NULL,NULL,41017,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058080,900456934591,'缺少oauth_code','41008','缺少oauth_code',NULL,NULL,NULL,NULL,41018,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058081,900456934591,'缺少openid','41009','缺少openid',NULL,NULL,NULL,NULL,41019,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058082,900456934591,'form_id不正确_或者过期','41028','form_id不正确_或者过期',NULL,NULL,NULL,NULL,41038,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058083,900456934591,'form_id已被使用','41029','form_id已被使用',NULL,NULL,NULL,NULL,41039,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058084,900456934591,'page不正确','41030','page不正确',NULL,NULL,NULL,NULL,41040,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058085,900456934591,'access_token超时','42001','access_token超时',NULL,NULL,NULL,NULL,42011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058086,900456934591,'refresh_token超时','42002','refresh_token超时',NULL,NULL,NULL,NULL,42012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058087,900456934591,'oauth_code超时','42003','oauth_code超时',NULL,NULL,NULL,NULL,42013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058088,900456934591,'需要GET请求','43001','需要GET请求',NULL,NULL,NULL,NULL,43011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058089,900456934591,'需要POST请求','43002','需要POST请求',NULL,NULL,NULL,NULL,43012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058090,900456934591,'需要HTTPS请求','43003','需要HTTPS请求',NULL,NULL,NULL,NULL,43013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058091,900456934591,'需要接收者关注','43004','需要接收者关注',NULL,NULL,NULL,NULL,43014,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058092,900456934591,'需要好友关系','43005','需要好友关系',NULL,NULL,NULL,NULL,43015,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058093,900456934591,'用户拒绝接受消息','43101','用户拒绝接受消息',NULL,NULL,NULL,NULL,43111,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058094,900456934591,'没有权限','43104','没有权限',NULL,NULL,NULL,NULL,43114,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058095,900456934591,'多媒体文件为空','44001','多媒体文件为空',NULL,NULL,NULL,NULL,44011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058096,900456934591,'POST的数据包为空','44002','POST的数据包为空',NULL,NULL,NULL,NULL,44012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058097,900456934591,'图文消息内容为空','44003','图文消息内容为空',NULL,NULL,NULL,NULL,44013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058098,900456934591,'文本消息内容为空','44004','文本消息内容为空',NULL,NULL,NULL,NULL,44014,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058099,900456934591,'多媒体文件大小超过限制','45001','多媒体文件大小超过限制',NULL,NULL,NULL,NULL,45011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058100,900456934591,'消息内容超过限制','45002','消息内容超过限制',NULL,NULL,NULL,NULL,45012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058101,900456934591,'标题字段超过限制','45003','标题字段超过限制',NULL,NULL,NULL,NULL,45013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058102,900456934591,'描述字段超过限制','45004','描述字段超过限制',NULL,NULL,NULL,NULL,45014,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058103,900456934591,'链接字段超过限制','45005','链接字段超过限制',NULL,NULL,NULL,NULL,45015,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058104,900456934591,'图片链接字段超过限制','45006','图片链接字段超过限制',NULL,NULL,NULL,NULL,45016,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058105,900456934591,'语音播放时间超过限制','45007','语音播放时间超过限制',NULL,NULL,NULL,NULL,45017,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058106,900456934591,'图文消息超过限制','45008','图文消息超过限制',NULL,NULL,NULL,NULL,45018,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058107,900456934591,'接口调用超过限制','45009','接口调用超过限制',NULL,NULL,NULL,NULL,45019,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058108,900456934591,'创建菜单个数超过限制','45010','创建菜单个数超过限制',NULL,NULL,NULL,NULL,45020,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058109,900456934591,'回复时间超过限制','45015','回复时间超过限制',NULL,NULL,NULL,NULL,45025,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058110,900456934591,'系统分组不允许修改','45016','系统分组不允许修改',NULL,NULL,NULL,NULL,45026,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710058111,900456934591,'分组名字过长','45017','分组名字过长',NULL,NULL,NULL,NULL,45027,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062149,900456934591,'分组数量超过上限','45018','分组数量超过上限',NULL,NULL,NULL,NULL,45028,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062150,900456934591,'超出响应数量限制','45047','超出响应数量限制',NULL,NULL,NULL,NULL,45057,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062151,900456934591,'创建的标签数过多请注意不能超过100个','45056','创建的标签数过多请注意不能超过100个',NULL,NULL,NULL,NULL,45066,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062152,900456934591,'标签名非法请注意不能和其他标签重名','45157','标签名非法请注意不能和其他标签重名',NULL,NULL,NULL,NULL,45167,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062153,900456934591,'标签名长度超过30个字节','45158','标签名长度超过30个字节',NULL,NULL,NULL,NULL,45168,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062154,900456934591,'不存在媒体数据','46001','不存在媒体数据',NULL,NULL,NULL,NULL,46011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062155,900456934591,'不存在的菜单版本','46002','不存在的菜单版本',NULL,NULL,NULL,NULL,46012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062156,900456934591,'不存在的菜单数据','46003','不存在的菜单数据',NULL,NULL,NULL,NULL,46013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062157,900456934591,'解析JSON_XML内容错误','47001','解析JSON_XML内容错误',NULL,NULL,NULL,NULL,47011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062158,900456934591,'模板参数不准确','47003','模板参数不准确',NULL,NULL,NULL,NULL,47013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062159,900456934591,'api功能未授权','48001','api功能未授权',NULL,NULL,NULL,NULL,48011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062160,900456934591,'用户未授权该api','50001','用户未授权该api',NULL,NULL,NULL,NULL,50011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062161,900456934591,'名称格式不合法','53010','名称格式不合法',NULL,NULL,NULL,NULL,53020,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062162,900456934591,'名称检测命中频率限制','53011','名称检测命中频率限制',NULL,NULL,NULL,NULL,53021,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062163,900456934591,'禁止使用该名称','53012','禁止使用该名称',NULL,NULL,NULL,NULL,53022,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062164,900456934591,'公众号_名称与已有公众号名称重复_小程序_该名称与已有小程序名称重复','53013','公众号_名称与已有公众号名称重复_小程序_该名称与已有小程序名称重复',NULL,NULL,NULL,NULL,53023,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062165,900456934591,'公众号_公众号已有_名称A_时_需与该帐号相同主体才可申请_名称A_小程序_小程序已有_名称A_时_需与该帐号相同主体才可申请_名称A_','53014','公众号_公众号已有_名称A_时_需与该帐号相同主体才可申请_名称A_小程序_小程序已有_名称A_时_需与该帐号相同主体才可申请_名称A_',NULL,NULL,NULL,NULL,53024,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062166,900456934591,'公众号_该名称与已有小程序名称重复_需与该小程序帐号相同主体才可申请_小程序_该名称与已有公众号名称重复_需与该公众号帐号相同主体才可申请','53015','公众号_该名称与已有小程序名称重复_需与该小程序帐号相同主体才可申请_小程序_该名称与已有公众号名称重复_需与该公众号帐号相同主体才可申请',NULL,NULL,NULL,NULL,53025,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062167,900456934591,'公众号_该名称与已有多个小程序名称重复_暂不支持申请_小程序_该名称与已有多个公众号名称重复_暂不支持申请','53016','公众号_该名称与已有多个小程序名称重复_暂不支持申请_小程序_该名称与已有多个公众号名称重复_暂不支持申请',NULL,NULL,NULL,NULL,53026,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062168,900456934591,'公众号_小程序已有_名称A_时_需与该帐号相同主体才可申请_名称A_小程序_公众号已有_名称A_时_需与该帐号相同主体才可申请_名称A','53017','公众号_小程序已有_名称A_时_需与该帐号相同主体才可申请_名称A_小程序_公众号已有_名称A_时_需与该帐号相同主体才可申请_名称A',NULL,NULL,NULL,NULL,53027,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062169,900456934591,'名称命中微信号','53018','名称命中微信号',NULL,NULL,NULL,NULL,53028,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062170,900456934591,'名称在保护期内','53019','名称在保护期内',NULL,NULL,NULL,NULL,53029,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062171,900456934591,'法人姓名与微信号不一致','61070','法人姓名与微信号不一致',NULL,NULL,NULL,NULL,61080,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062172,900456934591,'系统错误system_error','61450','系统错误system_error',NULL,NULL,NULL,NULL,61460,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062173,900456934591,'参数错误invalid_parameter','61451','参数错误invalid_parameter',NULL,NULL,NULL,NULL,61461,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062174,900456934591,'无效客服账号invalid_kf_account','61452','无效客服账号invalid_kf_account',NULL,NULL,NULL,NULL,61462,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062175,900456934591,'客服帐号已存在kf_account_exsited','61453','客服帐号已存在kf_account_exsited',NULL,NULL,NULL,NULL,61463,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062176,900456934591,'客服帐号名长度超过限制','61454','客服帐号名长度超过限制',NULL,NULL,NULL,NULL,61464,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062177,900456934591,'客服帐号名包含非法字符','61455','客服帐号名包含非法字符',NULL,NULL,NULL,NULL,61465,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062178,900456934591,'客服帐号个数超过限制','61456','客服帐号个数超过限制',NULL,NULL,NULL,NULL,61466,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062179,900456934591,'无效头像文件类型invalid_file_type','61457','无效头像文件类型invalid_file_type',NULL,NULL,NULL,NULL,61467,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062180,900456934591,'日期格式错误','61500','日期格式错误',NULL,NULL,NULL,NULL,61510,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062181,900456934591,'日期范围错误','61501','日期范围错误',NULL,NULL,NULL,NULL,61511,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062182,900456934591,'发送消息失败_该用户已被加入黑名单_无法向此发送消息','62751','发送消息失败_该用户已被加入黑名单_无法向此发送消息',NULL,NULL,NULL,NULL,62761,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062183,900456934591,'门店不存在','65115','门店不存在',NULL,NULL,NULL,NULL,65125,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062184,900456934591,'该门店状态不允许更新','65118','该门店状态不允许更新',NULL,NULL,NULL,NULL,65128,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062185,900456934591,'标签格式错误','85006','标签格式错误',NULL,NULL,NULL,NULL,85016,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062186,900456934591,'页面路径错误','85007','页面路径错误',NULL,NULL,NULL,NULL,85017,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062187,900456934591,'类目填写错误','85008','类目填写错误',NULL,NULL,NULL,NULL,85018,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062188,900456934591,'已经有正在审核的版本','85009','已经有正在审核的版本',NULL,NULL,NULL,NULL,85019,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062189,900456934591,'item_list有项目为空','85010','item_list有项目为空',NULL,NULL,NULL,NULL,85020,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062190,900456934591,'标题填写错误','85011','标题填写错误',NULL,NULL,NULL,NULL,85021,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062191,900456934591,'无效的审核id','85012','无效的审核id',NULL,NULL,NULL,NULL,85022,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062192,900456934591,'版本输入错误','85015','版本输入错误',NULL,NULL,NULL,NULL,85025,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062193,900456934591,'没有审核版本','85019','没有审核版本',NULL,NULL,NULL,NULL,85029,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062194,900456934591,'审核状态未满足发布','85020','审核状态未满足发布',NULL,NULL,NULL,NULL,85030,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062195,900456934591,'状态不可变','85021','状态不可变',NULL,NULL,NULL,NULL,85031,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062196,900456934591,'action非法','85022','action非法',NULL,NULL,NULL,NULL,85032,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062197,900456934591,'审核列表填写的项目数不在1到5以内','85023','审核列表填写的项目数不在1到5以内',NULL,NULL,NULL,NULL,85033,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062198,900456934591,'需要补充相应资料_填写org_code和other_files参数','85024','需要补充相应资料_填写org_code和other_files参数',NULL,NULL,NULL,NULL,85034,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062199,900456934591,'管理员手机登记数量已超过上限','85025','管理员手机登记数量已超过上限',NULL,NULL,NULL,NULL,85035,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062200,900456934591,'该微信号已绑定5个管理员','85026','该微信号已绑定5个管理员',NULL,NULL,NULL,NULL,85036,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062201,900456934591,'管理员身份证已登记过5次','85027','管理员身份证已登记过5次',NULL,NULL,NULL,NULL,85037,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062202,900456934591,'该主体登记数量已超过上限','85028','该主体登记数量已超过上限',NULL,NULL,NULL,NULL,85038,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062203,900456934591,'商家名称已被占用','85029','商家名称已被占用',NULL,NULL,NULL,NULL,85039,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062204,900456934591,'不能使用该名称','85031','不能使用该名称',NULL,NULL,NULL,NULL,85041,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062205,900456934591,'该名称在侵权投诉保护期','85032','该名称在侵权投诉保护期',NULL,NULL,NULL,NULL,85042,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062206,900456934591,'名称包含违规内容或微信等保留字','85033','名称包含违规内容或微信等保留字',NULL,NULL,NULL,NULL,85043,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710062207,900456934591,'商家名称在改名15天保护期内','85034','商家名称在改名15天保护期内',NULL,NULL,NULL,NULL,85044,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066245,900456934591,'需与该帐号相同主体才可申请','85035','需与该帐号相同主体才可申请',NULL,NULL,NULL,NULL,85045,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066246,900456934591,'介绍中含有虚假混淆内容','85036','介绍中含有虚假混淆内容',NULL,NULL,NULL,NULL,85046,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066247,900456934591,'头像或者简介修改达到每个月上限','85049','头像或者简介修改达到每个月上限',NULL,NULL,NULL,NULL,85059,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066248,900456934591,'正在审核中_请勿重复提交','85050','正在审核中_请勿重复提交',NULL,NULL,NULL,NULL,85060,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066249,900456934591,'请先成功创建门店后再调用','85053','请先成功创建门店后再调用',NULL,NULL,NULL,NULL,85063,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066250,900456934591,'临时mediaid无效','85056','临时mediaid无效',NULL,NULL,NULL,NULL,85066,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066251,900456934591,'链接错误','85066','链接错误',NULL,NULL,NULL,NULL,85076,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066252,900456934591,'测试链接不是子链接','85068','测试链接不是子链接',NULL,NULL,NULL,NULL,85078,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066253,900456934591,'校验文件失败','85069','校验文件失败',NULL,NULL,NULL,NULL,85079,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066254,900456934591,'个人类型小程序无法设置二维码规则','85070','个人类型小程序无法设置二维码规则',NULL,NULL,NULL,NULL,85080,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066255,900456934591,'已添加该链接_请勿重复添加','85071','已添加该链接_请勿重复添加',NULL,NULL,NULL,NULL,85081,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066256,900456934591,'该链接已被占用','85072','该链接已被占用',NULL,NULL,NULL,NULL,85082,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066257,900456934591,'二维码规则已满','85073','二维码规则已满',NULL,NULL,NULL,NULL,85083,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066258,900456934591,'小程序未发布_小程序必须先发布代码才可以发布二维码跳转规则','85074','小程序未发布_小程序必须先发布代码才可以发布二维码跳转规则',NULL,NULL,NULL,NULL,85084,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066259,900456934591,'个人类型小程序无法设置二维码规则1','85075','个人类型小程序无法设置二维码规则1',NULL,NULL,NULL,NULL,85085,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066260,900456934591,'小程序没有线上版本_不能进行灰度','85079','小程序没有线上版本_不能进行灰度',NULL,NULL,NULL,NULL,85089,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066261,900456934591,'小程序提交的审核未审核通过','85080','小程序提交的审核未审核通过',NULL,NULL,NULL,NULL,85090,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066262,900456934591,'无效的发布比例','85081','无效的发布比例',NULL,NULL,NULL,NULL,85091,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066263,900456934591,'当前的发布比例需要比之前设置的高','85082','当前的发布比例需要比之前设置的高',NULL,NULL,NULL,NULL,85092,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066264,900456934591,'小程序提审数量已达本月上限','85085','小程序提审数量已达本月上限',NULL,NULL,NULL,NULL,85095,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066265,900456934591,'提交代码审核之前需提前上传代码','85086','提交代码审核之前需提前上传代码',NULL,NULL,NULL,NULL,85096,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066266,900456934591,'小程序已使用_api_navigateToMiniProgram_请声明跳转_appid_列表后再次提交','85087','小程序已使用_api_navigateToMiniProgram_请声明跳转_appid_列表后再次提交',NULL,NULL,NULL,NULL,85097,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066267,900456934591,'不是由第三方代小程序进行调用','86000','不是由第三方代小程序进行调用',NULL,NULL,NULL,NULL,86010,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066268,900456934591,'不存在第三方的已经提交的代码','86001','不存在第三方的已经提交的代码',NULL,NULL,NULL,NULL,86011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066269,900456934591,'小程序还未设置昵称_头像_简介_请先设置完后再重新提交','86002','小程序还未设置昵称_头像_简介_请先设置完后再重新提交',NULL,NULL,NULL,NULL,86012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066270,900456934591,'无效微信号','86004','无效微信号',NULL,NULL,NULL,NULL,86014,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066271,900456934591,'签名错误','87009','签名错误',NULL,NULL,NULL,NULL,87019,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066272,900456934591,'现网已经在灰度发布_不能进行版本回退','87011','现网已经在灰度发布_不能进行版本回退',NULL,NULL,NULL,NULL,87021,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066273,900456934591,'该版本不能回退_可能的原因_1_无上一个线上版用于回退_2_此版本为已回退版本_不能回退_3_此版本为回退功能上线之前的版本_不能回退','87012','该版本不能回退_可能的原因_1_无上一个线上版用于回退_2_此版本为已回退版本_不能回退_3_此版本为回退功能上线之前的版本_不能回退',NULL,NULL,NULL,NULL,87022,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066274,900456934591,'内容含有违法违规内容','87014','内容含有违法违规内容',NULL,NULL,NULL,NULL,87024,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066275,900456934591,'没有留言权限','88000','没有留言权限',NULL,NULL,NULL,NULL,88010,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066276,900456934591,'该图文不存在','88001','该图文不存在',NULL,NULL,NULL,NULL,88011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066277,900456934591,'文章存在敏感信息','88002','文章存在敏感信息',NULL,NULL,NULL,NULL,88012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066278,900456934591,'精选评论数已达上限','88003','精选评论数已达上限',NULL,NULL,NULL,NULL,88013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066279,900456934591,'已被用户删除_无法精选','88004','已被用户删除_无法精选',NULL,NULL,NULL,NULL,88014,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066280,900456934591,'已经回复过了','88005','已经回复过了',NULL,NULL,NULL,NULL,88015,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066281,900456934591,'回复超过长度限制或为0','88007','回复超过长度限制或为0',NULL,NULL,NULL,NULL,88017,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066282,900456934591,'该评论不存在','88008','该评论不存在',NULL,NULL,NULL,NULL,88018,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066283,900456934591,'获取评论数目不合法','88010','获取评论数目不合法',NULL,NULL,NULL,NULL,88020,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066284,900456934591,'该公众号_小程序已经绑定了开放平台帐号','89000','该公众号_小程序已经绑定了开放平台帐号',NULL,NULL,NULL,NULL,89010,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066285,900456934591,'业务域名无更改_无需重复设置','89019','业务域名无更改_无需重复设置',NULL,NULL,NULL,NULL,89029,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066286,900456934591,'尚未设置小程序业务域名_请先在第三方平台中设置小程序业务域名后在调用本接口','89020','尚未设置小程序业务域名_请先在第三方平台中设置小程序业务域名后在调用本接口',NULL,NULL,NULL,NULL,89030,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066287,900456934591,'请求保存的域名不是第三方平台中已设置的小程序业务域名或子域名','89021','请求保存的域名不是第三方平台中已设置的小程序业务域名或子域名',NULL,NULL,NULL,NULL,89031,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066288,900456934591,'业务域名数量超过限制_最多可以添加100个业务域名','89029','业务域名数量超过限制_最多可以添加100个业务域名',NULL,NULL,NULL,NULL,89039,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066289,900456934591,'个人小程序不支持调用_setwebviewdomain_接口','89231','个人小程序不支持调用_setwebviewdomain_接口',NULL,NULL,NULL,NULL,89241,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066290,900456934591,'内部错误','89247','内部错误',NULL,NULL,NULL,NULL,89257,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066291,900456934591,'企业代码类型无效_请选择正确类型填写','89248','企业代码类型无效_请选择正确类型填写',NULL,NULL,NULL,NULL,89258,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066292,900456934591,'该主体已有任务执行中_距上次任务24h后再试','89249','该主体已有任务执行中_距上次任务24h后再试',NULL,NULL,NULL,NULL,89259,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066293,900456934591,'未找到该任务','89250','未找到该任务',NULL,NULL,NULL,NULL,89260,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066294,900456934591,'待法人人脸核身校验','89251','待法人人脸核身校验',NULL,NULL,NULL,NULL,89261,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066295,900456934591,'法人_企业信息一致性校验中','89252','法人_企业信息一致性校验中',NULL,NULL,NULL,NULL,89262,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066296,900456934591,'缺少参数','89253','缺少参数',NULL,NULL,NULL,NULL,89263,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066297,900456934591,'第三方权限集不全_补全权限集全网发布后生效','89254','第三方权限集不全_补全权限集全网发布后生效',NULL,NULL,NULL,NULL,89264,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066298,900456934591,'系统不稳定_请稍后再试_如多次失败请通过社区反馈','89401','系统不稳定_请稍后再试_如多次失败请通过社区反馈',NULL,NULL,NULL,NULL,89411,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066299,900456934591,'该审核单不在待审核队列_请检查是否已提交审核或已审完','89402','该审核单不在待审核队列_请检查是否已提交审核或已审完',NULL,NULL,NULL,NULL,89412,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066300,900456934591,'本单属于平台不支持加急种类_请等待正常审核流程','89403','本单属于平台不支持加急种类_请等待正常审核流程',NULL,NULL,NULL,NULL,89413,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066301,900456934591,'本单已加速成功_请勿重复提交','89404','本单已加速成功_请勿重复提交',NULL,NULL,NULL,NULL,89414,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066302,900456934591,'本月加急额度不足_请提升提审质量以获取更多额度','89405','本月加急额度不足_请提升提审质量以获取更多额度',NULL,NULL,NULL,NULL,89415,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710066303,900456934591,'该经营资质已添加_请勿重复添加','92000','该经营资质已添加_请勿重复添加',NULL,NULL,NULL,NULL,92010,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070341,900456934591,'附近地点添加数量达到上线_无法继续添加','92002','附近地点添加数量达到上线_无法继续添加',NULL,NULL,NULL,NULL,92012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070342,900456934591,'地点已被其它小程序占用','92003','地点已被其它小程序占用',NULL,NULL,NULL,NULL,92013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070343,900456934591,'附近功能被封禁','92004','附近功能被封禁',NULL,NULL,NULL,NULL,92014,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070344,900456934591,'地点正在审核中','92005','地点正在审核中',NULL,NULL,NULL,NULL,92015,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070345,900456934591,'地点正在展示小程序','92006','地点正在展示小程序',NULL,NULL,NULL,NULL,92016,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070346,900456934591,'地点审核失败','92007','地点审核失败',NULL,NULL,NULL,NULL,92017,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070347,900456934591,'程序未展示在该地点','92008','程序未展示在该地点',NULL,NULL,NULL,NULL,92018,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070348,900456934591,'小程序未上架或不可见','92009','小程序未上架或不可见',NULL,NULL,NULL,NULL,92019,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070349,900456934591,'地点不存在','93010','地点不存在',NULL,NULL,NULL,NULL,93020,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070350,900456934591,'个人类型小程序不可用','93011','个人类型小程序不可用',NULL,NULL,NULL,NULL,93021,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070351,900456934591,'已下发的模板消息法人并未确认且已超时_24h_未进行身份证校验','100001','已下发的模板消息法人并未确认且已超时_24h_未进行身份证校验',NULL,NULL,NULL,NULL,100011,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070352,900456934591,'已下发的模板消息法人并未确认且已超时_24h_未进行人脸识别校验','100002','已下发的模板消息法人并未确认且已超时_24h_未进行人脸识别校验',NULL,NULL,NULL,NULL,100012,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070353,900456934591,'已下发的模板消息法人并未确认且已超时_24h','100003','已下发的模板消息法人并未确认且已超时_24h',NULL,NULL,NULL,NULL,100013,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070354,900456934591,'此账号已被封禁_无法操作','200011','此账号已被封禁_无法操作',NULL,NULL,NULL,NULL,200021,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070355,900456934591,'私有模板数已达上限_上限_50_个','200012','私有模板数已达上限_上限_50_个',NULL,NULL,NULL,NULL,200022,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070356,900456934591,'此模版已被封禁_无法选用','200013','此模版已被封禁_无法选用',NULL,NULL,NULL,NULL,200023,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070357,900456934591,'模版tid参数错误','200014','模版tid参数错误',NULL,NULL,NULL,NULL,200024,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070358,900456934591,'关键词列表kidList参数错误','200020','关键词列表kidList参数错误',NULL,NULL,NULL,NULL,200030,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070359,900456934591,'场景描述sceneDesc参数错误','200021','场景描述sceneDesc参数错误',NULL,NULL,NULL,NULL,200031,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070360,900456934591,'SenparcWeixinSDK配置错误','-99','SenparcWeixinSDK配置错误',NULL,NULL,NULL,NULL,-89,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070361,900456934591,'系统繁忙此时请开发者稍候再试','-1','系统繁忙此时请开发者稍候再试',NULL,NULL,NULL,NULL,9,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070362,901427358968,'周一','1','Monday',NULL,NULL,NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070363,901427358968,'周二','2','Tuesday',NULL,NULL,NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070364,901427358968,'周三','3','Wednesday',NULL,NULL,NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070365,901427358968,'周四','4','Thursday',NULL,NULL,NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070366,901427358968,'周五','5','Friday',NULL,NULL,NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070367,901427358968,'周六','6','Saturday',NULL,NULL,NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070368,901427358968,'周日','7','Sunday',NULL,NULL,NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070369,901864354937,'停用','0','Disable',NULL,'danger',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070370,901864354937,'启用','1','Enable',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070371,900700917899,'全仓盘点','1','Whole',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070372,900700917899,'指定库区','2','Zone',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070373,900700917899,'指定库位','3','Location',NULL,'primary',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070374,901979932947,'已取消','0','Canceled',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070375,901979932947,'待盘点','1','Waiting',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070376,901979932947,'盘点中','2','Counting',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070377,901979932947,'待差异处理','3','Diff',NULL,'warning',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070378,901979932947,'已完成','9','Finished',NULL,'success',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070379,900024394817,'在库','1','InStock',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070380,900024394817,'锁定','2','Locked',NULL,'warning',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070381,900024394817,'已清空','3','Cleared',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070382,901225869387,'合格','1','Qualified',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070383,901225869387,'待检','2','Pending',NULL,'warning',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070384,901225869387,'不合格','3','Unqualified',NULL,'danger',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070385,901225869387,'冻结','4','Frozen',NULL,'info',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070386,900392654848,'空闲','1','Idle',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070387,900392654848,'使用中','2','Using',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070388,900392654848,'维修中','3','Repairing',NULL,'warning',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070389,900392654848,'已报废','4','Scrapped',NULL,'danger',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070390,900842973698,'托盘','1','Pallet',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070391,900842973698,'料箱','2','Box',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070392,900842973698,'周转箱','3','Crate',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070393,900842973698,'铁笼','4','Cage',NULL,'warning',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070394,902008717582,'冻结待处理','1','Freeze',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070395,902008717582,'报废','2','Scrap',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070396,902008717582,'退回供应商','3','Return',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070397,902008717582,'让步接收','4','Concession',NULL,'primary',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070398,901506300731,'停用','0','Disable',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710070399,901506300731,'正常','1','Normal',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074437,901506300731,'故障','2','Fault',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074438,901506300731,'维护中','3','Maintaining',NULL,'warning',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074439,902139070753,'堆垛机','1','Stacker',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074440,902139070753,'穿梭车','2','Shuttle',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074441,902139070753,'输送线','3','Conveyor',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074442,902139070753,'升降机','4','Lift',NULL,'warning',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074443,902139070753,'扫码设备','5','Scanner',NULL,'primary',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074444,901851799284,'入库','1','In',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074445,901851799284,'出库','2','Out',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074446,900342315435,'不重置','0','Never',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074447,900342315435,'按日','1','Daily',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074448,900342315435,'按月','2','Monthly',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074449,900342315435,'按年','3','Yearly',NULL,'warning',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074450,900765535992,'库位','1','Location',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074451,900765535992,'入库单','2','InboundOrder',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074452,900765535992,'出库单','3','OutboundOrder',NULL,'danger',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074453,900765535992,'波次','4','Wave',NULL,'warning',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074454,900765535992,'其他','9','Other',NULL,'info',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074455,900465379800,'停用','0','Disable',NULL,'danger',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074456,900465379800,'启用','1','Enable',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074457,901743886685,'仓库模板','1','Warehouse',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074458,901743886685,'库区模板','2','Zone',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074459,901342332636,'已取消','0','Canceled',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074460,901342332636,'待收货','1','WaitingReceive',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074461,901342332636,'收货中','2','Receiving',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074462,901342332636,'待质检','3','WaitingQc',NULL,'primary',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074463,901342332636,'待上架','4','WaitingPutaway',NULL,'primary',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074464,901342332636,'已完成','9','Finished',NULL,'success',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074465,901156672460,'待审核','1','Pending',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074466,901156672460,'已通过','2','Approved',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074467,901156672460,'已驳回','3','Rejected',NULL,'danger',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074468,901156672460,'已转入库单','4','Converted',NULL,'primary',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074469,901156672460,'已取消','5','Canceled',NULL,'info',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074470,900427368724,'采购入库','1','Purchase',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074471,900427368724,'退货入库','2','Return',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074472,900427368724,'调拨入库','3','Transfer',NULL,'primary',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074473,900427368724,'归还入库','4','LendBack',NULL,'primary',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074474,900427368724,'生产入库','5','Produce',NULL,'primary',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074475,900427368724,'其他入库','6','Other',NULL,'info',NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074476,901481204491,'已分配','1','Allocated',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074477,901481204491,'拣货中','2','Picking',NULL,'warning',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074478,901481204491,'已完成','3','Finished',NULL,'success',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074479,901481204491,'已释放','4','Released',NULL,'info',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074480,900560898117,'入库','1','Inbound',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074481,900560898117,'出库','2','Outbound',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074482,901061469165,'供应商','1','Supplier',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074483,901061469165,'客户','2','Customer',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074484,901061469165,'供应商及客户','3','Both',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074485,901755943446,'已取消','0','Canceled',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074486,901755943446,'待执行','1','Waiting',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074487,901755943446,'已完成','9','Finished',NULL,'success',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074488,900381599072,'移库','1','Move',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074489,900381599072,'调拨','2','Transfer',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074490,900381599072,'冻结','3','Freeze',NULL,'danger',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074491,900381599072,'解冻','4','Unfreeze',NULL,'success',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074492,900381599072,'损益调整','5','Adjust',NULL,'warning',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074493,901996145463,'已作废','0','Voided',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074494,901996145463,'待审核','1','Pending',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710074495,901996145463,'已审核','2','Approved',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078533,901996145463,'已加波次','3','InWave',NULL,'primary',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078534,901996145463,'拣货中','4','Picking',NULL,'primary',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078535,901996145463,'待复核','5','WaitingRecheck',NULL,'warning',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078536,901996145463,'已出库','9','Shipped',NULL,'success',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078537,900953672429,'待审核','1','Pending',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078538,900953672429,'已通过','2','Approved',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078539,900953672429,'已驳回','3','Rejected',NULL,'danger',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078540,900953672429,'已转订单','4','Converted',NULL,'primary',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078541,900953672429,'已取消','5','Canceled',NULL,'info',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078542,900084554189,'销售出库','1','Sale',NULL,'danger',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078543,900084554189,'退货出库','2','Return',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078544,900084554189,'调拨出库','3','Transfer',NULL,'primary',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078545,900084554189,'领料出库','4','Pick',NULL,'warning',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078546,900084554189,'其他出库','5','Other',NULL,'info',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078547,901010358558,'待拣货','1','Waiting',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078548,901010358558,'拣货中','2','Picking',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078549,901010358558,'有异常','3','Abnormal',NULL,'danger',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078550,901010358558,'短拣完成','4','ShortPick',NULL,'warning',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078551,901010358558,'已完成','9','Finished',NULL,'success',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078552,901361185701,'高','1','High',NULL,'danger',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078553,901361185701,'中','2','Medium',NULL,'warning',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078554,901361185701,'低','3','Low',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078555,900898285376,'已终止','0','Terminated',NULL,'danger',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078556,900898285376,'待下发','1','Waiting',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078557,900898285376,'上架中','2','Doing',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078558,900898285376,'已完成','9','Finished',NULL,'success',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078559,900375015616,'合格','1','Pass',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078560,900375015616,'不合格','2','Fail',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078561,900375015616,'部分合格','3','Partial',NULL,'warning',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078562,901754569131,'已取消','0','Canceled',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078563,901754569131,'待质检','1','Waiting',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078564,901754569131,'质检中','2','Inspecting',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078565,901754569131,'已合格','3','Passed',NULL,'success',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078566,901754569131,'已不合格','4','Failed',NULL,'danger',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078567,900254878040,'待复核','1','Waiting',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078568,900254878040,'复核中','2','Doing',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078569,900254878040,'已出库','9','Shipped',NULL,'success',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078570,900759607127,'采购入库','1','PurchaseIn',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078571,900759607127,'退货入库','2','ReturnIn',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078572,900759607127,'生产入库','3','ProduceIn',NULL,'success',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078573,900759607127,'其他入库','4','OtherIn',NULL,'success',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078574,900759607127,'销售出库','5','SaleOut',NULL,'danger',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078575,900759607127,'领料出库','6','PickOut',NULL,'danger',NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078576,900759607127,'调拨出库','7','TransferOut',NULL,'danger',NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078577,900759607127,'其他出库','8','OtherOut',NULL,'danger',NULL,NULL,18,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078578,900759607127,'移库','9','Move',NULL,'primary',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078579,900759607127,'盘盈','10','CheckGain',NULL,'success',NULL,NULL,20,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078580,900759607127,'盘亏','11','CheckLoss',NULL,'danger',NULL,NULL,21,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078581,900759607127,'损益调整','12','Adjust',NULL,'warning',NULL,NULL,22,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078582,900759607127,'冻结','13','Freeze',NULL,'danger',NULL,NULL,23,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078583,900759607127,'解冻','14','Unfreeze',NULL,'success',NULL,NULL,24,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078584,901694083510,'同品聚拢','1','Cluster',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078585,901694083510,'周转等级匹配','2','Turnover',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078586,901724809558,'停用','0','Disable',NULL,'danger',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078587,901724809558,'启用','1','Enable',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078588,901296517552,'出库策略','1','Outbound',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710078589,901296517552,'入库策略','2','Inbound',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082631,901500327841,'入库','0','Inbound',NULL,'primary',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082632,901500327841,'出库','1','Outbound',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082633,901500327841,'移库','3','Move',NULL,'warning',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082634,901988706158,'入库','1','Inbound',NULL,'info',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082635,901988706158,'出库','2','Outbound',NULL,'info',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082636,901988706158,'移库','3','Move',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082637,901988706158,'盘库','4','Check',NULL,'info',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082638,901988706158,'入库任务','5','InboundTask',NULL,'primary',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082639,901988706158,'出库任务','6','OutboundTask',NULL,'success',NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082640,901988706158,'移库任务','7','MoveTask',NULL,'warning',NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082641,901155997078,'待定','0','Undefined',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082642,901155997078,'待处理','1','Waiting',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082643,901155997078,'执行中','2','Running',NULL,'warning',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082644,901155997078,'设备操作已完成','3','DeviceDone',NULL,'success',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082645,901155997078,'回调执行完','4','Done',NULL,'success',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082646,901155997078,'设备操作执行失败','5','DeviceFailed',NULL,'danger',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082647,901155997078,'操作失败待处理','6','Failed',NULL,'danger',NULL,NULL,16,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082648,901155997078,'重新执行','7','Retry',NULL,'warning',NULL,NULL,17,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082649,900285508858,'原料库','1','RawMaterial',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082650,900285508858,'半成品库','2','SemiFinished',NULL,'warning',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082651,900285508858,'成品库','3','Finished',NULL,'success',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082652,900285508858,'退货库','4','Return',NULL,'danger',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082653,900733890964,'已到货','1','Arrived',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082654,900733890964,'已拣选','2','Picked',NULL,'warning',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082655,900733890964,'已分类','3','Classified',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082656,900733890964,'已打包','4','Packed',NULL,'success',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082657,900733890964,'已取消','5','Canceled',NULL,'danger',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082658,901665118942,'已作废','0','Voided',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082659,901665118942,'待拣货','1','Waiting',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082660,901665118942,'拣货中','2','Picking',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082661,901665118942,'已完成','9','Finished',NULL,'success',NULL,NULL,19,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082662,901311005197,'存储区','1','Storage',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082663,901311005197,'拣货区','2','Pick',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082664,901311005197,'收货暂存区','3','Receiving',NULL,'info',NULL,NULL,13,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082665,901311005197,'发货暂存区','4','Shipping',NULL,'info',NULL,NULL,14,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082666,901311005197,'不良品区','5','Defect',NULL,'danger',NULL,NULL,15,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082667,900717711522,'是','1','Y',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864312710082668,900717711522,'否','2','N',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-10-28 17:17:27',NULL,NULL,NULL,NULL,NULL),(864557892259909,901010358558,'已作废','0','Voided',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-29 09:55:06',NULL,NULL,NULL,NULL,NULL),(864557892259910,900254878040,'已取消','0','Canceled',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-10-29 09:55:06',NULL,NULL,NULL,NULL,NULL),(868475323306053,901755943446,'待审核','2','WaitingAudit',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-11-09 11:35:10',NULL,NULL,NULL,NULL,NULL),(868475323306054,901996145463,'出库任务已创建','6','TaskCreated',NULL,'primary',NULL,NULL,16,NULL,NULL,1,'2026-11-09 11:35:10',NULL,NULL,NULL,NULL,NULL),(868813352857669,902008203859,'待拣货','1','Waiting',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-11-10 10:30:37',NULL,NULL,NULL,NULL,NULL),(868813352857670,902008203859,'已完成','9','Finished',NULL,'success',NULL,NULL,19,NULL,NULL,1,'2026-11-10 10:30:37',NULL,NULL,NULL,NULL,NULL),(868813352857671,901010358558,'待出库','5','WaitingOutbound',NULL,'info',NULL,NULL,15,NULL,NULL,1,'2026-11-10 10:30:37',NULL,NULL,NULL,NULL,NULL),(871305651355717,901113141834,'在库','1','InStock',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-11-17 11:31:48',NULL,NULL,NULL,NULL,NULL),(871305651355718,901113141834,'已出库','2','Outbound',NULL,'info',NULL,NULL,12,NULL,NULL,1,'2026-11-17 11:31:48',NULL,NULL,NULL,NULL,NULL),(871305651355719,901730663967,'正常','0','None',NULL,'success',NULL,NULL,10,NULL,NULL,1,'2026-11-17 11:31:48',NULL,NULL,NULL,NULL,NULL),(871305651355720,901730663967,'库存低于设定','1','BelowMin',NULL,'danger',NULL,NULL,11,NULL,NULL,1,'2026-11-17 11:31:48',NULL,NULL,NULL,NULL,NULL),(871305651355721,901730663967,'库存高于设定','2','AboveMax',NULL,'warning',NULL,NULL,12,NULL,NULL,1,'2026-11-17 11:31:48',NULL,NULL,NULL,NULL,NULL),(871387572015173,901148347466,'待处理','1','Pending',NULL,'warning',NULL,NULL,11,NULL,NULL,1,'2026-11-17 17:05:08',NULL,NULL,NULL,NULL,NULL),(871387572015174,901148347466,'处理中','2','Processing',NULL,'primary',NULL,NULL,12,NULL,NULL,1,'2026-11-17 17:05:08',NULL,NULL,NULL,NULL,NULL),(871387572015175,901148347466,'完成','3','Done',NULL,'success',NULL,NULL,13,NULL,NULL,1,'2026-11-17 17:05:08',NULL,NULL,NULL,NULL,NULL),(871387572015176,901148347466,'取消','4','Cancelled',NULL,'info',NULL,NULL,14,NULL,NULL,1,'2026-11-17 17:05:08',NULL,NULL,NULL,NULL,NULL),(871387572015177,901680672624,'保养','1','Maintain',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-11-17 17:05:08',NULL,NULL,NULL,NULL,NULL),(871387572015178,901680672624,'维修','2','Repair',NULL,'danger',NULL,NULL,12,NULL,NULL,1,'2026-11-17 17:05:08',NULL,NULL,NULL,NULL,NULL),(871387572015179,901680672624,'点检','3','Inspection',NULL,'primary',NULL,NULL,13,NULL,NULL,1,'2026-11-17 17:05:08',NULL,NULL,NULL,NULL,NULL),(871387572015180,901680672624,'校准','4','Calibration',NULL,'warning',NULL,NULL,14,NULL,NULL,1,'2026-11-17 17:05:08',NULL,NULL,NULL,NULL,NULL),(874214647722053,901419472562,'预占','0','Reserved',NULL,'warning',NULL,NULL,10,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(874214647722054,901419472562,'已消耗','1','Consumed',NULL,'success',NULL,NULL,11,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(874214647722055,901419472562,'已释放','2','Released',NULL,'info',NULL,NULL,12,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(874214647722056,901419472562,'已过期','3','Expired',NULL,'danger',NULL,NULL,13,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(874214647722057,901766733084,'未知','0','None',NULL,'info',NULL,NULL,10,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(874214647722058,901766733084,'波次出库','1','Wave',NULL,'primary',NULL,NULL,11,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(874214647722059,901766733084,'订单直发','2','DirectOrder',NULL,'success',NULL,NULL,12,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(874214647722060,901766733084,'看板快捷出库','3','BoardQuick',NULL,'warning',NULL,NULL,13,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(874214647722061,901766733084,'入库单','4','Inbound',NULL,'primary',NULL,NULL,14,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(874214647722062,901766733084,'移库单','5','Movement',NULL,'warning',NULL,NULL,15,NULL,NULL,1,'2026-11-25 16:48:32',NULL,NULL,NULL,NULL,NULL),(876579294203973,900759607127,'锁定','15','Lock',NULL,'warning',NULL,NULL,25,NULL,NULL,1,'2026-12-02 09:10:19',NULL,NULL,NULL,NULL,NULL),(876579294203974,900759607127,'解锁','16','Unlock',NULL,'info',NULL,NULL,26,NULL,NULL,1,'2026-12-02 09:10:19',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_dict_data` ENABLE KEYS */;

--
-- Table structure for table `sys_dict_data_tenant`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_dict_data_tenant` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `dict_type_id` bigint NOT NULL COMMENT '字典类型Id',
  `label` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '显示文本',
  `value` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '值',
  `code` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编码',
  `name` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '名称',
  `tag_type` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '显示样式-标签颜色',
  `style_setting` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '显示样式-Style',
  `class_setting` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '显示样式-Class',
  `order_no` int NOT NULL DEFAULT '100' COMMENT '排序',
  `remark` varchar(2048) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `ext_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '拓展数据(保存业务功能的配置项)',
  `status` int NOT NULL DEFAULT '1' COMMENT '状态',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_dict_data_tenant_TV` (`dict_type_id`,`value`) USING BTREE,
  KEY `index_sys_dict_data_tenant_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统租户字典值表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_dict_data_tenant`
--

/*!40000 ALTER TABLE `sys_dict_data_tenant` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_dict_data_tenant` ENABLE KEYS */;

--
-- Table structure for table `sys_dict_type`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_dict_type` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '编码',
  `order_no` int NOT NULL DEFAULT '100' COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `status` int NOT NULL DEFAULT '1' COMMENT '状态',
  `sys_flag` int NOT NULL DEFAULT '1' COMMENT '是否是内置字典',
  `is_tenant` int NOT NULL DEFAULT '2' COMMENT '是否是租户字典',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_dict_type_N` (`name`) USING BTREE,
  KEY `index_sys_dict_type_C` (`code`) USING BTREE,
  KEY `index_sys_dict_type_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统字典类型表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_dict_type`
--

/*!40000 ALTER TABLE `sys_dict_type` DISABLE KEYS */;
INSERT IGNORE INTO `sys_dict_type` VALUES (900024394817,'容器内容状态','WmsContainerContentStatusEnum',100,'Wms.Application.WmsContainerContentStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900025850608,'缓存类型枚举','CacheTypeEnum',100,'Admin.NET.Core.CacheTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900037915033,'性别枚举','GenderEnum',100,'Admin.NET.Core.GenderEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900084554189,'出库类型','WmsOutboundTypeEnum',100,'Wms.Application.WmsOutboundTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900092839245,'书写方向枚举','DirectionEnum',100,'Admin.NET.Core.DirectionEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900143604399,'消息类型枚举','MessageTypeEnum',100,'Admin.NET.Core.MessageTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900211426270,'通用状态枚举','StatusEnum',100,'Admin.NET.Core.StatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900242555857,'ES认证类型枚举','ElasticSearchAuthTypeEnum',100,'Admin.NET.Core.ElasticSearchAuthTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900254878040,'复核状态','WmsRecheckStatusEnum',100,'Wms.Application.WmsRecheckStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900285508858,'仓库类型','WmsWarehouseTypeEnum',100,'Wms.Application.WmsWarehouseTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900342315435,'流水重置周期','WmsEncodingResetEnum',100,'Wms.Application.WmsEncodingResetEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900375015616,'质检结果','WmsQcResultEnum',100,'Wms.Application.WmsQcResultEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900381599072,'库存操作类型','WmsMovementTypeEnum',100,'Wms.Application.WmsMovementTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900392654848,'容器状态','WmsContainerStatusEnum',100,'Wms.Application.WmsContainerStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900399783383,'作业创建类型枚举','JobCreateTypeEnum',100,'Admin.NET.Core.JobCreateTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900427368724,'入库类型','WmsInboundTypeEnum',100,'Wms.Application.WmsInboundTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900456934591,'微信开发返回码','WechatReturnCodeEnum',100,'Admin.NET.Core.WechatReturnCodeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900465379800,'编码规则状态','WmsEncodingRuleStatusEnum',100,'Wms.Application.WmsEncodingRuleStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900493574171,'流程类型枚举','FlowTypeEnum',100,'Admin.NET.Plugin.ApprovalFlow.FlowTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900560898117,'预占类型','WmsLocationOccupationTypeEnum',100,'Wms.Application.WmsLocationOccupationTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-11-17 09:03:16',NULL,NULL,NULL,NULL),(900601106611,'EsClientTypeEnum','EsClientTypeEnum',100,'Admin.NET.Core.EsClientTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900676877585,'民族枚举','NationEnum',100,'Admin.NET.Core.NationEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900683932145,'完成状态枚举','FinishStatusEnum',100,'Admin.NET.Core.FinishStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900700917899,'盘点范围','WmsCheckScopeEnum',100,'Wms.Application.WmsCheckScopeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900702268820,'婚姻状况枚举','MaritalStatusEnum',100,'Admin.NET.Core.MaritalStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900717711522,'是否枚举','YesNoEnum',100,'Admin.NET.Core.YesNoEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900733890964,'波次-订单状态','WmsWaveOrderStatusEnum',100,'Wms.Application.WmsWaveOrderStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900749106485,'岗位状态枚举','JobStatusEnum',100,'Admin.NET.Core.JobStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900759607127,'库存流水类型','WmsStockOperTypeEnum',100,'Wms.Application.WmsStockOperTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900765535992,'编码规则场景','WmsEncodingRuleSceneEnum',100,'Wms.Application.WmsEncodingRuleSceneEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900811705456,'通知公告状类型枚举','NoticeTypeEnum',100,'Admin.NET.Core.NoticeTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900813757377,'登录类型枚举','LoginTypeEnum',100,'Admin.NET.Core.LoginTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900842973698,'容器类型','WmsContainerTypeEnum',100,'Wms.Application.WmsContainerTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900886078622,'角色数据范围枚举','DataScopeEnum',100,'Admin.NET.Core.DataScopeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900898285376,'上架任务状态','WmsPutawayStatusEnum',100,'Wms.Application.WmsPutawayStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900898751682,'通知公告状态枚举','NoticeStatusEnum',100,'Admin.NET.Core.NoticeStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(900953672429,'出库预约状态','WmsOutboundReserveStatusEnum',100,'Wms.Application.WmsOutboundReserveStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901010358558,'拣货任务状态','WmsPickStatusEnum',100,'Wms.Application.WmsPickStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901048109414,'消息模板类型枚举','TemplateTypeEnum',100,'Admin.NET.Core.TemplateTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901061469165,'往来单位类型','WmsMerchantTypeEnum',100,'Wms.Application.WmsMerchantTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901096076395,'平台类型枚举','PlatformTypeEnum',100,'Admin.NET.Core.PlatformTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901103067372,'登录模式枚举','LoginModeEnum',100,'Admin.NET.Core.LoginModeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901113141834,'序列号状态','WmsInventorySnStatusEnum',100,'Wms.Application.WmsInventorySnStatusEnum',1,1,2,'2026-11-17 11:31:48','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901148347466,'设备维护状态','WmsDeviceMaintenanceStatusEnum',100,'Wms.Application.WmsDeviceMaintenanceStatusEnum',1,1,2,'2026-11-17 17:05:08','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901155997078,'统一任务状态','WmsTaskStatusEnum',100,'Wms.Application.WmsTaskStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901156672460,'入库预约状态','WmsInboundReserveStatusEnum',100,'Wms.Application.WmsInboundReserveStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901205745245,'系统菜单类型枚举','MenuTypeEnum',100,'Admin.NET.Core.MenuTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901225869387,'容器质量状态','WmsContainerQualityEnum',100,'Wms.Application.WmsContainerQualityEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901277327244,'文化程度枚举','CultureLevelEnum',100,'Admin.NET.Core.CultureLevelEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901296517552,'策略类型','WmsStrategyTypeEnum',100,'Wms.Application.WmsStrategyTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901311005197,'库区类型','WmsZoneTypeEnum',100,'Wms.Application.WmsZoneTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901342332636,'入库单状态','WmsInboundOrderStatusEnum',100,'Wms.Application.WmsInboundOrderStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901361185701,'单据优先级','WmsPriorityEnum',100,'Wms.Application.WmsPriorityEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901362501059,'HTTP请求方法枚举','HttpMethodEnum',100,'Admin.NET.Core.HttpMethodEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901371906800,'租户类型枚举','TenantTypeEnum',100,'Admin.NET.Core.TenantTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901382342254,'GoView 项目状态','GoViewProStateEnum',100,'Admin.NET.Plugin.GoView.GoViewProStateEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901391628403,'打印类型枚举','PrintTypeEnum',100,'Admin.NET.Core.PrintTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901394042857,'数据操作类型枚举','DataOpTypeEnum',100,'Admin.NET.Core.DataOpTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901419472562,'库位预占状态','WmsLocationReserveStatusEnum',100,'Wms.Application.WmsLocationReserveStatusEnum',1,1,2,'2026-11-25 16:48:32','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901426632891,'账号类型枚举','AccountTypeEnum',100,'Admin.NET.Core.AccountTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901427358968,'周枚举','WeekEnum',100,'Admin.NET.Core.WeekEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901460010142,'证件类型枚举','CardTypeEnum',100,'Admin.NET.Core.CardTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901481204491,'预占状态','WmsLocationOccupationStatusEnum',100,'Wms.Application.WmsLocationOccupationStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-11-17 09:03:16',NULL,NULL,NULL,NULL),(901500327841,'任务操作类型','WmsTaskOptTypeEnum',100,'Wms.Application.WmsTaskOptTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901506300731,'设备状态','WmsDeviceStatusEnum',100,'Wms.Application.WmsDeviceStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901632068711,'钉钉发送的会话类型枚举','DingTalkConversationTypeEnum',100,'Admin.NET.Plugin.DingTalk.DingTalkConversationTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901665118942,'波次状态','WmsWaveStatusEnum',100,'Wms.Application.WmsWaveStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901680672624,'设备维护类型','WmsDeviceMaintenanceTypeEnum',100,'Wms.Application.WmsDeviceMaintenanceTypeEnum',1,1,2,'2026-11-17 17:05:08','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901694083510,'策略辅助规则(已废弃)','WmsStrategyAssistantEnum',100,'Wms.Application.WmsStrategyAssistantEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901696707090,'密码加密枚举','CryptogramEnum',100,'Admin.NET.Core.CryptogramEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901724809558,'策略状态','WmsStrategyStatusEnum',100,'Wms.Application.WmsStrategyStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901730663967,'库存预警级别','WmsStockWarningLevelEnum',100,'Wms.Application.WmsStockWarningLevelEnum',1,1,2,'2026-11-17 11:31:48','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901736303987,'通知公告用户状态枚举','NoticeUserStatusEnum',100,'Admin.NET.Core.NoticeUserStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901743886685,'编码库位模板','WmsEncodingWarehouseTypeEnum',100,'Wms.Application.WmsEncodingWarehouseTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901754569131,'质检单状态','WmsQcStatusEnum',100,'Wms.Application.WmsQcStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901755943446,'库存操作单状态','WmsMovementStatusEnum',100,'Wms.Application.WmsMovementStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901766733084,'任务来源链路','WmsTaskLinkTypeEnum',100,'Wms.Application.WmsTaskLinkTypeEnum',1,1,2,'2026-11-25 16:48:32','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901793848359,'HTTP请求类型','RequestTypeEnum',100,'Admin.NET.Core.RequestTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901851799284,'出入库方向','WmsDirectionEnum',100,'Wms.Application.WmsDirectionEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901864354937,'巷道状态','WmsAisleStatusEnum',100,'Wms.Application.WmsAisleStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901952120918,'过滤条件','FilterLogicEnum',100,'Admin.NET.Core.FilterLogicEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901979932947,'盘点单状态','WmsCheckStatusEnum',100,'Wms.Application.WmsCheckStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901988706158,'任务订单类型','WmsTaskOrderTypeEnum',100,'Wms.Application.WmsTaskOrderTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(901996145463,'出库订单状态','WmsOutboundOrderStatusEnum',100,'Wms.Application.WmsOutboundOrderStatusEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(902008203859,'拣货明细状态','WmsPickDetailStatusEnum',100,'Wms.Application.WmsPickDetailStatusEnum',1,1,2,'2026-11-10 10:30:37','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(902008717582,'不合格处理方式','WmsDefectHandleEnum',100,'Wms.Application.WmsDefectHandleEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(902098465494,'过滤逻辑运算符','FilterOperatorEnum',100,'Admin.NET.Core.FilterOperatorEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(902122706326,'PerformanceCounterTypeEnum','PerformanceCounterTypeEnum',100,'Admin.NET.Core.PerformanceCounterTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(902139070753,'设备类型','WmsDeviceTypeEnum',100,'Wms.Application.WmsDeviceTypeEnum',1,1,2,'2026-10-28 17:17:27','2026-12-22 14:29:03',NULL,NULL,NULL,NULL),(1300000000111,'代码生成控件类型','code_gen_effect_type',100,'代码生成控件类型',1,1,2,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000121,'代码生成查询类型','code_gen_query_type',101,'代码生成查询类型',1,1,2,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000131,'代码生成.NET类型','code_gen_net_type',102,'代码生成.NET类型',1,1,2,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000141,'代码生成方式','code_gen_create_type',103,'代码生成方式',1,1,2,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000151,'代码生成基类','code_gen_base_class',104,'代码生成基类',1,1,2,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000161,'代码生成打印类型','code_gen_print_type',105,'代码生成打印类型',1,1,2,'2023-12-04 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000171,'机构类型','org_type',201,'机构类型',1,1,2,'2023-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000811,'库位类型','wms_location_type',200,'库位类型（wms_location.location_type 字符串契约值）',1,1,2,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000821,'库位状态','wms_location_status',201,'库位状态（wms_location.status 字符串契约值；占用由库存表体现，此处仅运营状态）',1,1,2,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000831,'批次质检状态','wms_batch_qc_status',202,'批次质检状态（wms_batch.qc_status 字符串契约值）',1,1,2,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000841,'库位分配策略','wms_allocate_strategy',203,'库位分配策略（wms_location_occupation.allocate_strategy 字符串契约值）',1,1,2,'2026-10-23 00:00:00',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_dict_type` ENABLE KEYS */;

--
-- Table structure for table `sys_file`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_file` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `provider` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '提供者',
  `bucket_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '仓储名称',
  `file_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '文件名称',
  `suffix` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '文件后缀',
  `file_path` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '存储路径',
  `size_kb` bigint NOT NULL COMMENT '文件大小KB',
  `size_info` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '文件大小信息',
  `url` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '外链地址',
  `file_md5` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '文件MD5',
  `file_type` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '文件类别',
  `file_alias` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '文件别名',
  `is_public` tinyint(1) NOT NULL COMMENT '是否公开',
  `data_id` bigint DEFAULT NULL COMMENT '业务数据Id',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `org_id` bigint DEFAULT NULL COMMENT '机构Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_file_F` (`file_name`) USING BTREE,
  KEY `index_sys_file_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统文件表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_file`
--

/*!40000 ALTER TABLE `sys_file` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_file` ENABLE KEYS */;

--
-- Table structure for table `sys_file_provider`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_file_provider` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `provider` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '存储提供者',
  `bucket_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '存储桶名称',
  `access_key` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '访问密钥',
  `secret_key` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '密钥',
  `region` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '地域',
  `endpoint` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '端点地址',
  `is_enable_https` tinyint(1) DEFAULT NULL COMMENT '是否启用HTTPS',
  `is_enable_cache` tinyint(1) DEFAULT NULL COMMENT '是否启用缓存',
  `is_enable` tinyint(1) DEFAULT NULL COMMENT '是否启用',
  `is_default` tinyint(1) DEFAULT NULL COMMENT '是否默认提供者',
  `since_domain` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '自定义域名',
  `order_no` int DEFAULT NULL COMMENT '排序号',
  `remark` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_file_provider_BucketName` (`bucket_name`) USING BTREE,
  KEY `index_sys_file_provider_IsEnable` (`is_enable` DESC) USING BTREE,
  KEY `index_sys_file_provider_IsDefault` (`is_default` DESC) USING BTREE,
  KEY `index_sys_file_provider_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统文件存储提供者表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_file_provider`
--

/*!40000 ALTER TABLE `sys_file_provider` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_file_provider` ENABLE KEYS */;

--
-- Table structure for table `sys_job_cluster`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_job_cluster` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `cluster_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '作业集群Id',
  `description` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '描述信息',
  `status` int NOT NULL COMMENT '状态',
  `updated_time` datetime DEFAULT NULL COMMENT '更新时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统作业集群表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_job_cluster`
--

/*!40000 ALTER TABLE `sys_job_cluster` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_job_cluster` ENABLE KEYS */;

--
-- Table structure for table `sys_job_detail`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_job_detail` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `job_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '作业Id',
  `group_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '组名称',
  `job_type` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '作业类型',
  `assembly_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '程序集',
  `description` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '描述信息',
  `concurrent` tinyint(1) NOT NULL COMMENT '是否并行执行',
  `annotation` tinyint(1) NOT NULL COMMENT '是否扫描特性触发器',
  `properties` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '额外数据',
  `updated_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_type` int NOT NULL COMMENT '作业创建类型',
  `script_code` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '脚本代码',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_job_detail_J` (`job_id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统作业信息表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_job_detail`
--

/*!40000 ALTER TABLE `sys_job_detail` DISABLE KEYS */;
INSERT IGNORE INTO `sys_job_detail` VALUES (864312707358789,'job_EnumToDictJob','default','Admin.NET.Core.EnumToDictJob','Admin.NET.Core','枚举转字典',0,0,'{}','2026-12-22 14:29:04',0,NULL),(864312707715141,'job_log','default','Admin.NET.Core.LogJob','Admin.NET.Core','清理操作日志',0,0,'{}','2026-12-24 00:00:00',0,NULL),(864312707891269,'job_onlineUser','default','Admin.NET.Core.OnlineUserJob','Admin.NET.Core','清理在线用户',0,0,'{}','2026-12-22 14:29:03',0,NULL),(874214643691589,'job_wms_reservation_clean','default','Wms.Application.WmsReservationCleanJob','Wms.Application','清理过期库位预占',0,0,'{}','2026-12-24 11:00:00',0,NULL),(874214643769413,'job_wms_outbound_wave_auto','default','Wms.Application.WmsWaveAutoJob','Wms.Application','出库波次自动成波',0,0,'{}','2026-12-24 11:50:00',0,NULL);
/*!40000 ALTER TABLE `sys_job_detail` ENABLE KEYS */;

--
-- Table structure for table `sys_job_trigger`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_job_trigger` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `trigger_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '触发器Id',
  `job_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '作业Id',
  `trigger_type` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '触发器类型',
  `assembly_name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '程序集',
  `args` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '参数',
  `description` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '描述信息',
  `status` int NOT NULL COMMENT '状态',
  `start_time` datetime DEFAULT NULL COMMENT '起始时间',
  `end_time` datetime DEFAULT NULL COMMENT '结束时间',
  `last_run_time` datetime DEFAULT NULL COMMENT '最近运行时间',
  `next_run_time` datetime DEFAULT NULL COMMENT '下一次运行时间',
  `number_of_runs` bigint NOT NULL COMMENT '触发次数',
  `max_number_of_runs` bigint NOT NULL COMMENT '最大触发次数',
  `number_of_errors` bigint NOT NULL COMMENT '出错次数',
  `max_number_of_errors` bigint NOT NULL COMMENT '最大出错次数',
  `num_retries` int NOT NULL COMMENT '重试次数',
  `retry_timeout` int NOT NULL COMMENT '重试间隔时间(ms)',
  `start_now` tinyint(1) NOT NULL COMMENT '是否立即启动',
  `run_on_start` tinyint(1) NOT NULL COMMENT '是否启动时执行一次',
  `reset_only_once` tinyint(1) NOT NULL COMMENT '是否重置触发次数',
  `updated_time` datetime DEFAULT NULL COMMENT '更新时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统作业触发器表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_job_trigger`
--

/*!40000 ALTER TABLE `sys_job_trigger` DISABLE KEYS */;
INSERT IGNORE INTO `sys_job_trigger` VALUES (864312707629125,'trigger_EnumToDictJob','job_EnumToDictJob','Furion.Schedule.PeriodTrigger','Furion','[1000]','枚举转字典',8,NULL,NULL,'2026-12-22 14:29:01',NULL,1,1,0,0,0,1000,1,1,1,'2026-12-22 14:29:04'),(864312707768389,'trigger_log','job_log','Furion.Schedule.CronTrigger','Furion','[\"@daily\",0]','清理操作日志',1,NULL,NULL,'2026-12-24 00:00:00','2026-12-25 00:00:00',12,0,0,0,0,1000,1,0,1,'2026-12-24 00:00:00'),(864312707948613,'trigger_onlineUser','job_onlineUser','Furion.Schedule.PeriodTrigger','Furion','[1000]','清理在线用户',8,NULL,NULL,'2026-12-22 14:29:01',NULL,1,1,0,0,0,1000,1,1,1,'2026-12-22 14:29:03'),(874214643736645,'trigger_wms_reservation_clean','job_wms_reservation_clean','Furion.Schedule.CronTrigger','Furion','[\"@hourly\",0]','清理过期库位预占',1,NULL,NULL,'2026-12-24 11:00:00','2026-12-24 12:00:00',299,0,0,0,0,1000,1,0,1,'2026-12-24 11:00:00'),(874214643789893,'trigger_wms_outbound_wave_auto','job_wms_outbound_wave_auto','Furion.Schedule.CronTrigger','Furion','[\"@minutely\",0]','每分钟扫描已审核未入波订单自动成波，并补偿已满未下发波次',1,NULL,NULL,'2026-12-24 11:50:00','2026-12-24 11:51:00',17964,0,0,0,0,1000,1,0,1,'2026-12-24 11:50:00');
/*!40000 ALTER TABLE `sys_job_trigger` ENABLE KEYS */;

--
-- Table structure for table `sys_job_trigger_record`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_job_trigger_record` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `job_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '作业Id',
  `trigger_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '触发器Id',
  `number_of_runs` bigint NOT NULL COMMENT '当前运行次数',
  `last_run_time` datetime DEFAULT NULL COMMENT '最近运行时间',
  `next_run_time` datetime DEFAULT NULL COMMENT '下一次运行时间',
  `status` int NOT NULL COMMENT '触发器状态',
  `result` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '本次执行结果',
  `elapsed_time` bigint NOT NULL COMMENT '本次执行耗时',
  `created_time` datetime DEFAULT NULL COMMENT '创建时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统作业触发器运行记录表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_job_trigger_record`
--

/*!40000 ALTER TABLE `sys_job_trigger_record` DISABLE KEYS */;
INSERT IGNORE INTO `sys_job_trigger_record` VALUES (876668459126853,'job_onlineUser','trigger_onlineUser',1,'2026-12-02 15:13:06',NULL,8,NULL,132,'2026-12-02 15:13:08'),(876668461658181,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-02 15:13:06',NULL,8,NULL,867,'2026-12-02 15:13:08'),(876969189023813,'job_onlineUser','trigger_onlineUser',1,'2026-12-03 11:36:47',NULL,8,NULL,79,'2026-12-03 11:36:48'),(876969191784517,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-03 11:36:47',NULL,8,NULL,857,'2026-12-03 11:36:49'),(876992299479109,'job_onlineUser','trigger_onlineUser',1,'2026-12-03 13:10:49',NULL,8,NULL,94,'2026-12-03 13:10:50'),(876992302178373,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-03 13:10:49',NULL,8,NULL,846,'2026-12-03 13:10:51'),(877004472606789,'job_onlineUser','trigger_onlineUser',1,'2026-12-03 14:00:21',NULL,8,NULL,80,'2026-12-03 14:00:22'),(877004475400261,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-03 14:00:21',NULL,8,NULL,898,'2026-12-03 14:00:23'),(877028886065221,'job_onlineUser','trigger_onlineUser',1,'2026-12-03 15:39:41',NULL,8,NULL,72,'2026-12-03 15:39:42'),(877028889362501,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-03 15:39:41',NULL,8,NULL,968,'2026-12-03 15:39:43'),(877043406831685,'job_onlineUser','trigger_onlineUser',1,'2026-12-03 16:38:46',NULL,8,NULL,83,'2026-12-03 16:38:47'),(877043409449029,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-03 16:38:46',NULL,8,NULL,820,'2026-12-03 16:38:48'),(877633629249605,'job_onlineUser','trigger_onlineUser',1,'2026-12-05 08:40:23',NULL,8,NULL,88,'2026-12-05 08:40:25'),(877633631064133,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-05 08:40:23',NULL,8,NULL,697,'2026-12-05 08:40:25'),(878476194365509,'job_onlineUser','trigger_onlineUser',1,'2026-12-07 17:48:47',NULL,8,NULL,427,'2026-12-07 17:48:49'),(878476197511237,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-07 17:48:47',NULL,8,NULL,1391,'2026-12-07 17:48:50'),(878489540796485,'job_onlineUser','trigger_onlineUser',1,'2026-12-07 18:43:06',NULL,8,NULL,439,'2026-12-07 18:43:08'),(878489544138821,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-07 18:43:06',NULL,8,NULL,1436,'2026-12-07 18:43:08'),(878494744281157,'job_onlineUser','trigger_onlineUser',1,'2026-12-07 19:04:16',NULL,8,NULL,550,'2026-12-07 19:04:18'),(878494749114437,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-07 19:04:16',NULL,8,NULL,2005,'2026-12-07 19:04:19'),(878516534861893,'job_onlineUser','trigger_onlineUser',1,'2026-12-07 20:32:56',NULL,8,NULL,329,'2026-12-07 20:32:58'),(878516542799941,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-07 20:32:56',NULL,8,NULL,2472,'2026-12-07 20:33:00'),(878518460137541,'job_onlineUser','trigger_onlineUser',1,'2026-12-07 20:40:46',NULL,8,NULL,303,'2026-12-07 20:40:48'),(878518463230021,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-07 20:40:46',NULL,8,NULL,1192,'2026-12-07 20:40:49'),(878519095115845,'job_onlineUser','trigger_onlineUser',1,'2026-12-07 20:43:21',NULL,8,NULL,307,'2026-12-07 20:43:23'),(878519098548293,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-07 20:43:21',NULL,8,NULL,1279,'2026-12-07 20:43:24'),(878520094216261,'job_onlineUser','trigger_onlineUser',1,'2026-12-07 20:47:25',NULL,8,NULL,486,'2026-12-07 20:47:27'),(878520099307589,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-07 20:47:25',NULL,8,NULL,1902,'2026-12-07 20:47:28'),(878567416586309,'job_log','trigger_log',1,'2026-12-08 00:00:00','2026-12-09 00:00:00',1,NULL,108,'2026-12-08 00:00:00'),(878780157632581,'job_onlineUser','trigger_onlineUser',1,'2026-12-08 14:25:37',NULL,8,NULL,616,'2026-12-08 14:25:39'),(878780164538437,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-08 14:25:37',NULL,8,NULL,2640,'2026-12-08 14:25:41'),(878780810117189,'job_onlineUser','trigger_onlineUser',1,'2026-12-08 14:28:16',NULL,8,NULL,545,'2026-12-08 14:28:18'),(878780815851589,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-08 14:28:16',NULL,8,NULL,2190,'2026-12-08 14:28:20'),(878782261321797,'job_onlineUser','trigger_onlineUser',1,'2026-12-08 14:34:11',NULL,8,NULL,603,'2026-12-08 14:34:12'),(878782271311941,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-08 14:34:10',NULL,8,NULL,3321,'2026-12-08 14:34:15'),(878782783754309,'job_onlineUser','trigger_onlineUser',1,'2026-12-08 14:36:18',NULL,8,NULL,770,'2026-12-08 14:36:20'),(878782792921157,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-08 14:36:18',NULL,8,NULL,3236,'2026-12-08 14:36:22'),(878802013941829,'job_onlineUser','trigger_onlineUser',1,'2026-12-08 15:54:33',NULL,8,NULL,792,'2026-12-08 15:54:35'),(878802024652869,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-08 15:54:32',NULL,8,NULL,3804,'2026-12-08 15:54:37'),(878921310855237,'job_log','trigger_log',2,'2026-12-09 00:00:00','2026-12-10 00:00:00',1,NULL,107,'2026-12-09 00:00:00'),(879053203800133,'job_onlineUser','trigger_onlineUser',1,'2026-12-09 08:56:39',NULL,8,NULL,528,'2026-12-09 08:56:41'),(879053208645701,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-09 08:56:38',NULL,8,NULL,1891,'2026-12-09 08:56:42'),(879275205812293,'job_log','trigger_log',3,'2026-12-10 00:00:00','2026-12-11 00:00:00',1,NULL,239,'2026-12-10 00:00:00'),(879629099659333,'job_log','trigger_log',4,'2026-12-11 00:00:00','2026-12-12 00:00:00',1,NULL,117,'2026-12-11 00:00:00'),(879982994149445,'job_log','trigger_log',5,'2026-12-12 00:00:00','2026-12-13 00:00:00',1,NULL,136,'2026-12-12 00:00:00'),(880336888148037,'job_log','trigger_log',6,'2026-12-13 00:00:00','2026-12-14 00:00:00',1,NULL,40,'2026-12-13 00:00:00'),(880690782806085,'job_log','trigger_log',7,'2026-12-14 00:00:00','2026-12-15 00:00:00',1,NULL,102,'2026-12-14 00:00:00'),(882308512690245,'job_onlineUser','trigger_onlineUser',1,'2026-12-18 13:42:32',NULL,8,NULL,577,'2026-12-18 13:42:34'),(882308515881029,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-18 13:42:31',NULL,8,NULL,1697,'2026-12-18 13:42:35'),(882335803564101,'job_onlineUser','trigger_onlineUser',1,'2026-12-18 15:33:35',NULL,8,NULL,497,'2026-12-18 15:33:37'),(882335807144005,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-18 15:33:34',NULL,8,NULL,1607,'2026-12-18 15:33:37'),(882342950027333,'job_onlineUser','trigger_onlineUser',1,'2026-12-18 16:02:39',NULL,8,NULL,724,'2026-12-18 16:02:41'),(882342955130949,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-18 16:02:39',NULL,8,NULL,2258,'2026-12-18 16:02:43'),(882354576961605,'job_onlineUser','trigger_onlineUser',1,'2026-12-18 16:49:58',NULL,8,NULL,587,'2026-12-18 16:50:00'),(882354582884421,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-18 16:49:58',NULL,8,NULL,2227,'2026-12-18 16:50:01'),(882357168746565,'job_onlineUser','trigger_onlineUser',1,'2026-12-18 17:00:31',NULL,8,NULL,599,'2026-12-18 17:00:33'),(882357176709189,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-18 17:00:31',NULL,8,NULL,2779,'2026-12-18 17:00:35'),(882359932702789,'job_onlineUser','trigger_onlineUser',1,'2026-12-18 17:11:46',NULL,8,NULL,434,'2026-12-18 17:11:47'),(882359937945669,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-18 17:11:46',NULL,8,NULL,1853,'2026-12-18 17:11:49'),(882438991941701,'job_onlineUser','trigger_onlineUser',1,'2026-12-18 22:33:27',NULL,8,NULL,650,'2026-12-18 22:33:29'),(882438995505221,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-18 22:33:27',NULL,8,NULL,1873,'2026-12-18 22:33:30'),(882689284370501,'job_onlineUser','trigger_onlineUser',1,'2026-12-19 15:31:54',NULL,8,NULL,630,'2026-12-19 15:31:56'),(882689291370565,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-19 15:31:53',NULL,8,NULL,2598,'2026-12-19 15:31:57'),(882814149201989,'job_log','trigger_log',8,'2026-12-20 00:00:00','2026-12-21 00:00:00',1,NULL,120,'2026-12-20 00:00:00'),(883168043667525,'job_log','trigger_log',9,'2026-12-21 00:00:00','2026-12-22 00:00:00',1,NULL,129,'2026-12-21 00:00:00'),(883521938149445,'job_log','trigger_log',10,'2026-12-22 00:00:00','2026-12-23 00:00:00',1,NULL,147,'2026-12-22 00:00:00'),(883677450559557,'job_onlineUser','trigger_onlineUser',1,'2026-12-22 10:32:45',NULL,8,NULL,758,'2026-12-22 10:32:47'),(883677455528005,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-22 10:32:45',NULL,8,NULL,2200,'2026-12-22 10:32:48'),(883735514337349,'job_onlineUser','trigger_onlineUser',1,'2026-12-22 14:29:01',NULL,8,NULL,492,'2026-12-22 14:29:03'),(883735518978117,'job_EnumToDictJob','trigger_EnumToDictJob',1,'2026-12-22 14:29:01',NULL,8,NULL,1871,'2026-12-22 14:29:04'),(883875832221765,'job_log','trigger_log',11,'2026-12-23 00:00:00','2026-12-24 00:00:00',1,NULL,73,'2026-12-23 00:00:00'),(883964305535045,'job_wms_reservation_clean','trigger_wms_reservation_clean',270,'2026-12-23 06:00:00','2026-12-23 07:00:00',1,NULL,11,'2026-12-23 06:00:00'),(883979051081797,'job_wms_reservation_clean','trigger_wms_reservation_clean',271,'2026-12-23 07:00:00','2026-12-23 08:00:00',1,NULL,7,'2026-12-23 07:00:00'),(883993796689989,'job_wms_reservation_clean','trigger_wms_reservation_clean',272,'2026-12-23 08:00:00','2026-12-23 09:00:00',1,NULL,6,'2026-12-23 08:00:00'),(884008542330949,'job_wms_reservation_clean','trigger_wms_reservation_clean',273,'2026-12-23 09:00:00','2026-12-23 10:00:00',1,NULL,12,'2026-12-23 09:00:00'),(884023287955525,'job_wms_reservation_clean','trigger_wms_reservation_clean',274,'2026-12-23 10:00:00','2026-12-23 11:00:00',1,NULL,11,'2026-12-23 10:00:00'),(884038033600581,'job_wms_reservation_clean','trigger_wms_reservation_clean',275,'2026-12-23 11:00:00','2026-12-23 12:00:00',1,NULL,16,'2026-12-23 11:00:00'),(884052779376709,'job_wms_reservation_clean','trigger_wms_reservation_clean',276,'2026-12-23 12:00:00','2026-12-23 13:00:00',1,NULL,21,'2026-12-23 12:00:00'),(884067524825157,'job_wms_reservation_clean','trigger_wms_reservation_clean',277,'2026-12-23 13:00:00','2026-12-23 14:00:00',1,NULL,17,'2026-12-23 13:00:00'),(884082271076421,'job_wms_reservation_clean','trigger_wms_reservation_clean',278,'2026-12-23 14:00:00','2026-12-23 15:00:00',1,NULL,20,'2026-12-23 14:00:00'),(884097016225861,'job_wms_reservation_clean','trigger_wms_reservation_clean',279,'2026-12-23 15:00:00','2026-12-23 16:00:00',1,NULL,28,'2026-12-23 15:00:00'),(884111761727557,'job_wms_reservation_clean','trigger_wms_reservation_clean',280,'2026-12-23 16:00:00','2026-12-23 17:00:00',1,NULL,15,'2026-12-23 16:00:00'),(884126508187717,'job_wms_reservation_clean','trigger_wms_reservation_clean',281,'2026-12-23 17:00:00','2026-12-23 18:00:00',1,NULL,42,'2026-12-23 17:00:00'),(884141252882501,'job_wms_reservation_clean','trigger_wms_reservation_clean',282,'2026-12-23 18:00:00','2026-12-23 19:00:00',1,NULL,15,'2026-12-23 18:00:00'),(884155998445637,'job_wms_reservation_clean','trigger_wms_reservation_clean',283,'2026-12-23 19:00:00','2026-12-23 20:00:00',1,NULL,26,'2026-12-23 19:00:00'),(884170744016965,'job_wms_reservation_clean','trigger_wms_reservation_clean',284,'2026-12-23 20:00:00','2026-12-23 21:00:00',1,NULL,25,'2026-12-23 20:00:00'),(884185489920069,'job_wms_reservation_clean','trigger_wms_reservation_clean',285,'2026-12-23 21:00:00','2026-12-23 22:00:00',1,NULL,63,'2026-12-23 21:00:00'),(884200235294789,'job_wms_reservation_clean','trigger_wms_reservation_clean',286,'2026-12-23 22:00:00','2026-12-23 23:00:00',1,NULL,15,'2026-12-23 22:00:00'),(884214981079109,'job_wms_reservation_clean','trigger_wms_reservation_clean',287,'2026-12-23 23:00:00','2026-12-24 00:00:00',1,NULL,47,'2026-12-23 23:00:00'),(884229726875717,'job_wms_reservation_clean','trigger_wms_reservation_clean',288,'2026-12-24 00:00:00','2026-12-24 01:00:00',1,NULL,7,'2026-12-24 00:00:00'),(884229727207493,'job_log','trigger_log',12,'2026-12-24 00:00:00','2026-12-25 00:00:00',1,NULL,168,'2026-12-24 00:00:00'),(884244472062021,'job_wms_reservation_clean','trigger_wms_reservation_clean',289,'2026-12-24 01:00:00','2026-12-24 02:00:00',1,NULL,20,'2026-12-24 01:00:00'),(884259217600581,'job_wms_reservation_clean','trigger_wms_reservation_clean',290,'2026-12-24 02:00:00','2026-12-24 03:00:00',1,NULL,9,'2026-12-24 02:00:00'),(884273963176005,'job_wms_reservation_clean','trigger_wms_reservation_clean',291,'2026-12-24 03:00:00','2026-12-24 04:00:00',1,NULL,8,'2026-12-24 03:00:00'),(884288708776005,'job_wms_reservation_clean','trigger_wms_reservation_clean',292,'2026-12-24 04:00:00','2026-12-24 05:00:00',1,NULL,9,'2026-12-24 04:00:00'),(884303454457925,'job_wms_reservation_clean','trigger_wms_reservation_clean',293,'2026-12-24 05:00:00','2026-12-24 06:00:00',1,NULL,16,'2026-12-24 05:00:00'),(884318200119365,'job_wms_reservation_clean','trigger_wms_reservation_clean',294,'2026-12-24 06:00:00','2026-12-24 07:00:00',1,NULL,22,'2026-12-24 06:00:00'),(884332945686597,'job_wms_reservation_clean','trigger_wms_reservation_clean',295,'2026-12-24 07:00:00','2026-12-24 08:00:00',1,NULL,18,'2026-12-24 07:00:00'),(884347691249733,'job_wms_reservation_clean','trigger_wms_reservation_clean',296,'2026-12-24 08:00:00','2026-12-24 09:00:00',1,NULL,18,'2026-12-24 08:00:00'),(884362437128261,'job_wms_reservation_clean','trigger_wms_reservation_clean',297,'2026-12-24 09:00:00','2026-12-24 10:00:00',1,NULL,87,'2026-12-24 09:00:00'),(884377182593093,'job_wms_reservation_clean','trigger_wms_reservation_clean',298,'2026-12-24 10:00:00','2026-12-24 11:00:00',1,NULL,27,'2026-12-24 10:00:00'),(884391928152133,'job_wms_reservation_clean','trigger_wms_reservation_clean',299,'2026-12-24 11:00:00','2026-12-24 12:00:00',1,NULL,36,'2026-12-24 11:00:00'),(884397089054789,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17935,'2026-12-24 11:21:00','2026-12-24 11:22:00',1,NULL,48,'2026-12-24 11:21:00'),(884397334798405,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17936,'2026-12-24 11:22:00','2026-12-24 11:23:00',1,NULL,35,'2026-12-24 11:22:00'),(884397580603461,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17937,'2026-12-24 11:23:00','2026-12-24 11:24:00',1,NULL,54,'2026-12-24 11:23:00'),(884397826326597,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17938,'2026-12-24 11:24:00','2026-12-24 11:25:00',1,NULL,46,'2026-12-24 11:24:00'),(884398072160325,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17939,'2026-12-24 11:25:00','2026-12-24 11:26:00',1,NULL,55,'2026-12-24 11:25:00'),(884398317903941,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17940,'2026-12-24 11:26:00','2026-12-24 11:27:00',1,NULL,57,'2026-12-24 11:26:00'),(884398563749957,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17941,'2026-12-24 11:27:00','2026-12-24 11:28:00',1,NULL,64,'2026-12-24 11:27:00'),(884398809518149,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17942,'2026-12-24 11:28:00','2026-12-24 11:29:00',1,NULL,53,'2026-12-24 11:28:00'),(884399057715269,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17943,'2026-12-24 11:29:00','2026-12-24 11:30:00',1,NULL,425,'2026-12-24 11:29:01'),(884399301472325,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17944,'2026-12-24 11:30:00','2026-12-24 11:31:00',1,NULL,51,'2026-12-24 11:30:00'),(884399547134021,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17945,'2026-12-24 11:31:00','2026-12-24 11:32:00',1,NULL,115,'2026-12-24 11:31:00'),(884399792541765,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17946,'2026-12-24 11:32:00','2026-12-24 11:33:00',1,NULL,62,'2026-12-24 11:32:00'),(884400038211653,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17947,'2026-12-24 11:33:00','2026-12-24 11:34:00',1,NULL,50,'2026-12-24 11:33:00'),(884400284041285,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17948,'2026-12-24 11:34:00','2026-12-24 11:35:00',1,NULL,53,'2026-12-24 11:34:00'),(884400529686597,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17949,'2026-12-24 11:35:00','2026-12-24 11:36:00',1,NULL,47,'2026-12-24 11:35:00'),(884400775442501,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17950,'2026-12-24 11:36:00','2026-12-24 11:37:00',1,NULL,45,'2026-12-24 11:36:00'),(884401021272133,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17951,'2026-12-24 11:37:00','2026-12-24 11:38:00',1,NULL,62,'2026-12-24 11:37:00'),(884401267441733,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17952,'2026-12-24 11:38:00','2026-12-24 11:39:00',1,NULL,133,'2026-12-24 11:38:00'),(884401513025605,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17953,'2026-12-24 11:39:00','2026-12-24 11:40:00',1,NULL,62,'2026-12-24 11:39:00'),(884401758621765,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17954,'2026-12-24 11:40:00','2026-12-24 11:41:00',1,NULL,54,'2026-12-24 11:40:00'),(884402004598853,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17955,'2026-12-24 11:41:00','2026-12-24 11:42:00',1,NULL,112,'2026-12-24 11:41:00'),(884402250178629,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17956,'2026-12-24 11:42:00','2026-12-24 11:43:00',1,NULL,56,'2026-12-24 11:42:00'),(884402495819845,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17957,'2026-12-24 11:43:00','2026-12-24 11:44:00',1,NULL,50,'2026-12-24 11:43:00'),(884402741624901,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17958,'2026-12-24 11:44:00','2026-12-24 11:45:00',1,NULL,51,'2026-12-24 11:44:00'),(884402987429957,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17959,'2026-12-24 11:45:00','2026-12-24 11:46:00',1,NULL,69,'2026-12-24 11:45:00'),(884403233501253,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17960,'2026-12-24 11:46:00','2026-12-24 11:47:00',1,NULL,115,'2026-12-24 11:46:00'),(884403479523397,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17961,'2026-12-24 11:47:00','2026-12-24 11:48:00',1,NULL,132,'2026-12-24 11:47:00'),(884403725168709,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17962,'2026-12-24 11:48:00','2026-12-24 11:49:00',1,NULL,96,'2026-12-24 11:48:00'),(884403972272197,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17963,'2026-12-24 11:49:00','2026-12-24 11:50:00',1,NULL,198,'2026-12-24 11:49:01'),(884404217045061,'job_wms_outbound_wave_auto','trigger_wms_outbound_wave_auto',17964,'2026-12-24 11:50:00','2026-12-24 11:51:00',1,NULL,72,'2026-12-24 11:50:00');
/*!40000 ALTER TABLE `sys_job_trigger_record` ENABLE KEYS */;

--
-- Table structure for table `sys_lang`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_lang` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '语言名称',
  `code` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '语言代码',
  `iso_code` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT 'ISO 语言代码',
  `url_code` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT 'URL 语言代码',
  `direction` int NOT NULL DEFAULT '1' COMMENT '书写方向',
  `date_format` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '日期格式',
  `time_format` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '时间格式',
  `week_start` int NOT NULL DEFAULT '7' COMMENT '每周起始日',
  `grouping` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '分组符号',
  `decimal_point` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '小数点符号',
  `thousands_sep` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '千分位分隔符',
  `active` tinyint(1) NOT NULL COMMENT '是否启用',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_lang_N` (`name`) USING BTREE,
  KEY `index_sys_lang_C` (`code`) USING BTREE,
  KEY `index_sys_lang_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='语言配置';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_lang`
--

/*!40000 ALTER TABLE `sys_lang` DISABLE KEYS */;
INSERT IGNORE INTO `sys_lang` VALUES (1300000000001,'Chinese (Simplified) / 简体中文','zh-CN','zh_CN','zh-cn',1,'%Y年%m月%d日','%H时%M分%S秒',7,'[3,0]','.',',',1,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000002,'Chinese (HK) / 繁體中文','zh-HK','zh_HK','zh-hk',1,'%Y年%m月%d日 %A','%I時%M分%S秒',7,'[3,0]','.',',',1,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000003,'Chinese (Traditional) / 繁體中文','zh-TW','zh_TW','zh-tw',1,'%Y年%m月%d日','%H時%M分%S秒',7,'[3,0]','.',',',1,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000004,'Italian / Italiano','it-IT','it','it',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',','.',1,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000005,'English (US)','en-US','en','en',1,'%m/%d/%Y','%H:%M:%S',7,'[3,0]','.',',',1,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000006,'Amharic / አምሃርኛ','am-ET','am_ET','am-et',1,'%d/%m/%Y','%I:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000007,'Arabic / الْعَرَبيّة','ar-001','ar','ar',2,'%d %b, %Y','%I:%M:%S',6,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000008,'Arabic (Syria) / الْعَرَبيّة','ar-SY','ar_SY','ar-sy',2,'%d %b, %Y','%I:%M:%S',6,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000009,'Azerbaijani / Azərbaycanca','az-AZ','az','az',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000010,'Basque / Euskara','eu-ES','eu_ES','eu-es',1,'%a, %Y.eko %bren %da','%H:%M:%S',1,'[]',',','null',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000011,'Bengali / বাংলা','bn-IN','bn_IN','bn-in',1,'%A %d %b %Y','%I:%M:%S',1,'[]',',','null',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000012,'Bosnian / bosanski jezik','bs-BA','bs','bs',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000013,'Bulgarian / български език','bg-BG','bg','bg',1,'%d.%m.%Y','%H,%M,%S',1,'[3,0]',',','null',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000014,'Catalan / Català','ca-ES','ca_ES','ca-es',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000015,'Croatian / hrvatski jezik','hr-HR','hr','hr',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000016,'Czech / Čeština','cs-CZ','cs_CZ','cs-cz',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000017,'Danish / Dansk','da-DK','da_DK','da-dk',1,'%d-%m-%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000018,'Dutch (BE) / Nederlands (BE)','nl-BE','nl_BE','nl-be',1,'%d-%m-%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000019,'Dutch / Nederlands','nl-NL','nl','nl',1,'%d-%m-%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000020,'English (AU)','en-AU','en_AU','en-au',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000021,'English (CA)','en-CA','en_CA','en-ca',1,'%Y-%m-%d','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000022,'English (UK)','en-GB','en_GB','en-gb',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000023,'English (IN)','en-IN','en_IN','en-in',1,'%d/%m/%Y','%H:%M:%S',7,'[3,2,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000024,'Estonian / Eesti keel','et-EE','et','et',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000025,'Finnish / Suomi','fi-FI','fi','fi',1,'%d.%m.%Y','%H.%M.%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000026,'French (BE) / Français (BE)','fr-BE','fr_BE','fr-be',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000027,'French (CA) / Français (CA)','fr-CA','fr_CA','fr-ca',1,'%Y-%m-%d','%H:%M:%S',7,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000028,'French (CH) / Français (CH)','fr-CH','fr_CH','fr-ch',1,'%d. %m. %Y','%H:%M:%S',1,'[3,0]','.','\'',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000029,'French / Français','fr-FR','fr','fr',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000030,'Galician / Galego','gl-ES','gl','gl',1,'%d/%m/%Y','%H:%M:%S',1,'[]',',','null',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000031,'Georgian / ქართული ენა','ka-GE','ka','ka',1,'%m/%d/%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000032,'German / Deutsch','de-DE','de','de',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000033,'German (CH) / Deutsch (CH)','de-CH','de_CH','de-ch',1,'%d.%m.%Y','%H:%M:%S',1,'[3,3]','.','\'',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000034,'Greek / Ελληνικά','el-GR','el_GR','el-gr',1,'%d/%m/%Y','%I:%M:%S %p',1,'[]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000035,'Gujarati / ગુજરાતી','gu-IN','gu','gu',1,'%A %d %b %Y','%I:%M:%S',7,'[]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000036,'Hebrew / עִבְרִי','he-IL','he','he',2,'%d/%m/%Y','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000037,'Hindi / हिंदी','hi-IN','hi','hi',1,'%A %d %b %Y','%I:%M:%S',7,'[]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000038,'Hungarian / Magyar','hu-HU','hu','hu',1,'%Y-%m-%d','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000039,'Indonesian / Bahasa Indonesia','id-ID','id','id',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000040,'Japanese / 日本語','ja-JP','ja','ja',1,'%Y年%m月%d日','%H時%M分%S秒',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000041,'Kabyle / Taqbaylit','kab-DZ','kab','kab',1,'%m/%d/%Y','%I:%M:%S %p',6,'[]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000042,'Khmer / ភាសាខ្មែរ','km-KH','km','km',1,'%d %B %Y','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000043,'Korean (KP) / 한국어 (KP)','ko-KP','ko_KP','ko-kp',1,'%m/%d/%Y','%I:%M:%S %p',1,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000044,'Korean (KR) / 한국어 (KR)','ko-KR','ko_KR','ko-kr',1,'%Y년 %m월 %d일','%H시 %M분 %S초',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000045,'Lao / ພາສາລາວ','lo-LA','lo','lo',1,'%d/%m/y','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000046,'Latvian / latviešu valoda','lv-LV','lv','lv',1,'%Y.%m.%d.','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000047,'Lithuanian / Lietuvių kalba','lt-LT','lt','lt',1,'%Y-%m-%d','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000048,'Luxembourgish','lb-LU','lb','lb',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000049,'Macedonian / македонски јазик','mk-MK','mk','mk',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000050,'Malayalam / മലയാളം','ml-IN','ml','ml',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000051,'Mongolian / монгол','mn-MN','mn','mn',1,'%Y-%m-%d','%H:%M:%S',7,'[3,0]','.','\'',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000052,'Malay / Bahasa Melayu','ms-MY','ms','ms',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000053,'Norwegian Bokmål / Norsk bokmål','nb-NO','nb_NO','nb-no',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000054,'Persian / فارسی','fa-IR','fa','fa',2,'%Y/%m/%d','%H:%M:%S',6,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000055,'Polish / Język polski','pl-PL','pl','pl',1,'%d.%m.%Y','%H:%M:%S',1,'[]',',','null',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000056,'Portuguese (AO) / Português (AO)','pt-AO','pt_AO','pt-ao',1,'%d-%m-%Y','%H:%M:%S',1,'[]',',','null',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000057,'Portuguese (BR) / Português (BR)','pt-BR','pt_BR','pt-br',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000058,'Portuguese / Português','pt-PT','pt','pt',1,'%d-%m-%Y','%H:%M:%S',1,'[]',',','null',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000059,'Romanian / română','ro-RO','ro','ro',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000060,'Russian / русский язык','ru-RU','ru','ru',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000061,'Serbian (Cyrillic) / српски','sr-Cyrl-RS','sr_RS','sr-rs',1,'%d.%m.%Y.','%H:%M:%S',7,'[]',',','null',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000062,'Serbian (Latin) / srpski','sr-Latn-RS','sr@latin','sr@latin',1,'%m/%d/%Y','%I:%M:%S %p',7,'[]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000063,'Slovak / Slovenský jazyk','sk-SK','sk','sk',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000064,'Slovenian / slovenščina','sl-SI','sl','sl',1,'%d. %m. %Y','%H:%M:%S',1,'[]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000065,'Spanish (AR) / Español (AR)','es-AR','es_AR','es-ar',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000066,'Spanish (BO) / Español (BO)','es-BO','es_BO','es-bo',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000067,'Spanish (CL) / Español (CL)','es-CL','es_CL','es-cl',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000068,'Spanish (CO) / Español (CO)','es-CO','es_CO','es-co',1,'%d-%m-%Y','%H:%M:%S',7,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000069,'Spanish (CR) / Español (CR)','es-CR','es_CR','es-cr',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000070,'Spanish (DO) / Español (DO)','es-DO','es_DO','es-do',1,'%d/%m/%Y','%I:%M:%S %p',1,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000071,'Spanish (EC) / Español (EC)','es-EC','es_EC','es-ec',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000072,'Spanish (GT) / Español (GT)','es-GT','es_GT','es-gt',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000073,'Spanish (MX) / Español (MX)','es-MX','es_MX','es-mx',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000074,'Spanish (PA) / Español (PA)','es-PA','es_PA','es-pa',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000075,'Spanish (PE) / Español (PE)','es-PE','es_PE','es-pe',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000076,'Spanish (PY) / Español (PY)','es-PY','es_PY','es-py',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000077,'Spanish (UY) / Español (UY)','es-UY','es_UY','es-uy',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000078,'Spanish (VE) / Español (VE)','es-VE','es_VE','es-ve',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000079,'Spanish / Español','es-ES','es','es',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000080,'Swedish / Svenska','sv-SE','sv','sv',1,'%Y-%m-%d','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000081,'Thai / ภาษาไทย','th-TH','th','th',1,'%d/%m/%Y','%H:%M:%S',7,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000082,'Tagalog / Filipino','tl-PH','tl','tl',1,'%m/%d/%y','%H:%M:%S',1,'[3,0]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000083,'Turkish / Türkçe','tr-TR','tr','tr',1,'%d-%m-%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000084,'Ukrainian / українська','uk-UA','uk','uk',1,'%d.%m.%Y','%H:%M:%S',1,'[3,0]',',',' ',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000085,'Vietnamese / Tiếng Việt','vi-VN','vi','vi',1,'%d/%m/%Y','%H:%M:%S',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000086,'Albanian / Shqip','sq-AL','sq','sq',1,'%Y-%b-%d','%I.%M.%S.',1,'[3,0]',',','.',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000087,'Telugu / తెలుగు','te-IN','te','te',1,'%B %d %A %Y','%p%I.%M.%S',7,'[]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000088,'Burmese / ဗမာစာ','my-MM','my','mya',1,'%Y %b %d %A','%I:%M:%S %p',7,'[3,3]','.',',',0,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_lang` ENABLE KEYS */;

--
-- Table structure for table `sys_lang_text`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_lang_text` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `entity_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '所属实体名',
  `entity_id` bigint NOT NULL COMMENT '所属实体ID',
  `field_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '字段名',
  `lang_code` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '语言代码',
  `content` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '翻译内容',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_lang_text_N` (`entity_name`) USING BTREE,
  KEY `index_sys_lang_text_F` (`field_name`) USING BTREE,
  KEY `index_sys_lang_text_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='翻译表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_lang_text`
--

/*!40000 ALTER TABLE `sys_lang_text` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_lang_text` ENABLE KEYS */;

--
-- Table structure for table `sys_ldap`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_ldap` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `host` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '主机',
  `port` int NOT NULL COMMENT '端口',
  `base_dn` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '用户搜索基准',
  `bind_dn` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '绑定DN',
  `bind_pass` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '绑定密码',
  `auth_filter` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '用户过滤规则',
  `version` int NOT NULL COMMENT 'Ldap版本',
  `bind_attr_account` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '绑定域账号字段属性值',
  `bind_attr_employee_id` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '绑定用户EmployeeId属性值',
  `bind_attr_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '绑定对象Code属性值',
  `status` int NOT NULL COMMENT '状态',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `is_delete` tinyint(1) NOT NULL COMMENT '软删除',
  `delete_time` datetime DEFAULT NULL COMMENT '软删除时间',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_ldap_D` (`is_delete`) USING BTREE,
  KEY `index_sys_ldap_DT` (`delete_time`) USING BTREE,
  KEY `index_sys_ldap_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统域登录信息配置表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_ldap`
--

/*!40000 ALTER TABLE `sys_ldap` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_ldap` ENABLE KEYS */;

--
-- Table structure for table `sys_log_diff`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_log_diff` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `diff_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '差异数据',
  `sql` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT 'Sql',
  `parameters` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '参数',
  `business_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '业务对象',
  `diff_type` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '差异操作',
  `elapsed` bigint DEFAULT NULL COMMENT '耗时',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_log_diff_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统差异日志表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_log_diff`
--

/*!40000 ALTER TABLE `sys_log_diff` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_log_diff` ENABLE KEYS */;

--
-- Table structure for table `sys_menu`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_menu` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `pid` bigint NOT NULL COMMENT '父Id',
  `type` int NOT NULL COMMENT '菜单类型',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '路由名称',
  `path` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '路由地址',
  `component` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '组件路径',
  `redirect` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '重定向',
  `permission` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '权限标识',
  `title` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '菜单名称',
  `icon` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '图标',
  `is_iframe` tinyint(1) NOT NULL COMMENT '是否内嵌',
  `out_link` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '外链链接',
  `is_hide` tinyint(1) NOT NULL COMMENT '是否隐藏',
  `is_keep_alive` tinyint(1) NOT NULL COMMENT '是否缓存',
  `is_affix` tinyint(1) NOT NULL COMMENT '是否固定',
  `order_no` int NOT NULL COMMENT '排序',
  `status` int NOT NULL COMMENT '状态',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_menu_T` (`title`) USING BTREE,
  KEY `index_sys_menu_T2` (`type`) USING BTREE,
  KEY `index_sys_menu_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统菜单表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_menu`
--

/*!40000 ALTER TABLE `sys_menu` DISABLE KEYS */;
INSERT IGNORE INTO `sys_menu` VALUES (1300100000101,0,1,'dashboard','/dashboard','Layout',NULL,NULL,'工作台','ele-HomeFilled',0,NULL,1,1,0,0,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300100010101,1300100000101,2,'home','/dashboard/home','/home/index',NULL,NULL,'工作台','ele-HomeFilled',0,NULL,0,1,1,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300100010201,1300100000101,2,'notice','/dashboard/notice','/home/notice/index',NULL,NULL,'站内信','ele-Bell',0,NULL,0,1,0,101,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200000101,0,1,'system','/system','Layout',NULL,NULL,'系统管理','ele-Setting',0,NULL,0,1,0,10000,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200010101,1300200000101,2,'sysUser','/system/user','/system/user/index',NULL,NULL,'账号管理','ele-User',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200010201,1300200010101,3,NULL,NULL,NULL,NULL,'sysUser:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200010301,1300200010101,3,NULL,NULL,NULL,NULL,'sysUser:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200010401,1300200010101,3,NULL,NULL,NULL,NULL,'sysUser:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200010501,1300200010101,3,NULL,NULL,NULL,NULL,'sysUser:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200010601,1300200010101,3,NULL,NULL,NULL,NULL,'sysUser:detail','详情','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200010701,1300200010101,3,NULL,NULL,NULL,NULL,'sysUser:grantRole','授权角色','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200010801,1300200010101,3,NULL,NULL,NULL,NULL,'sysUser:resetPwd','重置密码','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200010901,1300200010101,3,NULL,NULL,NULL,NULL,'sysUser:setStatus','设置状态','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200011001,1300200010101,3,NULL,NULL,NULL,NULL,'sysOnlineUser:forceOffline','强制下线','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200011101,1300200010101,3,NULL,NULL,NULL,NULL,'sysUser:unlockLogin','解除锁定','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200020101,1300200000101,2,'sysRole','/system/role','/system/role/index',NULL,NULL,'角色管理','ele-Help',0,NULL,0,1,0,110,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200020201,1300200020101,3,NULL,NULL,NULL,NULL,'sysRole:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200020301,1300200020101,3,NULL,NULL,NULL,NULL,'sysRole:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200020401,1300200020101,3,NULL,NULL,NULL,NULL,'sysRole:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200020501,1300200020101,3,NULL,NULL,NULL,NULL,'sysRole:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200020601,1300200020101,3,NULL,NULL,NULL,NULL,'sysRole:grantMenu','授权菜单','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200020701,1300200020101,3,NULL,NULL,NULL,NULL,'sysRole:grantDataScope','授权数据','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200020801,1300200020101,3,NULL,NULL,NULL,NULL,'sysRole:setStatus','设置状态','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200030101,1300200000101,2,'sysOrg','/system/org','/system/org/index',NULL,NULL,'机构管理','ele-OfficeBuilding',0,NULL,0,1,0,120,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200030201,1300200030101,3,NULL,NULL,NULL,NULL,'sysOrg:list','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200030301,1300200030101,3,NULL,NULL,NULL,NULL,'sysOrg:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200030401,1300200030101,3,NULL,NULL,NULL,NULL,'sysOrg:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200030501,1300200030101,3,NULL,NULL,NULL,NULL,'sysOrg:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200040101,1300200000101,2,'sysPos','/system/pos','/system/pos/index',NULL,NULL,'职位管理','ele-Mug',0,NULL,0,1,0,130,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200040201,1300200040101,3,NULL,NULL,NULL,NULL,'sysPos:list','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200040301,1300200040101,3,NULL,NULL,NULL,NULL,'sysPos:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200040401,1300200040101,3,NULL,NULL,NULL,NULL,'sysPos:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200040501,1300200040101,3,NULL,NULL,NULL,NULL,'sysPos:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200050101,1300200000101,2,'sysUserCenter','/system/userCenter','/system/user/component/userCenter',NULL,NULL,'个人中心','ele-Medal',0,NULL,0,1,0,140,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200050201,1300200050101,3,NULL,NULL,NULL,NULL,'sysUser:changePwd','修改密码','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200050301,1300200050101,3,NULL,NULL,NULL,NULL,'sysUser:baseInfo','基本信息','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200050401,1300200050101,3,NULL,NULL,NULL,NULL,'sysFile:uploadSignature','电子签名','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200050501,1300200050101,3,NULL,NULL,NULL,NULL,'sysFile:uploadAvatar','上传头像','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200060101,1300200000101,2,'sysNotice','/system/notice','/system/notice/index',NULL,NULL,'通知公告','ele-Bell',0,NULL,1,1,0,150,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200060201,1300200060101,3,NULL,NULL,NULL,NULL,'sysNotice:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200060301,1300200060101,3,NULL,NULL,NULL,NULL,'sysNotice:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200060401,1300200060101,3,NULL,NULL,NULL,NULL,'sysNotice:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200060501,1300200060101,3,NULL,NULL,NULL,NULL,'sysNotice:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200060601,1300200060101,3,NULL,NULL,NULL,NULL,'sysNotice:public','发布','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200060701,1300200060101,3,NULL,NULL,NULL,NULL,'sysNotice:cancel','撤回','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200070101,1300200000101,2,'sysWechatUser','/system/weChatUser','/system/weChatUser/index',NULL,NULL,'三方账号','ele-ChatDotRound',0,NULL,1,1,0,160,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200070201,1300200070101,3,NULL,NULL,NULL,NULL,'sysWechatUser:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200070301,1300200070101,3,NULL,NULL,NULL,NULL,'sysWechatUser:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200070401,1300200070101,3,NULL,NULL,NULL,NULL,'sysWechatUser:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200070501,1300200070101,3,NULL,NULL,NULL,NULL,'sysWechatUser:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200080101,1300200000101,2,'sysLdap','/system/ldap','/system/ldap/index',NULL,NULL,'AD域配置','ele-Place',0,NULL,1,1,0,170,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200080201,1300200080101,3,NULL,NULL,NULL,NULL,'sysLdap:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200080301,1300200080101,3,NULL,NULL,NULL,NULL,'sysLdap:detail','详情','ele-Menu',0,NULL,0,1,0,110,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200080401,1300200080101,3,NULL,NULL,NULL,NULL,'sysLdap:update','编辑','ele-Menu',0,NULL,0,1,0,120,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200080501,1300200080101,3,NULL,NULL,NULL,NULL,'sysLdap:add','增加','ele-Menu',0,NULL,0,1,0,130,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200080601,1300200080101,3,NULL,NULL,NULL,NULL,'sysLdap:delete','删除','ele-Menu',0,NULL,0,1,0,140,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200080701,1300200080101,3,NULL,NULL,NULL,NULL,'sysLdap:syncUser','同步域账户','ele-Menu',0,NULL,0,1,0,150,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200080801,1300200080101,3,NULL,NULL,NULL,NULL,'sysLdap:syncOrg','同步域组织','ele-Menu',0,NULL,0,1,0,160,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200090101,1300200000101,2,'sysTenantConfig','/system/tenantConfig','/system/tenantConfig/index',NULL,NULL,'系统参数','ele-DocumentCopy',0,NULL,0,1,0,180,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200090201,1300200090101,3,NULL,NULL,NULL,NULL,'sysTenantConfig:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200090301,1300200090101,3,NULL,NULL,NULL,NULL,'sysTenantConfig:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200090401,1300200090101,3,NULL,NULL,NULL,NULL,'sysTenantConfig:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200090501,1300200090101,3,NULL,NULL,NULL,NULL,'sysTenantConfig:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200100101,1300200000101,2,'sysLang','/system/lang','/system/lang/index',NULL,NULL,'语言管理','iconfont icon-diqiu',0,NULL,1,1,0,190,1,NULL,'2025-06-28 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200100201,1300200100101,3,NULL,NULL,NULL,NULL,'sysLang:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200100301,1300200100101,3,NULL,NULL,NULL,NULL,'sysLang:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200100401,1300200100101,3,NULL,NULL,NULL,NULL,'sysLang:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200100501,1300200100101,3,NULL,NULL,NULL,NULL,'sysLang:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200200101,1300200000101,2,'sysLangText','/system/langText','/system/langText/index',NULL,NULL,'翻译管理','iconfont icon-zhongyingwen',0,NULL,1,1,0,200,1,NULL,'2025-06-28 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200200201,1300200200101,3,NULL,NULL,NULL,NULL,'sysLangText:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200200301,1300200200101,3,NULL,NULL,NULL,NULL,'sysLangText:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200200401,1300200200101,3,NULL,NULL,NULL,NULL,'sysLangText:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300200200501,1300200200101,3,NULL,NULL,NULL,NULL,'sysLangText:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300000101,0,1,'platform','/platform','Layout',NULL,NULL,'平台管理','ele-Operation',0,NULL,0,1,0,11000,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300010101,1300300000101,2,'sysTenant','/platform/tenant','/system/tenant/index',NULL,NULL,'租户管理','ele-School',0,NULL,1,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300010201,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300010301,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300010401,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300010501,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300010601,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:grantMenu','授权菜单','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300010701,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:resetPwd','重置密码','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300010801,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:createDb','生成库','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300010901,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:setStatus','设置状态','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300011001,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:syncGrantMenu','同步授权','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300011101,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:changeTenant','切换租户','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300011201,1300300010101,3,NULL,NULL,NULL,NULL,'sysTenant:goTenant','进入租管端','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300020101,1300300000101,2,'sysUserRegWay','/platform/regWay','/system/userRegWay/index',NULL,NULL,'注册方案','ele-Pointer',0,NULL,1,1,0,105,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300020201,1300300020101,3,NULL,NULL,NULL,NULL,'sysUserRegWay:list','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300020301,1300300020101,3,NULL,NULL,NULL,NULL,'sysUserRegWay:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300020401,1300300020101,3,NULL,NULL,NULL,NULL,'sysUserRegWay:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300020501,1300300020101,3,NULL,NULL,NULL,NULL,'sysUserRegWay:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300030101,1300300000101,2,'sysMenu','/platform/menu','/system/menu/index',NULL,NULL,'菜单管理','ele-Menu',0,NULL,0,1,0,110,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300030201,1300300030101,3,NULL,NULL,NULL,NULL,'sysMenu:list','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300030301,1300300030101,3,NULL,NULL,NULL,NULL,'sysMenu:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300030401,1300300030101,3,NULL,NULL,NULL,NULL,'sysMenu:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300030501,1300300030101,3,NULL,NULL,NULL,NULL,'sysMenu:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300040101,1300300000101,2,'sysConfig','/platform/config','/system/config/index',NULL,NULL,'平台参数','ele-DocumentCopy',0,NULL,0,1,0,120,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300040201,1300300040101,3,NULL,NULL,NULL,NULL,'sysConfig:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300040301,1300300040101,3,NULL,NULL,NULL,NULL,'sysConfig:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300040401,1300300040101,3,NULL,NULL,NULL,NULL,'sysConfig:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300040501,1300300040101,3,NULL,NULL,NULL,NULL,'sysConfig:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300050101,1300300000101,2,'sysDict','/platform/dict','/system/dict/index',NULL,NULL,'字典管理','ele-Collection',0,NULL,0,1,0,130,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300050201,1300300050101,3,NULL,NULL,NULL,NULL,'sysDictType:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300050301,1300300050101,3,NULL,NULL,NULL,NULL,'sysDictType:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300050401,1300300050101,3,NULL,NULL,NULL,NULL,'sysDictType:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300050501,1300300050101,3,NULL,NULL,NULL,NULL,'sysDictType:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300050601,1300300050101,3,NULL,NULL,NULL,NULL,'sysDictData:add','增加字典值','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300050701,1300300050101,3,NULL,NULL,NULL,NULL,'sysDictData:delete','删除字典值','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300050801,1300300050101,3,NULL,NULL,NULL,NULL,'sysDictData:update','编辑字典值','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300050901,1300300050101,3,NULL,NULL,NULL,NULL,'sysDictType:move','字典迁移','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300051101,1300300000101,2,'sysTemplate','/platform/template','/system/template/index',NULL,NULL,'模板管理','ele-Document',0,NULL,1,1,0,135,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300051201,1300300051101,3,NULL,NULL,NULL,NULL,'sysTemplate:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300051301,1300300051101,3,NULL,NULL,NULL,NULL,'sysTemplate:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300051401,1300300051101,3,NULL,NULL,NULL,NULL,'sysTemplate:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300051501,1300300051101,3,NULL,NULL,NULL,NULL,'sysTemplate:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300051601,1300300051101,3,NULL,NULL,NULL,NULL,'sysTemplate:preview','预览','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300060101,1300300000101,2,'sysJob','/platform/job','/system/job/index',NULL,NULL,'任务调度','ele-AlarmClock',0,NULL,0,1,0,140,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300060201,1300300060101,3,NULL,NULL,NULL,NULL,'sysJob:pageJobDetail','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300060301,1300300060101,3,NULL,NULL,NULL,NULL,'sysJob:updateJobDetail','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300060401,1300300060101,3,NULL,NULL,NULL,NULL,'sysJob:addJobDetail','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300060501,1300300060101,3,NULL,NULL,NULL,NULL,'sysJob:deleteJobDetail','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300070101,1300300000101,2,'sysServer','/platform/server','/system/server/index',NULL,NULL,'系统监控','ele-Monitor',0,NULL,0,1,0,150,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300080101,1300300000101,2,'sysCache','/platform/cache','/system/cache/index',NULL,NULL,'缓存管理','ele-Loading',0,NULL,0,1,0,160,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300080201,1300300080101,3,NULL,NULL,NULL,NULL,'sysCache:keyList','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300080301,1300300080101,3,NULL,NULL,NULL,NULL,'sysCache:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300080401,1300300080101,3,NULL,NULL,NULL,NULL,'sysCache:clear','清空','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300090101,1300300000101,2,'sysRegion','/platform/region','/system/region/index',NULL,NULL,'行政区域','ele-LocationInformation',0,NULL,1,1,0,170,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300090201,1300300090101,3,NULL,NULL,NULL,NULL,'sysRegion:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300090301,1300300090101,3,NULL,NULL,NULL,NULL,'sysRegion:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300090401,1300300090101,3,NULL,NULL,NULL,NULL,'sysRegion:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300090501,1300300090101,3,NULL,NULL,NULL,NULL,'sysRegion:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300090601,1300300090101,3,NULL,NULL,NULL,NULL,'sysRegion:sync','同步','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300100101,1300300000101,2,'sysFile','/platform/file','/system/file/index',NULL,NULL,'文件管理','ele-Document',0,NULL,1,1,0,180,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300100201,1300300100101,3,NULL,NULL,NULL,NULL,'sysFile:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300100301,1300300100101,3,NULL,NULL,NULL,NULL,'sysFile:uploadFile','上传','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300100401,1300300100101,3,NULL,NULL,NULL,NULL,'sysFile:downloadFile','下载','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300100501,1300300100101,3,NULL,NULL,NULL,NULL,'sysFile:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300100601,1300300100101,3,NULL,NULL,NULL,NULL,'sysFile:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2023-10-27 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300110101,1300300000101,2,'sysPrint','/platform/print','/system/print/index',NULL,NULL,'打印模板','ele-Printer',0,NULL,1,1,0,190,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300110201,1300300110101,3,NULL,NULL,NULL,NULL,'sysPrint:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300110301,1300300110101,3,NULL,NULL,NULL,NULL,'sysPrint:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300110401,1300300110101,3,NULL,NULL,NULL,NULL,'sysPrint:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300110501,1300300110101,3,NULL,NULL,NULL,NULL,'sysPrint:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300120101,1300300000101,2,'sysPlugin','/platform/plugin','/system/plugin/index',NULL,NULL,'动态插件','ele-Connection',0,NULL,1,1,0,200,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300120201,1300300120101,3,NULL,NULL,NULL,NULL,'sysPlugin:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300120301,1300300120101,3,NULL,NULL,NULL,NULL,'sysPlugin:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300120401,1300300120101,3,NULL,NULL,NULL,NULL,'sysPlugin:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300120501,1300300120101,3,NULL,NULL,NULL,NULL,'sysPlugin:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300130101,1300300000101,2,'sysOpenAccess','/platform/openAccess','/system/openAccess/index',NULL,NULL,'开放接口','ele-Link',0,NULL,1,1,0,210,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300130201,1300300130101,3,NULL,NULL,NULL,NULL,'sysOpenAccess:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300130301,1300300130101,3,NULL,NULL,NULL,NULL,'sysOpenAccess:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300130401,1300300130101,3,NULL,NULL,NULL,NULL,'sysOpenAccess:add','增加','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300130501,1300300130101,3,NULL,NULL,NULL,NULL,'sysOpenAccess:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300140101,1300300000101,2,'sysInfoSetting','/platform/infoSetting','/system/infoSetting/index',NULL,NULL,'系统配置','ele-Setting',0,NULL,0,1,0,220,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300150101,1300300000101,2,'sysWechatPay','/platform/wechatpay','/system/weChatPay/index',NULL,NULL,'微信支付','ele-Coin',0,NULL,1,1,0,230,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300150201,1300300150101,3,NULL,NULL,NULL,NULL,'sysWechatPay:payTransactionNative','微信支付下单Native','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300150301,1300300150101,3,NULL,NULL,NULL,NULL,'sysWechatPay:listRefund','查询退款信息','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300150401,1300300150101,3,NULL,NULL,NULL,NULL,'sysWechatPay:payInfo','获取支付订单详情(本地库)','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300150501,1300300150101,3,NULL,NULL,NULL,NULL,'sysWechatPay:payInfoFromWechat','获取支付订单详情(微信接口)','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300150601,1300300150101,3,NULL,NULL,NULL,NULL,'sysWechatPay:refundDomestic','退款申请','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300160101,1300300000101,2,'sysUpdate','/platform/update','/system/update/index',NULL,NULL,'系统更新','ele-Upload',0,NULL,1,1,0,240,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300160201,1300300160101,3,NULL,NULL,NULL,NULL,'sysUpdate:update','更新','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300160301,1300300160101,3,NULL,NULL,NULL,NULL,'sysUpdate:restore','还原','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300160401,1300300160101,3,NULL,NULL,NULL,NULL,'sysUpdate:list','备份列表','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300160501,1300300160101,3,NULL,NULL,NULL,NULL,'sysUpdate:logs','日志列表','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300160601,1300300160101,3,NULL,NULL,NULL,NULL,'sysUpdate:clear','清除日志','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300300160701,1300300160101,3,NULL,NULL,NULL,NULL,'sysUpdate:webHookKey','获取密钥','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400000101,0,1,'log','/log','Layout',NULL,NULL,'日志管理','ele-DocumentCopy',0,NULL,0,1,0,12000,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400010101,1300400000101,2,'sysVisLog','/log/vislog','/system/log/vislog/index',NULL,NULL,'访问日志','ele-Document',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400010201,1300400010101,3,NULL,NULL,NULL,NULL,'sysVislog:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400010301,1300400010101,3,NULL,NULL,NULL,NULL,'sysVislog:clear','清空','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400020101,1300400000101,2,'sysOpLog','/log/oplog','/system/log/oplog/index',NULL,NULL,'操作日志','ele-Document',0,NULL,0,1,0,110,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400020201,1300400020101,3,NULL,NULL,NULL,NULL,'sysOplog:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400020301,1300400020101,3,NULL,NULL,NULL,NULL,'sysOplog:clear','清空','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400020401,1300400020101,3,NULL,NULL,NULL,NULL,'sysOplog:export','导出','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400030101,1300400000101,2,'sysExLog','/log/exlog','/system/log/exlog/index',NULL,NULL,'异常日志','ele-Document',0,NULL,0,1,0,120,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400030201,1300400030101,3,NULL,NULL,NULL,NULL,'sysExlog:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400030301,1300400030101,3,NULL,NULL,NULL,NULL,'sysExlog:clear','清空','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400030401,1300400030101,3,NULL,NULL,NULL,NULL,'sysExlog:export','导出','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400040101,1300400000101,2,'sysDiffLog','/log/difflog','/system/log/difflog/index',NULL,NULL,'差异日志','ele-Document',0,NULL,0,1,0,130,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400040201,1300400040101,3,NULL,NULL,NULL,NULL,'sysDifflog:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300400040301,1300400040101,3,NULL,NULL,NULL,NULL,'sysDifflog:clear','清空','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300500000101,0,1,'develop','/develop','Layout',NULL,NULL,'开发工具','ele-Cpu',0,NULL,1,1,0,13000,1,NULL,'2022-02-10 00:00:00','2026-10-29 13:53:08',NULL,NULL,1300000000101,'超级管理员'),(1300500010101,1300500000101,2,'sysDatabase','/develop/database','/system/database/index',NULL,NULL,'库表管理','ele-Coin',0,NULL,0,1,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300500020101,1300500000101,2,'sysCodeGen','/develop/codeGen','/system/codeGen/index',NULL,NULL,'代码生成','ele-Crop',0,NULL,0,1,0,110,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300500030101,1300500000101,2,'sysFormDes','/develop/formDes','/system/formDes/index',NULL,NULL,'表单设计','ele-Edit',0,NULL,0,1,0,120,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300500040101,1300500000101,2,'SysStressTest','/develop/stressTest','/system/stressTest/index',NULL,NULL,'接口压测','ele-DataLine',0,NULL,0,1,0,130,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300500050101,1300500000101,2,'sysApi','/develop/api','layout/routerView/iframe',NULL,NULL,'系统接口','ele-Help',1,'http://localhost:5005',0,1,0,140,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300600000101,0,1,'doc','/doc','Layout',NULL,NULL,'帮助文档','ele-Notebook',0,NULL,1,1,0,14000,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300600010101,1300600000101,2,'sysAdmin','/doc/admin','layout/routerView/link',NULL,NULL,'框架教程','ele-Sunny',0,'http://101.43.53.74:5050/',0,0,0,100,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300600020101,1300600000101,2,'sysFurion','/doc/furion','layout/routerView/link',NULL,NULL,'后台教程','ele-Promotion',0,'https://furion.baiqian.ltd/',0,0,0,110,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300600030101,1300600000101,2,'sysElement','/doc/element','layout/routerView/link',NULL,NULL,'前端教程','ele-Position',0,'https://element-plus.gitee.io/zh-CN/',0,0,0,120,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300600040101,1300600000101,2,'sysSqlSugar','/doc/SqlSugar','layout/routerView/link',NULL,NULL,'SqlSugar','ele-Coin',0,'https://www.donet5.com/Home/Doc',0,0,0,130,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300700000101,0,2,'about','/about','/about/index',NULL,NULL,'关于项目','ele-InfoFilled',0,NULL,1,1,0,15000,1,NULL,'2023-03-12 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000000000,0,1,'wms','/wms','Layout',NULL,NULL,'WMS工作台','ele-DataAnalysis',0,NULL,0,1,0,0,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001100,1310000000000,2,'wmsWorkbench','/wms/workbench','/wms/workbench/index',NULL,NULL,'工作台','ele-HomeFilled',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001101,1310000001100,3,NULL,NULL,NULL,NULL,'wmsWorkbench:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001102,1310000001100,3,NULL,NULL,NULL,NULL,'wmsWorkbench:recent','最近单据','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001200,1310000000000,2,'wmsTask','/wms/workbench/task','/wms/workbench/task/index',NULL,NULL,'设备任务','ele-Operation',0,NULL,0,1,0,110,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001201,1310000001200,3,NULL,NULL,NULL,NULL,'wmsTask:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001202,1310000001200,3,NULL,NULL,NULL,NULL,'wmsTask:start','下发','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001203,1310000001200,3,NULL,NULL,NULL,NULL,'wmsTask:finish','完成','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001204,1310000001200,3,NULL,NULL,NULL,NULL,'wmsTask:fail','标记失败','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001205,1310000001200,3,NULL,NULL,NULL,NULL,'wmsTask:retry','重新执行','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001206,1310000001200,3,NULL,NULL,NULL,NULL,'wmsTask:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001300,1310000000000,2,'wmsLocationBoard','/wms/workbench/locationBoard','/wms/workbench/locationBoard/index',NULL,NULL,'库位操作台','ele-Grid',0,NULL,0,1,0,120,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001301,1310000001300,3,NULL,NULL,NULL,NULL,'wmsLocationBoard:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001302,1310000001300,3,NULL,NULL,NULL,NULL,'wmsLocationBoard:startInOut','出入库发起','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001303,1310000001300,3,NULL,NULL,NULL,NULL,'wmsLocationBoard:confirmInOut','出入库确认','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001304,1310000001300,3,NULL,NULL,NULL,NULL,'wmsLocationBoard:move','移库','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001305,1310000001300,3,NULL,NULL,NULL,NULL,'wmsLocationBoard:check','盘点','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001306,1310000001300,3,NULL,NULL,NULL,NULL,'wmsLocationBoard:deviceInOut','设备出入库','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001400,1310000000000,2,'wmsRack3d','/wms/workbench/rack3d','/wms/workbench/rack3d/index',NULL,NULL,'立体库3D演示','ele-DataLine',0,NULL,0,1,0,130,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000001401,1310000001400,3,NULL,NULL,NULL,NULL,'wmsRack3d:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002000,0,1,'wmsInbound','/wms/inbound','Layout',NULL,NULL,'入库管理','ele-Download',0,NULL,0,1,0,200,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002100,1310000002000,2,'wmsInboundReserve','/wms/inbound/reserve','/wms/inbound/reserve/index',NULL,NULL,'入库预约','ele-Document',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002101,1310000002100,3,NULL,NULL,NULL,NULL,'wmsInboundReserve:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002102,1310000002100,3,NULL,NULL,NULL,NULL,'wmsInboundReserve:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002103,1310000002100,3,NULL,NULL,NULL,NULL,'wmsInboundReserve:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002104,1310000002100,3,NULL,NULL,NULL,NULL,'wmsInboundReserve:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002105,1310000002100,3,NULL,NULL,NULL,NULL,'wmsInboundReserve:approve','审核','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002106,1310000002100,3,NULL,NULL,NULL,NULL,'wmsInboundReserve:reject','驳回','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002107,1310000002100,3,NULL,NULL,NULL,NULL,'wmsInboundReserve:cancel','取消','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002108,1310000002100,3,NULL,NULL,NULL,NULL,'wmsInboundReserve:startInbound','开始入库','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002200,1310000002000,2,'wmsInboundOrder','/wms/inbound/order','/wms/inbound/order/index',NULL,NULL,'入库单','ele-Tickets',0,NULL,0,1,0,110,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002201,1310000002200,3,NULL,NULL,NULL,NULL,'wmsInboundOrder:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002202,1310000002200,3,NULL,NULL,NULL,NULL,'wmsInboundOrder:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002203,1310000002200,3,NULL,NULL,NULL,NULL,'wmsInboundOrder:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002204,1310000002200,3,NULL,NULL,NULL,NULL,'wmsInboundOrder:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002205,1310000002200,3,NULL,NULL,NULL,NULL,'wmsInboundOrder:assign','分配收货员','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002206,1310000002200,3,NULL,NULL,NULL,NULL,'wmsInboundOrder:receive','提交收货','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002207,1310000002200,3,NULL,NULL,NULL,NULL,'wmsInboundOrder:cancel','取消','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002300,1310000002000,2,'wmsQcOrder','/wms/inbound/qc','/wms/inbound/qc/index',NULL,NULL,'质检管理','ele-View',0,NULL,0,1,0,120,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002301,1310000002300,3,NULL,NULL,NULL,NULL,'wmsQcOrder:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002302,1310000002300,3,NULL,NULL,NULL,NULL,'wmsQcOrder:assign','分配质检员','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002303,1310000002300,3,NULL,NULL,NULL,NULL,'wmsQcOrder:start','开始质检','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002304,1310000002300,3,NULL,NULL,NULL,NULL,'wmsQcOrder:submit','提交质检','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002305,1310000002300,3,NULL,NULL,NULL,NULL,'wmsQcOrder:cancel','取消','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002400,1310000002000,2,'wmsPutawayTask','/wms/inbound/putaway','/wms/inbound/putaway/index',NULL,NULL,'上架任务','ele-Upload',0,NULL,0,1,0,130,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002401,1310000002400,3,NULL,NULL,NULL,NULL,'wmsPutawayTask:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002402,1310000002400,3,NULL,NULL,NULL,NULL,'wmsPutawayTask:issue','下发任务','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002403,1310000002400,3,NULL,NULL,NULL,NULL,'wmsPutawayTask:cancel','撤销任务','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000002404,1310000002400,3,NULL,NULL,NULL,NULL,'wmsPutawayTask:complete','确认上架','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003000,0,1,'wmsOutbound','/wms/outbound','Layout',NULL,NULL,'出库管理','ele-Upload',0,NULL,0,1,0,300,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003100,1310000003000,2,'wmsOutboundReserve','/wms/outbound/reserve','/wms/outbound/reserve/index',NULL,NULL,'出库预约','ele-Document',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003101,1310000003100,3,NULL,NULL,NULL,NULL,'wmsOutboundReserve:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003102,1310000003100,3,NULL,NULL,NULL,NULL,'wmsOutboundReserve:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003103,1310000003100,3,NULL,NULL,NULL,NULL,'wmsOutboundReserve:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003104,1310000003100,3,NULL,NULL,NULL,NULL,'wmsOutboundReserve:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003105,1310000003100,3,NULL,NULL,NULL,NULL,'wmsOutboundReserve:approve','审核','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003106,1310000003100,3,NULL,NULL,NULL,NULL,'wmsOutboundReserve:reject','驳回','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003107,1310000003100,3,NULL,NULL,NULL,NULL,'wmsOutboundReserve:cancel','取消','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003108,1310000003100,3,NULL,NULL,NULL,NULL,'wmsOutboundReserve:startOutbound','开始出库','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003200,1310000003000,2,'wmsOutboundOrder','/wms/outbound/order','/wms/outbound/order/index',NULL,NULL,'出库订单','ele-Tickets',0,NULL,0,1,0,110,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003201,1310000003200,3,NULL,NULL,NULL,NULL,'wmsOutboundOrder:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003202,1310000003200,3,NULL,NULL,NULL,NULL,'wmsOutboundOrder:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003203,1310000003200,3,NULL,NULL,NULL,NULL,'wmsOutboundOrder:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003204,1310000003200,3,NULL,NULL,NULL,NULL,'wmsOutboundOrder:approve','审核','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003205,1310000003200,3,NULL,NULL,NULL,NULL,'wmsOutboundOrder:void','作废','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003300,1310000003000,2,'wmsWave','/wms/outbound/wave','/wms/outbound/wave/index',NULL,NULL,'波次管理','ele-Files',0,NULL,0,1,0,120,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003301,1310000003300,3,NULL,NULL,NULL,NULL,'wmsWave:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003302,1310000003300,3,NULL,NULL,NULL,NULL,'wmsWave:add','加入波次','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003303,1310000003300,3,NULL,NULL,NULL,NULL,'wmsWave:issue','下发拣货','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003304,1310000003300,3,NULL,NULL,NULL,NULL,'wmsWave:void','作废','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003305,1310000003300,3,NULL,NULL,NULL,NULL,'wmsWave:void','作废','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003400,1310000003000,2,'wmsPickTask','/wms/outbound/pick','/wms/outbound/pick/index',NULL,NULL,'拣货任务','ele-Guide',0,NULL,0,1,0,130,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003401,1310000003400,3,NULL,NULL,NULL,NULL,'wmsPickTask:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003402,1310000003400,3,NULL,NULL,NULL,NULL,'wmsPickTask:submitPick','提交拣货','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003500,1310000003000,2,'wmsRecheckOrder','/wms/outbound/recheck','/wms/outbound/recheck/index',NULL,NULL,'复核包装','ele-SoldOut',0,NULL,0,1,0,140,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003501,1310000003500,3,NULL,NULL,NULL,NULL,'wmsRecheckOrder:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003502,1310000003500,3,NULL,NULL,NULL,NULL,'wmsRecheckOrder:assign','分配复核员','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003503,1310000003500,3,NULL,NULL,NULL,NULL,'wmsRecheckOrder:start','开始复核','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003504,1310000003500,3,NULL,NULL,NULL,NULL,'wmsRecheckOrder:savePackage','录入打包','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003505,1310000003500,3,NULL,NULL,NULL,NULL,'wmsRecheckOrder:ship','确认出库','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003506,1310000003500,3,NULL,NULL,NULL,NULL,'wmsRecheckOrder:cancel','取消复核','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003600,1310000004000,2,'wmsMoveOrder','/wms/outbound/movement','/wms/outbound/movement/index',NULL,NULL,'移库订单','ele-Sort',0,NULL,0,1,0,150,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003601,1310000003600,3,NULL,NULL,NULL,NULL,'wmsMoveOrder:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003602,1310000003600,3,NULL,NULL,NULL,NULL,'wmsMoveOrder:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003603,1310000003600,3,NULL,NULL,NULL,NULL,'wmsMoveOrder:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003604,1310000003600,3,NULL,NULL,NULL,NULL,'wmsMoveOrder:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000003605,1310000003600,3,NULL,NULL,NULL,NULL,'wmsMoveOrder:audit','审核','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004000,0,1,'wmsStock','/wms/stock','Layout',NULL,NULL,'库存管理','ele-Coin',0,NULL,0,1,0,400,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004100,1310000004000,2,'wmsInventory','/wms/stock/inventory','/wms/stock/inventory/index',NULL,NULL,'库存台账','ele-Notebook',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004101,1310000004100,3,NULL,NULL,NULL,NULL,'wmsInventory:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004102,1310000004100,3,NULL,NULL,NULL,NULL,'wmsInventory:history','出入库记录','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004103,1310000004100,3,NULL,NULL,NULL,NULL,'wmsInventory:summary','库存汇总','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004104,1310000004100,3,NULL,NULL,NULL,NULL,'wmsInventory:quickAction','冻结/移库','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004300,1310000004000,2,'wmsCheckOrder','/wms/stock/check','/wms/stock/check/index',NULL,NULL,'盘点管理','ele-DataLine',0,NULL,0,1,0,120,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004301,1310000004300,3,NULL,NULL,NULL,NULL,'wmsCheckOrder:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004302,1310000004300,3,NULL,NULL,NULL,NULL,'wmsCheckOrder:add','新增盘点','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004303,1310000004300,3,NULL,NULL,NULL,NULL,'wmsCheckOrder:start','开始盘点','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004304,1310000004300,3,NULL,NULL,NULL,NULL,'wmsCheckOrder:inputRealQty','录入实盘','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004305,1310000004300,3,NULL,NULL,NULL,NULL,'wmsCheckOrder:finish','差异入账','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004306,1310000004300,3,NULL,NULL,NULL,NULL,'wmsCheckOrder:cancel','取消','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004307,1310000004300,3,NULL,NULL,NULL,NULL,'wmsCheckOrder:delete','删除盘点','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004308,1310000004300,3,NULL,NULL,NULL,NULL,'wmsCheckOrder:complete','完成盘点','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004400,1310000004000,2,'wmsInventoryHistory','/wms/stock/history','/wms/stock/history/index',NULL,NULL,'库存流水','ele-Clock',0,NULL,0,1,0,130,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004401,1310000004400,3,NULL,NULL,NULL,NULL,'wmsInventoryHistory:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004500,1310000004000,2,'wmsInventorySn','/wms/stock/sn','/wms/stock/sn/index',NULL,NULL,'序列号管理','ele-Postcard',0,NULL,0,1,0,140,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004501,1310000004500,3,NULL,NULL,NULL,NULL,'wmsInventorySn:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004502,1310000004500,3,NULL,NULL,NULL,NULL,'wmsInventorySn:writeOff','出库核销','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004503,1310000004500,3,NULL,NULL,NULL,NULL,'wmsLocationOccupation:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000004504,1310000004500,3,NULL,NULL,NULL,NULL,'wmsLocationOccupation:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005010,0,1,'wmsBasicStorage','/wms/basic/storage','Layout',NULL,NULL,'仓储管理','ele-OfficeBuilding',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005020,0,1,'wmsBasicGoods','/wms/basic/goods','Layout',NULL,NULL,'物料资料','ele-Goods',0,NULL,0,1,0,110,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005030,0,1,'wmsBasicEquipment','/wms/basic/equipment','Layout',NULL,NULL,'设备与配置','ele-Monitor',0,NULL,0,1,0,120,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005100,1310000005010,2,'wmsWarehouse','/wms/basic/warehouse','/wms/basic/warehouse/index',NULL,NULL,'仓库管理','仓储信息',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005101,1310000005100,3,NULL,NULL,NULL,NULL,'wmsWarehouse:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005102,1310000005100,3,NULL,NULL,NULL,NULL,'wmsWarehouse:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005103,1310000005100,3,NULL,NULL,NULL,NULL,'wmsWarehouse:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005104,1310000005100,3,NULL,NULL,NULL,NULL,'wmsWarehouse:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005200,1310000005010,2,'wmsZone','/wms/basic/zone','/wms/basic/zone/index',NULL,NULL,'库区管理','仓储信息',0,NULL,0,1,0,110,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005201,1310000005200,3,NULL,NULL,NULL,NULL,'wmsZone:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005202,1310000005200,3,NULL,NULL,NULL,NULL,'wmsZone:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005203,1310000005200,3,NULL,NULL,NULL,NULL,'wmsZone:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005204,1310000005200,3,NULL,NULL,NULL,NULL,'wmsZone:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005250,1310000005010,2,'wmsAisle','/wms/basic/aisle','/wms/basic/aisle/index',NULL,NULL,'巷道管理','仓储信息',0,NULL,0,1,0,115,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005251,1310000005250,3,NULL,NULL,NULL,NULL,'wmsAisle:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005252,1310000005250,3,NULL,NULL,NULL,NULL,'wmsAisle:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005253,1310000005250,3,NULL,NULL,NULL,NULL,'wmsAisle:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005254,1310000005250,3,NULL,NULL,NULL,NULL,'wmsAisle:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005300,1310000005010,2,'wmsLocation','/wms/basic/location','/wms/basic/location/index',NULL,NULL,'库位管理','仓储信息',0,NULL,0,1,0,120,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005301,1310000005300,3,NULL,NULL,NULL,NULL,'wmsLocation:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005302,1310000005300,3,NULL,NULL,NULL,NULL,'wmsLocation:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005303,1310000005300,3,NULL,NULL,NULL,NULL,'wmsLocation:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005304,1310000005300,3,NULL,NULL,NULL,NULL,'wmsLocation:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005305,1310000005300,3,NULL,NULL,NULL,NULL,'wmsLocation:batchAdd','批量配置','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005400,1310000005020,2,'wmsItemCategory','/wms/basic/category','/wms/basic/category/index',NULL,NULL,'物料档案','CollectionTag',0,NULL,0,1,0,130,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005401,1310000005400,3,NULL,NULL,NULL,NULL,'wmsItemCategory:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005402,1310000005400,3,NULL,NULL,NULL,NULL,'wmsItemCategory:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005403,1310000005400,3,NULL,NULL,NULL,NULL,'wmsItemCategory:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005404,1310000005400,3,NULL,NULL,NULL,NULL,'wmsItemCategory:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005500,1310000005020,2,'wmsItemSku','/wms/basic/sku','/wms/basic/sku/index',NULL,NULL,'物料管理','Goods',0,NULL,1,1,0,140,1,NULL,'2026-10-20 00:00:00','2026-11-18 14:06:03',NULL,NULL,1300000000101,'超级管理员'),(1310000005501,1310000005500,3,NULL,NULL,NULL,NULL,'wmsItemSku:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005502,1310000005500,3,NULL,NULL,NULL,NULL,'wmsItemSku:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005503,1310000005500,3,NULL,NULL,NULL,NULL,'wmsItemSku:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005504,1310000005500,3,NULL,NULL,NULL,NULL,'wmsItemSku:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005600,1310000005020,2,'wmsBrand','/wms/basic/brand','/wms/basic/brand/index',NULL,NULL,'品牌管理','Medal',0,NULL,0,1,0,150,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005601,1310000005600,3,NULL,NULL,NULL,NULL,'wmsBrand:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005602,1310000005600,3,NULL,NULL,NULL,NULL,'wmsBrand:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005603,1310000005600,3,NULL,NULL,NULL,NULL,'wmsBrand:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005604,1310000005600,3,NULL,NULL,NULL,NULL,'wmsBrand:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005700,1310000005020,2,'wmsMerchant','/wms/basic/merchant','/wms/basic/merchant/index',NULL,NULL,'往来单位','ele-Connection',0,NULL,0,1,0,160,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005701,1310000005700,3,NULL,NULL,NULL,NULL,'wmsMerchant:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005702,1310000005700,3,NULL,NULL,NULL,NULL,'wmsMerchant:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005703,1310000005700,3,NULL,NULL,NULL,NULL,'wmsMerchant:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005704,1310000005700,3,NULL,NULL,NULL,NULL,'wmsMerchant:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005800,1310000005010,2,'wmsContainer','/wms/basic/container','/wms/basic/container/index',NULL,NULL,'容器管理','Box',0,NULL,0,1,0,170,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005801,1310000005800,3,NULL,NULL,NULL,NULL,'wmsContainer:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005802,1310000005800,3,NULL,NULL,NULL,NULL,'wmsContainer:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005803,1310000005800,3,NULL,NULL,NULL,NULL,'wmsContainer:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005804,1310000005800,3,NULL,NULL,NULL,NULL,'wmsContainer:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005805,1310000005800,3,NULL,NULL,NULL,NULL,'wmsContainer:batchAdd','批量生成','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005900,1310000005010,2,'wmsContainerContent','/wms/basic/content','/wms/basic/content/index',NULL,NULL,'容器装载','ele-Box',0,NULL,0,1,0,175,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005901,1310000005900,3,NULL,NULL,NULL,NULL,'wmsContainerContent:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005902,1310000005900,3,NULL,NULL,NULL,NULL,'wmsContainerContent:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005903,1310000005900,3,NULL,NULL,NULL,NULL,'wmsContainerContent:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005904,1310000005900,3,NULL,NULL,NULL,NULL,'wmsContainerContent:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005910,1310000005020,2,'wmsBatch','/wms/basic/batch','/wms/basic/batch/index',NULL,NULL,'批次管理','ele-Calendar',0,NULL,0,1,0,180,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005911,1310000005910,3,NULL,NULL,NULL,NULL,'wmsBatch:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005912,1310000005910,3,NULL,NULL,NULL,NULL,'wmsBatch:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005913,1310000005910,3,NULL,NULL,NULL,NULL,'wmsBatch:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005914,1310000005910,3,NULL,NULL,NULL,NULL,'wmsBatch:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005920,1310000005030,2,'wmsDevice','/wms/basic/device','/wms/basic/device/index',NULL,NULL,'设备管理','ele-Monitor',0,NULL,0,1,0,185,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005921,1310000005920,3,NULL,NULL,NULL,NULL,'wmsDevice:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005922,1310000005920,3,NULL,NULL,NULL,NULL,'wmsDevice:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005923,1310000005920,3,NULL,NULL,NULL,NULL,'wmsDevice:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005924,1310000005920,3,NULL,NULL,NULL,NULL,'wmsDevice:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005930,1310000005030,2,'wmsStrategy','/wms/basic/strategy','/wms/basic/strategy/index',NULL,NULL,'策略管理','ele-SetUp',0,NULL,0,1,0,190,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005931,1310000005930,3,NULL,NULL,NULL,NULL,'wmsStrategy:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005932,1310000005930,3,NULL,NULL,NULL,NULL,'wmsStrategy:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005933,1310000005930,3,NULL,NULL,NULL,NULL,'wmsStrategy:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005934,1310000005930,3,NULL,NULL,NULL,NULL,'wmsStrategy:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005940,1310000005030,2,'wmsEncodingRule','/wms/basic/encodingRule','/wms/basic/encodingRule/index',NULL,NULL,'编码规则','ele-Postcard',0,NULL,0,1,0,195,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005941,1310000005940,3,NULL,NULL,NULL,NULL,'wmsEncodingRule:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005942,1310000005940,3,NULL,NULL,NULL,NULL,'wmsEncodingRule:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005943,1310000005940,3,NULL,NULL,NULL,NULL,'wmsEncodingRule:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005944,1310000005940,3,NULL,NULL,NULL,NULL,'wmsEncodingRule:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005945,1310000005940,3,NULL,NULL,NULL,NULL,'wmsEncodingRule:generate','生成测试','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005950,1300500000101,2,'wmsCodeGen','/develop/wmsCodeGen','/system/codeGen/wms/index',NULL,NULL,'WMS代码生成','ele-MagicStick',0,NULL,0,1,0,115,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005960,1310000005030,2,'wmsDeviceMaintenance','/wms/basic/maintenance','/wms/basic/maintenance/index',NULL,NULL,'设备维护','ele-Tools',0,NULL,0,1,0,205,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005961,1310000005960,3,NULL,NULL,NULL,NULL,'wmsDeviceMaintenance:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005962,1310000005960,3,NULL,NULL,NULL,NULL,'wmsDeviceMaintenance:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005963,1310000005960,3,NULL,NULL,NULL,NULL,'wmsDeviceMaintenance:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005964,1310000005960,3,NULL,NULL,NULL,NULL,'wmsDeviceMaintenance:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005965,1310000005960,3,NULL,NULL,NULL,NULL,'wmsDeviceMaintenance:start','开始处理','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005966,1310000005960,3,NULL,NULL,NULL,NULL,'wmsDeviceMaintenance:finish','完成','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005967,1310000005960,3,NULL,NULL,NULL,NULL,'wmsDeviceMaintenance:cancel','取消','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005970,1310000005030,2,'wmsItemStockWarning','/wms/basic/stockWarning','/wms/basic/stockWarning/index',NULL,NULL,'库存预警','ele-Bell',0,NULL,0,1,0,200,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005971,1310000005970,3,NULL,NULL,NULL,NULL,'wmsItemStockWarning:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005972,1310000005970,3,NULL,NULL,NULL,NULL,'wmsItemStockWarning:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005973,1310000005970,3,NULL,NULL,NULL,NULL,'wmsItemStockWarning:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005974,1310000005970,3,NULL,NULL,NULL,NULL,'wmsItemStockWarning:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005980,1310000005030,2,'wmsWaveStrategyConfig','/wms/basic/waveStrategy','/wms/basic/waveStrategy/index',NULL,NULL,'波次配置','ele-SetUp',0,NULL,0,1,0,210,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005981,1310000005980,3,NULL,NULL,NULL,NULL,'wmsWaveStrategyConfig:page','查询','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005982,1310000005980,3,NULL,NULL,NULL,NULL,'wmsWaveStrategyConfig:add','新增','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005983,1310000005980,3,NULL,NULL,NULL,NULL,'wmsWaveStrategyConfig:update','编辑','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310000005984,1310000005980,3,NULL,NULL,NULL,NULL,'wmsWaveStrategyConfig:delete','删除','ele-Menu',0,NULL,0,1,0,100,1,NULL,'2026-10-20 00:00:00',NULL,NULL,NULL,NULL,NULL),(1310300010101,1300300000101,2,'approvalFlow','/platform/approvalFlow','/approvalFlow/index',NULL,NULL,'审批流程','ele-Help',0,NULL,1,1,0,2000,1,NULL,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_menu` ENABLE KEYS */;

--
-- Table structure for table `sys_notice`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_notice` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `title` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '标题',
  `content` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '内容',
  `type` int NOT NULL COMMENT '类型（1通知 2公告）',
  `public_user_id` bigint NOT NULL COMMENT '发布人Id',
  `public_user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '发布人姓名',
  `public_org_id` bigint NOT NULL COMMENT '发布机构Id',
  `public_org_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '发布机构名称',
  `public_time` datetime DEFAULT NULL COMMENT '发布时间',
  `cancel_time` datetime DEFAULT NULL COMMENT '撤回时间',
  `status` int NOT NULL COMMENT '状态（0草稿 1发布 2撤回 3删除）',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_notice_T` (`type`) USING BTREE,
  KEY `index_sys_notice_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统通知公告表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_notice`
--

/*!40000 ALTER TABLE `sys_notice` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_notice` ENABLE KEYS */;

--
-- Table structure for table `sys_notice_user`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_notice_user` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `notice_id` bigint NOT NULL COMMENT '通知公告Id',
  `user_id` bigint NOT NULL COMMENT '用户Id',
  `read_time` datetime DEFAULT NULL COMMENT '阅读时间',
  `read_status` int NOT NULL COMMENT '状态（0未读 1已读）',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统通知公告用户表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_notice_user`
--

/*!40000 ALTER TABLE `sys_notice_user` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_notice_user` ENABLE KEYS */;

--
-- Table structure for table `sys_online_user`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_online_user` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `connection_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '连接Id',
  `user_id` bigint NOT NULL COMMENT '用户Id',
  `user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '账号',
  `real_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '真实姓名',
  `time` datetime DEFAULT NULL COMMENT '连接时间',
  `ip` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '连接IP',
  `browser` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '浏览器',
  `os` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '操作系统',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统在线用户表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_online_user`
--

/*!40000 ALTER TABLE `sys_online_user` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_online_user` ENABLE KEYS */;

--
-- Table structure for table `sys_open_access`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_open_access` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `access_key` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '身份标识',
  `access_secret` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '密钥',
  `bind_tenant_id` bigint NOT NULL COMMENT '绑定租户Id',
  `bind_user_id` bigint NOT NULL COMMENT '绑定用户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_open_access_A` (`access_key`) USING BTREE,
  KEY `index_sys_open_access_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='开放接口身份表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_open_access`
--

/*!40000 ALTER TABLE `sys_open_access` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_open_access` ENABLE KEYS */;

--
-- Table structure for table `sys_org`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_org` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `pid` bigint NOT NULL COMMENT '父Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编码',
  `level` int DEFAULT NULL COMMENT '级别',
  `type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '机构类型',
  `director_id` bigint DEFAULT NULL COMMENT '负责人Id',
  `order_no` int NOT NULL COMMENT '排序',
  `status` int NOT NULL COMMENT '状态',
  `remark` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_org_N` (`name`) USING BTREE,
  KEY `index_sys_org_C` (`code`) USING BTREE,
  KEY `index_sys_org_T` (`type`) USING BTREE,
  KEY `index_sys_org_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统机构表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_org`
--

/*!40000 ALTER TABLE `sys_org` DISABLE KEYS */;
INSERT IGNORE INTO `sys_org` VALUES (1300000000001,0,'系统默认','1001',1,'101',NULL,100,1,'系统默认',1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000002,1300000000001,'市场部','100101',2,NULL,NULL,100,1,'市场部',1300000000001,'2022-02-10 00:00:00',NULL,1300000000111,NULL,NULL,NULL),(1300000000003,1300000000001,'开发部','100102',2,NULL,NULL,100,1,'开发部',1300000000001,'2022-02-10 00:00:00',NULL,1300000000111,NULL,NULL,NULL),(1300000000004,1300000000001,'售后部','100103',2,NULL,NULL,100,1,'售后部',1300000000001,'2022-02-10 00:00:00',NULL,1300000000111,NULL,NULL,NULL),(1300000000005,1300000000001,'其他','10010301',3,NULL,NULL,100,1,'其他',1300000000001,'2022-02-10 00:00:00',NULL,1300000000111,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_org` ENABLE KEYS */;

--
-- Table structure for table `sys_plugin`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_plugin` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `csharp_code` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT 'C#代码',
  `assembly_name` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '程序集名称',
  `order_no` int NOT NULL COMMENT '排序',
  `status` int NOT NULL COMMENT '状态',
  `remark` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_plugin_N` (`name`) USING BTREE,
  KEY `index_sys_plugin_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统动态插件表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_plugin`
--

/*!40000 ALTER TABLE `sys_plugin` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_plugin` ENABLE KEYS */;

--
-- Table structure for table `sys_pos`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_pos` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编码',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_pos_N` (`name`) USING BTREE,
  KEY `index_sys_pos_C` (`code`) USING BTREE,
  KEY `index_sys_pos_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统职位表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_pos`
--

/*!40000 ALTER TABLE `sys_pos` DISABLE KEYS */;
INSERT IGNORE INTO `sys_pos` VALUES (1300000000101,'党委书记','dwsj',100,'党委书记',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000102,'董事长','dsz',100,'董事长',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000103,'副董事长','fdsz',100,'副董事长',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000104,'总经理','zjl',100,'总经理',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000105,'副总经理','fzjl',100,'副总经理',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000106,'部门经理','bmjl',100,'部门经理',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000107,'部门副经理','bmfjl',100,'部门副经理',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000108,'主任','zr',100,'主任',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000109,'副主任','fzr',100,'副主任',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000110,'局长','jz',100,'局长',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000111,'副局长','fjz',100,'副局长',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000112,'科长','kz',100,'科长',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000113,'副科长','fkz',100,'副科长',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000114,'财务','cw',100,'财务',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000115,'职员','zy',100,'职员',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000116,'其他','qt',100,'其他',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_pos` ENABLE KEYS */;

--
-- Table structure for table `sys_print`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_print` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `template` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '打印模板',
  `print_type` int DEFAULT NULL COMMENT '打印类型',
  `client_service_address` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '客户端服务地址',
  `print_param` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '打印参数',
  `order_no` int NOT NULL COMMENT '排序',
  `status` int NOT NULL COMMENT '状态',
  `remark` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `print_data_demo` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '打印预览测试数据',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_print_N` (`name`) USING BTREE,
  KEY `index_sys_print_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统打印模板表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_print`
--

/*!40000 ALTER TABLE `sys_print` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_print` ENABLE KEYS */;

--
-- Table structure for table `sys_region`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_region` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `pid` bigint NOT NULL COMMENT '父Id',
  `name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `short_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '简称',
  `merger_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '组合名',
  `code` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '行政代码',
  `zip_code` varchar(6) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '邮政编码',
  `city_code` varchar(6) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '区号',
  `level` int NOT NULL COMMENT '层级',
  `pin_yin` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '拼音',
  `lng` float NOT NULL COMMENT '经度',
  `lat` float NOT NULL COMMENT '维度',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_region_N` (`name`) USING BTREE,
  KEY `index_sys_region_C` (`code`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统行政地区表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_region`
--

/*!40000 ALTER TABLE `sys_region` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_region` ENABLE KEYS */;

--
-- Table structure for table `sys_role`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_role` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编码',
  `order_no` int NOT NULL COMMENT '排序',
  `data_scope` int NOT NULL COMMENT '数据范围',
  `remark` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_role_N` (`name`) USING BTREE,
  KEY `index_sys_role_C` (`code`) USING BTREE,
  KEY `index_sys_role_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统角色表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_role`
--

/*!40000 ALTER TABLE `sys_role` DISABLE KEYS */;
INSERT IGNORE INTO `sys_role` VALUES (1300000000101,'系统管理员','sys_admin',100,1,'系统管理员',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000102,'本部门及以下数据','sys_deptChild',100,2,'本部门及以下数据',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000103,'本部门数据','sys_dept',100,3,'本部门数据',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000104,'仅本人数据','sys_self',100,4,'仅本人数据',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000105,'自定义数据','sys_define',100,5,'自定义数据',1,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_role` ENABLE KEYS */;

--
-- Table structure for table `sys_role_menu`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_role_menu` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `role_id` bigint NOT NULL COMMENT '角色Id',
  `menu_id` bigint NOT NULL COMMENT '菜单Id',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统角色菜单表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_role_menu`
--

/*!40000 ALTER TABLE `sys_role_menu` DISABLE KEYS */;
INSERT IGNORE INTO `sys_role_menu` VALUES (1300005359321,1300000000103,1300200050501),(1300005459526,1300000000101,1300300130201),(1300005460549,1300000000101,1300300030201),(1300009974355,1300000000101,1300200080201),(1300013776895,1300000000101,1300200011001),(1300016587409,1300000000101,1300500000101),(1300021175622,1300000000105,1300100010101),(1300025100958,1300000000102,1300100000101),(1300026437495,1300000000101,1300300110301),(1300026438518,1300000000101,1300300010301),(1300034047142,1300000000101,1310000004504),(1300034047173,1300000000101,1310000005504),(1300034047239,1300000000101,1310000003504),(1300035824822,1300000000101,1300400000101),(1300046175185,1300000000101,1300300040301),(1300054250149,1300000000101,1310000005203),(1300054250154,1300000000101,1310000005253),(1300054250184,1300000000101,1310000002203),(1300054250215,1300000000101,1310000003203),(1300054250281,1300000000101,1310000001203),(1300056026294,1300000000101,1300500050101),(1300065412598,1300000000101,1300200040301),(1300066709275,1300000000101,1310000000000),(1300066709310,1300000000101,1310000003000),(1300066709341,1300000000101,1310000002000),(1300066709375,1300000000101,1310000005010),(1300066709377,1300000000101,1310000005030),(1300066709378,1300000000101,1310000005020),(1300066709407,1300000000101,1310000004000),(1300075749903,1300000000101,1300200040201),(1300086390567,1300000000101,1300200060201),(1300086912220,1300000000101,1310000001303),(1300086912286,1300000000101,1310000003303),(1300086912317,1300000000101,1310000002303),(1300086912352,1300000000101,1310000005303),(1300086912383,1300000000101,1310000004303),(1300111950733,1300000000101,1300300080301),(1300131188146,1300000000101,1300200080301),(1300135701952,1300000000101,1300300030301),(1300135702975,1300000000101,1300300130301),(1300136425214,1300000000104,1300200050101),(1300145899788,1300000000104,1300200050301),(1300146622027,1300000000101,1300300130501),(1300146623050,1300000000101,1300300030501),(1300148363606,1300000000101,1300200070401),(1300151136856,1300000000101,1300200080101),(1300167599996,1300000000101,1300300110201),(1300167600988,1300000000101,1300300011201),(1300167601019,1300000000101,1300300010201),(1300170374269,1300000000101,1300300080101),(1300175917334,1300000000101,1300200030401),(1300206575099,1300000000101,1300200040401),(1300207871745,1300000000101,1310000001102),(1300207871811,1300000000101,1310000003102),(1300207871842,1300000000101,1310000002102),(1300207871877,1300000000101,1310000005102),(1300207871908,1300000000101,1310000004102),(1300208315655,1300000000101,1300300060301),(1300208316678,1300000000101,1300300160301),(1300209038917,1300000000104,1300200000101),(1300216912404,1300000000101,1300200040101),(1300217061645,1300000000105,1300600030101),(1300227553068,1300000000101,1300200060301),(1300236148794,1300000000101,1300300140101),(1300236149817,1300000000101,1300300040101),(1300241371275,1300000000101,1310000005980),(1300241371278,1300000000101,1310000005950),(1300241371279,1300000000101,1310000005940),(1300241371280,1300000000101,1310000005970),(1300241371281,1300000000101,1310000005960),(1300241371282,1300000000101,1310000005910),(1300241371283,1300000000101,1310000005900),(1300241371284,1300000000101,1310000005930),(1300241371285,1300000000101,1310000005920),(1300248277829,1300000000101,1310000005704),(1300267478149,1300000000101,1300400020401),(1300268548138,1300000000101,1300200010601),(1300276965681,1300000000103,1300200050301),(1300287784528,1300000000101,1300300130401),(1300287785551,1300000000101,1300300030401),(1300288562048,1300000000101,1300600040101),(1300296101866,1300000000101,1300200010201),(1300308762497,1300000000101,1300300110101),(1300308763489,1300000000101,1300300011101),(1300308763520,1300000000101,1300300010101),(1300328500187,1300000000101,1300300040501),(1300347737600,1300000000101,1300200040501),(1300349034246,1300000000101,1310000001200),(1300349034312,1300000000101,1310000003200),(1300349034343,1300000000101,1310000002200),(1300349034373,1300000000101,1310000005250),(1300349034378,1300000000101,1310000005200),(1300357741236,1300000000104,1300600030101),(1300361175751,1300000000101,1300600010101),(1300365763964,1300000000105,1300200000101),(1300402311881,1300000000105,1300100010201),(1300402804093,1300000000101,1300200010901),(1300408640650,1300000000101,1300400020301),(1300418026954,1300000000101,1300300030101),(1300418027977,1300000000101,1300300130101),(1300428224790,1300000000104,1300200050501),(1300433461858,1300000000101,1300200080701),(1300438228426,1300000000101,1300600020101),(1300438377667,1300000000105,1300200050101),(1300449925990,1300000000101,1300300011001),(1300458242336,1300000000101,1300200030201),(1300468592699,1300000000101,1300100010201),(1300490196747,1300000000101,1310000001306),(1300490196910,1300000000101,1310000004306),(1300490640657,1300000000101,1300300060101),(1300490641680,1300000000101,1300300160101),(1300503493309,1300000000101,1310000005803),(1300509728829,1300000000105,1300600010101),(1300509878070,1300000000101,1300200060101),(1300510399789,1300000000101,1310000003603),(1300510399855,1300000000101,1310000005603),(1300511237058,1300000000101,1310000005701),(1300518143606,1300000000101,1310000005965),(1300518143608,1300000000101,1310000005945),(1300530853861,1300000000101,1300200200401),(1300530857062,1300000000101,1300200100401),(1300531440034,1300000000101,1310000005402),(1300531440069,1300000000101,1310000002402),(1300531440100,1300000000101,1310000003402),(1300549701923,1300000000103,1300100000101),(1300549803151,1300000000101,1300400020201),(1300550873140,1300000000101,1300200010401),(1300551643045,1300000000101,1310000002107),(1300551643076,1300000000101,1310000003107),(1300553627259,1300000000104,1300100010101),(1300559290683,1300000000103,1300200050101),(1300569443560,1300000000102,1300200050501),(1300574624359,1300000000101,1300200080601),(1300582342532,1300000000105,1300600040101),(1300591088522,1300000000101,1300300010701),(1300611156338,1300000000101,1310000003105),(1300611156369,1300000000101,1310000002105),(1300631359248,1300000000101,1310000001400),(1300631359314,1300000000101,1310000003400),(1300631359345,1300000000101,1310000002400),(1300631359380,1300000000101,1310000005400),(1300631359411,1300000000101,1310000004400),(1300631904386,1300000000103,1300200000101),(1300633044460,1300000000101,1300300050901),(1300644655802,1300000000101,1310000005983),(1300644655806,1300000000101,1310000005943),(1300644655807,1300000000101,1310000005973),(1300644655808,1300000000101,1310000005963),(1300644655809,1300000000101,1310000005913),(1300644655810,1300000000101,1310000005903),(1300644655811,1300000000101,1310000005933),(1300644655812,1300000000101,1310000005923),(1300651040571,1300000000101,1300200060601),(1300651562356,1300000000101,1310000005703),(1300652399559,1300000000101,1310000005601),(1300652399625,1300000000101,1310000003601),(1300652782150,1300000000101,1300300100501),(1300659306105,1300000000101,1310000005805),(1300667335172,1300000000102,1300700000101),(1300672016362,1300000000101,1300200200501),(1300672019563,1300000000101,1300200100501),(1300672602504,1300000000101,1310000004304),(1300672602535,1300000000101,1310000005304),(1300672602570,1300000000101,1310000002304),(1300672602601,1300000000101,1310000003304),(1300672602667,1300000000101,1310000001304),(1300679373987,1300000000101,1300300010801),(1300686572585,1300000000102,1300600000101),(1300690965652,1300000000101,1300400020101),(1300694112403,1300000000102,1300200050201),(1300710203065,1300000000101,1300500020101),(1300715786860,1300000000101,1300200080501),(1300720702669,1300000000105,1300200050301),(1300732251023,1300000000101,1300300010601),(1300752318773,1300000000101,1310000001205),(1300752318839,1300000000101,1310000003205),(1300752318870,1300000000101,1310000002205),(1300772521815,1300000000101,1310000003502),(1300772521881,1300000000101,1310000005502),(1300772521912,1300000000101,1310000004502),(1300772966682,1300000000101,1300300160701),(1300774206961,1300000000101,1300300050801),(1300780606705,1300000000103,1300600030101),(1300792203072,1300000000101,1300200060701),(1300793562029,1300000000101,1310000004501),(1300793562060,1300000000101,1310000005501),(1300793562126,1300000000101,1310000003501),(1300805313627,1300000000101,1300200030101),(1300810407791,1300000000101,1300200090501),(1300810856692,1300000000101,1300300080401),(1300813765071,1300000000101,1310000002206),(1300813765168,1300000000101,1310000001206),(1300820536488,1300000000101,1300300010901),(1300835228999,1300000000101,1300400030101),(1300851768562,1300000000102,1300200050301),(1300856949361,1300000000101,1300200080401),(1300873412501,1300000000101,1300300110501),(1300873413524,1300000000101,1300300010501),(1300875154080,1300000000101,1300200050401),(1300892080202,1300000000101,1300100010101),(1300893481274,1300000000101,1310000001305),(1300893481340,1300000000101,1310000003305),(1300893481371,1300000000101,1310000002305),(1300893481406,1300000000101,1310000005305),(1300893481437,1300000000101,1310000004305),(1300906777836,1300000000101,1310000005804),(1300913684316,1300000000101,1310000003600),(1300913684382,1300000000101,1310000005600),(1300914010373,1300000000101,1310300010101),(1300914521585,1300000000101,1310000005702),(1300915369462,1300000000101,1300300050701),(1300921428129,1300000000101,1310000005922),(1300921428130,1300000000101,1310000005932),(1300921428131,1300000000101,1310000005902),(1300921428132,1300000000101,1310000005912),(1300921428133,1300000000101,1310000005962),(1300921428134,1300000000101,1310000005972),(1300921428135,1300000000101,1310000005942),(1300921428139,1300000000101,1310000005982),(1300933365573,1300000000101,1300200060401),(1300934724530,1300000000101,1310000004401),(1300934724561,1300000000101,1310000005401),(1300934724596,1300000000101,1310000002401),(1300934724627,1300000000101,1310000003401),(1300934724693,1300000000101,1310000001401),(1300954927506,1300000000101,1310000004104),(1300954927537,1300000000101,1310000005104),(1300954927572,1300000000101,1310000002104),(1300954927603,1300000000101,1310000003104),(1300972567392,1300000000104,1300100000101),(1300975321511,1300000000101,1300200020601),(1300976437405,1300000000102,1300200050401),(1300976492728,1300000000103,1300100010101),(1300977114762,1300000000104,1300100010201),(1300995338612,1300000000101,1300200070201),(1301003027671,1300000000105,1300200050501),(1301014575002,1300000000101,1300300110401),(1301014576025,1300000000101,1300300010401),(1301035553994,1300000000101,1300300070101),(1301047940335,1300000000101,1310000005966),(1301055290661,1300000000101,1300300060501),(1301055291684,1300000000101,1300300160501),(1301055684086,1300000000101,1310000005604),(1301055684152,1300000000101,1310000003604),(1301056530940,1300000000101,1300300150601),(1301056531932,1300000000101,1300300051601),(1301056531963,1300000000101,1300300050601),(1301062590632,1300000000101,1310000005800),(1301065918267,1300000000101,1300400040201),(1301074528074,1300000000101,1300200060501),(1301075887031,1300000000101,1310000004301),(1301075887062,1300000000101,1310000005301),(1301075887097,1300000000101,1310000002301),(1301075887128,1300000000101,1310000003301),(1301075887194,1300000000101,1310000001301),(1301084531710,1300000000104,1300600010101),(1301087188705,1300000000101,1300300120201),(1301087189728,1300000000101,1300300020201),(1301087638629,1300000000101,1300200030301),(1301087966225,1300000000101,1300600030101),(1301091703534,1300000000101,1300200090201),(1301116484012,1300000000101,1300200020701),(1301117554001,1300000000101,1300400030301),(1301134093564,1300000000102,1300200050101),(1301143076872,1300000000101,1300200010801),(1301157145413,1300000000104,1300600040101),(1301157479082,1300000000101,1300200050201),(1301165018900,1300000000101,1300600000101),(1301196846653,1300000000101,1310000003506),(1301197693441,1300000000101,1300300150501),(1301197694433,1300000000101,1300300051501),(1301197694464,1300000000101,1300300050501),(1301206707267,1300000000102,1300200000101),(1301207080768,1300000000101,1300400040301),(1301217049563,1300000000101,1310000005201),(1301217049568,1300000000101,1310000005251),(1301217049598,1300000000101,1310000002201),(1301217049629,1300000000101,1310000003201),(1301217049695,1300000000101,1310000001201),(1301217431131,1300000000101,1300300000101),(1301217432154,1300000000101,1300300100101),(1301236666366,1300000000101,1300200200101),(1301236668544,1300000000101,1300200000101),(1301236669567,1300000000101,1300200100101),(1301242138053,1300000000103,1300700000101),(1301249329175,1300000000101,1300300100201),(1301249779099,1300000000101,1300200010301),(1301257646513,1300000000101,1300200020401),(1301261375466,1300000000103,1300600000101),(1301268915284,1300000000103,1300200050201),(1301279694471,1300000000101,1300400010301),(1301309133006,1300000000105,1300600020101),(1301309282247,1300000000101,1300200050101),(1301338009088,1300000000101,1310000005404),(1301338009123,1300000000101,1310000002404),(1301338855942,1300000000101,1300300150401),(1301338856934,1300000000101,1300300051401),(1301338856965,1300000000101,1300300050401),(1301343370771,1300000000101,1300200020801),(1301349207328,1300000000101,1300400030401),(1301355409586,1300000000102,1300600030101),(1301358212033,1300000000101,1310000004101),(1301358212064,1300000000101,1310000005101),(1301358212099,1300000000101,1310000002101),(1301358212130,1300000000101,1310000003101),(1301358212196,1300000000101,1310000001101),(1301369513707,1300000000101,1300300120401),(1301369514730,1300000000101,1300300020401),(1301369963631,1300000000101,1300200030501),(1301370671159,1300000000101,1310000001100),(1301370671225,1300000000101,1310000003100),(1301370671256,1300000000101,1310000002100),(1301370671291,1300000000101,1310000005100),(1301370671322,1300000000101,1310000004100),(1301375057795,1300000000101,1300200090101),(1301377828867,1300000000101,1300200200201),(1301377832068,1300000000101,1300200100201),(1301379571601,1300000000101,1300300020501),(1301379572624,1300000000101,1300300120501),(1301398809014,1300000000101,1300200020501),(1301399980231,1300000000103,1300100010201),(1301413363059,1300000000102,1300600020101),(1301414243918,1300000000101,1300300090301),(1301421599365,1300000000101,1300200080801),(1301469391860,1300000000101,1300400010201),(1301470168357,1300000000101,1300500040101),(1301479171558,1300000000101,1310000004302),(1301479171589,1300000000101,1310000005302),(1301479171624,1300000000101,1310000002302),(1301479171655,1300000000101,1310000003302),(1301479171721,1300000000101,1310000001302),(1301480018443,1300000000101,1300300150301),(1301480019435,1300000000101,1300300051301),(1301480019466,1300000000101,1300300050301),(1301489405770,1300000000101,1300400040101),(1301499757156,1300000000101,1300300100301),(1301507397179,1300000000103,1300600010101),(1301509607242,1300000000101,1300500010101),(1301511833660,1300000000101,1310000001202),(1301511833726,1300000000101,1310000003202),(1301511833757,1300000000101,1310000002202),(1301511833787,1300000000101,1310000005252),(1301511833792,1300000000101,1310000005202),(1301518991368,1300000000101,1300200200301),(1301518994569,1300000000101,1300200100301),(1301532036702,1300000000101,1310000003505),(1301532104070,1300000000101,1300200011101),(1301532104101,1300000000101,1300200010101),(1301539971515,1300000000101,1300200020201),(1301547370273,1300000000105,1300100000101),(1301551240286,1300000000103,1300200050401),(1301551295609,1300000000102,1300100010101),(1301555406419,1300000000101,1300300090201),(1301562019473,1300000000101,1300400010101),(1301580010882,1300000000103,1300600040101),(1301591607249,1300000000101,1300200050301),(1301592056150,1300000000101,1300300040201),(1301621180944,1300000000101,1300300150201),(1301621181936,1300000000101,1300300051201),(1301621181967,1300000000101,1300300050201),(1301631532330,1300000000101,1300400030201),(1301652996161,1300000000101,1310000001300),(1301652996227,1300000000101,1310000003300),(1301652996258,1300000000101,1310000002300),(1301652996293,1300000000101,1310000005300),(1301652996324,1300000000101,1310000004300),(1301657382797,1300000000101,1300200090301),(1301657831698,1300000000101,1300300080201),(1301661896603,1300000000101,1300300020301),(1301661897626,1300000000101,1300300120301),(1301665003522,1300000000104,1300700000101),(1301666292723,1300000000101,1310000005801),(1301673199203,1300000000101,1310000003605),(1301680943020,1300000000101,1310000005967),(1301681134016,1300000000101,1300200020301),(1301684240935,1300000000104,1300600000101),(1301691780753,1300000000104,1300200050201),(1301693794647,1300000000101,1300300160401),(1301693795670,1300000000101,1300300060401),(1301694244571,1300000000101,1300200070501),(1301696568920,1300000000101,1300300090101),(1301726901585,1300000000101,1310000003108),(1301726901616,1300000000101,1310000002108),(1301746058660,1300000000105,1300200050401),(1301753747719,1300000000101,1300200070301),(1301754196620,1300000000101,1300300060201),(1301754197643,1300000000101,1300300160201),(1301762343445,1300000000101,1300300150101),(1301762344437,1300000000101,1300300051101),(1301762344468,1300000000101,1300300050101),(1301773955752,1300000000101,1310000003103),(1301773955783,1300000000101,1310000002103),(1301773955818,1300000000101,1310000005103),(1301773955849,1300000000101,1310000004103),(1301807455216,1300000000101,1310000005981),(1301807455220,1300000000101,1310000005941),(1301807455221,1300000000101,1310000005971),(1301807455222,1300000000101,1310000005961),(1301807455223,1300000000101,1310000005911),(1301807455224,1300000000101,1310000005901),(1301807455225,1300000000101,1310000005931),(1301807455226,1300000000101,1310000005921),(1301813979179,1300000000101,1300300100601),(1301814429103,1300000000101,1300200010701),(1301873932251,1300000000101,1300200050501),(1301874381152,1300000000101,1300300040401),(1301876692443,1300000000101,1300100000101),(1301883935887,1300000000104,1300600020101),(1301892585871,1300000000101,1300300090401),(1301915118284,1300000000101,1310000002207),(1301935321229,1300000000101,1310000003500),(1301935321295,1300000000101,1310000005500),(1301935321326,1300000000101,1310000004500),(1301938678540,1300000000101,1300200090401),(1301944221605,1300000000101,1300300020101),(1301944222628,1300000000101,1300300120101),(1301956361443,1300000000101,1310000004503),(1301956361474,1300000000101,1310000005503),(1301956361540,1300000000101,1310000003503),(1301963459018,1300000000101,1300200020101),(1301974105755,1300000000104,1300200050401),(1301974783112,1300000000102,1300100010201),(1301976119649,1300000000101,1300300160601),(1301976564450,1300000000101,1310000005204),(1301976564455,1300000000101,1310000005254),(1301976564485,1300000000101,1310000002204),(1301976564516,1300000000101,1310000003204),(1301976564582,1300000000101,1310000001204),(1301988165940,1300000000103,1300600020101),(1302009226684,1300000000101,1310000004308),(1302028383662,1300000000105,1300200050201),(1302033748372,1300000000101,1300300090501),(1302035923480,1300000000105,1300600000101),(1302036072721,1300000000101,1300200070101),(1302055160893,1300000000105,1300700000101),(1302056280851,1300000000101,1310000004307),(1302058569580,1300000000101,1300500030101),(1302069577250,1300000000101,1310000005802),(1302076483730,1300000000101,1310000003602),(1302076483796,1300000000101,1310000005602),(1302077320999,1300000000101,1310000005700),(1302082200060,1300000000102,1300600010101),(1302084227543,1300000000101,1310000005924),(1302084227544,1300000000101,1310000005934),(1302084227545,1300000000101,1310000005904),(1302084227546,1300000000101,1310000005914),(1302084227547,1300000000101,1310000005964),(1302084227548,1300000000101,1310000005974),(1302084227549,1300000000101,1310000005944),(1302084227553,1300000000101,1310000005984),(1302096304181,1300000000101,1300300100401),(1302096754105,1300000000101,1300200010501),(1302097523975,1300000000101,1310000005403),(1302097524010,1300000000101,1310000002403),(1302117726986,1300000000101,1310000002106),(1302117727017,1300000000101,1310000003106),(1302120056423,1300000000101,1300300090601),(1302140153533,1300000000102,1300600040101);
/*!40000 ALTER TABLE `sys_role_menu` ENABLE KEYS */;

--
-- Table structure for table `sys_role_org`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_role_org` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `role_id` bigint NOT NULL COMMENT '角色Id',
  `org_id` bigint NOT NULL COMMENT '机构Id',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统角色机构表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_role_org`
--

/*!40000 ALTER TABLE `sys_role_org` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_role_org` ENABLE KEYS */;

--
-- Table structure for table `sys_schedule`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_schedule` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `user_id` bigint NOT NULL COMMENT '用户Id',
  `schedule_time` datetime DEFAULT NULL COMMENT '日程日期',
  `start_time` varchar(10) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '开始时间',
  `end_time` varchar(10) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '结束时间',
  `content` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '日程内容',
  `status` int NOT NULL COMMENT '完成状态',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_schedule_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统日程表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_schedule`
--

/*!40000 ALTER TABLE `sys_schedule` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_schedule` ENABLE KEYS */;

--
-- Table structure for table `sys_template`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_template` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `type` int NOT NULL COMMENT '分组名称',
  `code` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '编码',
  `group_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '分组名称',
  `content` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '模板内容',
  `remark` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `order_no` int NOT NULL COMMENT '排序',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_sys_template_C` (`code`) USING BTREE,
  KEY `index_sys_template_G` (`group_name`) USING BTREE,
  KEY `index_sys_template_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统模板表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_template`
--

/*!40000 ALTER TABLE `sys_template` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_template` ENABLE KEYS */;

--
-- Table structure for table `sys_tenant`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_tenant` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `user_id` bigint NOT NULL COMMENT '租管用户Id',
  `org_id` bigint NOT NULL COMMENT '机构Id',
  `host` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '域名',
  `tenant_type` int NOT NULL COMMENT '租户类型',
  `db_type` int NOT NULL COMMENT '数据库类型',
  `connection` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '数据库连接',
  `config_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '数据库标识',
  `slave_connections` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '从库连接/读写分离',
  `enable_reg` int DEFAULT NULL COMMENT '启用注册功能',
  `reg_way_id` bigint DEFAULT NULL COMMENT '默认注册方案',
  `logo` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '图标',
  `title` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '标题',
  `vice_title` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '副标题',
  `vice_desc` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '副描述',
  `watermark` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '水印',
  `copyright` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '版权信息',
  `icp` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT 'ICP备案号',
  `icp_url` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT 'ICP地址',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `status` int NOT NULL COMMENT '状态',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_tenant_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统租户表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_tenant`
--

/*!40000 ALTER TABLE `sys_tenant` DISABLE KEYS */;
INSERT IGNORE INTO `sys_tenant` VALUES (1300000000001,1300000000111,1300000000001,' ',0,0,'Server=localhost;Port=3306;Database=admin_wms;Uid=root;Pwd=root;SslMode=None;AllowLoadLocalInfile=true;AllowUserVariables=true;Connection Timeout=30;CharSet=utf8mb4;AllowPublicKeyRetrieval=true;TreatTinyAsBoolean=false;','1300000000001',NULL,2,NULL,'/upload/logo.png','wms系统','思迈孚智造','-智能装备智造-','思迈孚软件','Copyright © 2026-present zwolf All rights reserved.','省ICP备号','https://',100,'系统默认',1,'1900-01-01 00:00:00',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_tenant` ENABLE KEYS */;

--
-- Table structure for table `sys_tenant_config`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_tenant_config` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编码',
  `sys_flag` int NOT NULL DEFAULT '1' COMMENT '是否是内置参数',
  `group_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '分组编码',
  `order_no` int NOT NULL DEFAULT '100' COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_sys_tenant_config_C` (`code`) USING BTREE,
  KEY `index_sys_tenant_config_N` (`name`) USING BTREE,
  KEY `index_sys_tenant_config_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统租户配置参数表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_tenant_config`
--

/*!40000 ALTER TABLE `sys_tenant_config` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_tenant_config` ENABLE KEYS */;

--
-- Table structure for table `sys_tenant_config_data`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_tenant_config_data` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `config_id` bigint NOT NULL COMMENT '配置项Id',
  `value` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '参数值',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_tenant_config_data_TC` (`tenant_id`,`config_id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统租户配置参数值表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_tenant_config_data`
--

/*!40000 ALTER TABLE `sys_tenant_config_data` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_tenant_config_data` ENABLE KEYS */;

--
-- Table structure for table `sys_tenant_menu`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_tenant_menu` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `tenant_id` bigint NOT NULL COMMENT '租户Id',
  `menu_id` bigint NOT NULL COMMENT '菜单Id',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统租户菜单表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_tenant_menu`
--

/*!40000 ALTER TABLE `sys_tenant_menu` DISABLE KEYS */;
INSERT IGNORE INTO `sys_tenant_menu` VALUES (1300014399996,1300000000001,1300100000101),(1300047863344,1300000000001,1300200010701),(1300048315446,1300000000001,1300300100601),(1300052825837,1300000000001,1310000002207),(1300054837158,1300000000001,1310000005931),(1300054837159,1300000000001,1310000005921),(1300054837160,1300000000001,1310000005911),(1300054837161,1300000000001,1310000005901),(1300054837162,1300000000001,1310000005971),(1300054837163,1300000000001,1310000005961),(1300054837165,1300000000001,1310000005941),(1300054837169,1300000000001,1310000005981),(1300073028844,1300000000001,1310000003500),(1300073028879,1300000000001,1310000004500),(1300073028910,1300000000001,1310000005500),(1300076386093,1300000000001,1300200090401),(1300088336567,1300000000001,1310000005103),(1300088336598,1300000000001,1310000004103),(1300088336633,1300000000001,1310000003103),(1300088336664,1300000000001,1310000002103),(1300099947948,1300000000001,1300300051101),(1300099947979,1300000000001,1300300050101),(1300099951180,1300000000001,1300300150101),(1300113825024,1300000000001,1300300160601),(1300135390800,1300000000001,1310000003108),(1300135390831,1300000000001,1310000002108),(1300146934237,1300000000001,1310000004308),(1300165723527,1300000000001,1300300090101),(1300168047876,1300000000001,1300200070501),(1300168496777,1300000000001,1300300060401),(1300168499978,1300000000001,1300300160401),(1300189093182,1300000000001,1310000003605),(1300193988404,1300000000001,1310000004307),(1300195999662,1300000000001,1310000005801),(1300207284865,1300000000001,1310000005802),(1300209296092,1300000000001,1310000005300),(1300209296123,1300000000001,1310000004300),(1300209296158,1300000000001,1310000003300),(1300209296189,1300000000001,1310000002300),(1300209296224,1300000000001,1310000001300),(1300214191345,1300000000001,1310000003602),(1300214191411,1300000000001,1310000005602),(1300230760117,1300000000001,1300400030201),(1300234009556,1300000000001,1300300100401),(1300234461658,1300000000001,1300200010501),(1300241110449,1300000000001,1300300051201),(1300241110480,1300000000001,1300300050201),(1300241113681,1300000000001,1300300150201),(1300257763976,1300000000001,1300300090601),(1300306886028,1300000000001,1300300090201),(1300314947863,1300000000001,1310000002106),(1300314947894,1300000000001,1310000003106),(1300330188315,1300000000001,1300200011101),(1300330188346,1300000000001,1300200010101),(1300330255683,1300000000001,1310000003505),(1300335150839,1300000000001,1310000002403),(1300335150936,1300000000001,1310000005403),(1300348447358,1300000000001,1310000005984),(1300348447362,1300000000001,1310000005944),(1300348447364,1300000000001,1310000005964),(1300348447365,1300000000001,1310000005974),(1300348447366,1300000000001,1310000005904),(1300348447367,1300000000001,1310000005914),(1300348447368,1300000000001,1310000005924),(1300348447369,1300000000001,1310000005934),(1300350458593,1300000000001,1310000005202),(1300350458596,1300000000001,1310000005252),(1300350458659,1300000000001,1310000003202),(1300350458690,1300000000001,1310000002202),(1300350458725,1300000000001,1310000001202),(1300352685205,1300000000001,1300500010101),(1300355353912,1300000000001,1310000005700),(1300374105269,1300000000001,1300500030101),(1300382272950,1300000000001,1300300051301),(1300382272981,1300000000001,1300300050301),(1300382276182,1300000000001,1300300150301),(1300392900587,1300000000001,1300400010201),(1300396602128,1300000000001,1300200070101),(1300398926477,1300000000001,1300300090501),(1300440693082,1300000000001,1300200080801),(1300448048529,1300000000001,1300300090301),(1300456110329,1300000000001,1310000001204),(1300456110364,1300000000001,1310000002204),(1300456110395,1300000000001,1310000003204),(1300456110458,1300000000001,1310000005254),(1300456110461,1300000000001,1310000005204),(1300469215831,1300000000001,1300200020101),(1300476313371,1300000000001,1310000003503),(1300476313406,1300000000001,1310000004503),(1300476313437,1300000000001,1310000005503),(1300488450043,1300000000001,1300300120101),(1300488453244,1300000000001,1300300020101),(1300491621094,1300000000001,1310000005100),(1300491621125,1300000000001,1310000004100),(1300491621160,1300000000001,1310000003100),(1300491621191,1300000000001,1310000002100),(1300491621226,1300000000001,1310000001100),(1300492328816,1300000000001,1300200030501),(1300492777717,1300000000001,1300300020401),(1300492780918,1300000000001,1300300120401),(1300513085119,1300000000001,1300400030401),(1300518921676,1300000000001,1300200020801),(1300523435451,1300000000001,1300300051401),(1300523435482,1300000000001,1300300050401),(1300523438683,1300000000001,1300300150401),(1300540088978,1300000000001,1300300090401),(1300558293697,1300000000001,1300300040401),(1300558742598,1300000000001,1300200050501),(1300612513348,1300000000001,1300200010301),(1300612965450,1300000000001,1300300100201),(1300664597952,1300000000001,1300300051501),(1300664597983,1300000000001,1300300050501),(1300664601184,1300000000001,1300300150501),(1300678475028,1300000000001,1300300160201),(1300678478229,1300000000001,1300300060201),(1300678927130,1300000000001,1300200070301),(1300697273547,1300000000001,1300600000101),(1300704813365,1300000000001,1300200050201),(1300751540833,1300000000001,1300200020301),(1300751731891,1300000000001,1310000005967),(1300770588913,1300000000001,1300200090201),(1300770775045,1300000000001,1300300120301),(1300770778246,1300000000001,1300300020301),(1300774653818,1300000000001,1300200030301),(1300774843151,1300000000001,1300300080201),(1300775102719,1300000000001,1300300020201),(1300775105920,1300000000001,1300300120201),(1300775292052,1300000000001,1300200090301),(1300805760453,1300000000001,1300300051601),(1300805760484,1300000000001,1300300050601),(1300805763685,1300000000001,1300300150601),(1300814352050,1300000000001,1310000005966),(1300826738453,1300000000001,1300300070101),(1300840618699,1300000000001,1300300040201),(1300841067600,1300000000001,1300200050301),(1300847716422,1300000000001,1300300010401),(1300847719623,1300000000001,1300300110401),(1300866953835,1300000000001,1300200070201),(1300870655376,1300000000001,1300400010101),(1300892703334,1300000000001,1300200020201),(1300913678102,1300000000001,1300200100301),(1300913683481,1300000000001,1300200200301),(1300932915515,1300000000001,1300300100301),(1300943269079,1300000000001,1300400040101),(1300946922985,1300000000001,1300300050701),(1300948282074,1300000000001,1310300010101),(1300948608003,1300000000001,1310000005600),(1300948608069,1300000000001,1310000003600),(1300953503190,1300000000001,1310000001302),(1300953503225,1300000000001,1310000002302),(1300953503256,1300000000001,1310000003302),(1300953503291,1300000000001,1310000004302),(1300953503322,1300000000001,1310000005302),(1300955514549,1300000000001,1310000005804),(1300962506492,1300000000001,1300500040101),(1300968810979,1300000000001,1310000005305),(1300968811010,1300000000001,1310000004305),(1300968811045,1300000000001,1310000003305),(1300968811076,1300000000001,1310000002305),(1300968811111,1300000000001,1310000001305),(1300987138367,1300000000001,1300200050401),(1300988878923,1300000000001,1300300010501),(1300988882124,1300000000001,1300300110501),(1301005343086,1300000000001,1300200080401),(1301033865835,1300000000001,1300200020501),(1301053100047,1300000000001,1300300120501),(1301053103248,1300000000001,1300300020501),(1301054840603,1300000000001,1300200100201),(1301054845982,1300000000001,1300200200201),(1301056978820,1300000000001,1300200030101),(1301057617054,1300000000001,1300200090101),(1301074462715,1300000000001,1310000001101),(1301074462750,1300000000001,1310000002101),(1301074462781,1300000000001,1310000003101),(1301074462816,1300000000001,1310000004101),(1301074462847,1300000000001,1310000005101),(1301088085486,1300000000001,1300300050801),(1301089770504,1300000000001,1310000005502),(1301089770535,1300000000001,1310000004502),(1301089770570,1300000000001,1310000003502),(1301094665726,1300000000001,1310000002404),(1301094665823,1300000000001,1310000005404),(1301109973546,1300000000001,1310000003205),(1301109973577,1300000000001,1310000002205),(1301109973612,1300000000001,1310000001205),(1301123392602,1300000000001,1300200050101),(1301130041424,1300000000001,1300300010601),(1301146505587,1300000000001,1300200080501),(1301152089382,1300000000001,1300500020101),(1301152980378,1300000000001,1300400010301),(1301171326795,1300000000001,1300400020101),(1301175028336,1300000000001,1300200020401),(1301196003104,1300000000001,1300200100101),(1301196006305,1300000000001,1300200000101),(1301196008483,1300000000001,1300200200101),(1301210730029,1300000000001,1310000005703),(1301215240517,1300000000001,1300300100101),(1301215243718,1300000000001,1300300000101),(1301215625216,1300000000001,1310000001201),(1301215625251,1300000000001,1310000002201),(1301215625282,1300000000001,1310000003201),(1301215625345,1300000000001,1310000005251),(1301215625348,1300000000001,1310000005201),(1301217636572,1300000000001,1310000005933),(1301217636573,1300000000001,1310000005923),(1301217636574,1300000000001,1310000005913),(1301217636575,1300000000001,1310000005903),(1301217636576,1300000000001,1310000005973),(1301217636577,1300000000001,1310000005963),(1301217636579,1300000000001,1310000005943),(1301217636583,1300000000001,1310000005983),(1301225594081,1300000000001,1300400040301),(1301229247987,1300000000001,1300300050901),(1301230933005,1300000000001,1310000005400),(1301230933036,1300000000001,1310000004400),(1301230933071,1300000000001,1310000003400),(1301230933102,1300000000001,1310000002400),(1301230933137,1300000000001,1310000001400),(1301235828258,1300000000001,1310000003506),(1301251136047,1300000000001,1310000003105),(1301251136078,1300000000001,1310000002105),(1301271203925,1300000000001,1300300010701),(1301287668088,1300000000001,1300200080601),(1301289597977,1300000000001,1300200010801),(1301311419307,1300000000001,1300200010401),(1301312489296,1300000000001,1300400020201),(1301315120848,1300000000001,1300400030301),(1301316190837,1300000000001,1300200020701),(1301344708624,1300000000001,1300600030101),(1301351892530,1300000000001,1310000005603),(1301351892596,1300000000001,1310000003603),(1301356787717,1300000000001,1310000001301),(1301356787752,1300000000001,1310000002301),(1301356787783,1300000000001,1310000003301),(1301356787818,1300000000001,1310000004301),(1301356787849,1300000000001,1310000005301),(1301358146775,1300000000001,1300200060501),(1301358799076,1300000000001,1310000005803),(1301366756582,1300000000001,1300400040201),(1301370084279,1300000000001,1310000005800),(1301372095537,1300000000001,1310000004306),(1301372095638,1300000000001,1310000001306),(1301376990759,1300000000001,1310000003604),(1301376990825,1300000000001,1310000005604),(1301377380987,1300000000001,1300300160501),(1301377384188,1300000000001,1300300060501),(1301412366395,1300000000001,1300300011001),(1301424064021,1300000000001,1300600020101),(1301428830589,1300000000001,1300200080701),(1301453651797,1300000000001,1300400020301),(1301457353338,1300000000001,1300200020601),(1301459488354,1300000000001,1300200010901),(1301477747277,1300000000001,1310000002104),(1301477747308,1300000000001,1310000003104),(1301477747343,1300000000001,1310000004104),(1301477747374,1300000000001,1310000005104),(1301497950218,1300000000001,1310000001401),(1301497950253,1300000000001,1310000002401),(1301497950284,1300000000001,1310000003401),(1301497950319,1300000000001,1310000004401),(1301497950350,1300000000001,1310000005401),(1301499309276,1300000000001,1300200060401),(1301511246772,1300000000001,1310000005982),(1301511246776,1300000000001,1310000005942),(1301511246778,1300000000001,1310000005962),(1301511246779,1300000000001,1310000005972),(1301511246780,1300000000001,1310000005902),(1301511246781,1300000000001,1310000005912),(1301511246782,1300000000001,1310000005922),(1301511246783,1300000000001,1310000005932),(1301513258007,1300000000001,1310000005200),(1301513258010,1300000000001,1310000005250),(1301513258073,1300000000001,1310000003200),(1301513258104,1300000000001,1310000002200),(1301513258139,1300000000001,1310000001200),(1301518153326,1300000000001,1310000005702),(1301540594647,1300000000001,1300100010101),(1301553528896,1300000000001,1300300011101),(1301553528927,1300000000001,1300300010101),(1301553532128,1300000000001,1300300110101),(1301574506896,1300000000001,1300300030401),(1301574510097,1300000000001,1300300130401),(1301593744309,1300000000001,1300200010601),(1301594814298,1300000000001,1300400020401),(1301597445850,1300000000001,1300400030101),(1301612138361,1300000000001,1300300010901),(1301614014556,1300000000001,1310000005704),(1301618909743,1300000000001,1310000001206),(1301618909778,1300000000001,1310000002206),(1301620921099,1300000000001,1310000005930),(1301620921100,1300000000001,1310000005920),(1301620921101,1300000000001,1310000005910),(1301620921102,1300000000001,1310000005900),(1301620921103,1300000000001,1310000005970),(1301620921104,1300000000001,1310000005960),(1301620921105,1300000000001,1310000005950),(1301620921106,1300000000001,1310000005940),(1301620921110,1300000000001,1310000005980),(1301621818157,1300000000001,1300300080401),(1301622267058,1300000000001,1300200090501),(1301626142630,1300000000001,1300300040101),(1301626145831,1300000000001,1300300140101),(1301639112785,1300000000001,1310000003501),(1301639112820,1300000000001,1310000004501),(1301639112851,1300000000001,1310000005501),(1301640471777,1300000000001,1300200060701),(1301645380043,1300000000001,1300200040101),(1301654420508,1300000000001,1310000005102),(1301654420539,1300000000001,1310000004102),(1301654420574,1300000000001,1310000003102),(1301654420605,1300000000001,1310000002102),(1301654420640,1300000000001,1310000001102),(1301659705989,1300000000001,1300300160701),(1301691918178,1300000000001,1300300080101),(1301694691397,1300000000001,1300300011201),(1301694691428,1300000000001,1300300010201),(1301694694629,1300000000001,1300300110201),(1301711155591,1300000000001,1300200080101),(1301713928841,1300000000001,1300200070401),(1301715669397,1300000000001,1300300030501),(1301715672598,1300000000001,1300300130501),(1301753300862,1300000000001,1300300010801),(1301760072244,1300000000001,1310000001304),(1301760072279,1300000000001,1310000002304),(1301760072310,1300000000001,1310000003304),(1301760072345,1300000000001,1310000004304),(1301760072376,1300000000001,1310000005304),(1301760653108,1300000000001,1300200100501),(1301760658487,1300000000001,1300200200501),(1301773368806,1300000000001,1310000005805),(1301775380033,1300000000001,1310000005303),(1301775380064,1300000000001,1310000004303),(1301775380099,1300000000001,1310000003303),(1301775380130,1300000000001,1310000002303),(1301775380165,1300000000001,1310000001303),(1301779890521,1300000000001,1300300100501),(1301780275286,1300000000001,1310000003601),(1301780275352,1300000000001,1310000005601),(1301781634278,1300000000001,1300200060601),(1301786542544,1300000000001,1300200040201),(1301795583006,1300000000001,1310000005030),(1301795583007,1300000000001,1310000005020),(1301795583008,1300000000001,1310000005010),(1301795583040,1300000000001,1310000004000),(1301795583075,1300000000001,1310000003000),(1301795583106,1300000000001,1310000002000),(1301795583172,1300000000001,1310000000000),(1301806266153,1300000000001,1300500050101),(1301835853929,1300000000001,1300300010301),(1301835857130,1300000000001,1300300110301),(1301852318092,1300000000001,1300200080201),(1301856831898,1300000000001,1300300030201),(1301856835099,1300000000001,1300300130201),(1301876069280,1300000000001,1300200011001),(1301878879856,1300000000001,1300500000101),(1301881031804,1300000000001,1310000002107),(1301881031835,1300000000001,1310000003107),(1301896339558,1300000000001,1310000005504),(1301896339589,1300000000001,1310000004504),(1301896339624,1300000000001,1310000003504),(1301898117269,1300000000001,1300400000101),(1301901234780,1300000000001,1310000002402),(1301901234811,1300000000001,1310000003402),(1301901234877,1300000000001,1310000005402),(1301901815609,1300000000001,1300200100401),(1301901820988,1300000000001,1300200200401),(1301908467632,1300000000001,1300300040301),(1301914531303,1300000000001,1310000005945),(1301914531305,1300000000001,1310000005965),(1301916542534,1300000000001,1310000005203),(1301916542537,1300000000001,1310000005253),(1301916542600,1300000000001,1310000003203),(1301916542631,1300000000001,1310000002203),(1301916542666,1300000000001,1310000001203),(1301921437853,1300000000001,1310000005701),(1301922796779,1300000000001,1300200060101),(1301927705045,1300000000001,1300200040301),(1301942030991,1300000000001,1300300160101),(1301942034192,1300000000001,1300300060101),(1301948683014,1300000000001,1300200060201),(1301964082150,1300000000001,1300100010201),(1301974243180,1300000000001,1300300080301),(1301974432513,1300000000001,1300200030201),(1301993480593,1300000000001,1300200080301),(1301997994399,1300000000001,1300300030301),(1301997997600,1300000000001,1300300130301),(1302014644694,1300000000001,1300300130101),(1302014647895,1300000000001,1300300030101),(1302038209781,1300000000001,1300200030401),(1302068867546,1300000000001,1300200040401),(1302070608102,1300000000001,1300300060301),(1302070611303,1300000000001,1300300160301),(1302071499098,1300000000001,1300600010101),(1302084937249,1300000000001,1300200040501),(1302089845515,1300000000001,1300200060301),(1302104174662,1300000000001,1300300040501),(1302136572983,1300000000001,1300200010201),(1302144112801,1300000000001,1300600040101);
/*!40000 ALTER TABLE `sys_tenant_menu` ENABLE KEYS */;

--
-- Table structure for table `sys_user`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_user` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `account` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '账号',
  `password` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '密码',
  `real_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '真实姓名',
  `nick_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '昵称',
  `avatar` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '头像',
  `sex` int NOT NULL COMMENT '性别',
  `age` int NOT NULL COMMENT '年龄',
  `birthday` datetime DEFAULT NULL COMMENT '出生日期',
  `nation` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '民族',
  `phone` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '手机号码',
  `card_type` int NOT NULL COMMENT '证件类型',
  `id_card_num` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '身份证号',
  `email` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '邮箱',
  `address` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '地址',
  `culture_level` int NOT NULL COMMENT '文化程度',
  `political_outlook` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '政治面貌',
  `college` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '毕业院校',
  `office_phone` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '办公电话',
  `emergency_contact` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '紧急联系人',
  `emergency_phone` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '紧急联系人电话',
  `emergency_address` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '紧急联系人地址',
  `introduction` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '个人简介',
  `order_no` int NOT NULL COMMENT '排序',
  `status` int NOT NULL COMMENT '状态',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `account_type` int NOT NULL COMMENT '账号类型',
  `manager_user_id` bigint DEFAULT NULL COMMENT '直属主管Id',
  `pos_id` bigint NOT NULL COMMENT '职位Id',
  `job_num` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '工号',
  `pos_level` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '职级',
  `pos_title` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '职称',
  `expertise` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '擅长领域',
  `office_zone` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '办公区域',
  `office` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '办公室',
  `join_date` datetime DEFAULT NULL COMMENT '入职日期',
  `last_login_ip` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '最新登录Ip',
  `last_login_address` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '最新登录地点',
  `last_login_time` datetime DEFAULT NULL COMMENT '最新登录时间',
  `last_login_device` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '最新登录设备',
  `signature` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '电子签名',
  `lang_code` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '语言代码',
  `homepage` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '个性化首页地址',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `org_id` bigint DEFAULT NULL COMMENT '机构Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_user_A` (`account`) USING BTREE,
  KEY `index_sys_user_P` (`phone`) USING BTREE,
  KEY `index_sys_user_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统用户表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_user`
--

/*!40000 ALTER TABLE `sys_user` DISABLE KEYS */;
INSERT IGNORE INTO `sys_user` VALUES (1300000000101,'superAdmin.NET','044736a2f353092c18e7fc134a6fc28d2968ceac12a1aadd09066cc1687c41d86497f7e29a1b1353a106db7e4ae7b3922a120da7ce6cae44715cfe262e8d67016e3e26b15197baa8a314d24ffca491b210a6860645eedfcf0effd23219339ce8497df7293962b9','超级管理员','超级管理员',NULL,1,0,'2000-01-01 00:00:00',NULL,'18012345678',0,NULL,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,100,1,'超级管理员',999,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'0.0.0.1','','2026-12-22 15:01:51','Windows 10 |Electron 37.10 / Other',NULL,'zh-CN',NULL,1300000000001,0,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000111,'Admin.NET','044736a2f353092c18e7fc134a6fc28d2968ceac12a1aadd09066cc1687c41d86497f7e29a1b1353a106db7e4ae7b3922a120da7ce6cae44715cfe262e8d67016e3e26b15197baa8a314d24ffca491b210a6860645eedfcf0effd23219339ce8497df7293962b9','系统管理员','系统管理员',NULL,1,0,'2000-01-01 00:00:00',NULL,'18012345677',0,NULL,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,100,1,'系统管理员',888,NULL,1300000000101,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'zh-CN',NULL,1300000000001,1300000000001,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000112,'TestUser1','044736a2f353092c18e7fc134a6fc28d2968ceac12a1aadd09066cc1687c41d86497f7e29a1b1353a106db7e4ae7b3922a120da7ce6cae44715cfe262e8d67016e3e26b15197baa8a314d24ffca491b210a6860645eedfcf0effd23219339ce8497df7293962b9','部门主管','部门主管',NULL,2,0,'2000-01-01 00:00:00',NULL,'18012345676',0,NULL,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,100,1,'部门主管',777,NULL,1300000000102,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'zh-CN',NULL,1300000000001,1300000000002,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000113,'TestUser2','044736a2f353092c18e7fc134a6fc28d2968ceac12a1aadd09066cc1687c41d86497f7e29a1b1353a106db7e4ae7b3922a120da7ce6cae44715cfe262e8d67016e3e26b15197baa8a314d24ffca491b210a6860645eedfcf0effd23219339ce8497df7293962b9','部门职员','部门职员',NULL,2,0,'2000-01-01 00:00:00',NULL,'18012345675',0,NULL,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,100,1,'部门职员',777,NULL,1300000000103,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'zh-CN',NULL,1300000000001,1300000000003,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000114,'TestUser3','044736a2f353092c18e7fc134a6fc28d2968ceac12a1aadd09066cc1687c41d86497f7e29a1b1353a106db7e4ae7b3922a120da7ce6cae44715cfe262e8d67016e3e26b15197baa8a314d24ffca491b210a6860645eedfcf0effd23219339ce8497df7293962b9','普通用户','普通用户',NULL,2,0,'2000-01-01 00:00:00',NULL,'18012345674',0,NULL,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,100,1,'普通用户',777,NULL,1300000000104,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'zh-CN',NULL,1300000000001,1300000000004,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL),(1300000000115,'TestUser4','044736a2f353092c18e7fc134a6fc28d2968ceac12a1aadd09066cc1687c41d86497f7e29a1b1353a106db7e4ae7b3922a120da7ce6cae44715cfe262e8d67016e3e26b15197baa8a314d24ffca491b210a6860645eedfcf0effd23219339ce8497df7293962b9','其他','其他',NULL,2,0,'2000-01-01 00:00:00',NULL,'18012345673',0,NULL,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,100,1,'会员',666,NULL,1300000000105,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'zh-CN',NULL,1300000000001,1300000000005,'2022-02-10 00:00:00',NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_user` ENABLE KEYS */;

--
-- Table structure for table `sys_user_config`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_user_config` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '名称',
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '编码',
  `sys_flag` int NOT NULL DEFAULT '1' COMMENT '是否是内置参数',
  `group_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '分组编码',
  `order_no` int NOT NULL DEFAULT '100' COMMENT '排序',
  `remark` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `index_sys_user_config_C` (`code`) USING BTREE,
  KEY `index_sys_user_config_N` (`name`) USING BTREE,
  KEY `index_sys_user_config_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统用户配置参数表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_user_config`
--

/*!40000 ALTER TABLE `sys_user_config` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_user_config` ENABLE KEYS */;

--
-- Table structure for table `sys_user_config_data`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_user_config_data` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `user_id` bigint NOT NULL COMMENT '用户Id',
  `config_id` bigint NOT NULL COMMENT '配置项Id',
  `value` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '参数值',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_user_config_data_UC` (`user_id`,`config_id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统租户配置参数值表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_user_config_data`
--

/*!40000 ALTER TABLE `sys_user_config_data` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_user_config_data` ENABLE KEYS */;

--
-- Table structure for table `sys_user_ext_org`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_user_ext_org` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `user_id` bigint NOT NULL COMMENT '用户Id',
  `org_id` bigint NOT NULL COMMENT '机构Id',
  `pos_id` bigint NOT NULL COMMENT '职位Id',
  `job_num` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '工号',
  `pos_level` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '职级',
  `join_date` datetime DEFAULT NULL COMMENT '入职日期',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统用户扩展机构表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_user_ext_org`
--

/*!40000 ALTER TABLE `sys_user_ext_org` DISABLE KEYS */;
INSERT IGNORE INTO `sys_user_ext_org` VALUES (1300000000101,1300000000111,1300000000001,1300000000106,NULL,NULL,NULL),(1300000000102,1300000000114,1300000000003,1300000000108,NULL,NULL,NULL);
/*!40000 ALTER TABLE `sys_user_ext_org` ENABLE KEYS */;

--
-- Table structure for table `sys_user_ldap`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_user_ldap` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `user_id` bigint NOT NULL COMMENT '用户Id',
  `account` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '域账号',
  `user_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '域用户名',
  `employee_id` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '对应EmployeeId',
  `dept_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '组织代码',
  `pwd_last_set_time` datetime DEFAULT NULL COMMENT '最后设置密码时间',
  `mail` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '组织代码',
  `account_expires_flag` tinyint(1) NOT NULL COMMENT '检查账户是否已过期',
  `dont_expires_flag` tinyint(1) NOT NULL COMMENT '密码设置是否永不过期',
  `dn` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT 'DN',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_user_ldap_A` (`account`) USING BTREE,
  KEY `index_sys_user_ldap_U` (`user_id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统用户域配置表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_user_ldap`
--

/*!40000 ALTER TABLE `sys_user_ldap` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_user_ldap` ENABLE KEYS */;

--
-- Table structure for table `sys_user_menu`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_user_menu` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `user_id` bigint NOT NULL COMMENT '用户Id',
  `menu_id` bigint NOT NULL COMMENT '菜单Id',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统用户菜单快捷导航表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_user_menu`
--

/*!40000 ALTER TABLE `sys_user_menu` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_user_menu` ENABLE KEYS */;

--
-- Table structure for table `sys_user_reg_way`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_user_reg_way` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '方案名称',
  `account_type` int NOT NULL COMMENT '账号类型',
  `role_id` bigint NOT NULL COMMENT '角色',
  `org_id` bigint NOT NULL COMMENT '机构',
  `pos_id` bigint NOT NULL COMMENT '职位',
  `order_no` int NOT NULL COMMENT '排序',
  `remark` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_user_reg_way_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统用户注册方案表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_user_reg_way`
--

/*!40000 ALTER TABLE `sys_user_reg_way` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_user_reg_way` ENABLE KEYS */;

--
-- Table structure for table `sys_user_role`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_user_role` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `user_id` bigint NOT NULL COMMENT '用户Id',
  `role_id` bigint NOT NULL COMMENT '角色Id',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统用户角色表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_user_role`
--

/*!40000 ALTER TABLE `sys_user_role` DISABLE KEYS */;
INSERT IGNORE INTO `sys_user_role` VALUES (1300000000101,1300000000112,1300000000102),(1300000000102,1300000000113,1300000000103),(1300000000103,1300000000114,1300000000104),(1300000000104,1300000000115,1300000000105);
/*!40000 ALTER TABLE `sys_user_role` ENABLE KEYS */;

--
-- Table structure for table `sys_wechat_pay`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_wechat_pay` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `merchant_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '微信商户号',
  `app_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '服务商AppId',
  `out_trade_number` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '商户订单号',
  `transaction_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '支付订单号',
  `trade_type` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '交易类型',
  `trade_state` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '交易状态',
  `trade_state_description` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '交易状态描述',
  `bank_type` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '付款银行类型',
  `total` int NOT NULL COMMENT '订单总金额',
  `payer_total` int DEFAULT NULL COMMENT '用户支付金额',
  `success_time` datetime DEFAULT NULL COMMENT '支付完成时间',
  `expire_time` datetime DEFAULT NULL COMMENT '交易结束时间',
  `description` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '商品描述',
  `scene` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '场景信息',
  `attachment` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '附加数据',
  `goods_tag` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '优惠标记',
  `settlement` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '结算信息',
  `notify_url` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '回调通知地址',
  `remark` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `open_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '微信OpenId标识',
  `tags` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '业务标签，用来区分做什么业务',
  `business_id` bigint NOT NULL COMMENT '对应业务的主键',
  `qrcode_content` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '付款二维码内容',
  `sub_merchant_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '子商户号',
  `sub_app_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '回调通知地址',
  `sub_open_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '子商户唯一标识',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_wechat_pay_BU` (`business_id`) USING BTREE,
  KEY `index_sys_wechat_pay_TR` (`trade_state`) USING BTREE,
  KEY `index_sys_wechat_pay_TA` (`tags`) USING BTREE,
  KEY `index_sys_wechat_pay_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统微信支付表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_wechat_pay`
--

/*!40000 ALTER TABLE `sys_wechat_pay` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_wechat_pay` ENABLE KEYS */;

--
-- Table structure for table `sys_wechat_refund`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_wechat_refund` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `wechat_pay_id` bigint NOT NULL COMMENT '定单主键',
  `out_refund_number` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '商户退款号',
  `transaction_id` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '退款订单号',
  `reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '退款原因',
  `channel` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '退款渠道',
  `user_received_account` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '退款入账账户',
  `trade_state` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '退款状态',
  `trade_state_description` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '交易状态描述',
  `refund` int NOT NULL COMMENT '退款金额',
  `success_time` datetime DEFAULT NULL COMMENT '完成时间',
  `notify_url` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '回调通知地址',
  `remark` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_wechat_refund_W` (`wechat_pay_id`) USING BTREE,
  KEY `index_sys_wechat_refund_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统微信支付退款表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_wechat_refund`
--

/*!40000 ALTER TABLE `sys_wechat_refund` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_wechat_refund` ENABLE KEYS */;

--
-- Table structure for table `sys_wechat_user`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_wechat_user` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `user_id` bigint NOT NULL COMMENT '系统用户Id',
  `platform_type` int NOT NULL COMMENT '平台类型',
  `open_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT 'OpenId',
  `session_key` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '会话密钥',
  `union_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT 'UnionId',
  `nick_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '昵称',
  `avatar` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '头像',
  `mobile` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '手机号码',
  `sex` int DEFAULT NULL COMMENT '性别',
  `language` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '语言',
  `city` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '城市',
  `province` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '省',
  `country` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '国家',
  `access_token` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT 'AccessToken',
  `refresh_token` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT 'RefreshToken',
  `expires_in` int DEFAULT NULL COMMENT 'ExpiresIn',
  `scope` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '授权作用域',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_wechat_user_N` (`nick_name`) USING BTREE,
  KEY `index_sys_wechat_user_M` (`mobile`) USING BTREE,
  KEY `index_sys_wechat_user_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统微信用户表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sys_wechat_user`
--

/*!40000 ALTER TABLE `sys_wechat_user` DISABLE KEYS */;
/*!40000 ALTER TABLE `sys_wechat_user` ENABLE KEYS */;

--
-- Dumping events for database 'admin_wms'
--

--
-- Dumping routines for database 'admin_wms'
--
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-24 11:50:48

-- MySQL dump 10.13  Distrib 8.4.10, for Win64 (x86_64)
--
-- Host: 127.0.0.1    Database: admin_wms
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
-- Table structure for table `sys_log_op`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_log_op` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `http_method` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '请求方式',
  `request_url` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '请求地址',
  `request_param` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '请求参数',
  `return_result` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '返回结果',
  `event_id` int DEFAULT NULL COMMENT '事件Id',
  `thread_id` int DEFAULT NULL COMMENT '线程Id',
  `trace_id` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '请求跟踪Id',
  `exception` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '异常信息',
  `message` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '日志消息Json',
  `controller_name` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '模块名称',
  `action_name` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '方法名称',
  `display_title` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '显示名称',
  `status` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '执行状态',
  `remote_ip` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT 'IP地址',
  `location` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '登录地点',
  `longitude` decimal(18,4) DEFAULT NULL COMMENT '经度',
  `latitude` decimal(18,4) DEFAULT NULL COMMENT '维度',
  `browser` varchar(1024) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '浏览器',
  `os` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '操作系统',
  `elapsed` bigint DEFAULT NULL COMMENT '操作用时',
  `log_date_time` datetime DEFAULT NULL COMMENT '日志时间',
  `log_level` int DEFAULT NULL COMMENT '日志级别',
  `account` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '账号',
  `real_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '真实姓名',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_log_op_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统操作日志表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `sys_log_ex`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_log_ex` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `http_method` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '请求方式',
  `request_url` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '请求地址',
  `request_param` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '请求参数',
  `return_result` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '返回结果',
  `event_id` int DEFAULT NULL COMMENT '事件Id',
  `thread_id` int DEFAULT NULL COMMENT '线程Id',
  `trace_id` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '请求跟踪Id',
  `exception` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '异常信息',
  `message` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '日志消息Json',
  `controller_name` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '模块名称',
  `action_name` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '方法名称',
  `display_title` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '显示名称',
  `status` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '执行状态',
  `remote_ip` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT 'IP地址',
  `location` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '登录地点',
  `longitude` decimal(18,4) DEFAULT NULL COMMENT '经度',
  `latitude` decimal(18,4) DEFAULT NULL COMMENT '维度',
  `browser` varchar(1024) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '浏览器',
  `os` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '操作系统',
  `elapsed` bigint DEFAULT NULL COMMENT '操作用时',
  `log_date_time` datetime DEFAULT NULL COMMENT '日志时间',
  `log_level` int DEFAULT NULL COMMENT '日志级别',
  `account` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '账号',
  `real_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '真实姓名',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_log_ex_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统异常日志表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `sys_log_vis`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE IF NOT EXISTS `sys_log_vis` (
  `id` bigint NOT NULL COMMENT '主键Id',
  `controller_name` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '模块名称',
  `action_name` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '方法名称',
  `display_title` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '显示名称',
  `status` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '执行状态',
  `remote_ip` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT 'IP地址',
  `location` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '登录地点',
  `longitude` decimal(18,4) DEFAULT NULL COMMENT '经度',
  `latitude` decimal(18,4) DEFAULT NULL COMMENT '维度',
  `browser` varchar(1024) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '浏览器',
  `os` varchar(256) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '操作系统',
  `elapsed` bigint DEFAULT NULL COMMENT '操作用时',
  `log_date_time` datetime DEFAULT NULL COMMENT '日志时间',
  `log_level` int DEFAULT NULL COMMENT '日志级别',
  `account` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '账号',
  `real_name` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '真实姓名',
  `tenant_id` bigint DEFAULT NULL COMMENT '租户Id',
  `create_time` datetime DEFAULT NULL COMMENT '创建时间',
  `update_time` datetime DEFAULT NULL COMMENT '更新时间',
  `create_user_id` bigint DEFAULT NULL COMMENT '创建者Id',
  `create_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '创建者姓名',
  `update_user_id` bigint DEFAULT NULL COMMENT '修改者Id',
  `update_user_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '修改者姓名',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `index_sys_log_vis_CT` (`create_time`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci ROW_FORMAT=DYNAMIC COMMENT='系统访问日志表';
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-24 11:50:48
