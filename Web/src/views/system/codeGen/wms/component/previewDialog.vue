<template>
	<el-dialog
		v-model="state.isShowDialog"
		draggable
		:close-on-click-modal="false"
		width="90%"
		top="3vh"
		class="code-preview-dialog"
	>
		<template #header>
			<div class="preview-header">
				<div class="preview-heading">
					<div class="preview-icon">
						<el-icon><ele-View /></el-icon>
					</div>
					<div>
						<div class="preview-title">代码预览</div>
						<div v-if="hasTable" class="preview-subtitle">{{ tableTitle }}</div>
					</div>
				</div>
				<div v-if="hasTable" class="preview-meta">
					<el-tag size="small" effect="plain" type="info">{{ state.files.length }} 个文件</el-tag>
					<el-tag size="small" effect="plain">{{ tableBaseClass }}</el-tag>
					<el-tag size="small" effect="plain" type="success">{{ tableModuleName }}</el-tag>
				</div>
			</div>
		</template>

		<div class="preview-layout" v-loading="state.loading" element-loading-text="正在生成代码...">
			<aside class="file-panel">
				<div class="file-panel-head">
					<span>生成文件</span>
					<span class="file-count">{{ state.files.length }}</span>
				</div>
				<div v-if="state.files.length" class="file-list">
					<template v-for="group in fileGroups">
						<div :key="`${group.label}:title`" class="file-group-title">{{ group.label }}</div>
						<button
							v-for="file in group.files"
							:key="`${group.label}:${file.path}`"
							class="file-item"
							:class="{ active: file.path === currentPath }"
							@click="selectFile(file)"
						>
							<span class="file-icon" :style="{ color: colorOf(file) }">
								<SvgIcon :name="iconOf(file)" />
							</span>
							<span class="file-info">
								<span class="file-name">{{ fileName(file.path) }}</span>
								<span class="file-dir">{{ fileDir(file.path) }}</span>
							</span>
							<el-icon v-if="file.path === currentPath" class="file-check"><ele-Select /></el-icon>
						</button>
					</template>
				</div>
				<el-empty v-else description="暂无生成文件" :image-size="72" />
			</aside>

			<section class="editor-panel">
				<div class="editor-toolbar">
					<div v-if="hasCurrent" class="current-file" :title="currentPath">
						<SvgIcon :name="currentIcon" :style="{ color: currentColor }" />
						<span>{{ currentPath }}</span>
					</div>
					<div v-else class="current-file muted">请选择左侧文件</div>
					<div class="editor-actions">
						<span v-if="hasCurrent" class="lang-badge">{{ currentLang }}</span>
						<el-button text icon="ele-CopyDocument" :disabled="!hasCurrent" @click="copy">复制</el-button>
					</div>
				</div>
				<div ref="editorRef" class="code-editor"></div>
			</section>
		</div>

		<template #footer>
			<div class="preview-footer">
				<span class="footer-tip">下载 ZIP 后，按 README 中的目录复制到项目即可。</span>
				<div>
					<el-button icon="ele-Close" @click="state.isShowDialog = false">关 闭</el-button>
					<el-button icon="ele-Download" type="primary" :loading="state.downloading" :disabled="!hasTable" @click="download">下载 ZIP</el-button>
				</div>
			</div>
		</template>
	</el-dialog>
</template>

