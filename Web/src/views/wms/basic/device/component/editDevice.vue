<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="760px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<!-- 编码非必填：留空时后端按设备名称自动生成，也可手工填写覆盖 -->
					<el-form-item label="设备编码" prop="deviceCode">
						<el-input v-model="state.ruleForm.deviceCode" placeholder="留空将根据设备名称自动生成" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="设备名称" prop="deviceName" :rules="[{ required: true, message: '请输入设备名称', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.deviceName" placeholder="如 1号堆垛机" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="设备类型">
						<g-sys-dict v-model="state.ruleForm.deviceType" code="WmsDeviceTypeEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属仓库" prop="warehouseId" :rules="[{ required: true, message: '请选择仓库', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="选择仓库" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="WmsDeviceStatusEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="维保周期(天)">
						<el-input-number v-model="state.ruleForm.maintainCycle" :min="0" :step="1" placeholder="如 180" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="上次维保时间">
						<!-- 只读：由「设备维护」新增记录时同步报修时间，不允许手工改 -->
						<el-date-picker v-model="state.ruleForm.lastMaintainTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" placeholder="由设备维护记录自动更新" disabled style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="提醒天数(天)">
						<el-input-number v-model="state.ruleForm.nextMaintainTime" :min="0" :step="1" :precision="0" placeholder="如 7（提前提醒）" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="通讯IP">
						<el-input v-model="state.ruleForm.deviceIp" placeholder="如 192.168.1.10（可空）" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="通讯端口">
						<el-input-number v-model="state.ruleForm.port" :min="1" :max="65535" :step="1" placeholder="如 4840" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="通讯协议">
						<el-select v-model="state.ruleForm.protocolType" placeholder="选择协议（可空）" clearable style="width: 100%">
							<el-option label="OPC UA" value="OPC UA" />
							<el-option label="TCP" value="TCP" />
							<el-option label="Modbus" value="Modbus" />
						</el-select>
					</el-form-item>
				</el-col>
				<!-- X/Y/Z 坐标与优先级 2026-10 起不再在界面维护（界面隐藏，字段仍随行数据原样提交，后端默认值不变） -->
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

<script lang="ts" setup name="wmsEditDevice">
	// ============================================================================
	// 设备编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	// 上次维保时间为只读 datetime（由设备维护记录新增时同步），提醒天数为整数。
	// 编辑回显时后端 ISO 串（带 T）统一替换为标准格式再回填。
	// ============================================================================
	import { reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '/@/views/wms/common/wmsRefSelect.vue';
	import { wmsDeviceApi, wmsWarehouseApi } from '/@/api/wms';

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
		// datetime 回显：ISO 串（2026-10-23T14:30:00）转为选择器识别的空格分隔格式
		// nextMaintainTime 已改为整数「提醒天数」，不参与时间格式化
		['lastMaintainTime'].forEach((k) => {
			if (typeof state.ruleForm[k] === 'string' && state.ruleForm[k]) state.ruleForm[k] = state.ruleForm[k].replace('T', ' ').substring(0, 19);
		});
		state.isShowDialog = true;
	};

	// 提交：id 有值走编辑，否则走新增（设备编码唯一性由后端校验）
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			if (state.ruleForm.id > 0) await wmsDeviceApi.update(state.ruleForm);
			else await wmsDeviceApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
