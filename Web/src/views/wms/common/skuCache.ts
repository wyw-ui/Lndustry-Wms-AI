import { wmsItemSkuApi } from '/@/api/wms';

// ============================================================================
// 物料信息共享缓存
//
// 为什么要有它：物料选择弹窗、物料选择器在各自页面里都能拿到物料对象，
// 但「明细行只存了 skuId」，回显名称时需要一个统一的地方查 id → 物料。
// 这里做一层内存缓存：凡是见过的物料（弹窗翻页、单个回查）都放进来，
// 下次直接命中缓存，避免每个组件各写一遍回查逻辑、各发一次请求。
// ============================================================================

/** id → 物料对象 */
const cache = new Map<number, any>();

/** 批量写入缓存（弹窗每翻一页调用一次） */
export function putSkus(list: any[]) {
	list?.forEach((row) => row?.id && cache.set(row.id, row));
}

/** 读缓存（同步，仅命中过或已回查过的才有值） */
export function getSku(id?: number) {
	return id ? cache.get(id) : undefined;
}

/** 读缓存，未命中则回查详情接口（编辑回显单个物料时用） */
export async function loadSku(id?: number) {
	if (!id) return undefined;
	const hit = cache.get(id);
	if (hit) return hit;
	try {
		const res = await wmsItemSkuApi.getDetail(id);
		const row = res.data?.result;
		if (row?.id) cache.set(id, row);
		return row;
	} catch {
		return undefined;
	}
}

/** 物料显示文本（优先名称，其次编码） */
export function skuText(row?: any) {
	return row?.name ?? row?.code ?? '';
}
