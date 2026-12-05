// ============================================================================
// WMS 前端接口层
//
// 【前后端对应规则】（这是本项目最重要的约定，改任何一边都要同步改另一边）
//   后端类 WmsXxxService  →  路由 /api/wmsXxx        （去掉 Service 后驼峰）
//   后端方法 GetPage      →  路由 /page             （框架自动去掉 Get 前缀并驼峰化）
//   后端方法 Add/Update   →  路由 /add、/update      （标了 ApiDescriptionSettings(Name=...) 的按名字来）
//   后端枚举 XxxEnum      →  前端字典 code="XxxEnum"（启动时由 EnumToDictJob 自动同步）
//
// 【为什么不用 swagger codegen 生成的 api-services】
//   生成代码体积大、改动后要重新生成、且和业务页面耦合不清晰。
//   这里手写一层极薄的封装，每个方法只有一行，读页面代码时一眼能对上后端接口。
// ============================================================================

import request from '/@/utils/request';

/** 统一分页入参（对应后端 BasePageInput + WmsPageInput） */
export interface WmsPageQuery {
	page?: number;
	pageSize?: number;
	keyword?: string;
	warehouseId?: number;
	[key: string]: any;
}

/** 统一分页返回（对应后端 SqlSugarPagedList） */
export interface WmsPaged<T> {
	items: T[];
	total: number;
	page: number;
	pageSize: number;
}

/**
 * 【工厂方法】生成标准 CRUD 接口对象
 *
 * 基础资料（仓库/库区/库位/物料/品牌/往来单位/容器）都继承了后端的 WmsCrudService，
 * 对外暴露的 6 个路由完全一致，所以这里用工厂函数一次生成，避免 8 个模块各写一遍。
 * 业务单据（入库单/出库订单…）除了标准方法还有自己的动作接口，见下方各模块定义。
 */
export function createCrudApi(base: string) {
	// 【参数绑定约定】后端 WMS 服务的简单参数均标注 [FromQuery]，前端统一以查询串 ?id= 传参；
	// 复杂实体（新增/编辑/收货等）走 JSON 请求体。详见后端 WmsCrudService 注释。
	return {
		/** 分页查询 */
		getPage: (params: WmsPageQuery) => request.get(`${base}/page`, { params }),
		/** 详情（单据类会带上明细） */
		getDetail: (id: number) => request.get(`${base}/detail`, { params: { id } }),
		/** 全部列表（下拉框用） */
		getList: () => request.get(`${base}/list`),
		/** 新增 */
		add: (data: any) => request.post(`${base}/add`, data),
		/** 编辑 */
		update: (data: any) => request.post(`${base}/update`, data),
		/** 删除（软删除） */
		remove: (id: number) => request.post(`${base}/delete`, null, { params: { id } }),
	};
}

// ============================================================================
// 1. 基础资料（后端 Service/WmsXxxService）
// ============================================================================

/** 仓库 */
export const wmsWarehouseApi = createCrudApi('/api/wmsWarehouse');

// ---------------- 通用人员下拉（仓库负责人 / 出入库经办 / 质检员等复用） ----------------
/**
 * 登录可读的脱敏人员选项（对应后端 WmsUserSelectService）。
 * keyword：账号/姓名/电话远程搜索；ids：逗号分隔的用户 Id，用于编辑时回显已选项（含已停用用户）。
 */
export const wmsUserSelectApi = {
	list: (keyword?: string, ids?: string) => request.get('/api/wmsUserSelect/list', { params: { keyword, ids } }),
};

/** 库区 */
export const wmsZoneApi = createCrudApi('/api/wmsZone');

/** 巷道（物理巷道，库位的直接上级） */
export const wmsAisleApi = {
	...createCrudApi('/api/wmsAisle'),
	/** 按仓库过滤的巷道下拉（?warehouseId= 只列该仓库的巷道，不传返回全部） */
	getListByWarehouse: (warehouseId?: number) => request.get('/api/wmsAisle/listByWarehouse', { params: { warehouseId } }),
};

