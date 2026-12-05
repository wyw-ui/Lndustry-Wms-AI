<template>
	<div class="wms-container">
		<!-- 说明区：整托移动 + 审核后生成设备任务 -->
		<el-card shadow="hover" class="card-tight">
			<el-alert
				title="移库单为「整托移动」＝移动托盘，不改库存：选择源库位与目标库位即创建；托盘有装载内容时才同步库存位置，空托盘只搬托盘。创建后为「待审核」，审核通过才生成设备任务（待执行），设备完成后回写已完成。"
				type="info"
				:closable="false"
				show-icon
			/>
		</el-card>

		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight" style="margin-top: 5px">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="移库单号" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" placeholder="全部" style="width: 180px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="状态">
					<g-sys-dict v-model="queryParams.status" code="WmsMovementStatusEnum" render-as="select" clearable placeholder="全部" style="width: 160px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsMoveOrder:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button type="primary" icon="ele-Plus" @click="openAdd" v-auth="'wmsMoveOrder:add'">新增移库</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="orderNo" label="移库单号" width="180" align="center" show-overflow-tooltip />
				<el-table-column label="仓库" min-width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ warehouseName(scope.row.warehouseId) }}</template>
				</el-table-column>
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsMovementStatusEnum" /></template>
				</el-table-column>
				<el-table-column prop="remark" label="操作说明" min-width="150" align="center" show-overflow-tooltip />
				<el-table-column prop="createUserName" label="创建人" width="90" align="center" show-overflow-tooltip />
				<el-table-column label="创建时间" width="160" align="center">
					<template #default="scope">{{ formatDateString(scope.row.createTime) }}</template>
				</el-table-column>
				<el-table-column label="操作" width="250" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-View" text type="primary" @click="openDetail(scope.row)" v-auth="'wmsMoveOrder:page'">详情</el-button>
						<!-- 审核：待审核(2) → 生成移库设备任务（待执行），审核本身不移动货物 -->
						<el-button v-if="scope.row.status === 2" icon="ele-Check" text type="success" @click="handleAudit(scope.row)" v-auth="'wmsMoveOrder:audit'">审核</el-button>
						<el-button v-if="scope.row.status === 2" icon="ele-Edit" text type="primary" @click="openEdit(scope.row)" v-auth="'wmsMoveOrder:update'">编辑</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="handleDelete(scope.row)" v-auth="'wmsMoveOrder:delete'">删除</el-button>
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

		<!-- 新增移库单弹窗（固定移库类型） -->
		<EditMoveDialog ref="editRef" :title="editTitle" @handle-query="handleQuery" />

		<!-- 编辑弹窗：单据不改库存，明细不可改，仅开放操作说明 -->
		<el-dialog v-model="editVisible" title="编辑移库单" draggable :close-on-click-modal="false" width="500px">
			<el-form :model="editForm" label-width="80px">
				<el-form-item label="操作说明">
					<el-input v-model="editForm.remark" type="textarea" :rows="3" placeholder="操作说明" clearable />
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="editVisible = false">取 消</el-button>
				<el-button type="primary" @click="submitEdit" v-auth="'wmsMoveOrder:update'">确 定</el-button>
			</template>
		</el-dialog>

		<!-- 详情弹窗：单头 + 移库明细（规格名称、源/目标库位名称由后端详情接口带回） -->
		<el-dialog v-model="detailVisible" title="移库单详情" draggable :close-on-click-modal="false" width="1100px">
			<el-descriptions :column="3" border size="small" v-loading="detailLoading">
				<el-descriptions-item label="移库单号">{{ detail.orderNo }}</el-descriptions-item>
				<el-descriptions-item label="状态"><g-sys-dict v-model="detail.status" code="WmsMovementStatusEnum" /></el-descriptions-item>
				<el-descriptions-item label="仓库">{{ warehouseName(detail.warehouseId) }}</el-descriptions-item>
				<el-descriptions-item label="创建人">{{ detail.createUserName }}</el-descriptions-item>
				<el-descriptions-item label="创建时间">{{ formatDateString(detail.createTime) }}</el-descriptions-item>
				<el-descriptions-item label="操作说明">{{ detail.remark || '-' }}</el-descriptions-item>
			</el-descriptions>

			<el-table :data="detail.details ?? []" border size="small" style="margin-top: 10px">
				<el-table-column type="index" label="序号" width="55" align="center" />
				<!-- 空托盘移库：明细只有 1 行占位（SkuId=0，只记容器编码），物料列显示「空托盘」而不是空白 -->
				<el-table-column label="物料编码" width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.skuId ? scope.row.sku?.code || '-' : '空托盘' }}</template>
				</el-table-column>
				<el-table-column label="物料名称" min-width="130" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.skuId ? scope.row.sku?.name || '-' : '（无装载内容）' }}</template>
				</el-table-column>
				<el-table-column label="规格名称" min-width="110" align="center" show-overflow-tooltip>
					<template #default="scope">{{ scope.row.sku?.spec || '-' }}</template>
				</el-table-column>
				<el-table-column prop="batchNo" label="批次号" width="110" align="center" show-overflow-tooltip />
				<!-- 容器编码：整托移库时由后端按装载明细快照写入，便于现场核对托盘 -->
				<el-table-column prop="containerCode" label="容器编码" width="120" align="center" show-overflow-tooltip />
				<el-table-column label="源库位" min-width="150" align="center" show-overflow-tooltip>
					<template #default="scope">{{ fmtLocation(scope.row.location, scope.row.locationId) }}</template>
				</el-table-column>
				<el-table-column label="目标库位" min-width="150" align="center" show-overflow-tooltip>
					<template #default="scope">{{ fmtLocation(scope.row.targetLocation, scope.row.targetLocationId) }}</template>
				</el-table-column>
				<el-table-column prop="qty" label="数量" width="90" align="center" />
				<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
			</el-table>
		</el-dialog>
	</div>
