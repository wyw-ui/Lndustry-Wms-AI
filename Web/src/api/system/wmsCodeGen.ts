// ============================================================================
// WMS 代码生成器 · 前端接口
// 对应后端 WmsCodeGenService（/api/wmsCodeGen）
// ============================================================================

import request from '/@/utils/request';

/** 数据库连接 */
export interface WmsCodeGenDbOption {
	configId: string;
	dbNickName: string;
	dbType: string;
}

/** 数据库表 */
export interface WmsCodeGenTableOption {
	configId: string;
	tableName: string;
	tableComment: string;
	className: string;
}

/** 字段配置 */
export interface WmsCodeGenColumn {
	columnName: string;
	propertyName: string;
	label: string;
	dbType: string;
	/** C# 类型（注意：后端属性 CSharpType 序列化为 cSharpType，不是 csharpType） */
	cSharpType: string;
	tsType: string;
	isPrimaryKey: boolean;
	isNullable: boolean;
	isAudit: boolean;
	length: number;
	isList: boolean;
	isQuery: boolean;
	isEdit: boolean;
	isRequired: boolean;
	queryType: string;
	htmlType: string;
	dictType: string;
}

/** 表配置 */
export interface WmsCodeGenTable {
	configId: string;
	tableName: string;
	tableComment: string;
	className: string;
	businessName: string;
	moduleName: string;
	authorName: string;
	icon: string;
	menuParentId: number;
	baseClass: string;
	serviceBase: string;
	columns: WmsCodeGenColumn[];
}

/** 生成文件 */
export interface WmsCodeGenFile {
	path: string;
	language: string;
	content: string;
}

/** 可选项键值对（后端 GetOptions 下发，下拉数据源单一来源） */
export interface WmsCodeGenOptionItem {
	value: string;
	label: string;
}

/** 生成器可选项 */
export interface WmsCodeGenOptions {
	modules: WmsCodeGenOptionItem[];
	htmlTypes: WmsCodeGenOptionItem[];
	queryTypes: WmsCodeGenOptionItem[];
}

export const wmsCodeGenApi = {
	/** 数据库连接列表 */
	getDbList: () => request.get('/api/wmsCodeGen/dbList'),

	/** 生成器可选项（模块/控件/查询方式，配置弹窗下拉数据源） */
	getOptions: () => request.get('/api/wmsCodeGen/options'),

	/** 表列表（可按关键字过滤） */
	getTableList: (params: { configId?: string; keyword?: string }) => request.get('/api/wmsCodeGen/tableList', { params }),

	/** 导入表结构，返回带默认字段配置的表 */
	importTables: (data: { configId: string; tableNames: string[] }) => request.post('/api/wmsCodeGen/import', data),

	/** 预览单张表的代码 */
	preview: (data: WmsCodeGenTable) => request.post('/api/wmsCodeGen/preview', data),

	/** 下载 ZIP（可一次下载多张表） */
	download: (tables: WmsCodeGenTable[]) => request.post('/api/wmsCodeGen/download', { tables }, { responseType: 'blob' }),
};
