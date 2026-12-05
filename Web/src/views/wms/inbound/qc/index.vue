<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="质检单号/入库单号" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsQcStatusEnum" render-as="select" clearable placeholder="全部" style="width: 150px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsQcOrder:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区（带展开明细：质检是「按行判合格」的作业，明细必须能直接看到） -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border @expand-change="onExpandChange">
				<el-table-column type="expand">
					<template #default="scope">
						<div style="padding: 10px 46px">
							<el-table :data="scope.row.details ?? []" size="small" border v-loading="scope.row.loadingDetails">
								<el-table-column prop="sku.code" label="物料编码" width="140" align="center" show-overflow-tooltip />
								<el-table-column prop="sku.name" label="物料名称" min-width="160" align="center" show-overflow-tooltip />
								<el-table-column prop="batchNo" label="批次号" width="140" align="center" show-overflow-tooltip />
								<el-table-column prop="sendQty" label="送检数量" width="100" align="center" />
								<el-table-column prop="passQty" label="合格数量" width="100" align="center" />
								<el-table-column prop="failQty" label="不合格数量" width="110" align="center" />
							</el-table>
						</div>
					</template>
				</el-table-column>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="质检单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="inboundOrderNo" label="入库单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column label="仓库" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ getWarehouseName(scope.row) }}</template>
				</el-table-column>
				<el-table-column prop="inspectorUserName" label="质检员" width="90" align="center" show-overflow-tooltip />
				<el-table-column label="质检结果" width="100" align="center">
					<!-- 未提交结果时为空，显示占位符 -->
					<template #default="scope">
						<g-sys-dict v-if="scope.row.result" v-model="scope.row.result" code="WmsQcResultEnum" />
						<span v-else>-</span>
					</template>
				</el-table-column>
				<el-table-column label="不合格处理方式" width="130" align="center">
					<template #default="scope">
						<g-sys-dict v-if="scope.row.defectHandle" v-model="scope.row.defectHandle" code="WmsDefectHandleEnum" />
						<span v-else>-</span>
					</template>
				</el-table-column>
				<el-table-column label="状态" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsQcStatusEnum" /></template>
				</el-table-column>
				<el-table-column label="质检时间" width="150" align="center">
					<template #default="scope">{{ fmtTime(scope.row.qcTime) }}</template>
				</el-table-column>
				<!-- 操作列：按钮按状态显示，与后端状态机一一对应 -->
				<el-table-column label="操作" width="320" fixed="right" align="center">
					<template #default="scope">
						<!-- 详细：所有状态都可读，打开只读详情弹窗查看单头 + 质检明细 -->
						<el-button icon="ele-View" text type="info" @click="openDetail(scope.row)" v-auth="'wmsQcOrder:page'">详细</el-button>
						<!-- 待质检：分配质检员 → 开始质检；也可取消本单 -->
						<template v-if="scope.row.status === 1">
							<el-button icon="ele-User" text type="primary" @click="openAssign(scope.row)" v-auth="'wmsQcOrder:assign'">分配</el-button>
							<el-button icon="ele-VideoPlay" text type="success" @click="start(scope.row)" v-auth="'wmsQcOrder:start'">开始质检</el-button>
							<el-button icon="ele-Close" text type="danger" @click="cancelQc(scope.row)" v-auth="'wmsQcOrder:cancel'">取消</el-button>
						</template>
						<!-- 质检中：逐行录入合格/不合格数量提交 -->
						<template v-else-if="scope.row.status === 2">
							<el-button icon="ele-Check" text type="success" @click="openSubmit(scope.row)" v-auth="'wmsQcOrder:submit'">提交质检</el-button>
						</template>
						<!-- 已合格/已不合格/已取消：只读 -->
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

		<QcSubmitDialog ref="submitRef" title="提交质检" @handle-query="handleQuery" />
		<QcDetailDialog ref="detailRef" />

		<!-- 分配质检员：复用通用人员下拉，默认当前登录用户、可手选；选中自动回填姓名 -->
		<el-dialog v-model="assignState.isShowDialog" draggable :close-on-click-modal="false" width="420px">
			<template #header>
				<div style="color: #fff">
					<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-User /> </el-icon>
					<span> 分配质检员 </span>
				</div>
			</template>
			<el-form :model="assignState" label-width="90px">
				<el-form-item label="质检单号">
					<el-input :model-value="assignState.orderNo" disabled />
				</el-form-item>
				<el-form-item label="质检员">
					<WmsUserSelect
						v-model="assignState.userId"
						v-model:name="assignState.userName"
						placeholder="选择质检员（默认当前登录用户）"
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

