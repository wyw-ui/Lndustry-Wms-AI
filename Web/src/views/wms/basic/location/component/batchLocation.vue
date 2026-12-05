<template>
	<el-dialog v-model="state.isShowDialog" draggable :close-on-click-modal="false" width="760px">
		<template #header>
			<div style="color: #fff">
				<el-icon size="16" style="margin-right: 3px; display: inline; vertical-align: middle"> <ele-Edit /> </el-icon>
				<span> 批量配置库位 </span>
			</div>
		</template>

		<el-form :model="state.ruleForm" ref="formRef" label-width="auto">
			<el-row :gutter="35">
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<!-- 生成规则说明：只保留「列层矩阵」一种生成方式（序号模式已按需求移除） -->
					<el-alert
						type="info"
						:closable="false"
						show-icon
						title="矩阵规则：编码 = 排号-列-层（排号自动取巷道表 row_no），如 1-2-1；双深时每个位置生成前后两个库位，编码如 1-2-1-1 内侧 / 1-2-1-2 外侧；可添加多个巷道，列/层/深度等参数共用，每个巷道各生成一套"
					/>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属仓库" prop="warehouseId" :rules="[{ required: true, message: '所属仓库不能为空', trigger: 'change' }]">
						<WmsRefSelect v-model="state.ruleForm.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="请选择仓库" @update:modelValue="onWarehouseChange" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="所属库区" prop="zoneId">
						<!-- 级联：按所选仓库过滤库区（params 变化 WmsRefSelect 自动重拉，未选仓库列全部） -->
						<WmsRefSelect v-model="state.ruleForm.zoneId" :api="wmsZoneApi" :params="{ warehouseId: state.ruleForm.warehouseId }" label-field="name" placeholder="可不选（未划分库区）" />
					</el-form-item>
				</el-col>

				<!-- ===== 巷道行：同一批可加多个巷道，每行一个巷道（带出排号），列/层/深度等参数共用 ===== -->
				<el-col :xs="24" :sm="24" :md="24" :lg="24" :xl="24" class="mb20">
					<div class="aisle-head">
						<span class="aisle-title">巷道列表（{{ state.ruleForm.aisles?.length || 0 }} 条，列/层/深度等参数共用）</span>
						<el-button
							type="primary"
							link
							icon="ele-Plus"
							:disabled="!state.ruleForm.warehouseId"
							:title="state.ruleForm.warehouseId ? '' : '请先选择所属仓库'"
							@click="addAisle"
						>
							添加巷道
						</el-button>
					</div>
					<div v-for="(row, index) in state.ruleForm.aisles" :key="index" class="aisle-row">
						<el-form-item
							:label="'巷道 ' + (index + 1)"
							:prop="`aisles.${index}.aisleId`"
							:rules="[{ required: true, message: '所属巷道不能为空', trigger: 'change' }]"
							class="aisle-item"
						>
							<!-- 巷道按所选仓库过滤：params 变化时 WmsRefSelect 自动重拉（warehouseId 为空则列全部） -->
							<WmsRefSelect v-model="row.aisleId" :api="aisleApi" :params="{ warehouseId: state.ruleForm.warehouseId }" label-field="name" placeholder="请选择巷道" />
						</el-form-item>
						<!-- 矩阵模式：选中巷道后带出巷道表 row_no（库位行号与编码首段的唯一来源），未设排号则红字拦截提示 -->
						<el-form-item label="排号" class="aisle-item">
							<!-- 只展示排号数字，不带 row_no = 前缀（内部字段名对操作员无意义） -->
							<span v-if="rowNoOf(row.aisleId) !== null" class="rowno-text">{{ rowNoOf(row.aisleId) }}</span>
							<span v-else-if="row.aisleId" class="rowno-empty">该巷道未设置排号，请先在巷道管理维护</span>
							<span v-else class="rowno-empty">选择巷道后自动带出排号</span>
						</el-form-item>
						<el-button type="danger" link icon="ele-Delete" :disabled="state.ruleForm.aisles.length <= 1" @click="removeAisle(index)">删除</el-button>
					</div>
				</el-col>

				<!-- ===== 矩阵公共参数：列数 + 层数 + 深度类型 ===== -->
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="每排列数" prop="colCount" :rules="[{ required: true, message: '列数不能为空', trigger: 'blur' }]">
						<el-input-number v-model="state.ruleForm.colCount" class="w100" :min="1" :max="100" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="每列层数" prop="layerCount" :rules="[{ required: true, message: '层数不能为空', trigger: 'blur' }]">
						<el-input-number v-model="state.ruleForm.layerCount" class="w100" :min="1" :max="100" />
					</el-form-item>
				</el-col>
				<!-- 深度类型：双深 = 同一巷道同一行列层生成前(depth_no=1)/后(depth_no=2) 两个库位 -->
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="深度类型">
						<el-radio-group v-model="state.ruleForm.depthType">
							<el-radio value="2">单深</el-radio>
							<el-radio value="1">双深（前后双排）</el-radio>
						</el-radio-group>
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="库位类型" prop="locationType">
						<g-sys-dict v-model="state.ruleForm.locationType" code="wms_location_type" render-as="select" placeholder="请选择" />
					</el-form-item>
				</el-col>

				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="最大承重(kg)">
						<el-input-number v-model="state.ruleForm.maxWeight" class="w100" :min="0" :precision="3" />
					</el-form-item>
				</el-col>
				<el-col :xs="24" :sm="12" :md="12" :lg="12" :xl="12" class="mb20">
					<el-form-item label="最大容积(m³)">
						<el-input-number v-model="state.ruleForm.maxVolume" class="w100" :min="0" :precision="3" />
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

