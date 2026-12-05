<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="盘点单号/盘点名称" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="盘点范围">
					<g-sys-dict v-model="queryParams.scope" code="WmsCheckScopeEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsCheckStatusEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsCheckOrder:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsCheckOrder:add'">新增盘点</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区：明细不再展开行，改由「详细」按钮打开弹框 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="盘点单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="盘点名称" min-width="130" align="center" show-overflow-tooltip />
				<el-table-column label="仓库" min-width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ warehouseName(scope.row.warehouseId) }}</template>
				</el-table-column>
				<el-table-column label="盘点范围" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.scope" code="WmsCheckScopeEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsCheckStatusEnum" /></template>
				</el-table-column>
				<!-- 录入进度：已录入条数 / 明细条数，全部录完才会流转到「待差异处理」 -->
				<el-table-column label="录入进度" width="160" align="center">
					<template #default="scope">
						<el-progress :percentage="percent(scope.row)" :stroke-width="8" style="width: 80px; display: inline-block; vertical-align: middle" />
						<span style="margin-left: 6px; font-size: 12px">{{ scope.row.inputCount }}/{{ scope.row.itemCount }}</span>
					</template>
				</el-table-column>
				<el-table-column label="完成时间" width="160" align="center">
					<template #default="scope">{{ formatDateString(scope.row.finishTime) }}</template>
				</el-table-column>
				<el-table-column label="操作" width="400" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-View" text type="primary" @click="openDetail(scope.row)" v-auth="'wmsCheckOrder:page'">详细</el-button>
						<template v-if="Number(scope.row.status) === 1">
							<el-button icon="ele-VideoPlay" text type="primary" @click="start(scope.row)" v-auth="'wmsCheckOrder:start'">开始盘点</el-button>
							<el-button icon="ele-Close" text type="danger" @click="cancel(scope.row)" v-auth="'wmsCheckOrder:cancel'">取消</el-button>
						</template>
						<template v-if="Number(scope.row.status) === 2 || Number(scope.row.status) === 3">
							<el-button icon="ele-EditPen" text type="primary" @click="openInput(scope.row)" v-auth="'wmsCheckOrder:inputRealQty'">录入实盘</el-button>
						</template>
						<template v-if="Number(scope.row.status) === 3">
							<el-button icon="ele-Check" text type="danger" @click="finish(scope.row)" v-auth="'wmsCheckOrder:finish'">差异入账</el-button>
						</template>
						<!-- 完成盘点：已录入的实盘行照常写回库存并同步托盘，未录入的行不动；一行未录则直接结束 -->
						<el-button v-if="[1, 2, 3].includes(Number(scope.row.status))" icon="ele-CircleCheck" text type="success" @click="complete(scope.row)" v-auth="'wmsCheckOrder:complete'">完成</el-button>
						<!-- 只有待盘点/已取消的单据可删除：盘点中、待差异处理、已完成涉及库存或审计，不允许删除 -->
						<el-button v-if="[0, 1].includes(Number(scope.row.status))" icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsCheckOrder:delete'">删除</el-button>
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

		<EditCheck ref="editRef" :title="editTitle" @handle-query="handleQuery" />
		<InputQtyDialog ref="inputRef" @handle-query="handleQuery" />
		<!-- 详细弹框：按库位分组展示每个物料的账面/实盘/差异数量 -->
		<CheckDetailDialog ref="detailRef" />
	</div>
</template>

