<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="1000px">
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
					<el-form-item label="来源方" prop="merchantId">
						<WmsRefSelect v-model="state.ruleForm.merchantId" :api="wmsMerchantApi" placeholder="请选择来源方" @update:model-value="onMerchantChange" />
					</el-form-item>
				</el-col>
				<!-- 新增不展示「来源方名称」：选中来源方后由 onMerchantChange 自动带出名称写入单头，无需手工录入；编辑时保留查看/修正 -->
				<el-col v-if="state.ruleForm.id > 0" :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="来源方名称" prop="merchantName">
						<el-input v-model="state.ruleForm.merchantName" placeholder="来源方名称" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="关联单据号">
						<el-input v-model="state.ruleForm.sourceOrderNo" placeholder="采购订单号/退货单号（可空）" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="预计到货">
						<el-date-picker
							v-model="state.ruleForm.expectTime"
							type="datetime"
							placeholder="选择预计到货时间"
							value-format="YYYY-MM-DD HH:mm:ss"
							style="width: 100%"
						/>
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="收货仓库" prop="warehouseId" :rules="[{ required: true, message: '收货仓库不能为空', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" placeholder="请选择收货仓库" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="优先级">
						<g-sys-dict v-model="state.ruleForm.priority" code="WmsPriorityEnum" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="是否需质检">
						<!-- 开关：转入库单时随单传递，收货后是否先走质检（关闭则收货完成直接进入待上架） -->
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

		<!-- 可编辑明细：预约单要写清「到什么货、到多少」，审核通过后作为生成入库单的依据。
		     明细统一从「批量选物料」弹窗添加（一行物料一条明细），不再提供单条空行添加，
		     避免空行漏选物料/重复选同一物料（弹窗内已选物料会置灰，天然防重复）。 -->
		<el-form label-width="auto">
			<el-form-item label="预约明细">
				<el-button type="primary" icon="ele-List" size="small" @click="skuDialogRef?.open()">选择物料</el-button>
			</el-form-item>
		</el-form>
		<el-table :data="state.ruleForm.details" border size="small" v-loading="state.loading">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column label="物料" min-width="200" align="center">
				<template #default="scope">
					<!-- exclude-ids 传「其他行」已选物料：同一物料不允许在多行重复添加（本行自身回选不算） -->
					<WmsSkuPicker v-model="scope.row.skuId" :exclude-ids="otherUsedSkuIds(scope.row)" placeholder="点击选择物料" />
				</template>
			</el-table-column>
			<el-table-column label="预期数量" width="170" align="center">
				<template #default="scope">
					<el-input-number v-model="scope.row.expectQty" :min="0" class="w100" size="small" />
				</template>
			</el-table-column>
			<!-- 预约阶段不录批次：批次号在「开始入库」转入库单时由后端统一生成并关联批次主数据 -->
			<el-table-column label="备注" min-width="140" align="center">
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

<script lang="ts" setup name="wmsEditInboundReserve">
	// ============================================================================
	// 入库预约编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 单头 + 明细一次性提交，明细行必须至少一条（后端也会校验），否则审核通过后无法生成入库单。
	// ============================================================================
	import { computed, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import WmsSkuPicker from '../../../common/wmsSkuPicker.vue';
	import WmsSkuDialog from '../../../common/wmsSkuDialog.vue';
	import { wmsInboundReserveApi, wmsMerchantApi, wmsWarehouseApi } from '/@/api/wms';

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
				const res = await wmsInboundReserveApi.getDetail(state.ruleForm.id);
				const detail = res.data?.result ?? {};
				const incomingDetails = Array.isArray(state.ruleForm.details) && state.ruleForm.details.length
					? state.ruleForm.details
					: (detail.details ?? []);
				state.ruleForm = { ...detail, ...state.ruleForm, details: incomingDetails };
			} finally {
				state.loading = false;
			}
		}
	};

	// 选中来源方后自动带出名称（后端单头冗余 merchantName 用于列表展示）
	const onMerchantChange = async (val: any) => {
		if (!val) {
			state.ruleForm.merchantName = '';
			return;
		}
		const res = await wmsMerchantApi.getList();
		const list = res.data?.result ?? [];
		state.ruleForm.merchantName = list.find((m: any) => m.id === val)?.name ?? state.ruleForm.merchantName;
	};

	// 明细行统一由「选择物料」弹窗追加（一行物料一条明细），无需单条空行添加函数

	// 批量选物料：弹窗里勾选多个物料，一行物料追加一条明细（已选过的物料在弹窗置灰防重复）
	const skuDialogRef = ref();
	const usedSkuIds = computed(() => (state.ruleForm.details ?? []).map((d: any) => d.skuId).filter(Boolean));
	// 行内单选器的排除列表：除本行外其他行已选的 skuId（本行回选自身不算重复）
	const otherUsedSkuIds = (row: any) =>
		(state.ruleForm.details ?? []).filter((d: any) => d !== row).map((d: any) => d.skuId).filter(Boolean);
	const onSkuPicked = (list: any[]) => {
		list.forEach((row: any) => state.ruleForm.details.push({ skuId: row.id, expectQty: 1, remark: '' }));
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
			if (!state.ruleForm.details.length) return ElMessage.warning('请至少添加一条预约明细');
			if (state.ruleForm.details.some((d: any) => !d.skuId || !d.expectQty || d.expectQty <= 0))
				return ElMessage.warning('每条明细都要选择物料并填写大于 0 的预期数量');
			// 防重复：同一物料只允许一行（兜底提示，选择器已尽量拦截）
			if (new Set(state.ruleForm.details.map((d: any) => d.skuId)).size !== state.ruleForm.details.length)
				return ElMessage.warning('存在重复物料，请合并为一行后再保存');

			// 下拉框清空后是空字符串，转成 undefined（字段不传），避免后端 long? 反序列化失败
			if (state.ruleForm.merchantId === '') state.ruleForm.merchantId = undefined;

			if (state.ruleForm.id > 0) await wmsInboundReserveApi.update(state.ruleForm);
			else await wmsInboundReserveApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
