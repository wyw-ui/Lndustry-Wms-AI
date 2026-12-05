<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="仓库">
					<el-select v-model="queryParams.warehouseId" clearable placeholder="全部仓库" style="width: 160px" @change="handleFilterChange">
						<el-option label="全局模板" :value="0" />
						<el-option v-for="w in warehouseOptions" :key="w.id" :label="w.name" :value="w.id" />
					</el-select>
				</el-form-item>
				<el-form-item label="波次规则">
					<el-select v-model="queryParams.strategyCode" clearable placeholder="全部" style="width: 170px" @change="handleFilterChange">
						<el-option v-for="o in ruleOptions" :key="o.code" :label="o.name" :value="o.code" />
					</el-select>
				</el-form-item>
<!--				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsStrategyStatusEnum" render-as="select" clearable placeholder="全部" style="width: 110px" @change="handleFilterChange" />
				</el-form-item>-->
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="策略编码/名称" clearable style="width: 170px" @keyup.enter="handleQuery" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsWaveStrategyConfig:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsWaveStrategyConfig:add'">新增</el-button>
				</el-form-item>

				<!-- 平台参数快捷开关：写入 sys_config，和自动波次运行时读取同一组配置码 -->
				<el-form-item label="自动波次">
					<el-switch v-model="autoSwitch.autoEnabled" :loading="switchLoading.autoEnabled"
						active-text="开" inactive-text="关" @change="(v) => setAutoSwitch('autoEnabled', v)" />
				</el-form-item>
				<el-form-item label="自动任务">
					<el-switch v-model="autoSwitch.autoIssueEnabled" :loading="switchLoading.autoIssueEnabled"
						active-text="开" inactive-text="关" @change="(v) => setAutoSwitch('autoIssueEnabled', v)" />
				</el-form-item>
				</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column label="适用仓库" width="130" align="center">
					<template #default="scope">{{ warehouseName(scope.row.warehouseId) }}</template>
				</el-table-column>
				<el-table-column prop="strategyCode" label="策略码" width="190" align="center" show-overflow-tooltip />
				<el-table-column prop="strategyName" label="策略名称" min-width="160" align="center" show-overflow-tooltip />
				<el-table-column prop="priority" label="优先级" width="80" align="center" />
				<el-table-column prop="maxOrderCount" label="最大单数" width="90" align="center" />
				<el-table-column prop="maxQty" label="最大数量" width="100" align="center" />
				<el-table-column label="状态" width="85" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsStrategyStatusEnum" /></template>
				</el-table-column>
				<el-table-column label="默认" width="90" align="center">
					<template #default="scope">
						<el-tag :type="isDefault(scope.row) ? 'success' : 'info'" effect="plain">
							{{ isDefault(scope.row) ? '开启' : '未启用' }}
						</el-tag>
					</template>
				</el-table-column>
				<el-table-column prop="remark" label="模板说明" min-width="180" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="150" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsWaveStrategyConfig:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsWaveStrategyConfig:delete'">删除</el-button>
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

		<EditConfig ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsWaveStrategyConfig">
	// ============================================================================
	// 出库波次自动配置：独立配置表的增删改查页面（设备与配置目录）。
	// 规则下拉由后端 WmsWaveRule 下发，前端不维护第二份规则数组。
	// 仓库Id=0 表示全局模板，仓库级同规则码配置优先于全局模板。
	// ============================================================================
	import { computed, onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditConfig from './component/editConfig.vue';
	import { useWmsTable, confirmDelete } from '../../common/useWmsTable';
	import { wmsWarehouseApi, wmsWaveStrategyConfigApi } from '/@/api/wms';

	const { loading, rows, queryParams, page, pageSize, total, handleQuery, handleFilterChange, resetQuery, handleSizeChange, handleCurrentChange } = useWmsTable((p) =>
		wmsWaveStrategyConfigApi.getPage(p)
	);

	const editRef = ref();
	const editTitle = ref('');
	const ruleOptions = ref<any[]>([]);
	const warehouseOptions = ref<any[]>([]);
	const autoSwitch = ref({ autoEnabled: false, autoIssueEnabled: false });
	const switchLoading = ref({ autoEnabled: false, autoIssueEnabled: false });

	const loadRuleOptions = async () => {
		const res = await wmsWaveStrategyConfigApi.ruleOptions();
		ruleOptions.value = res.data?.result ?? [];
	};

	// ① 仓库下拉：getList 返回可能是数组或带 items 的分页结构
	const loadWarehouses = async () => {
		const res = await wmsWarehouseApi.getList();
		const result = res.data?.result ?? [];
		warehouseOptions.value = Array.isArray(result) ? result : result.items ?? [];
	};

	const warehouseName = (id: number) => {
		if (!id) return '全局模板';
		return warehouseOptions.value.find((w: any) => w.id === id)?.name ?? `仓库#${id}`;
	};

	// ① 默认口径：当前列表数据中 priority 最小的一行显示「开启」，其余显示「未启用」。
	// priority 相同再按 sortOrder、Id 取小，保证结果稳定；该列仅表达列表默认口径，不替代状态列。
	const priorityValue = (row: any) => Number(row?.priority ?? Number.MAX_SAFE_INTEGER);
	const sortValue = (row: any) => Number(row?.sortOrder ?? 0);
	const defaultRowIds = computed<Set<number>>(() => {
		const winner = (rows.value ?? [])
			.slice()
			.sort((a, b) => priorityValue(a) - priorityValue(b) || sortValue(a) - sortValue(b) || a.id - b.id)[0];
		return winner ? new Set<number>([winner.id]) : new Set<number>();
	});
	const isDefault = (row: any) => !!row?.id && defaultRowIds.value.has(row.id);

	// ② 平台参数开关：查询与写入都走波次配置服务，避免前端直接维护 sys_config 结构
	const loadAutoSwitch = async () => {
		const res = await wmsWaveStrategyConfigApi.getAutoSwitch();
		const result = res.data?.result;
		if (result) autoSwitch.value = { autoEnabled: !!result.autoEnabled, autoIssueEnabled: !!result.autoIssueEnabled };
	};

	const setAutoSwitch = async (key: 'autoEnabled' | 'autoIssueEnabled', value: boolean) => {
		switchLoading.value[key] = true;
		try {
			const payload = { ...autoSwitch.value, [key]: value };
			const res = await wmsWaveStrategyConfigApi.setAutoSwitch(payload);
			const result = res.data?.result;
			autoSwitch.value = result
				? { autoEnabled: !!result.autoEnabled, autoIssueEnabled: !!result.autoIssueEnabled }
				: payload;
			ElMessage.success('平台参数已更新');
		} catch {
			autoSwitch.value[key] = !value;
		} finally {
			switchLoading.value[key] = false;
		}
	};

	onMounted(() => {
		handleQuery();
		loadRuleOptions();
		loadWarehouses();
		loadAutoSwitch();
	});

	// 新增默认口径与种子模板一致：全局模板 + FIFO + 50单
	const openAdd = () => {
		editTitle.value = '新增波次策略配置';
		editRef.value?.openDialog({
			warehouseId: 0,
			strategyCode: ruleOptions.value[0]?.code ?? 'WAVE_FIFO',
			priority: 100,
			maxOrderCount: 50,
			maxQty: 0,
			status: 1,
			sortOrder: 100,
		});
	};

	const openEdit = (row: any) => {
		editTitle.value = '编辑波次策略配置';
		editRef.value?.openDialog(row);
	};

	const del = async (row: any) => {
		if (!(await confirmDelete('删除波次策略配置', `确定删除【${row.strategyName}】？删除后该模板不再参与波次计算。`))) return;
		await wmsWaveStrategyConfigApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
