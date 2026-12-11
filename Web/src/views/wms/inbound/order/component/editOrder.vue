<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1200px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="入库类型" prop="type" :rules="[{ required: true, message: '入库类型不能为空', trigger: 'change' }]">
						<g-sys-dict v-model="state.ruleForm.type" code="WmsInboundTypeEnum" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="来源方名称">
						<!-- 来源方取名来往单位（下拉选择）；入库单只存名称字段，故取值字段直接用 name -->
						<WmsRefSelect v-model="state.ruleForm.merchantName" :api="wmsMerchantApi" value-field="name" label-field="name" placeholder="请选择供应商/客户等来源方" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="收货仓库" prop="warehouseId" :rules="[{ required: true, message: '收货仓库不能为空', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" placeholder="请选择收货仓库" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="是否需质检">
						<!-- 需质检：收货后生成质检单进「质检管理」；免检：直接生成上架任务 -->
						<el-switch v-model="state.ruleForm.needQc" active-text="需质检" inactive-text="免检" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="备注">
						<el-input v-model="state.ruleForm.remark" placeholder="备注" clearable />
					</el-form-item>
				</el-col>
			</el-row>
		</el-form>

		<!-- 可编辑明细：一行物料一条明细。新增入库单只登记「应收」信息，
		     容器编码与上架库位后置到「上架任务」按策略分配，此处不录入。 -->
		<el-form label-width="auto">
			<el-form-item label="入库明细">
				<el-button type="primary" icon="ele-List" size="small" @click="skuDialogRef?.open()">选择物料</el-button>
			</el-form-item>
		</el-form>
		<el-table :data="state.ruleForm.details" border size="small" v-loading="state.loading">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column label="物料" min-width="180" align="center">
				<template #default="scope">
					<!-- exclude-ids 传「其他行」已选物料：同一物料不允许在多行重复添加（本行自身回选不算） -->
					<WmsSkuPicker v-model="scope.row.skuId" :exclude-ids="otherUsedSkuIds(scope.row)" placeholder="点击选择物料" />
				</template>
			</el-table-column>
			<el-table-column label="应收数量" width="150" align="center">
				<template #default="scope">
					<el-input-number v-model="scope.row.expectQty" :min="0" class="w100" size="small" />
				</template>
			</el-table-column>
			<el-table-column label="批次号" width="130" align="center">
				<template #default="scope">
					<el-input v-model="scope.row.batchNo" placeholder="留空自动生成" clearable size="small" />
				</template>
			</el-table-column>
			<el-table-column label="生产日期" width="150" align="center">
				<template #default="scope">
					<el-date-picker v-model="scope.row.productionDate" type="date" value-format="YYYY-MM-DD" placeholder="生产日期" size="small" style="width: 100%" />
				</template>
			</el-table-column>
			<el-table-column label="有效期至" width="150" align="center">
				<template #default="scope">
					<el-date-picker v-model="scope.row.expireDate" type="date" value-format="YYYY-MM-DD" placeholder="有效期至" size="small" style="width: 100%" />
				</template>
			</el-table-column>
			<el-table-column label="备注" min-width="120" align="center">
				<template #default="scope">
					<el-input v-model="scope.row.remark" placeholder="备注" clearable size="small" />
				</template>
			</el-table-column>
			<el-table-column label="操作" width="80" align="center">
				<template #default="scope">
					<el-button icon="ele-Delete" text type="danger" @click="removeDetail(scope.$index)" size="small">删除</el-button>
				</template>
			</el-table-column>
		</el-table>

		<!-- 物料选择弹窗：多选批量加明细（已选过的物料会置灰） -->
		<WmsSkuDialog ref="skuDialogRef" :multiple="true" :disabled-ids="usedSkuIds" @confirm="onSkuPicked" />

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="submit">确 定</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsEditInboundOrder">
	// ============================================================================
	// 入库单编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 后端只允许「待收货」状态编辑，明细整单重写；新增不录容器编码（统一由上架策略分配）。
	// ============================================================================
	import { computed, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import WmsSkuPicker from '../../../common/wmsSkuPicker.vue';
	import WmsSkuDialog from '../../../common/wmsSkuDialog.vue';
	import { wmsInboundOrderApi, wmsMerchantApi, wmsWarehouseApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		loading: false,
		ruleForm: {} as any,
	});

	// 打开弹窗（列表页传入整行数据或初始对象）；明细兜底为空数组，避免新增时模板报错
	const openDialog = async (row: any) => {
		// 先重置校验状态再赋新值：resetFields 会把字段写回「首次挂载时的初始值」，顺序反了会覆盖新数据
		formRef.value?.resetFields();
		// needQc 默认免检：新增时给兜底值，编辑时被行数据/详情覆盖
		state.ruleForm = { needQc: false, details: [], ...JSON.parse(JSON.stringify(row)) };
		if (!Array.isArray(state.ruleForm.details)) state.ruleForm.details = [];
		state.isShowDialog = true;

		// 列表接口不带明细，编辑时再拉一次详情：否则提交会把已有明细整单清掉
		if (state.ruleForm.id > 0) {
			state.loading = true;
			try {
				const res = await wmsInboundOrderApi.getDetail(state.ruleForm.id);
				const detail = res.data?.result ?? {};
				// 详情作底、传入优先：AI 修改时传来的新值不能被数据库旧值覆盖；
				// 明细若调用方已传入（如 AI 预填）则保留，否则回查详情。
				const incomingDetails = Array.isArray(state.ruleForm.details) && state.ruleForm.details.length
					? state.ruleForm.details
					: (detail.details ?? []);
				state.ruleForm = { ...detail, ...state.ruleForm, details: incomingDetails };
			} finally {
				state.loading = false;
			}
		}
	};

	// 明细行统一由「选择物料」弹窗追加（一行物料一条明细），无需单条空行添加函数

	// 批量选物料：弹窗里勾选多个物料，一行物料追加一条明细（已选过的物料在弹窗置灰防重复）
	const skuDialogRef = ref();
	const usedSkuIds = computed(() => (state.ruleForm.details ?? []).map((d: any) => d.skuId).filter(Boolean));
	// 行内单选器的排除列表：除本行外其他行已选的 skuId（本行回选自身不算重复）
	const otherUsedSkuIds = (row: any) =>
		(state.ruleForm.details ?? []).filter((d: any) => d !== row).map((d: any) => d.skuId).filter(Boolean);
	const onSkuPicked = (list: any[]) => {
		list.forEach((row: any) =>
			state.ruleForm.details.push({ skuId: row.id, expectQty: 1, batchNo: '', productionDate: undefined, expireDate: undefined, remark: '' })
		);
	};

	// 删除一行明细
	const removeDetail = (index: number) => {
		state.ruleForm.details.splice(index, 1);
	};

	// 提交：id 有值走编辑，否则走新增
	const submit = () => {
		if (state.loading) return ElMessage.warning('明细加载中，请稍候再提交');
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			// 明细校验：至少一行，且每行都选了物料、数量大于 0
			if (!state.ruleForm.details.length) return ElMessage.warning('请至少添加一条入库明细');
			if (state.ruleForm.details.some((d: any) => !d.skuId || !d.expectQty || d.expectQty <= 0))
				return ElMessage.warning('每条明细都要选择物料并填写大于 0 的应收数量');
			// 防重复：同一物料只允许一行（兜底提示，选择器已尽量拦截）
			if (new Set(state.ruleForm.details.map((d: any) => d.skuId)).size !== state.ruleForm.details.length)
				return ElMessage.warning('存在重复物料，请合并为一行后再保存');

			if (state.ruleForm.id > 0) await wmsInboundOrderApi.update(state.ruleForm);
			else await wmsInboundOrderApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