/** 库位 */
export const wmsLocationApi = {
	...createCrudApi('/api/wmsLocation'),
	/** 批量生成连续库位 */
	batchAdd: (data: any) => request.post('/api/wmsLocation/batchAdd', data),
	// ---------------- 库区库位维护（库区管理 →「查看」弹框内的 添加/移除） ----------------
	/** 可加入库区的候选库位：同仓库下、尚未归入本库区的库位（?zoneId=&keyword=&page=&pageSize=） */
	getZoneCandidates: (params: any) => request.get('/api/wmsLocation/zoneCandidates', { params }),
	/** 添加库位到库区（只改 zone_id，已属于本库区的自动跳过） */
	assignZone: (data: any) => request.post('/api/wmsLocation/assignZone', data),
	/** 从库区移除库位（zone_id 置空，库位本身保留） */
	removeFromZone: (data: any) => request.post('/api/wmsLocation/removeFromZone', data),

	// ---------------- 库位看板（/wms/workbench/locationBoard，接口全在 wmsLocation service） ----------------
	/** 看板查询：库位+托盘+物料明细+进行中任务+OPC托盘状态（?warehouseId=&zoneId=&keyword=） */
	getBoard: (params: any) => request.get('/api/wmsLocation/board', { params }),
	/** 出入库一步发起：校验+建单+建待执行设备任务，返回数量上限/单号/任务号（执行在「设备任务」页） */
	startInOut: (data: any) => request.post('/api/wmsLocation/startInOut', data),
	/** 出入库双深预检：深位对应浅位有托盘时返回浅位信息与推荐移库目标（深位优先） */
	inOutPreflight: (data: any) => request.post('/api/wmsLocation/inOutPreflight', data),
	/** 移库目标库位：当前仓库内可用且无托盘的库位（双深后位要求前位无托盘），与 move 执行同一套校验 */
	getMoveTargets: (params: any) => request.get('/api/wmsLocation/getMoveTargets', { params }),
	/** 移库源库位下拉：按仓库返回「有托盘」的库位（整托移动起点，含仓库/巷道/类型/深度展示字段） */
	getMoveSources: (warehouseId: number) => request.get('/api/wmsLocation/getMoveSources', { params: { warehouseId } }),
	/** 移库目标库位下拉：按仓库返回可整托移入的空库位（无托盘/无散货，深位要求前位无托盘阻挡） */
	getMoveTargetsByWarehouse: (warehouseId: number) =>
		request.get('/api/wmsLocation/getMoveTargetsByWarehouse', { params: { warehouseId } }),
	/** 移库：起始必须有托盘、目标必须空位，库存流水+设备任务一次完成 */
	move: (data: any) => request.post('/api/wmsLocation/move', data),
	/** 盘点：按实盘数调整库存+容器装载量 */
	check: (data: any) => request.post('/api/wmsLocation/check', data),
	/** 托盘设备出入库：只建设备任务（不建单不动账） */
	deviceInOut: (data: any) => request.post('/api/wmsLocation/deviceInOut', data),
};

/**
 * 盘点「指定库位」下拉：只列本仓库「有托盘」的库位（空托盘也能盘，不校验库存）。
 * 按 WmsRefSelect 的 getList(params) 约定包装，params 带 warehouseId，切换仓库时自动重查。
 */
export const wmsCheckLocationApi = {
	getList: (params: { warehouseId?: number } = {}) => request.get('/api/wmsLocation/getCheckOrderLocations', { params }),
};

// ---------------- 立体库 3D 演示看板（匿名只读，脱敏快照） ----------------
/** 一次返回仓库/巷道/库位(含双深位)/托盘/在途任务；外部链接免登录可访问 */
export const wmsBoard3DApi = {
	getState: (params: { warehouseId?: number; aisleId?: number }) => request.get('/api/wmsBoard3D/state', { params }),
	/** 配置体检：检查排号/坐标/深位/设备绑定等 3D 建模前置条件（匿名只读） */
	checkConfig: (params: { warehouseId?: number }) => request.get('/api/wmsBoard3D/checkConfig', { params }),
};

