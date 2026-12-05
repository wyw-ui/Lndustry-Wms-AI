<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="700px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> 批量生成容器 </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<!-- 规则说明：数据源是库位表，一个库位生成一个容器 -->
			<el-row :gutter="35">
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-alert type="info" :closable="false" show-icon title="按库位生成：按下列条件过滤库位，每个库位生成一个容器（编码 = 前缀 + 库位编码）；已存在的编码自动跳过，可重复执行补缺" />
				</el-col>

				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属仓库">
						<!-- 三个范围条件均可不选：不选 = 全部；仓库变化时清掉旧的库区/巷道 -->
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" label-field="name" clearable placeholder="全部仓库" @update:modelValue="onWarehouseChange" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属库区">
						<!-- 级联：按所选仓库过滤库区（params 变化 WmsRefSelect 自动重拉） -->
						<WmsRefSelect v-model="state.ruleForm.zoneId" :api="wmsZoneApi" :params="{ warehouseId: state.ruleForm.warehouseId }" label-field="name" clearable placeholder="全部库区" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属巷道">
						<WmsRefSelect v-model="state.ruleForm.aisleId" :api="aisleApi" :params="{ warehouseId: state.ruleForm.warehouseId }" label-field="name" clearable placeholder="全部巷道" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="编码前缀">
						<el-input v-model="state.ruleForm.codePrefix" placeholder="拼在库位编码前，如 TP_（可空）" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="容器类型">
						<g-sys-dict v-model="state.ruleForm.containerType" code="WmsContainerTypeEnum" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="容器状态">
						<!-- 本批容器的初始状态，不再写死为「空闲」 -->
						<g-sys-dict v-model="state.ruleForm.status" code="WmsContainerStatusEnum" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="额定载重(kg)">
						<el-input-number v-model="state.ruleForm.loadWeight" class="w100" :min="0" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="是否在对应库位">
						<el-radio-group v-model="state.ruleForm.inLocation">
							<el-radio-button :value="true">在库位</el-radio-button>
							<el-radio-button :value="false">不在库位</el-radio-button>
						</el-radio-group>
					</el-form-item>
				</el-col>
				<!-- 长宽高：整批容器共用尺寸，留空 = 不设置 -->
				<el-col :xs="24" :sm="8" :md="8" :lg="8" :xl="8" class="mb20">
					<el-form-item label="长(mm)">
						<el-input-number v-model="state.ruleForm.containerLong" class="w100" :min="0" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="8" :md="8" :lg="8" :xl="8" class="mb20">
					<el-form-item label="宽(mm)">
						<el-input-number v-model="state.ruleForm.containerWide" class="w100" :min="0" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="8" :md="8" :lg="8" :xl="8" class="mb20">
					<el-form-item label="高(mm)">
						<el-input-number v-model="state.ruleForm.containerHeight" class="w100" :min="0" />
					</el-form-item>
				</el-col>

				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="备注">
						<el-input v-model="state.ruleForm.remark" placeholder="备注（应用到本批容器）" clearable />
					</el-form-item>
				</el-col>
			</el-row>
		</el-form>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="submit">确 定</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsBatchContainer">
// ============================================================================
// 容器批量生成弹窗
// 【数据源】库位表现有数据：按 仓库/库区/巷道（均可不选，不选=全部）过滤库位，
//          每个库位生成一个容器：编码 = 前缀 + 库位编码，名称取库位名称。
// 【参数】类型/状态/载重/长宽高/备注整批共用；「是否在对应库位」决定容器是否落在该库位：
//          在库位 → 写 LocationCode + CurrentLocationId；不在库位 → 两者留空。
// 【级联】仓库变化时清掉旧的库区/巷道（update:modelValue 只在手动选择时触发，
//        openDialog 程序回填不会误清）。
// ============================================================================
import { nextTick, reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import WmsRefSelect from '../../../common/wmsRefSelect.vue';
import { wmsContainerApi, wmsWarehouseApi, wmsZoneApi, wmsAisleApi } from '/@/api/wms';

const emits = defineEmits(['handleQuery']);

// 表单模型：显式字段避免 IDE 报 Unresolved variable
interface BatchContainerForm {
	containerType: number;
	status: number;
	loadWeight: number;
	containerLong?: number;
	containerWide?: number;
	containerHeight?: number;
	inLocation: boolean;
	codePrefix: string;
	remark?: string;
	warehouseId?: any;
	zoneId?: any;
	aisleId?: any;
}

const formRef = ref();
const state = reactive({
	isShowDialog: false,
	ruleForm: {} as BatchContainerForm,
});

// 巷道下拉：按当前所选仓库过滤（组件靠 params 变化自动重拉，空则列全部）
const aisleApi = { getList: (params?: { warehouseId?: number }) => wmsAisleApi.getListByWarehouse(params?.warehouseId) };

// 弹窗默认值：类型托盘 / 状态空闲 / 载重 1000 / 在库位（沿用旧行为：每个库位放一个容器）
const createDefaultForm = (): BatchContainerForm => ({
	containerType: 1,
	status: 1,
	loadWeight: 1000,
	inLocation: true,
	codePrefix: '',
});

// 切换仓库：原已选库区/巷道属于旧仓库，清掉重选
const onWarehouseChange = () => {
	state.ruleForm.zoneId = undefined;
	state.ruleForm.aisleId = undefined;
};

// 打开弹窗：范围条件留空 = 全部库位
const openDialog = () => {
	state.ruleForm = createDefaultForm();
	state.isShowDialog = true;
	// 先赋值再清校验（resetFields 会按初始值回滚数据，此处只清校验状态）
	nextTick(() => formRef.value?.clearValidate());
};

// 提交入参归一化：范围条件空值按 0（不选=全部），尺寸 0/空按「不设置」提交
const buildPayload = () => ({
	...state.ruleForm,
	warehouseId: state.ruleForm.warehouseId || 0,
	zoneId: state.ruleForm.zoneId || 0,
	aisleId: state.ruleForm.aisleId || 0,
	containerLong: state.ruleForm.containerLong || undefined,
	containerWide: state.ruleForm.containerWide || undefined,
	containerHeight: state.ruleForm.containerHeight || undefined,
});

// 提交批量生成，后端返回本次新生成数量
const submit = () => {
	formRef.value?.validate(async (valid: boolean) => {
		if (!valid) return;
		await wmsContainerApi.batchAdd(buildPayload());

		state.isShowDialog = false;
		ElMessage.success('批量生成成功');
		emits('handleQuery');
	});
};

defineExpose({ openDialog });
</script>
