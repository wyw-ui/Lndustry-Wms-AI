<template>
	<el-dialog v-model="visible" title="设备任务下发" width="980px" draggable :close-on-click-modal="false" append-to-body>
		<div v-loading="loading" class="tsd-body">
			<div class="tsd-head">
				<span>任务单号：<b>{{ pre.taskNo || '-' }}</b></span>
				<span>目标库位：{{ pre.targetLocationCode || '-' }} {{ pre.targetLocationName ? `（${pre.targetLocationName}）` : '' }}</span>
				<span v-if="pre.isDoubleDepth">双深库位：{{ pre.targetDepthNo === 2 ? '深位' : '浅位' }}</span>
			</div>

			<el-alert v-if="pre.reason" :title="pre.reason" :type="pre.needClearPallet ? 'warning' : 'info'" show-icon :closable="false" class="mb10" />

			<!-- ① 前置托盘处理：有托盘先出库/移库，完成后再下发原入库任务 -->
			<div v-if="pre.needClearPallet">
				<div class="tsd-section-title">当前托盘信息</div>
				<div class="tsd-pallet">
					<span>托盘编码：{{ pre.pallet?.code || '-' }}</span>
					<span v-if="pre.pallet">状态：<g-sys-dict v-model="pre.pallet.status" code="WmsContainerStatusEnum" /></span>
					<span v-else>状态：-</span>
					<span>是否在库：{{ pre.pallet?.inLocation ? '是' : '否' }}</span>
					<span>所在库位：{{ pre.pallet?.locationCode || '-' }}</span>
					<el-tag :type="pre.pallet?.inLocation ? 'warning' : 'success'" size="small">
						{{ pre.pallet?.inLocation ? '占用中' : '未占用' }}
					</el-tag>
				</div>
				<div class="tsd-section-title">当前托盘物料</div>
				<el-table :data="pre.palletMaterials || []" border size="small" show-overflow-tooltip class="mb10">
					<el-table-column prop="skuCode" label="物料编码" width="130" />
					<el-table-column prop="skuName" label="物料名称" min-width="130" />
					<el-table-column prop="specDesc" label="规格" min-width="120" />
					<el-table-column prop="batchNo" label="批次" width="120" />
					<el-table-column prop="qty" label="数量" width="90" />
					<el-table-column prop="lockedQty" label="锁定量" width="90" />
					<el-table-column prop="availableQty" label="可用量" width="90" />
				</el-table>

				<div v-if="pre.needMovePallet" class="tsd-form">
					<span>移库目标库位（深位优先）：</span>
					<el-select v-model="moveTargetId" placeholder="请选择移库目标库位" style="width: 280px">
						<el-option
							v-for="t in pre.moveTargets || []"
							:key="t.locationId"
							:label="`${t.code} ${t.name ? `（${t.name}）` : ''} ${t.depthNo === 2 ? '[深位]' : ''}`"
							:value="t.locationId"
						/>
					</el-select>
				</div>
			</div>

			<!-- ② 可直接下发：出库只展示；入库可修改/选择托盘 -->
			<div v-else-if="pre.canStart">
				<div v-if="pre.pallet" class="tsd-pallet">
					<span>托盘编码：{{ pre.pallet.code }}</span>
					<span>状态：<g-sys-dict v-model="pre.pallet.status" code="WmsContainerStatusEnum" /></span>
					<span>是否在库：{{ pre.pallet.inLocation ? '是' : '否' }}</span>
					<span>所在库位：{{ pre.pallet.locationCode || '-' }}</span>
				</div>

				<div class="tsd-section-title">托盘中物料</div>
				<el-table :data="pre.palletMaterials || []" border size="small" show-overflow-tooltip class="mb10">
					<el-table-column prop="skuCode" label="物料编码" width="130" />
					<el-table-column prop="skuName" label="物料名称" min-width="130" />
					<el-table-column prop="specDesc" label="规格" min-width="120" />
					<el-table-column prop="batchNo" label="批次" width="120" />
					<el-table-column prop="qty" label="数量" width="90" />
					<el-table-column prop="lockedQty" label="锁定量" width="90" />
					<el-table-column prop="availableQty" label="可用量" width="90" />
				</el-table>

				<div class="tsd-section-title">任务要作业物料</div>
				<el-table :data="pre.materials || []" border size="small" show-overflow-tooltip class="mb10">
					<el-table-column prop="skuCode" label="物料编码" width="130" />
					<el-table-column prop="skuName" label="物料名称" min-width="130" />
					<el-table-column prop="specDesc" label="规格" min-width="120" />
					<el-table-column prop="batchNo" label="批次" width="120" />
					<el-table-column prop="qty" label="数量" width="90" />
				</el-table>

				<div v-if="isInbound" class="tsd-form">
					<span>本次入库托盘：</span>
					<el-input v-model="containerCode" placeholder="请输入托盘编码（必填）" clearable style="width: 180px" />
					<WmsContainerPagePicker v-model="containerCode" :warehouse-id="pre.warehouseId" />
					<span class="tsd-tip">默认取任务明细配置托盘，可修改或弹框选择；任务明细配置托盘：{{ pre.defaultContainerCode || '未配置' }}</span>
				</div>
			</div>

			<div v-else class="tsd-empty">当前任务暂不可下发</div>
		</div>

		<template #footer>
			<el-button @click="visible = false">{{ pre.needClearPallet || pre.canStart ? '取 消' : '关 闭' }}</el-button>
			<el-button
				v-if="pre.needClearPallet"
				type="primary"
				:loading="acting"
				:disabled="pre.needMovePallet && !moveTargetId"
				@click="createClearTask"
			>
				创建前置托盘{{ pre.needMovePallet ? '移库' : '出库' }}任务
			</el-button>
			<el-button v-else-if="pre.canStart" type="primary" :loading="acting" @click="confirmStart">确认下发</el-button>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="taskStartDialog">
