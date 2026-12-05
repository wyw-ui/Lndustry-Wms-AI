<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="680px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="仓库" prop="warehouseId" :rules="[{ required: true, message: '请选择仓库', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="选择仓库" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="物料" prop="skuId" :rules="[{ required: true, message: '请选择物料', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.skuId" :api="wmsItemSkuApi" label-field="name" placeholder="选择物料" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="最低库存" prop="minStock" :rules="[{ required: true, message: '请输入最低库存', trigger: 'blur' }]">
						<el-input-number v-model="state.ruleForm.minStock" class="w100" :min="0" :step="1" :precision="0" :controls="false" placeholder="可用库存低于该值即预警（整数）" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="最高库存" prop="maxStock" :rules="[{ validator: validateMaxStock, trigger: 'blur' }]">
						<el-input-number v-model="state.ruleForm.maxStock" class="w100" :min="0" :step="1" :precision="0" :controls="false" :value-on-clear="null" placeholder="留空表示不设上限（整数）" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="StatusEnum" render-as="radio" />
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

<script lang="ts" setup name="wmsEditStockWarning">
// ============================================================================
// 库存预警配置编辑弹窗
// 约定：id 为空或 0 表示新增，否则为编辑；同仓库同物料唯一由后端校验并给出中文提示。
// 最低库存必填（0 表示不设下限）；最高库存可空（留空表示不设上限），有值时须 ≥ 最低库存。
// ============================================================================
import { reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import WmsRefSelect from '/@/views/wms/common/wmsRefSelect.vue';
import { wmsItemStockWarningApi, wmsWarehouseApi, wmsItemSkuApi } from '/@/api/wms';

const props = defineProps({ title: String });
const emits = defineEmits(['handleQuery']);

const formRef = ref();
const state = reactive({
	isShowDialog: false,
	ruleForm: {} as any,
});

// 阈值统一按整数录入：后端字段是 decimal(18,4)，历史数据/接口回填可能带小数，
// 这里转成 number 整数后再交给 el-input-number，保证输入框只显示整数（precision 对非 number 值不生效）。
const toWholeNumber = (value: any): number | null => {
	if (value === null || value === undefined || value === '') return null;
	const num = Number(value);
	return Number.isFinite(num) ? Math.round(num) : null;
};

// 打开弹窗（列表页传入整行数据或初始对象）
const openDialog = (row: any) => {
	// 先重置校验再赋值，避免 resetFields 把刚写入的值按首次打开时的初始值回滚
	formRef.value?.resetFields();
	const data = JSON.parse(JSON.stringify(row ?? {}));
	state.ruleForm = {
		status: 1,
		...data,
		minStock: toWholeNumber(data.minStock) ?? 0,
		maxStock: toWholeNumber(data.maxStock),
	};
	state.isShowDialog = true;
};

// 最高库存校验：可为空，有值时不能小于最低库存
const validateMaxStock = (_rule: any, value: any, callback: (error?: Error) => void) => {
	if (value != null && value < (state.ruleForm.minStock ?? 0)) callback(new Error('最高库存不能小于最低库存'));
	else callback();
};

// 提交：id 有值走编辑，否则走新增
const submit = () => {
	formRef.value?.validate(async (valid: boolean) => {
		if (!valid) return;
		// 提交前再兜底一次整数：min 必填（取整后 0 表示不设下限），max 清空保持 null = 不设上限
		state.ruleForm.minStock = toWholeNumber(state.ruleForm.minStock) ?? 0;
		state.ruleForm.maxStock = toWholeNumber(state.ruleForm.maxStock);
		if (state.ruleForm.id > 0) await wmsItemStockWarningApi.update(state.ruleForm);
		else await wmsItemStockWarningApi.add(state.ruleForm);

		state.isShowDialog = false;
		ElMessage.success('保存成功');
		emits('handleQuery');
	});
};

defineExpose({ openDialog });
</script>
