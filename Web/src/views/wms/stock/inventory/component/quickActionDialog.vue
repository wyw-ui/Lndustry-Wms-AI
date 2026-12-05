<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="560px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Position /> </el-icon>
				<span> {{ state.title }} </span>
			</div>
		</template>

		<!-- 只读信息：让用户清楚自己正在操作哪一行库存 -->
		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="物料">
						<el-input :model-value="skuText" disabled />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属仓库">
						<el-input :model-value="state.row?.warehouse?.name" disabled />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="库存/冻结">
						<el-input :model-value="`${state.row?.qty ?? 0} / ${state.row?.frozenQty ?? 0}`" disabled />
					</el-form-item>
				</el-col>
				<!-- 目标库位：仅移库（type=1）时需要 -->
				<el-col v-if="state.ruleForm.type === 1" :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item
						label="目标库位"
						prop="targetLocationId"
						:rules="[{ required: true, message: '请选择目标库位', trigger: 'change' }]"
					>
						<WmsRefSelect v-model="state.ruleForm.targetLocationId" :api="wmsLocationApi" label-field="code" placeholder="请选择目标库位" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="数量" prop="qty" :rules="[{ required: true, message: '数量不能为空', trigger: 'blur' }]">
						<el-input-number v-model="state.ruleForm.qty" :min="0" :precision="4" placeholder="请输入数量" class="w100" />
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
				<el-button type="primary" @click="submit" v-auth="'wmsInventory:quickAction'">确 定</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsQuickActionDialog">
	// ============================================================================
	// 台账快捷操作弹窗（原型：库存总台账行内的「移库 / 冻结 / 解冻」按钮）
	// 三种动作共用一个弹窗：type 由列表行决定（1=移库 3=冻结 4=解冻），
	// 提交后由后端自动生成一张库存操作单并立即执行库存变更（创建即执行）。
	// ============================================================================
	import { computed, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import { wmsLocationApi, wmsMovementApi } from '/@/api/wms';

	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		title: '',
		// 台账当前行（只读展示用）
		row: {} as any,
		ruleForm: {} as any,
	});

	// 物料文本：编码 + 名称
	const skuText = computed(() => {
		const sku = state.row?.sku;
		return sku ? `${sku.code} ${sku.name}` : '';
	});

	// 打开弹窗：row=台账行，type=操作类型（1=移库 3=冻结 4=解冻）
	const openDialog = (row: any, type: number) => {
		state.row = row;
		state.title = type === 1 ? '移库' : type === 3 ? '冻结' : '解冻';
		// 与后端 QuickActionInput 字段一一对应
		state.ruleForm = { inventoryId: row.id, type, qty: undefined, targetLocationId: undefined, remark: undefined };
		state.isShowDialog = true;
		formRef.value?.resetFields();
	};

	// 提交：快捷操作（后端生成操作单并执行库存变更）
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			if (state.ruleForm.type === 1 && !state.ruleForm.targetLocationId) return ElMessage.warning('请选择目标库位');
			await wmsMovementApi.quickAction(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('操作成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
