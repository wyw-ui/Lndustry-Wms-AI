<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="单位名称/编码" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="单位类型">
					<g-sys-dict v-model="queryParams.type" code="WmsMerchantTypeEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="StatusEnum" render-as="select" clearable placeholder="全部" style="width: 130px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsMerchant:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsMerchant:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="code" label="单位编码" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="单位名称" min-width="160" align="center" show-overflow-tooltip />
				<el-table-column label="单位类型" width="120" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.type" code="WmsMerchantTypeEnum" /></template>
				</el-table-column>
				<el-table-column prop="contactName" label="联系人" width="100" align="center" show-overflow-tooltip />
				<el-table-column prop="contactPhone" label="联系电话" width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="address" label="地址" min-width="160" align="center" show-overflow-tooltip />
				<el-table-column label="状态" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="StatusEnum" /></template>
				</el-table-column>
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsMerchant:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsMerchant:delete'">删除</el-button>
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

		<EditMerchant ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsMerchant">
	// ============================================================================
	// 往来单位管理（原型：系统设置 → 基础资料 → 往来单位）
	// 维护供应商、客户等往来单位档案，入库单关联供应商、出库订单关联客户。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditMerchant from './component/editMerchant.vue';
	import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
	import { wmsMerchantApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsMerchantApi.getPage(p));

	const editRef = ref();
	const editTitle = ref('');

	onMounted(() => handleQuery());

	// 打开新增弹窗：给一个符合后端枚举默认值的初始对象（type 默认 1=供应商）
	const openAdd = () => {
		editTitle.value = '添加往来单位';
		editRef.value?.openDialog({ status: 1, type: 1, orderNo: 100 });
	};

	// 打开编辑弹窗
	const openEdit = (row: any) => {
		editTitle.value = '编辑往来单位';
		editRef.value?.openDialog(row);
	};

	// 删除
	const del = async (row: any) => {
		if (!(await confirmDelete('删除往来单位', `确定删除往来单位：【${row.name}】?`))) return;
		await wmsMerchantApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