<script lang="ts" setup name="wmsCodeGenPreview">
	import { computed, nextTick, reactive, ref } from 'vue';
	import { ElMessage } from 'element-plus';
	import * as monaco from 'monaco-editor';
	import EditorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker';
	import { wmsCodeGenApi, type WmsCodeGenFile, type WmsCodeGenTable } from '/@/api/system/wmsCodeGen';
	import { downloadByData } from '/@/utils/download';

	// 防止 monaco 报黄（与系统代码生成预览保持一致）
	// 用 as any 挂载，避免 IDE 提示 Unresolved variable MonacoEnvironment（monaco 只声明了全局变量，未声明在 Window 上）
	(self as any).MonacoEnvironment = {
		getWorker: (_: string, _label: string) => new EditorWorker(),
	};

	const editorRef = ref();
	const state = reactive({
		isShowDialog: false,
		loading: false,
		downloading: false,
		table: null as WmsCodeGenTable | null,
		files: [] as WmsCodeGenFile[],
		current: null as WmsCodeGenFile | null,
	});

	let editor: monaco.editor.IStandaloneCodeEditor | null = null;

	interface FileGroup {
		label: string;
		files: WmsCodeGenFile[];
	}

	const fileGroups = computed<FileGroup[]>(() =>
		[
			{ label: '后端 C#', files: state.files.filter((u) => u.path.endsWith('.cs')) },
			{ label: '前端', files: state.files.filter((u) => u.path.endsWith('.ts') || u.path.endsWith('.vue')) },
			{ label: 'SQL / 文档', files: state.files.filter((u) => u.path.endsWith('.sql') || u.path.endsWith('.md')) },
			{ label: '其他', files: state.files.filter((u) => !/\.(cs|ts|vue|sql|md)$/.test(u.path)) },
		].filter((u) => u.files.length > 0)
	);

	// 模板里统一使用非空的 computed 值，避免 IDE 对 state.table / state.current 判空后的属性访问报 Unresolved variable
	const hasTable = computed(() => state.table !== null);
	const tableTitle = computed(() => (state.table ? `${state.table.businessName} · ${state.table.tableName}` : ''));
	const tableBaseClass = computed(() => state.table?.baseClass ?? '');
	const tableModuleName = computed(() => state.table?.moduleName ?? '');

	const hasCurrent = computed(() => state.current !== null);
	const currentPath = computed(() => state.current?.path ?? '');
	const currentIcon = computed(() => iconOf(state.current));
	const currentColor = computed(() => colorOf(state.current));
	const currentLang = computed(() => (state.current ? languageLabel(state.current) : ''));

	const initEditor = () => {
		if (editor || !editorRef.value) return;
		editor = monaco.editor.create(editorRef.value, {
			theme: 'vs-dark',
			value: '',
			language: 'csharp',
			readOnly: true,
			automaticLayout: true,
			wordWrap: 'on',
			scrollBeyondLastLine: false,
			fontSize: 13,
			lineHeight: 21,
			lineNumbersMinChars: 4,
			folding: true,
			renderWhitespace: 'selection',
			scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10 },
		});
	};

	const setCurrent = (file: WmsCodeGenFile) => {
		state.current = file;
		if (!editor) return;
		const model = editor.getModel();
		if (model) monaco.editor.setModelLanguage(model, file.language || 'plaintext');
		editor.setValue(file.content ?? '');
		editor.setScrollPosition({ scrollTop: 0 });
	};

	const openDialog = async (table: WmsCodeGenTable) => {
		state.table = table;
		state.isShowDialog = true;
		state.loading = true;
		state.files = [];
		state.current = null;
		try {
			const res = await wmsCodeGenApi.preview(table);
			state.files = (res?.data?.result ?? []) as WmsCodeGenFile[];
			await nextTick();
			initEditor();
			if (state.files.length > 0) setCurrent(state.files[0]);
			editor?.layout();
		} finally {
			state.loading = false;
		}
	};

	const selectFile = (file: WmsCodeGenFile) => setCurrent(file);

	const fileName = (path: string) => path.split('/').pop() ?? path;
	const fileDir = (path: string) => {
		const index = path.lastIndexOf('/');
		return index < 0 ? 'ZIP 根目录' : path.slice(0, index);
	};

	const iconOf = (file?: WmsCodeGenFile | null) => {
		if (!file) return 'fa fa-file-code-o';
		if (file.path.endsWith('.cs')) return 'fa fa-hashtag';
		if (file.path.endsWith('.vue')) return 'fa fa-vimeo';
		if (file.path.endsWith('.ts')) return 'fa fa-code';
		if (file.path.endsWith('.sql')) return 'fa fa-database';
		if (file.path.endsWith('.md')) return 'fa fa-file-text-o';
		return 'fa fa-file-code-o';
	};

	const colorOf = (file?: WmsCodeGenFile | null) => {
		if (!file) return '#94a3b8';
		if (file.path.endsWith('.cs')) return '#8b5cf6';
		if (file.path.endsWith('.vue')) return '#10b981';
		if (file.path.endsWith('.ts')) return '#3b82f6';
		if (file.path.endsWith('.sql')) return '#f59e0b';
		if (file.path.endsWith('.md')) return '#64748b';
		return '#94a3b8';
	};

	const languageLabel = (file: WmsCodeGenFile) => {
		if (file.path.endsWith('.cs')) return 'C#';
		if (file.path.endsWith('.vue')) return 'Vue';
		if (file.path.endsWith('.ts')) return 'TypeScript';
		if (file.path.endsWith('.sql')) return 'SQL';
		if (file.path.endsWith('.md')) return 'Markdown';
		return file.language || 'Text';
	};

	const copy = async () => {
		const file = state.current;
		if (!file) return;
		await navigator.clipboard.writeText(file.content ?? '');
		ElMessage.success('已复制到剪贴板');
	};

	const download = async () => {
		const table = state.table;
		if (!table) return;
		state.downloading = true;
		try {
			const res = await wmsCodeGenApi.download([table]);
			downloadByData(res?.data, `wms-codegen-${table.className}.zip`, 'application/zip');
			ElMessage.success('下载成功');
		} finally {
			state.downloading = false;
		}
	};

	defineExpose({ openDialog });