<script lang="ts" setup name="wmsCheckOrder">
	// ============================================================================
	// 盘点管理（原型：库存管理 → 盘点管理）
	// 流程：新增盘点（按范围快照有托盘库位的装载明细，空托盘补占位行）→ 开始盘点 →
	//       录入实盘（只录有托盘的物料行）→ 差异入账（盘盈盘亏写回库存）→ 已完成。
	//       待盘点/盘点中/待差异处理都可以点「完成」结束：已录入的实盘行照常入账并同步托盘，
	//       未录入的行保持不动；一行实盘都没录时直接结束（不盘也能结束）。
	// 明细不在列表接口返回，由「详细」/「录入实盘」按钮打开弹框时调详情接口，
	// 弹框内按库位分组；无托盘库位只展示并标记「无托盘（跳过盘点）」，空托盘标记「空托盘（0 库存）」。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditCheck from './component/editCheck.vue';
	import InputQtyDialog from './component/inputQtyDialog.vue';
	import CheckDetailDialog from './component/checkDetailDialog.vue';
	import { useWmsTable, confirmAction, confirmDelete, promptReason } from '../../common/useWmsTable';
	import { formatDateString } from '/@/utils/formatTime';
	import { wmsCheckOrderApi, wmsWarehouseApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsCheckOrderApi.getPage(p));

	const editRef = ref();
	const editTitle = ref('');
	const inputRef = ref();
	const detailRef = ref();

	// 仓库名称映射（列表接口只带 warehouseId）
	const warehouseMap = ref<Record<number, string>>({});
	const warehouseName = (id: number) => warehouseMap.value[id] ?? (id ? `仓库#${id}` : '-');

	const loadWarehouses = async () => {
		const res = await wmsWarehouseApi.getList();
		warehouseMap.value = Object.fromEntries((res.data?.result ?? []).map((x: any) => [x.id, x.name]));
	};

	onMounted(() => {
		handleQuery();
		loadWarehouses();
	});

	// 录入进度百分比
	const percent = (row: any) => (row.itemCount > 0 ? Math.round(((row.inputCount ?? 0) / row.itemCount) * 100) : 0);

	// 打开详情页弹框（明细接口由弹框自己按 id 拉取）
	const openDetail = (row: any) => detailRef.value?.openDialog(row);

	// 打开新增盘点弹窗
	const openAdd = () => {
		editTitle.value = '新增盘点';
		editRef.value?.openDialog();
	};

	// 开始盘点：待盘点 → 盘点中
	const start = async (row: any) => {
		if (!(await confirmAction(`确认开始盘点单【${row.orderNo}】?`))) return;
		await wmsCheckOrderApi.start(row.id);
		ElMessage.success('已开始盘点');
		handleQuery();
	};

	// 差异入账：盘盈盘亏写回库存，不可撤销
	const finish = async (row: any) => {
		if (!(await confirmAction(`确认对盘点单【${row.orderNo}】差异入账？确认后盘盈盘亏将写回库存，不可撤销！`))) return;
		await wmsCheckOrderApi.finish(row.id);
		ElMessage.success('差异已入账');
		handleQuery();
	};

	// 完成盘点：可随时结束；已录入实盘的行按差异写回库存并同步托盘装载明细，最后刷新库存台账，未录入的行保持不动
	const complete = async (row: any) => {
		if (!(await confirmAction(`确认完成盘点单【${row.orderNo}】？已录入的实盘数将按差异写入库存、同步托盘装载明细并刷新库存台账，未录入的物料行保持不动。`))) return;
		await wmsCheckOrderApi.complete(row.id);
		ElMessage.success('盘点单已完成');
		handleQuery();
	};

	// 取消盘点单（需填写原因）
	const cancel = async (row: any) => {
		const reason = await promptReason(`取消盘点单【${row.orderNo}】`);
		if (!reason) return;
		await wmsCheckOrderApi.cancel({ id: row.id, reason });
		ElMessage.success('已取消');
		handleQuery();
	};

	// 打开录入实盘弹窗（支持分批提交）
	const openInput = (row: any) => {
		inputRef.value?.openDialog(row);
	};

	// 删除盘点单：仅待盘点/已取消可删（后端同样校验），明细随单一起清理
	const del = async (row: any) => {
		if (!(await confirmDelete('删除盘点单', `确定删除盘点单【${row.orderNo} ${row.name}】？删除后不可恢复。`))) return;
		await wmsCheckOrderApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
