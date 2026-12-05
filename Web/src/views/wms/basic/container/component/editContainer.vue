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
					<el-form-item label="容器编码" prop="code" :rules="[{ required: true, message: '容器编码不能为空', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.code" placeholder="如 TP_0001" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属仓库">
						<!-- 仓库是本弹窗其他引用下拉的筛选条件；切换时清掉旧仓库下选中的引用值 -->
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" placeholder="选择所属仓库（可空）" width="100%" @update:modelValue="onWarehouseChange" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="容器名称" prop="name">
						<el-input v-model="state.ruleForm.name" placeholder="容器名称" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="容器类型" prop="containerType">
						<g-sys-dict v-model="state.ruleForm.containerType" code="WmsContainerTypeEnum" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="容器状态">
						<g-sys-dict v-model="state.ruleForm.status" code="WmsContainerStatusEnum" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="额定载重">
						<el-input-number v-model="state.ruleForm.loadWeight" class="w100" :min="0" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所在库位">
						<el-input v-model="state.ruleForm.locationCode" placeholder="当前所在库位编码" clearable />
					</el-form-item>
				</el-col>
				<!-- 当前库位按「所属仓库」级联过滤：params 变化 WmsRefSelect 自动重拉；未选仓库则列全部 -->
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="当前库位Id">
						<WmsRefSelect
							v-model="state.ruleForm.currentLocationId"
							:api="wmsLocationApi"
							:params="{ warehouseId: state.ruleForm.warehouseId }"
							label-field="code"
							placeholder="按 id 记录的当前库位（可空）"
							width="100%"
							@change="onCurrentLocationChange"
						/>
					</el-form-item>
				</el-col>
				<!-- 前一库位可能是跨仓调拨前的库位，不按当前仓库过滤 -->
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="前一库位Id">
						<WmsRefSelect v-model="state.ruleForm.preLocationId" :api="wmsLocationApi" label-field="code" placeholder="移入前所在库位（可空）" width="100%" />
					</el-form-item>
				</el-col>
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

<script lang="ts" setup name="wmsEditContainer">
	// ============================================================================
	// 容器编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 【级联】当前库位下拉按「所属仓库」过滤；切换仓库清掉旧引用值，避免选出跨仓库的库位
	//        （前一库位可能来自其他仓库，故不过滤；母容器与当前装载已不再在前端维护）。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '/@/views/wms/common/wmsRefSelect.vue';
	import { wmsContainerApi, wmsLocationApi, wmsWarehouseApi } from '/@/api/wms';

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

	// 切换仓库：当前库位属于旧仓库，清掉重选
	// update:modelValue 只在手动选择时触发，openDialog 程序回填不会误清
	const onWarehouseChange = () => {
		state.ruleForm.currentLocationId = undefined;
		state.ruleForm.locationCode = '';
	};

	// 选中「当前库位Id」后，自动把该库位的编码写入「所在库位」；清空选择时一并清空。
	// 用 change（携带整行）而不是监听模型值：打开弹窗回填时不会触发，不会覆盖原有库位编码。
	const onCurrentLocationChange = (item?: any) => {
		if (!item) {
			state.ruleForm.locationCode = '';
			return;
		}
		if (item.code) state.ruleForm.locationCode = item.code;
	};

	// 提交：id 有值走编辑，否则走新增
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			// 仓库可未分配（后端 WarehouseId 为非空列，清空按 0=未分配提交）
			state.ruleForm.warehouseId = state.ruleForm.warehouseId || 0;
			if (state.ruleForm.id > 0) await wmsContainerApi.update(state.ruleForm);
			else await wmsContainerApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
