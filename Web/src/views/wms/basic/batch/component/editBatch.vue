<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="720px">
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
					<!-- 批次号默认不填：留空时后端按编码规则（bizCode=BATCH_NO）通用方法生成；手工填写则原样保留 -->
					<el-form-item label="批次号" prop="batchNo">
						<el-input v-model="state.ruleForm.batchNo" placeholder="留空自动生成，如 B-20261030-0001" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="供应商">
						<WmsRefSelect v-model="state.ruleForm.supplierId" :api="wmsMerchantApi" label-field="name" placeholder="选择供应商（可空）" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="生产日期">
						<el-date-picker v-model="state.ruleForm.productionDate" type="date" value-format="YYYY-MM-DD" placeholder="选择生产日期" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="失效日期">
						<el-date-picker v-model="state.ruleForm.expiryDate" type="date" value-format="YYYY-MM-DD" placeholder="选择失效日期" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="入库日期">
						<el-date-picker v-model="state.ruleForm.inboundDate" type="date" value-format="YYYY-MM-DD" placeholder="选择入库日期" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="批次属性">
						<el-input
							v-model="state.ruleForm.attributes"
							type="textarea"
							:rows="3"
							placeholder='JSON 扩展属性（可空），如 {"temperature":"2~8℃"}'
						/>
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="备注">
						<el-input v-model="state.ruleForm.remark" type="textarea" :rows="2" placeholder="备注（可空）" />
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

<script lang="ts" setup name="wmsEditBatch">
	// ============================================================================
	// 批次编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 三个日期列在库内是 date 类型：选择器用 value-format="YYYY-MM-DD" 直接绑字符串；
	// 编辑回显时后端返回 ISO 串（2026-10-23T00:00:00），截前 10 位再回填给选择器。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '/@/views/wms/common/wmsRefSelect.vue';
	import { wmsBatchApi, wmsWarehouseApi, wmsItemSkuApi, wmsMerchantApi } from '/@/api/wms';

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
		// date 列回显：ISO 串截取为选择器的 YYYY-MM-DD 格式
		['productionDate', 'expiryDate', 'inboundDate'].forEach((k) => {
			if (typeof state.ruleForm[k] === 'string' && state.ruleForm[k]) state.ruleForm[k] = state.ruleForm[k].substring(0, 10);
		});
		state.isShowDialog = true;
	};

	// 提交：id 有值走编辑，否则走新增（批次号唯一性由后端校验并给出中文提示）
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			if (state.ruleForm.id > 0) await wmsBatchApi.update(state.ruleForm);
			else await wmsBatchApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
