/**
 * AI Copilot → 原生业务表单复用注册表
 *
 * 目的：AI 通过对话收集到字段后，不再用 AI 自己的简化表单，而是弹出对应业务的
 * 原生 edit*.vue 组件，把 AI 收集的值预填进去。客户看到的是与手动新增/编辑
 * 完全一致的表单（全字段、原生下拉、原生校验），补齐后由原生组件自己提交。
 *
 * 约定：所有原生组件均 defineExpose({ openDialog })，openDialog(row) 接收 camelCase
 * 的整行对象；提交按 row.id > 0 走 update 否则 add。因此本注册表负责：
 *   1) form_key → 组件动态 import
 *   2) AI 的 PascalCase 字段 → 原生 camelCase 字段（默认规则：首字母小写）
 *   3) 少数不按默认规则的字段重命名 / 固定默认值
 */

import type { Component } from 'vue';

type Loader = () => Promise<{ default: Component }>;

export type NativeFormSpec = {
	/** 组件动态加载器 */
	loader: Loader;
	/** 标题（原生组件 props.title） */
	title: string;
	/**
	 * 字段重命名：AI key → 原生 key。
	 * 未列出的字段按「首字母小写」默认规则转换。
	 */
	rename?: Record<string, string>;
	/**
	 * 固定默认值，仅在 AI 未收集到该字段时补入（camelCase key）。
	 * 用于原生组件强依赖但对话中不会说的字段（如 IsDelete、parentId）。
	 */
	defaults?: Record<string, any>;
	/** 需要排除、不传给原生组件的 AI 字段 */
	drop?: string[];
	/** 原生组件只支持新增（如移库只有「创建移库单」），修改时回退 AI 简化表单 */
	createOnly?: boolean;
};

const registry: Record<string, NativeFormSpec> = {
	warehouse: {
		title: '仓库档案',
		loader: () => import('/@/views/wms/basic/warehouse/component/editWarehouse.vue'),
	},
	zone: {
		title: '库区',
		loader: () => import('/@/views/wms/basic/zone/component/editZone.vue'),
	},
	aisle: {
		title: '巷道',
		loader: () => import('/@/views/wms/basic/aisle/component/editAisle.vue'),
	},
	location: {
		title: '库位档案',
		loader: () => import('/@/views/wms/basic/location/component/editLocation.vue'),
	},
	container: {
		title: '容器',
		loader: () => import('/@/views/wms/basic/container/component/editContainer.vue'),
		rename: {
			MaxUnitQty: 'loadWeight',
			maxUnitQty: 'loadWeight',
			max_unit_qty: 'loadWeight',
		},
	},
	container_content: {
		title: '容器装载',
		loader: () => import('/@/views/wms/basic/content/component/editContainerContent.vue'),
	},
	item_sku: {
		title: '物料档案',
		loader: () => import('/@/views/wms/basic/category/component/editSku.vue'),
		defaults: { parentId: 0, level: 1 },
	},
	brand: {
		title: '品牌',
		loader: () => import('/@/views/wms/basic/brand/component/editBrand.vue'),
	},
	merchant: {
		title: '往来单位',
		loader: () => import('/@/views/wms/basic/merchant/component/editMerchant.vue'),
	},
	batch: {
		title: '批次',
		loader: () => import('/@/views/wms/basic/batch/component/editBatch.vue'),
	},
	device: {
		title: '设备档案',
		loader: () => import('/@/views/wms/basic/device/component/editDevice.vue'),
	},
	strategy: {
		title: '作业策略',
		loader: () => import('/@/views/wms/basic/strategy/component/editStrategy.vue'),
		defaults: { IsDelete: false },
	},
	encoding_rule: {
		title: '编码规则',
		loader: () => import('/@/views/wms/basic/encodingRule/component/editEncodingRule.vue'),
	},
	item_stock_warning: {
		title: '库存预警',
		loader: () => import('/@/views/wms/basic/stockWarning/component/editStockWarning.vue'),
	},
	device_maintenance: {
		title: '设备维护',
		loader: () => import('/@/views/wms/basic/maintenance/component/editMaintenance.vue'),
	},
	wave_strategy_config: {
		title: '波次配置',
		loader: () => import('/@/views/wms/basic/waveStrategy/component/editConfig.vue'),
		defaults: { IsDelete: false },
	},
	stock_transfer: {
		title: '移库订单',
		loader: () => import('/@/views/wms/outbound/movement/component/editMoveDialog.vue'),
		createOnly: true,
	},
	check_order: {
		title: '盘点单',
		loader: () => import('/@/views/wms/stock/check/component/editCheck.vue'),
	},
	inbound_order: {
		title: '入库单',
		loader: () => import('/@/views/wms/inbound/order/component/editOrder.vue'),
	},
	outbound_order: {
		title: '出库单',
		loader: () => import('/@/views/wms/outbound/order/component/editOrder.vue'),
	},
	inbound_reserve: {
		title: '入库预约',
		loader: () => import('/@/views/wms/inbound/reserve/component/editReserve.vue'),
	},
	outbound_reserve: {
		title: '出库预约',
		loader: () => import('/@/views/wms/outbound/reserve/component/editReserve.vue'),
	},
};

export function getNativeForm(formKey: string): NativeFormSpec | null {
	return registry[formKey] || null;
}

function lowerFirst(key: string): string {
	return key ? key.charAt(0).toLowerCase() + key.slice(1) : key;
}

function toCamelKey(key: string): string {
	if (key.includes('_')) {
		return key.toLowerCase().replace(/_([a-z0-9])/g, (_m, c: string) => c.toUpperCase());
	}
	return lowerFirst(key);
}

/**
 * 把 AI 收集的字段对象（PascalCase）转成原生 openDialog 需要的 camelCase 行对象。
 * @param aiValues AI 表单值（formValues 或 values 合集中的原始值）
 * @param spec     表单规格（重命名/默认值/排除）
 */
export function toNativeRow(
	aiValues: Record<string, any>,
	spec: NativeFormSpec,
): Record<string, any> {
	const row: Record<string, any> = {};
	const drop = new Set(spec.drop || []);
	for (const [key, value] of Object.entries(aiValues || {})) {
		if (!key || drop.has(key) || value === undefined) continue;
		const nativeKey = spec.rename?.[key] || toCamelKey(key);
		// 明细数组里的字段还要再转一层：AI 配置用 SkuId/ExpectQty，
		// 原生表单用 skuId/expectQty，直接透传会导致明细无法预填。
		if (Array.isArray(value)) {
			row[nativeKey] = value.map((item: any) => {
				if (!item || typeof item !== 'object' || Array.isArray(item)) return item;
				const nativeItem: Record<string, any> = {};
				for (const [itemKey, itemValue] of Object.entries(item)) {
					nativeItem[spec.rename?.[itemKey] || toCamelKey(itemKey)] = itemValue;
				}
				return nativeItem;
			});
		} else {
			row[nativeKey] = value;
		}
	}
	for (const [key, value] of Object.entries(spec.defaults || {})) {
		if (row[key] === undefined) row[key] = value;
	}
	return row;
}