// ---------------- 立体库 3D 页面「库位看板」操作（需登录；业务规则复用 wmsLocation） ----------------
/**
 * 3D 页面专用入口：
 *   · 详情/移库目标只读，展示库位 + 托盘 + 物料行 + 进行中任务；
 *   · 创建任务统一传 { locationId, optType: In|Out|Move, containerCode/targetLocationId }，
 *     后端委托 WmsLocationService 的 deviceInOut/move，规则与后台库位看板一致；
 *   · checkQuantity 委托库位看板 Check：同步装载明细与总库存，并写盘盈/盘亏库存流水（仅真实模式）；
 *   · completeTask 自动补齐 Start/DeviceCallback 后 Finish，用于右侧「修改完成」。
 */
export const wmsRack3DApi = {
	getLocation: (locationId: number) => request.get('/api/wmsRack3D/location', { params: { locationId } }),
	/** 按容器编码查外观与装载分档：真实入库动画据此判断空托盘/托盘+货箱（快照托盘码已掩码） */
	getContainer: (code: string) => request.get('/api/wmsRack3D/container', { params: { code } }),
	getMoveTargets: (locationId: number) => request.get('/api/wmsRack3D/moveTargets', { params: { locationId } }),
	createTask: (data: any) => request.post('/api/wmsRack3D/createTask', data),
	checkQuantity: (data: any) => request.post('/api/wmsRack3D/checkQuantity', data),
	completeTask: (taskId: number) => request.post('/api/wmsRack3D/completeTask', null, { params: { taskId } }),
};

/** 物料类型（树形页面用 getTree；下拉引用走 getList/getPage——与 createCrudApi 对齐） */
export const wmsItemCategoryApi = {
	/** 获取类型树 */
	getTree: (keyword?: string) => request.get('/api/wmsItemCategory/tree', { params: { keyword } }),
	/** 分页查询（后端按「层级+排序号」输出，对应基类 GetPage 重写） */
	getPage: (params: WmsPageQuery) => request.get('/api/wmsItemCategory/page', { params }),
	/** 全量列表（下拉框用：WmsRefSelect 优先调 getList，没有则退回 getPage——
	 * 之前两个方法都没有，调用处直接抛 TypeError，导致「所属类型」下拉框无数据） */
	getList: () => request.get('/api/wmsItemCategory/list'),
	add: (data: any) => request.post('/api/wmsItemCategory/add', data),
	update: (data: any) => request.post('/api/wmsItemCategory/update', data),
	remove: (id: number) => request.post('/api/wmsItemCategory/delete', null, { params: { id } }),
};

/** 物料/SKU */
export const wmsItemSkuApi = {
	...createCrudApi('/api/wmsItemSku'),
	/** 按条码查物料（扫码收货/拣货用） */
	getByBarcode: (barcode: string) => request.get('/api/wmsItemSku/byBarcode', { params: { barcode } }),
};

/** 品牌 */
export const wmsBrandApi = createCrudApi('/api/wmsBrand');

/** 往来单位 */
export const wmsMerchantApi = createCrudApi('/api/wmsMerchant');

/** 容器 */
export const wmsContainerApi = {
	...createCrudApi('/api/wmsContainer'),
	/** 按编码查容器 */
	getByCode: (code: string) => request.get('/api/wmsContainer/byCode', { params: { code } }),
	/** 按库位表批量生成容器 */
	batchAdd: (data: any) => request.post('/api/wmsContainer/batchAdd', data),
};

/** 容器装载明细（容器里装了什么、装了多少） */
export const wmsContainerContentApi = createCrudApi('/api/wmsContainerContent');

