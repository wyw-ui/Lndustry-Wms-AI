<template>
	<div class="wms-container">
		<!-- 顶部说明 + 操作 -->
		<el-card shadow="hover" class="card-tight">
			<div class="page-header">
				<div>
					<div class="page-title">WMS 代码生成器</div>
					<div class="page-desc">
						从数据库导入表结构，自动按 WMS 代码风格生成 Entity / Dao / Service / API / Vue 页面，可预览、可打包下载。
					</div>
				</div>
				<div class="page-actions">
					<el-button type="primary" icon="ele-Plus" @click="openImport">从数据库导入表</el-button>
					<el-button type="success" icon="ele-Download" :disabled="state.tables.length === 0" :loading="state.downloading" @click="downloadAll">
						全部下载 ZIP
					</el-button>
				</div>
			</div>
		</el-card>

		<!-- 已导入表 -->
		<el-card class="full-table" shadow="hover" style="margin-top: 5px">
			<div class="table-header">
				<div class="table-stats">
					<el-tag type="primary" effect="plain">已导入 {{ state.tables.length }} 张表</el-tag>
					<el-tag type="info" effect="plain">字段合计 {{ totalColumns }}</el-tag>
					<el-tag type="success" effect="plain">每次生成 9 个文件</el-tag>
				</div>
				<div class="table-tools">
					<el-input v-model="state.keyword" placeholder="筛选表名/业务名" clearable size="small" style="width: 200px" :prefix-icon="'ele-Search'" />
					<span class="table-tip">导入后可直接预览；修改配置后重新预览即可看到最新代码。</span>
				</div>
			</div>

			<el-table :data="filteredTables" style="width: 100%" v-loading="state.loading" border>
				<el-table-column type="index" label="序号" width="60" align="center" :index="indexOf" />
				<el-table-column prop="tableName" label="数据库表" min-width="180" show-overflow-tooltip>
					<template #default="scope">
						<span class="cell-mono">{{ scope.row.tableName }}</span>
					</template>
				</el-table-column>
				<el-table-column prop="businessName" label="业务名" min-width="130" show-overflow-tooltip />
				<el-table-column prop="className" label="实体类" width="170" show-overflow-tooltip>
					<template #default="scope">
						<span class="cell-mono cell-class">{{ scope.row.className }}</span>
					</template>
				</el-table-column>
				<el-table-column label="模块" width="110" align="center">
					<template #default="scope">
						<el-tag :type="moduleTagType(scope.row.moduleName)" size="small" effect="light">{{ scope.row.moduleName }}</el-tag>
					</template>
				</el-table-column>
				<el-table-column label="字段数" width="80" align="center">
					<template #default="scope">
						<el-tag type="info" size="small" effect="plain">{{ scope.row.columns.length }}</el-tag>
					</template>
				</el-table-column>
				<el-table-column label="删除方式" width="100" align="center">
					<template #default="scope">
						<!-- 基类直接决定删除行为，用业务语义展示比裸类名直观 -->
						<el-tooltip content="实体基类 EntityBaseDel + 服务 WmsCrudService（is_delete 逻辑删除）" placement="top">
							<el-tag :type="scope.row.baseClass === 'EntityBaseDel' ? 'warning' : 'success'" size="small" effect="light">
								{{ scope.row.baseClass === 'EntityBaseDel' ? '软删除' : '物理删除' }}
							</el-tag>
						</el-tooltip>
					</template>
				</el-table-column>
				<el-table-column label="操作" width="260" fixed="right" align="center">
					<template #default="scope">
						<el-button icon="ele-Setting" text type="primary" @click="openConfig(scope.row)">配置</el-button>
						<el-button icon="ele-View" text type="primary" @click="openPreview(scope.row)">预览</el-button>
						<el-button icon="ele-Download" text type="success" @click="downloadOne(scope.row)">下载</el-button>
						<el-button icon="ele-Delete" text type="danger" @click="remove(scope.row)">移除</el-button>
					</template>
				</el-table-column>
				<template #empty>
					<el-empty description="还没有导入表，点击右上角「从数据库导入表」开始" :image-size="80" />
				</template>
			</el-table>
		</el-card>

		<ImportDialog ref="importRef" :imported-names="importedNames" @confirm="handleImport" />
		<ConfigDialog ref="configRef" @saved="handleSaved" />
		<PreviewDialog ref="previewRef" />
	</div>
</template>

