<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="900px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Plus /> </el-icon>
				<span> 加入波次 </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="波次名称" prop="name" :rules="[{ required: true, message: '波次名称不能为空', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.name" placeholder="波次名称" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="已选订单">
						<span style="line-height: 32px">{{ state.selectedRows.length }} 单</span>
					</el-form-item>
				</el-col>
			</el-row>
		</el-form>

		<!-- 候选订单：只拉「已审核」(status=2) 的出库订单，勾选后合并成一个波次 -->
		<el-table
			:data="state.orders"
			ref="orderTableRef"
			border
			size="small"
			v-loading="state.loading"
			height="360"
			@selection-change="onSelectionChange"
		>
			<el-table-column type="selection" width="45" align="center" />
			<el-table-column prop="orderNo" label="出库订单号" width="170" align="center" show-overflow-tooltip />
			<el-table-column label="出库类型" width="100" align="center">
				<template #default="scope"><g-sys-dict v-model="scope.row.type" code="WmsOutboundTypeEnum" /></template>
			</el-table-column>
			<el-table-column prop="merchantName" label="收货方" min-width="130" align="center" show-overflow-tooltip />
			<el-table-column label="出库仓库" width="120" align="center" show-overflow-tooltip>
				<template #default="scope">{{ scope.row.warehouse?.name ?? '-' }}</template>
			</el-table-column>
			<el-table-column label="优先级" width="80" align="center">
				<template #default="scope"><g-sys-dict v-model="scope.row.priority" code="WmsPriorityEnum" /></template>
			</el-table-column>
			<el-table-column prop="planTime" label="计划出库时间" width="160" align="center" show-overflow-tooltip />
		</el-table>

		<template #footer>
			<span class="dialog-footer">
				<el-button @click="state.isShowDialog = false">取 消</el-button>
				<el-button type="primary" @click="submit">确 定</el-button>
			</span>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsAddWaveDialog">
	// ============================================================================
	// 加入波次弹窗
	// 交互：先列出所有「已审核」的出库订单（status=2），勾选若干单，填波次名称后
	//      调 addWave({ name, orderIds })，后端创建波次并把这些订单流转为「已加波次」。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsWaveApi, wmsOutboundOrderApi } from '/@/api/wms';

	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const orderTableRef = ref();
	const state = reactive({
		isShowDialog: false,
		loading: false,
		ruleForm: { name: '' },
		orders: [] as any[],
		selectedRows: [] as any[],
	});

	// 打开弹窗：拉取已审核（status=2）的出库订单作为候选
	const openDialog = async () => {
		state.ruleForm = { name: '' };
		state.selectedRows = [];
		state.isShowDialog = true;
		formRef.value?.resetFields();

		state.loading = true;
		try {
			const res = await wmsOutboundOrderApi.getPage({ status: 2, page: 1, pageSize: 100 });
			state.orders = res.data?.result?.items ?? [];
		} finally {
			state.loading = false;
		}
	};

	// 记录勾选行
	const onSelectionChange = (rows: any[]) => {
		state.selectedRows = rows;
	};

	// 提交：后端创建波次并把订单状态流转为「已加波次」
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			if (!state.selectedRows.length) return ElMessage.warning('请勾选至少一个出库订单');

			await wmsWaveApi.addWave({ name: state.ruleForm.name, orderIds: state.selectedRows.map((r) => r.id) });

			state.isShowDialog = false;
			ElMessage.success('波次创建成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
