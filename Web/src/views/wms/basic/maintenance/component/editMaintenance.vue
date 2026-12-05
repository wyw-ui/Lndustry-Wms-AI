<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="900px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="设备" prop="deviceId" :rules="[{ required: true, message: '请选择设备', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.deviceId" :api="wmsDeviceApi" label-field="deviceName" placeholder="选择设备" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="维护单号">
						<el-input v-model="state.ruleForm.recordNo" placeholder="留空自动生成（SB-日期-流水）" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="维护类型">
						<g-sys-dict v-model="state.ruleForm.maintenanceType" code="WmsDeviceMaintenanceTypeEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="WmsDeviceMaintenanceStatusEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="标题" prop="title" :rules="[{ required: true, message: '请输入标题/故障简述', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.title" placeholder="如 1号堆垛机行走异响" maxlength="200" show-word-limit clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="报修时间" prop="reportTime" :rules="[{ required: true, message: '请选择报修时间', trigger: 'change' }]">
						<el-date-picker v-model="state.ruleForm.reportTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" placeholder="选择时间" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="处理人">
						<WmsUserSelect v-model="state.ruleForm.assigneeId" placeholder="选择处理人（可空）" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="开始处理时间">
						<el-date-picker v-model="state.ruleForm.startTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" placeholder="选择时间（可空）" style="width: 100%" @change="calcLaborMinutes" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="处理完成时间">
						<el-date-picker v-model="state.ruleForm.endTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" placeholder="选择时间（可空）" style="width: 100%" @change="calcLaborMinutes" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="工时(分钟)">
						<!-- 由开始/完成时间自动计算，也可手工修改 -->
						<el-input-number v-model="state.ruleForm.laborMinutes" :min="0" :step="1" placeholder="自动计算" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="总成本(元)">
						<!-- 由备件明细汇总，也可手工修改 -->
						<el-input-number v-model="state.ruleForm.totalCost" :min="0" :step="1" :precision="2" placeholder="按备件汇总" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="详细描述">
						<el-input v-model="state.ruleForm.description" type="textarea" :rows="3" placeholder="故障现象、影响范围等（可空）" maxlength="2000" show-word-limit />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="处理措施">
						<el-input v-model="state.ruleForm.solution" type="textarea" :rows="3" placeholder="维修/保养过程与结果（可空）" maxlength="2000" show-word-limit />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<!-- 备件明细：界面用数组编辑，提交时序列化为 partsJson（后端 json 列） -->
					<el-form-item label="备件明细">
						<div style="width: 100%">
							<el-table :data="state.parts" size="small" border style="width: 100%">
								<el-table-column label="备件编码" width="150" align="center">
									<template #default="scope">
										<el-input v-model="scope.row.code" placeholder="如 P001" clearable />
									</template>
								</el-table-column>
								<el-table-column label="备件名称" min-width="160" align="center">
									<template #default="scope">
										<el-input v-model="scope.row.name" placeholder="如 轴承" clearable />
									</template>
								</el-table-column>
								<el-table-column label="数量" width="130" align="center">
									<template #default="scope">
										<el-input-number v-model="scope.row.qty" :min="0" :step="1" style="width: 100%" @change="calcTotalCost" />
									</template>
								</el-table-column>
								<el-table-column label="单价(元)" width="140" align="center">
									<template #default="scope">
										<el-input-number v-model="scope.row.price" :min="0" :step="1" :precision="2" style="width: 100%" @change="calcTotalCost" />
									</template>
								</el-table-column>
								<el-table-column label="操作" width="80" align="center">
									<template #default="scope">
										<el-button icon="ele-Delete" text type="danger" @click="removePart(scope.$index)">删除</el-button>
									</template>
								</el-table-column>
							</el-table>
							<el-button icon="ele-Plus" text type="primary" style="margin-top: 6px" @click="addPart">添加备件</el-button>
						</div>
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

<script lang="ts" setup name="wmsEditMaintenance">
	// ============================================================================
	// 设备维护记录 新增/编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 维护单号：新增留空由后端按编码规则（DEVICE_MAINTENANCE）生成，编辑时必填（后端校验唯一）。
	// 备件明细：界面数组 ↔ partsJson 字符串；附件暂无界面，编辑时随行数据原样回传以免丢失。
	// 工时/总成本：工时按开始/完成时间自动计算，总成本按备件数量×单价汇总；两者均可手工修改。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '/@/views/wms/common/wmsRefSelect.vue';
	import WmsUserSelect from '/@/views/wms/common/wmsUserSelect.vue';
	import { wmsDeviceApi, wmsDeviceMaintenanceApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
		// 备件行：{ code, name, qty, price }
		parts: [] as any[],
	});

	// 打开弹窗（列表页传入整行数据或初始对象）
	const openDialog = (row: any) => {
		// 先重置校验再赋值，避免 resetFields 把刚写入的值按首次打开时的初始值回滚
		formRef.value?.resetFields();
		state.ruleForm = JSON.parse(JSON.stringify(row));
		// datetime 回显：ISO 串（2026-10-23T14:30:00）转为选择器识别的空格分隔格式
		['reportTime', 'startTime', 'endTime'].forEach((k) => {
			if (typeof state.ruleForm[k] === 'string' && state.ruleForm[k]) state.ruleForm[k] = state.ruleForm[k].replace('T', ' ').substring(0, 19);
		});
		// 备件 json → 数组（历史脏数据解析失败时按空处理，不阻塞编辑）
		try {
			const parsed = state.ruleForm.partsJson ? JSON.parse(state.ruleForm.partsJson) : [];
			state.parts = Array.isArray(parsed) ? parsed : [];
		} catch {
			state.parts = [];
		}
		// 注意：打开时不触发自动汇总，保留库内工时/总成本（总成本可能被手工调整过）
		state.isShowDialog = true;
	};

	// 工时(分钟)：开始/完成时间都有且完成不早于开始时，自动计算时间差；否则置 0
	// 计算后仍可手工修改，下次改动开始/完成时间会重新计算
	const calcLaborMinutes = () => {
		const start = state.ruleForm.startTime ? new Date(String(state.ruleForm.startTime).replace(/-/g, '/')) : null;
		const end = state.ruleForm.endTime ? new Date(String(state.ruleForm.endTime).replace(/-/g, '/')) : null;
		if (!start || !end || Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || end < start) {
			state.ruleForm.laborMinutes = 0;
			return;
		}
		state.ruleForm.laborMinutes = Math.round((end.getTime() - start.getTime()) / 60000);
	};

	// 总成本(元)：Σ(备件数量 × 单价)，保留两位小数
	// 汇总后仍可手工修改，下次改备件数量/单价或增删备件时才会重新汇总
	const calcTotalCost = () => {
		const total = state.parts.reduce((sum, p) => sum + Number(p.qty || 0) * Number(p.price || 0), 0);
		state.ruleForm.totalCost = Math.round(total * 100) / 100;
	};

	const addPart = () => {
		state.parts.push({ code: '', name: '', qty: 1, price: 0 });
		calcTotalCost();
	};

	const removePart = (index: number) => {
		state.parts.splice(index, 1);
		calcTotalCost();
	};

	// 提交：id 有值走编辑，否则走新增
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;

			// 行数据里的设备导航对象不提交（后端只需 deviceId），备件数组转回 json 列
			const payload = { ...state.ruleForm };
			delete payload.device;
			const parts = state.parts.filter((p) => (p.code && String(p.code).trim()) || (p.name && String(p.name).trim()));
			payload.partsJson = parts.length ? JSON.stringify(parts.map((p) => ({ code: p.code ?? '', name: p.name ?? '', qty: Number(p.qty ?? 0), price: Number(p.price ?? 0) }))) : null;

			if (payload.id > 0) await wmsDeviceMaintenanceApi.update(payload);
			else await wmsDeviceMaintenanceApi.add(payload);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
