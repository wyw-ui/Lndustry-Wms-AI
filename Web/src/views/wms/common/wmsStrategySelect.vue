<template>
	<el-select
		:model-value="modelValue"
		:loading="loading"
		:placeholder="placeholder"
		clearable
		filterable
		style="width: 100%"
		@update:model-value="onChange"
	>
		<el-option
			v-for="o in options"
			:key="o.strategyCode"
			:label="`${o.strategyName}（${o.allocationRule}）`"
			:value="o.strategyCode"
		/>
	</el-select>
</template>

<script lang="ts" setup name="wmsStrategySelect">
	// ============================================================================
	// 策略下拉（通用组件）：业务弹框里「切换策略」的入口，数据源为 wmsStrategyApi.options。
	// 口径：该仓库 + 该策略类型下「启用且未删除」的策略，后端按优先级升序返回。
	// 用法：
	//   <WmsStrategySelect v-model="strategyCode" :warehouse-id="row.warehouseId" :strategy-type="2" @change="reload" />
	//   清空（clearable）= 不指定编码，交给后端取该仓库优先级最高的策略。
	// 说明：只负责「选编码」，不负责拉推荐；选中后由父组件带着 encoding 重新调推荐接口。
	// ============================================================================
	import { ref, watch } from 'vue';
	import { wmsStrategyApi } from '/@/api/wms';

	const props = withDefaults(
		defineProps<{
			/** 选中的策略编码（v-model） */
			modelValue?: string;
			/** 仓库Id（策略按仓库隔离，必传） */
			warehouseId?: number;
			/** 策略类型：1出库 2入库 */
			strategyType?: number;
			placeholder?: string;
		}>(),
		// 默认入库策略（上架弹框用）；出库弹框显式传 1
		{ modelValue: '', warehouseId: 0, strategyType: 2, placeholder: '默认策略（优先级最高）' }
	);

	const emit = defineEmits<{
		(e: 'update:modelValue', v: string): void;
		(e: 'change', v: string): void;
	}>();

	const options = ref<any[]>([]);
	const loading = ref(false);

	// 仓库/类型变化才重新拉选项（弹框打开时仓库才确定，所以不能只在 onMounted 拉）
	const load = async () => {
		if (!props.warehouseId) {
			options.value = [];
			return;
		}
		loading.value = true;
		try {
			const res = await wmsStrategyApi.options(props.warehouseId, props.strategyType);
			options.value = res.data?.result ?? [];
		} finally {
			loading.value = false;
		}
	};

	watch(() => [props.warehouseId, props.strategyType], load, { immediate: true });

	const onChange = (v: string) => {
		emit('update:modelValue', v ?? '');
		emit('change', v ?? '');
	};
</script>
