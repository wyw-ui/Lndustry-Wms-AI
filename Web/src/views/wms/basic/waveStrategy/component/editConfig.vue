<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="720px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"><ele-Edit /></el-icon>
				<span>{{ props.title }}</span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="120px">
			<el-row :gutter="20">
				<el-col :span="12" class="mb20">
					<el-form-item label="适用仓库">
						<el-select v-model="state.ruleForm.warehouseId" placeholder="请选择" style="width: 100%">
							<el-option label="全局模板" :value="0" />
							<el-option v-for="w in warehouseOptions" :key="w.id" :label="w.name" :value="w.id" />
						</el-select>
						<div style="color: #909399; font-size: 12px">仓库级同规则码配置优先于全局模板</div>
					</el-form-item>
				</el-col>
				<el-col :span="12" class="mb20">
					<el-form-item label="波次规则" prop="strategyCode" :rules="[{ required: true, message: '请选择波次规则', trigger: 'change' }]">
						<el-select v-model="state.ruleForm.strategyCode" placeholder="选择波次规则" style="width: 100%">
							<el-option v-for="o in ruleOptions" :key="o.code" :label="o.name" :value="o.code" />
						</el-select>
					</el-form-item>
				</el-col>
				<el-col :span="24" class="mb20">
					<el-form-item label="策略名称" prop="strategyName" :rules="[{ required: true, message: '请输入策略名称', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.strategyName" placeholder="如 出库波次-先进先出（兜底模板）" clearable />
					</el-form-item>
				</el-col>
				<el-col :span="12" class="mb20">
					<el-form-item label="优先级">
						<el-input-number v-model="state.ruleForm.priority" :min="0" :step="10" style="width: 100%" />
						<div style="color: #909399; font-size: 12px">越小越优先；具体模板在前、兜底模板在后</div>
					</el-form-item>
				</el-col>
				<el-col :span="12" class="mb20">
					<el-form-item label="展示排序">
						<el-input-number v-model="state.ruleForm.sortOrder" :min="0" :step="10" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :span="12" class="mb20">
					<el-form-item label="单波最大订单数">
						<el-input-number v-model="state.ruleForm.maxOrderCount" :min="0" style="width: 100%" />
						<div style="color: #909399; font-size: 12px">0=不限；策略分组按此值切分</div>
					</el-form-item>
				</el-col>
				<el-col :span="12" class="mb20">
					<el-form-item label="单波最大数量">
						<el-input-number v-model="state.ruleForm.maxQty" :min="0" :precision="2" style="width: 100%" />
						<div style="color: #909399; font-size: 12px">0=不限</div>
					</el-form-item>
				</el-col>

				<!-- 通用规则参数：所有策略共用，命中排除项的订单整单不进自动波次 -->
				<el-col :span="12" class="mb20">
					<el-form-item label="排除SKU">
						<el-select v-model="state.ruleForm.excludeSkuIds" multiple filterable clearable collapse-tags
							placeholder="不排除" style="width: 100%">
							<el-option v-for="o in skuOptions" :key="o.id"
								:label="`${o.code || ''} ${o.name || ''}`" :value="o.id" />
						</el-select>
						<div style="color: #909399; font-size: 12px">任一明细命中则整单不加入自动波次</div>
					</el-form-item>
				</el-col>
				<el-col :span="12" class="mb20">
					<el-form-item label="排除分类">
						<el-select v-model="state.ruleForm.excludeCategoryIds" multiple filterable clearable collapse-tags
							placeholder="不排除" style="width: 100%">
							<el-option v-for="o in categoryOptions" :key="o.id" :label="o.name" :value="o.id" />
						</el-select>
						<div style="color: #909399; font-size: 12px">任一明细物料分类命中则整单不加入自动波次</div>
					</el-form-item>
				</el-col>

				<!-- 订单结构策略参数 -->
				<el-col v-if="state.ruleForm.strategyCode === 'WAVE_ORDER_STRUCTURE'" :span="12" class="mb20">
					<el-form-item label="订单结构模式">
						<el-select v-model="state.ruleForm.structureMode" style="width: 100%">
							<el-option label="全部分组" value="ALL" />
							<el-option label="仅单品单件" value="SINGLE_ONE" />
							<el-option label="仅单品多件" value="SINGLE_MULTI" />
							<el-option label="仅多品" value="MULTI_SKU" />
						</el-select>
					</el-form-item>
				</el-col>

				<!-- SKU重合策略说明：无需额外参数，按SkuId交集聚合 -->
				<el-col v-if="state.ruleForm.strategyCode === 'WAVE_SKU_OVERLAP'" :span="24" class="mb20">
					<el-alert type="info" :closable="false"
						title="SKU重合聚合：存在相同物料规格（SkuId）的订单加入同一波次；有相同SKU的现有未下发波次优先追加。" />
				</el-col>

				<el-col :span="12" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="WmsStrategyStatusEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :span="24" class="mb20">
					<el-form-item label="模板说明">
						<el-input v-model="state.ruleForm.remark" type="textarea" :rows="3" placeholder="分组维度、容量口径" />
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

