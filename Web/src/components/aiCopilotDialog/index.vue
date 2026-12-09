<template>
	<el-dialog
		v-model="visible"
		:show-close="false"
		:close-on-click-modal="false"
		width="min(1280px, 92vw)"
		top="0"
		class="ai-copilot-dialog"
		append-to-body
		destroy-on-close
		@opened="onOpened"
		@closed="onClosed"
	>
		<template #header>
			<div class="ai-dialog-header">
				<div class="ai-dialog-brand">
					<div class="ai-dialog-logo-wrap">
						<img class="ai-dialog-logo" :src="aiRobotUrl" alt="AI Copilot" />
					</div>
					<div class="ai-dialog-brand-text">
						<div class="ai-dialog-title-row">
							<strong>AI Copilot</strong>
							<span class="ai-dialog-badge">WMS 智能中枢</span>
							<span class="ai-dialog-secure">本地安全</span>
						</div>
					</div>
				</div>
				<div class="ai-dialog-actions">
					<button class="ai-dialog-clear" type="button" @click="clearConversation">清空对话</button>
					<span class="ai-dialog-live"><i></i>本地模型运行中</span>
					<button class="ai-dialog-close" type="button" aria-label="关闭" @click="visible = false">×</button>
				</div>
			</div>
		</template>
		<div class="ai-dialog-body">
			<component :is="CopilotPanel" v-if="mounted" dialog-mode />
		</div>
	</el-dialog>
</template>

<script setup lang="ts" name="aiCopilotDialog">
import { defineAsyncComponent, onBeforeUnmount, onMounted, ref } from 'vue';
import mittBus from '/@/utils/mitt';
import aiRobotUrl from '/@/assets/ai-robot-neon.svg';

/** 懒加载 Copilot 面板，弹窗打开时才加载 */
const CopilotPanel = defineAsyncComponent(() => import('/@/views/wms/aiCopilot/index.vue'));

const visible = ref(false);
const mounted = ref(false);

const open = () => {
	mounted.value = true;
	visible.value = true;
};

/** 顶栏统一收口“清空对话”，内层面板通过 mitt 事件响应 */
const clearConversation = () => {
	mittBus.emit('clearWmsAiConversation');
};

const onOpened = () => { /* 面板在数据加载中有自己的骨架，无需额外处理 */ };
const onClosed = () => { mounted.value = false; };

onMounted(() => {
	mittBus.on('openAiCopilotDialog', open);
});
onBeforeUnmount(() => {
	mittBus.off('openAiCopilotDialog', open);
});
</script>

