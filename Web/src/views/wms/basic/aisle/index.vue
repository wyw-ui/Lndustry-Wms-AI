<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="全部仓库" style="width: 180px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="巷道编码/名称" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsAisleStatusEnum" render-as="select" clearable placeholder="全部" style="width: 140px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsAisle:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsAisle:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="code" label="巷道编码" width="120" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="巷道名称" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="warehouse.name" label="所属仓库" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="rowNo" label="排号" width="70" align="center" />
				<el-table-column prop="relatedRowNo" label="关联排号" width="90" align="center" />
				<el-table-column label="绑定堆垛机" width="140" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.stackerName || scope.row.stackerCode || '未绑定' }}</template>
				</el-table-column>
				<el-table-column prop="length" label="长度(m)" width="90" align="center" />
				<el-table-column prop="width" label="宽度(m)" width="90" align="center" />
				<el-table-column label="状态" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsAisleStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsAisle:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsAisle:delete'">删除</el-button>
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

		<EditAisle ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsAisle">
	// ============================================================================
	// 巷道管理（原型：系统设置 → 仓储信息 → 巷道管理）
	// 仓库 → 巷道 → 库位 三级建模：巷道是一排货架形成的物理通道，库位直接挂在巷道下。
	// 巷道表无软删列，后端删除为物理删除（先校验巷道下无库位）。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditAisle from './component/editAisle.vue';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
	import { wmsAisleApi, wmsWarehouseApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsAisleApi.getPage(p));

	const editRef = ref();
	const editTitle = ref('');

	onMounted(() => handleQuery());

	// 打开新增弹窗：给一个符合后端枚举默认值的初始对象（状态 1=启用）
	const openAdd = () => {
		editTitle.value = '添加巷道';
		editRef.value?.openDialog({ status: 1 });
	};

	// 打开编辑弹窗
	const openEdit = (row: any) => {
		editTitle.value = '编辑巷道';
		editRef.value?.openDialog(row);
	};

	// 删除（后端物理删除；巷道下还挂有库位时后端会拒绝并提示）
	const del = async (row: any) => {
		if (!(await confirmDelete('删除巷道', `确定删除巷道：【${row.name}】?`))) return;
		await wmsAisleApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
