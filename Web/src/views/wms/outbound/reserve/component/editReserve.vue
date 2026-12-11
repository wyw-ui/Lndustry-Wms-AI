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
					<el-form-item label="出库类型" prop="type">
						<g-sys-dict v-model="state.ruleForm.type" code="WmsOutboundTypeEnum" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="收货方" prop="merchantId">
						<WmsRefSelect v-model="state.ruleForm.merchantId" :api="wmsMerchantApi" placeholder="请选择收货方" @change="onMerchantChange" />
					</el-form-item>
				</el-col>
				<!-- 新增不展示「收货方名称」：选中收货方后由 onMerchantChange 自动带出名称写入单头，无需手工录入；编辑时保留查看/修正 -->
				<el-col v-if="state.ruleForm.id > 0" :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="收货方名称" prop="merchantName">
						<el-input v-model="state.ruleForm.merchantName" placeholder="收货方名称" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="关联单据号">
						<el-input v-model="state.ruleForm.sourceOrderNo" placeholder="外部系统单据号（可空）" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="收货地址">
						<el-input v-model="state.ruleForm.address" placeholder="收货地址" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="计划出库时间">
						<el-date-picker
							v-model="state.ruleForm.planTime"
							type="datetime"
							placeholder="选择计划出库时间"
							value-format="YYYY-MM-DD HH:mm:ss"
							style="width: 100%"
						/>
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="出库仓库" prop="warehouseId" :rules="[{ required: true, message: '出库仓库不能为空', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" placeholder="请选择出库仓库" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="优先级">
						<g-sys-dict v-model="state.ruleForm.priority" code="WmsPriorityEnum" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="备注">
						<el-input v-model="state.ruleForm.remark" placeholder="备注" clearable />
					</el-form-item>
				</el-col>
			</el-row>
		</el-form>

		<!-- 可编辑明细：物料只能从「所选仓库的现有库存」中挑选，每行填出库数量且不得超过库存可用量 -->
		<el-form label-width="auto">
			<el-form-item label="预约明细">
				<el-button type="primary" icon="ele-List" size="small" @click="openStockPick">从库存选物料</el-button>
				<span class="stock-tip">按出库仓库的现有库存挑选，出库数量不能大于库存数量</span>
			</el-form-item>
		</el-form>
		<el-table :data="state.ruleForm.details" border size="small">
			<el-table-column type="index" label="序号" width="55" align="center" />
			<el-table-column label="物料" min-width="180" align="center">
				<template #default="scope">
					<!-- 库存选入的行只读展示（编码/名称来自明细详情或库存行），不允许自由改物料 -->
					<span>{{ scope.row.sku?.code || '-' }}</span>
					<span class="sku-name">{{ scope.row.sku?.name }}</span>
				</template>
			</el-table-column>
			<el-table-column label="库存" width="90" align="center">
				<template #default="scope">
					<!-- 只有从库存弹窗选入的行知道可用量；已保存的历史明细显示 '-'，保存时由后端统一兜底校验 -->
					<span :class="{ 'stock-warn': scope.row.availableQty != null && scope.row.expectQty > scope.row.availableQty }">
						{{ scope.row.availableQty ?? '-' }}
					</span>
				</template>
			</el-table-column>
			<el-table-column label="预计数量" width="150" align="center">
				<template #default="scope">
					<el-input-number v-model="scope.row.expectQty" :min="0" :precision="0" :max="scope.row.availableQty || undefined" class="w100" size="small" />
				</template>
			</el-table-column>
			<el-table-column label="备注" min-width="130" align="center">
				<template #default="scope">
					<el-input v-model="scope.row.remark" placeholder="备注" clearable size="small" />
				</template>
			</el-table-column>
			<el-table-column label="操作" width="70" align="center">
				<template #default="scope">
					<el-button icon="ele-Delete" text type="danger" @click="removeDetail(scope.$index)" size="small">删除</el-button>
				</template>
			</el-table-column>
			</el-table>

			<!-- 出库选库存弹窗：按仓库多选分组库存行（同物料规格已加入的置灰防重复），批次由策略推荐 -->
		<WmsStockSelectDialog ref="stockDialogRef" :disabled-keys="usedStockKeys" @confirm="onStockPicked" />

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="submit">确 定</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsEditOutboundReserve">
	// ============================================================================
	// 出库预约编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 明细行必须至少一条，物料只能从「所选仓库的现有库存」中挑选（从库存选物料），
	// 每行出库数量不得超过库存可用量（行内上限 + 后端按仓库+物料汇总兜底）。
	// ============================================================================
	import { computed, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import WmsStockSelectDialog from '../../../common/wmsStockSelectDialog.vue';
	import { wmsOutboundReserveApi, wmsMerchantApi, wmsWarehouseApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
	});

	// 打开弹窗（列表页传入整行数据或初始对象）；明细兜底为空数组，避免新增时模板报错
	const openDialog = async (row: any) => {
		// 先重置校验再赋值：resetFields 若放在赋值之后，会把刚写入的值按「首次打开时的初始值」回滚
		// （Element Plus 的 initialValue 只在表单项首次挂载时捕获一次）
		formRef.value?.resetFields();
		state.ruleForm = { details: [], ...JSON.parse(JSON.stringify(row)) };
		if (!Array.isArray(state.ruleForm.details)) state.ruleForm.details = [];
		state.isShowDialog = true;

		// 列表接口不带明细，编辑时回查一次详情，把已保存的预约明细一并回显
		if (state.ruleForm.id > 0) {
			const res = await wmsOutboundReserveApi.getDetail(state.ruleForm.id);
			const detail = res.data?.result ?? {};
			const incomingDetails = Array.isArray(state.ruleForm.details) && state.ruleForm.details.length
				? state.ruleForm.details
				: (detail.details ?? []);
			state.ruleForm = { ...detail, ...state.ruleForm, details: incomingDetails };
		}
	};

	// 选中收货方后自动带出名称与地址（单头冗余字段，列表直接展示；清空时一并清掉）
	const onMerchantChange = (picked: any) => {
		state.ruleForm.merchantName = picked?.name ?? '';
		state.ruleForm.address = picked?.address ?? '';
	};

	// ===== 从库存选物料 =====
	const stockDialogRef = ref();
	/** 已加入明细的物料规格 key（按 skuId 去重），在弹窗里置灰防重复添加 */
	const usedStockKeys = computed(() => (state.ruleForm.details ?? []).map((d: any) => String(d.skuId)));
	/** 打开前先选仓库：物料必须从所选仓库的分组库存中挑选（未选仓库由弹窗提示） */
	const openStockPick = () => stockDialogRef.value?.open(state.ruleForm.warehouseId);

	// 分组库存行 → 预约明细行：只带物料规格与预计数量，批次由策略推荐、任务完成后回写
	const onStockPicked = (list: any[]) => {
		list.forEach((row: any) =>
			state.ruleForm.details.push({
				skuId: row.skuId,
				expectQty: row.qty,
				remark: '',
				// 以下为展示用字段（库存列/物料名），提交前在 submit 里剔除，不进后端实体
				availableQty: row.availableQty,
				sku: { code: row.skuCode, name: row.skuName, spec: row.spec },
			})
		);
	};

	// 删除一行明细
	const removeDetail = (index: number) => {
		state.ruleForm.details.splice(index, 1);
	};

	// 提交：id 有值走编辑，否则走新增（明细只保留实体字段，展示字段一律剔除）
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			// 明细校验：至少一行，每行有物料、数量 > 0；从库存选入的行数量不得超过其可用量
			if (!state.ruleForm.details.length) return ElMessage.warning('请至少添加一条预约明细');
			if (state.ruleForm.details.some((d: any) => !d.skuId || !d.expectQty || d.expectQty <= 0))
				return ElMessage.warning('每条明细都要有物料并填写大于 0 的预计数量');
			const over = state.ruleForm.details.find((d: any) => d.availableQty != null && d.expectQty > d.availableQty);
			if (over) return ElMessage.warning(`物料 ${over.sku?.code ?? over.skuId} 出库数量不能大于库存可用量 ${over.availableQty}`);

			// 只提交实体字段：批次是设备任务完成后回写的实际出库批次，页面不录入，编辑时原样带回避免丢失
			const payload = { ...state.ruleForm, details: state.ruleForm.details.map((d: any) => ({ skuId: d.skuId, expectQty: d.expectQty, batchNo: d.batchNo ?? '', remark: d.remark })) };

			if (state.ruleForm.id > 0) await wmsOutboundReserveApi.update(payload);
			else await wmsOutboundReserveApi.add(payload);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>

<style lang="scss" scoped>
	.stock-tip {
		margin-left: 8px;
		font-size: 12px;
		color: var(--el-text-color-secondary);
	}

	.sku-name {
		margin-left: 6px;
		color: var(--el-text-color-secondary);
	}

	.stock-warn {
		color: var(--el-color-danger);
		font-weight: 600;
	}
</style>
