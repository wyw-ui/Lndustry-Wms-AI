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
					<el-form-item label="容器" prop="containerId" :rules="[{ required: true, message: '请选择容器', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.containerId" :api="wmsContainerApi" label-field="code" placeholder="选择容器" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="物料" prop="skuId" :rules="[{ required: true, message: '请选择物料', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.skuId" :api="wmsItemSkuApi" label-field="name" placeholder="选择物料" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所在库位">
						<WmsRefSelect v-model="state.ruleForm.locationId" :api="wmsLocationApi" label-field="code" placeholder="选择库位" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="批次">
						<WmsRefSelect v-model="state.ruleForm.batchId" :api="wmsBatchApi" label-field="batchNo" placeholder="选择批次（可空）" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="装载数量" prop="quantity" :rules="[{ required: true, message: '请输入装载数量', trigger: 'blur' }]">
						<el-input-number v-model="state.ruleForm.quantity" :min="0" :precision="4" :step="1" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="锁定数量">
						<el-input-number v-model="state.ruleForm.lockedQuantity" :min="0" :precision="4" :step="1" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="质量状态">
						<g-sys-dict v-model="state.ruleForm.qualityStatus" code="WmsContainerQualityEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="WmsContainerContentStatusEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="来源单号">
						<el-input v-model="state.ruleForm.sourceOrderNo" placeholder="收货/移入来源单据" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="单位">
						<el-input v-model="state.ruleForm.unit" placeholder="库存单位快照，如 个/箱" clearable />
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

<script lang="ts" setup name="wmsEditContainerContent">
	// ============================================================================
	// 容器装载明细编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 容器/物料/库位/批次均为引用字段，用 WmsRefSelect 选择（提交的是对应 Id）。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '/@/views/wms/common/wmsRefSelect.vue';
	import { wmsContainerContentApi, wmsContainerApi, wmsItemSkuApi, wmsLocationApi, wmsBatchApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
	});

	// 打开弹窗（列表页传入整行数据或初始对象）
	const openDialog = (row: any) => {
		// 先重置校验再赋值，避免 resetFields 把刚写入的值按首次打开时的初始值回滚
		formRef.value?.resetFields();
		state.ruleForm = JSON.parse(JSON.stringify(row));
		state.isShowDialog = true;
	};

	// 提交：id 有值走编辑，否则走新增
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			if (state.ruleForm.id > 0) await wmsContainerContentApi.update(state.ruleForm);
			else await wmsContainerContentApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
