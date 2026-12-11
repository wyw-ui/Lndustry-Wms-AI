<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="700px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<!-- 盘点按库位生成明细：不再选择物料规格，提交前可预览所选范围内每个库位的物料数量 -->
		<el-alert
			type="info"
			:closable="false"
			show-icon
			title="按库位盘点：明细由所选范围（仓库 / 库区 / 库位）内「有托盘」库位（含空托盘）的当前装载明细自动快照生成，无需选择物料规格；全仓/库区会自动跳过无托盘库位，指定库位下拉只列本仓库有托盘的库位。可点「库位明细」预览。"
			style="margin-bottom: 12px"
		/>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="盘点名称" prop="name" :rules="[{ required: true, message: '盘点名称不能为空', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.name" placeholder="如 三季度全仓盘点" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="仓库" prop="warehouseId" :rules="[{ required: true, message: '请选择仓库', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" placeholder="请选择仓库" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="盘点范围" prop="scope" :rules="[{ required: true, message: '请选择盘点范围', trigger: 'change' }]">
						<g-sys-dict v-model="state.ruleForm.scope" code="WmsCheckScopeEnum" render-as="select" placeholder="请选择" style="width: 100%" />
					</el-form-item>
				</el-col>
				<!-- 指定库区盘点：scope=2 时才需要；库区按所选仓库级联过滤 -->
				<el-col v-if="isZoneScope" :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="库区" prop="zoneId" :rules="[{ required: true, message: '请选择库区', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.zoneId" :api="wmsZoneApi" :params="{ warehouseId: state.ruleForm.warehouseId }" placeholder="请选择库区" />
					</el-form-item>
				</el-col>
				<!-- 指定库位盘点：scope=3 时才需要，仓库下手动多选库位；
				     下拉只列本仓库有托盘的库位（空托盘也能盘，不校验库存） -->
				<el-col v-if="isLocationScope" :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="库位" prop="locationIds" :rules="[{ required: true, type: 'array', min: 1, message: '请选择库位', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.locationIds" multiple :api="wmsCheckLocationApi" label-field="code" :params="{ warehouseId: state.ruleForm.warehouseId }" placeholder="请选择库位（有托盘，可多选）" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="备注">
						<el-input v-model="state.ruleForm.remark" placeholder="备注" clearable />
					</el-form-item>
				</el-col>
			</el-row>
		</el-form>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button icon="ele-View" @click="openPreview">库位明细</el-button>
				<el-button type="primary" @click="submit" v-auth="'wmsCheckOrder:add'">确 定</el-button>
			</span>
		</template>

	</el-dialog>

	<!-- 库位明细预览弹框：与新增弹框平级，避免嵌套 dialog 的遮罩 / z-index 问题 -->
	<CheckLocationPreviewDialog ref="previewRef" />
</template>

<script lang="ts" setup name="wmsEditCheck">
	// ============================================================================
	// 盘点单新增弹窗（原型：库存管理 → 盘点管理 → 新增盘点）
	// 盘点范围决定选库区还是多选库位：1=全仓 2=指定库区 3=指定库位（多选）。
	// 【按库位盘点】不再提供「物料规格」多选：后端按范围找到库位后，把各库位的装载明细
	//   快照成盘点明细（账面数 = 快照值），单据状态为「待盘点」。
	// 【指定库位下拉】走专用接口 getCheckOrderLocations：只列本仓库「有托盘」的库位，
	//   空托盘也能盘，因此不校验库存；切换仓库时下拉随 params 自动重查。
	// 「库位明细」按钮用来在提交前预览所选范围内每个库位的物料及数量，避免范围选错。
	// ============================================================================
	import { computed, reactive, ref, watch } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import CheckLocationPreviewDialog from './checkLocationPreviewDialog.vue';
	import { wmsCheckOrderApi, wmsWarehouseApi, wmsZoneApi, wmsCheckLocationApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const previewRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
	});

	// 盘点范围（见 WmsCheckScopeEnum：1=全仓 2=指定库区 3=指定库位）
	const isZoneScope = computed(() => Number(state.ruleForm?.scope) === 2);
	const isLocationScope = computed(() => Number(state.ruleForm?.scope) === 3);

	// 换仓库后清掉旧仓库的库区/库位选择，避免带着上一个仓库的范围提交
	watch(
		() => state.ruleForm?.warehouseId,
		() => {
			state.ruleForm.zoneId = undefined;
			state.ruleForm.locationIds = [];
		}
	);

	// 范围切回全仓/库区时清掉库位多选，防止残留值被带入提交
	watch(
		() => state.ruleForm?.scope,
		(val) => {
			if (Number(val) !== 3) state.ruleForm.locationIds = [];
		}
	);

	// 打开弹窗：默认全仓盘点
	const openDialog = (row?: any) => {
		state.ruleForm = {
			name: row?.name ?? row?.Name ?? undefined,
			warehouseId: row?.warehouseId ?? row?.WarehouseId ?? undefined,
			scope: row?.scope ?? row?.Scope ?? 1,
			zoneId: row?.zoneId ?? undefined,
			locationIds: row?.locationIds ?? [],
			remark: row?.remark ?? row?.Remark ?? undefined,
		};
		state.isShowDialog = true;
		formRef.value?.resetFields();
	};

	// 「库位明细」：按当前选择的范围预览各库位物料数量
	const openPreview = () => {
		if (!state.ruleForm.warehouseId) return ElMessage.warning('请先选择仓库');
		previewRef.value?.openDialog({
			warehouseId: state.ruleForm.warehouseId,
			zoneId: isZoneScope.value ? state.ruleForm.zoneId : undefined,
			locationIds: isLocationScope.value ? state.ruleForm.locationIds : [],
		});
	};

	// 提交：新增盘点单（后端按范围把库位库存快照成盘点明细）
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			await wmsCheckOrderApi.add({
				name: state.ruleForm.name,
				warehouseId: state.ruleForm.warehouseId,
				scope: state.ruleForm.scope,
				zoneId: isZoneScope.value ? state.ruleForm.zoneId : undefined,
				locationIds: isLocationScope.value ? state.ruleForm.locationIds : undefined,
				remark: state.ruleForm.remark,
			});

			state.isShowDialog = false;
			ElMessage.success('盘点单已创建');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
