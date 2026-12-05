<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="品牌名称/编码" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="StatusEnum" render-as="select" clearable placeholder="全部" style="width: 130px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsBrand:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsBrand:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="code" label="品牌编码" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="品牌名称" min-width="150" align="center" show-overflow-tooltip />
				<el-table-column label="状态" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="StatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsBrand:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsBrand:delete'">删除</el-button>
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

		<EditBrand ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsBrand">
	// ============================================================================
	// 品牌管理（原型：系统设置 → 基础资料 → 品牌管理）
	// 物料/SKU 的品牌档案维护，结构与仓库管理一致，完全照抄列表页样板。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditBrand from './component/editBrand.vue';
	import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
	import { wmsBrandApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsBrandApi.getPage(p));

	const editRef = ref();
	const editTitle = ref('');

	onMounted(() => handleQuery());

	// 打开新增弹窗：给一个符合后端枚举默认值的初始对象
	const openAdd = () => {
		editTitle.value = '添加品牌';
		editRef.value?.openDialog({ status: 1, orderNo: 100 });
	};

	// 打开编辑弹窗
	const openEdit = (row: any) => {
		editTitle.value = '编辑品牌';
		editRef.value?.openDialog(row);
	};

	// 删除
	const del = async (row: any) => {
		if (!(await confirmDelete('删除品牌', `确定删除品牌：【${row.name}】?`))) return;
		await wmsBrandApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
