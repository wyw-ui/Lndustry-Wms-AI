<template>
	<div class="wms-container">
		<!-- 库存统计卡片区：挂载/切换仓库时调 summary 接口，三个数字都是按仓库汇总的口径 -->
		<el-row :gutter="10" v-auth="'wmsInventory:summary'">
			<el-col :xs="24" :sm="8" :md="8" :lg="8" :xl="8">
				<el-card shadow="hover" class="card-tight">
					<div class="stat-item">
						<span class="stat-label">库存总数</span>
						<span class="stat-value">{{ summary.totalQty }}</span>
					</div>
				</el-card>
			</el-col>
			<el-col :xs="24" :sm="8" :md="8" :lg="8" :xl="8">
				<el-card shadow="hover" class="card-tight">
					<div class="stat-item">
						<span class="stat-label">可用数量</span>
						<span class="stat-value is-success">{{ summary.availableQty }}</span>
					</div>
				</el-card>
			</el-col>
			<el-col :xs="24" :sm="8" :md="8" :lg="8" :xl="8">
				<el-card shadow="hover" class="card-tight">
					<div class="stat-item">
						<span class="stat-label">冻结数量</span>
						<span class="stat-value is-warning">{{ summary.frozenQty }}</span>
					</div>
				</el-card>
			</el-col>
		</el-row>

		<!-- 查询区 -->
		<el-card shadow="hover" class="card-tight" style="margin-top: 5px">
			<el-form :inline="true">
				<el-form-item label="关键字">
					<el-input v-model="queryParams.keyword" placeholder="物料编码/名称" clearable @keyup.enter="handleQuery" style="width: 200px" />
				</el-form-item>
				<el-form-item label="仓库">
					<WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" placeholder="全部仓库" width="180px" @change="onWarehouseChange" />
				</el-form-item>
				<el-form-item label="物料">
					<WmsRefSelect v-model="queryParams.skuId" :api="wmsItemSkuApi" label-field="name" placeholder="全部物料" width="180px" @change="handleFilterChange" />
				</el-form-item>
				<el-form-item label="批次号">
					<el-input v-model="queryParams.batchNo" placeholder="批次号" clearable @keyup.enter="handleQuery" style="width: 160px" />
				</el-form-item>
				<el-form-item>
					<el-button-group>
						<el-button type="primary" icon="ele-Search" @click="handleQuery" v-auth="'wmsInventory:page'">查询</el-button>
						<el-button icon="ele-Refresh" @click="resetQuery">重置</el-button>
					</el-button-group>
				</el-form-item>
				<el-form-item>
					<el-button icon="ele-Document" @click="openHistory()" v-auth="'wmsInventory:history'">出入库记录</el-button>
				</el-form-item>
				<!-- 手动对齐：按托盘装载明细重算库存总数/可用账面/锁定数量；不绑新权限码，避免菜单未配置导致入口不可见 -->
				<el-form-item>
					<el-button type="warning" icon="ele-RefreshRight" :loading="refreshing" @click="handleRefreshTotal">刷新统计总库存</el-button>
				</el-form-item>
			</el-form>
		</el-card>

		<!-- 列表区：同仓库的行纵向合并（仓库列），同仓库+同物料的多批次行合并物料三列，见 spanMethod -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<el-table :data="rows" style="width: 100%" v-loading="loading" border :span-method="spanMethod">
				<el-table-column type="index" label="序号" width="60" align="center" />
				<el-table-column prop="warehouse.name" label="仓库" width="120" align="center" show-overflow-tooltip />
				<el-table-column prop="sku.code" label="物料编码" width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="sku.name" label="物料名称" min-width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="sku.unit" label="单位" width="70" align="center" />
				<el-table-column prop="batchNo" label="批次号" width="120" align="center" show-overflow-tooltip>
					<template #default="scope">
						<span v-if="scope.row.batchNo">{{ scope.row.batchNo }}</span>
						<el-tag v-else type="info" size="small" effect="plain">无批次</el-tag>
					</template>
				</el-table-column>
				<!-- 库存总数按实物口径展示：Qty 是可用账面（已扣锁定），加回锁定量才是实物总数 -->
				<el-table-column prop="onHandQty" label="库存总数" width="90" align="center" />
				<el-table-column prop="lockedQty" label="锁定数量" width="90" align="center" />
				<el-table-column prop="frozenQty" label="冻结数量" width="90" align="center" />
				<el-table-column prop="availableQty" label="可用数量" width="90" align="center" />
				<!-- 库存预警：阈值配置在「仓库 + 物料」上，同一物料的多批次行显示同一个级别；
				     未配置的行显示灰色「未配置」，鼠标悬停可看同仓合计可用与阈值 -->
				<el-table-column label="库存预警" width="110" align="center">
					<template #default="scope">
						<el-tooltip v-if="scope.row.minStock != null" effect="dark" :content="warningTip(scope.row)" placement="top">
							<el-tag :type="warningInfo(scope.row).type" size="small">{{ warningInfo(scope.row).text }}</el-tag>
						</el-tooltip>
						<el-tag v-else type="info" size="small" effect="plain">未配置</el-tag>
					</template>
				</el-table-column>
				<el-table-column label="最近入库时间" width="160" align="center">
					<template #default="scope">{{ formatDateString(scope.row.lastInTime) }}</template>
				</el-table-column>
				<el-table-column label="最近出库时间" width="160" align="center">
					<template #default="scope">{{ formatDateString(scope.row.lastOutTime) }}</template>
				</el-table-column>
				<el-table-column label="操作" width="220" fixed="right" align="center">
					<template #default="scope">
						<el-button
							icon="ele-Lock"
							text
							:type="scope.row.frozenQty > 0 ? 'success' : 'warning'"
							@click="openQuickAction(scope.row, scope.row.frozenQty > 0 ? 4 : 3)"
							v-auth="'wmsInventory:quickAction'"
						>
							{{ scope.row.frozenQty > 0 ? '解冻' : '冻结' }}
						</el-button>
						<!-- 2026-11 下线：台账「移库」入口移除（移库改为移库订单页整托移动 + 审核），仅保留冻结/解冻与流水 -->
						<el-button icon="ele-Document" text type="info" @click="openHistory(scope.row)" v-auth="'wmsInventory:history'">流水</el-button>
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

		<!-- 快捷操作弹窗（移库 / 冻结 / 解冻） -->
		<QuickActionDialog ref="quickActionRef" @handle-query="onQuickActionDone" />
		<!-- 出入库记录弹窗（传行=单条库存流水，不传=全量流水） -->
		<HistoryDialog ref="historyRef" />
	</div>