<script lang="ts" setup name="wmsCodeGen">
	// ============================================================================
	// WMS 代码生成器（页面）
	//
	// 页面只做三件事：
	//   1. 维护「已导入表」列表；
	//   2. 把配置/预览/下载动作转给对应弹窗；
	//   3. 统一处理 ZIP 下载。
	// ============================================================================
	import { computed, reactive, ref } from 'vue';
	import { ElMessage, ElMessageBox } from 'element-plus';
	import ImportDialog from './component/importDialog.vue';
	import ConfigDialog from './component/configDialog.vue';
	import PreviewDialog from './component/previewDialog.vue';
	import { wmsCodeGenApi, type WmsCodeGenTable } from '/@/api/system/wmsCodeGen';
	import { downloadByData } from '/@/utils/download';

	const importRef = ref();
	const configRef = ref();
	const previewRef = ref();

	const state = reactive({
		loading: false,
		downloading: false,
		keyword: '',
		tables: [] as WmsCodeGenTable[],
	});

	const importedNames = computed(() => state.tables.map((u) => u.tableName));

	/** 字段合计（头部统计标签用） */
	const totalColumns = computed(() => state.tables.reduce((sum, u) => sum + (u.columns?.length ?? 0), 0));

	/** 本地筛选：表名 / 实体类 / 业务名 任一命中即保留（只过滤展示，不改动已导入数据） */
	const filteredTables = computed(() => {
		const kw = state.keyword.trim().toLowerCase();
		if (!kw) return state.tables;
		return state.tables.filter(
			(u) =>
				u.tableName.toLowerCase().includes(kw) ||
				u.className.toLowerCase().includes(kw) ||
				(u.businessName ?? '').toLowerCase().includes(kw)
		);
	});

	/** 筛选后序号仍按原列表位置显示，避免翻页/筛选时序号跳变 */
	const indexOf = (i: number) => state.tables.indexOf(filteredTables.value[i]) + 1;

	/** 模块标签配色（与 WMS 页面侧栏模块语义对应，改配色只动这里） */
	const moduleTagType = (module: string): 'primary' | 'success' | 'info' | 'warning' | 'danger' =>
		({ inbound: 'success', outbound: 'warning', stock: 'primary', workbench: 'danger', basic: 'info' } as Record<string, 'primary' | 'success' | 'info' | 'warning' | 'danger'>)[module] ?? 'info';

	const openImport = () => importRef.value?.openDialog();

	const handleImport = async (payload: { configId: string; tableNames: string[] }) => {
		state.loading = true;
		try {
			const res = await wmsCodeGenApi.importTables(payload);
			const imported = (res?.data?.result ?? []) as WmsCodeGenTable[];
			const exists = new Set(state.tables.map((u) => u.tableName));
			const added = imported.filter((u) => !exists.has(u.tableName));

			state.tables.push(...added);
			ElMessage.success(`已导入 ${added.length} 张表`);

			// 单表导入时直接打开预览，符合「导入后直接预览」的使用习惯
			const first = added[0];
			if (added.length === 1 && first) previewRef.value?.openDialog(first);
		} finally {
			state.loading = false;
		}
	};

	const openConfig = (row: WmsCodeGenTable) => configRef.value?.openDialog(row);

	const handleSaved = (row: WmsCodeGenTable) => {
		const index = state.tables.findIndex((u) => u.tableName === row.tableName);
		if (index >= 0) state.tables.splice(index, 1, row);
	};

	const openPreview = (row: WmsCodeGenTable) => previewRef.value?.openDialog(row);

	const remove = (row: WmsCodeGenTable) => {
		ElMessageBox.confirm(`确定移除【${row.businessName}】?`, '提示', {
			confirmButtonText: '确定',
			cancelButtonText: '取消',
			type: 'warning',
		} as const)
			.then(() => {
				state.tables = state.tables.filter((u) => u.tableName !== row.tableName);
			})
			.catch(() => {});
	};

	const downloadOne = (row: WmsCodeGenTable) => download([row]);

	const downloadAll = () => download(state.tables);

	const download = async (tables: WmsCodeGenTable[]) => {
		if (tables.length === 0) return;
		state.downloading = true;
		try {
			const res = await wmsCodeGenApi.download(tables);
			downloadByData(res?.data, `wms-codegen-${new Date().getTime()}.zip`, 'application/zip');
			ElMessage.success('下载成功');
		} finally {
			state.downloading = false;
		}
	};
</script>

<style scoped>
.page-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 20px;
}

.page-title {
	font-size: 18px;
	font-weight: 600;
	margin-bottom: 6px;
}

.page-desc {
	font-size: 13px;
	color: var(--el-text-color-secondary);
	line-height: 20px;
}

.page-actions {
	flex-shrink: 0;
}

.table-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	flex-wrap: wrap;
	gap: 8px;
	margin-bottom: 10px;
	font-size: 13px;
}

.table-stats,
.table-tools {
	display: flex;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
}

.table-tip {
	color: var(--el-text-color-secondary);
}

/* 表名/类名用等宽字体，便于核对下划线命名 */
.cell-mono {
	font-family: 'Consolas', 'Courier New', monospace;
	font-size: 12px;
}

.cell-class {
	color: var(--el-color-primary);
}
</style>