</template>

<script lang="ts" setup name="wmsMoveOrder">
	// ============================================================================
	// 移库单（出库目录，对应 wms_movement_order / wms_movement_order_detail 中 type=移库 的单据）
	// 接口复用库存操作单服务 /api/wmsMovement：本页查询固定 type=1，只呈现移库类单据；
	// 【托盘移动】移库单只描述「源库位 → 目标库位」的托盘移动，不改库存总量：待审核 → 审核生成设备任务（待执行）
	//   → 设备完成后托盘跟随，托盘上有装载内容时才同步装载行位置/流水；因此编辑仅开放操作说明、删除为软删除。
	// 详情的「规格名称 / 源库位 / 目标库位名称」由后端 GetDetail 经明细导航属性带回，前端不再自建 Id→名称映射。
	// ============================================================================
	import { onMounted, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import EditMoveDialog from './component/editMoveDialog.vue';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import { useWmsTable, confirmDelete, confirmAction } from '../../common/useWmsTable';
	import { formatDateString } from '/@/utils/formatTime';
	import { wmsMovementApi, wmsWarehouseApi } from '/@/api/wms';

	// 明细数量：空托盘移库是 1 行占位（SkuId=0/Qty=0），表格照常展示，物料列标注「空托盘」

	// 列表通用逻辑；fetch 包装一层强制 type=1（移库），重置查询也不会丢掉类型条件
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange, handleFilterChange } =
		useWmsTable((p) => wmsMovementApi.getPage({ ...p, type: 1 }));

	// 单头里只有仓库 Id，提前建「Id → 名称」映射供列表/详情展示
	const warehouseMap = ref<Record<number, string>>({});
	const warehouseName = (id: number) => warehouseMap.value[id] ?? (id ? `仓库#${id}` : '-');

	// 库位展示：优先用详情带回的库位对象（编码 + 名称），历史数据无对象时退化为「库位#Id」
	const fmtLocation = (loc: any, id: number) => (loc ? `${loc.code}${loc.name ? ' ' + loc.name : ''}` : id ? `库位#${id}` : '-');

	const loadMaps = async () => {
		const w = await wmsWarehouseApi.getList();
		warehouseMap.value = Object.fromEntries((w.data?.result ?? []).map((x: any) => [x.id, x.name]));
	};

	onMounted(() => {
		handleQuery();
		loadMaps();
	});

	// ===== 新增 =====
	const editRef = ref();
	const editTitle = ref('');
	const openAdd = () => {
		editTitle.value = '新增移库单';
		editRef.value?.openDialog();
	};

	// ===== 审核（待审核 → 生成设备任务，单据转待执行） =====
	const handleAudit = async (row: any) => {
		if (!(await confirmAction(`确定审核移库单【${row.orderNo}】吗？审核通过将生成移库设备任务（待执行），审核本身不移动货物。`))) return;
		await wmsMovementApi.audit(row.id);
		ElMessage.success('审核通过，已生成移库设备任务（待执行）');
		handleQuery();
	};

	// ===== 编辑（仅操作说明：待审核单据可改说明，库存不随编辑变化） =====
	const editVisible = ref(false);
	// 保存整行快照：后端基类 Update 按「非 null 字段」更新，值类型字段（仓库/状态等）反序列化为 0 会被误刷，
	// 因此与框架其他编辑页一致——整行回传，只改允许改的字段（remark）
	const editForm = reactive<any>({});

	const openEdit = (row: any) => {
		Object.assign(editForm, JSON.parse(JSON.stringify(row)), { remark: row.remark });
		editVisible.value = true;
	};

	const submitEdit = async () => {
		await wmsMovementApi.update(editForm);
		editVisible.value = false;
		ElMessage.success('操作说明已更新');
		handleQuery();
	};

	// ===== 删除（软删除，库存不变） =====
	const handleDelete = async (row: any) => {
		const ok = await confirmDelete('删除移库单', `确定删除移库单【${row.orderNo}】吗？删除仅隐藏单据：待审核单无库存影响；已审核/已完成的单据已发生的库存变动不会回退。`);
		if (!ok) return;
		await wmsMovementApi.remove(row.id);
		ElMessage.success('删除成功');
		handleQuery();
	};

	// ===== 详情 =====
	const detailVisible = ref(false);
	const detailLoading = ref(false);
	const detail = ref<any>({});

	const openDetail = async (row: any) => {
		detailVisible.value = true;
		detailLoading.value = true;
		try {
			const res = await wmsMovementApi.getDetail(row.id);
			detail.value = res.data?.result ?? {};
		} finally {
			detailLoading.value = false;
		}
	};
</script>
