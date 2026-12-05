<template>
	<el-dialog v-model="visible" draggable :close-on-click-modal="false" width="1100px" top="6vh">
		<template #header>
			<div class="zone-locations__title">
				<el-icon :size="18"><ele-Location /></el-icon>
				<span>库区库位{{ state.zone.name ? `【${state.zone.name}】` : '' }}</span>
			</div>
		</template>

		<!-- 库区摘要：让操作员确认看的是哪个库区（仓库名来自列表行已带出的导航字段） -->
		<el-descriptions :column="4" border size="small" style="margin-bottom: 12px">
			<el-descriptions-item label="库区编码">{{ state.zone.code || '-' }}</el-descriptions-item>
			<el-descriptions-item label="库区名称">{{ state.zone.name || '-' }}</el-descriptions-item>
			<el-descriptions-item label="所属仓库">{{ state.zone.warehouse?.name || '-' }}</el-descriptions-item>
			<el-descriptions-item label="库位数量">{{ state.total }}</el-descriptions-item>
		</el-descriptions>

		<!-- 操作条：添加库位到当前库区（候选只列同仓库、尚未归入本库区的库位） -->
		<div class="zone-locations__toolbar">
			<el-button type="primary" size="small" icon="ele-Plus" @click="openAdd" v-auth="'wmsLocation:update'">添加库位</el-button>
		</div>

		<!-- 库位列表：按库区Id分页查询（后端排序 排→列→层→深度→编码，与库位管理页一致） -->
		<el-table :data="state.rows" border size="small" v-loading="state.loading" max-height="52vh" style="width: 100%">
			<el-table-column type="index" label="序号" width="60" align="center" />
			<el-table-column prop="code" label="库位编码" width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="name" label="库位名称" min-width="140" align="center" show-overflow-tooltip />
			<el-table-column prop="aisle.name" label="所属巷道" width="120" align="center" show-overflow-tooltip />
			<el-table-column label="库位类型" width="100" align="center">
				<template #default="scope"><g-sys-dict v-model="scope.row.locationType" code="wms_location_type" /></template>
			</el-table-column>
			<el-table-column prop="rowNo" label="排" width="60" align="center" />
			<el-table-column prop="colNo" label="列" width="60" align="center" />
			<el-table-column prop="layerNo" label="层" width="60" align="center" />
			<el-table-column label="深度" width="70" align="center">
				<template #default="scope">{{ scope.row.depthNo === 1 ? '前位' : scope.row.depthNo === 2 ? '后位' : '' }}</template>
			</el-table-column>
			<el-table-column label="库位状态" width="90" align="center">
				<template #default="scope"><g-sys-dict v-model="scope.row.status" code="wms_location_status" /></template>
			</el-table-column>
			<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
			<!-- 移除：只把库位从本库区移出（zone_id 置空），不删除库位主数据 -->
			<el-table-column label="操作" width="80" align="center" fixed="right">
				<template #default="scope">
					<el-button icon="ele-Delete" text type="danger" @click="handleRemove(scope.row)" v-auth="'wmsLocation:update'">移除</el-button>
				</template>
			</el-table-column>

			<template #empty>
				<div style="padding: 20px 0; color: #909399; font-size: 13px">该库区暂无库位</div>
			</template>
		</el-table>

		<!-- 分页：库位可能很多，按页查询避免一次拉全量 -->
		<el-pagination
			class="zone-locations__pager"
			size="small"
			background
			v-model:currentPage="state.page"
			v-model:page-size="state.pageSize"
			:total="state.total"
			:page-sizes="[10, 20, 50, 100]"
			@size-change="handleSizeChange"
			@current-change="handleCurrentChange"
			layout="total, sizes, prev, pager, next, jumper"
		/>

		<!-- 添加库位弹框：勾选候选库位后批量归入当前库区（append-to-body 避免嵌套弹窗被父弹窗遮挡） -->
		<el-dialog v-model="addVisible" title="添加库位到库区" width="900px" append-to-body draggable :close-on-click-modal="false">
			<div class="zone-locations__search">
				<el-input
					v-model="addState.keyword"
					size="small"
					clearable
					placeholder="库位编码 / 名称 / 备注"
					style="width: 240px"
					@keyup.enter="handleAddSearch"
					@clear="handleAddSearch"
				/>
				<el-button size="small" type="primary" icon="ele-Search" @click="handleAddSearch">查询</el-button>
				<span class="zone-locations__search-tip">仅列本仓库内、尚未归入当前库区的库位</span>
			</div>

			<el-table
				:data="addState.rows"
				border
				size="small"
				v-loading="addState.loading"
				max-height="46vh"
				style="width: 100%"
				row-key="id"
				@selection-change="handleCandidateSelect"
			>
				<el-table-column type="selection" width="45" align="center" />
				<el-table-column type="index" label="序号" width="55" align="center" />
				<el-table-column prop="code" label="库位编码" width="140" align="center" show-overflow-tooltip />
				<el-table-column prop="name" label="库位名称" min-width="130" align="center" show-overflow-tooltip />
				<el-table-column prop="aisle.name" label="所属巷道" width="120" align="center" show-overflow-tooltip />
				<el-table-column prop="zone.name" label="当前所属库区" width="130" align="center" show-overflow-tooltip />
				<el-table-column label="库位类型" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.locationType" code="wms_location_type" /></template>
				</el-table-column>
				<el-table-column label="库位状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="wms_location_status" /></template>
				</el-table-column>

				<template #empty>
					<div style="padding: 20px 0; color: #909399; font-size: 13px">没有可添加的库位</div>
				</template>
			</el-table>

			<el-pagination
				class="zone-locations__pager"
				size="small"
				background
				v-model:currentPage="addState.page"
				v-model:page-size="addState.pageSize"
				:total="addState.total"
				:page-sizes="[10, 20, 50, 100]"
				@size-change="handleAddSizeChange"
				@current-change="handleAddCurrentChange"
				layout="total, sizes, prev, pager, next, jumper"
			/>

			<template #footer>
				<el-button size="small" @click="addVisible = false">取 消</el-button>
				<el-button size="small" type="primary" :loading="addConfirming" @click="handleAddConfirm">确定添加</el-button>
			</template>
		</el-dialog>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsZoneLocations">
	// ============================================================================
	// 库区库位查看弹窗（库区管理 → 列表「查看」）
	// 1. 只读展示：按库区Id分页查询库位（复用 wmsLocationApi.getPage 的 zoneId 过滤）；
	// 2. 添加：候选库里只列同仓库、尚未归入本库区的库位，勾选后批量写 zone_id；
	// 3. 移除：把库位从本库区移出（zone_id 置空），库位主数据保留，可再添加回来。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage, ElMessageBox } from 'element-plus';
	import { wmsLocationApi } from '/@/api/wms';

	const visible = ref(false);
	const state = reactive({
		loading: false,
		/** 当前查看的库区（列表行拷贝，含 warehouse 导航） */
		zone: {} as any,
		rows: [] as any[],
		page: 1,
		pageSize: 20,
		total: 0,
	});

	/** 打开弹窗：每次从第一页开始，避免沿用上一次库区的页码 */
	const openDialog = async (row: any) => {
		visible.value = true;
		state.zone = { ...row };
		state.rows = [];
		state.total = 0;
		state.page = 1;
		await load();
	};

	/** 按库区查询库位（接口失败时清空旧数据，避免把上一个库区的库位显示成当前库区的） */
	const load = async () => {
		state.loading = true;
		try {
			const res = await wmsLocationApi.getPage({ zoneId: state.zone.id, page: state.page, pageSize: state.pageSize });
			state.rows = res.data?.result?.items ?? [];
			state.total = res.data?.result?.total ?? 0;
		} catch {
			state.rows = [];
			state.total = 0;
		} finally {
			state.loading = false;
		}
	};

	const handleSizeChange = (size: number) => {
		state.pageSize = size;
		state.page = 1;
		load();
	};

	const handleCurrentChange = (page: number) => {
		state.page = page;
		load();
	};

	// ---------------- 移除：库位从当前库区移出（不删库位） ----------------
	const handleRemove = async (row: any) => {
		try {
			await ElMessageBox.confirm(`确定将库位【${row.code}】移出库区【${state.zone.name}】？`, '提示', {
				confirmButtonText: '确定',
				cancelButtonText: '取消',
				type: 'warning',
			});
		} catch {
			return;
		}
		await wmsLocationApi.removeFromZone({ zoneId: state.zone.id, locationIds: [row.id] });
		ElMessage.success('已移出库区');
		// 当前页只剩这一条时回退一页，避免移除后停在空页
		if (state.rows.length === 1 && state.page > 1) state.page -= 1;
		await load();
	};

	// ---------------- 添加：勾选候选库位批量归入当前库区 ----------------
	const addVisible = ref(false);
	const addConfirming = ref(false);
	const addState = reactive({
		loading: false,
		keyword: '',
		rows: [] as any[],
		selectedIds: [] as number[],
		page: 1,
		pageSize: 20,
		total: 0,
	});

	const openAdd = async () => {
		addVisible.value = true;
		addState.keyword = '';
		addState.rows = [];
		addState.selectedIds = [];
		addState.page = 1;
		addState.total = 0;
		await loadCandidates();
	};

	/** 候选库位：后端按「同仓库 + 不属于本库区」过滤，分页 + 关键字 */
	const loadCandidates = async () => {
		addState.loading = true;
		try {
			const res = await wmsLocationApi.getZoneCandidates({
				zoneId: state.zone.id,
				keyword: addState.keyword || undefined,
				page: addState.page,
				pageSize: addState.pageSize,
			});
			addState.rows = res.data?.result?.items ?? [];
			addState.total = res.data?.result?.total ?? 0;
		} catch {
			addState.rows = [];
			addState.total = 0;
		} finally {
			addState.loading = false;
		}
	};

	const handleAddSearch = () => {
		addState.page = 1;
		loadCandidates();
	};

	const handleAddSizeChange = (size: number) => {
		addState.pageSize = size;
		addState.page = 1;
		loadCandidates();
	};

	const handleAddCurrentChange = (page: number) => {
		addState.page = page;
		loadCandidates();
	};

	// 勾选只保留当前页（翻页后表格数据替换，之前页的勾选不跨页累计，避免误加看不见的库位）
	const handleCandidateSelect = (rows: any[]) => {
		addState.selectedIds = rows.map((r) => r.id);
	};

	const handleAddConfirm = async () => {
		if (!addState.selectedIds.length) {
			ElMessage.warning('请先勾选要添加的库位');
			return;
		}
		addConfirming.value = true;
		try {
			const res = await wmsLocationApi.assignZone({ zoneId: state.zone.id, locationIds: addState.selectedIds });
			const count = Number(res.data?.result ?? 0);
			ElMessage.success(count > 0 ? `已添加 ${count} 个库位` : '所选库位已在该库区中');
			addVisible.value = false;
			await load();
		} finally {
			addConfirming.value = false;
		}
	};

	defineExpose({ openDialog });
</script>

<style lang="scss" scoped>
.zone-locations__title {
	display: flex;
	align-items: center;
	font-size: 16px;
	font-weight: 600;
	color: var(--el-text-color-primary);

	.el-icon {
		flex: none;
		margin-right: 8px;
		color: var(--el-color-primary);
	}
}

.zone-locations__toolbar {
	display: flex;
	justify-content: flex-end;
	margin-bottom: 8px;
}

.zone-locations__search {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 10px;

	.zone-locations__search-tip {
		color: var(--el-text-color-secondary);
		font-size: 12px;
	}
}

.zone-locations__pager {
	display: flex;
	justify-content: flex-end;
	margin-top: 12px;
}
</style>
