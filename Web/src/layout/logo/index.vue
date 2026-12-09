<template>
	<div class="layout-logo-shell">
		<div class="layout-logo" v-if="setShowLogo" @click="onThemeConfigChange">
			<img :src="themeConfig.logoUrl" class="layout-logo-medium-img" v-if="showLogo" />
			<span>{{ themeConfig.globalTitle }}</span>
		</div>
		<div class="layout-logo-size" v-else @click="onThemeConfigChange">
			<img :src="themeConfig.logoUrl" class="layout-logo-size-img" />
		</div>
		<!-- AI Copilot 顶栏入口：图标取自 LOGO2.png 的绿色机器人 -->
		<button
			class="layout-ai-entry"
			type="button"
			title="打开 AI Copilot"
			aria-label="打开 AI Copilot"
			@click.stop="openAiCopilot"
		>
			<img :src="aiRobotUrl" alt="AI Copilot" />
		</button>
	</div>
</template>

<script setup lang="ts" name="layoutLogo">
import { computed } from 'vue';
import { storeToRefs } from 'pinia';
import { useThemeConfig } from '/@/stores/themeConfig';
import mittBus from '/@/utils/mitt';
import aiRobotUrl from '/@/assets/ai-robot-neon.svg';
// import logoMini from '/@/assets/logo-mini.svg';

// 定义变量内容
const storesThemeConfig = useThemeConfig();
const { themeConfig } = storeToRefs(storesThemeConfig);

// 设置 logo 的显示。classic 经典布局默认显示 logo
const setShowLogo = computed(() => {
	let { isCollapse, layout } = themeConfig.value;
	return !isCollapse || layout === 'classic' || document.body.clientWidth < 1000;
});
const showLogo = computed(() => {
	let { layout } = themeConfig.value;
	return layout !== 'columns';
});
// logo 点击实现菜单展开/收起
const onThemeConfigChange = () => {
	if (themeConfig.value.layout === 'transverse') return false;
	themeConfig.value.isCollapse = !themeConfig.value.isCollapse;
};
// 顶栏机器人入口打开 AI Copilot 弹窗（不再跳转到占满页面的路由页）
const openAiCopilot = () => {
	mittBus.emit('openAiCopilotDialog');
};
</script>

<style scoped lang="scss">
.layout-logo-shell {
	position: relative;
	height: 50px;
	display: flex;
	align-items: center;
}
.layout-logo {
	width: 300px;
	height: 50px;
	display: flex;
	align-items: center;
  margin-left: 15px;
	box-shadow: rgb(0 21 41 / 2%) 0px 1px 4px;
	color: var(--el-color-primary);
	font-size: 16px;
	cursor: pointer;
	animation: logoAnimation 0.3s ease-in-out;
	span {
		white-space: nowrap;
		display: inline-block;
		font-weight: 800;
		font-size: 18px;
	}
	&:hover {
		span {
			color: var(--color-primary-light-2);
		}
	}
	&-medium-img {
		width: 12%;
		margin-right: 5px;
		padding:3px;
	}
}
.layout-logo-size {
	width: 100%;
	height: 50px;
	display: flex;
	cursor: pointer;
	animation: logoAnimation 0.3s ease-in-out;
	&-img {
		width: 20px;
		margin: auto;
	}
	&:hover {
		img {
			animation: logoAnimation 0.3s ease-in-out;
		}
	}
}
.layout-ai-entry {
	position: absolute;
	right: 10px;
	top: 50%;
	transform: translateY(-50%);
	width: 28px;
	height: 28px;
	padding: 2px;
		border: 1px solid rgba(63, 224, 200, 0.35);
		border-radius: 50%;
		background: rgba(8, 22, 36, 0.35);
		box-shadow: 0 0 10px rgba(63, 224, 200, 0.22);
	cursor: pointer;
	transition: transform 0.18s ease, box-shadow 0.18s ease, background 0.18s ease;
	img {
		width: 100%;
		height: 100%;
		object-fit: contain;
	}
	&:hover {
		transform: translateY(-50%) translateY(-1px);
		background: rgba(63, 224, 200, 0.16);
		box-shadow: 0 0 16px rgba(63, 224, 200, 0.5);
	}
}
</style>
