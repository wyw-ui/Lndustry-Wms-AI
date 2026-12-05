<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="全部仓库" style="width: 180px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="库区名称/编码" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="库区类型">
					<g-sys-dict v-model="queryParams.type" code="WmsZoneTypeEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsZone:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsZone:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="code" label="库区编码" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="库区名称" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="warehouse.name" label="所属仓库" width="140" align="center" show-overflow-tooltip />
				<el-table-column label="库区类型" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.type" code="WmsZoneTypeEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="StatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="220" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-View" text type="primary" @click="openView(scope.row)" v-auth="'wmsLocation:page'">查看</el-button>
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsZone:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsZone:delete'">删除</el-button>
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

		<EditZone ref="editRef" :title="editTitle" @handle-query="handleQuery" />
		<!-- 查看当前库区包含的库位（只读弹窗，按库区Id分页查询） -->
		<ViewZoneLocations ref="viewRef" />
	</div>
</template>

<script lang="ts" setup name="wmsZone">
	// ============================================================================
	// 库区管理（原型：系统设置 → 仓储信息 → 库区管理）
	// 一个仓库下划分多个库区（存储区/拣货区/暂存区等），库区是库位的上级归属。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditZone from './component/editZone.vue';
	import ViewZoneLocations from './component/viewZoneLocations.vue';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
	import { wmsZoneApi, wmsWarehouseApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) => wmsZoneApi.getPage(p));

	const editRef = ref();
	const editTitle = ref('');
	const viewRef = ref();

	onMounted(() => handleQuery());

	// 打开新增弹窗：给一个符合后端枚举默认值的初始对象
	const openAdd = () => {
		editTitle.value = '添加库区';
		editRef.value?.openDialog({ status: 1, type: 1, orderNo: 100 });
	};

	// 查看当前库区包含的库位
	const openView = (row: any) => {
		viewRef.value?.openDialog(row);
	};

	// 打开编辑弹窗
	const openEdit = (row: any) => {
		editTitle.value = '编辑库区';
		editRef.value?.openDialog(row);
	};

	// 删除
	const del = async (row: any) => {
		if (!(await confirmDelete('删除库区', `确定删除库区：【${row.name}】?`))) return;
		await wmsZoneApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
