<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="入库单号/预约单号" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="入库类型">
					<g-sys-dict v-model="queryParams.type" code="WmsInboundTypeEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsInboundOrderStatusEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsInboundOrder:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsInboundOrder:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="入库单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="reserveNo" label="来源预约单号" width="160" align="center" show-overflow-tooltip />
				<el-table-column label="入库类型" width="110" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.type" code="WmsInboundTypeEnum" /></template>
				</el-table-column>
				<el-table-column prop="merchantName" label="来源方" min-width="120" align="center" show-overflow-tooltip />
				<el-table-column label="收货仓库" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ getWarehouseName(scope.row) }}</template>
				</el-table-column>
				<el-table-column prop="receiverUserName" label="收货员" width="90" align="center" show-overflow-tooltip />
				<el-table-column label="是否需质检" width="100" align="center">
					<template #default="scope">{{ scope.row.needQc ? '是' : '否' }}</template>
				</el-table-column>
				<el-table-column label="状态" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsInboundOrderStatusEnum" /></template>
				</el-table-column>
				<el-table-column label="开始收货时间" width="150" align="center">
					<template #default="scope">{{ fmtTime(scope.row.receiveTime) }}</template>
				</el-table-column>
				<el-table-column label="完成时间" width="150" align="center">
					<template #default="scope">{{ fmtTime(scope.row.finishTime) }}</template>
				</el-table-column>
				<!-- 操作列：按钮按状态显示，与后端状态机一一对应 -->
				<el-table-column label="操作" width="460" fixed="right" align="center">
					<template #default="scope">
						<!-- 详细：所有状态都可读，打开只读详情弹窗查看单头 + 明细 -->
						<el-button icon="ele-View" text type="info" @click="openDetail(scope.row)" v-auth="'wmsInboundOrder:page'">详细</el-button>
						<!-- 待收货（状态2「收货中」为遗留状态，后端不再写入，保留兼容历史数据） -->
						<template v-if="scope.row.status === 1 || scope.row.status === 2">
							<el-button icon="ele-User" text type="primary" @click="openAssign(scope.row)" v-auth="'wmsInboundOrder:assign'">分配</el-button>
							<el-button icon="ele-Box" text type="success" @click="openReceive(scope.row)" v-auth="'wmsInboundOrder:receive'">提交收货</el-button>
							<el-button v-if="scope.row.status === 1" icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsInboundOrder:update'">
								编辑
							</el-button>
							<el-button v-if="scope.row.status === 1" icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsInboundOrder:delete'">
								删除
							</el-button>
							<el-button icon="ele-Close" text type="danger" @click="cancelOrder(scope.row)" v-auth="'wmsInboundOrder:cancel'">取消</el-button>
						</template>
						<!-- 待质检/待上架：货已入暂存位，只能整单取消 -->
						<template v-else-if="scope.row.status === 3 || scope.row.status === 4">
							<el-button icon="ele-Close" text type="danger" @click="cancelOrder(scope.row)" v-auth="'wmsInboundOrder:cancel'">取消</el-button>
						</template>
						<!-- 已完成/已取消：只读 -->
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

		<EditOrder ref="editRef" :title="editTitle" @handle-query="handleQuery" />
		<ReceiveDialog ref="receiveRef" title="提交收货" @handle-query="handleQuery" />
		<DetailDialog ref="detailRef" />

		<!-- 分配收货员：复用通用人员下拉，默认当前登录用户、可手选；选中自动回填姓名 -->
		<el-dialog v-model="assignState.isShowDialog" draggable :close-on-click-modal="false" width="420px">
			<template #header>
				<div style="color: #fff">
					<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-User /> </el-icon>
					<span> 分配收货员 </span>
				</div>
			</template>
			<el-form :model="assignState" label-width="90px">
				<el-form-item label="入库单号">
					<el-input :model-value="assignState.orderNo" disabled />
				</el-form-item>
				<el-form-item label="收货员">
					<WmsUserSelect
						v-model="assignState.userId"
						v-model:name="assignState.userName"
						placeholder="选择收货员（默认当前登录用户）"
					/>
				</el-form-item>
			</el-form>
			<template #footer>
				<span class="dialog-footer">
					<el-button @click="assignState.isShowDialog = false">取 消</el-button>
					<el-button type="primary" @click="submitAssign">确 定</el-button>
				</span>
			</template>
		</el-dialog>
	</div>