/** 批次（仓库 + SKU + 批次号唯一） */
export const wmsBatchApi = createCrudApi('/api/wmsBatch');

/** 分仓物料库存预警配置（仓库 + 物料唯一，维护最低/最高库存阈值） */
export const wmsItemStockWarningApi = createCrudApi('/api/wmsItemStockWarning');

/** 设备档案（立库 WCS） */
export const wmsDeviceApi = createCrudApi('/api/wmsDevice');

/** 设备维护记录（保养/维修/点检/校准） */
export const wmsDeviceMaintenanceApi = {
	...createCrudApi('/api/wmsDeviceMaintenance'),
	/** 开始处理：待处理 → 处理中，自动补开始时间 */
	start: (id: number) => request.post('/api/wmsDeviceMaintenance/start', null, { params: { id } }),
	/** 完成：待处理/处理中 → 完成，自动补开始时间并记录完成时间 */
	finish: (id: number) => request.post('/api/wmsDeviceMaintenance/finish', null, { params: { id } }),
	/** 取消：待处理/处理中 → 取消 */
	cancel: (id: number) => request.post('/api/wmsDeviceMaintenance/cancel', null, { params: { id } }),
};

/** 策略（上架/拣货/复核/波次/分配等配置） */
export const wmsStrategyApi = {
	...createCrudApi('/api/wmsStrategy'),
	/**
	 * 策略下拉选项（弹框「切换策略」用）：只返回该仓库该类型下启用的策略，按优先级升序
	 * @param strategyType 1出库 2入库
	 */
	options: (warehouseId: number, strategyType: number) =>
		request.get('/api/wmsStrategy/options', { params: { warehouseId, strategyType } }),
	/**
	 * 分配规则下拉：按策略类型返回可选规则（出库 5 条 / 入库 6 条），
	 * 数据源与后端算法实现同源，选择类型后再拉取，避免维护两份规则清单
	 * @param strategyType 1出库 2入库
	 */
	ruleOptions: (strategyType: number) =>
		request.get('/api/wmsStrategy/ruleOptions', { params: { strategyType } }),
};

/** 编码规则（通用编码生成：预览不取号、生成消耗流水） */
export const wmsEncodingRuleApi = {
	...createCrudApi('/api/wmsEncodingRule'),
	/** 预览下一个编码（不消耗流水） */
	preview: (bizCode: string) => request.get('/api/wmsEncodingRule/preview', { params: { bizCode } }),
	/** 生成编码（消耗流水） */
	generate: (bizCode: string) => request.post(`/api/wmsEncodingRule/generate?bizCode=${encodeURIComponent(bizCode)}`),
};

// ============================================================================
// 2. 入库链（预约 → 入库单 → 质检 → 上架）
// ============================================================================

/** 入库预约单 */
export const wmsInboundReserveApi = {
	...createCrudApi('/api/wmsInboundReserve'),
	approve: (id: number) => request.post('/api/wmsInboundReserve/approve', null, { params: { id } }),
	reject: (data: any) => request.post('/api/wmsInboundReserve/reject', data),
	cancel: (data: any) => request.post('/api/wmsInboundReserve/cancel', data),
	/** 开始入库：生成入库单，返回新入库单 Id */
	startInbound: (id: number) => request.post('/api/wmsInboundReserve/startInbound', null, { params: { id } }),
};

/** 入库单 */
export const wmsInboundOrderApi = {
	...createCrudApi('/api/wmsInboundOrder'),
	assign: (data: any) => request.post('/api/wmsInboundOrder/assign', data),
	/** 提交收货：录入实收数量并入库到暂存位 */
	receive: (data: any) => request.post('/api/wmsInboundOrder/receive', data),
	cancel: (data: any) => request.post('/api/wmsInboundOrder/cancel', data),
	/**
	 * 推荐上架目标库位（WMS通用策略表 · 上架策略）：逐明细返回前 topN 个候选库位。
	 * 【备注】收货弹框已不再调用（策略统一放在上架任务），接口保留供其它链路/外部调用。
	 */
	recommendPutawayTargets: (orderId: number, topN = 3, strategyCode?: string) =>
		request.get('/api/wmsInboundOrder/recommendPutawayTargets', { params: { orderId, topN, strategyCode } }),
};

