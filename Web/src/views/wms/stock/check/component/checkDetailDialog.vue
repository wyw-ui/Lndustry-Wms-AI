<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1100px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> 盘点单详情 - {{ state.order?.orderNo ?? '' }} {{ state.order?.name ?? '' }}</span>
			</div>
		</template>

		<!-- 单据头信息 -->
		<el-descriptions :column="4" border size="small" v-loading="state.loading">
			<el-descriptions-item label="盘点单号">{{ state.order?.orderNo || '—' }}</el-descriptions-item>
			<el-descriptions-item label="盘点名称">{{ state.order?.name || '—' }}</el-descriptions-item>
			<el-descriptions-item label="盘点范围"><g-sys-dict v-model="state.order.scope" code="WmsCheckScopeEnum" /></el-descriptions-item>
			<el-descriptions-item label="状态"><g-sys-dict v-model="state.order.status" code="WmsCheckStatusEnum" /></el-descriptions-item>
			<el-descriptions-item label="可盘行数">{{ countableCount }}</el-descriptions-item>
			<el-descriptions-item label="录入进度">{{ state.order?.inputCount ?? 0 }}/{{ state.order?.itemCount ?? 0 }}</el-descriptions-item>
			<el-descriptions-item label="完成时间">{{ state.order?.finishTime || '—' }}</el-descriptions-item>
			<el-descriptions-item label="库位数">{{ state.groups.length }}</el-descriptions-item>
			<el-descriptions-item label="备注" :span="4">{{ state.order?.remark || '—' }}</el-descriptions-item>
		</el-descriptions>

		<!-- 盘点明细按库位分组：每个库位下逐个物料/批次展示账面、实盘与差异数量 -->
		<div style="margin: 12px 0 8px; font-weight: 600">按库位明细（{{ state.groups.length }} 个库位 / {{ countableCount }} 行可盘）</div>
		<el-collapse v-model="state.activeCodes" v-loading="state.loading" style="max-height: 460px; overflow-y: auto">
			<el-collapse-item v-for="g in state.groups" :key="g.code" :name="g.code">
				<template #title>
					<span style="font-weight: 600">{{ g.code }}</span>
					<el-tag size="small" :type="g.palletType" style="margin-left: 8px">{{ g.palletText }}</el-tag>
					<span style="margin-left: 12px; color: #909399; font-size: 12px">
						{{ g.countable }} 行可盘 · 账面合计 {{ g.bookTotal }} · 已盘 {{ g.inputCount }}/{{ g.countable }}
					</span>
				</template>
				<el-table :data="g.rows" size="small" border>
					<el-table-column type="index" label="序号" width="55" align="center" />
					<el-table-column label="托盘状态" width="95" align="center">
						<template #default="s">
							<el-tag size="small" :type="palletTag(s.row)">{{ palletText(s.row) }}</el-tag>
						</template>
					</el-table-column>
					<el-table-column label="物料编码" width="130" align="center" show-overflow-tooltip>
						<template #default="s">{{ s.row.sku?.code || '—' }}</template>
					</el-table-column>
					<el-table-column label="物料名称" min-width="130" align="center" show-overflow-tooltip>
						<template #default="s">{{ s.row.sku?.name || '—' }}</template>
					</el-table-column>
					<el-table-column prop="batchNo" label="批次号" width="110" align="center" show-overflow-tooltip />
					<el-table-column prop="containerCode" label="容器编码" width="120" align="center" show-overflow-tooltip />
					<el-table-column prop="bookQty" label="账面数量" width="100" align="center" />
					<el-table-column label="实盘数量" width="100" align="center">
						<template #default="s">{{ Number(s.row.skuId) <= 0 ? '不盘点' : s.row.realQty == null ? '未盘点' : s.row.realQty }}</template>
					</el-table-column>
					<el-table-column label="差异数量" width="100" align="center">
						<template #default="s">
							<span :style="{ color: isDiff(s.row) ? 'var(--el-color-danger)' : '', fontWeight: isDiff(s.row) ? 600 : 400 }">
								{{ diffText(s.row) }}
							</span>
						</template>
					</el-table-column>
					<el-table-column prop="remark" label="备注" min-width="120" align="center" show-overflow-tooltip />
				</el-table>
			</el-collapse-item>
		</el-collapse>
		<el-empty v-if="!state.loading && state.details.length === 0" description="暂无盘点明细" :image-size="80" />

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsCheckDetailDialog">
	// ============================================================================
	// 盘点单详情弹框（原型：盘点管理 → 详细）
	// 【为什么独立弹框】列表页原来是 type="expand" 内嵌明细表，列多且窄；改为弹框后
	//   一次只看一张单据，并按库位分组，直接看到「对应库位中每个物料的详细数量」。
	// 【数据源】列表分页接口返回的 details 恒为空数组，明细必须单独调 /wmsCheckOrder/detail?id=。
	//   盘点明细的 locationCode 是生成时的库位快照，同一库位的多物料/多批次归到一组。
	// ============================================================================
	import { computed, reactive } from 'vue';
	import { wmsCheckOrderApi } from '/@/api/wms';

	const state = reactive({
		isShowDialog: false,
		loading: false,
		order: {} as any,
		details: [] as any[],
		groups: [] as any[],
		activeCodes: [] as string[],
	});

	// 可盘行数：SkuId>0 才是物料行；SkuId=0 是无托盘/空托盘的占位行，只展示
	const countableCount = computed(() => state.details.filter((d) => Number(d.skuId) > 0).length);

	// 行/分组的托盘状态：有物料行=有托盘；只有占位行时按容器编码区分空托盘 / 无托盘
	const palletText = (row: any) => (Number(row.skuId) > 0 ? '有托盘' : row.containerCode ? '空托盘' : '无托盘');
	const palletTag = (row: any) => (Number(row.skuId) > 0 ? 'success' : row.containerCode ? 'warning' : 'info');
	const groupPallet = (rows: any[]) => {
		if (rows.some((r) => Number(r.skuId) > 0)) return { text: '有托盘', type: 'success' };
		if (rows.some((r) => r.containerCode)) return { text: '空托盘（0 库存）', type: 'warning' };
		return { text: '无托盘（跳过盘点）', type: 'info' };
	};

	// 差异 = 实盘 - 账面（未录入显示「-」）
	const diffText = (row: any) => (row.realQty == null || row.realQty === undefined ? '-' : row.realQty - row.bookQty);
	const isDiff = (row: any) => (row.realQty == null || row.realQty === undefined ? false : row.realQty - row.bookQty !== 0);

	// 按库位编码分组，组内保留物料/批次明细行；默认全部展开
	const buildGroups = () => {
		const map = new Map<string, any[]>();
		for (const d of state.details) {
			const code = d.locationCode || '未指定库位';
			if (!map.has(code)) map.set(code, []);
			map.get(code)!.push(d);
		}
		state.groups = Array.from(map, ([code, rows]) => {
			const pallet = groupPallet(rows);
			return {
				code,
				rows,
				bookTotal: rows.reduce((s, r) => s + Number(r.bookQty || 0), 0),
				inputCount: rows.filter((r) => Number(r.skuId) > 0 && r.realQty != null && r.realQty !== undefined).length,
				countable: rows.filter((r) => Number(r.skuId) > 0).length,
				palletText: pallet.text,
				palletType: pallet.type,
			};
		});
		state.activeCodes = state.groups.map((g) => g.code);
	};

	// 拉盘点明细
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

	// 打开弹框：row = 列表行
	const openDialog = (row: any) => {
		state.order = row ?? {};
		state.details = [];
		state.groups = [];
		state.activeCodes = [];
		state.isShowDialog = true;
		loadDetail(row.id);
	};

	defineExpose({ openDialog });
</script>
