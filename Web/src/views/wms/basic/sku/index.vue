<template>
	<div class="wms-container">
		<!-- 查询区：条件查询（关键字 / 分类 / 品牌 / 状态），与后端 GetPage 一一对应 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="编码/名称/条码" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="物料类型">
					<!-- 下拉列出全部分类便于筛选（查询侧不限末级）；点分类树页另有联动入口 -->
					<el-select v-model="queryParams.categoryId" placeholder="全部类型" filterable clearable style="width: 180px" @change="handleFilterChange">
						<el-option v-for="c in categoryList" :key="c.id" :label="c.name" :value="c.id" />
					</el-select>
				</el-form-item>
				<el-form-item label="品牌">
					<WmsRefSelect v-model="queryParams.brandId" :api="wmsBrandApi" label-field="name" placeholder="全部品牌" width="150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="StatusEnum" render-as="select" clearable placeholder="全部" style="width: 130px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsItemSku:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsItemSku:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="code" label="物料编码" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="物料名称" min-width="150" align="center" show-overflow-tooltip />
				<el-table-column label="物料类型" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.category?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="品牌" width="110" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.brand?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column prop="barcode" label="条码" width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="spec" label="规格" width="110" align="center" show-overflow-tooltip />
				<el-table-column prop="unit" label="单位" width="70" align="center" />
				<el-table-column label="追溯" width="110" align="center">
					<template #default="scope">
						<el-tag v-if="scope.row.isBatchManage" size="small" type="success">批次</el-tag>
						<el-tag v-if="scope.row.isSnManage" size="small" type="warning" :style="scope.row.isBatchManage ? 'margin-left: 4px' : ''">SN</el-tag>
						<span v-if="!scope.row.isBatchManage && !scope.row.isSnManage">-</span>
					</template>
				</el-table-column>
				<el-table-column prop="price" label="参考单价" width="100" align="right" :formatter="fmtDecimalColumn" />
				<el-table-column prop="weight" label="单件重量" width="100" align="right" :formatter="fmtDecimalColumn" />
				<el-table-column label="尺寸(mm)" width="140" align="center" show-overflow-tooltip>
					<template #default="scope">{{ fmtSize(scope.row) }}</template>
				</el-table-column>
				<el-table-column label="保质期(天)" width="100" align="center">
					<template #default="scope">{{ scope.row.shelfLifeDays ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="状态" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="StatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsItemSku:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsItemSku:delete'">删除</el-button>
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

		<!-- 编辑弹窗：复用「物料类型」合并页里的物料编辑弹窗，避免两处维护 -->
		<EditSku ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsItemSku">
	// ============================================================================
	// 物料管理列表页（原型：系统设置 → 基础资料 → 物料管理）
	//   · 与「物料类型」合并页（左树右表）并存的独立完整列表：支持 分类/品牌/关键字/状态 条件查询；
	//   · 增删改查复用后端 WmsItemSkuService（条件查询 + Add/Update + 基类 Delete）；
	//   · 编辑弹窗复用 category/component/editSku.vue（同一套物料表单，避免重复代码）。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditSku from '../category/component/editSku.vue';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
	import { fmtDecimalColumn } from '../../common/format';
	import { wmsItemSkuApi, wmsItemCategoryApi, wmsBrandApi } from '/@/api/wms';

	// 列表通用逻辑：queryParams 动态字段（keyword/categoryId/brandId/status）直接透传后端分页入参；
	// 分类下拉包含父分类，选中父分类时带上 includeChildren 连子分类一起查（物料只挂在末级分类）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) =>
		wmsItemSkuApi.getPage({ ...p, includeChildren: !!p.categoryId })
	);

	// 物料类型下拉选项（查询条件用，列全部分类）
	const categoryList = ref<any[]>([]);
	const loadCategories = async () => {
		const res = await wmsItemCategoryApi.getList();
		categoryList.value = res.data?.result ?? [];
	};

	const editRef = ref();
	const editTitle = ref('');

	onMounted(() => {
		handleQuery();
		loadCategories();
	});

	// 打开新增弹窗：给一个符合后端枚举默认值的初始对象（status=1 启用）
	const openAdd = () => {
		editTitle.value = '添加物料';
		editRef.value?.openDialog({ status: 1 });
	};

	// 打开编辑弹窗（整行数据回显，含分类/品牌导航字段）
	const openEdit = (row: any) => {
		editTitle.value = '编辑物料';
		editRef.value?.openDialog(row);
	};

	// 删除
	const del = async (row: any) => {
		if (!(await confirmDelete('删除物料', `确定删除物料：【${row.name}】?`))) return;
		await wmsItemSkuApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};

	// 尺寸展示：长 × 宽 × 高，未维护的单项用 - 占位，三项都空则整列显示 -
	const fmtSize = (row: any) => {
		const parts = [row.length, row.width, row.height];
		if (parts.every((v) => v === null || v === undefined || v === '')) return '-';
		return parts.map((v) => (v === null || v === undefined || v === '' ? '-' : Number(v))).join(' × ');
	};
</script>
