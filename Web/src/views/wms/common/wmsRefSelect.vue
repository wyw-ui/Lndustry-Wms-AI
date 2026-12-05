<template>
	<el-select
		:model-value="modelValue"
		:multiple="multiple"
		:placeholder="placeholder"
		:clearable="clearable"
		:loading="loading"
		:disabled="disabled"
		:style="{ width }"
		filterable
		@update:model-value="onChange"
	>
		<el-option v-for="item in options" :key="item[valueField]" :label="item[labelField]" :value="item[valueField]" />
	</el-select>
</template>

<script lang="ts" setup name="wmsRefSelect">
	// ============================================================================
	// 引用选择器
	//
	// 为什么要有它：仓库/库区/库位/物料/往来单位/容器 这些「引用型字段」在 20 多个页面里
	// 反复出现，如果每个页面都自己写一遍「拉列表 + 渲染 option」，代码会非常啰嗦且样式不统一。
	// 这里统一收口：传入后端的 crudApi 对象即可，标签字段与取值字段可配置。
	//
	// 页面用法：
	//   <WmsRefSelect v-model="queryParams.warehouseId" :api="wmsWarehouseApi" label-field="name" placeholder="全部仓库" />
	//   多选（值为数组，如盘点单多选库位/物料规格）：
	//   <WmsRefSelect v-model="form.locationIds" multiple :api="wmsLocationApi" label-field="code" :params="{ warehouseId }" />
	// ============================================================================
	import { onMounted, ref, watch } from 'vue';

	const props = withDefaults(
		defineProps<{
			/** 后端接口对象（必须带 getList 方法） */
			api: any;
			/** 显示文本的字段名 */
			labelField?: string;
			/** 取值字段名 */
			valueField?: string;
			/** 占位提示 */
			placeholder?: string;
			/** 是否可清空 */
			clearable?: boolean;
			/** 是否禁用 */
			disabled?: boolean;
			/** 宽度（如 '100%'、'220px'） */
			width?: string;
			/** 附加查询条件（如按类型过滤往来单位） */
			params?: Record<string, any>;
			/** 是否多选（值为数组） */
			multiple?: boolean;
		}>(),
		{
			labelField: 'name',
			valueField: 'id',
			placeholder: '请选择',
			clearable: true,
			disabled: false,
			width: '100%',
			params: () => ({}),
			multiple: false,
		}
	);

	const emit = defineEmits(['update:modelValue', 'change']);

	// 多选时值为数组，单选为标量，统一按 any 建模由调用方保证类型
	const modelValue = defineModel<number | string | any[]>();

	const loading = ref(false);
	const options = ref<any[]>([]);

	// 拉取下拉数据，取数接口按优先级挑：
	//  1）带附加条件（级联过滤，如按仓库筛库区/巷道）且有 getPage → 走 getPage（支持 params 过滤，取前 999 条当全量用）；
	//  2）有 getList（全量，或像巷道那样包装过的「带参专用接口」）→ 走它，params 原样带给自定义实现；
	//  3）只有 getPage → 兜底走它
	// 注：createCrudApi 的 getList 后端无查询参数，带条件的过滤实际由 1)/3) 的 page 接口完成
	const fetchOptions = async () => {
		// 记下本次条件，响应回来后若条件已变（如又切换了仓库），丢弃这次过期结果
		const snapshot = JSON.stringify(props.params);
		loading.value = true;
		try {
			const hasParams = Object.keys(props.params).length > 0;
			const res =
				hasParams && (props.api as any).getPage
					? await (props.api as any).getPage({ ...props.params, page: 1, pageSize: 999 })
					: props.api.getList
					? await props.api.getList(props.params)
					: await (props.api as any).getPage({ ...props.params, page: 1, pageSize: 999 });
			if (JSON.stringify(props.params) !== snapshot) return;
			options.value = res.data?.result?.items ?? res.data?.result ?? [];
		} finally {
			if (JSON.stringify(props.params) === snapshot) loading.value = false;
		}
	};

	// 挂载时拉取一次列表（基础资料数据量小，无需分页）
	onMounted(fetchOptions);

	// 查询条件「值」变化时重拉（级联下拉：如「仓库变了，库区/巷道跟着变」）
	// 按 JSON 值而非对象引用比较：:params="{...}" 每次父组件渲染都是新对象，按引用会每敲一个字重拉一次
	watch(
		() => JSON.stringify(props.params),
		() => fetchOptions()
	);

	const onChange = (val: any) => {
		modelValue.value = val;
		emit('update:modelValue', val);
		// 把选中项整行一起抛给调用方：需要引用行的附加字段时（如容器弹窗回填库位编码）不必再查一次接口。
		// 清空时单选为 undefined、多选为 []，调用方可据此同步清理派生字段。
		const picked = Array.isArray(val)
			? options.value.filter((item) => val.includes(item[props.valueField]))
			: options.value.find((item) => item[props.valueField] === val);
		emit('change', picked);
	};
</script>
