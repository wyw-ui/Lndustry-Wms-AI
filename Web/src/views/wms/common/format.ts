// ============================================================================
// 表格数值列展示工具
// 后端 decimal(18,4) 序列化会保留固定小数位（如 1.0000、1.2300），直接展示会看到多余尾随 0。
// 转成 Number 再转字符串即可去掉尾随 0（1.0000 → 1，1.2300 → 1.23），不影响实际数值。
// 直接作为 el-table-column 的 :formatter 使用（formatter 第三个参数才是单元格值）。
// ============================================================================

/** 数值列格式化：去尾随 0；空值显示「—」；非数值原样输出 */
export const fmtDecimalColumn = (_row: any, _column: any, value: any): string => {
	if (value === null || value === undefined || value === '') return '—';
	const n = Number(value);
	return Number.isNaN(n) ? String(value) : String(n);
};
