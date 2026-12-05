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
					<!-- 编码非必填：留空时后端按物料名称自动生成，也可手工填写覆盖 -->
					<el-form-item label="物料编码" prop="code">
						<el-input v-model="state.ruleForm.code" placeholder="留空将根据物料名称自动生成" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="物料名称" prop="name" :rules="[{ required: true, message: '物料名称不能为空', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.name" placeholder="物料名称" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属类型" prop="categoryId" :rules="[{ required: true, message: '所属类型不能为空', trigger: 'change' }]">
						<!-- 只列末级分类：物料按规则只能挂在末级分类上（与后端 CheckLeafCategoryAsync 校验一致）；
						     历史挂在父级分类的物料编辑时此处无对应选项，重选末级分类保存即可修复 -->
						<el-select v-model="state.ruleForm.categoryId" placeholder="请选择类型" filterable style="width: 100%">
							<el-option v-for="c in leafCategories" :key="c.id" :label="c.name" :value="c.id" />
						</el-select>
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="品牌" prop="brandId">
						<WmsRefSelect v-model="state.ruleForm.brandId" :api="wmsBrandApi" label-field="name" placeholder="请选择品牌" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="条码">
						<el-input v-model="state.ruleForm.barcode" placeholder="商品条码" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="规格">
						<el-input v-model="state.ruleForm.spec" placeholder="如 500ml*24" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="单位">
						<el-input v-model="state.ruleForm.unit" placeholder="如 个" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="参考单价">
						<!-- 不设 precision、也不设小数 step：位数按输入原样保留，整数/任意小数都能填 -->
						<el-input-number v-model="state.ruleForm.price" class="w100" :min="0" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="单件重量">
						<el-input-number v-model="state.ruleForm.weight" class="w100" :min="0" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="长(mm)">
						<el-input-number v-model="state.ruleForm.length" class="w100" :min="0" :precision="2" placeholder="长度" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="宽(mm)">
						<el-input-number v-model="state.ruleForm.width" class="w100" :min="0" :precision="2" placeholder="宽度" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="高(mm)">
						<el-input-number v-model="state.ruleForm.height" class="w100" :min="0" :precision="2" placeholder="高度" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="批次管理">
						<!-- 开启后入库/库存按批次记账；关闭时清空保质期，避免隐藏字段残留旧值 -->
						<el-switch v-model="state.ruleForm.isBatchManage" @change="onBatchManageChange" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="SN序列号">
						<!-- 开启后按单件序列号追溯 -->
						<el-switch v-model="state.ruleForm.isSnManage" />
					</el-form-item>
				</el-col>
				<!-- 保质期只在批次管理开启时可维护（与库表注释：「如果开启了批次管理才需要填」一致） -->
				<el-col v-if="state.ruleForm.isBatchManage" :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="保质期(天)">
						<el-input-number v-model="state.ruleForm.shelfLifeDays" class="w100" :min="1" :precision="0" placeholder="如 365" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="StatusEnum" render-as="radio" />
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

<script lang="ts" setup name="wmsEditSku">
	// ============================================================================
	// 物料编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// ============================================================================
	import { onMounted, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import { wmsItemSkuApi, wmsItemCategoryApi, wmsBrandApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
	});

	/** 所属类型下拉：只列末级（叶子）分类 */
	const leafCategories = ref<any[]>([]);

	// 拉取分类并过滤出叶子：parentId 集合里出现过的都是父级，剩下的即末级。
	// 复用现有 getList 接口 —— 不改后端接口、不影响其他使用该接口的页面。
	onMounted(async () => {
		const res = await wmsItemCategoryApi.getList();
		const list = res.data?.result ?? [];
		const parentIds = new Set(list.map((c: any) => c.parentId));
		leafCategories.value = list.filter((c: any) => !parentIds.has(c.id));
	});

	// 打开弹窗（列表页传入整行数据或初始对象）
	const openDialog = (row: any) => {
		// 先重置校验再赋值，避免 resetFields 把刚写入的值按首次打开时的初始值回滚（Element Plus initialValue 只捕获一次）
		formRef.value?.resetFields();
		state.ruleForm = JSON.parse(JSON.stringify(row));
		// 后端 decimal(18,4) 会返回 1.0000 这类带尾随 0 的值，转 Number 让输入框不显示固定小数位
		['price', 'weight', 'length', 'width', 'height', 'shelfLifeDays'].forEach((key) => {
			const v = state.ruleForm[key];
			if (v !== null && v !== undefined && v !== '') state.ruleForm[key] = Number(v);
		});
		// 追溯开关兜底为 false：新增时只传了 status，el-switch 绑 undefined 会显示成半开状态
		state.ruleForm.isBatchManage = !!state.ruleForm.isBatchManage;
		state.ruleForm.isSnManage = !!state.ruleForm.isSnManage;
		state.isShowDialog = true;
	};

	// 关闭批次管理时清空保质期（后端 CheckSkuExtFields 同样会兜底清空）
	const onBatchManageChange = (val: boolean) => {
		if (!val) state.ruleForm.shelfLifeDays = null;
	};

	// 提交：id 有值走编辑，否则走新增
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			if (state.ruleForm.id > 0) await wmsItemSkuApi.update(state.ruleForm);
			else await wmsItemSkuApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
