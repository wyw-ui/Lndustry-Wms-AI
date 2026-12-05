<template>
	<div class="wms-zone-multi-picker">
		<!-- 触发按钮：显示已选数量，点击弹出多选框 -->
		<el-button @click="openDialog" :disabled="disabled" style="width: 100%">
			<ele-Select /> &nbsp;已选 {{ modelValue.length }} 个库区
		</el-button>

		<!-- 库区多选弹框（append-to-body：策略编辑本身是弹窗，嵌套弹窗要挂到 body 上才能正常遮罩） -->
		<el-dialog v-model="visible" :title="`选择库区${warehouseId ? '' : '（未选仓库：全部仓库）'}`" width="620px" append-to-body :close-on-click-modal="false">
			<!-- 关键字过滤（前端本地过滤，列表按仓库拉取后数据量小） -->
			<el-input v-model="keyword" placeholder="库区编码/名称" clearable style="margin-bottom: 8px" />
			<el-table
				ref="tableRef"
				:data="filteredRows"
				v-loading="loading"
				height="360"
				row-key="id"
				border
				@selection-change="onSelectionChange"
			>
				<el-table-column type="selection" width="45" reserve-selection />
				<el-table-column prop="code" label="库区编码" width="140" show-overflow-tooltip />
				<el-table-column prop="name" label="库区名称" min-width="140" show-overflow-tooltip />
				<el-table-column label="类型" width="100" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.type" code="WmsZoneTypeEnum" /></template>
				</el-table-column>
				<el-table-column label="状态" width="90" align="center">
					<template #default="scope"><g-sys-dict v-model="scope.row.status" code="WmsZoneStatusEnum" /></template>
				</el-table-column>
			</el-table>
			<template #footer>
				<span class="dialog-footer">
					<el-button @click="clearAll">清空已选</el-button>
					<el-button @click="visible = false">取 消</el-button>
					<el-button type="primary" @click="confirm">确 定（{{ picked.length }}）</el-button>
				</span>
			</template>
		</el-dialog>
	</div>
</template>

<script lang="ts" setup name="wmsZoneMultiPicker">
	// ============================================================================
	// 库区多选（弹框 + 表格勾选）
	//
	// 【为什么单独抽组件】策略编辑的「禁止库区」需要弹框多选库区并按仓库联动过滤；
	//   抽成公共组件后调用处一行标签，后续其他页面要多选库区直接复用。
	//   （「允许库区 allowZoneIds」2026-10 已下线删除，本组件当前仅禁止库区一处在用）
	//
	// 【按仓库过滤的取数方式】走 wmsZoneApi.getPage({ warehouseId })（后端 ApplyFilter 支持仓库过滤），
	//   pageSize 取 999 当全量用——库区是基础资料，单仓库下远达不到这个量级。
	//   不用 getList：它不支持按仓库过滤（后端基类签名无参数），会把所有仓库的库区都列出来。
	//
	// 【与表单的绑定】modelValue 是「zone id 字符串数组」，提交时由调用方 JSON.stringify 成
	//   后端需要的 json 字符串列（allowZoneIds/forbidZoneIds）。
	// ============================================================================
	import { computed, nextTick, ref, watch } from 'vue';
	import { wmsZoneApi } from '/@/api/wms';

	const props = defineProps<{
		/** 已选库区 id 数组（v-model 双向绑定，元素为字符串 id） */
		modelValue: string[];
		/** 所属仓库：>0 只列该仓库的库区；0/空 表示不限仓库 */
		warehouseId?: number;
		/** 禁用（如未选仓库时可放开，组件内部不做限制，由调用方决定） */
		disabled?: boolean;
	}>();
	const emit = defineEmits(['update:modelValue']);

	const visible = ref(false);
	const loading = ref(false);
	const keyword = ref('');
	const tableRef = ref();
	/** 本仓库下的库区候选（每次打开弹框按当前仓库重拉，切换仓库后不会串数据） */
	const rows = ref<any[]>([]);
	/** 表格勾选的临时集合（点确定才回写 v-model，取消不丢原选择） */
	const picked = ref<string[]>([]);

	// 本地关键字过滤：编码或名称包含即保留
	const filteredRows = computed(() => {
		const kw = keyword.value.trim().toLowerCase();
		if (!kw) return rows.value;
		return rows.value.filter((r) => (r.code ?? '').toLowerCase().includes(kw) || (r.name ?? '').toLowerCase().includes(kw));
	});

	// 打开弹框：按当前仓库拉库区 → 回填已选项到表格勾选
	const openDialog = async () => {
		visible.value = true;
		keyword.value = '';
		picked.value = [...props.modelValue];
		await loadZones();
	};

	// 取数：?warehouseId= 过滤（不传=全部），返回结构与 useWmsTable 一致（data.result.items）
	const loadZones = async () => {
		loading.value = true;
		try {
			const res: any = await wmsZoneApi.getPage({ warehouseId: props.warehouseId, page: 1, pageSize: 999 });
			rows.value = res.data?.result?.items ?? [];
		} finally {
			loading.value = false;
		}
		// 等表格渲染完再回填勾选（reserve-selection 保留跨页已勾，row-key=id）
		await nextTick();
		rows.value.forEach((r) => {
			if (picked.value.includes(String(r.id))) tableRef.value?.toggleRowSelection(r, true);
		});
	};

	// 表格勾选变化 → 更新临时集合
	const onSelectionChange = (selection: any[]) => {
		picked.value = selection.map((r) => String(r.id));
	};

	// 清空：同时清掉表格勾选（reserve-selection 下必须逐行取消）
	const clearAll = () => {
		picked.value = [];
		tableRef.value?.clearSelection();
	};

	// 确定：回写 v-model 并关闭
	const confirm = () => {
		emit('update:modelValue', [...picked.value]);
		visible.value = false;
	};

	// 仓库切换后重新拉库区（已选里不属于新仓库的 id 由调用方决定是否清空，这里只保证列表正确）
	watch(
		() => props.warehouseId,
		() => {
			if (visible.value) loadZones();
		}
	);
</script>