<script lang="ts" setup name="wmsQcOrder">
	// ============================================================================
	// 质检管理（原型：入库管理 → 质检管理）
	// 单据流转：入库单完成收货时自动生成质检单 → 待质检 --分配质检员--> 质检中
	//           --提交质检结果--> 已合格 / 已不合格
	// 上下游：合格数量由后端自动生成「上架任务」；不合格数量按处理方式冻结在暂存位等待处置。
	// ============================================================================
	import { onMounted, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import QcSubmitDialog from './component/qcSubmitDialog.vue';
	import QcDetailDialog from './component/qcDetailDialog.vue';
	import { useWmsTable, confirmAction } from '../../common/useWmsTable';
	import WmsUserSelect from '../../common/wmsUserSelect.vue';
	import { useWmsCurrentUser } from '../../common/wmsCurrentUser';
	import { wmsQcOrderApi, wmsWarehouseApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsQcOrderApi.getPage(p));

	const submitRef = ref();
	const detailRef = ref();

	// 打开只读详情：所有状态都能查看单头 + 逐行质检明细
	const openDetail = (row: any) => detailRef.value?.openDialog(row);

	// 分配质检员弹窗状态（人员来自通用下拉，Id 保留字符串避免雪花Id丢精度）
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

	// 仓库列：优先取导航属性 warehouse.name，取不到用本地映射兜底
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

	// 展开行：分页接口不带质检明细，首次展开时再拉详情（已展开过的行直接复用缓存）
	const onExpandChange = async (row: any) => {
		if (row.details || row.loadingDetails) return;
		row.loadingDetails = true;
		try {
			const res = await wmsQcOrderApi.getDetail(row.id);
			row.details = res.data?.result?.details ?? [];
		} finally {
			row.loadingDetails = false;
		}
	};

	// 打开分配弹窗：已有质检员则回显便于换人，否则默认当前登录用户（仍可在下拉中改选）
	const openAssign = (row: any) => {
		assignState.id = row.id;
		assignState.orderNo = row.orderNo;
		assignState.userId = String(row.inspectorUserId ?? currentUser.id ?? '');
		assignState.userName = row.inspectorUserName || currentUser.name || '';
		assignState.isShowDialog = true;
	};

	const submitAssign = async () => {
		if (!assignState.userId) return ElMessage.warning('请选择质检员');
		await wmsQcOrderApi.assign({ id: assignState.id, userId: assignState.userId, userName: assignState.userName.trim() });
		assignState.isShowDialog = false;
		ElMessage.success('分配成功');
		handleQuery();
	};

	// 开始质检：待质检 → 质检中
	const start = async (row: any) => {
		if (!(await confirmAction(`确定开始质检【${row.orderNo}】?`))) return;
		await wmsQcOrderApi.start(row.id);
		ElMessage.success('已开始质检');
		handleQuery();
	};

	// 打开提交质检弹窗（弹窗内加载明细并逐行录入合格/不合格数量）
	const openSubmit = (row: any) => submitRef.value?.openDialog(row);

	// 取消质检单（后端限制：仅待质检状态可取消）
	const cancelQc = async (row: any) => {
		if (!(await confirmAction(`确定取消质检单【${row.orderNo}】?`))) return;
		await wmsQcOrderApi.cancel({ id: row.id });
		ElMessage.success('已取消');
		handleQuery();
	};
</script>