<script lang="ts" setup name="wmsEditWaveAutoConfig">
	// 出库波次策略配置编辑弹窗：
	// ① id为空/0走新增，否则走编辑；② ruleParamsJson在前端展开成表单字段，提交时再序列化；
	// ③ IsDelete随整行回传，避免把软删行更新复活。
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsItemCategoryApi, wmsItemSkuApi, wmsWarehouseApi, wmsWaveStrategyConfigApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({ isShowDialog: false, ruleForm: {} as any });
	const ruleOptions = ref<any[]>([]);
	const skuOptions = ref<any[]>([]);
	const categoryOptions = ref<any[]>([]);
	const warehouseOptions = ref<any[]>([]);

	// ① 规则参数默认值：所有策略共用排除项，结构模式仅订单结构策略使用
	const defaultRuleParams = () => ({
		excludeSkuIds: [] as number[],
		excludeCategoryIds: [] as number[],
		structureMode: 'ALL',
	});

	// ② 将 ruleParamsJson 展开为表单字段
	const toForm = (row: any) => {
		const form = JSON.parse(JSON.stringify(row ?? {}));
		let params: any = defaultRuleParams();
		try {
			params = { ...params, ...(form.ruleParamsJson ? JSON.parse(form.ruleParamsJson) : {}) };
		} catch {
			params = defaultRuleParams();
		}
		return {
			...form,
			excludeSkuIds: params.excludeSkuIds ?? [],
			excludeCategoryIds: params.excludeCategoryIds ?? [],
			structureMode: params.structureMode ?? 'ALL',
		};
	};

	// ③ 提交前把表单字段序列化回 ruleParamsJson
	const toPayload = () => {
		const { excludeSkuIds, excludeCategoryIds, structureMode, ...base } = state.ruleForm;
		return {
			...base,
			ruleParamsJson: JSON.stringify({
				excludeSkuIds: excludeSkuIds ?? [],
				excludeCategoryIds: excludeCategoryIds ?? [],
				structureMode: structureMode ?? 'ALL',
			}),
		};
	};

	// ④ 分类树拉平为下拉列表
	const flattenCategories = (nodes: any[]): any[] =>
		(nodes ?? []).flatMap((n: any) => [n, ...flattenCategories(n.children ?? [])]);

	const loadBaseOptions = async () => {
		if (!warehouseOptions.value.length) {
			const res = await wmsWarehouseApi.getList();
			const result = res.data?.result ?? [];
			warehouseOptions.value = Array.isArray(result) ? result : result.items ?? [];
		}
		if (!skuOptions.value.length) {
			const res = await wmsItemSkuApi.getPage({ page: 1, pageSize: 200, keyword: '' } as any);
			skuOptions.value = res.data?.result?.items ?? [];
		}
		if (!categoryOptions.value.length) {
			const res = await wmsItemCategoryApi.getList();
			categoryOptions.value = flattenCategories(res.data?.result ?? []);
		}
	};

	const openDialog = async (row: any) => {
		formRef.value?.resetFields();
		state.ruleForm = toForm(row);
		state.isShowDialog = true;
		if (!ruleOptions.value.length) {
			const res = await wmsWaveStrategyConfigApi.ruleOptions();
			ruleOptions.value = res.data?.result ?? [];
		}
		await loadBaseOptions();
	};

	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			const payload = toPayload();
			if (state.ruleForm.id > 0) await wmsWaveStrategyConfigApi.update(payload);
			else await wmsWaveStrategyConfigApi.add(payload);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
