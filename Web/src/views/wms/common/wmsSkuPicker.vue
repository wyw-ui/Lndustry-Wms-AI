<template>
	<div class="wms-sku-picker" :style="{ width: props.width }">
		<!-- 触发器：只读输入框，点击弹出物料选择弹窗；显示已选物料名称 -->
		<el-input
			:model-value="displayText"
			:placeholder="props.placeholder"
			:disabled="props.disabled"
			readonly
			clearable
			@click="openPicker"
			@clear="onClear"
		>
			<template #suffix>
				<el-icon class="picker-icon" @click.stop="openPicker"><ele-Search /></el-icon>
			</template>
		</el-input>

		<!-- 物料选择弹窗（单选） -->
		<WmsSkuDialog ref="dialogRef" :multiple="false" @confirm="onConfirm" />
	</div>
</template>

<script lang="ts" setup name="wmsSkuPicker">
	// ============================================================================
	// 物料选择器（单选版）
	// 用「点击弹窗选择」替代原来的下拉全量列表：物料多了以后下拉既卡又难找，
	// 弹窗里有分类树 + 分页 + 关键字搜索，和「物料分类」页的挑选体验一致。
	//
	// 页面用法（与 WmsRefSelect 一致，只绑 skuId）：
	//   <WmsSkuPicker v-model="scope.row.skuId" placeholder="点击选择物料" />
	// 需要一次选多个物料（批量加明细）时，直接用 WmsSkuDialog 的 multiple 模式。
	// ============================================================================
	import { computed, ref, watch } from 'vue';
	import { ElMessage } from 'element-plus';
	import WmsSkuDialog from './wmsSkuDialog.vue';
	import { loadSku, putSkus, skuText } from './skuCache';

	const props = withDefaults(
		defineProps<{
			/** 占位提示 */
			placeholder?: string;
			/** 宽度（如 '100%'、'220px'） */
			width?: string;
			/** 是否禁用 */
			disabled?: boolean;
			/** 禁止选择的物料 id 列表（明细表防重复添加：传入其他行已选的 skuId，选中时提示并拒绝） */
			excludeIds?: number[];
		}>(),
		{ placeholder: '点击选择物料', width: '100%', disabled: false, excludeIds: () => [] }
	);

	const emit = defineEmits(['update:modelValue']);

	/** 绑定值就是物料 id（skuId），与原来 WmsRefSelect 的用法保持一致 */
	const modelValue = defineModel<number | undefined>();

	const dialogRef = ref();
	/** 已选物料对象（用于回显名称），未命中缓存时按 id 回查详情 */
	const sku = ref<any>(undefined);

	const displayText = computed(() => skuText(sku.value));

	watch(
		modelValue,
		async (val) => {
			sku.value = await loadSku(val);
		},
		{ immediate: true }
	);

	const openPicker = () => {
		if (props.disabled) return;
		dialogRef.value?.open();
	};

	// 弹窗确定：单选只有一行，写回 skuId 并缓存物料（下次回显直接命中）
	const onConfirm = (list: any[]) => {
		const row = list?.[0];
		if (!row) return;
		// 防重复：该物料已在明细其他行中选过 → 提示并拒绝（本行自身回选不算重复，由父级传入时排除）
		if (props.excludeIds.includes(row.id)) {
			ElMessage.warning('该物料已在其他明细行中，请勿重复添加');
			return;
		}
		putSkus(list);
		sku.value = row;
		modelValue.value = row.id;
		emit('update:modelValue', row.id);
	};

	// 清空选择
	const onClear = () => {
		sku.value = undefined;
		modelValue.value = undefined;
		emit('update:modelValue', undefined);
	};
</script>

<style lang="scss" scoped>
	.wms-sku-picker {
		.picker-icon {
			cursor: pointer;
			color: var(--el-text-color-secondary);

			&:hover {
				color: var(--el-color-primary);
			}
		}
	}
</style>
