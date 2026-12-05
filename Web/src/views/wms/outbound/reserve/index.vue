<template>
	<div class="wms-container">
		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="预约单号" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="出库类型">
					<g-sys-dict v-model="queryParams.type" code="WmsOutboundTypeEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="收货方">
					<WmsRefSelect v-model="queryParams.merchantId" :api="wmsMerchantApi" placeholder="全部收货方" width="180px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsOutboundReserveStatusEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsOutboundReserve:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsOutboundReserve:add'">新增</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="预约单号" width="170" align="center" show-overflow-tooltip />
				<el-table-column label="出库类型" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.type" code="WmsOutboundTypeEnum" /></template>
				</el-table-column>
				<el-table-column prop="merchantName" label="收货方" min-width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="sourceOrderNo" label="关联单据号" width="150" align="center" show-overflow-tooltip />
				<el-table-column prop="address" label="收货地址" min-width="160" align="center" show-overflow-tooltip />
				<el-table-column prop="planTime" label="计划出库时间" width="160" align="center" show-overflow-tooltip />
				<el-table-column label="出库仓库" width="120" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.warehouse?.name ?? '-' }}</template>
				</el-table-column>
				<el-table-column label="优先级" width="80" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.priority" code="WmsPriorityEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsOutboundReserveStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
				<el-table-column label="操作" width="330" fixed="right" align="center">
					<template #default="scope">
						<!-- 查看明细：任意状态均可查看预约的详细物料 -->
						<el-button icon="ele-View" text type="primary" @click="openDetail(scope.row)">查看明细</el-button>
						<!-- 待审核：走审核/驳回，也可改单或删除 -->
						<template v-if="scope.row.status === 1">
							<el-button icon="ele-Check" text type="primary" @click="approve(scope.row)" v-auth="'wmsOutboundReserve:approve'">审核</el-button>
							<el-button icon="ele-Close" text type="warning" @click="reject(scope.row)" v-auth="'wmsOutboundReserve:reject'">驳回</el-button>
							<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsOutboundReserve:update'">编辑</el-button>
							<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsOutboundReserve:delete'">删除</el-button>
						</template>
						<!-- 已通过：开始出库，自动生成出库订单（状态=待审核） -->
						<template v-else-if="scope.row.status === 2">
							<el-button icon="ele-Truck" text type="success" @click="startOutbound(scope.row)" v-auth="'wmsOutboundReserve:startOutbound'">开始出库</el-button>
						</template>
						<!-- 已驳回：只能改单后重新提交或删除 -->
						<template v-else-if="scope.row.status === 3">
							<el-button icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsOutboundReserve:update'">编辑</el-button>
							<el-button icon="ele-Delete" text type="danger" @click="del(scope.row)" v-auth="'wmsOutboundReserve:delete'">删除</el-button>
						</template>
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
		<DetailReserve ref="detailRef" />
	</div>
</template>

<script lang="ts" setup name="wmsOutboundReserve">
	// ============================================================================
	// 出库预约（原型：出库管理 → 出库预约）
	// 业务流转：待审核 --审核通过--> 已通过 --开始出库--> 已转订单（自动生成出库订单）
	//          待审核 --驳回--> 已驳回（可编辑后重新走审核或删除）
	// 「开始出库」成功后由后端生成出库订单（订单状态=待审核），后续操作在出库订单页进行。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage, ElMessageBox } from 'element-plus';
	import { useRouter } from 'vue-router';
	import EditReserve from './component/editReserve.vue';
	import DetailReserve from './component/detailDialog.vue';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { useWmsTable, confirmDelete, confirmAction, promptReason } from '../../common/useWmsTable';
	import { wmsOutboundReserveApi, wmsMerchantApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsOutboundReserveApi.getPage(p));

	const router = useRouter();
	const editRef = ref();
	const editTitle = ref('');
	const detailRef = ref();

	// 查看预约明细：单头概要 + 预约的详细物料
	const openDetail = (row: any) => detailRef.value?.openDialog(row);

	onMounted(() => handleQuery());

	// 打开新增弹窗：给一个符合后端枚举默认值的初始对象（类型=销售出库、优先级=中、状态=待审核）
	const openAdd = () => {
		editTitle.value = '添加出库预约单';
		editRef.value?.openDialog({ status: 1, type: 1, priority: 2, details: [] });
	};

	// 打开编辑弹窗
	const openEdit = (row: any) => {
		editTitle.value = '编辑出库预约单';
		editRef.value?.openDialog(row);
	};

	// 审核通过：单据流转到「已通过」，可以开始出库
	const approve = async (row: any) => {
		if (!(await confirmAction(`确定审核通过出库预约单：【${row.orderNo}】?`))) return;
		await wmsOutboundReserveApi.approve(row.id);
		ElMessage.success('审核通过');
		handleQuery();
	};

	// 驳回：需要填写驳回原因
	const reject = async (row: any) => {
		const reason = await promptReason('驳回出库预约单', '请填写驳回原因');
		if (!reason) return;
		await wmsOutboundReserveApi.reject({ id: row.id, reason });
		ElMessage.success('驳回成功');
		handleQuery();
	};

	// 开始出库：后端自动生成出库订单（订单状态=待审核），本单流转到「已转订单」
	const startOutbound = async (row: any) => {
		if (!(await confirmAction(`确定对出库预约单【${row.orderNo}】开始出库？将自动生成出库订单`))) return;
		await wmsOutboundReserveApi.startOutbound(row.id);
		ElMessage.success('已生成出库订单');

		// 本单状态已变为「已转订单」：若此时仍按「已通过」筛选，重查会是空列表，先清掉该条件再查
		if (queryParams.status === 2) queryParams.status = undefined;
		await handleQuery();

		// 生成成功后给出跳转入口，方便直接去出库订单继续审核、加波次
		try {
			await ElMessageBox.confirm('已生成出库订单（状态=待审核），是否跳转到出库订单页面继续处理？', '提示', {
				confirmButtonText: '去查看',
				cancelButtonText: '留在当前页',
				type: 'success',
			});
			router.push('/wms/outbound/order');
		} catch {
			// 用户选择留在当前页，不处理
		}
	};

	// 删除
	const del = async (row: any) => {
		if (!(await confirmDelete('删除出库预约单', `确定删除出库预约单：【${row.orderNo}】?`))) return;
		await wmsOutboundReserveApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};
</script>
