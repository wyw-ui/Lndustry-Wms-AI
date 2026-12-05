<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="全部仓库" style="width: 170px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="策略类型">
					<g-sys-dict v-model="queryParams.strategyType" code="WmsStrategyTypeEnum" render-as="select" clearable placeholder="全部" style="width: 140px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsStrategyStatusEnum" render-as="select" clearable placeholder="全部" style="width: 110px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="策略编码/名称" clearable @keyup.enter="handleQuery" style="width: 170px" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsStrategy:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsStrategy:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="strategyCode" label="策略编码" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="strategyName" label="策略名称" min-width="150" align="center" show-overflow-tooltip />
				<el-table-column label="策略类型" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.strategyType" code="WmsStrategyTypeEnum" /></template>
				</el-table-column>
				<el-table-column label="所属仓库" width="130" align="center" show-overflow-tooltip>
					<!-- 仓库为服务端快照字段（warehouseName），仓库改名后历史策略仍显示原名称 -->
					<template #default="scope">{{ scope.row.warehouseName ?? '-' }}</template>
				</el-table-column>
				<el-table-column prop="priority" label="优先级" width="75" align="center" />
				<el-table-column label="库位规则" width="140" align="center" show-overflow-tooltip>
					<!-- 规则码转中文：出库/入库两套规则由后端 WmsAllocationRule 清单提供，前端不重复维护 -->
					<template #default="scope">{{ ruleLabel(scope.row.allocationRule) }}</template>
				</el-table-column>
				<el-table-column label="状态" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsStrategyStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="130" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="160" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsStrategy:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsStrategy:delete'">删除</el-button>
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

		<EditStrategy ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsStrategy">
	// ============================================================================
	// 策略管理：上架/拣货/复核/波次/分配策略配置（WMS 通用策略）。
	// 仓库列为服务端快照（WarehouseCode/WarehouseName 由后端回填，前端不传）。
	// 逻辑删除（is_delete）：删除接口置软删，列表由后端过滤死行。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditStrategy from './component/editStrategy.vue';
	import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { wmsStrategyApi, wmsWarehouseApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置由组合式函数处理）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } = useWmsTable((p) =>
		wmsStrategyApi.getPage(p)
	);

	const editRef = ref();
	const editTitle = ref('');

	// 规则码 → 中文名（出库 FIFO/FEFO/LIFO/波次/清空 + 入库 固定/空位/就近/合并/属性/托盘）
	const ruleLabelMap = ref<Record<string, string>>({});
	const loadRuleLabels = async () => {
		const [outbound, inbound] = await Promise.all([wmsStrategyApi.ruleOptions(1), wmsStrategyApi.ruleOptions(2)]);
		const all = [...(outbound.data?.result ?? []), ...(inbound.data?.result ?? [])];
		ruleLabelMap.value = Object.fromEntries(all.map((o: any) => [o.value, o.label]));
	};
	const ruleLabel = (code: string) => ruleLabelMap.value[code] ?? code ?? '-';

	onMounted(() => {
		handleQuery();
		loadRuleLabels();
	});

	// 打开新增弹窗：默认「入库策略 + 空库位规则」（与种子模板的默认口径一致）
	const openAdd = () => {
		editTitle.value = '添加策略';
		editRef.value?.openDialog({
			strategyType: 2,
			status: 1,
			priority: 100,
			// 排序已从界面隐藏，仍给默认值，保证新策略按后端排序逻辑排在合适位置
			sortOrder: 100,
			allocationRule: 'EMPTY_LOCATION',
		});
	};

	// 打开编辑弹窗（整行含 IsDelete，回传后端防软删行被更新复活）
	const openEdit = (row: any) => {
		editTitle.value = '编辑策略';
		editRef.value?.openDialog(row);
	};

	// 删除（软删：后端置 IsDelete=true 并过滤，接口上仍是 /delete）
	const del = async (row: any) => {
		if (!(await confirmDelete('删除策略', `确定删除策略【${row.strategyCode} ${row.strategyName}】？删除后可重新创建同编码策略。`))) return;
		await wmsStrategyApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