/** 质检单 */
export const wmsQcOrderApi = {
	...createCrudApi('/api/wmsQcOrder'),
	assign: (data: any) => request.post('/api/wmsQcOrder/assign', data),
	start: (id: number) => request.post('/api/wmsQcOrder/start', null, { params: { id } }),
	/** 提交质检结果：合格数量生成上架任务，不合格数量冻结 */
	submit: (data: any) => request.post('/api/wmsQcOrder/submit', data),
	cancel: (data: any) => request.post('/api/wmsQcOrder/cancel', data),
};

/** 上架任务 */
export const wmsPutawayTaskApi = {
	...createCrudApi('/api/wmsPutawayTask'),
	/**
	 * 上架：提交弹框最终确认的库位分布（可在策略推荐基础上手动改库位/数量）。
	 * 后端按「规格重量 × 件数」二次校验数量守恒、仓库归属、库位剩余承重与容器承载，
	 * 再拆成「一行一个库位」并立即创建按库位的待执行设备任务；设备任务完成后上架任务才完成。
	 */
	issue: (data: any) => request.post('/api/wmsPutawayTask/issue', data),
	cancel: (data: any) => request.post('/api/wmsPutawayTask/cancel', data),
	/**
	 * 上架预览（只读，不落库）：任务明细 + 按所选策略排序的候选库位 + 命中策略信息 +
	 * 「库位分布」（数量分解到哪几个库位、各放多少、分配前剩余承载）；切换策略带新编码重新调用即可
	 */
	previewIssue: (id: number, strategyCode?: string, topN = 3, onlyNoPallet = false) =>
		request.get('/api/wmsPutawayTask/previewIssue', { params: { id, strategyCode, topN, onlyNoPallet } }),
};

// ============================================================================
// 3. 出库链（预约 → 订单 → 波次/拣货 → 复核）
// ============================================================================

/** 出库预约单 */
export const wmsOutboundReserveApi = {
	...createCrudApi('/api/wmsOutboundReserve'),
	approve: (id: number) => request.post('/api/wmsOutboundReserve/approve', null, { params: { id } }),
	reject: (data: any) => request.post('/api/wmsOutboundReserve/reject', data),
	cancel: (data: any) => request.post('/api/wmsOutboundReserve/cancel', data),
	/** 开始出库：生成出库订单 */
	startOutbound: (id: number) => request.post('/api/wmsOutboundReserve/startOutbound', null, { params: { id } }),
};

/** 出库订单 */
export const wmsOutboundOrderApi = {
	...createCrudApi('/api/wmsOutboundOrder'),
	/** 审核（会做可用库存预检） */
	approve: (id: number) => request.post('/api/wmsOutboundOrder/approve', null, { params: { id } }),
	void: (data: any) => request.post('/api/wmsOutboundOrder/void', data),
};