// 设备任务下发弹框：预检后按出库/入库展示；入库有托盘先创建前置任务，无托盘可输入/选择托盘。
import { computed, reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import WmsContainerPagePicker from '../../../common/wmsContainerPagePicker.vue';
import { wmsTaskApi } from '/@/api/wms';

const emit = defineEmits(['done']);
const visible = ref(false);
const loading = ref(false);
const acting = ref(false);
const containerCode = ref('');
const moveTargetId = ref<number | undefined>(undefined);
const state = reactive({ pre: {} as any });
const pre = computed(() => state.pre);
const isInbound = computed(() => pre.value.optType === 0);

const open = async (row: any) => {
	state.pre = {};
	containerCode.value = '';
	moveTargetId.value = undefined;
	visible.value = true;
	loading.value = true;
	try {
		const res = await wmsTaskApi.preflightStart(row.id);
		state.pre = res.data?.result ?? {};
		// 任务明细有容器编码时默认带入；明细没有时保持为空，由用户输入/选择
		containerCode.value = String(state.pre.defaultContainerCode || '').trim();
		moveTargetId.value = state.pre.moveTargets?.[0]?.locationId ?? undefined;
	} finally {
		loading.value = false;
	}
};

const createClearTask = async () => {
	if (state.pre.needMovePallet && !moveTargetId.value) return ElMessage.warning('请选择移库目标库位');
	acting.value = true;
	try {
		await wmsTaskApi.clearPalletForInbound({
			id: state.pre.taskId,
			moveTargetLocationId: moveTargetId.value,
		});
		ElMessage.success('前置托盘任务已创建并执行');
		visible.value = false;
		emit('done');
	} finally {
		acting.value = false;
	}
};

const confirmStart = async () => {
	if (isInbound.value && !String(containerCode.value || '').trim())
		return ElMessage.warning('请输入或选择本次入库托盘编码');
	acting.value = true;
	try {
		await wmsTaskApi.startDispatch({
			id: state.pre.taskId,
			containerCode: isInbound.value ? containerCode.value : undefined,
		});
		ElMessage.success('任务已下发');
		visible.value = false;
		emit('done');
	} finally {
		acting.value = false;
	}
};

defineExpose({ open });
</script>

<style scoped lang="scss">
.mb10 { margin-bottom: 10px; }
.tsd-body { min-height: 180px; }
.tsd-head { display: flex; gap: 24px; flex-wrap: wrap; margin-bottom: 10px; color: #606266; font-size: 13px; }
.tsd-pallet { display: flex; gap: 18px; align-items: center; flex-wrap: wrap; padding: 10px; margin-bottom: 10px; background: #f8f8f8; border-radius: 4px; font-size: 13px; }
.tsd-section-title { margin: 8px 0; font-weight: 600; color: #303133; }
.tsd-form { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 12px; }
.tsd-tip { color: #909399; font-size: 12px; }
.tsd-empty { padding: 30px 0; text-align: center; color: #909399; }
</style>
