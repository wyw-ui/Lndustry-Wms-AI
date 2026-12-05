<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1100px" class="wms-input-qty-dialog">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-EditPen /> </el-icon>
				<span> 录入实盘 - {{ state.order?.orderNo }} {{ state.order?.name }}</span>
			</div>
		</template>

		<!-- 说明：按库位（托盘）逐行录入；一个托盘可放多个物料，盘盈可直接「添加物料」 -->
		<el-alert
			title="按库位录入实盘：可直接修改已有物料的实盘数量；盘盈可点库位右侧「添加物料」（一个托盘支持多个物料）。留空的账面行本次不盘点，提交只上传已录入与新增的行。无托盘库位跳过盘点。"
			type="info"
			:closable="false"
			show-icon
			style="margin-bottom: 8px"
		/>

		<!-- 汇总条：库位数 / 可盘物料行 / 已录入 / 差异行 -->
		<div class="summary">
			<span>库位 <b>{{ state.groups.length }}</b></span>
			<span>可盘物料 <b>{{ stats.total }}</b></span>
			<span>已录入 <b>{{ stats.done }}</b></span>
			<span :class="['diff', { 'is-alert': stats.diff > 0 }]">有差异 <b>{{ stats.diff }}</b></span>
			<span class="progress">录入进度 {{ stats.done }}/{{ stats.total }}</span>
		</div>

		<el-collapse v-model="state.activeIds" v-loading="state.loading" class="group-list">
			<el-collapse-item v-for="g in state.groups" :key="g.id" :name="String(g.id)">
				<template #title>
					<div class="group-head">
						<span class="loc-code">{{ g.code }}</span>
						<el-tag size="small" :type="groupPalletType(g)">{{ groupPalletText(g) }}</el-tag>
						<span v-if="g.containerCode" class="muted">托盘 {{ g.containerCode }}</span>
						<span class="muted">{{ g.rows.length }} 种物料 · 已录 {{ groupDone(g) }}/{{ g.rows.length }}</span>
						<!-- 一托多料：无托盘不能加料，空托盘可以（盘盈上货） -->
						<el-button
							class="add-sku"
							size="small"
							type="primary"
							plain
							icon="ele-Plus"
							:disabled="!g.hasPallet"
							:title="g.hasPallet ? '在该托盘上添加物料（可多选）' : '该库位无托盘，不能添加物料'"
							@click.stop="openSkuDialog(g)"
						>
							添加物料
						</el-button>
					</div>
				</template>

				<el-table :data="g.rows" size="small" border empty-text="暂无物料：空托盘可点「添加物料」录入盘盈">
					<el-table-column type="index" label="#" width="45" align="center" />
					<el-table-column label="物料编码" width="130" align="center" show-overflow-tooltip>
						<template #default="s">{{ s.row.sku?.code || s.row.skuCode || '—' }}</template>
					</el-table-column>
					<el-table-column label="物料名称" min-width="150" align="center" show-overflow-tooltip>
						<template #default="s">{{ s.row.sku?.name || s.row.skuName || '—' }}</template>
					</el-table-column>
					<el-table-column label="批次号" width="130" align="center">
						<!-- 已有行批次固定；新增行允许填批次（可留空） -->
						<template #default="s">
							<el-input v-if="s.row.pending" v-model="s.row.batchNo" size="small" placeholder="可留空" />
							<span v-else>{{ s.row.batchNo || '—' }}</span>
						</template>
					</el-table-column>
					<el-table-column label="单位" width="70" align="center">
						<template #default="s">{{ s.row.sku?.unit || '—' }}</template>
					</el-table-column>
					<el-table-column label="账面数量" width="100" align="center">
						<template #default="s">
							<span :class="{ muted: s.row.pending }">{{ s.row.bookQty }}</span>
						</template>
					</el-table-column>
					<el-table-column label="实盘数量" width="155" align="center">
						<template #default="s">
							<!-- 实盘数量按整数录入：不显示小数位，可直接键入任意数字 -->
							<el-input-number v-model="s.row.realQty" :min="0" :precision="0" :step="1" :controls="false" placeholder="留空不盘" class="w100" />
						</template>
					</el-table-column>
					<el-table-column label="差异数量" width="100" align="center">
						<template #default="s">
							<span :style="{ color: isDiff(s.row) ? 'var(--el-color-danger)' : '', fontWeight: isDiff(s.row) ? 600 : 400 }">
								{{ diffText(s.row) }}
							</span>
						</template>
					</el-table-column>
					<el-table-column label="操作" width="70" align="center">
						<template #default="s">
							<el-button v-if="s.row.pending" type="danger" link size="small" @click="removeRow(g, s.$index)">移除</el-button>
						</template>
					</el-table-column>
				</el-table>

				<!-- 空表说明：区分「无托盘跳过」和「空托盘可盘盈」 -->
				<el-alert
					v-if="!g.rows.length"
					style="margin-top: 6px"
					:type="g.hasPallet ? 'warning' : 'info'"
					:closable="false"
					show-icon
					:title="g.hasPallet ? '该库位是空托盘（0 库存），可点「添加物料」录入盘盈。' : '该库位无托盘，跳过盘点。'"
				/>
			</el-collapse-item>
		</el-collapse>
		<el-empty v-if="!state.loading && state.groups.length === 0" description="暂无盘点明细" :image-size="80" />

		<!-- 通用物料弹窗：多选加料，已在该托盘的物料置灰避免重复 -->
		<WmsSkuDialog ref="skuDialogRef" title="选择物料（可多选）" :multiple="true" :disabled-ids="pickingDisabledIds" @confirm="onSkuPicked" />

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" :loading="state.loading" @click="submit" v-auth="'wmsCheckOrder:inputRealQty'">提 交</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsInputQtyDialog">
	// ============================================================================
	// 录入实盘弹窗（原型：盘点管理 → 盘点执行；交互参考「库位操作台 → 盘点」）
	// 打开时调详情接口拉出全部盘点明细，按库位（托盘）分组展示：
	//   · 一个托盘可对应多个物料，逐个物料录入实盘数；
	//   · 盘盈点分组的「添加物料」从通用物料弹窗多选，新增行可填批次、移除；
	//   · 无托盘/空托盘库位的占位行（SkuId=0）不显示成物料行，分组头用标签区分：
	//     无托盘 → 只展示、跳过盘点；空托盘 → 可直接添加物料盘盈。
	// 提交只上传已录入的账面行与新增行（支持分批）；后端统计进度，全部录完转「待差异处理」。
	// ============================================================================
	import { computed, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsCheckOrderApi } from '/@/api/wms';
	import WmsSkuDialog from '../../../common/wmsSkuDialog.vue';

	const emits = defineEmits(['handleQuery']);

	const state = reactive({
		isShowDialog: false,
		loading: false,
		order: {} as any,
		details: [] as any[],
		groups: [] as any[],
		activeIds: [] as string[],
	});

	// 当前正在加料的库位Id（物料弹窗回填用）
	const skuDialogRef = ref();
	const pickingGroupId = ref<number>(0);

	// 已在该托盘上的物料：弹窗里置灰，避免重复添加（同物料不同批次走已有行）
	const pickingDisabledIds = computed(() => {
		const g = state.groups.find((x) => x.id === pickingGroupId.value);
		return g ? g.rows.map((r: any) => r.skuId) : [];
	});

	// 差异 = 实盘 - 账面（未录入时显示 -）
	const diffText = (row: any) => (row.realQty == null || row.realQty === undefined ? '-' : row.realQty - row.bookQty);
	const isDiff = (row: any) => (row.realQty == null || row.realQty === undefined ? false : row.realQty - row.bookQty !== 0);

	// 分组托盘状态：有可盘行=有托盘；占位行带容器码=空托盘；否则无托盘
	const groupPalletText = (g: any) => (!g.hasPallet ? '无托盘' : g.rows.length ? '有托盘' : '空托盘（0 库存）');
	const groupPalletType = (g: any) => (!g.hasPallet ? 'info' : g.rows.length ? 'success' : 'warning');
	const groupDone = (g: any) => g.rows.filter((r: any) => r.realQty != null && r.realQty !== undefined).length;

	// 顶部汇总
	const stats = computed(() => {
		let total = 0;
		let done = 0;
		let diff = 0;
		for (const g of state.groups) {
			for (const r of g.rows) {
				total++;
				if (r.realQty != null && r.realQty !== undefined) done++;
				if (isDiff(r)) diff++;
			}
		}
		return { total, done, diff };
	});

	// 明细 → 按库位分组：可盘行放进 rows，占位行只用来判断托盘状态
	const buildGroups = () => {
		const map = new Map<number, any>();
		for (const d of state.details) {
			const id = Number(d.locationId) || 0;
			let g = map.get(id);
			if (!g) {
				g = { id, code: d.locationCode || '未指定库位', containerCode: '', hasPallet: false, rows: [] as any[] };
				map.set(id, g);
			}
			if (Number(d.skuId) > 0) {
				g.rows.push({ ...d, pending: false, detailId: d.id });
				g.hasPallet = true;
				g.containerCode = g.containerCode || d.containerCode || '';
			} else {
				if (d.containerCode) {
					g.hasPallet = true;
					g.containerCode = g.containerCode || d.containerCode;
				}
			}
		}
		state.groups = Array.from(map.values());
		// 默认只展开有物料的库位；空托盘/无托盘库位保持收起，避免整库盘点时一次性渲染过多表格
		state.activeIds = state.groups.filter((g) => g.rows.length > 0).map((g) => String(g.id));
	};

	// 加载盘点明细
	const loadDetail = async (id: number) => {
		state.loading = true;
		try {
			const res = await wmsCheckOrderApi.getDetail(id);
			state.details = res.data?.result?.details ?? [];
			buildGroups();
		} finally {
			state.loading = false;
		}
	};

	// 打开弹窗（row = 盘点单行）
	const openDialog = (row: any) => {
		state.order = row;
		state.details = [];
		state.groups = [];
		state.activeIds = [];
		state.isShowDialog = true;
		loadDetail(row.id);
	};

	// 打开物料弹窗：记录目标库位，弹窗内多选
	const openSkuDialog = (g: any) => {
		if (!g.hasPallet) return ElMessage.warning('该库位无托盘，不能添加物料');
		pickingGroupId.value = g.id;
		skuDialogRef.value?.open();
	};

	// 物料弹窗确认：每个物料新增一行（账面 0，实盘待填），同托盘已有物料跳过
	const onSkuPicked = (list: any[]) => {
		const g = state.groups.find((x) => x.id === pickingGroupId.value);
		if (!g) return;
		for (const s of list) {
			if (g.rows.some((r: any) => r.skuId === s.id)) continue;
			g.rows.push({
				id: 0,
				detailId: 0,
				pending: true,
				skuId: s.id,
				sku: { code: s.code, name: s.name, unit: s.unit || '' },
				locationId: g.id,
				locationCode: g.code,
				containerCode: g.containerCode,
				batchNo: '',
				bookQty: 0,
				realQty: undefined,
				remark: '盘盈新增',
			});
		}
		// 加料后展开该库位，方便继续录入
		state.activeIds = Array.from(new Set([...state.activeIds, String(g.id)]));
	};

	// 移除本次新增的物料行（已有快照行只能改数，不能移除）
	const removeRow = (g: any, idx: number) => {
		if (!g.rows[idx]?.pending) return;
		g.rows.splice(idx, 1);
	};

	// 提交：新增行必须填 >0 的实盘数；已有行只提交已录入的（分批）
	const submit = async () => {
		const rows = state.groups.flatMap((g: any) => g.rows);
		const invalid = rows.filter((r: any) => r.pending && !(Number(r.realQty) > 0));
		if (invalid.length) return ElMessage.warning('新增物料行必须录入大于 0 的实盘数量，或先移除该行');

		const details = rows
			.filter((r: any) => r.realQty != null && r.realQty !== undefined)
			.map((r: any) => ({
				detailId: r.pending ? 0 : r.id,
				skuId: r.skuId,
				locationId: r.locationId,
				containerCode: r.containerCode || '',
				batchNo: r.batchNo || '',
				realQty: r.realQty,
			}));
		if (details.length === 0) return ElMessage.warning('请至少录入一行实盘数量');

		state.loading = true;
		try {
			await wmsCheckOrderApi.inputRealQty({ id: state.order.id, details });
			state.isShowDialog = false;
			ElMessage.success('实盘数已提交');
			emits('handleQuery');
		} finally {
			state.loading = false;
		}
	};

	defineExpose({ openDialog });
</script>

<style lang="scss" scoped>
	.summary {
		display: flex;
		align-items: center;
		gap: 16px;
		padding: 6px 10px;
		margin-bottom: 8px;
		background: var(--el-fill-color-light);
		border-radius: 4px;
		font-size: 13px;
		color: var(--el-text-color-regular);

		b {
			color: var(--el-text-color-primary);
		}

		.diff.is-alert b {
			color: var(--el-color-danger);
		}

		.progress {
			margin-left: auto;
			color: var(--el-text-color-secondary);
		}
	}

	.group-list {
		max-height: 520px;
		overflow-y: auto;

		.group-head {
			display: flex;
			align-items: center;
			gap: 8px;
			width: 100%;
			padding-right: 12px;

			.loc-code {
				font-weight: 600;
			}

			.muted {
				color: var(--el-text-color-secondary);
				font-size: 12px;
			}

			.add-sku {
				margin-left: auto;
			}
		}
	}
</style>