/** 波次 */
export const wmsWaveApi = {
	...createCrudApi('/api/wmsWave'),
	/** 新建波次并合并若干出库订单 */
	addWave: (data: any) => request.post('/api/wmsWave/addWave', data),
	/**
	 * 创建出库任务（波次）：manualSources 为空按策略（allocation_rule）分配；非空按手动选定的装载行下发。
	 * strategyCode 必须与推荐弹框所选一致，否则「预览的货源」与「实际下发的货源」会不一致。
	 */
	issue: (id: number, strategyCode?: string, manualSources?: { contentId: number; qty: number }[]) =>
		request.post('/api/wmsWave/issue', manualSources ?? [], { params: { id, strategyCode } }),
	/** 订单一键创建出库任务：manualSources 为空走策略推荐；非空按手动选定的装载行下发（订单直发，不建波次） */
	issueByOrder: (orderId: number, strategyCode?: string, manualSources?: { contentId: number; qty: number }[]) =>
		request.post('/api/wmsWave/issueByOrder', manualSources ?? [], { params: { orderId, strategyCode } }),
	/**
	 * 推荐出库货源库位（WMS通用策略表 · 拣货策略，与创建任务同一分配算法的只读预览）：
	 * waveId / orderId 二选一；strategyCode 由弹框「切换策略」下拉传入（留空 = 优先级最高）。
	 * 返回行带 strategyCode/strategyName/allocationRule，前端取首行显示「当前策略」。
	 */
	recommendSources: (params: { waveId?: number; orderId?: number; strategyCode?: string }) =>
		request.get('/api/wmsWave/recommendOutboundSources', { params }),
	/** 手动选库位：订单/波次二选一，按单据仓库 + 明细规格列出可拣库位及明细配置/剩余需求数量（只读） */
	manualSources: (params: { orderId?: number; waveId?: number; keyword?: string }) => request.get('/api/wmsWave/manualSources', { params }),
	/** 查看该波次的拣货任务（含明细） */
	getPickTask: (waveId: number) => request.get('/api/wmsWave/pickTask', { params: { waveId } }),
	/** 提交拣货：按本次增量扣减库存并回写订单已拣数量 */
	submitPick: (data: any) => request.post('/api/wmsWave/submitPick', data),
	/** 拣货异常上报：任务挂起，处理完用 resume 恢复 */
	reportAbnormal: (data: any) => request.post('/api/wmsWave/reportAbnormal', data),
	/** 恢复拣货：异常处理完毕后继续拣货 */
	resume: (id: number) => request.post('/api/wmsWave/resume', null, { params: { id } }),
	void: (data: any) => request.post('/api/wmsWave/void', data),
};

/**
 * 拣货任务：审核创建(待出库) → 设备出库完成(待拣货) → 逐行拣货(明细逐条完成) → 任务完成 → 确认生成复核包装。
 * 逐行拣货复用波次门面 SubmitPick；确认建单走 ConfirmPick。
 */
export const wmsPickTaskApi = {
	...createCrudApi('/api/wmsPickTask'),
	/** 逐行/整单提交拣货：回写实拣数量并把拣满的明细置「已完成」 */
	submitPick: (data: any) => request.post('/api/wmsWave/submitPick', data),
	/** 确认拣货完成 → 按「一拣货任务一单」生成复核包装单 */
	confirm: (id: number) => request.post('/api/wmsWave/confirmPick', null, { params: { id } }),
};

/** 复核包装单 */
export const wmsRecheckOrderApi = {
	...createCrudApi('/api/wmsRecheckOrder'),
	assign: (data: any) => request.post('/api/wmsRecheckOrder/assign', data),
	start: (id: number) => request.post('/api/wmsRecheckOrder/start', null, { params: { id } }),
	/** 录入打包信息 */
	savePackage: (data: any) => request.post('/api/wmsRecheckOrder/savePackage', data),
	/** 录入单条明细的复核数量（复核中手工核对） */
	saveRecheckQty: (data: any) => request.post('/api/wmsRecheckOrder/saveRecheckQty', data),
	/** 确认正式出库（存在短拣/复核差异时必须传原因，后端同步校验） */
	ship: (id: number, reason?: string) => request.post('/api/wmsRecheckOrder/ship', null, { params: { id, reason } }),
	/** 取消复核（待复核/复核中可用，订单退回拣货中，可重新确认拣货生成复核单） */
	cancel: (data: any) => request.post('/api/wmsRecheckOrder/cancel', data),
};

// ============================================================================
// 4. 库存与盘点
// ============================================================================