</template>

<script lang="ts" setup name="wmsInventory">
	// ============================================================================
	// 库存总台账（原型：库存管理 → 库存总台账）
	// 一行库存 = 某仓库某物料某批次的数量；页面主要做「查」，
	// 冻结/解冻走库存操作单；「刷新统计总库存」按装载明细做统计对齐：
	// 库存总数（实物）= SUM(Quantity)，可用账面 Qty = SUM(Quantity - LockedQuantity)，锁定数量 = SUM(LockedQuantity)；
	// 不产生业务出入库，FrozenQty 单独保留不参与统计。
	// ============================================================================
	import { onMounted, ref } from 'vue';
	import { ElMessage, ElMessageBox } from 'element-plus';
	import WmsRefSelect from '../../common/wmsRefSelect.vue';
	import QuickActionDialog from './component/quickActionDialog.vue';
	import HistoryDialog from './component/historyDialog.vue';
	import { useWmsTable } from '../../common/useWmsTable';
	import { formatDateString } from '/@/utils/formatTime';
	import { wmsInventoryApi, wmsWarehouseApi, wmsItemSkuApi } from '/@/api/wms';

	// 列表通用逻辑（加载/分页/重置都由组合式函数处理，页面只关心查询条件字段）
	const { loading, rows, queryParams, page, pageSize, total, handleQuery, handleFilterChange, resetQuery, handleSizeChange, handleCurrentChange } =
		useWmsTable((p) => wmsInventoryApi.getPage(p));

	// ---------------- 同仓库合并单元格（仓库列 + 物料三列纵向合并） ----------------
	// 【前提】后端按「仓库 → 物料 → 批次」排序（见 WmsInventoryService.GetPage），同仓库的行连续才会合并，
	//         分页场景只在本页内合并（跨页自然断开）；列增减或顺序调整时同步改下面的列下标。
	// 列下标：0 序号 / 1 仓库 / 2 物料编码 / 3 物料名称 / 4 单位 / 5 批次号 / 6 库存总数 / 7 锁定 / 8 冻结 / 9 可用 / 10 库存预警
	//         （批次是行粒度，不合并；库存预警按仓库+物料合并，多批次只显示一次）
	const spanKey = (row: any, columnIndex: number) => {
		if (columnIndex === 1) return `wh_${row.warehouseId}`; // 仓库列：同仓库合并
		if ((columnIndex >= 2 && columnIndex <= 4) || columnIndex === 10) return `sku_${row.warehouseId}_${row.skuId}`; // 物料列/预警列：同仓库+同物料合并
		return null; // 其余列不合并
	};

	const spanMethod = ({ rowIndex, columnIndex }: { row: any; rowIndex: number; columnIndex: number }) => {
		const list = rows.value;
		const key = spanKey(list[rowIndex], columnIndex);
		if (key === null) return { rowspan: 1, colspan: 1 };
		// 向上下扩散统计连续同键行数：组内首行拿到整段跨度，其余行返回 0（被首行合并格覆盖，不渲染）
		let start = rowIndex;
		let end = rowIndex;
		while (start > 0 && spanKey(list[start - 1], columnIndex) === key) start--;
		while (end < list.length - 1 && spanKey(list[end + 1], columnIndex) === key) end++;
		return start === rowIndex ? { rowspan: end - rowIndex + 1, colspan: 1 } : { rowspan: 0, colspan: 0 };
	};

	// ---------------- 库存预警列 ----------------
	// 预警由后端按「仓库 + 物料」跨批次合计可用库存后判断（见 WmsItemStockWarningService），
	// 台账只负责展示：1 低于最低（红）、2 超过最高（橙）；配置停用显示「已停用」，其余正常。
	const warningInfo = (row: any): { type: 'danger' | 'warning' | 'success' | 'info'; text: string } => {
		if (!row.warningEnabled) return { type: 'info', text: '已停用' };
		if (row.warningLevel === 1) return { type: 'danger', text: '库存低' };
		if (row.warningLevel === 2) return { type: 'warning', text: '库存高' };
		return { type: 'success', text: '正常' };
	};

	// 悬停提示：显示同仓该物料的合计库存/可用与阈值，说明预警依据（不是单批次数量）
	const warningTip = (row: any) =>
		`同仓合计库存 ${row.skuStockQty ?? 0} / 合计可用 ${row.skuAvailableQty ?? 0} / 最低 ${row.minStock ?? 0} / 最高 ${row.maxStock ?? '不限'}`;

	// 顶部统计：summary 按仓库分组返回，这里把分组结果求和成三个总量数字
	const summary = ref({ totalQty: 0, availableQty: 0, frozenQty: 0 });
	const loadSummary = async () => {
		const res = await wmsInventoryApi.getSummary(queryParams.warehouseId);
		const list = res.data?.result ?? [];
		summary.value = {
			totalQty: list.reduce((s: number, x: any) => s + (x.totalQty ?? 0), 0),
			frozenQty: list.reduce((s: number, x: any) => s + (x.frozenQty ?? 0), 0),
			availableQty: list.reduce((s: number, x: any) => s + (x.availableQty ?? 0), 0),
		};
	};

	const quickActionRef = ref();
	const historyRef = ref();

	// 筛选变化即重新加载（并回到第一页，避免停留在旧页码导致空列表）：
	// 仓库变化还要同步顶部统计口径；物料变化只影响列表。
	// 统一用下拉 @change 触发（不再 watch）：重置时清空多个字段只会发一次请求
	const onWarehouseChange = () => {
		loadSummary();
		handleFilterChange();
	};

	// 打开快捷操作弹窗：type 1=移库 / 3=冻结 / 4=解冻（见 WmsMovementTypeEnum）
	const openQuickAction = (row: any, type: number) => {
		quickActionRef.value?.openDialog(row, type);
	};

	// 打开出入库记录：传行=看该条库存的变动历史，不传=全量记录（带查询条件）
	const openHistory = (row?: any) => {
		historyRef.value?.openDialog(row);
	};

	// 快捷操作成功后：库存数量与顶部统计都会变，一起刷新
	const onQuickActionDone = () => {
		handleQuery();
		loadSummary();
	};

	// ---------------- 刷新统计当前总库存 ----------------
	// 口径：账面 Qty = SUM(Quantity - LockedQuantity)，锁定数量 = SUM(LockedQuantity)，实物总数 = 两者相加；
	// 只要有装载数据（含全部被锁定）台账就显示，出库完成装载清零后自动消失；FrozenQty 单独处理不被覆盖；
	// 拣货只改状态不扣库存。该动作只做账实对齐，Qty 变化写库存流水，锁定数量变化不写。
	const refreshing = ref(false);

	// 只调接口重算并返回变更条数（不弹提示）：进入页面自动对齐与按钮手动刷新共用
	const refreshTotal = async () => {
		refreshing.value = true;
		try {
			const res = await wmsInventoryApi.refreshTotal(queryParams.warehouseId || undefined);
			return res.data?.result ?? 0;
		} finally {
			refreshing.value = false;
		}
	};

	// 按钮：先确认，刷新成功后重新加载台账和顶部统计
	const handleRefreshTotal = async () => {
		try {
			await ElMessageBox.confirm(
				`将按托盘装载明细重新统计${queryParams.warehouseId > 0 ? '当前仓库' : '全部仓库'}的总库存、可用账面与锁定数量，并覆盖台账中不一致的数据。有装载数据的行会保留（含全部锁定），出库完成清零后不再显示；冻结数量保持不变，库存变化会写入流水。是否继续？`,
				'刷新统计总库存',
				{ type: 'warning', confirmButtonText: '开始刷新', cancelButtonText: '取消' }
			);
		} catch {
			return; // 取消 / 关闭弹窗
		}
		const changed = await refreshTotal();
		ElMessage.success(changed > 0 ? `已刷新 ${changed} 条库存记录` : '总库存已与装载明细一致，无需变更');
		await handleQuery();
		await loadSummary();
	};

	// 进入页面：先按装载明细对齐总库存，再加载台账与统计；
	// 对齐失败不阻塞列表（错误由请求拦截器提示），保证页面仍能看到现有库存
	onMounted(async () => {
		try {
			await refreshTotal();
		} catch {
			// 忽略刷新失败，继续加载台账
		}
		await Promise.all([handleQuery(), loadSummary()]);
	});
</script>

<style scoped lang="scss">
	.stat-item {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 2px 4px;
	}
	.stat-label {
		font-size: 13px;
		color: var(--el-text-color-secondary);
	}
	.stat-value {
		font-size: 24px;
		font-weight: 600;
		color: var(--el-text-color-primary);
		&.is-success {
			color: var(--el-color-success);
		}
		&.is-warning {
			color: var(--el-color-warning);
		}
	}
</style>
