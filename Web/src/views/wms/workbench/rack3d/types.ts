// ============================================================================
// 立体库 3D 演示页类型（对应后端 /api/wmsBoard3D/getState 的脱敏 Vo）
// 后端字段为 camelCase；这里只声明页面真正消费的字段，与 Vo 一一对应。
// ============================================================================

/** 仓库下拉项 */
export interface Board3DWarehouse {
	id: number;
	name: string;
}

/** 巷道：平面坐标 + 货架尺寸（聚合自其下库位） */
export interface Board3DAisle {
	id: number;
	code: string;
	name: string;
	rowNo: number | null;
	colNo: number | null;
	/** 关联排号：可通过该排号找到对面巷道，与当前巷道共享堆垛机 */
	relatedRowNo?: number | null;
	/** 绑定的堆垛机设备Id；null = 该巷道未绑定设备（仍展示库位，只是不画堆垛机/轨道） */
	stackerDeviceId?: number | null;
	stackerCode?: string;
	stackerName?: string;
	/** 是否通过关联排号挂到该堆垛机（对面货架） */
	isRelatedRow?: boolean;
	maxCol: number;
	maxLayer: number;
	/** 最大前后位：1=单深，2=含深位 */
	maxDepth?: number;
	/** 已配置坐标的库位数量 */
	cellCount?: number;
	hasDoubleDepth: boolean;
}

/** 库位格子：depthNo=1 前位（靠巷道），2 后位（深位，远离巷道） */
export interface Board3DCell {
	id: number;
	aisleId: number;
	code: string;
	rowNo: number;
	colNo: number;
	layerNo: number;
	depthNo: number;
	depthType: string;
	locationType: string;
	status: string;
	hasPallet: boolean;
	/** 托盘上是否有物料（false=空托盘，3D 只画木质托盘；true=托盘+货箱） */
	hasCargo?: boolean;
	palletCode: string;
	/** 装载分档：0空托盘 1少量 2半载 3满载 */
	loadLevel: number;
	/** 容器类型：1托盘 2料箱 3周转箱 4铁笼（0/缺省按托盘绘制） */
	containerType?: number;
	/** 容器长/宽/高（mm，与容器管理同口径；缺失回退默认托盘尺寸） */
	containerLong?: number | null;
	containerWide?: number | null;
	containerHeight?: number | null;
	hasTask: boolean;
	taskId: number | null;
}

/** 在途设备任务（动画数据源；零点侧 source/targetLocationId 为 null） */
export interface Board3DTask {
	id: number;
	taskNo: string;
	optType: number;
	status: number;
	statusText: string;
	aisleId: number;
	sourceLocationId: number | null;
	targetLocationId: number | null;
	depthNo: number;
	isZeroPoint: boolean;
	sourceRowNo: number;
	sourceColNo: number;
	sourceLayerNo: number;
	targetRowNo: number;
	targetColNo: number;
	targetLayerNo: number;
	/** 任务搬运托盘的装载分档：0空托盘 1少量 2半载 3满载（真实快照与演示本地任务统一） */
	loadLevel?: number;
	/** 是否带物料；false 时只画托盘 */
	hasCargo?: boolean;
	/** 容器外观：1托盘 2料箱 3周转箱 4铁笼，以及 mm 尺寸 */
	containerType?: number;
	containerLong?: number;
	containerWide?: number;
	containerHeight?: number;
}

/** 立体库状态快照 */
export interface Board3DState {
	warehouses: Board3DWarehouse[];
	warehouseId: number;
	warehouseName: string;
	aisles: Board3DAisle[];
	cells: Board3DCell[];
	tasks: Board3DTask[];
	serverTime: string;
}

/** 任务操作类型：0入库 1出库 3移库（与 WmsTaskOptTypeEnum 一致） */
export const OPT_TYPE_TEXT: Record<number, string> = { 0: '入库', 1: '出库', 3: '移库' };

/** 任务状态色（与 WmsTaskStatusEnum 一致） */
export const TASK_STATUS_TEXT: Record<number, string> = {
	0: '待定',
	1: '待处理',
	2: '执行中',
	3: '设备操作已完成',
	4: '回调执行完',
	5: '设备操作执行失败',
	6: '操作失败待处理',
	7: '重新执行',
};
