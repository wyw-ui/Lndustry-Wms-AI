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
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="请选择仓库" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<!-- 编码非必填：留空时后端按巷道名称自动生成，也可手工填写覆盖 -->
					<el-form-item label="巷道编码" prop="code">
						<el-input v-model="state.ruleForm.code" placeholder="留空将根据巷道名称自动生成" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="巷道名称" prop="name" :rules="[{ required: true, message: '巷道名称不能为空', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.name" placeholder="巷道名称" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="WmsAisleStatusEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="排号(选)">
						<el-input-number v-model="state.ruleForm.rowNo" class="w100" :min="0" placeholder="平面图X坐标" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="关联排号(选)">
						<el-input-number v-model="state.ruleForm.relatedRowNo" class="w100" :min="0" placeholder="隔壁巷道的排号" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="绑定堆垛机(选)">
						<WmsRefSelect
							v-model="state.ruleForm.stackerDeviceId"
							:api="wmsDeviceApi"
							label-field="deviceName"
							:params="{ warehouseId: state.ruleForm.warehouseId, deviceType: 1 }"
							placeholder="未绑定则 3D 不展示该巷道"
						/>
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="长度(m,选)">
						<el-input-number v-model="state.ruleForm.length" class="w100" :min="0" :precision="3" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="宽度(m,选)">
						<el-input-number v-model="state.ruleForm.width" class="w100" :min="0" :precision="3" />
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

<script lang="ts" setup name="wmsEditAisle">
	// ============================================================================
	// 巷道编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 状态字典 code="WmsAisleStatusEnum"（1启用 0停用，EnumToDictJob 自动同步）。
	// 堆垛机绑定：选择 wms_device 中类型为堆垛机的设备；3D 看板只展示已绑定的巷道。
	// 关联排号：填写隔壁巷道的「排号」，3D/动画中同一台堆垛机即可左右服务两排货架。
	// 排号：对应仓库平面图 X 坐标（3D 巷道顺序）。列号不在本页维护，编辑时随列表行原样回传，
	// 避免把历史 col_no 清空；3D 对无列号的巷道按默认区块渲染。
	// 长度/宽度（米）：3D 按「长度 ÷ 最大列数」还原列间距、按宽度还原两排货架之间的净宽；不填则用默认比例。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import { wmsAisleApi, wmsWarehouseApi, wmsDeviceApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
	});

	// 打开弹窗（列表页传入整行数据或初始对象）
	const openDialog = (row: any) => {
		// 先重置校验再赋值，避免 resetFields 把刚写入的值按首次打开时的初始值回滚（Element Plus initialValue 只捕获一次）
		formRef.value?.resetFields();
		state.ruleForm = JSON.parse(JSON.stringify(row));
		state.isShowDialog = true;
	};

	// 提交：id 有值走编辑，否则走新增
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			if (state.ruleForm.id > 0) await wmsAisleApi.update(state.ruleForm);
			else await wmsAisleApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
