<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="720px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<el-alert
			class="mb20"
			type="info"
			:closable="false"
			show-icon
			title="整托移库＝移动托盘，不改库存：先选仓库 → 源库位只列「有托盘」的库位，目标库位只列「无托盘、无散货」的库位（深位还会校验前位未被托盘阻挡）；托盘上有装载内容时才同步库存位置，空托盘只搬托盘。"
		/>

		<el-form :model="state.ruleForm" ref="formRef" label-width="90px">
			<el-form-item label="仓库" prop="warehouseId" :rules="[{ required: true, message: '请选择仓库', trigger: 'change' }]">
				<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" placeholder="请选择仓库" @change="onWarehouseChange" />
			</el-form-item>

			<!-- 源库位：本仓库「有托盘」的库位（整托移动只能从托盘位出发）；改为弹框分页表格，便于大量库位中筛选 -->
			<el-form-item label="源库位" prop="locationId" :rules="[{ required: true, message: '请选择源库位', trigger: 'change' }]">
				<WmsLocationPicker
					v-model="state.ruleForm.locationId"
					:options="state.sourceOptions"
					:warehouse-name="state.warehouseName"
					title="选择源库位（有托盘）"
					:placeholder="state.ruleForm.warehouseId ? '点击选择源库位（有托盘）' : '请先选择仓库'"
					:disabled="!state.ruleForm.warehouseId"
					@change="onSourceChange"
				/>
			</el-form-item>

			<!-- 目标库位：本仓库「无托盘、无散货」的库位；深位要求前位无托盘（后端共用 FilterMoveTargetsAsync 规则） -->
			<el-form-item label="目标库位" prop="targetLocationId" :rules="[{ required: true, message: '请选择目标库位', trigger: 'change' }]">
				<WmsLocationPicker
					v-model="state.ruleForm.targetLocationId"
					:options="state.targetOptions"
					:warehouse-name="state.warehouseName"
					title="选择目标库位（空库位）"
					:placeholder="state.ruleForm.warehouseId ? '点击选择目标库位（空库位）' : '请先选择仓库'"
					:disabled="!state.ruleForm.warehouseId"
				/>
			</el-form-item>

			<el-form-item label="操作说明">
				<el-input v-model="state.ruleForm.remark" type="textarea" :rows="2" placeholder="操作说明" clearable />
			</el-form-item>
		</el-form>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="submit" v-auth="'wmsMoveOrder:add'">创建移库单</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsEditMoveOrder">
	// ============================================================================
	// 移库单新增弹窗（整托移动 · 2026-11）
	//
	// 【库位选择规则（后端统一，见 WmsLocationService）】
	//   源库位：/getMoveSources?warehouseId=  → 本仓库「有托盘」的库位（current_location_id 命中且未锁定）
	//   目标库位：/getMoveTargetsByWarehouse   → 本仓库「无托盘、无散货」且可用的库位；
	//            双深后位（DepthNo=2）会剔除「同巷道行列层前位已有托盘」的库位（取放会被挡住）
	//   两者复用 Move 执行的同一套校验（FilterMoveTargetsAsync），保证「能选到 = 能移成」。
	//   选中仓库后按上述接口加载候选，交给 WmsLocationPicker 以「弹框表格 + 搜索 + 分页」方式单选，
	//   便于大量库位中快速定位；筛选在组件内本地完成，业务过滤约束不受影响。
	//
	// 【表单只保留】仓库 / 源库位 / 目标库位 / 操作说明：明细由后端按源库位托盘装载明细生成，
	//   不选物料、不填批次/容器/数量（整托移动不允许部分搬）。
	//   【空托盘也能移】源库位只有托盘没有装载内容时，后端生成 1 行占位明细（SkuId=0/Qty=0，只记容器编码），
	//   执行时只改托盘所在库位，不刷新库存统计、不写移库流水。
	//
	// 【流程】提交 → 待审核；列表审核通过 → 生成设备任务（待执行）→ 设备完成后搬货并回写已完成。
	// ============================================================================
	import { reactive, ref, watch } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import WmsLocationPicker from '../../../common/wmsLocationPicker.vue';
	import { wmsMovementApi, wmsWarehouseApi, wmsLocationApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
		// 源/目标库位候选（随仓库加载，传给 WmsLocationPicker 做本地筛选+分页+单选）
		sourceOptions: [] as any[],
		targetOptions: [] as any[],
		// 当前选中的仓库名称：传给库位弹框展示「归属仓库」，避免弹框里看不出属于哪个仓
		warehouseName: '' as string,
	});

	// 仓库选中/切换：同步仓库名称（WmsRefSelect 的 change 抛整行，清空时为 undefined）
	const onWarehouseChange = (row: any) => {
		state.warehouseName = row?.name ?? '';
	};

	// 按仓库拉源/目标候选（仓库未选则直接清空）
	const loadLocations = async (warehouseId?: number) => {
		state.sourceOptions = [];
		state.targetOptions = [];
		if (!warehouseId) return;
		const [source, target] = await Promise.all([
			wmsLocationApi.getMoveSources(warehouseId),
			wmsLocationApi.getMoveTargetsByWarehouse(warehouseId),
		]);
		state.sourceOptions = source.data?.result ?? [];
		state.targetOptions = target.data?.result ?? [];
	};

	// 切换仓库：清空已选源/目标并重拉（避免用上一个仓库的库位建单）。
	// 注意：不能用 old !== undefined 守卫 —— 首次打开弹窗选第一个仓库时 old 就是 undefined，
	// 会导致源/目标库位下拉一直是空的，操作员必须再切一次仓库才能看到库位。
	// loadLocations(undefined) 内部只清空选项、不发请求，所以 openDialog 重置不会误触发接口。
	watch(
		() => state.ruleForm.warehouseId,
		async (id) => {
			state.ruleForm.locationId = undefined;
			state.ruleForm.targetLocationId = undefined;
			if (!id) state.warehouseName = '';
			await loadLocations(id);
		}
	);

	// 源库位变化：目标清空（目标列表本身已排除有托盘库位，这里只是让用户重新确认）
	const onSourceChange = () => {
		state.ruleForm.targetLocationId = undefined;
	};

	const openDialog = (row?: any) => {
		state.ruleForm = {
			type: row?.type ?? 1,
			warehouseId: row?.warehouseId ?? undefined,
			locationId: row?.locationId ?? undefined,
			targetLocationId: row?.targetLocationId ?? undefined,
			remark: row?.remark ?? undefined,
		};
		state.sourceOptions = [];
		state.targetOptions = [];
		state.warehouseName = '';
		state.isShowDialog = true;
		formRef.value?.resetFields();
	};

	// 提交：只传「源库位 → 目标库位」，明细由后端按容器装载明细生成
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			if (!state.ruleForm.warehouseId) return ElMessage.warning('请选择仓库');
			if (!state.ruleForm.locationId) return ElMessage.warning('请选择源库位');
			if (!state.ruleForm.targetLocationId) return ElMessage.warning('请选择目标库位');
			if (state.ruleForm.locationId === state.ruleForm.targetLocationId) return ElMessage.warning('源库位与目标库位不能相同');

			await wmsMovementApi.add({
				type: 1,
				warehouseId: state.ruleForm.warehouseId,
				remark: state.ruleForm.remark,
				details: [{ locationId: state.ruleForm.locationId, targetLocationId: state.ruleForm.targetLocationId }],
			});

			state.isShowDialog = false;
			ElMessage.success('移库单已创建，待审核');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
