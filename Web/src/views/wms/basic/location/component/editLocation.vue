<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="700px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属仓库" prop="warehouseId" :rules="[{ required: true, message: '所属仓库不能为空', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="请选择仓库" @update:modelValue="onWarehouseChange" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属巷道" prop="aisleId" :rules="[{ required: true, message: '所属巷道不能为空', trigger: 'change' }]">
						<!-- 级联：巷道下拉只列当前所选仓库的巷道（与库区同款，仓库未选则返回全部） -->
						<WmsRefSelect v-model="state.ruleForm.aisleId" :api="wmsAisleApi" :params="{ warehouseId: state.ruleForm.warehouseId }" label-field="name" placeholder="请选择巷道" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属库区" prop="zoneId">
						<!-- 级联：库区下拉只列当前所选仓库的库区（仓库未选则返回全部） -->
						<WmsRefSelect v-model="state.ruleForm.zoneId" :api="wmsZoneApi" :params="{ warehouseId: state.ruleForm.warehouseId }" label-field="name" placeholder="可不选（未划分库区）" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="库位编码" prop="code" :rules="[{ required: true, message: '库位编码不能为空', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.code" placeholder="如 A01-01-02" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="库位名称" prop="name">
						<el-input v-model="state.ruleForm.name" placeholder="可空，如 A01 列1 层2" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="库位类型" prop="locationType">
						<g-sys-dict v-model="state.ruleForm.locationType" code="wms_location_type" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="库位状态" prop="status">
						<g-sys-dict v-model="state.ruleForm.status" code="wms_location_status" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="排号" prop="rowNo">
						<el-input-number v-model="state.ruleForm.rowNo" class="w100" :min="0" placeholder="可选" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="列号" prop="colNo">
						<el-input-number v-model="state.ruleForm.colNo" class="w100" :min="0" placeholder="可选" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="层号" prop="layerNo">
						<el-input-number v-model="state.ruleForm.layerNo" class="w100" :min="0" placeholder="可选" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="最大承重(kg)" prop="maxWeight">
						<el-input-number v-model="state.ruleForm.maxWeight" class="w100" :min="0" :precision="3" placeholder="可选" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="最大容积(m³)" prop="maxVolume">
						<el-input-number v-model="state.ruleForm.maxVolume" class="w100" :min="0" :precision="3" placeholder="可选" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="备注">
						<el-input v-model="state.ruleForm.remark" placeholder="备注" clearable />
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

<script lang="ts" setup name="wmsEditLocation">
	// ============================================================================
	// 库位编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 【新版模型】巷道为必选（库位必属一个物理巷道），库区可选；
	// 类型/状态为字符串契约值，走手写字典 wms_location_type / wms_location_status。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import { wmsLocationApi, wmsWarehouseApi, wmsZoneApi, wmsAisleApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	// 表单模型：显式列出用到的字段——原先 ruleForm 是 {} as any，IDE 解析不到属性会报
	// Unresolved variable（maxWeight/maxVolume/rowNo/colNo/layerNo 等）；下拉/可选输入为可选字段
	interface LocationForm {
		id?: any;
		warehouseId?: any;
		aisleId?: any;
		zoneId?: any;
		code?: string;
		name?: string;
		locationType?: any;
		status?: any;
		rowNo?: number;
		colNo?: number;
		layerNo?: number;
		maxWeight?: number;
		maxVolume?: number;
		remark?: string;
	}

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as LocationForm,
	});

	// 打开弹窗（列表页传入整行数据或初始对象）
	const openDialog = (row: any) => {
		// 先重置校验再赋值，避免 resetFields 把刚写入的值按首次打开时的初始值回滚（Element Plus initialValue 只捕获一次）
		formRef.value?.resetFields();
		state.ruleForm = JSON.parse(JSON.stringify(row));
		state.isShowDialog = true;
	};

	// 用户手动切换仓库 → 已选库区/巷道都属于原仓库，清掉重选
	// 只在用户操作时触发（程序回填不会 emit），编辑打开时不会误清已回填的值
	const onWarehouseChange = () => {
		state.ruleForm.zoneId = undefined;
		state.ruleForm.aisleId = undefined;
	};

	// 提交：id 有值走编辑，否则走新增
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			if (state.ruleForm.id > 0) await wmsLocationApi.update(state.ruleForm);
			else await wmsLocationApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