/** 库存总台账 */
export const wmsInventoryApi = {
	getPage: (params: WmsPageQuery) => request.get('/api/wmsInventory/page', { params }),
	/** 出库选料分组：数据源为托盘/库位装载明细（非库存台账），按仓库 + 物料规格聚合，不返回批次字段 */
	getSkuGroupPage: (params: WmsPageQuery) => request.get('/api/wmsInventory/skuGroupPage', { params }),
	/** 库存汇总 */
	getSummary: (warehouseId?: number) => request.get('/api/wmsInventory/summary', { params: { warehouseId } }),
	/** 某条库存的变动历史（台账行内「流水」按钮，不分页） */
	getHistoryByInventory: (inventoryId: number) => request.get('/api/wmsInventory/historyByInventory', { params: { inventoryId } }),
	/** 刷新统计当前总库存：按 SUM(Quantity - LockedQuantity) 覆盖重算 Qty（不动 FrozenQty），warehouseId 不传=全部仓库 */
	refreshTotal: (warehouseId?: number) => request.post('/api/wmsInventory/refreshTotal', null, { params: { warehouseId } }),
};

/** 库存流水（独立只读模块，对应后端 WmsInventoryHistoryService；全量流水分页查询已从 wmsInventoryApi 迁到此处） */
export const wmsInventoryHistoryApi = {
	/** 分页查询（类型/方向/操作库位/物料/单号/关键字 + 操作时间范围筛选） */
	getPage: (params: WmsPageQuery) => request.get('/api/wmsInventoryHistory/page', { params }),
};

/**
 * 库存序列号台账（对应后端 WmsInventorySnService）
 * 入库收货时由 SN 物料逐件登记（未录入则按编码规则 SN_NO 自动生成）；本模块负责查询、取号与手工出库核销。
 * 注意：核销只改 SN 状态，不扣库存（库存扣减在出库审核/复核链路）。
 */
export const wmsInventorySnApi = {
	/** 分页查询（仓库/物料/批次/序列号/状态 + 关键字） */
	getPage: (params: WmsPageQuery) => request.get('/api/wmsInventorySn/page', { params }),
	/** 自动生成序列号：按编码规则 SN_NO 连续取号，返回生成的序列号数组（收货补号/批量取号） */
	generateCodes: (data: any) => request.post('/api/wmsInventorySn/generateCodes', data),
	/** 手工出库核销：ids 必须全部为在库 SN，可选出库单号/备注 */
	writeOff: (data: any) => request.post('/api/wmsInventorySn/writeOff', data),
};

/** 库存操作单（移库/冻结/解冻/损益） */
export const wmsMovementApi = {
	...createCrudApi('/api/wmsMovement'),
	/** 台账快捷操作：冻结/解冻（台账页已去掉「移库」入口，整托移库走移库订单页） */
	quickAction: (data: any) => request.post('/api/wmsMovement/quickAction', data),
	/**
	 * 审核移库单：待审核 → 生成移库设备任务（状态待执行），单据转「待执行」。
	 * 审核本身不改库存，设备任务完成后才搬货并回写单据为已完成。
	 */
	audit: (id: number) => request.post('/api/wmsMovement/audit', null, { params: { id } }),
};

/** 盘点单 */
export const wmsCheckOrderApi = {
	...createCrudApi('/api/wmsCheckOrder'),
	start: (id: number) => request.post('/api/wmsCheckOrder/start', null, { params: { id } }),
	/** 录入实盘数（支持分批；detailId=0 的行表示在该托盘上新增物料盘盈） */
	inputRealQty: (data: any) => request.post('/api/wmsCheckOrder/inputRealQty', data),
	/** 差异入账：盘盈/盘亏写回库存 */
	finish: (id: number) => request.post('/api/wmsCheckOrder/finish', null, { params: { id } }),
	/** 完成盘点：不录实盘也能结束，跳过差异入账（库存不调整） */
	complete: (id: number) => request.post('/api/wmsCheckOrder/complete', null, { params: { id } }),
	cancel: (data: any) => request.post('/api/wmsCheckOrder/cancel', data),
	/** 库位看板快捷盘点：一次调用完成建单→录实盘→差异入账，返回已完成的盘点单 */
	boardCheck: (data: any) => request.post('/api/wmsCheckOrder/boardCheck', data),
};

