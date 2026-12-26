<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="复核单号/出库订单号" clearable @keyup.enter="handleQuery" style="width: 220px" />
				</el-form-item>
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" placeholder="全部仓库" width="170px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsRecheckStatusEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsRecheckOrder:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="复核单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column prop="outboundOrderNo" label="出库订单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column label="仓库" width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column prop="checkerUserName" label="复核员" width="100" align="center" show-overflow-tooltip />
				<el-table-column prop="packageCount" label="包裹数量" width="90" align="center" />
				<el-table-column prop="totalWeight" label="总重量" width="100" align="center" />
				<el-table-column prop="expressType" label="物流方式" width="110" align="center" show-overflow-tooltip />
				<el-table-column prop="expressNo" label="物流单号" width="150" align="center" show-overflow-tooltip />
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsRecheckStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="shipTime" label="出库时间" width="160" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="400" fixed="right" align="center">
					<template #default="scope">
						<!-- 查看明细：任意状态均可查看复核单完整数据（单头/打包/关联订单/出库明细） -->
						<el-button icon="ele-View" text type="primary" @click="openDetailInfo(scope.row)">查看明细</el-button>
						<!-- 待复核：分配复核员后开始复核 -->
						<template v-if="scope.row.status === 1">
							<el-button icon="ele-User" text type="primary" @click="openAssign(scope.row)" v-auth="'wmsRecheckOrder:assign'">分配复核员</el-button>
							<el-button icon="ele-VideoPlay" text type="success" @click="start(scope.row)" v-auth="'wmsRecheckOrder:start'">开始复核</el-button>
						</template>
						<!-- 复核中：录入打包信息；确认出库前先打开明细抽屉人工核对 -->
						<template v-else-if="scope.row.status === 2">
							<el-button icon="ele-Box" text type="primary" @click="openPackage(scope.row)" v-auth="'wmsRecheckOrder:savePackage'">录入打包</el-button>
							<el-button icon="ele-Truck" text type="success" @click="openDetail(scope.row)" v-auth="'wmsRecheckOrder:ship'">确认出库</el-button>
						</template>
						<!-- 取消复核：货损/货不对版时的退出通道，订单退回拣货中可重新确认拣货 -->
						<el-button
							v-if="scope.row.status === 1 || scope.row.status === 2"
							icon="ele-Close"
							text
							type="danger"
							@click="cancelRecheck(scope.row)"
							v-auth="'wmsRecheckOrder:cancel'"
							>取消复核</el-button
						>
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

		<!-- 分配复核员：复用通用人员下拉，默认当前登录用户、可手选；选中自动回填姓名 -->
		<el-dialog v-model="assignState.isShowDialog" draggable :close-on-click-modal="false" width="480px">
			<template #header>
				<div style="color: #fff">
					<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-User /> </el-icon>
					<span> 分配复核员 </span>
				</div>
			</template>
			<el-form :model="assignState.ruleForm" ref="assignFormRef" label-width="auto">
				<el-form-item label="复核单号">
					<span style="line-height: 32px">{{ assignState.ruleForm.orderNo ?? '-' }}</span>
				</el-form-item>
				<el-form-item label="复核员" prop="userId" :rules="[{ required: true, message: '请选择复核员', trigger: 'change' }]">
					<WmsUserSelect
						v-model="assignState.ruleForm.userId"
						v-model:name="assignState.ruleForm.userName"
						placeholder="选择复核员（默认当前登录用户）"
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

		<!-- 录入打包信息 -->
		<PackageDialog ref="packageRef" @handle-query="handleQuery" />
		<!-- 查看明细弹框（只读，任意状态可用；与「确认出库」核对抽屉分开） -->
		<RecheckDetailDialog ref="detailInfoRef" />
		<!-- 明细核对抽屉（含「确认正式出库」） -->
		<RecheckDetailDrawer ref="detailRef" @handle-query="handleQuery" />
	</div>
</template>

