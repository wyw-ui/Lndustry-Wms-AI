<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="860px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属仓库" prop="warehouseId" :rules="[{ required: true, message: '请选择仓库', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="选择仓库" width="100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="策略编码" prop="strategyCode" :rules="[{ required: true, message: '请输入策略编码', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.strategyCode" placeholder="同仓库下唯一，如 PUTAWAY_NORMAL" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="策略名称" prop="strategyName" :rules="[{ required: true, message: '请输入策略名称', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.strategyName" placeholder="如 上架策略-常规" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="策略类型">
						<g-sys-dict v-model="state.ruleForm.strategyType" code="WmsStrategyTypeEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="执行优先级">
						<el-input-number v-model="state.ruleForm.priority" :min="0" :step="1" placeholder="越小越优先" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="禁止库区">
						<!-- 弹框多选（按所选仓库过滤库区）；库区为 json 字符串数组，提交时序列化。
						     「允许库区」2026-10 已下线：字段 allow_zone_ids 与界面一并删除 -->
						<WmsZoneMultiPicker v-model="forbidZones" :warehouse-id="state.ruleForm.warehouseId" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="库位规则" prop="allocationRule" :rules="[{ required: true, message: '请选择库位规则', trigger: 'change' }]">
						<!-- 规则清单随「策略类型」联动：出库 6 条 / 入库 6 条，数据源为后端 WmsAllocationRule，
						     选择类型后自动重拉并重置为该类型默认规则（避免出库策略配到入库规则） -->
						<el-select v-model="state.ruleForm.allocationRule" placeholder="选择库位规则" style="width: 100%">
							<el-option v-for="o in allocationRuleOptions" :key="o.value" :label="o.label" :value="o.value">
								<span>{{ o.label }}</span>
								<span style="color: #909399; font-size: 12px; margin-left: 8px">{{ o.description }}</span>
							</el-option>
						</el-select>
						<div v-if="!allocationRuleOptions.length" style="color: #909399; font-size: 12px">该策略类型无需配置分配规则</div>
					</el-form-item>
				</el-col>
				<!-- 2026-11 已删除「兜底行为 fallback_strategy」字段：选不出候选时统一返回空，由调用方提示调整策略 -->
				<!-- 2026-11 已删除「同品聚拢 / 辅助规则 / 巷道均衡 / 均衡维度 / 负载差值阈值」5 个字段：
				     同品聚拢能力合并进「库位规则 = 合并/混放(MERGE)」，巷道均衡未落地，避免出现可配但不生效的假开关 -->
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="WmsStrategyStatusEnum" render-as="radio" />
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