</script>

<style scoped>
.preview-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
}

.preview-heading {
	display: flex;
	align-items: center;
	gap: 10px;
}

.preview-icon {
	display: flex;
	align-items: center;
	justify-content: center;
	width: 34px;
	height: 34px;
	border-radius: 8px;
	color: #fff;
	background: linear-gradient(135deg, #6366f1, #8b5cf6);
}

.preview-title {
	font-size: 16px;
	font-weight: 600;
	line-height: 22px;
}

.preview-subtitle {
	margin-top: 2px;
	font-size: 12px;
	color: var(--el-text-color-secondary);
}

.preview-meta {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	justify-content: flex-end;
}

.preview-layout {
	display: flex;
	height: 72vh;
	min-height: 420px;
	border: 1px solid var(--el-border-color);
	border-radius: 8px;
	overflow: hidden;
}

.file-panel {
	display: flex;
	flex-direction: column;
	width: 330px;
	flex-shrink: 0;
	background: var(--el-fill-color-lighter);
	border-right: 1px solid var(--el-border-color);
}

.file-panel-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding: 12px 14px;
	font-size: 13px;
	font-weight: 600;
	border-bottom: 1px solid var(--el-border-color);
}

.file-count {
	min-width: 20px;
	padding: 0 7px;
	border-radius: 10px;
	font-size: 11px;
	font-weight: 500;
	line-height: 20px;
	text-align: center;
	color: var(--el-text-color-secondary);
	background: var(--el-fill-color);
}

.file-list {
	flex: 1;
	overflow: auto;
	padding: 6px;
}

.file-group-title {
	padding: 10px 8px 4px;
	font-size: 11px;
	font-weight: 600;
	color: var(--el-text-color-placeholder);
	letter-spacing: 0.04em;
}

.file-item {
	display: flex;
	align-items: center;
	gap: 8px;
	width: 100%;
	padding: 8px;
	border: 0;
	border-radius: 6px;
	color: var(--el-text-color-regular);
	text-align: left;
	background: transparent;
	cursor: pointer;
	transition:
		background-color 0.15s,
		color 0.15s;
}

.file-item:hover {
	background: var(--el-fill-color-light);
}

.file-item.active {
	color: var(--el-color-primary);
	background: var(--el-color-primary-light-9);
}

.file-icon {
	display: flex;
	align-items: center;
	justify-content: center;
	width: 18px;
	flex-shrink: 0;
	font-size: 13px;
}

.file-info {
	display: flex;
	flex-direction: column;
	min-width: 0;
}

.file-name {
	font-size: 12px;
	font-weight: 500;
	line-height: 17px;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.file-dir {
	font-size: 10px;
	line-height: 14px;
	color: var(--el-text-color-placeholder);
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.file-check {
	margin-left: auto;
	flex-shrink: 0;
	color: var(--el-color-primary);
}

.editor-panel {
	display: flex;
	flex-direction: column;
	flex: 1;
	min-width: 0;
	background: #1e1e1e;
}

.editor-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	height: 42px;
	padding: 0 10px 0 14px;
	flex-shrink: 0;
	color: #cbd5e1;
	background: #252526;
	border-bottom: 1px solid #333;
}

.current-file {
	display: flex;
	align-items: center;
	gap: 7px;
	min-width: 0;
	font-size: 12px;
}

.current-file span {
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.current-file.muted {
	color: #94a3b8;
}

.editor-actions {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-shrink: 0;
}

.lang-badge {
	padding: 1px 7px;
	border-radius: 4px;
	font-size: 10px;
	line-height: 18px;
	color: #cbd5e1;
	background: #3c3c3c;
}

.code-editor {
	flex: 1;
	min-height: 0;
}

.preview-footer {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
}

.footer-tip {
	font-size: 12px;
	color: var(--el-text-color-secondary);
}

@media (max-width: 900px) {
	.file-panel {
		width: 250px;
	}

	.file-dir {
		display: none;
	}
}
</style>
