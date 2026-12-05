<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="预约单号" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="入库类型">
					<g-sys-dict v-model="queryParams.type" code="WmsInboundTypeEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="来源方">
					<WmsRefSelect v-model="queryParams.merchantId" :api="wmsMerchantApi" placeholder="全部来源方" width="170px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsInboundReserveStatusEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsInboundReserve:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsInboundReserve:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="预约单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column label="入库类型" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.type" code="WmsInboundTypeEnum" /></template>
				</el-table-column>
				<el-table-column prop="merchantName" label="来源方" width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="sourceOrderNo" label="关联单据号" width="150" align="center" show-overflow-tooltip />
				<el-table-column label="预计到货时间" width="150" align="center">
					<template #default="scope">{{ fmtTime(scope.row.expectTime) }}</template>
				</el-table-column>
				<el-table-column label="收货仓库" width="140" align="center" show-overflow-tooltip>
					<template #default="scope">{{ getWarehouseName(scope.row) }}</template>
				</el-table-column>
				<el-table-column label="优先级" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.priority" code="WmsPriorityEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsInboundReserveStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="140" align="center" show-overflow-tooltip />
				<!-- 操作列：按钮按状态显示，与后端状态机一一对应 -->
				<el-table-column label="操作" width="330" fixed="right" align="center">
					<template #default="scope">
						<!-- 待审核：审核 / 驳回（填原因），同时允许改单、删单 -->
						<template v-if="scope.row.status === 1">
							<el-button icon="ele-Check" text type="primary" @click="approve(scope.row)" v-auth="'wmsInboundReserve:approve'">审核</el-button>
							<el-button icon="ele-Close" text type="warning" @click="reject(scope.row)" v-auth="'wmsInboundReserve:reject'">驳回</el-button>
							<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsInboundReserve:update'">编辑</el-button>
							<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsInboundReserve:delete'">删除</el-button>
						</template>
						<!-- 已通过：开始入库，后端据预约明细自动生成入库单 -->
						<template v-else-if="scope.row.status === 2">
							<el-button icon="ele-Download" text type="success" @click="startInbound(scope.row)" v-auth="'wmsInboundReserve:startInbound'">开始入库</el-button>
						</template>
						<!-- 已驳回：退回修改，可继续编辑或删除 -->
						<template v-else-if="scope.row.status === 3">
							<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsInboundReserve:update'">编辑</el-button>
							<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsInboundReserve:delete'">删除</el-button>
						</template>
						<!-- 已转入库单 / 已取消：只读，无操作按钮 -->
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

		<EditReserve ref="editRef" :title="editTitle" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsInboundReserve">
	// ============================================================================
	// 入库预约（原型：入库管理 → 入库预约）
	// 单据流转：新增(待审核) --审核通过--> 已通过 --开始入库--> 已转入库单（自动生成入库单）
	//                              |--驳回--> 已驳回（可编辑后再走一轮审核）
	// 状态流转全部集中在后端状态机，本页只按状态码决定「这一行能点哪些按钮」。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage, ElMessageBox } from 'element-plus';
	import { useRouter } from 'vue-router';
	import EditReserve from './component/editReserve.vue';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { useWmsTable, confirmDelete, confirmAction, promptReason } from '../../common/useWmsTable';
	import { wmsInboundReserveApi, wmsMerchantApi, wmsWarehouseApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsInboundReserveApi.getPage(p));

	const router = useRouter();
	const editRef = ref();
	const editTitle = ref('');

	// 仓库名称映射：分页接口不带 Warehouse 导航属性，本地拉一次仓库列表兜底
	const warehouseMap = ref<Record<string, any>>({});

	// 后端时间统一序列化为 yyyy-MM-dd HH:mm:ss，列表展示到分钟即可
	const fmtTime = (val?: string) => (val ? val.substring(0, 16) : '-');

	// 收货仓库：优先取导航属性 warehouse.name，取不到用本地映射兜底
	const getWarehouseName = (row: any) => row.warehouse?.name || warehouseMap.value[row.warehouseId] || '-';

	const loadWarehouses = async () => {
		const res = await wmsWarehouseApi.getList();
		const list = res.data?.result?.items ?? res.data?.result ?? [];
		warehouseMap.value = Object.fromEntries(list.map((w: any) => [w.id, w.name]));
	};

	onMounted(() => {
		handleQuery();
		loadWarehouses();
	});

	// 打开新增弹窗：只给符合后端枚举默认值的初始对象（明细为空，由「选择物料」弹窗添加，不预置空白行）
	const openAdd = () => {
		editTitle.value = '添加入库预约';
		editRef.value?.openDialog({ type: 1, priority: 2, details: [] });
	};

	// 打开编辑弹窗
	const openEdit = (row: any) => {
		editTitle.value = '编辑入库预约';
		editRef.value?.openDialog(row);
	};

	// 删除
	const del = async (row: any) => {
		if (!(await confirmDelete('删除入库预约', `确定删除入库预约单：【${row.orderNo}】?`))) return;
		await wmsInboundReserveApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};

	// 审核通过：待审核 → 已通过（通过后才能「开始入库」）
	const approve = async (row: any) => {
		if (!(await confirmAction(`确定审核通过入库预约单【${row.orderNo}】?`))) return;
		await wmsInboundReserveApi.approve(row.id);
		ElMessage.success('审核通过');
		handleQuery();
	};

	// 驳回：待审核 → 已驳回，原因会写回单据（CancelReason 字段）
	const reject = async (row: any) => {
		const reason = await promptReason(`驳回入库预约单【${row.orderNo}】`, '请填写驳回原因');
		if (!reason) return;
		await wmsInboundReserveApi.reject({ id: row.id, reason });
		ElMessage.success('驳回成功');
		handleQuery();
	};

	// 开始入库：已通过 → 已转入库单，后端同步生成入库单（预约明细平移为入库单明细）
	const startInbound = async (row: any) => {
		if (!(await confirmAction(`确定对预约单【${row.orderNo}】开始入库？将根据预约明细自动生成入库单`))) return;
		await wmsInboundReserveApi.startInbound(row.id);

		// 本单状态已变为「已转入库单」：若此时仍按「已通过」筛选，重查会是空列表，先清掉该条件再查
		if (queryParams.status === 2) queryParams.status = undefined;
		await handleQuery();

		// 生成成功后给出跳转入口，方便直接去入库单继续收货
		try {
			await ElMessageBox.confirm('已生成入库单，是否跳转到入库单页面继续收货？', '提示', {
				confirmButtonText: '去查看',
				cancelButtonText: '留在当前页',
				type: 'success',
			});
			router.push('/wms/inbound/order');
		} catch {
			// 用户选择留在当前页，不处理
		}
	};
</script>
