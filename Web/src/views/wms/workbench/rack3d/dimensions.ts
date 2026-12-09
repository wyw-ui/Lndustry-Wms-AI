// ============================================================================
// 立体库 3D 演示：统一尺寸基准（threeScene.ts 与 instanceLayers.ts 共用）
//
// 【统一放大比例】SCALE 是唯一放大开关：改这一个数即可整体等比放大整个场景。
//   实现方式：RackScene 的根节点 root.scale.setScalar(SCALE)，所有几何体、实例矩阵、
//   堆垛机、零点区、文字牌、地面网格都挂在 root 下，局部坐标与局部尺寸自动跟随，
//   不需要把每个硬编码细节值都乘一遍；只有相机、雾、灯光距离、控制器约束这类
//   「世界空间参数」在 threeScene.ts 里显式乘 SCALE。
//
// 【基准派生】下列常量保持 SCALE=1 时的局部世界单位，由 6 个基准量 + 一组比例派生，
//   两个渲染文件不再各自维护一套固定数值，也不再靠注释约定「保持一致」。
//   新增几何体请挂在 root 下，即可自动获得统一缩放能力。
// ============================================================================

/** 统一放大比例：1=原始尺寸，2=整体放大一倍；改这里即可缩放整个立体库场景 */
export const SCALE = 1.5;

/** 库位格子的外框尺寸（局部世界单位，随 root 统一缩放） */
export interface CellBoxSize {
	w: number;
	h: number;
	d: number;
}

/** 基准量：只有这 6 个是有量纲的独立值，其余全部按比例派生 */
const BASE = {
	cellW: 2.4, // 列间距
	cellH: 1.8, // 层高
	depthGap: 2.2, // 前位 → 深位的间距
	aisleHalf: 2.8, // 排中心到共用巷道中心的距离（巷道净宽约 3.9）
	rackFace: 0.85, // 货架立柱面到格子中心的距离
	baseY: 0.7, // 底层库位离地高度
} as const;

/** 派生比例：分子是原硬编码值，分母是对应基准，保证 SCALE=1 时数值完全等价 */
const RATIO = {
	cellW: 0.86, // 格子宽 / 列间距（原 CELL_W * 0.86）
	cellH: 0.72, // 格子高 / 层高（原 CELL_H * 0.72）
	cellD: 1.7 / 2.2, // 格子深 / 深位间距（原硬编码 1.7）
	palletW: 1.78 / (2.4 * 0.86), // 默认托盘宽 / 格子宽：塞满格子最贴合现场观感（≈0.86）
	palletD: 1.52 / 1.7, // 默认托盘深 / 格子深：同上（≈0.89）
	maxW: 1.92 / (2.4 * 0.86), // 容器宽上限 / 格子宽（真实尺寸货箱不受默认托盘缩小影响）
	maxD: 1.52 / 1.7, // 容器深上限 / 格子深：与 palletD 解耦，避免缩小默认托盘时压缩真实尺寸货箱
	palletDrop: 0.36, // 托盘落位下沉 / 层高
	topMargin: 0.7, // 货架顶部余量 / 层高
} as const;

// ===== 场景布局（threeScene.ts 使用） =====

export const CELL_W = BASE.cellW;
export const CELL_H = BASE.cellH;
export const DEPTH_GAP = BASE.depthGap;
export const AISLE_HALF = BASE.aisleHalf;
export const RACK_FACE_OFFSET = BASE.rackFace;
export const BASE_Y = BASE.baseY;
/** 托盘相对格子中心的下沉量：横梁高度、托盘落位、动画载货台共用同一口径 */
export const PALLET_DROP = CELL_H * RATIO.palletDrop;
/** 货架顶部余量：货架与导轨高度共用 */
export const TOP_MARGIN = CELL_H * RATIO.topMargin;

export const ZERO_X = -4; // 零点/出入库口 X（缓存位/站台）
export const HOME_X = ZERO_X - 2.05; // 堆垛机默认待机位
export const COL_BLOCK_GAP = 1.2; // 不同 ColNo 区块沿货架长度方向的间距（原 4，区块断开太远；收紧到 1.2 更接近连续排布）
export const CACHE_ID = -999999; // 缓存位托盘在实例层的固定槽位 Id
export const LABEL_LIMIT = 300; // 超过该库位数只给有托盘/有任务的库位挂名称牌

/** 库位格子：跨 threeScene.ts / instanceLayers.ts 共用的唯一尺寸来源 */
export const CELL_BOX: CellBoxSize = {
	w: CELL_W * RATIO.cellW,
	h: CELL_H * RATIO.cellH,
	d: DEPTH_GAP * RATIO.cellD,
};

// ===== 容器外观（instanceLayers.ts 使用） =====

/**
 * 真实 mm → 局部世界单位。容器主数据的真实尺寸走 MM_SCALE 换算，
 * 缺尺寸时才回退到下面的默认托盘；两者都随 root 统一缩放。
 */
export const MM_SCALE = 0.0015;
/**
 * 缺尺寸时的默认托盘 footprint：贴近格子尺寸、塞满库位（现场观感最真实，用户确认口径）。
 * 真实尺寸容器不受此值影响（见 lookOf 的 MM_SCALE 分支）。
 */
export const PALLET_W = CELL_BOX.w * RATIO.palletW;
export const PALLET_D = CELL_BOX.d * RATIO.palletD;
/** 容器尺寸上限：由格子尺寸派生（「不超过库位格子，避免穿模」），保持既有口径不变 */
export const MAX_W = CELL_BOX.w * RATIO.maxW;
export const MAX_D = CELL_BOX.d * RATIO.maxD;
