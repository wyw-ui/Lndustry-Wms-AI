<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1220px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Send /> </el-icon>
				<span> {{ props.title }} {{ state.preview.orderNo ? `【${state.preview.orderNo}】` : '' }} </span>
			</div>
		</template>

		<!-- 执行人：默认当前登录用户，可手选；确认上架时回写任务并带出到设备任务 -->
		<div class="mb10" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
			<span style="color: #606266">上架执行人：</span>
			<WmsUserSelect
				v-model="state.operatorUserId"
				v-model:name="state.operatorUserName"
				placeholder="选择上架执行人（默认当前登录用户）"
				width="300px"
			/>
		</div>

		<!-- 打开即按默认策略推荐；切换策略带新编码重新预览，推荐库位随之变化 -->
		<div class="mb10" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
			<span style="color: #606266">上架策略：</span>
			<WmsStrategySelect v-model="state.strategyCode" :warehouse-id="state.preview.warehouseId" :strategy-type="2" style="width: 300px" @change="loadPreview" />
			<el-button icon="ele-Refresh" :loading="state.loading" @click="loadPreview(state.strategyCode)">重新推荐</el-button>
			<span style="color: #909399; font-size: 12px">
				{{ state.strategyCode ? '当前策略：' : '默认策略：' }}{{ state.preview.strategyName || '仓库默认（空库位优先）' }}
				<span v-if="state.preview.allocationRule">（{{ state.preview.allocationRule }}）</span>
			</span>
			<el-tag v-if="state.strategyCode" size="small" type="success">推荐库位已按该策略更新</el-tag>
		</div>

		<!-- 开关：只推荐无托盘库位（无容器占用的空位），默认关闭；切换即按同一策略重新推荐 -->
		<div class="mb10" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
			<span style="color: #606266">仅无托盘库位：</span>
			<el-switch v-model="state.onlyNoPallet" @change="loadPreview(state.strategyCode)" />
			<span style="color: #909399; font-size: 12px">{{ state.onlyNoPallet ? '已开启，只查询无托盘库位进行策略推荐' : '关闭，按全部可用库位进行策略推荐' }}</span>
		</div>

		<el-alert
			class="mb20"
			type="info"
			:closable="false"
			show-icon
			title="按「物料规格重量 × 数量」对照库位最大承重（扣已占用重量）：沿推荐规则排序从前往后选库位，先尽量装满当前库位，装不下的部分才分布到后续库位；点库位可打开弹框按仓库/关键字/类型/状态/有无托盘筛选，弹框内可取消「仅无托盘库位」；合计须等于上架数量且不超承重。确认后立即按库位创建待执行设备任务，上架任务保持「上架中」，等设备执行完成才变「已完成」"
		/>

		<el-table :data="state.lines" border size="small" v-loading="state.loading" max-height="430">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column label="物料" min-width="150" show-overflow-tooltip>
				<template #default="scope">
					<span>{{ scope.row.skuCode ? `${scope.row.skuCode} ` : '' }}{{ scope.row.skuName || scope.row.skuId }}</span>
				</template>
			</el-table-column>
			<el-table-column prop="spec" label="规格" width="95" align="center" show-overflow-tooltip />
			<el-table-column label="上架数量" width="90" align="right">
				<template #default="scope">{{ scope.row.qty }} {{ scope.row.unit }}</template>
			</el-table-column>
			<el-table-column label="单件重量 / 总重" width="130" align="center">
				<template #default="scope">
					<span>{{ scope.row.unitWeight }} kg</span>
					<span style="color: #909399"> / {{ scope.row.totalWeight }} kg</span>
				</template>
			</el-table-column>
			<el-table-column prop="batchNo" label="批次号" width="105" align="center" show-overflow-tooltip />
			<!-- 库位分布：一行 = 一个目标库位 + 该库位件数/重量，可手动改/增删 -->
			<el-table-column label="库位分布（本仓库库位 / 分配件数 / 承重）" min-width="440" align="center">
				<template #default="scope">
					<div v-for="(a, i) in scope.row.allocations" :key="i" style="display: flex; align-items: center; justify-content: center; gap: 6px; padding: 2px 0">
						<WmsLocationPagePicker
							v-model="a.locationId"
							v-model:only-no-pallet="state.onlyNoPallet"
							:warehouse-id="state.preview.warehouseId"
							:display-label="locationLabel(a)"
							placeholder="选择上架库位"
							width="175px"
							@change="onLocationPicked(a, $event)"
						/>
						<el-input-number v-model="a.qty" :min="0" size="small" controls-position="right" style="width: 125px" />
						<span style="color: #909399; font-size: 12px; min-width: 150px; text-align: left">
							{{ a.qty * scope.row.unitWeight }} kg / 承重 {{ weightText(a.remainWeight) }}
						</span>
						<el-button icon="ele-Delete" text type="danger" circle @click="removeAllocation(scope.row, i)" />
					</div>
					<div style="display: flex; align-items: center; justify-content: center; gap: 10px; padding-top: 4px">
						<el-button link type="primary" icon="ele-Plus" @click="addAllocation(scope.row)">添加库位</el-button>
						<span style="font-size: 12px" :style="{ color: allocationTotal(scope.row) === Number(scope.row.qty) ? '#67c23a' : '#e6a23c' }">
							合计 {{ allocationTotal(scope.row) }} / {{ scope.row.qty }} 件
						</span>
					</div>
				</template>
			</el-table-column>
		</el-table>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" :loading="state.submitting" @click="submit">确认上架并下发设备任务</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsPutawayIssueDialog">
	// ============================================================================
	// 上架弹框（上架任务 → 上架）
	// 数据源：previewIssue 只读预览 —— 按「规格重量 × 数量 + 策略排序 + 库位剩余承重」算出的多库位分布。
	// 交互：切换策略重新推荐；库位用分页弹框按仓库/关键字/类型/状态/有无托盘筛选；分布可手动改库位/数量/增删行。
	// 落库：后端二次校验（数量守恒、仓库归属、库位剩余承重与容器件数），拆成「一行一个库位」
	//       并立即按库位创建待执行设备任务；设备任务完成后上架任务才变为已完成。
	// ============================================================================
	import { reactive } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsStrategySelect from '../../../common/wmsStrategySelect.vue';
	import WmsLocationPagePicker from '../../../common/wmsLocationPagePicker.vue';
	import WmsUserSelect from '../../../common/wmsUserSelect.vue';
	import { useWmsCurrentUser } from '../../../common/wmsCurrentUser';
	import { wmsPutawayTaskApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handle-query']);

	const state = reactive({
		isShowDialog: false,
		loading: false,
		submitting: false,
		taskId: 0 as number,
		preview: {} as any,
		lines: [] as any[],
		// 当前选中的上架策略编码（空 = 后端按优先级解析默认策略）
		strategyCode: '' as string,
		// 弹框开关：只查询无托盘库位进行策略推荐，默认关闭
		onlyNoPallet: false as boolean,
		// 上架执行人（默认当前登录用户，可手选；Id 保留字符串避免雪花Id丢精度）
		operatorUserId: '' as string,
		operatorUserName: '' as string,
	});
	const currentUser = useWmsCurrentUser();

	// -1 = 库位未配置最大承重（不限）
	const weightText = (w: any) => (w == null ? '待校验' : w < 0 ? '不限' : `${w} kg`);
	const allocationTotal = (row: any) => row.allocations.reduce((sum: number, a: any) => sum + Number(a.qty || 0), 0);
	// 默认策略推荐与弹框重选统一显示「库位编码（库位名称）」
	const locationLabel = (a: any) => {
		const code = a?.locationCode ? String(a.locationCode) : '';
		const name = a?.locationName ? String(a.locationName) : '';
		return code && name ? `${code}（${name}）` : code || name || '';
	};

	// 拉预览：code 为空 = 后端取该仓库默认（优先级最高）的上架策略
	const loadPreview = async (code = '') => {
		state.loading = true;
		try {
			const res = await wmsPutawayTaskApi.previewIssue(state.taskId, code || undefined, 3, state.onlyNoPallet);
			state.preview = res.data?.result ?? {};
			state.lines = (state.preview.details ?? []).map((d: any) => ({
				detailId: d.detailId,
				skuId: d.skuId,
				skuCode: d.skuCode,
				skuName: d.skuName,
				spec: d.spec,
				unit: d.unit,
				qty: d.qty,
				unitWeight: d.unitWeight,
				totalWeight: d.totalWeight,
				batchNo: d.batchNo,
				// 策略库位分布：哪几个库位、各放多少件/多少 kg、分配前剩余承重
				allocations: (d.allocations ?? []).map((a: any) => ({ ...a })),
			}));
		} finally {
			state.loading = false;
		}
	};

	// 手动增删库位分布行（后端会校验实际承重与仓库归属）
	const addAllocation = (row: any) => row.allocations.push({ locationId: undefined, locationCode: '', locationName: '', qty: 0, remainWeight: null, remainCapacity: null });
	const removeAllocation = (row: any, index: number) => row.allocations.splice(index, 1);

	// 弹框重选库位后同步展示文案、清空旧承重提示，提交时由后端按新库位复核承载与件数
	const onLocationPicked = (allocation: any, picked: any) => {
		allocation.locationCode = picked?.code ?? '';
		allocation.locationName = picked?.name ?? '';
		allocation.remainWeight = null;
		allocation.remainCapacity = null;
	};

	// 打开弹框：记录任务上下文（含仓库Id，用于库位弹框过滤），执行人已有则回显、否则默认当前用户，再按默认策略预览
	const openDialog = async (row: any) => {
		state.taskId = row.id;
		state.strategyCode = '';
		state.onlyNoPallet = false;
		state.operatorUserId = String(row.operatorUserId ?? currentUser.id ?? '');
		state.operatorUserName = row.operatorUserName || currentUser.name || '';
		state.preview = { ...row };
		state.lines = [];
		state.isShowDialog = true;
		await loadPreview();
	};

	// 确认上架：提交弹框最终确认的分布，后端二次校验、拆分明细并创建库位设备任务
	const submit = async () => {
		if (!state.lines.length) return ElMessage.warning('该任务没有可分配的上架明细');
		for (const l of state.lines) {
			const name = l.skuName || l.skuId;
			if (!l.allocations.length) return ElMessage.warning(`【${name}】还没有分配入库库位`);
			if (l.allocations.some((a: any) => !a.locationId)) return ElMessage.warning(`【${name}】存在未选择的目标库位`);
			if (l.allocations.some((a: any) => Number(a.qty) <= 0)) return ElMessage.warning(`【${name}】分配数量必须大于 0`);
			const sum = allocationTotal(l);
			if (Math.abs(sum - Number(l.qty)) > 1e-6) return ElMessage.warning(`【${name}】分配数量合计 ${sum} 与上架数量 ${l.qty} 不一致`);
		}

		if (!state.operatorUserId) return ElMessage.warning('请选择上架执行人');

		state.submitting = true;
		try {
			await wmsPutawayTaskApi.issue({
				id: state.taskId,
				strategyCode: state.strategyCode || '',
				onlyNoPallet: state.onlyNoPallet,
				operatorUserId: state.operatorUserId,
				operatorUserName: state.operatorUserName.trim(),
				allocations: state.lines.map((l) => ({
					detailId: l.detailId,
					lines: l.allocations.map((a: any) => ({ locationId: a.locationId, qty: a.qty })),
				})),
			});
			state.isShowDialog = false;
			ElMessage.success('已创建库位设备任务，请在任务中心下发并执行');
			emits('handle-query');
		} finally {
			state.submitting = false;
		}
	};

	defineExpose({ openDialog });
</script>
