<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="库位编码/物料" clearable @keyup.enter="handleQuery" style="width: 180px" />
				</el-form-item>
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="全部仓库" style="width: 170px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="物料">
					<WmsRefSelect v-model="queryParams.skuId" :api="wmsItemSkuApi" label-field="name" placeholder="全部物料" style="width: 170px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="质量状态">
					<g-sys-dict v-model="queryParams.qualityStatus" code="WmsContainerQualityEnum" render-as="select" clearable placeholder="全部" style="width: 130px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsContainerContentStatusEnum" render-as="select" clearable placeholder="全部" style="width: 130px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsContainerContent:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsContainerContent:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="warehouseName" label="归属仓库" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouseName ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="容器编码" width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.container?.code ?? scope.row.containerId }}</template>
				</el-table-column>
				<el-table-column label="物料" min-width="150" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.sku?.name ?? scope.row.skuId }}</template>
				</el-table-column>
				<el-table-column label="库位" width="110" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.location?.code ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="批次号" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.batch?.batchNo ?? '-' }}</template>
				</el-table-column>
				<el-table-column prop="quantity" label="装载数量" width="100" align="center" />
				<el-table-column prop="lockedQuantity" label="锁定数量" width="100" align="center" />
				<el-table-column label="质量状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.qualityStatus" code="WmsContainerQualityEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsContainerContentStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="sourceOrderNo" label="来源单号" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="unit" label="单位" width="70" align="center" />
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsContainerContent:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsContainerContent:delete'">删除</el-button>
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

		<EditContainerContent ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsContainerContent">
	// ============================================================================
	// 容器装载明细（托盘/料箱内容物）：记录「哪个容器装了哪个物料、多少量」。
	// 列表用 PageVo 的导航对象（container.sku.location.batch）直接显示编码/名称，无需前端二次查询。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditContainerContent from './component/editContainerContent.vue';
	import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { wmsContainerContentApi, wmsItemSkuApi, wmsWarehouseApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置由组合式函数处理）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) =>
		wmsContainerContentApi.getPage(p)
	);

	const editRef = ref();
	const editTitle = ref('');

	onMounted(() => handleQuery());

	// 打开新增弹窗：给后端枚举/数量默认值
	const openAdd = () => {
		editTitle.value = '添加装载明细';
		editRef.value?.openDialog({ quantity: 0, lockedQuantity: 0, qualityStatus: 1, status: 1 });
	};

	// 打开编辑弹窗
	const openEdit = (row: any) => {
		editTitle.value = '编辑装载明细';
		editRef.value?.openDialog(row);
	};

	// 删除（物理删除，表无软删列）
	const del = async (row: any) => {
		if (!(await confirmDelete('删除装载明细', `确定删除该条装载记录？（容器 ${row.container?.code ?? row.containerId}）`))) return;
		await wmsContainerContentApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
