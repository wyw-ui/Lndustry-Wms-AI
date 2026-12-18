// 数字孪生工艺布局常量：与真实立库快照 (twinRacks.computeRackLayout) 对齐的联动产线坐标。
// 物料流：纸箱皮带线 → 机械手码垛 → 入库滚筒线 → 检验台 → 入库站台 → 堆垛机入库 → 堆垛机出库
//        → 出库站台 → 出库滚筒线 → AGV 装卸位 → AGV 环线 → 出库暂存接驳位；
//        AGV 入库配送：入库来料位取整托 → 入库线西端头落线 → 入库滚筒线 → 检验台 → 入库站台 → 堆垛机入库；
//        AGV 纸箱配送（独立专线环线，不并入主环线）：纸箱来料位取整托 → 纸箱上料接驳位（拆托上料）→ 纸箱供料线 → 机械手码垛。
// 立库快照布局：巷道中线 z=0，两排货架 z∈[±2.0, ±5.85]，货架 x∈[-2.8, 11.6]，堆垛机原点 x≈-6.05。

export const LINE_TOP = 0.92; // 滚筒输送面高度
export const STACKER_CARRY_Y = 0.18; // 堆垛机载货台原点 → 托盘底面高度（stage1.y 0.02 + carry.y 0.16）
export const STATION_X = -7.0; // 入库/出库站台（堆垛机取放货位）中心 X，位于货架西端
export const INBOUND_Z = 5.2; // 入库线 / 入库站台中心 Z（+Z 侧）
export const OUTBOUND_Z = -5.2; // 出库线 / 出库站台中心 Z（-Z 侧）
export const CONVEYOR_HALF_W = 0.95; // 滚筒输送线半宽
export const STATION_PLATE_W = 2.9; // 站台移载台尺寸
export const STATION_PLATE_D = 2.3;

export const INBOUND_LINE = { x0: -31.2, x1: -8.5, z: INBOUND_Z, top: LINE_TOP } as const;
export const OUTBOUND_LINE = { x0: -31.2, x1: -8.5, z: OUTBOUND_Z, top: LINE_TOP } as const;
export const INBOUND_LAND_X = -30.3; // AGV 整托落线位（入库线西端头线心，托盘整只落在滚筒上）
export const INBOUND_SUPPLY = { x: -30.2, z: 0.9 } as const; // 入库来料位（AGV 取整托上料，西侧 AGV 通道东侧空地）
export const INSPECT_X = -17.6; // 检验台安装位置（入库线上）

export const ROBOT = {
	baseX: -25.8,
	baseZ: 8.3,
	stationX: -25.8, // 码垛工位（入库线西端）
	stationZ: INBOUND_Z,
	cell: { minX: -29.6, maxX: -22.0, minZ: 6.35, maxZ: 13.6 }, // 安全围栏范围
	doorNorth: [-27.3, -24.3] as [number, number], // 北侧托盘交接口（围栏缺口）
	doorEastZ: [10.0, 11.4] as [number, number], // 东侧纸箱皮带入口
	beltZ: 10.7,
	beltX0: -13.6, // 纸箱线上料端（东）
	beltX1: -24.9, // 纸箱线末端（机械手抓取位附近）
	beltTop: 0.86,
	pickX: -24.65, // 机械手抓箱点
	palmX: -26.2, // 空托盘库（码垛单元南侧，跨入库线弧线补托）
	palmZ: 2.5,
	layers: 2,
	perLayer: 4,
	carton: [0.7, 0.5, 0.54] as [number, number, number],
	layerPitch: 0.51,
} as const;

export const INSPECTION = { dwellSeconds: 1.3 };

export const STAGING = {
	xs: [17.6, 22.0, 26.4],
	zs: [10.9, 15.1],
	padZ: 17.7, // AGV 卸货接驳位中心 Z（紧贴暂存位南缘，南侧搭接 AGV 主通道）
	padW: 2.0,
	padD: 1.8,
};

