<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1000px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-View /> </el-icon>
				<span> 库位物料明细 - 新增盘点预览 </span>
			</div>
		</template>

		<el-alert
			type="info"
			:closable="false"
			show-icon
			title="盘点明细按所选范围（仓库 / 库区 / 库位）的当前装载明细快照生成：只统计有托盘的库位（含 0 库存空托盘）；全仓/库区盘点自动跳过无托盘库位。「库存总数」即生成盘点单时的账面数量。"
			style="margin-bottom: 10px"
		/>

		<!-- 按库位分组：每个库位下逐个物料/批次展示当前库存数量；无托盘库位不进全仓/库区结果 -->
		<el-collapse v-model="state.activeCodes" v-loading="state.loading" style="max-height: 480px; overflow-y: auto">
			<el-collapse-item v-for="loc in state.locations" :key="loc.code" :name="loc.code">
				<template #title>
					<span style="font-weight: 600">{{ loc.code }}</span>
					<span style="margin-left: 8px; color: #606266">{{ loc.name }}</span>
					<el-tag size="small" :type="loc.palletType" style="margin-left: 8px">{{ loc.palletText }}</el-tag>
					<span style="margin-left: 12px; color: #909399; font-size: 12px">{{ loc.items.length }} 行 · 库存合计 {{ loc.totalQty }}</span>
				</template>
				<el-table v-if="loc.items.length" :data="loc.items" size="small" border>
					<el-table-column type="index" label="序号" width="55" align="center" />
					<el-table-column prop="skuCode" label="物料编码" width="130" align="center" show-overflow-tooltip />
					<el-table-column prop="skuName" label="物料名称" min-width="140" align="center" show-overflow-tooltip />
					<el-table-column prop="batchNo" label="批次号" width="120" align="center" show-overflow-tooltip />
					<el-table-column prop="containerCode" label="容器编码" width="130" align="center" show-overflow-tooltip />
					<el-table-column prop="qty" label="库存总数" width="100" align="center" />
					<el-table-column prop="frozenQty" label="冻结数量" width="100" align="center" />
					<el-table-column prop="availableQty" label="可用数量" width="100" align="center" />
					<el-table-column prop="unit" label="单位" width="80" align="center" />
				</el-table>
				<el-alert
					v-else
					type="info"
					:closable="false"
					:title="loc.hasPallet ? '该库位是空托盘（0 库存），仍可建单盘点，完成后无差异入账。' : '该库位无托盘，创建盘点单时跳过，不参与盘点。'"
				/>
			</el-collapse-item>
		</el-collapse>
		<el-empty v-if="!state.loading && state.locations.length === 0" description="暂无可盘点的库位：所选库位无托盘，请先入库托盘" :image-size="80" />

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">关 闭</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsCheckLocationPreviewDialog">
	// ============================================================================
	// 新增盘点的「库位明细」预览弹框
	// 【用途】新增盘点不再选物料规格，改为按库位盘点；提交前先看所选范围内每个库位
	//   有哪些物料/批次、各多少数量，确认范围没选错。
	// 【数据源】GET /api/wmsLocation/board（WmsLocationBoardVo.Items 含批次/容器/总数/冻结/可用）。
	//   指定库位（scope=3）时按选中的 locationId 逐个查；全仓/库区按仓库+库区一次查。
	// 【无托盘库位】不展示（与后端一致：没有可盘点对象，建单时会被过滤）；全选都无托盘时提示先入库托盘。
	//   空托盘（有托盘、0 库存）保留并标记「空托盘（0 库存）」。
	// ============================================================================
	import { reactive } from 'vue';
	import { wmsLocationApi } from '/@/api/wms';

	interface PreviewParams {
		warehouseId?: number;
		zoneId?: number;
		locationIds?: number[];
	}

	const state = reactive({
		isShowDialog: false,
		loading: false,
		locations: [] as any[],
		activeCodes: [] as string[],
	});

	// 看板 Vo → 预览行：无托盘库位也保留（只展示，建单时跳过），并带上托盘状态
	const toLocation = (loc: any) => {
		const items = loc.items ?? [];
		const hasPallet = !!loc.hasPallet;
		return {
			code: loc.code,
			name: loc.name || '',
			items,
			hasPallet,
			totalQty: items.reduce((s: number, i: any) => s + Number(i.qty || 0), 0),
			palletText: !hasPallet ? '无托盘' : items.length ? '有托盘' : '空托盘（0 库存）',
			palletType: !hasPallet ? 'info' : items.length ? 'success' : 'warning',
		};
	};

	// 按范围拉库位库存明细
	const loadLocations = async (params: PreviewParams) => {
		state.loading = true;
		try {
			let locs: any[] = [];
			if (params.locationIds?.length) {
				// 指定库位：逐个库位直查，避免全仓扫描
				const results = await Promise.all(params.locationIds.map((id) => wmsLocationApi.getBoard({ locationId: id })));
				locs = results.flatMap((r: any) => r.data?.result ?? []);
			} else {
				const res = await wmsLocationApi.getBoard({ warehouseId: params.warehouseId, zoneId: params.zoneId || undefined });
				locs = res.data?.result ?? [];
			}
			// 只展示有托盘的库位：无托盘库位没有可盘点对象（与后端一致，建单时也会被过滤并提示先入库托盘）
			state.locations = locs.map(toLocation).filter((l: any) => l.hasPallet);
			state.activeCodes = state.locations.map((l) => l.code);
		} finally {
			state.loading = false;
		}
	};

	// 打开弹框：params = 新增表单当前选择的范围
	const openDialog = (params: PreviewParams) => {
		state.locations = [];
		state.activeCodes = [];
		state.isShowDialog = true;
		loadLocations(params);
	};

	defineExpose({ openDialog });
</script>
