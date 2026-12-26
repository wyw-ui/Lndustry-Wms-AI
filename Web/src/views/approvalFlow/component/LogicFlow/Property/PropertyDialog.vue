<template>
	<div class="property-dialog">
		<PropertyCommon :nodeData="nodeData" @setProperties="setProperties"></PropertyCommon>
	</div>
</template>

<script setup>
import { reactive, ref } from 'vue';

import PropertyCommon from '/@/views/approvalFlow/component/LogicFlow/Property/PropertyCommon.vue';

var _props = defineProps({
	lf: Object,
	nodeData: Object,
});
const _emit = defineEmits(['setPropertiesFinish']);

const _ruleFormRef = ref();

const _state = reactive({});

const setProperties = () => {};
</script>

<style lang="scss" scoped>
.property-dialog {
	padding-left: 20px;
	padding-right: 20px;
}
</style>