/** 纸箱来料位（AGV 取整托）：位于纸箱供料线东侧延长线的独立纸箱专线上，停靠点（x, agvZ）在专线北侧直道 */
export const CARTON_SUPPLY = { x: 4.0, z: 10.95, agvZ: 13.0, padW: 2.0, padD: 1.8 } as const;
/** 纸箱上料接驳位（AGV 卸整托）：紧邻纸箱供料线上料端（东端）东侧，停靠点（x, agvZ）在专线北侧直道上 */
export const CARTON_FEED_DOCK = { x: -11.3, z: 10.95, agvZ: 13.0, padW: 1.9, padD: 1.7 } as const;

export const AGV = {
	dockX: -32.4, // AGV 装卸停靠点（出库线西端外侧）
	dockZ: OUTBOUND_Z,
	inPickZ: INBOUND_SUPPLY.z, // 入库来料位停靠 Z（西侧通道）
	inDockZ: INBOUND_Z, // 入库接驳卸货停靠 Z（入库线西端头外侧）
	laneCartonZ: CARTON_FEED_DOCK.agvZ, // 纸箱配送直道（经过纸箱上料接驳位）
	laneOutZ: 19.35, // 主通道（重载去暂存）：紧贴接驳位南缘，直接驶过暂存区前沿
	laneBackZ: 22.35, // 返回通道（空载回装卸位）
	returnX: -35.0, // 西侧北向返回通道
	speed: 2.6,
	bayCount: 3,
} as const;

/** AGV 主环线控制点（沿行驶方向闭合；x, z）：装卸位 → 西侧通道南下 → 转向东进主通道（贴暂存接驳位）→ 东端掉头 → 返回通道西行 → 西端掉头回装卸位 */
export const AGV_LOOP_POINTS: Array<[number, number]> = [
	// 出库线西端装卸位（环线起点）→ 西侧通道南下 → 转向东进主通道（贴暂存接驳位）
	[-32.4, -5.2],
	[-32.4, 0.5],
	[-32.4, 8.0],
	[-32.4, 13.2],
	[-32.2, 15.9],
	[-31.2, 18.0],
	[-29.3, 19.05],
	[-26.5, 19.35],
	[-24.0, 19.35],
	[-16.0, 19.35],
	[-4.0, 19.35],
	[8.0, 19.35],
	[17.6, 19.35],
	[26.0, 19.35],
	[29.0, 19.35],
	// 东端掉头（位于装车口前）→ 返回通道西行
	[30.7, 19.35],
	[31.45, 19.55],
	[32.0, 20.1],
	[32.2, 20.85],
	[32.0, 21.6],
	[31.45, 22.15],
	[30.7, 22.35],
	[28.0, 22.35],
	[26.0, 22.35],
	[14.0, 22.35],
	[0.0, 22.35],
	[-14.0, 22.35],
	[-24.0, 22.35],
	// 西端掉头 → 沿 x=-35 北上回装卸位
	[-31.0, 22.35],
	[-33.0, 21.81],
	[-34.46, 20.35],
	[-35.0, 18.35],
	[-35.0, 14.0],
	[-35.0, 8.0],
	[-35.0, 0.0],
	[-35.0, -3.8],
	[-34.5, -5.7],
	[-33.6, -6.6],
	[-32.8, -6.2],
];

/** 纸箱配送专线控制点（独立小环线，沿行驶方向闭合；x, z）：纸箱来料位停靠点 → 西行至纸箱上料接驳位 → 西端掉头 → 南侧返回道东行 → 东端掉头回纸箱来料位 */
export const AGV_CARTON_LOOP_POINTS: Array<[number, number]> = [
	[4.0, 13.0], // 纸箱来料位停靠点（与接驳位同侧，自东侧来料）
	[1.0, 13.0],
	[-3.0, 13.0],
	[-7.0, 13.0],
	[-11.3, 13.0], // 纸箱上料接驳位停靠点
	[-13.0, 13.0],
	// 西端掉头（半径 1.4m）
	[-13.99, 13.41],
	[-14.4, 14.4],
	[-13.99, 15.39],
	[-13.0, 15.8],
	// 南侧返回道东行
	[-10.0, 15.8],
	[-6.0, 15.8],
	[-2.0, 15.8],
	[2.0, 15.8],
	[6.0, 15.8],
	// 东端掉头（半径 1.4m）回纸箱来料位
	[6.99, 15.39],
	[7.4, 14.4],
	[6.99, 13.41],
	[6.0, 13.0],
];