<style scoped>
.ai-dialog-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 18px;
	width: 100%;
	min-height: 30px;
}
.ai-dialog-brand {
	display: flex;
	align-items: center;
	gap: 10px;
	min-width: 0;
}
.ai-dialog-logo-wrap {
	position: relative;
	width: 27px;
	height: 27px;
	flex: 0 0 27px;
	display: grid;
	place-items: center;
	border-radius: 9px;
	background: radial-gradient(circle at 50% 45%, rgba(63, 224, 200, 0.22), rgba(8, 22, 36, 0.7) 72%);
	border: 1px solid rgba(63, 224, 200, 0.28);
	box-shadow: 0 0 18px rgba(63, 224, 200, 0.2), inset 0 1px 0 rgba(255, 255, 255, 0.06);
}
.ai-dialog-logo-wrap::after {
	content: '';
	position: absolute;
	inset: -2px;
	border-radius: 11px;
	border: 1px solid rgba(97, 215, 255, 0.12);
	pointer-events: none;
}
.ai-dialog-logo {
	width: 22px;
	height: 22px;
	object-fit: contain;
	filter: drop-shadow(0 0 8px rgba(63, 224, 200, 0.45));
}
.ai-dialog-brand-text { min-width: 0; }
.ai-dialog-title-row {
	display: flex;
	align-items: center;
	gap: 9px;
}
.ai-dialog-brand strong {
	font-size: 17px;
	font-weight: 700;
	letter-spacing: 0.8px;
	color: #eaf6ff;
	text-shadow: 0 0 18px rgba(97, 215, 255, 0.2);
}
.ai-dialog-badge {
	padding: 2px 9px;
	border-radius: 999px;
	font-size: 10px;
	letter-spacing: 0.6px;
	color: #7ff0d7;
	background: rgba(63, 224, 200, 0.1);
	border: 1px solid rgba(63, 224, 200, 0.24);
	white-space: nowrap;
}
.ai-dialog-secure {
	padding: 2px 9px;
	border-radius: 999px;
	font-size: 10px;
	letter-spacing: 0.5px;
	color: #8fe9ff;
	background: rgba(97, 215, 255, 0.08);
	border: 1px solid rgba(97, 215, 255, 0.22);
	white-space: nowrap;
}
.ai-dialog-actions {
	display: flex;
	align-items: center;
	gap: 12px;
	flex: 0 0 auto;
}
.ai-dialog-clear {
	height: 24px;
	padding: 0 10px;
	border-radius: 8px;
	background: rgba(97, 215, 255, 0.06);
	border: 1px solid rgba(122, 182, 232, 0.22);
	color: #9fc4e4;
	font-size: 11px;
	letter-spacing: 0.4px;
	cursor: pointer;
	transition: all 0.18s ease;
}
.ai-dialog-clear:hover {
	color: #dff3ff;
	border-color: rgba(97, 215, 255, 0.5);
	background: rgba(97, 215, 255, 0.12);
}
.ai-dialog-live {
	display: flex;
	align-items: center;
	gap: 7px;
	font-size: 10.5px;
	letter-spacing: 0.4px;
	color: #86d9c8;
	white-space: nowrap;
}
.ai-dialog-live i {
	width: 7px;
	height: 7px;
	border-radius: 50%;
	background: #3fe0c8;
	box-shadow: 0 0 10px #3fe0c8;
	animation: ai-dialog-pulse 1.8s ease-in-out infinite;
}
@keyframes ai-dialog-pulse {
	0%, 100% { opacity: 0.55; transform: scale(0.9); }
	50% { opacity: 1; transform: scale(1.2); }
}
.ai-dialog-close {
	width: 28px;
	height: 28px;
	border: 1px solid rgba(122, 182, 232, 0.24);
	border-radius: 8px;
	background: rgba(97, 215, 255, 0.07);
	color: #a9c6de;
	font-size: 18px;
	line-height: 1;
	cursor: pointer;
	transition: all 0.18s ease;
}
.ai-dialog-close:hover {
	color: #fff;
	background: rgba(255, 107, 125, 0.18);
	border-color: rgba(255, 107, 125, 0.4);
	transform: rotate(90deg);
}
.ai-dialog-body {
	height: min(92vh, 900px);
	min-height: 560px;
}
</style>

<style>
/* teleport 到 body，需全局样式命中弹窗外壳 */
.ai-copilot-dialog.el-dialog {
	background: linear-gradient(180deg, rgba(9, 18, 31, 0.98), rgba(5, 11, 20, 0.98));
	border: 1px solid rgba(97, 215, 255, 0.28);
	border-radius: 14px;
	box-shadow: 0 0 0 1px rgba(97, 215, 255, 0.06), 0 24px 80px rgba(0, 0, 0, 0.7), 0 0 60px rgba(77, 141, 255, 0.12);
	overflow: hidden;
}
/* 贴顶：消除 Element 弹窗默认 15vh 顶部偏移与外边距 */
.ai-copilot-dialog.el-dialog {
	margin-top: 0 !important;
}
.ai-copilot-dialog .el-dialog__header {
	position: relative;
	margin: 0;
	padding: 2px 16px;
	border-bottom: 1px solid rgba(97, 215, 255, 0.16);
	background:
		radial-gradient(circle at 8% 50%, rgba(63, 224, 200, 0.12), transparent 34%),
		linear-gradient(90deg, rgba(97, 215, 255, 0.1), rgba(77, 141, 255, 0.04) 46%, transparent);
}
.ai-copilot-dialog .el-dialog__header::after {
	content: '';
	position: absolute;
	left: 18px;
	right: 18px;
	bottom: -1px;
	height: 1px;
	background: linear-gradient(90deg, transparent, rgba(63, 224, 200, 0.55), rgba(97, 215, 255, 0.28), transparent);
	pointer-events: none;
}
.ai-copilot-dialog .el-dialog__body {
	padding: 0;
}
.ai-copilot-dialog .el-overlay-message-box,
.ai-copilot-dialog .el-dialog__wrapper {
	backdrop-filter: blur(4px);
}
</style>