// ============================================================================
// 5. 工作台
// ============================================================================

/** 工作台 */
export const wmsWorkbenchApi = {
	/** 概览：待办 + 今日出入库 + 库存概况 */
	getOverview: (warehouseId?: number) => request.get('/api/wmsWorkbench/overview', { params: { warehouseId } }),
	/** 图表：月度每日出入库 / 库存状态占比 / 月度上架拣货 / 作业类型频次 */
	getCharts: (warehouseId?: number) => request.get('/api/wmsWorkbench/charts', { params: { warehouseId } }),
	/** 最近单据：type = inbound | outbound | history */
	getRecent: (params: any) => request.get('/api/wmsWorkbench/recent', { params }),
	/** 待处理业务单据：入库预约/出库预约/质检单/出库订单，口径与概览待办计数一致 */
	getTodo: (params: any) => request.get('/api/wmsWorkbench/todo', { params }),
};

// ============================================================================
// 6. 统一任务中心（后端 Service/Common/WmsTask/WmsTaskService，wms_task）
//    拣货/上架/移库三类任务合并后的新载体：orderType 5入库任务/6出库任务/7移库任务
// ============================================================================

/** 出库波次策略配置（wms_wave_strategy_config） */
export const wmsWaveStrategyConfigApi = {
	...createCrudApi('/api/wmsWaveStrategyConfig'),
	/** 独立波次规则下拉（与后端策略注册表同源） */
	ruleOptions: () => request.get('/api/wmsWaveStrategyConfig/ruleOptions'),
	/** 自动波次平台参数开关：查询当前 true/false */
	getAutoSwitch: () => request.get('/api/wmsWaveStrategyConfig/autoSwitch'),
	/** 自动波次平台参数开关：写入出库波次自动处理/自动下发 */
	setAutoSwitch: (data: { autoEnabled: boolean; autoIssueEnabled: boolean }) =>
		request.post('/api/wmsWaveStrategyConfig/setAutoSwitch', data),
};

/** 统一任务（wms_task） */
export const wmsTaskApi = {
	...createCrudApi('/api/wmsTask'),
	/** 下发任务：待定/待处理/重新执行 → 执行中 */
	start: (id: number) => request.post('/api/wmsTask/start', null, { params: { id } }),
	/** 下发弹框预检：托盘/物料/双深前置任务判断 */
	preflightStart: (id: number) => request.get('/api/wmsTaskDispatch/startPreflight', { params: { id } }),
	/** 下发弹框确认：可携带最终托盘编码 */
	startDispatch: (data: any) => request.post('/api/wmsTaskDispatch/start', data),
	/** 创建入库前置托盘出库/移库任务 */
	clearPalletForInbound: (data: any) => request.post('/api/wmsTaskDispatch/clearPalletForInbound', data),
	/** 设备回报完成：执行中 → 设备操作已完成（不改库存账，3D 模拟硬件操作用） */
	deviceCallback: (id: number, success = true, reason = '') =>
		request.post('/api/wmsTask/deviceCallback', null, { params: { id, success, reason } }),
	/** 完成任务：执行中/设备已完成 → 回调执行完（统一结算入账） */
	finish: (id: number) => request.post('/api/wmsTask/finish', null, { params: { id } }),
	/** 任务失败：执行中/设备已完成 → 操作失败待处理（reason 必填） */
	fail: (id: number, reason: string) => request.post('/api/wmsTask/fail', null, { params: { id, reason } }),
	/** 重新执行：失败 → 重新执行（再 start 进入执行中） */
	retry: (id: number) => request.post('/api/wmsTask/retry', null, { params: { id } }),
};