<script lang="ts" setup name="wmsBatchLocation">
	// ============================================================================
	// 库位批量配置弹窗
	// 一条巷道往往有几十上百个连续库位，一个一个新增不现实。生成方式只保留一种：
	//  列层矩阵：行号自动取巷道表 row_no（选中巷道即带出），
	//    编码 = 排号-列-层（如 1-2-1），后端同步写入行/列/层并生成库位名称；
	//    深度类型可选单深/双深：双深同一行列层生成前后两个库位（depth_no=1/2），
	//    编码加深度尾缀（1-2-1-1 内侧 / 1-2-1-2 外侧）。
	//  （原「序号」生成模式已按需求移除：前端选项与后端 BatchAdd 的 seq 分支一并删除）
	//
	// 【多巷道】同一仓库可一次添加多个巷道（动态行 aisles[]），列/层/深度/类型等公共参数只填一份，
	//          后端逐巷道各生成一套；每行专属参数只有巷道选择（排号取 row_no）。
	// 【排号来源】巷道列表一次拉取建 id→row_no 映射，行内只读展示；未设排号/重复排号在提交前拦截，
	//            后端 BatchAdd 也会再校验一遍（前端数据可能过期）。
	// 【巷道上限】未选仓库不能添加（按钮禁用）；选中仓库后按该仓库返回的巷道数量限制可添加行数——
	//            点「添加巷道」即时拦截 + 切换仓库裁剪超限空行 + 提交前兜底，后端 BatchAdd 二次校验。
	// ============================================================================
	import { nextTick, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsRefSelect from '../../../common/wmsRefSelect.vue';
	import { wmsLocationApi, wmsWarehouseApi, wmsZoneApi, wmsAisleApi } from '/@/api/wms';

	const emits = defineEmits(['handleQuery']);

	// 巷道动态行：显式类型让模板 v-for 的 row 能解析到 aisleId
	// （aisles 若是 any[]，IDE 对 v-for 的 row 推断不到属性，会报 Unresolved variable aisleId）
	interface AisleRow {
		aisleId?: any;
	}

	// 表单模型：显式列出用到的字段——原先 ruleForm 是 {} as any，IDE 解析不到属性会报
	// Unresolved variable（maxWeight/maxVolume/aisles 等）；表单未填的用可选，
	// 巷道动态行 aisles 声明为必填，避免下面脚本/模板访问时又报 possibly undefined
	interface BatchLocationForm {
		locationType: string;
		depthType: string;
		colCount: number;
		layerCount: number;
		warehouseId?: any;
		zoneId?: any;
		maxWeight?: number;
		maxVolume?: number;
		remark?: string;
		aisles: AisleRow[];
	}

	const formRef = ref();
	const state = reactive({
		isShowDialog: false,
		ruleForm: {} as BatchLocationForm,
	});

	// 巷道「id → row_no」映射（一次拉取全量巷道；行号展示与提交前校验都用它）
	const aisleRowNo = ref<Record<number, number | null>>({});
	const rowNoOf = (id?: number): number | null => (id ? aisleRowNo.value[id] ?? null : null);

	// 巷道上限：只按【所选仓库】返回的巷道数量计算（未选仓库=0 不允许添加，选完仓库才能加行）
	const aisleList = ref<any[]>([]);
	const aisleCountOf = (warehouseId?: number): number =>
		warehouseId ? aisleList.value.filter((a) => a.warehouseId === warehouseId).length : 0;

	// 巷道下拉：按当前所选仓库过滤（WmsRefSelect 统一调 getList，这里转到后端「按仓库列表」接口，
	// 仓库变化时组件靠 params 自动重拉，选到别的仓库的巷道就不会再出现）
	const aisleApi = { getList: (params?: { warehouseId?: number }) => wmsAisleApi.getListByWarehouse(params?.warehouseId) };

	// 切换仓库：原已选库区/巷道都属于旧仓库，清掉重选，避免提交时报「存在不属于所选仓库的库区/巷道」；
	// 新仓库巷道数可能更少——行内已全部清空，顺手裁掉超出新仓库上限的空行，保持行数始终 ≤ 所选仓库巷道总数
	const onWarehouseChange = () => {
		state.ruleForm.zoneId = undefined;
		state.ruleForm.aisles?.forEach((r: any) => (r.aisleId = undefined));
		const total = aisleCountOf(state.ruleForm.warehouseId);
		if (total > 0 && state.ruleForm.aisles.length > total) state.ruleForm.aisles.length = total;
	};

	const loadAisles = async () => {
		try {
			const res = await wmsAisleApi.getList();
			const items: any[] = res.data?.result?.items ?? res.data?.result ?? [];
			aisleList.value = items;
			aisleRowNo.value = Object.fromEntries(items.map((a) => [a.id, a.rowNo ?? null]));
		} catch {
			aisleList.value = []; // 拉取失败仅影响展示与行数上限，校验以后端为准
			aisleRowNo.value = {}; // 拉取失败仅影响展示，行号校验以后端为准
		}
	};

	// 打开弹窗：巷道行先给一行，选完仓库可继续添加
	const openDialog = async () => {
		state.ruleForm = {
			locationType: 'PALLET',
			depthType: '2', // 2=单深（默认），1=双深
			colCount: 3,
			layerCount: 2,
			aisles: [{ aisleId: undefined }],
		};
		state.isShowDialog = true;
		await loadAisles();
		// 先赋值再清校验（resetFields 会按首次渲染的初始值回滚数据，此处只清校验状态）
		nextTick(() => formRef.value?.clearValidate());
	};

	// 巷道动态行：先选仓库，再按该仓库的巷道总数限制行数（每行需选不同巷道，超限不加行）
	const addAisle = () => {
		if (!state.ruleForm.warehouseId) {
			ElMessage.warning('请先选择所属仓库，再添加巷道');
			return;
		}
		const total = aisleCountOf(state.ruleForm.warehouseId);
		if (state.ruleForm.aisles.length >= total) {
			ElMessage.warning(`添加巷道总数量不能超过该仓库下巷道总数（${total}）`);
			return;
		}
		state.ruleForm.aisles.push({ aisleId: undefined });
	};
	const removeAisle = (index: number) => state.ruleForm.aisles.splice(index, 1);

	// 提交批量生成（前置校验与后端 BatchAdd 的矩阵规则一一对应）
	const submit = () => {
		formRef.value?.validate(async (valid: boolean) => {
			if (!valid) return;
			const rows = state.ruleForm.aisles;
			// 巷道总行数兜底：不能超过所选仓库下巷道总数（数据可能在弹窗打开后发生变化）
			const whTotal = aisleCountOf(state.ruleForm.warehouseId);
			if (rows.length > whTotal) {
				ElMessage.warning(`添加巷道总数量不能超过该仓库下巷道总数（${whTotal}）`);
				return;
			}
			// 双深每个位置生成 2 个库位，合计上限与后端一致
			const depthCount = state.ruleForm.depthType === '1' ? 2 : 1;
			if (state.ruleForm.colCount * state.ruleForm.layerCount * depthCount * rows.length > 5000) {
				ElMessage.warning('本批合计最多生成 5000 个库位');
				return;
			}
			// 行号来自巷道 row_no：必须已设置，且所选巷道间不能重复（与后端校验同口径）
			const rowNos: number[] = [];
			for (const r of rows) {
				const rn = rowNoOf(r.aisleId);
				if (rn === null || rn <= 0) {
					ElMessage.warning('存在未设置排号 row_no 的巷道，请先在巷道管理维护');
					return;
				}
				if (rowNos.includes(rn)) {
					ElMessage.warning(`所选巷道存在重复的排号 row_no=${rn}`);
					return;
				}
				rowNos.push(rn);
			}
			// 提交：巷道行只带 aisleId，公共参数（含 depthType）原样带上
			const payload = {
				...state.ruleForm,
				aisles: rows.map((r) => ({ aisleId: r.aisleId })),
			};
			await wmsLocationApi.batchAdd(payload);

			state.isShowDialog = false;
			ElMessage.success('批量生成成功');
			emits('handleQuery');
		});
	};

	defineExpose({ openDialog });
</script>

<style lang="scss" scoped>
	// 巷道行布局：选择框 + 排号 + 删除按钮排一行，多行时紧凑堆叠
	.aisle-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin-bottom: 6px;

		.aisle-title {
			font-size: 13px;
			color: var(--el-text-color-secondary);
		}
	}

	.aisle-row {
		display: flex;
		align-items: flex-start;
		gap: 10px;
		margin-bottom: 4px;

		.aisle-item {
			flex: 1;
			margin-bottom: 8px;
		}

		// 排号只读展示：正常值 / 异常（未设排号）两种色
		.rowno-text {
			font-size: 13px;
			color: var(--el-color-primary);
			line-height: 32px;
		}

		.rowno-empty {
			font-size: 12px;
			color: var(--el-color-danger);
			line-height: 32px;
		}
	}
</style>