<script lang="ts" setup name="wmsEditStrategy">
	// ============================================================================
	// 策略编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	//
	// 【规则取值】allocationRule 是算法内部契约值（非枚举、不进系统字典），
	//   由后端 WmsAllocationRule 清单按策略类型下发，前端不再维护第二份规则数组。
	// 【库区多选 ↔ json 字符串】库内 forbidZoneIds 是 json 字符串数组（存 zone id，
	//   如 ["1300000000301","1300000000302"]）：打开时 parse 回数组给多选，提交时 JSON.stringify 存回。
	//   「允许库区 allowZoneIds」2026-10 已下线：DB 字段、实体、VO、界面均已删除。
	// 【IsDelete 必须随行回传】整行里带 IsDelete，防止更新时把软删标志写回 false（见后端 Vo 注释）。
	// ============================================================================
	import { reactive, ref, watch } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '/@/views/wms/common/wmsRefSelect.vue';
	import WmsZoneMultiPicker from '/@/views/wms/common/wmsZoneMultiPicker.vue';
	import { wmsStrategyApi, wmsWarehouseApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
	});

	// 分配规则下拉：按策略类型从后端拉（出库 6 条 / 入库 6 条），与 WmsAllocationRule 算法清单同源，
	// 不在前端维护第二份规则数组 —— 新增规则只改后端常量 + 加一个策略类即可
	const allocationRuleOptions = ref<any[]>([]);


	// 按策略类型加载可选规则：出库（1）= 整托优先/FIFO/FEFO/LIFO/波次拣选/清空优先；入库（2）= 固定/空位/就近/合并/属性/托盘散堆
	// 规则不属于当前类型（历史脏数据）时重置为该类型第一条（默认规则），保证保存时能通过后端校验
	const loadRuleOptions = async (strategyType?: number) => {
		if (strategyType !== 1 && strategyType !== 2) {
			allocationRuleOptions.value = [];
			return;
		}
		const res = await wmsStrategyApi.ruleOptions(strategyType);
		allocationRuleOptions.value = res.data?.result ?? [];
		if (allocationRuleOptions.value.length && !allocationRuleOptions.value.some((o: any) => o.value === state.ruleForm.allocationRule)) {
			state.ruleForm.allocationRule = allocationRuleOptions.value[0].value;
		}
	};

	// 切换策略类型 → 规则清单联动并重置规则（出库规则不能配到入库策略上）
	watch(
		() => state.ruleForm.strategyType,
		(val, old) => {
			// 打开弹窗时整体赋值会触发一次，old 为 undefined，此时由 openDialog 主动加载，避免重复请求
			if (old === undefined) return;
			loadRuleOptions(val);
		}
	);

	// 库区多选的临时数组（与表单 json 字符串字段双向转换；弹框组件内部按仓库拉库区候选）
	// 「允许库区 allowZoneIds」已下线删除，只保留禁止库区
	const forbidZones = ref<string[]>([]);

	// json 字符串 → 数组（null/空串/非法 JSON 一律回空数组，容错优先）
	const parseZoneIds = (val: any): string[] => {
		if (!val) return [];
		try {
			const arr = JSON.parse(val);
			return Array.isArray(arr) ? arr.map((x: any) => String(x)) : [];
		} catch {
			return [];
		}
	};

	// 【修复】切换仓库后清空已选库区：库区是按仓库过滤的，原选择属于旧仓库，留着会张冠李带存进策略。
	// 首次打开（由 undefined → 具体仓库）不清，保证编辑时回显已有选择。
	let lastWarehouseId: number | undefined = undefined;
	watch(
		() => state.ruleForm.warehouseId,
		(val) => {
			if (lastWarehouseId !== undefined && val !== lastWarehouseId && forbidZones.value.length > 0) {
				forbidZones.value = [];
				ElMessage.info('已切换仓库，原勾选库区不属于新仓库，已自动清空');
			}
			lastWarehouseId = val;
		}
	);

	// 打开弹窗（列表页传入整行数据或初始对象）
	const openDialog = async (row: any) => {
		// 先重置校验再赋值，避免 resetFields 把刚写入的值按首次打开时的初始值回滚
		formRef.value?.resetFields();
		state.ruleForm = JSON.parse(JSON.stringify(row));
		// json 字符串 → 多选数组（allowZoneIds 字段已下线，不再回显）
		forbidZones.value = parseZoneIds(state.ruleForm.forbidZoneIds);
		// 记录本次打开的仓库基准，避免 watch 把回显仓库当成「刚切换」而误清空已选库区
		lastWarehouseId = state.ruleForm.warehouseId;
		state.isShowDialog = true;
		// 按当前策略类型加载规则下拉（打开时不走 watch，避免重复请求）
		await loadRuleOptions(state.ruleForm.strategyType);
	};

	// 提交：id 有值走编辑，否则走新增；多选数组序列化回 json 字符串
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			state.ruleForm.forbidZoneIds = forbidZones.value.length ? JSON.stringify(forbidZones.value) : null;

			if (state.ruleForm.id > 0) await wmsStrategyApi.update(state.ruleForm);
			else await wmsStrategyApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>