</template>

<script lang="ts" setup name="wmsInboundOrder">
	// ============================================================================
	// 入库单（原型：入库管理 → 入库单）
	// 单据流转：待收货 --提交收货--> 待质检(需质检) / 待上架(免检)
	//           待质检 --质检合格--> 待上架 --上架策略分配--> 上架中 --确认上架--> 已完成
	// 入库单由「入库预约」审核通过后自动生成，也可在本页手工新增（无预约直接到货场景）。
	// 提交收货不校验库位：只入账 + 按 NeedQc 建质检单或上架任务；目标库位由「上架任务 → 上架策略」推荐。
	// ============================================================================
	import { onMounted, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditOrder from './component/editOrder.vue';
	import ReceiveDialog from './component/receiveDialog.vue';
	import DetailDialog from './component/detailDialog.vue';
	import { useWmsTable, confirmDelete, confirmAction } from '../../common/useWmsTable';
	import WmsUserSelect from '../../common/wmsUserSelect.vue';
	import { useWmsCurrentUser } from '../../common/wmsCurrentUser';
	import { wmsInboundOrderApi, wmsWarehouseApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsInboundOrderApi.getPage(p));

	const editRef = ref();
	const editTitle = ref('');
	const receiveRef = ref();
	const detailRef = ref();

	// 分配收货员弹窗状态（人员来自通用下拉，Id 保留字符串避免雪花Id丢精度）
	const assignState = reactive({
		isShowDialog: false,
		id: 0 as number | string,
		orderNo: '',
		userId: '',
		userName: '',
	});
	const currentUser = useWmsCurrentUser();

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

	// 打开新增弹窗：手工建单场景，默认免检；明细为空，由「选择物料」弹窗添加，不预置空白行
	const openAdd = () => {
		editTitle.value = '添加入库单';
		editRef.value?.openDialog({ type: 1, needQc: false, details: [] });
	};

	// 打开编辑弹窗（后端仅允许「待收货」状态编辑）
	const openEdit = (row: any) => {
		editTitle.value = '编辑入库单';
		editRef.value?.openDialog(row);
	};

	// 打开提交收货弹窗（弹窗内部会加载详情并逐行录入实收数量）
	const openReceive = (row: any) => receiveRef.value?.openDialog(row);

	// 打开只读详情：所有状态都能查看单头 + 明细
	const openDetail = (row: any) => detailRef.value?.openDialog(row);

	// 打开分配弹窗：已有收货员则回显便于换人，否则默认当前登录用户（仍可在下拉中改选）
	const openAssign = (row: any) => {
		assignState.id = row.id;
		assignState.orderNo = row.orderNo;
		assignState.userId = String(row.receiverUserId ?? currentUser.id ?? '');
		assignState.userName = row.receiverUserName || currentUser.name || '';
		assignState.isShowDialog = true;
	};

	const submitAssign = async () => {
		if (!assignState.userId) return ElMessage.warning('请选择收货员');
		await wmsInboundOrderApi.assign({ id: assignState.id, userId: assignState.userId, userName: assignState.userName.trim() });
		assignState.isShowDialog = false;
		ElMessage.success('分配成功');
		handleQuery();
	};

	// 删除
	const del = async (row: any) => {
		if (!(await confirmDelete('删除入库单', `确定删除入库单：【${row.orderNo}】?`))) return;
		await wmsInboundOrderApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};

	// 取消入库单（后端允许：待收货 1 / 待质检 3 / 待上架 4；状态 4 同时终止在途上架任务）
	const cancelOrder = async (row: any) => {
		if (!(await confirmAction(`确定取消入库单【${row.orderNo}】? 取消后本单不再继续收货`))) return;
		await wmsInboundOrderApi.cancel({ id: row.id });
		ElMessage.success('已取消');
		handleQuery();
	};
</script>
