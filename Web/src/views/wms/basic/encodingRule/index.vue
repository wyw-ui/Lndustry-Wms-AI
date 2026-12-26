<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="场景">
					<g-sys-dict v-model="queryParams.sceneType" code="WmsEncodingRuleSceneEnum" render-as="select" clearable placeholder="全部" style="width: 130px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsEncodingRuleStatusEnum" render-as="select" clearable placeholder="全部" style="width: 110px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="业务标识/规则名" clearable @keyup.enter="handleQuery" style="width: 190px" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsEncodingRule:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsEncodingRule:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="bizCode" label="业务标识" width="150" align="center" show-overflow-tooltip />
				<el-table-column prop="ruleName" label="规则名称" min-width="130" align="center" show-overflow-tooltip />
				<el-table-column label="场景" width="95" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.sceneType" code="WmsEncodingRuleSceneEnum" /></template>
				</el-table-column>
				<!-- 模板归属仅库位场景有值，其他场景显示 - -->
				<el-table-column label="模板归属" width="100" align="center">
					<template #default="scope">
						<template v-if="scope.row.sceneType === 1 && scope.row.warehouseType != null">
							<g-sys-dict v-model="scope.row.warehouseType" code="WmsEncodingWarehouseTypeEnum" />
						</template>
						<template v-else>-</template>
					</template>
				</el-table-column>
				<el-table-column prop="sectionSymbol" label="分隔符" width="80" align="center" />
				<el-table-column prop="seqCurrentValue" label="流水当前值" width="105" align="center" />
				<el-table-column label="重置周期" width="95" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.seqResetType" code="WmsEncodingResetEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsEncodingRuleStatusEnum" /></template>
				</el-table-column>
				<el-table-column label="操作" width="230" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsEncodingRule:update'">编辑</el-button>
						<!-- 生成测试：调用通用编码生成接口（消耗流水），结果弹窗展示 -->
						<el-button icon="ele-MagicStick" text type="success" @click="handleGenerate(scope.row)" v-auth="'wmsEncodingRule:generate'">生成测试</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsEncodingRule:delete'">删除</el-button>
					</template>
				</el-table-column>
			</el-table>

			<el-pagination
				size="small"
				background
				v-model:currentPage="page"
				v-model:page-size="pageSize"
				:total="total"
				:page-sizes="[10, 20, 50, 100]"
				@size-change="handleSizeChange"
				@current-change="handleCurrentChange"
				layout="total, sizes, prev, pager, next, jumper"
			/>
		</el-card>

		<EditEncodingRule ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsEncodingRule">
	// ============================================================================
	// 编码规则管理：按业务对象（bizCode）配置编码模板，如 RK-20261023-0001。
	// 通用生成方法在后端 WmsEncodingRuleService.GenerateAsync/PreviewAsync，
	// 其他服务（入库单/批次号等）注入即可用；本页只负责规则配置的增删改查与「生成测试」。
	// 逻辑删除（is_delete）：删除置软删，查询排除软删行。
	// （原 version 乐观锁已随表列移除）
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage, ElMessageBox } from 'element-plus';
	import EditEncodingRule from './component/editEncodingRule.vue';
	import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
	import { wmsEncodingRuleApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置由组合式函数处理）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) =>
		wmsEncodingRuleApi.getPage(p)
	);

	const editRef = ref();
	const editTitle = ref('');

	onMounted(() => handleQuery());

	// 打开新增弹窗：给后端枚举默认值（其他场景、启用、不重置流水 + 分段配置示例）
	const openAdd = () => {
		editTitle.value = '添加编码规则';
		editRef.value?.openDialog({
			sceneType: 9,
			status: 1,
			sectionSymbol: '-',
			segmentConfig: '[{"type":"FIXED","value":"RK"},{"type":"DATE","format":"yyyyMMdd"},{"type":"SEQ"}]',
			seqStep: 1,
			seqInitValue: 1,
			seqLength: 4,
			seqResetType: 0,
		});
	};

	// 打开编辑弹窗（整行含 IsDelete，提交后端做防复活校验）
	const openEdit = (row: any) => {
		editTitle.value = '编辑编码规则';
		editRef.value?.openDialog(row);
	};

	// 生成测试：调用生成接口（消耗流水取号），弹窗展示生成结果
	const handleGenerate = async (row: any) => {
		try {
			const res: any = await wmsEncodingRuleApi.generate(row.bizCode);
			await ElMessageBox.alert(res.data ?? res, '生成结果', {
				confirmButtonText: '知道了',
				type: 'success',
			});
			handleQuery(); // 流水消耗后刷新列表当前值
		} catch (_e) {
			// 业务异常（如规则未启用）由 request 统一拦截提示，这里只兜底
		}
	};

	// 删除（软删：后端置 IsDelete=true 并过滤，同 bizCode 可重建）
	const del = async (row: any) => {
		if (!(await confirmDelete('删除编码规则', `确定删除规则【${row.ruleName}】？删除后可重新创建。`))) return;
		await wmsEncodingRuleApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
