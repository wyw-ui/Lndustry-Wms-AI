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
					<el-form-item label="单位名称" prop="name" :rules="[{ required: true, message: '单位名称不能为空', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.name" placeholder="单位名称" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<!-- 编码非必填：留空时后端按单位名称自动生成，也可手工填写覆盖 -->
					<el-form-item label="单位编码" prop="code">
						<el-input v-model="state.ruleForm.code" placeholder="留空将根据单位名称自动生成" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="单位类型" prop="type">
						<g-sys-dict v-model="state.ruleForm.type" code="WmsMerchantTypeEnum" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="StatusEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="联系人">
						<el-input v-model="state.ruleForm.contactName" placeholder="联系人" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="联系电话">
						<el-input v-model="state.ruleForm.contactPhone" placeholder="联系电话" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="地址">
						<el-input v-model="state.ruleForm.address" placeholder="单位地址" clearable />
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

<script lang="ts" setup name="wmsEditMerchant">
	// ============================================================================
	// 往来单位编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsMerchantApi } from '/@/api/wms';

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
			if (state.ruleForm.id > 0) await wmsMerchantApi.update(state.ruleForm);
			else await wmsMerchantApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
