import { reactive, ref, type Ref } from 'vue';
import { ElMessageBox } from 'element-plus';

// ============================================================================
// 列表页通用逻辑
//
// 为什么要有它：WMS 有 20+ 个列表页，每一个都要「加载中状态 + 查询条件 + 分页 + 重置」，
// 逻辑几乎一模一样。抽成组合式函数后，页面里只剩「调哪个接口、展示哪些列」这两件事。
//
// 页面用法：
//   const { loading, rows, queryParams, page, pageSize, total, handleQuery, resetQuery, handleSizeChange, handleCurrentChange }
//     = useWmsTable((p) => wmsWarehouseApi.getPage(p));
// ============================================================================

/** 分页 + 查询状态
 *  注意：loading/rows/page/pageSize/total 运行时都是 ref（模板里自动解包，脚本里要写 .value），
 *        这里必须按 Ref 声明，否则写 page.value 会被 IDE 判成「Unresolved variable value」。 */
export interface WmsTableState {
	/** 加载中 */
	loading: Ref<boolean>;
	/** 列表数据 */
	rows: Ref<any[]>;
	/** 查询条件（页面自己往里加字段，reactive 对象直接读写、无需 .value） */
	queryParams: Record<string, any>;
	/** 当前页 */
	page: Ref<number>;
	/** 每页条数 */
	pageSize: Ref<number>;
	/** 总条数 */
	total: Ref<number>;
	/** 重新加载 */
	handleQuery: () => Promise<void>;
	/** 下拉筛选变化：回到第一页并重新加载 */
	handleFilterChange: () => Promise<void>;
	/** 重置查询条件并重新加载 */
	resetQuery: () => Promise<void>;
	/** 切换每页条数 */
	handleSizeChange: (size: number) => Promise<void>;
	/** 切换页码 */
	handleCurrentChange: (current: number) => Promise<void>;
}

/**
 * 列表页通用逻辑
 * @param fetchFn 调后端分页接口，入参为「查询条件 + 分页参数」的合并对象
 */
export function useWmsTable(fetchFn: (params: any) => Promise<any>, options?: { pageSize?: number; autoLoad?: boolean }): WmsTableState {
	const loading = ref(false);
	const rows = ref<any[]>([]);
	const queryParams = reactive<Record<string, any>>({});
	const page = ref(1);
	const pageSize = ref(options?.pageSize ?? 20);
	const total = ref(0);

	/** 请求序号：只允许最后一次发起的查询落地，避免「先选 A 再选 B，A 的慢响应覆盖 B 的结果」 */
	let querySeq = 0;

	/** 查询：把查询条件和分页参数合并后交给接口 */
	const handleQuery = async () => {
		const seq = ++querySeq;
		loading.value = true;
		try {
			const params = { ...queryParams, page: page.value, pageSize: pageSize.value };
			const res = await fetchFn(params);
			// 已有更新的查询发起（甚至已返回），本次结果直接丢弃，防止旧条件覆盖新条件
			if (seq !== querySeq) return;
			rows.value = res.data?.result?.items ?? [];
			total.value = res.data?.result?.total ?? 0;
		} catch {
			if (seq !== querySeq) return;
			// 请求拦截器已弹出可读错误；这里必须清空旧数据，否则接口失败时表格仍显示上一次结果，
			// 操作员会误以为「查到了 / 单据已经变了」
			rows.value = [];
			total.value = 0;
		} finally {
			// 只有最新请求才负责关闭加载态；旧请求结束时不能把新请求的 loading 提前关掉
			if (seq === querySeq) loading.value = false;
		}
	};

	/** 下拉筛选变化：先回到第一页再查，避免筛选后结果变少却停留在超出范围的旧页码 */
	const handleFilterChange = async () => {
		page.value = 1;
		await handleQuery();
	};

	/** 重置：清空所有查询条件并回到第一页 */
	const resetQuery = async () => {
		Object.keys(queryParams).forEach((k) => (queryParams[k] = undefined));
		page.value = 1;
		await handleQuery();
	};

	const handleSizeChange = async (size: number) => {
		pageSize.value = size;
		page.value = 1;
		await handleQuery();
	};

	const handleCurrentChange = async (current: number) => {
		page.value = current;
		await handleQuery();
	};

	return {
		loading,
		rows,
		queryParams,
		page,
		pageSize,
		total,
		handleQuery,
		handleFilterChange,
		resetQuery,
		handleSizeChange,
		handleCurrentChange,
	};
}

/**
 * 统一的删除确认：所有 WMS 页面的删除交互保持一致
 * @returns 是否删除成功
 */
export async function confirmDelete(_title: string, text: string): Promise<boolean> {
	try {
		await ElMessageBox.confirm(text, '提示', { confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning' });
		return true;
	} catch {
		return false;
	}
}

/**
 * 批量删除：基础资料的删除接口都是「按 id 单条删除」，这里按顺序逐条调用。
 * 遇到失败立即抛出（请求拦截器已提示原因），调用方在 finally 里刷新列表即可。
 */
export async function removeBatch(removeFn: (id: number) => Promise<unknown>, ids: number[]): Promise<void> {
	for (const id of ids) await removeFn(id);
}

/**
 * 统一的动作确认（审核/下发/完成等不可逆操作）
 */
export async function confirmAction(text: string): Promise<boolean> {
	try {
		await ElMessageBox.confirm(text, '确认操作', { confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning' });
		return true;
	} catch {
		return false;
	}
}

/**
 * 询问原因（驳回/取消/作废需要填写原因）
 * @returns 原因文本，用户取消则返回 null
 */
export async function promptReason(title: string, placeholder = '请填写原因'): Promise<string | null> {
	try {
		const { value } = await ElMessageBox.prompt('', title, {
			confirmButtonText: '确定',
			cancelButtonText: '取消',
			inputPlaceholder: placeholder,
			inputValidator: (v: string) => (v && v.trim() ? true : '原因不能为空'),
		});
		return value?.trim() ?? null;
	} catch {
		return null;
	}
}
