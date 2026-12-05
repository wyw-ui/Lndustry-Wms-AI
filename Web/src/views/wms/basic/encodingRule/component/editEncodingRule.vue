<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="820px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> {{ props.title }} </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="业务标识" prop="bizCode" :rules="[{ required: true, message: '请输入业务标识', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.bizCode" placeholder="唯一标识，如 INBOUND_ORDER（保存后不可改）" clearable :disabled="isEdit" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="规则名称" prop="ruleName" :rules="[{ required: true, message: '请输入规则名称', trigger: 'blur' }]">
						<el-input v-model="state.ruleForm.ruleName" placeholder="如 入库单号规则-日重置" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="场景">
						<!-- 库位场景（sceneType=1）不再由本页维护，选项里过滤掉 -->
						<g-sys-dict v-model="state.ruleForm.sceneType" code="WmsEncodingRuleSceneEnum" render-as="radio" :on-item-filter="excludeLocationScene" />
					</el-form-item>
				</el-col>
				<!-- 模板归属仅库位场景展示 -->
				<el-col v-if="state.ruleForm.sceneType === 1" :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="模板归属">
						<g-sys-dict v-model="state.ruleForm.warehouseType" code="WmsEncodingWarehouseTypeEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="段间分隔符">
						<el-input v-model="state.ruleForm.sectionSymbol" maxlength="5" placeholder="如 -" clearable />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="分段配置">
						<!-- 分段按列表维护（每行一段、顺序即拼接顺序）；读取时把 JSON 解析成列表，保存时再序列化回 JSON 写入 segmentConfig -->
						<div class="seg-list">
							<div v-for="(seg, i) in state.segments" :key="i" class="seg-row">
								<span class="seg-idx">{{ i + 1 }}</span>
								<el-select v-model="seg.type" style="width: 104px">
									<el-option v-for="t in SEG_TYPES" :key="t.value" :label="t.label" :value="t.value" />
								</el-select>
								<!-- 各类型参数：FIXED→固定文本；DATE→日期格式（可选预设也可自输）；SEQ→无参数 -->
								<el-input v-if="seg.type === 'FIXED'" v-model="seg.value" placeholder="固定文本，如 RK" clearable />
								<el-select
									v-else-if="seg.type === 'DATE'"
									v-model="seg.format"
									filterable
									allow-create
									default-first-option
									placeholder="日期格式，如 yyyyMMdd"
									style="flex: 1"
								>
									<el-option v-for="f in DATE_FORMATS" :key="f" :label="f" :value="f" />
								</el-select>
								<span v-else class="seg-tip">流水号（位数取「流水位数」，左补 0）</span>
								<span class="seg-op">
									<el-button text :disabled="i === 0" title="上移" @click="moveSegment(i, -1)">
										<el-icon><ele-ArrowUp /></el-icon>
									</el-button>
									<el-button text :disabled="i === state.segments.length - 1" title="下移" @click="moveSegment(i, 1)">
										<el-icon><ele-ArrowDown /></el-icon>
									</el-button>
									<!-- 分段最少 2 项：保底段不允许删除（与后端 ValidateSegmentConfig 同口径） -->
									<el-button
										text
										:disabled="state.segments.length <= SEG_MIN"
										:title="state.segments.length <= SEG_MIN ? `分段配置最少 ${SEG_MIN} 项` : '删除该段'"
										@click="state.segments.splice(i, 1)"
									>
										<el-icon><ele-Delete /></el-icon>
									</el-button>
								</span>
							</div>
						</div>
						<!-- 分段最多 3 项：达上限禁用添加按钮（与后端 ValidateSegmentConfig 同口径） -->
						<el-button type="primary" plain style="margin-top: 8px" :disabled="state.segments.length >= SEG_MAX" @click="addSegment">
							<el-icon style="margin-right: 3px; vertical-align: middle"><ele-Plus /></el-icon>添加分段
						</el-button>
						<div class="form-tip">
							各段按顺序用「段间分隔符」拼接，分段最少 {{ SEG_MIN }} 项、最多 {{ SEG_MAX }} 项；段类型：固定文本 / 日期（.NET 格式串）/ 流水。保存后可点「生成测试」验证。
						</div>
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="6" :md="6" :lg="6" :xl="6" class="mb20">
					<el-form-item label="流水步长">
						<el-input-number v-model="state.ruleForm.seqStep" :min="1" :step="1" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="6" :md="6" :lg="6" :xl="6" class="mb20">
					<el-form-item label="初始值">
						<el-input-number v-model="state.ruleForm.seqInitValue" :min="0" :step="1" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="6" :md="6" :lg="6" :xl="6" class="mb20">
					<el-form-item label="流水位数">
						<el-input-number v-model="state.ruleForm.seqLength" :min="1" :max="20" :step="1" style="width: 100%" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="6" :md="6" :lg="6" :xl="6" class="mb20">
					<el-form-item label="状态">
						<g-sys-dict v-model="state.ruleForm.status" code="WmsEncodingRuleStatusEnum" render-as="radio" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-form-item label="备注">
						<el-input v-model="state.ruleForm.remark" type="textarea" :rows="2" placeholder="备注（可空）" />
					</el-form-item>
				</el-col>
				<!-- 只读信息：流水当前值，编辑时随行回传（后端以库内为准，防止覆盖发号进度） -->
				<el-col v-if="isEdit" :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<el-alert type="info" :closable="false" show-icon>
						<template #title> 流水当前值：{{ state.ruleForm.seqCurrentValue ?? 0 }}（「生成测试」与业务取号会推进该值） </template>
					</el-alert>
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

<script lang="ts" setup name="wmsEditEncodingRule">
	// ============================================================================
	// 编码规则编辑弹窗
	// 约定：id 为空或 0 表示新增，否则为编辑；提交后通知列表页刷新。
	//
	// 【bizCode 保存后不可改】一个业务对象一条规则（唯一键 uk_object_active），
	//   改标识等于换了一个业务对象，故编辑时禁用；新增时后端会先清理同标识软删死行。
	// 【segmentConfig】库内仍是 JSON 数组（后端字段不变），前端改为「列表形式」编辑：
	//   打开弹窗把 JSON.parse 成 segments 列表回显 → 列表里增删改/排序 → 提交时校验并 JSON.stringify 写回。
	//   分段数量限制最少 2 项、最多 3 项：增删按钮即时禁用 + 提交校验，与后端
	//   ValidateSegmentConfig（SegmentMinCount/SegmentMaxCount）同口径，双保险。
	//   存量规则不足 2 段时打开弹窗自动补齐到 2 段（否则无法保存）。
	// 【编辑保护】编辑回传整行，流水进度由后端以库内为准（防止客户端默认值覆盖发号进度）。
	// （原 version 乐观锁已随表列移除）
	// ============================================================================
	import { computed, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import { wmsEncodingRuleApi } from '/@/api/wms';

	const props = defineProps({ title: String });
	const emits = defineEmits(['handleQuery']);

	// 场景下拉过滤：库位场景（sceneType=1，含模板归属）已不由本页维护，选项里不再展示
	const excludeLocationScene = (dict: any) => Number(dict?.value) !== 1;

	// 分段数量限制（与后端 WmsEncodingRuleService.SegmentMinCount/SegmentMaxCount 同口径）
	const SEG_MIN = 2;
	const SEG_MAX = 3;

	// 分段类型（与后端段类型一致：FIXED 固定文本 / DATE 日期 / SEQ 流水）
	const SEG_TYPES = [
		{ value: 'FIXED', label: '固定文本' },
		{ value: 'DATE', label: '日期' },
		{ value: 'SEQ', label: '流水' },
	];
	// 日期格式预设（可下拉选也可自己输入，对应 .NET 日期格式串）
	const DATE_FORMATS = ['yyyyMMdd', 'yyyyMMddHHmmss', 'yyMMdd', 'yyyy-MM-dd', 'yyyyMM'];

	/** 分段列表项（type 必有；value 仅 FIXED 用，format 仅 DATE 用） */
	type Segment = { type: string; value?: string; format?: string };

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as any,
		segments: [] as Segment[],
	});

	// 是否编辑态（bizCode 禁改 + 显示只读流水信息）
	const isEdit = computed(() => state.ruleForm.id > 0);

	// 存量 JSON → 分段列表（解析失败/空数组返回空，由调用方补默认一行，避免脏数据卡死编辑）
	const parseSegments = (json?: string): Segment[] => {
		try {
			const arr = JSON.parse(json || '[]');
			if (Array.isArray(arr)) return arr.filter((s: any) => s && s.type).map((s: any) => ({ ...s }));
		} catch {
			/* 非法 JSON 视为无分段，重新配置即可 */
		}
		return [];
	};

	// 分段列表 → JSON（按类型裁掉不相关字段，保证存库结构与既有数据一致）
	const buildSegmentJson = () =>
		JSON.stringify(
			state.segments.map((s) =>
				s.type === 'FIXED' ? { type: 'FIXED', value: (s.value || '').trim() } : s.type === 'DATE' ? { type: 'DATE', format: (s.format || '').trim() } : { type: 'SEQ' }
			)
		);

	// 列表校验（与后端同口径：段数限制 2~3 + 每段参数齐全），返回中文错误或空串表示通过
	const validateSegments = (): string => {
		if (state.segments.length < SEG_MIN) return `分段配置最少 ${SEG_MIN} 项`;
		if (state.segments.length > SEG_MAX) return `分段配置最多 ${SEG_MAX} 项`;
		for (let i = 0; i < state.segments.length; i++) {
			const s = state.segments[i];
			const no = `第 ${i + 1} 段`;
			if (!s.type) return `${no} 未选择段类型`;
			if (s.type === 'FIXED' && !(s.value || '').trim()) return `${no}（固定文本）内容不能为空`;
			if (s.type === 'DATE' && !(s.format || '').trim()) return `${no}（日期）格式不能为空`;
		}
		return '';
	};

	// 追加一段（默认加固定文本，作为新增起点；上限由添加按钮 disabled 控制，这里再兜底）
	const addSegment = () => {
		if (state.segments.length >= SEG_MAX) return ElMessage.warning(`分段配置最多 ${SEG_MAX} 项`);
		state.segments.push({ type: 'FIXED', value: '' });
	};

	// 段排序（编码顺序即列表顺序）：dir=-1 上移，dir=1 下移
	const moveSegment = (i: number, dir: number) => {
		const j = i + dir;
		if (j < 0 || j >= state.segments.length) return;
		[state.segments[i], state.segments[j]] = [state.segments[j], state.segments[i]];
	};

	// 打开弹窗（列表页传入整行数据或初始对象）
	const openDialog = (row: any) => {
		// 先重置校验再赋值，避免 resetFields 把刚写入的值按首次打开时的初始值回滚
		formRef.value?.resetFields();
		state.ruleForm = JSON.parse(JSON.stringify(row));
		// 已有 JSON 解析为列表回显；不足 2 段（含空配置）自动补齐到下限——
		// 保存后端有段数校验，不补齐会让存量 1 段规则永远改不动
		state.segments = parseSegments(state.ruleForm.segmentConfig);
		while (state.segments.length < SEG_MIN) addSegment();
		state.isShowDialog = true;
	};

	// 提交：id 有值走编辑，否则走新增（唯一性/乐观锁由后端校验）
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			// 列表 → JSON 写回表单，后续流程（回传后端）与原实现完全一致
			const err = validateSegments();
			if (err) return ElMessage.error(err);
			state.ruleForm.segmentConfig = buildSegmentJson();

			if (state.ruleForm.id > 0) await wmsEncodingRuleApi.update(state.ruleForm);
			else await wmsEncodingRuleApi.add(state.ruleForm);

			state.isShowDialog = false;
			ElMessage.success('保存成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>

<style lang="scss" scoped>
	.form-tip {
		margin-top: 4px;
		font-size: 12px;
		line-height: 1.6;
		color: var(--el-text-color-secondary);
	}

	/* 分段列表：每行一段，序号 + 类型 + 参数 + 排序/删除操作 */
	.seg-list {
		width: 100%;
		border: 1px solid var(--el-border-color-light);
		border-radius: 4px;
		padding: 6px;
	}

	.seg-row {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 4px 2px;

		& + .seg-row {
			border-top: 1px dashed var(--el-border-color-lighter);
		}
	}

	.seg-idx {
		width: 20px;
		flex-shrink: 0;
		text-align: center;
		font-size: 12px;
		color: var(--el-text-color-secondary);
	}

	.seg-tip {
		flex: 1;
		font-size: 12px;
		color: var(--el-text-color-secondary);
	}

	.seg-op {
		flex-shrink: 0;
		display: inline-flex;

		.el-button {
			padding: 5px;
			margin-left: 0;
		}
	}
</style>