<script lang="ts" setup name="wmsRecheckOrder">
	// ============================================================================
	// 复核包装（原型：出库管理 → 复核包装）
	// 业务流转：待复核 --开始复核--> 复核中 --录入打包信息--> 复核中 --确认正式出库--> 已出库
	// 复核单由拣货任务完成后人工「确认生成复核包装」创建（一任务一单，库存此时已扣减）；
	// 本页只做核对与单据闭环，不再扣库存。
	// 「确认出库」前必须先打开明细抽屉，人工核对出库订单明细后再点抽屉里的「确认正式出库」。
	// 列表任意状态均可点「查看明细」弹框只读查看完整数据；与状态流转按钮互不干扰。
	// ============================================================================
	import { onMounted, reactive, ref } from 'vue';
	import { ElMessage, ElMessageBox } from 'element-plus';
	import PackageDialog from './component/packageDialog.vue';
	import RecheckDetailDialog from './component/recheckDetailDialog.vue';
	import RecheckDetailDrawer from './component/recheckDetailDrawer.vue';
	import { useWmsTable, confirmAction } from '../../common/useWmsTable';
	import WmsUserSelect from '../../common/wmsUserSelect.vue';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { useWmsCurrentUser } from '../../common/wmsCurrentUser';
	import { wmsRecheckOrderApi, wmsWarehouseApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsRecheckOrderApi.getPage(p));

	const packageRef = ref();
	const detailInfoRef = ref();
	const detailRef = ref();
	const assignFormRef = ref();

	// 分配复核员弹窗状态（交互简单，直接放在本页，不单独建组件）
	const assignState = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
	});
	const currentUser = useWmsCurrentUser();

	onMounted(() => handleQuery());

	// 打开分配弹窗：已有复核员则回显便于换人，否则默认当前登录用户（仍可在下拉中改选）
	const openAssign = (row: any) => {
		assignState.ruleForm = {
			id: row.id,
			orderNo: row.orderNo,
			userId: String(row.checkerUserId ?? currentUser.id ?? ''),
			userName: row.checkerUserName || currentUser.name || '',
		};
		assignState.isShowDialog = true;
		assignFormRef.value?.clearValidate();
	};

	// 提交分配
	const submitAssign = () => {
		assignFormRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			await wmsRecheckOrderApi.assign({ id: assignState.ruleForm.id, userId: assignState.ruleForm.userId, userName: assignState.ruleForm.userName });

			assignState.isShowDialog = false;
			ElMessage.success('分配成功');
			handleQuery();
		});
	};

	// 开始复核：状态流转到「复核中」
	const start = async (row: any) => {
		if (!(await confirmAction(`确定开始复核复核单：【${row.orderNo}】?`))) return;
		await wmsRecheckOrderApi.start(row.id);
		ElMessage.success('已开始复核');
		handleQuery();
	};

	// 取消复核：货损/货不对版时的退出通道。
	// 订单退回「拣货中」，之后可在拣货任务里重新「确认生成复核包装」；库存不动（实物与账面早已扣过）。
	const cancelRecheck = async (row: any) => {
		let reason: string;
		try {
			const { value } = await ElMessageBox.prompt('请填写取消原因（订单将退回拣货中，可重新确认拣货生成复核单）', '取消复核', {
				inputPattern: /\S+/,
				inputErrorMessage: '请填写取消原因',
				confirmButtonText: '确认取消',
				cancelButtonText: '返回',
			});
			reason = value;
		} catch {
			return; // 用户放弃
		}

		await wmsRecheckOrderApi.cancel({ id: row.id, reason });
		ElMessage.success('已取消复核');
		handleQuery();
	};

	// 打开录入打包弹窗
	const openPackage = (row: any) => {
		packageRef.value?.openDialog(row);
	};

	// 查看明细：只读弹框，任意状态可用
	const openDetailInfo = (row: any) => {
		detailInfoRef.value?.openDialog(row);
	};

	// 打开明细核对抽屉（确认出库的前置动作）
	const openDetail = (row: any) => {
		detailRef.value?.openDrawer(row);
	};
</script>
