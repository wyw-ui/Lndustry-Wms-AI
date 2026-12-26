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

export const INBOUND_LINE = { x0: -31.2, x1: -8.65, z: INBOUND_Z, top: LINE_TOP } as const;
export const OUTBOUND_LINE = { x0: -31.2, x1: -8.65, z: OUTBOUND_Z, top: LINE_TOP } as const;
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
	doorEastZ: [9.88, 11.52] as [number, number], // 东侧纸箱皮带入口（两侧各留 0.12 间隙，避免围栏柱嵌边梁）
	beltZ: 10.7,
	beltX0: -13.6, // 纸箱线上料端（东）
	beltX1: -24.9, // 纸箱线末端（机械手抓取位附近）
	beltTop: 0.86,
	pickX: -24.65, // 机械手抓箱点
	palmX: -28.4, // 空托盘库（码垛单元西北角可达区，距机器人底座 2.69 m）
	palmZ: 7.6,
	layers: 2,
	perLayer: 4,
	carton: [0.7, 0.5, 0.54] as [number, number, number],
	layerPitch: 0.51,
} as const;

export const INSPECTION = { dwellSeconds: 1.5 };

export const STAGING = {
	xs: [17.6, 22.0, 26.4],
	zs: [10.9, 15.1],
	padZ: 17.4, // AGV 卸货接驳位中心 Z（紧贴暂存位南缘，北缘 18.2 不压 AGV 主通道带内缘 18.2）
	padW: 2.0,
	padD: 1.6,
};

/** 纸箱来料位（AGV 取整托）：位于纸箱供料线东侧延长线的独立纸箱专线上，停靠点（x, agvZ）在专线北侧直道 */
export const CARTON_SUPPLY = { x: 4.0, z: 10.95, agvZ: 13.0, padW: 2.0, padD: 1.6 } as const;
/** 纸箱上料接驳位（AGV 卸整托）：紧邻纸箱供料线上料端（东端）东侧，停靠点（x, agvZ）在专线北侧直道上 */
export const CARTON_FEED_DOCK = { x: -11.3, z: 10.95, agvZ: 13.0, padW: 1.9, padD: 1.6 } as const;

/** 纸箱拆托桁架几何：横梁导轨与落料点（落料点对齐纸箱供料皮带东端上表面） */
export const CARTON_FEED_SPAWN_S = 0.12; // 新纸箱在供料线上的投放点（自东端滚筒起算的皮带行程，米）
export const GANTRY = {
	beamZ: 10.85, // 横梁导轨中心 Z
	railY: 1.63, // 导轨中心高度（高于端罩顶板，导轨从罩顶上方通过）
	baseY: 1.75, // 横梁中心高度（= railY + 0.12）
	restX: CARTON_FEED_DOCK.x - 0.39, // 待机位（接驳位西列上方）
	dropX: ROBOT.beltX0 - CARTON_FEED_SPAWN_S, // 落料位（皮带东端投放点正上方）
	padRelZ: CARTON_FEED_DOCK.z - 10.85, // 接驳位中心相对横梁的 Z 偏移
	beltRelZ: ROBOT.beltZ - 10.85, // 皮带头中心相对横梁的 Z 偏移
	upperDip: -0.03, // 上层纸箱吸取下探量（吸盘底贴箱顶）
	lowerDip: -0.54, // 下层纸箱吸取下探量
	carryLift: 0.84, // 搬运高度（纸箱底面越过端罩顶板）
	dropLift: 0.145, // 落料高度（纸箱底面正好落在皮带面 0.86）
	duration: 2.2, // 单只纸箱“取→搬→放→回”周期（秒）
} as const;

export const AGV = {
	dockX: -32.4, // AGV 装卸停靠点（出库线西端外侧）
	dockZ: OUTBOUND_Z,
	inPickZ: INBOUND_SUPPLY.z, // 入库来料位停靠 Z（西侧通道）
	inDockZ: INBOUND_Z, // 入库接驳卸货停靠 Z（入库线西端头外侧）
	laneCartonZ: CARTON_FEED_DOCK.agvZ, // 纸箱配送直道（经过纸箱上料接驳位）
	laneOutZ: 19.45, // 主通道（重载去暂存）：紧贴接驳位南缘，直接驶过暂存区前沿
	laneBackZ: 22.45, // 返回通道（空载回装卸位）
	returnX: -34.25, // 西侧北向返回通道（距西墙柱面 0.11 m，路线带不再越墙）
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
	[-26.5, 19.45],
	[-24.0, 19.45],
	[-16.0, 19.45],
	[-4.0, 19.45],
	[8.0, 19.45],
	[17.6, 19.45],
	[26.0, 19.45],
	[29.0, 19.45],
	// 东端掉头（位于装车口前）→ 返回通道西行
	[30.7, 19.45],
	[31.45, 19.65],
	[32.0, 20.2],
	[32.2, 20.95],
	[32.0, 21.7],
	[31.45, 22.25],
	[30.7, 22.45],
	[28.0, 22.45],
	[26.0, 22.45],
	[14.0, 22.45],
	[0.0, 22.45],
	[-14.0, 22.45],
	[-24.0, 22.45],
	// 西端掉头 → 沿 x=-34.25 北上回装卸位
	[-31.0, 22.45],
	[-32.9, 21.95],
	[-33.85, 20.75],
	[-34.25, 19.0],
	[-34.25, 14.0],
	[-34.25, 8.0],
	[-34.25, 0.0],
	[-34.25, -3.8],
	[-33.95, -5.5],
	[-33.3, -6.45],
	[-32.75, -6.05],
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
