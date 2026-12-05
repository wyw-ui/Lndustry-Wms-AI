<template>
	<el-select
		:model-value="modelValueStr"
		:placeholder="placeholder"
		:clearable="clearable"
		:disabled="disabled"
		:loading="loading"
		:style="{ width }"
		filterable
		remote
		:remote-method="search"
		:reserve-keyword="false"
		@update:model-value="onChange"
	>
		<!-- value 统一用字符串：雪花 Id 在 number/string 混用时 el-select 会匹配失败而显示 id -->
		<el-option v-for="u in options" :key="String(u.id)" :label="u.displayName" :value="String(u.id)" />
	</el-select>
</template>

<script lang="ts" setup name="wmsUserSelect">
// ============================================================================
// WMS 通用人员下拉
//
// 用途：仓库负责人、出入库经办人、质检员、盘点人……所有「从系统用户表选人」的场景统一复用，
//       业务页面不要各自调 SysUserApi 分页，也不要各写一份用户下拉。
// 数据源：/api/wmsUserSelect/list（登录可读、脱敏、远程搜索、已选项可回显）。
//
// 用法（三个 v-model 相互独立，按需取用）：
//   <WmsUserSelect
//     v-model="form.contactUserId"       用户 Id：保存关联 + 编辑回显
//     v-model:name="form.contactName"    选中后自动回填真实姓名
//     v-model:phone="form.contactPhone"  选中后自动回填手机号
//   />
// 只存 Id 时后两个可省略；还要别的字段（如账号）就监听 @change 拿整行。
// 清空下拉时会同步清空已绑定的姓名/电话，避免残留旧值。
//
// 【回显显示用户名而非 Id 的关键】
// ① el-select 只根据 modelValue 在 options 里找匹配项来显示 label；找不到就直接显示 Id。
// ② 选中项对象统一缓存到 selected，并用 options 计算属性把它并回列表——无论远程搜索怎么换结果，
//    当前已选项始终在 options 中，编辑回显时不会出现「只显示 Id」。
// ③ 显示匹配值统一字符串（modelValueStr + option value），避免雪花 Id 的 number/string 类型不一致。
// ============================================================================
import { computed, onMounted, ref, watch } from 'vue';
import { wmsUserSelectApi } from '/@/api/wms';

withDefaults(
	defineProps<{
		placeholder?: string;
		clearable?: boolean;
		disabled?: boolean;
		width?: string;
	}>(),
	{ placeholder: '选择用户', clearable: true, disabled: false, width: '100%' }
);

const emit = defineEmits(['change']);

/** 选中的系统用户 Id */
const userId = defineModel<number | string | null>();
/** 选中后回填的姓名 / 电话；调用方没传对应 v-model 时不做回填 */
const nameValue = defineModel<string>('name');
const phoneValue = defineModel<string>('phone');

const loading = ref(false);
/** 远程搜索 / 默认候选列表 */
const users = ref<any[]>([]);
/** 当前已选用户完整对象：远程搜索换结果、编辑回显时都要保证选中项能显示名字 */
const selected = ref<any>(null);

/** 显示/匹配的 value 统一成字符串，规避雪花 Id 的 number/string 混用 */
const modelValueStr = computed(() =>
	userId.value === null || userId.value === undefined || userId.value === '' ? userId.value : String(userId.value)
);

/** 下拉最终选项 = 候选列表 + 当前选中项（按字符串 Id 去重），确保回显的用户永远有对应 label */
const options = computed(() => {
	const list = [...users.value];
	if (selected.value && !list.some((u) => String(u.id) === String(selected.value.id))) list.unshift(selected.value);
	return list;
});

/**
 * 拉取候选。
 * keyword 为空 → 启用用户默认列表；ids 不为空 → 精确取回已选项（含已停用用户）用于历史回显。
 * ids 模式只「合并」不覆盖默认列表，保证回显之后下拉里仍能看到其他用户。
 * 不再手动把 selected 拼进 users——交给 options 计算属性统一处理，避免并发请求互相覆盖选中项。
 */
const fetchUsers = async (keyword = '', ids?: string) => {
	loading.value = true;
	try {
		const res = await wmsUserSelectApi.list(keyword, ids);
		const incoming: any[] = res.data?.result ?? [];
		if (ids) {
			users.value = [...incoming, ...users.value.filter((u) => !incoming.some((i) => String(i.id) === String(u.id)))];
			// 补回的正是当前选中项时，同步刷新 selected 快照，保证显示的是最新姓名
			if (userId.value != null && userId.value !== '') {
				const hit = incoming.find((u) => String(u.id) === String(userId.value));
				if (hit) selected.value = hit;
			}
			return;
		}
		users.value = incoming;
	} finally {
		loading.value = false;
	}
};

/** el-select 远程搜索 */
const search = (keyword: string) => fetchUsers(keyword);

/**
 * 选中变化：回填姓名/电话并把整行抛给调用方。
 * 对外 emit 保持后端原始 Id 类型（picked.id），不强制 String，兼容以 number 存 Id 的调用方。
 */
const onChange = (val: number | string | null) => {
	const picked = options.value.find((u) => String(u.id) === String(val)) ?? null;
	userId.value = picked ? picked.id : val;
	selected.value = picked;
	if (nameValue.value !== undefined) nameValue.value = picked?.realName ?? '';
	if (phoneValue.value !== undefined) phoneValue.value = picked?.phone ?? '';
	emit('change', picked);
};

/**
 * 外部写入 modelValue（新增默认值 / 编辑回显）时，确保选中用户对象已加载：
 * 命中现有候选直接用，否则按 Id 精确补回；清空时同步清掉快照。
 * 只维护用于显示的 selected，不覆盖姓名/电话（避免冲掉调用方带入的快照或手工输入）。
 */
const ensureSelected = async (id: number | string | null | undefined) => {
	if (id === null || id === undefined || id === '') {
		selected.value = null;
		return;
	}
	if (selected.value && String(selected.value.id) === String(id)) return;
	const hit = users.value.find((u) => String(u.id) === String(id));
	if (hit) {
		selected.value = hit;
		return;
	}
	await fetchUsers('', String(id));
};

onMounted(() => fetchUsers());

// immediate：组件挂载即按当前值补回，覆盖「弹窗常驻、打开时才有值」的场景
watch(() => userId.value, (id) => ensureSelected(id), { immediate: true });
</script>
