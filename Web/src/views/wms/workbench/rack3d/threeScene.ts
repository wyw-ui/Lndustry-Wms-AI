// ============================================================================
// 立体库 three.js 场景：只负责建模 / 渲染 / 动画 / 点击拾取 / 视角切换，不碰业务接口。
// 页面（index.vue）只做数据编排与按钮动作。
//
// 【性能口径（重要）】
//   · 库位格子、托盘、货箱、货架立柱/横梁、导轨、输送机滚筒全部使用 InstancedMesh：
//     上千个库位/货箱也只有个位数 Draw Call，避免「每个箱子一个 Mesh」拖垮帧率。
//   · 实例矩阵由数据驱动：后端快照（Vue ref）→ render() 铺一次矩阵；
//     任务动画只改被搬运托盘的实例矩阵，逐帧 O(1) 更新，不重建对象。
//
// 【拾取口径】Raycaster 命中 InstancedMesh 后，用 instanceId + userData.cellIds/cellCodes
//   换回库位 Id 与库位码，交给页面弹出库位详情。
//
// 坐标口径：X=列号，Y=层号，Z=排中心 + 前后深位（depthNo=2 更远离共用巷道）。
// 布局口径：按数据库配置的堆垛机分组（stackerDeviceId）；同一台堆垛机服务 1~2 排货架，
//   两排背靠背成一组，中间留一条共用巷道；只绑定单侧巷道时仍保留设备并单侧作业。
// 关联排号：后端已经把「关联排号的隔壁巷道」（没有显式配置时自动配相邻排）挂到同一台堆垛机，
//   前端按组并排即可左右操作。
// 未绑定堆垛机的巷道仍会下发：照常画货架/库位，只是不画堆垛机、轨道、零点与输送机。
//
// 【左右顺序】Z 轴与屏幕左右的关系（透视/正视/巷道视角一致）：
//   +Z = 屏幕右侧，-Z = 屏幕左侧。默认「第 1 排（自身绑定堆垛机的那排）在右」，
//   即：关联排(-Z 左) ｜ 共用轨道/堆垛机(Z=0) ｜ 货架1(+Z 右)。
//   底部「货架左右」按钮可整体镜像成 货架1 ｜ 轨道 ｜ 货架2，轨道始终在两组库位中间。
// ============================================================================
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { RectAreaLightUniformsLib } from 'three/examples/jsm/lights/RectAreaLightUniformsLib.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { SSAOPass } from 'three/examples/jsm/postprocessing/SSAOPass.js';
import { SMAAPass } from 'three/examples/jsm/postprocessing/SMAAPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import {
	CellInstances,
	PalletInstances,
	buildBoxEdges,
	createEpoxyTexture,
	createBrushedMetalTexture,
	createGalvanizedTexture,
	createWoodTexture,
	createCorrugatedTexture,
	createScratchNormalTexture,
	createHazardStripeTexture,
	createIndustrialSignTexture,
} from './instanceLayers';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import type { CellInstance, PalletStyle } from './instanceLayers';
import type { Board3DAisle, Board3DCell, Board3DState, Board3DTask } from './types';
// 尺寸口径统一由 dimensions.ts 派生，SCALE 为整体放大的唯一开关
import {
	SCALE, CELL_W, CELL_H, DEPTH_GAP, AISLE_HALF, ZERO_X, HOME_X, CACHE_ID,
	RACK_FACE_OFFSET, COL_BLOCK_GAP, CELL_BOX, LABEL_LIMIT,
	BASE_Y, PALLET_DROP, TOP_MARGIN,
} from './dimensions';

/**
 * 出入库接驳输送线几何（buildStationComponents 与堆垛机动画共用同一口径）：
 * 输送线中心在巷道端头外侧、堆垛机沿轨道走到此 X 后货叉侧伸到 ±Z 的输送线上交接托盘。
 */
const DOCK_X_OFFSET = -4.6; // 接驳 X 相对 ZERO_X 的偏移（输送线中心）
const DOCK_Z_OFFSET = 3.9; // 两条输送线相对巷道中心的 Z 偏移
// 货叉臂中心 = DOCK_CARRIAGE_Y + fork.y(0.16)；滚筒顶 0.615、臂半厚 0.035：
// 取 DOCK_CARRIAGE_Y=0.5 → 臂中心 0.66、臂底 0.625，刚好在滚筒顶之上不穿模。
// 托盘底 = 货叉世界 y + 0.06 = 0.72；落货时落到 0.63（滚筒顶+0.015），落下 0.09 有真实放置感。
const DOCK_PALLET_Y = 0.63; // 托盘落在滚筒顶的高度
const DOCK_CARRIAGE_Y = 0.5; // 接驳时载货台高度：货叉臂高于滚筒顶，不插进滚筒

/** 视角预设：透视 / 正视 / 俯视 / 巷道 */
export type ViewMode = 'persp' | 'front' | 'top' | 'aisle';

/** 点击回调：库位 + 画布内坐标（页面用来把详情卡定位到点击处） */
export type CellClickHandler = (cell: Board3DCell, point: { x: number; y: number }) => void;

/** 动作阶段回调：阶段文案 + 进度百分比（页面底部进度条使用） */
export type StageHandler = (label: string, percent: number) => void;

interface Stacker {
	group: THREE.Group; // 整机（水平行走）
	carriage: THREE.Group; // 载货台（升降）+ 货叉
	fork: THREE.Group; // 伸缩货叉（前后深位）
	home: THREE.Vector3; // 零点待机位置
	cache: THREE.Vector3; // 缓存位（零点站台）位置：不同列号区块会整体平移
}

interface Tween {
	obj: THREE.Object3D;
	from: THREE.Vector3;
	to: THREE.Vector3;
	start: number;
	duration: number;
	resolve: () => void;
}

interface CamTween {
	fromPos: THREE.Vector3;
	toPos: THREE.Vector3;
	fromTarget: THREE.Vector3;
	toTarget: THREE.Vector3;
	start: number;
	duration: number;
}

/** 一次构建里共享的几何体/材质（重建场景时随根节点一起释放） */
interface SceneKit {
	unitBox: THREE.BoxGeometry;
	/** 圆角立方体：块状构件用真实倒角；细长立柱/横梁靠法线贴图模拟边缘高光 */
	roundedBox: RoundedBoxGeometry;
	rollerGeo: THREE.CylinderGeometry;
	uprightMat: THREE.MeshStandardMaterial;
	beamMat: THREE.MeshStandardMaterial;
	railMat: THREE.MeshStandardMaterial;
	zeroMat: THREE.MeshStandardMaterial;
	conveyorMat: THREE.MeshStandardMaterial;
	rollerMat: THREE.MeshStandardMaterial;
	postMat: THREE.MeshStandardMaterial;
	/** 立柱底座法兰 / 斜撑：比立柱更深的镀锌钢，补足货架节点细节 */
	flangeMat: THREE.MeshStandardMaterial;
	braceMat: THREE.MeshStandardMaterial;
	mastMat: THREE.MeshStandardMaterial;
	baseMat: THREE.MeshStandardMaterial;
	carriageMat: THREE.MeshStandardMaterial;
	forkMat: THREE.MeshStandardMaterial;
	darkMat: THREE.MeshStandardMaterial;
	hazardMat: THREE.MeshStandardMaterial;
	beaconMat: THREE.MeshStandardMaterial;
	/** 钢轨下的混凝土轨枕：让双轨看起来铺装在地面上而不是悬空的细线 */
	sleeperMat: THREE.MeshStandardMaterial;
	/** 巷道顶部滑触线供电槽与铜条：真实堆垛机靠它取电 */
	buswayMat: THREE.MeshStandardMaterial;
	busbarMat: THREE.MeshStandardMaterial;
	/** 巷道端头缓冲器 / 急停箱 */
	emergencyMat: THREE.MeshStandardMaterial;
	/** 塑料周转箱：Physical 材质 + clearcoat，跟瓦楞纸箱区分开 */
	plasticMat: THREE.MeshPhysicalMaterial;
	/** 冷光条：不参与光照，暗场里也能勾出堆垛机轮廓 */
	glowMat: THREE.MeshBasicMaterial;
}

export class RackScene {
	private scene = new THREE.Scene();
	private camera!: THREE.PerspectiveCamera;
	private renderer!: THREE.WebGLRenderer;
	private controls!: OrbitControls;
	private composer!: EffectComposer;
	private ssaoPass!: SSAOPass;
	private bloomPass!: UnrealBloomPass;
	private smaaPass!: SMAAPass;
	private outputPass!: OutputPass;
	private mainLight!: THREE.DirectionalLight;
	/** 程序化天空穹顶与 PMREM 环境贴图（场景级资源，dispose 时统一释放） */
	private sky!: THREE.Mesh;
	private envTexture!: THREE.Texture;
	private raycaster = new THREE.Raycaster();
	private pointer = new THREE.Vector2();
	private observer!: ResizeObserver;
	private frame = 0;
	private tween: Tween | null = null;
	private camTween: CamTween | null = null;
	private root = new THREE.Group();

	private aisles: Board3DAisle[] = [];
	/** 排 Id → 货架中心 Z（两排围绕 0 对称，中间留出共用巷道） */
	private rowZById = new Map<number, number>();
	/** 排 Id → X 偏移（ColNo 差异：同仓库不同列号区块沿货架长度方向错开） */
	private rowXById = new Map<number, number>();
	/** 排 Id → 深位方向（+1 向 +Z 加宽，-1 向 -Z 加宽）；前位永远靠巷道 */
	private deepSignById = new Map<number, number>();
	/** 排 Id → 巷道方向（指向该排所属的共用巷道） */
	private aisleSignById = new Map<number, number>();
	/** 共用堆垛机：按 stackerDeviceId 分组的巷道共享一台，放在两排中间的巷道里 */
	private stackers = new Map<number, Stacker>();
	/** 排 Id → 共用堆垛机（同一台设备服务左右两排货架） */
	private stackerByAisle = new Map<number, Stacker>();
	/** 按堆垛机设备分组的巷道：每组 1~2 排（自己 + 关联排号找到的隔壁巷道） */
	private stackerGroups: Board3DAisle[][] = [];
	/** 每组堆垛机所在巷道的中心 Z（与 stackerGroups 一一对应） */
	private stackerCenters: number[] = [];
	/** 每组在 X 方向的整体偏移（取组内第 1 排的 ColNo 偏移） */
	private groupX: number[] = [];
	/** 每组沿 Z 方向的半宽（按该组最大深度计算，用于组间不重叠与相机跨度） */
	private groupHalfWidths: number[] = [];
	private cells = new Map<number, Board3DCell>();
	private cellLayer: CellInstances | null = null;
	private palletLayer: PalletInstances | null = null;
	/** 第 1 排（自身绑定设备的巷道）默认放在右侧（+Z）；false 时左右互换（第 1 排在左） */
	private rowFirstRight = true;
	/** 最近一次渲染的快照：左右排序切换时用它按新布局重建，不重新拉数据 */
	private lastState: Board3DState | null = null;
	/** 库位名称牌（Sprite 始终朝向相机） */
	private labelGroup = new THREE.Group();
	private labelsVisible = true;
	/** 正在跟随货叉移动的托盘实例 Id 与货叉 */
	private carryId: number | null = null;
	private carryFork: THREE.Object3D | null = null;
	/** 正在搬运的托盘装载分档（0空托盘 1/2/3有货）：放货时传给托盘层，避免放下来变成空托盘 */
	private carryLevel = 0;
	/** 正在搬运的容器外观：出库/移库沿用源库位，入库沿用页面查询到的真实容器 */
	private carryStyle: PalletStyle | null = null;
	/** 选中高亮框（只用一个对象，不随库位数量增长） */
	private selection!: THREE.Group;
	/** 场景包围盒中心与跨度，供视角预设使用 */
	private center = new THREE.Vector3(8, 4, 5);
	private span = 24;
	private onCellClick: CellClickHandler;
	/** 动画阶段回调（进度条），由页面注入 */
	private onStage: StageHandler | null = null;
	/** 堆垛机顶部警示灯材质（主循环呼吸闪烁） */
	private beacons: THREE.MeshStandardMaterial[] = [];
	/** 厂房吊灯补光：挂在 scene（非 root）下，坐标需乘 SCALE；重建时先移除避免叠加 */
	/** 厂房级的补光（点光 + 面光），随场景重建移除；面光不投影只提供真实反射 */
	private shellLights: THREE.Light[] = [];
	private elapsed = 0;

	/** 初始化渲染器、相机、灯光、地面与主循环（只做一次）；
	 * onBlankClick：点击空白（未命中任何库位/托盘/货箱）时回调，用于关闭库位详情弹框 */
	constructor(private container: HTMLElement, onCellClick: CellClickHandler, private onBlankClick?: () => void) {
		this.onCellClick = onCellClick;
		this.initRenderer();
		this.initLights();
		this.initPostProcessing();
		// 统一放大比例：全部几何挂在 root 下，一次性缩放即可让货架/托盘/堆垛机/零点区等比跟随
		this.root.scale.setScalar(SCALE);
		this.scene.add(this.root);
		this.selection = this.buildSelectionBox();
		// 选中框单独挂在 scene 下（便于独立控制可见性），需显式同步缩放
		this.selection.scale.setScalar(SCALE);
		this.scene.add(this.selection);
		this.renderer.domElement.addEventListener('pointerdown', this.handlePointerDown);
		this.renderer.domElement.addEventListener('click', this.handleClick);
		this.renderer.domElement.addEventListener('pointermove', this.handlePointerMove);
		this.observer = new ResizeObserver(() => this.resize());
		this.observer.observe(container);
		this.loop();
	}

	/** 按后端快照重建整个立体库（加载/切换仓库时调用）；keepView=true 时不重置相机 */
	render(state: Board3DState, keepView = false): void {
		this.lastState = state;
		this.clearRoot();
		// 排按 排(RowNo)→列(ColNo)→Id 排序，相邻两排共享一台堆垛机
		this.aisles = [...state.aisles].sort(
			(a, b) => (a.rowNo ?? 0) - (b.rowNo ?? 0) || (a.colNo ?? 0) - (b.colNo ?? 0) || a.id - b.id
		);
		this.layoutRows();
		// 只保留有列/层坐标的库位，缺坐标的历史/临时库位不落到货架上
		const cells = state.cells.filter((c) => c.colNo > 0 && c.layerNo > 0);
		this.cells = new Map(cells.map((c) => [c.id, c]));
		this.computeBounds();

		const kit = this.createKit();
		this.buildGround();
		this.buildWarehouseShell(kit);
		this.buildStaticParts(kit);
		this.palletLayer = new PalletInstances(cells.length + 8, CELL_H);
		this.root.add(this.palletLayer.group);
		cells.filter((c) => c.hasPallet).forEach((cell) => {
			const pos = this.cellPalletPos(cell);
			// 装载分档：0=空托盘（只画托盘），1/2/3=有物料（托盘+货箱）；容器类型/尺寸按主数据还原
			this.palletLayer!.upsert(cell.id, pos.x, pos.y, pos.z, cell.hasCargo === false ? 0 : cell.loadLevel, this.cellStyle(cell));
		});
		this.buildCellLayer(cells);
		this.buildCellLabels(cells);
		this.buildStackers(kit);
		this.aisles.forEach((aisle) => this.buildAisleSign(aisle));
		this.buildStationComponents(kit);
		this.selection.visible = false;
		if (!keepView) this.focusCamera();
	}

	/**
	 * 左右排序切换：第 1 排（自身绑定设备的那排）默认在右（+Z），切换后两排左右互换。
	 * 用最近一次快照重建，不重新请求后端；动画进行中忽略，避免模型跳到一半。
	 */
	setRowFirstRight(right: boolean, state?: Board3DState): void {
		if (this.playing || this.rowFirstRight === right) return;
		this.rowFirstRight = right;
		const data = state ?? this.lastState;
		if (data) this.render(data, true);
	}

	/** 当前左右排序（页面初始化时回填开关状态） */
	get isRowFirstRight(): boolean {
		return this.rowFirstRight;
	}

	/**
	 * 播放一条任务的设备动作动画（状态=2 执行中，连贯执行，中途不停顿）：
	 *   入库 = 默认位 → 缓存位叉取托盘 → 行走/升降/伸叉 → 放到目标库位；
	 *   出库 = 默认位 → 到源库位叉取托盘 → 收叉 → 送到缓存位放下；
	 *   移库 = 源位叉取 → 送到目标位放下。
	 * 动作结束不自动回原点：状态=3（设备操作已完成）时由页面调用 returnHome 播放退回动画。
	 *
	 * @param palletLevel 搬运托盘的装载分档：0=空托盘（只画托盘），1/2/3=托盘+货箱。
	 *        入库由页面按“托盘是否有物料”传入；出库/移库未传时按源库位快照判断。
	 * @param style 搬运容器外观（类型/尺寸）；入库由页面查真实容器后传入，其余按源库位快照。
	 */
	async playTask(task: Board3DTask, palletLevel?: number, style?: PalletStyle): Promise<void> {
		const cell = this.findTaskCell(task);
		const stacker = cell && this.stackerByAisle.get(cell.aisleId);
		if (!cell || !stacker || this.playing) return;
		this.playing = true;
		const label = task.optType === 0 ? '入库' : task.optType === 1 ? '出库' : '移库';
		const level = Math.max(0, Math.min(3, Math.round(palletLevel ?? this.taskPalletLevel(task, cell))));
		// 入库用页面查询到的容器外观；出库/移库用源库位快照里的容器外观
		const look = style ?? (task.optType === 0 ? undefined : this.cellStyle(cell));
		try {
			// 上一条任务完成后货叉可能还停在货架里，先收叉再开始新任务
			if (Math.abs(stacker.fork.position.z) > 0.01) await this.retractFork(stacker);
			if (task.optType === 0) {
				// 入库：沿轨道走到入库输送线端头 → 货叉侧伸取托盘 → 搬到目标库位
				this.stage(`${label} · 前往入库输送线取托盘`, 6);
				await this.moveToCache(stacker, -1);
				this.ensureCachePallet(stacker, level, look, -1);
				this.attachCarryFromCache(stacker, cell.id, level, look);
				await this.retractFork(stacker);
				this.stage(`${label} · 搬运至 ${cell.code}`, 26);
				await this.moveToCell(stacker, cell);
				this.stage(`${label} · 货叉放货 ${cell.code}`, 76);
				this.dropCarryToCell(cell);
			} else if (task.optType === 1) {
				// 出库：源位取货 → 沿轨道走到出库输送线端头 → 货叉侧伸放到输送台
				this.stage(`${label} · 前往 ${cell.code}`, 8);
				await this.moveToCell(stacker, cell);
				this.stage(`${label} · 货叉取货 ${cell.code}`, 52);
				this.takeFromCell(stacker, cell, level, look);
				await this.retractFork(stacker);
				this.stage(`${label} · 送至出库输送线`, 76);
				await this.moveToCache(stacker, 1);
				this.stage(`${label} · 放到输送台`, 90);
				this.dropCarryToCache(stacker, 1);
				await this.retractFork(stacker);
			} else {
				// 移库：源位取货 → 目标位放货
				this.stage(`${label} · 前往源位 ${cell.code}`, 8);
				await this.moveToCell(stacker, cell);
				this.takeFromCell(stacker, cell, level, look);
				if (task.targetLocationId) {
					this.stage(`${label} · 搬运至目标位`, 56);
					await this.putDownAt(stacker, cell, task.targetLocationId);
				}
			}
			this.stage(`${label}动作完成，等待设备回报`, 100);
		} finally {
			this.clearCarry();
			this.playing = false;
		}
	}

	/**
	 * 页面未显式传分档时的兜底：入库也按任务自带的托盘分档（真实快照 / 演示任务统一），
	 * 不再固定返回 0；出库/移库仍以源库位快照为准。
	 */
	private taskPalletLevel(task: Board3DTask, cell: Board3DCell): number {
		if (task.optType === 0) {
			if (task.hasCargo === false) return 0;
			if (typeof task.loadLevel === 'number') return Math.max(0, Math.min(3, Math.round(task.loadLevel)));
			return cell.hasCargo === false ? 0 : cell.loadLevel;
		}
		return cell.hasCargo === false ? 0 : cell.loadLevel;
	}

	/** 推送阶段进度给页面进度条 */
	private stage(label: string, percent: number): void {
		this.onStage?.(label, Math.max(0, Math.min(100, percent)));
	}

	/** 是否有设备动画正在播放（页面据此防重复点击；相机补间不算） */
	get busy(): boolean {
		return this.playing;
	}

	/** 供页面区分的语义化只读属性：只有设备动作在跑才阻止新的任务动画 */
	get isPlaying(): boolean {
		return this.playing;
	}

	private playing = false;

	/** 视角预设：透视 / 正视 / 俯视 / 巷道（窄窗口自动拉远，避免货架被两侧面板挡住） */
	setView(view: ViewMode): void {
		const c = this.center;
		const s = this.span;
		const zoom = THREE.MathUtils.clamp(1.25 / Math.max(0.6, this.camera.aspect), 1, 1.45);
		// 相机与控制器工作在世界坐标，场景根节点已按 SCALE 缩放，视距与目标点同步放大
		const target = c.clone().multiplyScalar(SCALE);
		const v = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z).multiplyScalar(SCALE);
		if (view === 'persp') {
			// 透视：从零点一侧斜上方俯视，近端货架不会挡住中间巷道里的共享堆垛机
			this.tweenCameraTo(v(c.x - s * 0.42 * zoom, s * 0.44 * zoom, c.z + s * 0.46 * zoom), target);
		} else if (view === 'front') this.tweenCameraTo(v(c.x, s * 0.45 * zoom, c.z + s * 1.42 * zoom), target);
		else if (view === 'top') this.tweenCameraTo(v(c.x, s * 1.75 * zoom, c.z + 0.01), target);
		else {
			// 巷道视角：站在零点这一端沿共用巷道看进去，左右两排货架夹着一台堆垛机
			this.tweenCameraTo(v(c.x - s * 0.85, 5.0, c.z + 1.1), v(c.x, c.y * 0.8, 0));
		}
	}

	/** 自动环绕开关 */
	setAutoRotate(on: boolean): void {
		this.controls.autoRotate = on;
		this.controls.autoRotateSpeed = 0.9;
	}

	/** 库位名称牌开关（大仓库可关掉，减少小精灵数量） */
	setLabelsVisible(on: boolean): void {
		this.labelsVisible = on;
		this.labelGroup.visible = on;
	}

	/** 注入阶段回调：设备动作每推进一步就更新页面进度条 */
	setStageHandler(fn: StageHandler): void {
		this.onStage = fn;
	}

	/** 选中库位高亮（null 取消），用一个高亮框而不是改实例颜色 */
	setSelected(cellId: number | null): void {
		const cell = cellId ? this.cells.get(cellId) : undefined;
		if (!cell) {
			this.selection.visible = false;
			return;
		}
		this.selection.position.copy(this.cellPosition(cell)).multiplyScalar(SCALE);
		this.selection.visible = true;
	}

	/** 销毁场景，释放 GPU 资源与事件监听 */
	dispose(): void {
		cancelAnimationFrame(this.frame);
		this.observer.disconnect();
		this.renderer.domElement.removeEventListener('pointerdown', this.handlePointerDown);
		this.renderer.domElement.removeEventListener('click', this.handleClick);
		this.renderer.domElement.removeEventListener('pointermove', this.handlePointerMove);
		this.clearRoot();
		this.disposeObject(this.selection);
		if (this.sky) {
			this.sky.geometry.dispose();
			(this.sky.material as THREE.Material).dispose();
		}
		this.envTexture?.dispose();
		this.ssaoPass?.dispose();
		this.bloomPass?.dispose();
		this.outputPass?.dispose();
		this.smaaPass?.dispose();
		this.composer?.dispose();
		this.controls.dispose();
		this.renderer.dispose();
		this.renderer.domElement.remove();
	}

	// region 初始化
	private initRenderer(): void {
		this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
		this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
		this.renderer.setSize(this.container.clientWidth || 800, this.container.clientHeight || 500);
		// 电影级色调映射：保留高光层次，配合后处理输出避免金属反射过曝
		this.renderer.outputColorSpace = THREE.SRGBColorSpace;
		this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
		this.renderer.toneMappingExposure = 0.82;
		// 写实数字孪生：柔和阴影是体积感的主要来源，PCFSoft 在软件渲染下也能稳定出图
		this.renderer.shadowMap.enabled = true;
		this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
		this.container.appendChild(this.renderer.domElement);
		this.renderer.domElement.style.cursor = 'pointer';

		// 世界空间参数（远裁剪面 / 视距约束）随统一放大比例同步，避免放大后场景被裁掉
		this.camera = new THREE.PerspectiveCamera(45, (this.container.clientWidth || 800) / (this.container.clientHeight || 500), 0.1, 800 * SCALE);
		this.camera.position.set(22 * SCALE, 16 * SCALE, 26 * SCALE);
		this.controls = new OrbitControls(this.camera, this.renderer.domElement);
		this.controls.enableDamping = true;
		this.controls.dampingFactor = 0.06;
		this.controls.minDistance = 5 * SCALE;
		this.controls.maxDistance = 120 * SCALE;
		this.controls.maxPolarAngle = Math.PI / 2.02;
	}

	private initLights(): void {
		// 程序化渐变天空穹顶：镜头始终在球内，BackSide 只画内壁，不参与雾与阴影
		const skyMat = new THREE.ShaderMaterial({
			side: THREE.BackSide,
			depthWrite: false,
			fog: false,
			vertexShader: `
				varying vec3 vDir;
				void main() {
					vDir = normalize(position);
					gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
				}
			`,
			fragmentShader: `
				varying vec3 vDir;
				void main() {
					float h = normalize(vDir).y;
					vec3 top = vec3(0.006, 0.017, 0.040);
					vec3 horizon = vec3(0.022, 0.050, 0.090);
					vec3 bottom = vec3(0.003, 0.008, 0.018);
					vec3 col = h > 0.0
						? mix(horizon, top, pow(clamp(h, 0.0, 1.0), 0.62))
						: mix(horizon, bottom, pow(clamp(-h, 0.0, 1.0), 0.55));
					col += vec3(0.012, 0.028, 0.048) * pow(max(0.0, 1.0 - abs(h) * 3.2), 3.0);
					gl_FragColor = vec4(col, 1.0);
				}
			`,
		});
		this.sky = new THREE.Mesh(new THREE.SphereGeometry(420 * SCALE, 32, 20), skyMat);
		this.sky.renderOrder = -1000;
		this.scene.add(this.sky);
		this.scene.background = new THREE.Color(0x070d16);
		// 雾色取天空下缘，远处货架与地平线自然融合
		this.scene.fog = new THREE.Fog(0x07101c, 55 * SCALE, 180 * SCALE);

		// RoomEnvironment → PMREM：一次性烘焙 IBL 环境贴图，所有 Standard 材质获得真实金属反射
		const pmrem = new THREE.PMREMGenerator(this.renderer);
		const room = new RoomEnvironment();
		this.envTexture = pmrem.fromScene(room, 0.04).texture;
		room.dispose();
		pmrem.dispose();
		this.scene.environment = this.envTexture;
		this.scene.environmentIntensity = 0.65;
		// 物理正确光照在 r155+ 已是渲染器默认行为，r165 起 useLegacyLights 属性被移除；
		// 这里不再设置它（设了也不会生效），强度一律按物理单位口径调校。
		// RectAreaLight 必须先初始化 LUT，着色器才知道如何计算面光源的镜面积分。
		RectAreaLightUniformsLib.init();

		this.scene.add(new THREE.HemisphereLight(0xbcd8ff, 0x18222e, 0.5));
		const sun = new THREE.DirectionalLight(0xfff4e0, 1.6);
		sun.castShadow = true;
		sun.shadow.mapSize.set(2048, 2048);
		sun.shadow.bias = -0.0006;
		sun.shadow.normalBias = 0.02;
		sun.shadow.radius = 2.5;
		this.mainLight = sun;
		this.scene.add(sun, sun.target);
		const rim = new THREE.DirectionalLight(0x669cff, 0.55);
		rim.position.set(-18 * SCALE, 12 * SCALE, -20 * SCALE);
		this.scene.add(rim);
		// 零点/站台暖光，让出入库口在暗场里更亮眼
		const warm = new THREE.PointLight(0xffd9a0, 24, 30 * SCALE, 2);
		warm.position.set((ZERO_X - 4) * SCALE, 4.2 * SCALE, 2 * SCALE);
		this.scene.add(warm);
	}

	/**
	 * 后处理链：Render → SSAO → Bloom → Output → SMAA。
	 * SSAO 给货架缝隙与立柱底部补环境遮蔽；Bloom 只拾取顶灯/emissive 高光；
	 * SMAA 放在 OutputPass 之后，检测最终 sRGB 图像的边缘，比在线性 HDR 空间更准。
	 */
	private initPostProcessing(): void {
		const w = this.container.clientWidth || 800;
		const h = this.container.clientHeight || 500;
		this.composer = new EffectComposer(this.renderer);
		this.composer.addPass(new RenderPass(this.scene, this.camera));

		// 半径与距离压小：半透明拾取面片在法线预渲染里会被当实体，参数太大会出现整块假阴影
		this.ssaoPass = new SSAOPass(this.scene, this.camera, w, h);
		this.ssaoPass.kernelRadius = 5;
		this.ssaoPass.minDistance = 0.002;
		this.ssaoPass.maxDistance = 0.06;
		this.composer.addPass(this.ssaoPass);

		// 加了 AO 后暗部更实，Bloom 略收一点避免顶灯过曝
		this.bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.32, 0.3, 0.9);
		this.composer.addPass(this.bloomPass);
		this.outputPass = new OutputPass();
		this.composer.addPass(this.outputPass);
		this.smaaPass = new SMAAPass(w, h);
		this.composer.addPass(this.smaaPass);
		this.sizePostProcessing(w, h);
	}

	/** SSAO/Bloom 走半分辨率，主体与 SMAA 仍全分辨率，兼顾画质与帧率 */
	private sizePostProcessing(w: number, h: number): void {
		this.composer.setSize(w, h);
		this.ssaoPass?.setSize(Math.max(1, Math.floor(w / 2)), Math.max(1, Math.floor(h / 2)));
		this.bloomPass.setSize(Math.max(1, Math.floor(w / 2)), Math.max(1, Math.floor(h / 2)));
		this.smaaPass?.setSize(w, h);
	}

	private resize(): void {
		const w = this.container.clientWidth || 800;
		const h = this.container.clientHeight || 500;
		this.camera.aspect = w / h;
		this.camera.updateProjectionMatrix();
		this.renderer.setSize(w, h);
		this.sizePostProcessing(w, h);
	}

	/** 主循环：推进补间动画（设备 + 相机）+ 跟随货叉的托盘 + 阻尼相机 + 渲染 */
	private loop = (): void => {
		this.frame = requestAnimationFrame(this.loop);
		const now = performance.now();
		this.elapsed = now / 1000;
		this.stepTween(now);
		this.syncCarry();
		this.stepCamTween(now);
		// 堆垛机警示灯呼吸：作业时更亮，暗场中一眼能找到堆垛机
		const pulse = 0.55 + 0.45 * Math.abs(Math.sin(this.elapsed * 3));
		this.beacons.forEach((mat) => (mat.emissiveIntensity = (this.playing ? 2.6 : 1.2) * pulse));
		this.controls.update();
		// 经 composer 输出：RenderPass 画线稿主体，Bloom 只拾取超过阈值的 emissive 高光
		this.composer.render();
	};
	// endregion

	// region 建模
	private clearRoot(): void {
		this.disposeObject(this.root);
		this.root.clear();
		this.cells.clear();
		this.stackers.clear();
		this.stackerByAisle.clear();
		this.cellLayer = null;
		this.palletLayer = null;
		this.carryId = null;
		this.carryFork = null;
		this.carryLevel = 0;
		this.carryStyle = null;
		this.rowZById.clear();
		this.rowXById.clear();
		this.deepSignById.clear();
		this.aisleSignById.clear();
		this.stackerGroups = [];
		this.stackerCenters = [];
		this.groupX = [];
		this.groupHalfWidths = [];
		this.beacons = [];
		this.shellLights.forEach((light) => this.scene.remove(light));
		this.shellLights = [];
		this.labelGroup = new THREE.Group();
	}

	/**
	 * 排布局：按数据库配置的堆垛机分组。
	 *   · 同一 stackerDeviceId 的巷道（自己 + 关联排/自动配对的隔壁排）背靠背成一组，
	 *     中间留一条共用巷道，一台堆垛机停在中间，货叉向左右（±Z）伸缩服务两排货架；
	 *   · 只绑定单侧巷道时，该排默认放右侧，堆垛机仍停在巷道中央（单侧作业）；
	 *   · 未绑定设备的巷道单独成组（只占一排位置），照常画货架与库位，但不画堆垛机与轨道。
	 * 组间距按该组最大深位动态计算（单深约 7.3、双深约 11.7），相邻组货架背靠背紧贴；
	 * 一台设备服务超过 2 排时按 band 外扩，避免第 3 排起与前一排重叠。
	 *
	 * 【左右顺序（重点）】
	 *   屏幕右 = +Z，屏幕左 = -Z。
	 *   rowFirstRight=true（默认）→ 第 1 排（isRelatedRow=false，即自身绑定设备的巷道）在右：
	 *       货架2(-Z) ｜ 轨道/堆垛机(0) ｜ 货架1(+Z)
	 *   rowFirstRight=false（底部「第1排在左」）→ 整体镜像：
	 *       货架1(-Z) ｜ 轨道/堆垛机(0) ｜ 货架2(+Z)
	 *   轨道 Z = pairCenter，正好是两排库位的中间（±AISLE_HALF）。
	 */
	private layoutRows(): void {
		const groups = new Map<string, Board3DAisle[]>();
		this.aisles.forEach((aisle) => {
			// stackerDeviceId 缺失时用巷道 Id 兜底，保证每条巷道都有独立分组，不会错配设备
			const key = aisle.stackerDeviceId ? `S${aisle.stackerDeviceId}` : `A${aisle.id}`;
			const list = groups.get(key);
			if (list) list.push(aisle);
			else groups.set(key, [aisle]);
		});
		this.stackerGroups = [...groups.values()].map((rows) =>
			// 组内排序：自身绑定设备的巷道（isRelatedRow=false）排第一位，关联排带来的对面巷道排第二。
			// 默认第 1 排在右，所以被绑定堆垛机的巷道固定落在右侧，关联排落在左侧；
			// 需要左右互换时用底部「货架左右」按钮整体翻转。
			[...rows].sort(
				(a, b) => Number(!!a.isRelatedRow) - Number(!!b.isRelatedRow) || (a.rowNo ?? 0) - (b.rowNo ?? 0)
			)
		);

		// ColNo 视为仓库平面图的 Y 坐标：同仓库不同 ColNo 的货架区块沿 X 方向错开，
		// 避免「多组巷道 ColNo 不同但 3D 完全重叠」。以最小 ColNo 为基准，无 ColNo 视为同一区块。
		const colOf = (aisle: Board3DAisle) => (aisle.colNo && aisle.colNo > 0 ? aisle.colNo : 1);
		const minCol = Math.min(...this.aisles.map(colOf));
		const maxCol = Math.max(1, ...this.aisles.map((a) => a.maxCol));
		const blockPitch = maxCol * CELL_W + COL_BLOCK_GAP;
		this.rowXById.clear();
		this.aisles.forEach((aisle) =>
			this.rowXById.set(aisle.id, Math.max(0, colOf(aisle) - minCol) * blockPitch)
		);

		// 每组半宽按该组最大深位动态计算（单深约 3.65，双深约 5.85），组间紧贴但不重叠；
		// 一台堆垛机服务超过 2 排时按 band 向外展开，避免第 3 排压到第 2 排上。
		const infos = this.stackerGroups.map((rows) => {
			const maxDepth = Math.max(1, ...rows.map((a) => ((a.maxDepth ?? 1) > 1 || a.hasDoubleDepth ? 2 : 1)));
			const rowHalf = AISLE_HALF + RACK_FACE_OFFSET + (maxDepth - 1) * DEPTH_GAP;
			const bands = Math.max(1, Math.ceil(rows.length / 2));
			return { rowHalf, half: rowHalf + (bands - 1) * rowHalf * 2 };
		});
		const totalWidth = infos.reduce((sum, info) => sum + info.half * 2, 0);
		let cursor = -totalWidth / 2;
		this.stackerGroups.forEach((rows, groupIndex) => {
			const { rowHalf, half } = infos[groupIndex];
			const pairCenter = cursor + half;
			cursor += half * 2;
			this.stackerCenters[groupIndex] = pairCenter;
			this.groupHalfWidths[groupIndex] = half;
			this.groupX[groupIndex] = this.rowXById.get(rows[0]?.id ?? 0) ?? 0;
			// 第 1 排的 Z 方向：+1 = +Z = 屏幕右侧（默认），-1 = -Z = 屏幕左侧（切到「第1排在左」）
			const firstSide = this.rowFirstRight ? 1 : -1;
			rows.forEach((aisle, rowIndex) => {
				const band = Math.floor(rowIndex / 2);
				const side = rowIndex % 2 === 0 ? firstSide : -firstSide;
				// 每 2 排共享一条巷道；第 2 组起沿 band 外扩，轨道仍在各自两排中间
				const aisleCenter = pairCenter - firstSide * band * rowHalf * 2;
				this.rowZById.set(aisle.id, aisleCenter + side * AISLE_HALF);
				this.aisleSignById.set(aisle.id, -side); // 指向共用巷道（轨道在两组中间）
				this.deepSignById.set(aisle.id, side); // 深位背离巷道
			});
		});
	}

	/** 本次构建共享的几何体/材质：同一份资源喂给所有实例与堆垛机，减少切换开销 */
	private createKit(): SceneKit {
		const roller = new THREE.CylinderGeometry(0.08, 0.08, 2.05, 10);
		roller.rotateX(Math.PI / 2); // 滚筒轴向与巷道垂直，实例只写位置
		// 划痕法线：拉丝高度图经 Sobel 转成切线空间法线，金属反射时能看到细划痕
		const scratchNormal = createScratchNormalTexture();
		const metalNormalScale = new THREE.Vector2(0.35, 0.35);

		// 程序化贴图按构建复用：金属反射来自 scene.environment，贴图负责微观纹理
		const galvanized = createGalvanizedTexture();
		const brushed = createBrushedMetalTexture();
		const flangeTexture = createGalvanizedTexture();
		flangeTexture.repeat.set(2, 1);
		const railTexture = createBrushedMetalTexture();
		railTexture.repeat.set(8, 1);

		return {
			unitBox: new THREE.BoxGeometry(1, 1, 1),
			roundedBox: new RoundedBoxGeometry(1, 1, 1, 2, 0.05),
			rollerGeo: roller,
			uprightMat: new THREE.MeshStandardMaterial({
				color: 0x4a8dd0,
				map: galvanized,
				normalMap: scratchNormal,
				normalScale: metalNormalScale,
				metalness: 0.9,
				roughness: 0.38,
				envMapIntensity: 1.25,
			}),
			beamMat: new THREE.MeshStandardMaterial({
				color: 0xf07d24,
				map: brushed,
				normalMap: scratchNormal,
				normalScale: metalNormalScale,
				metalness: 0.86,
				roughness: 0.42,
				envMapIntensity: 1.15,
			}),
			railMat: new THREE.MeshStandardMaterial({
				color: 0xa9bdd4,
				map: railTexture,
				normalMap: scratchNormal,
				normalScale: metalNormalScale,
				metalness: 0.93,
				roughness: 0.32,
				envMapIntensity: 1.35,
			}),
			zeroMat: new THREE.MeshStandardMaterial({
				color: 0xd2a53f,
				emissive: 0x4a3200,
				emissiveIntensity: 0.32,
				metalness: 0.35,
				roughness: 0.45,
				envMapIntensity: 1.0,
			}),
			conveyorMat: new THREE.MeshStandardMaterial({
				color: 0x4a5d78,
				map: brushed,
				metalness: 0.55,
				roughness: 0.5,
				envMapIntensity: 1.0,
			}),
			rollerMat: new THREE.MeshStandardMaterial({
				color: 0xb4c5d8,
				metalness: 0.85,
				roughness: 0.25,
				envMapIntensity: 1.4,
			}),
			postMat: new THREE.MeshStandardMaterial({ color: 0x8497b2, metalness: 0.6, roughness: 0.4, envMapIntensity: 1.2 }),
			flangeMat: new THREE.MeshStandardMaterial({
				color: 0x6a7e96,
				map: flangeTexture,
				normalMap: scratchNormal,
				normalScale: metalNormalScale,
				metalness: 0.88,
				roughness: 0.4,
				envMapIntensity: 1.2,
			}),
			braceMat: new THREE.MeshStandardMaterial({
				color: 0x3a5d86,
				map: brushed,
				normalMap: scratchNormal,
				normalScale: metalNormalScale,
				metalness: 0.85,
				roughness: 0.42,
				envMapIntensity: 1.1,
			}),
			mastMat: new THREE.MeshStandardMaterial({
				color: 0xafc3d7,
				map: brushed,
				normalMap: scratchNormal,
				normalScale: metalNormalScale,
				metalness: 0.9,
				roughness: 0.36,
				envMapIntensity: 1.3,
				emissive: 0x16222f,
				emissiveIntensity: 0.45,
			}),
			baseMat: new THREE.MeshStandardMaterial({ color: 0x34465a, metalness: 0.88, roughness: 0.38, envMapIntensity: 1.35 }),
			carriageMat: new THREE.MeshStandardMaterial({
				color: 0xffc53d,
				metalness: 0.45,
				roughness: 0.38,
				envMapIntensity: 1.1,
			}),
			forkMat: new THREE.MeshStandardMaterial({
				color: 0xe2e7ea,
				map: brushed,
				normalMap: scratchNormal,
				normalScale: metalNormalScale,
				metalness: 0.92,
				roughness: 0.3,
				envMapIntensity: 1.4,
			}),
			darkMat: new THREE.MeshStandardMaterial({ color: 0x1b2028, metalness: 0.35, roughness: 0.8, envMapIntensity: 0.6 }),
			hazardMat: new THREE.MeshStandardMaterial({
				color: 0xf2b21c,
				emissive: 0x2a1c00,
				emissiveIntensity: 0.42,
				metalness: 0.25,
				roughness: 0.65,
			}),
			beaconMat: new THREE.MeshStandardMaterial({
				color: 0xffb648,
				emissive: 0xff8a00,
				emissiveIntensity: 2,
				roughness: 0.28,
				metalness: 0.1,
			}),
			sleeperMat: new THREE.MeshStandardMaterial({ color: 0x59636e, roughness: 0.92, metalness: 0.05 }),
			buswayMat: new THREE.MeshStandardMaterial({
				color: 0x3b4653,
				map: brushed,
				roughness: 0.55,
				metalness: 0.65,
				envMapIntensity: 1.0,
			}),
			busbarMat: new THREE.MeshStandardMaterial({
				color: 0x6d5a36,
				roughness: 0.52,
				metalness: 0.7,
			}),
			emergencyMat: new THREE.MeshStandardMaterial({
				color: 0xc7332b,
				roughness: 0.5,
				metalness: 0.25,
				emissive: 0x3a0805,
				emissiveIntensity: 0.3,
			}),
			// 塑料周转箱：非金属 + 清漆层，跟瓦楞纸箱的粗糙漫反射一眼可分
			plasticMat: new THREE.MeshPhysicalMaterial({
				color: 0x2f6ea8,
				metalness: 0,
				roughness: 0.34,
				clearcoat: 0.65,
				clearcoatRoughness: 0.22,
				envMapIntensity: 1.0,
			}),
			glowMat: new THREE.MeshBasicMaterial({ color: 0x6fe3ff, toneMapped: false }),
		};
	}

	/** 依据货架数据计算场景中心与跨度（相机视角用）；两组货架按各自深度紧贴，X 方向含列号区块偏移 */
	private computeBounds(): void {
		const maxCol = Math.max(1, ...this.aisles.map((a) => a.maxCol));
		const maxLayer = Math.max(1, ...this.aisles.map((a) => a.maxLayer));
		const maxRowX = Math.max(0, ...this.aisles.map((a) => this.rowXById.get(a.id) ?? 0));
		// Z 方向：各组中心 ± 该组半宽（双深组比单深组更宽，不能再按固定间距铺）
		const zHalf = Math.max(
			1,
			...this.stackerCenters.map((center, index) => Math.abs(center) + (this.groupHalfWidths[index] ?? AISLE_HALF))
		);
		const rowSpread = zHalf * 2;
		// X 方向：零点/输送机在左，货架 + 列号区块偏移在右
		const minX = ZERO_X - 10;
		const maxX = ZERO_X + maxRowX + maxCol * CELL_W + 5;
		this.center.set((minX + maxX) / 2, (BASE_Y + maxLayer * CELL_H) / 2, 0);
		this.span = Math.max(maxX - minX, rowSpread + 8, 24);
		this.configureShadowCamera();
	}

	/** 主光阴影相机覆盖当前场景包围盒；跟随每次 render 的 center/span 更新，不触碰业务逻辑 */
	private configureShadowCamera(): void {
		const c = this.center.clone().multiplyScalar(SCALE);
		const radius = this.span * SCALE * 0.82;
		const shadowCamera = this.mainLight.shadow.camera as THREE.OrthographicCamera;
		shadowCamera.left = -radius;
		shadowCamera.right = radius;
		shadowCamera.top = radius;
		shadowCamera.bottom = -radius;
		shadowCamera.near = 1;
		shadowCamera.far = this.span * SCALE * 4;
		shadowCamera.updateProjectionMatrix();
		this.mainLight.position.set(c.x + 24 * SCALE, c.y + 38 * SCALE, c.z + 22 * SCALE);
		this.mainLight.target.position.copy(c);
		this.mainLight.target.updateMatrixWorld();
	}

	/** 每台堆垛机所在巷道的中心 Z：与 stackerGroups 下标一致 */
	private aisleCenterZ(groupIndex: number): number {
		return this.stackerCenters[groupIndex] ?? 0;
	}

	/** 有堆垛机的分组下标：未绑定设备的巷道只画货架，不建导轨/零点/堆垛机 */
	private stackerSlots(): number[] {
		const slots: number[] = [];
		this.stackerGroups.forEach((rows, index) => {
			if (rows.some((row) => !!row.stackerDeviceId)) slots.push(index);
		});
		return slots;
	}

	private buildGround(): void {
		const width = this.span + 46;
		const depth = this.span + 26;
		const cx = this.center.x - 4;
		const cz = this.center.z;
		// 环氧地坪：噪点 + 分区接缝 + 柔和反光，替代「网格纸」式 GridHelper
		const epoxy = createEpoxyTexture();
		epoxy.repeat.set(Math.max(4, Math.round(width / 12)), Math.max(4, Math.round(depth / 12)));
		const ground = new THREE.Mesh(
			new THREE.PlaneGeometry(width, depth),
			new THREE.MeshStandardMaterial({
				map: epoxy,
				roughness: 0.52,
				metalness: 0.12,
				envMapIntensity: 0.55,
			})
		);
		ground.rotation.x = -Math.PI / 2;
		ground.position.set(cx, -0.02, cz);
		ground.receiveShadow = true;
		this.root.add(ground);

		// 巷道安全线改由 buildStationComponents 用贴地斜纹 Plane 绘制，这里不再画细长盒

		// 巷道口地面编号：真实仓库靠它定位巷道，贴地不挡视线，文字朝向远端
		for (const p of this.stackerSlots()) {
			const plate = this.buildFloorMark(`A${String(p + 1).padStart(2, '0')}`, '#e0b931', 1.6, 0.7);
			plate.position.set(ZERO_X - 7.2 + (this.groupX[p] ?? 0), 0.026, this.aisleCenterZ(p));
			this.root.add(plate);
		}
	}

	/**
	 * 场地设施：按用户要求改为开放场景，不画围墙 / 屋顶 / 悬挂灯具。
	 * 只保留地面设施（月台、防撞柱、暂存区、AGV）与不可见照明；
	 * 不再有围护结构遮挡俯视，全部由 computeBounds 的包围盒派生，换仓库自动适配。
	 */
	private buildWarehouseShell(kit: SceneKit): void {
		const maxLayer = Math.max(1, ...this.aisles.map((a) => a.maxLayer ?? 1));
		const maxCol = Math.max(1, ...this.aisles.map((a) => a.maxCol ?? 1));
		// 墙略高于货架即可：太高会让屋架/采光窗跑到镜头外，画面又变回空旷天空
		const wallH = Math.max(13, BASE_Y + maxLayer * CELL_H + 2.8);
		const cx = this.center.x - 4;
		const cz = this.center.z;
		const w = this.span + 26;
		const d = this.span + 16;
		const x0 = cx - w / 2;

		// 开放场景：按用户要求去掉围墙、高窗、卷帘门、屋架与悬吊灯。
		// wallH 不再用于画墙，只当灯光高度的尺寸标尺；照明改由不可见的面光源承担，
		// 既保留金属/纸箱上的条状高光，又不会出现"灯悬在空中"的违和感。
		const rackTop = BASE_Y + maxLayer * CELL_H + TOP_MARGIN;
		const lampY = Math.min(wallH - 1.8, rackTop + 2.0);
		const slots = this.stackerSlots().length ? this.stackerSlots() : [0];
		// 只给前 3 条巷道补光，避免光源数量拖慢软件渲染；阴影仍由主平行光负责
		for (const p of slots.slice(0, 3)) {
			const light = new THREE.PointLight(0xdceaff, 30 * SCALE, 46 * SCALE, 2);
			light.position.set((this.center.x + 3) * SCALE, (lampY - 0.8) * SCALE, this.aisleCenterZ(p) * SCALE);
			this.scene.add(light);
			this.shellLights.push(light);
			// 面光源：真实顶灯是长条发光面，金属/纸箱上的高光形状比点光真实得多。
			// RectAreaLight 不支持阴影，也不受衰减距离影响，强度单位是 nits。
			const panel = new THREE.RectAreaLight(0xe8f1ff, 9, 9 * SCALE, 2.6 * SCALE);
			panel.position.set((this.center.x + 3) * SCALE, (lampY - 0.05) * SCALE, this.aisleCenterZ(p) * SCALE);
			panel.lookAt(panel.position.x, 0, panel.position.z);
			this.scene.add(panel);
			this.shellLights.push(panel);
		}

		// 月台：出入库端的装卸区；安全柱由站点组件统一生成（带法兰盘与反光条纹）
		this.addInstanced(
			kit.unitBox,
			kit.conveyorMat,
			[matrixOf(x0 + 4.2, 0.18, cz, 8.4, 0.36, d * 0.46)]
		);

		// 托盘暂存区：货架远端码放木托 + 纸箱，画面里不只是满墙货架
		const woodMat = new THREE.MeshStandardMaterial({ map: createWoodTexture(), roughness: 0.86, metalness: 0.02 });
		const cartonMat = new THREE.MeshStandardMaterial({ map: createCorrugatedTexture(), roughness: 0.82, metalness: 0.03 });
		const stageX = ZERO_X + maxCol * CELL_W + 6;
		const stageZ = this.aisleCenterZ(slots[0]);
		const stagePallets: THREE.Matrix4[] = [];
		const stageCartons: THREE.Matrix4[] = [];
		const stageBins: THREE.Matrix4[] = [];
		for (let i = 0; i < 6; i++) {
			const px = stageX + (i % 3) * 3.1;
			const pz = stageZ - 4 + Math.floor(i / 3) * 3.8;
			stagePallets.push(matrixOf(px, 0.14, pz, 2.3, 0.28, 1.9));
			const layers = 2 + (i % 3);
			for (let l = 0; l < layers; l++) {
				const y = 0.28 + l * 0.82 + 0.41;
				// 奇偶交替：瓦楞纸箱 + 塑料周转箱，真实暂存区本来就是混装
				if (i % 2 === 1) stageBins.push(matrixOf(px, y, pz, 1.95 - l * 0.08, 0.72, 1.5));
				else stageCartons.push(matrixOf(px, y, pz, 2.05 - l * 0.1, 0.82, 1.62));
			}
		}
		this.addInstanced(kit.unitBox, woodMat, stagePallets);
		this.addInstanced(kit.unitBox, cartonMat, stageCartons);
		this.addInstanced(kit.roundedBox, kit.plasticMat, stageBins);

		// AGV 搬运车：巷道口的自动搬运设备，真实仓储现场的常见元素
		const agvBody: THREE.Matrix4[] = [];
		const agvDeck: THREE.Matrix4[] = [];
		for (const p of slots.slice(0, 2)) {
			const ax = ZERO_X - 8 + (this.groupX[p] ?? 0);
			const az = this.aisleCenterZ(p) + 1.2;
			agvBody.push(matrixOf(ax, 0.28, az, 2.2, 0.46, 1.6));
			agvDeck.push(matrixOf(ax, 0.54, az, 1.8, 0.1, 1.3));
		}
		this.addInstanced(kit.unitBox, kit.darkMat, agvBody);
		this.addInstanced(kit.unitBox, kit.hazardMat, agvDeck);
	}

	/**
	 * 静态部分一次性实例化：货架立柱/横梁/顶部拉杆、堆垛机导轨、零点平台、
	 * 输送机、滚筒、指示牌立杆。全部按「几何体 + 材质」合并，避免按构件建 Mesh。
	 */
	private buildStaticParts(kit: SceneKit): void {
		const uprights: THREE.Matrix4[] = [];
		const beams: THREE.Matrix4[] = [];
		const rails: THREE.Matrix4[] = [];
		const flanges: THREE.Matrix4[] = [];
		const braces: THREE.Matrix4[] = [];
		const rivets: THREE.Matrix4[] = [];
		/** 货架靠巷道一侧的黄黑防撞护脚：默认机位就能看见，是真实立库最醒目的巷道元素 */
		const kickplates: THREE.Matrix4[] = [];
		// 巷道写实构件：轨枕（铺装）/ 滑触线（供电）/ 端头缓冲与急停（安全）
		const sleepers: THREE.Matrix4[] = [];
		const busways: THREE.Matrix4[] = [];
		const busbars: THREE.Matrix4[] = [];
		const bumpers: THREE.Matrix4[] = [];
		const safetyPosts: THREE.Matrix4[] = [];
		const emergency: THREE.Matrix4[] = [];
		const ghosts: { x: number; y: number; z: number }[] = [];
		const cellsByAisle = new Map<number, Board3DCell[]>();
		this.cells.forEach((cell) => {
			const list = cellsByAisle.get(cell.aisleId);
			if (list) list.push(cell);
			else cellsByAisle.set(cell.aisleId, [cell]);
		});

		this.aisles.forEach((aisle) => {
			const maxCol = Math.max(1, aisle.maxCol);
			const maxLayer = Math.max(1, aisle.maxLayer);
			const rowZ = this.rowZById.get(aisle.id) ?? 0;
			const rowX = this.rowXById.get(aisle.id) ?? 0;
			const aisleSign = this.aisleSignById.get(aisle.id) ?? 1;
			const deepSign = this.deepSignById.get(aisle.id) ?? -1;
			const hasDeep = (aisle.maxDepth ?? 1) > 1 || aisle.hasDoubleDepth;
			// 巷道侧立柱面在靠巷道的一边，深位侧按单深/双深决定纵深
			const frontZ = rowZ + aisleSign * RACK_FACE_OFFSET;
			const backZ = rowZ + deepSign * ((hasDeep ? DEPTH_GAP : 0) + RACK_FACE_OFFSET);
			const height = BASE_Y + maxLayer * CELL_H + TOP_MARGIN;
			const x0 = ZERO_X + CELL_W / 2 + rowX;
			const rackLen = maxCol * CELL_W;
			const xMid = x0 + rackLen / 2;

			// 货架立柱：每列边界一根，前后两片；柱脚补法兰盘，写实节点感更强
			for (let c = 0; c <= maxCol; c++) {
				const x = x0 + c * CELL_W;
				for (const z of [frontZ, backZ]) {
					uprights.push(matrixOf(x, height / 2, z, 0.2, height, 0.2));
					flanges.push(matrixOf(x, 0.05, z, 0.46, 0.1, 0.46));
				}
			}
			// 柱间斜撑：底部/顶部各一道短撑，不挡货位，补足钢结构细节
			const braceLen = Math.hypot(CELL_W, 1.05);
			const braceAngle = Math.atan2(1.05, CELL_W);
			for (let c = 0; c < maxCol; c++) {
				const x = x0 + c * CELL_W;
				for (const z of [frontZ, backZ]) {
					braces.push(matrixRotZ(x + CELL_W / 2, 0.62, z, braceLen, 0.07, 0.09, braceAngle));
					braces.push(matrixRotZ(x + CELL_W / 2, height - 0.62, z, braceLen, 0.07, 0.09, -braceAngle));
				}
			}
			// 横梁：每层托盘底部前后各一根；两端加连接铆板，模拟梁柱孔位
			for (let l = 0; l <= maxLayer; l++) {
				const y = Math.max(0.12, BASE_Y + l * CELL_H - PALLET_DROP - 0.1);
				for (const z of [frontZ, backZ]) {
					beams.push(matrixOf(xMid, y, z, rackLen, 0.14, 0.14));
					for (const x of [x0 + 0.12, x0 + rackLen - 0.12]) {
						rivets.push(matrixOf(x, y, z + 0.085, 0.16, 0.2, 0.025));
					}
				}
			}
			// 顶部拉杆
			for (const z of [frontZ, backZ]) uprights.push(matrixOf(xMid, height - 0.05, z, rackLen, 0.1, 0.1));
			// 巷道侧防撞护脚：贴着立柱底部，提示堆垛机与叉车的安全边界
			kickplates.push(matrixOf(xMid, 0.16, frontZ + aisleSign * 0.15, rackLen, 0.32, 0.09));

			// 深位空槽：只有双深货架才补，单深货架补了会多出假货位
			const mine = cellsByAisle.get(aisle.id) ?? [];
			const deepKeys = new Set(mine.filter((c) => c.depthNo === 2).map((c) => `${c.rowNo}-${c.colNo}-${c.layerNo}`));
			if (hasDeep) {
				mine.filter((c) => c.depthNo === 1 && !deepKeys.has(`${c.rowNo}-${c.colNo}-${c.layerNo}`)).forEach((cell) => {
					const pos = this.cellPosition({ ...cell, depthNo: 2 });
					ghosts.push({ x: pos.x, y: pos.y, z: pos.z });
				});
			}
		});

		// 共用巷道设备：按「有堆垛机」的分组建导轨 / 零点 / 输送机；未绑定设备的巷道跳过
		for (const p of this.stackerSlots()) {
			const pair = this.stackerGroups[p] ?? [];
			const maxCol = Math.max(1, ...pair.map((a) => a.maxCol));
			const maxLayer = Math.max(1, ...pair.map((a) => a.maxLayer));
			const aisleZ = this.aisleCenterZ(p);
			const gx = this.groupX[p] ?? 0;
			const height = BASE_Y + maxLayer * CELL_H + TOP_MARGIN;
			const railLen = maxCol * CELL_W + 10;
			// 双钢轨：轨距 1.0 与堆垛机轮子 z=±0.5 对齐，轨顶 0.08 = 轮子触地点，
			// 消除单条宽轨上"轮子陷进地面/悬空"的假象；导轨铺到默认位外侧
			for (const offset of [-0.5, 0.5]) {
				rails.push(matrixOf(ZERO_X + gx + railLen / 2 - 5, 0.04, aisleZ + offset, railLen, 0.08, 0.16));
			}
			// 顶部导向双轨：与门架顶部导向轮对齐，真实堆垛机靠它约束门架摆动
			for (const offset of [-0.5, 0.5]) {
				rails.push(matrixOf(ZERO_X + gx + railLen / 2 - 5, height - 0.1, aisleZ + offset, railLen, 0.14, 0.12));
			}

			// 混凝土轨枕：每 2.2 米一条横跨双轨，钢轨才像铺在地面上，而不是两条悬空细线
			for (let x = ZERO_X + gx - 4.5; x <= ZERO_X + gx + railLen - 4; x += 2.2) {
				sleepers.push(matrixOf(x, 0.014, aisleZ, 0.34, 0.07, 1.55));
			}
			// 滑触线：真实 AS/RS 靠巷道顶部供电槽给堆垛机供电，槽体 + 铜条各一次实例化
			const busX = ZERO_X + gx + railLen / 2 - 5;
			busways.push(matrixOf(busX, height - 0.52, aisleZ - 1.08, railLen, 0.18, 0.3));
			busbars.push(matrixOf(busX, height - 0.4, aisleZ - 1.08, railLen, 0.04, 0.1));
			// 巷道端头：防撞缓冲器 + 限位开关，防止堆垛机冲出轨道
			const endX = ZERO_X + gx + railLen - 4.4;
			for (const offset of [-0.62, 0.62]) bumpers.push(matrixOf(endX, 0.5, aisleZ + offset, 0.26, 0.7, 0.26));
			emergency.push(matrixOf(endX + 0.2, 0.92, aisleZ + 1.05, 0.18, 0.24, 0.16));
			// 巷道入口：安全光栅立柱 + 急停箱，真实立库在巷道口都有人员防护
			const entryX = ZERO_X - 6.2 + gx;
			for (const offset of [-1.95, 1.95]) safetyPosts.push(matrixOf(entryX, 0.9, aisleZ + offset, 0.12, 1.8, 0.12));
			emergency.push(matrixOf(entryX + 0.16, 1.15, aisleZ + 1.95, 0.2, 0.28, 0.16));

			// 输送线 / 缓存台 / 安全柱 / 标识牌统一由 buildStationComponents 构建
		}

		this.addInstanced(kit.unitBox, kit.uprightMat, uprights);
		this.addInstanced(kit.unitBox, kit.beamMat, beams);
		this.addInstanced(kit.unitBox, kit.flangeMat, flanges);
		this.addInstanced(kit.unitBox, kit.braceMat, braces);
		this.addInstanced(kit.unitBox, kit.darkMat, rivets);
		this.addInstanced(kit.unitBox, kit.hazardMat, kickplates);
		this.addInstanced(kit.unitBox, kit.railMat, rails);
		this.addInstanced(kit.unitBox, kit.sleeperMat, sleepers);
		this.addInstanced(kit.unitBox, kit.buswayMat, busways);
		this.addInstanced(kit.unitBox, kit.busbarMat, busbars);
		this.addInstanced(kit.unitBox, kit.emergencyMat, bumpers);
		this.addInstanced(kit.unitBox, kit.hazardMat, safetyPosts);
		this.addInstanced(kit.unitBox, kit.emergencyMat, emergency);
		const ghostEdges = buildBoxEdges(ghosts, CELL_BOX, 0x35507a, 0.4);
		if (ghostEdges) this.root.add(ghostEdges);
	}

	/** 把一批矩阵合并成一个 InstancedMesh（一次 Draw Call） */
	private addInstanced(
		geometry: THREE.BufferGeometry,
		material: THREE.Material,
		matrices: THREE.Matrix4[],
		shadow = true
	): void {
		if (!matrices.length) return;
		const mesh = new THREE.InstancedMesh(geometry, material, matrices.length);
		matrices.forEach((matrix, index) => mesh.setMatrixAt(index, matrix));
		mesh.instanceMatrix.needsUpdate = true;
		mesh.computeBoundingSphere();
		// 静态构件统一参与柔和阴影；玻璃/灯面等自发光构件传 false，避免投出假阴影
		mesh.castShadow = shadow;
		mesh.receiveShadow = shadow;
		this.root.add(mesh);
	}

	/** 库位层：可点击方格 + 合并边框，全部实例化 */
	private buildCellLayer(cells: Board3DCell[]): void {
		const instances: CellInstance[] = cells.map((cell) => {
			const pos = this.cellPosition(cell);
			return {
				id: cell.id,
				code: cell.code,
				x: pos.x,
				y: pos.y,
				z: pos.z,
				color: this.cellColor(cell),
				hasTask: cell.hasTask,
				aisleSign: this.aisleSignById.get(cell.aisleId) ?? 1,
			};
		});
		this.cellLayer = new CellInstances(instances, CELL_BOX);
		this.root.add(this.cellLayer.group);
	}

	/** 库位名称牌：小仓库全量显示，大仓库只显示有托盘/在途任务的库位，避免牌海 */
	private buildCellLabels(cells: Board3DCell[]): void {
		this.labelGroup = new THREE.Group();
		const targets = cells.length <= LABEL_LIMIT ? cells : cells.filter((c) => c.hasPallet || c.hasTask);
		targets.forEach((cell) => {
			const deep = Math.max(1, cell.depthNo) - 1;
			// 双深仓库：深位牌略小并向下错开，避免和前排牌重叠成一坨
			const sprite = this.buildLabelSprite(cell.code, deep > 0 ? 0.86 : 1);
			const pos = this.cellPosition(cell);
			const toward = this.aisleSignById.get(cell.aisleId) ?? 1;
			// 名称牌放在靠巷道一侧、格子下沿，避免挡住托盘与横梁
			sprite.position.set(pos.x, pos.y - CELL_H * 0.22 - deep * 0.34, pos.z + toward * (RACK_FACE_OFFSET + 0.25));
			this.labelGroup.add(sprite);
		});
		this.labelGroup.visible = this.labelsVisible;
		this.root.add(this.labelGroup);
	}

	/** Canvas 文字牌 → Sprite（始终朝向相机，远看也清楚）；scale 用于深浅位错开大小 */
	private buildLabelSprite(text: string, scale = 1): THREE.Sprite {
		const canvas = document.createElement('canvas');
		canvas.width = 256;
		canvas.height = 64;
		const ctx = canvas.getContext('2d');
		if (ctx) {
			ctx.fillStyle = 'rgba(9, 18, 30, 0.72)';
			ctx.fillRect(2, 2, 252, 60);
			ctx.strokeStyle = 'rgba(96, 164, 224, 0.85)';
			ctx.lineWidth = 2;
			ctx.strokeRect(4, 4, 248, 56);
			ctx.fillStyle = 'rgba(220, 236, 252, 0.92)';
			ctx.font = 'bold 30px "Microsoft YaHei", sans-serif';
			ctx.textAlign = 'center';
			ctx.textBaseline = 'middle';
			ctx.fillText(text, 128, 34);
		}
		const texture = new THREE.CanvasTexture(canvas);
		texture.minFilter = THREE.LinearFilter;
		const sprite = new THREE.Sprite(
			new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: false, depthWrite: false })
		);
		sprite.scale.set(0.86 * scale, 0.22 * scale, 1);
		sprite.renderOrder = 20;
		return sprite;
	}

	/**
	 * 共用堆垛机：每两排货架一台，停在中间巷道，货叉向 ±Z 伸缩即可服务左右两排。
	 * 结构 = 底车 + 行走轮 + 立柱(警示带) + 载货台 + 伸缩货叉 + 顶部警示灯。
	 */
	private buildStackers(kit: SceneKit): void {
		// 只给绑定了设备的巷道建堆垛机：未绑定设备的巷道只保留货架/库位
		for (const p of this.stackerSlots()) {
			const rows = this.stackerGroups[p] ?? [];
			if (!rows.length) continue;
			const gx = this.groupX[p] ?? 0;
			const aisleZ = this.aisleCenterZ(p);
			const home = new THREE.Vector3(HOME_X + gx, 0, aisleZ);
			// 接驳位在巷道端头输送线处：堆垛机沿 X 走到这里，货叉再侧伸到 ±Z 输送线上放/取货
			const cache = new THREE.Vector3(ZERO_X + DOCK_X_OFFSET + gx, 0, aisleZ);
			const height = Math.max(4.5, (Math.max(1, ...rows.map((r) => r.maxLayer)) + 1) * CELL_H + 1.2);
			const group = new THREE.Group();
			group.position.copy(home);

			// 底车与裙板：贴轨的重型车体，比单根细柱更像真实巷道堆垛机
			const base = new THREE.Mesh(kit.roundedBox, kit.baseMat);
			base.scale.set(2.8, 0.42, 1.42);
			base.position.y = 0.36;
			const skirt = new THREE.Mesh(kit.unitBox, kit.darkMat);
			skirt.scale.set(2.9, 0.12, 1.5);
			skirt.position.y = 0.14;

			// 行走轮：4 个圆柱压在双钢轨上（轮心 0.25、半径 0.17 → 触地点 0.08 = 轨顶）
			const wheelGeo = new THREE.CylinderGeometry(0.17, 0.17, 0.16, 16);
			wheelGeo.rotateX(Math.PI / 2);
			const wheels: THREE.Mesh[] = [];
			for (const x of [-0.95, 0.95]) {
				for (const z of [-0.5, 0.5]) {
					const wheel = new THREE.Mesh(wheelGeo, kit.darkMat);
					wheel.position.set(x, 0.25, z);
					wheels.push(wheel);
				}
			}

			// 双立柱门架：沿行走方向前后各一根，载货台在门架内升降；顶部横梁 + 斜撑闭合结构
			// 柱距 2.5：斜视角下仍能分辨两根立柱，载货台在门架内有真实间隙
			const masts = [-1.25, 1.25].map((x) => {
				const mast = new THREE.Mesh(kit.unitBox, kit.mastMat);
				mast.scale.set(0.22, height, 0.46);
				mast.position.set(x, height / 2, 0);
				return mast;
			});
			const topBeam = new THREE.Mesh(kit.unitBox, kit.mastMat);
			topBeam.scale.set(2.7, 0.26, 0.5);
			topBeam.position.set(0, height - 0.13, 0);
			const bands = [-1.25, 1.25].map((x) => {
				const band = new THREE.Mesh(kit.unitBox, kit.hazardMat);
				band.scale.set(0.25, 1.5, 0.49);
				band.position.set(x, 1.15, 0);
				return band;
			});
			const braces = [-1, 1].map((s) => {
				const brace = new THREE.Mesh(kit.unitBox, kit.braceMat);
				brace.scale.set(0.12, 1.9, 0.12);
				brace.position.set(s * 1.05, height - 1.1, 0);
				brace.rotation.z = -s * 0.42;
				return brace;
			});
			const cap = new THREE.Mesh(kit.unitBox, kit.darkMat);
			cap.scale.set(2.85, 0.14, 0.56);
			cap.position.set(0, height - 0.02, 0);
			// 门架两侧冷光灯条：勾出轮廓（Basic 材质不投影）
			const strips = [-1, 1].map((xSign) => {
				const strip = new THREE.Mesh(kit.unitBox, kit.glowMat);
				strip.scale.set(0.04, height * 0.84, 0.03);
				strip.position.set(xSign * 1.25, height * 0.48, 0.25);
				return strip;
			});

			// 旋转警示灯：圆柱灯罩 + 半透明外罩 + 底座，替代卡通橙色球
			const beaconMat = kit.beaconMat.clone();
			const beaconBase = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.22, 0.08, 16), kit.darkMat);
			beaconBase.position.set(0, height + 0.04, 0);
			const beacon = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.22, 16), beaconMat);
			beacon.position.set(0, height + 0.19, 0);
			const beaconCover = new THREE.Mesh(
				new THREE.CylinderGeometry(0.16, 0.16, 0.2, 16),
				new THREE.MeshBasicMaterial({ color: 0xffd9a0, transparent: true, opacity: 0.2, toneMapped: false })
			);
			beaconCover.position.set(0, height + 0.19, 0);
			this.beacons.push(beaconMat);

			// 载货台（升降）：金属台面 + 黄色安全边框 + 两侧护栏 + 背板，位于双立柱之间
			const carriage = new THREE.Group();
			carriage.position.y = 1; // 动画的待机高度口径，保持 1 不变
			const deck = new THREE.Mesh(kit.roundedBox, kit.railMat);
			deck.scale.set(1.86, 0.14, 1.05);
			const deckEdge = new THREE.Mesh(kit.unitBox, kit.carriageMat);
			deckEdge.scale.set(1.9, 0.05, 1.09);
			deckEdge.position.y = -0.07;
			const guards = [-1, 1].map((s) => {
				const guard = new THREE.Mesh(kit.unitBox, kit.hazardMat);
				guard.scale.set(0.08, 0.38, 1.05);
				guard.position.set(s * 0.9, 0.22, 0);
				return guard;
			});
			const back = new THREE.Mesh(kit.unitBox, kit.darkMat);
			back.scale.set(1.7, 0.56, 0.18);
			back.position.set(0, 0.32, -0.54);
			// 台面下加强梁：避免载货台看起来像一块悬浮薄板
			const stiffeners = [-0.5, 0.5].map((x) => {
				const beam = new THREE.Mesh(kit.unitBox, kit.darkMat);
				beam.scale.set(0.12, 0.12, 1.0);
				beam.position.set(x, -0.14, 0);
				return beam;
			});

			// 伸缩货叉（可向 ±Z 伸向左右两排货架）：两根叉臂 + 叉尖 + 叉座
			const fork = new THREE.Group();
			fork.position.set(0, 0.16, 0);
			// 叉臂净长受格子净深限制：格子深 - 前后立柱厚(2×0.1) - 两端余量(2×0.05)，
			// 否则叉根送到格子中心后，叉尖会戳穿前后立柱（写死 1.62 ≈ 格子深 1.7，必然穿模）
			const armLen = Math.min(1.62, CELL_BOX.d - 0.3);
			const arms = [-0.5, 0.5].map((x) => {
				const arm = new THREE.Mesh(kit.unitBox, kit.forkMat);
				arm.scale.set(0.16, 0.08, armLen);
				arm.position.set(x, 0, 0);
				return arm;
			});
			const tips = [-0.5, 0.5].map((x) => {
				const tip = new THREE.Mesh(kit.unitBox, kit.forkMat);
				tip.scale.set(0.16, 0.04, 0.18);
				tip.position.set(x, -0.02, armLen / 2 + 0.06);
				return tip;
			});
			const forkBase = new THREE.Mesh(kit.roundedBox, kit.darkMat);
			forkBase.scale.set(1.12, 0.12, 0.24);
			forkBase.position.set(0, 0, -0.72);
			fork.add(...arms, ...tips, forkBase);
			carriage.add(deck, deckEdge, ...guards, back, ...stiffeners, fork);

			// 精化构造：升降导轨贴双立柱内侧 + 检修梯踏板 + 轮毂 + 顶部导向轮
			// （均挂 group，不影响 carriage/fork 挂点与动画语义）
			const guideRails = [-1, 1].map((xSign) => {
				const rail = new THREE.Mesh(kit.unitBox, kit.forkMat);
				rail.scale.set(0.05, height * 0.96, 0.06);
				rail.position.set(xSign * 1.1, height * 0.5, 0.26);
				return rail;
			});
			const rungs: THREE.Mesh[] = [];
			for (let y = 0.55; y < height - 0.4; y += 0.46) {
				const rung = new THREE.Mesh(kit.unitBox, kit.darkMat);
				rung.scale.set(0.22, 0.025, 0.05);
				rung.position.set(0, y, 0.35);
				rungs.push(rung);
			}
			const hubGeo = new THREE.CylinderGeometry(0.09, 0.09, 0.18, 12);
			hubGeo.rotateX(Math.PI / 2);
			const hubs: THREE.Mesh[] = [];
			for (const x of [-0.95, 0.95]) {
				for (const z of [-0.5, 0.5]) {
					const hub = new THREE.Mesh(hubGeo, kit.railMat);
					hub.position.set(x, 0.25, z);
					hubs.push(hub);
				}
			}
			const guideWheels = [-1, 1].map((s) => {
				const wheel = new THREE.Mesh(hubGeo, kit.railMat);
				wheel.position.set(s * 1.25, height - 0.32, 0);
				return wheel;
			});

			// 传动细节：提升钢丝绳 + 顶部滑轮 + 行走电机箱。
			// 钢丝绳从顶梁垂到底车，滑轮贴在横梁下方，电机箱在底车后端带散热片。
			const ropeGeo = new THREE.CylinderGeometry(0.022, 0.022, height - 1.1, 6);
			const ropes = [-0.86, 0.86].map((x) => {
				const rope = new THREE.Mesh(ropeGeo, kit.railMat);
				rope.position.set(x, (height + 0.5) / 2, -0.18);
				return rope;
			});
			const pulleyGeo = new THREE.CylinderGeometry(0.19, 0.19, 0.09, 16);
			pulleyGeo.rotateX(Math.PI / 2);
			const pulleys = [-0.86, 0.86].map((x) => {
				const pulley = new THREE.Mesh(pulleyGeo, kit.forkMat);
				pulley.position.set(x, height - 0.42, -0.18);
				return pulley;
			});
			const motor = new THREE.Mesh(kit.roundedBox, kit.darkMat);
			motor.scale.set(0.78, 0.52, 0.62);
			motor.position.set(1.02, 0.78, -0.5);
			const motorFins: THREE.Mesh[] = [];
			for (let i = 0; i < 4; i++) {
				const fin = new THREE.Mesh(kit.unitBox, kit.flangeMat);
				fin.scale.set(0.04, 0.44, 0.08);
				fin.position.set(1.43, 0.78, -0.69 + i * 0.13);
				motorFins.push(fin);
			}

			group.add(
				base,
				skirt,
				...wheels,
				...hubs,
				...masts,
				topBeam,
				...bands,
				...braces,
				cap,
				...guideRails,
				...rungs,
				...guideWheels,
				...ropes,
				...pulleys,
				motor,
				...motorFins,
				...strips,
				beaconBase,
				beacon,
				beaconCover,
				carriage
			);
			group.traverse((child) => {
				const mesh = child as THREE.Mesh;
				if (!mesh.isMesh) return;
				// 发光灯条/灯罩不投影，避免地面出现假阴影
				mesh.castShadow = mesh.material !== kit.glowMat && mesh.material !== beaconMat && mesh.material !== beaconCover.material;
				mesh.receiveShadow = true;
			});
			this.root.add(group);

			// 堆垛机铭牌：贴在门架上部而不是悬空在顶上，保留设备台账名称/编码优先
			const stackerName = rows[0].stackerName || rows[0].stackerCode || `堆垛机 ${p + 1}`;
			const sign = this.buildTextPlate(stackerName, '#ffc53d', 2.0, 0.5);
			sign.position.set(0, height - 0.75, 0.32);
			group.add(sign);

			const stacker: Stacker = { group, carriage, fork, home: home.clone(), cache };
			this.stackers.set(p, stacker);
			// 左右两排货位都指向同一台堆垛机
			rows.forEach((row) => this.stackerByAisle.set(row.id, stacker));
		}
	}

	/** 货架标牌：统一挂在货架远端的顶部，与中间的堆垛机名牌错开，不会互相遮挡 */
	private buildAisleSign(aisle: Board3DAisle): void {
		const height = Math.max(4, (Math.max(1, aisle.maxLayer) + 1) * CELL_H + 1);
		const maxCol = Math.max(1, aisle.maxCol);
		const rowZ = this.rowZById.get(aisle.id) ?? 0;
		const rowX = this.rowXById.get(aisle.id) ?? 0;
		const deepSign = this.deepSignById.get(aisle.id) ?? 1;
		const relation = !aisle.stackerDeviceId
			? ' 未绑定堆垛机'
			: aisle.relatedRowNo
				? ` 关联第${aisle.relatedRowNo}排`
				: '';
		const plate = this.buildTextPlate(`${aisle.code} · 第${aisle.rowNo ?? 1}排${relation}`, '#3f8ee8', 3.4, 0.85);
		plate.position.set(ZERO_X + rowX + maxCol * CELL_W + 1.4, height + 0.8, rowZ + deepSign * 1.4);
		this.root.add(plate);
	}

	/**
	 * 站点组件：滚筒输送机 + 缓存地台 + 安全护栏 + 工业标识牌。
	 * 全部按部件类型批量实例化，Draw Call 不随巷道数增长；
	 * 缓存台顶面 y≈0.21，与 cachePalletPos() 的托盘落位 0.22 保持一致。
	 */
	private buildStationComponents(kit: SceneKit): void {
		const frameMat = new THREE.MeshStandardMaterial({
			color: 0x4b5563,
			metalness: 0.8,
			roughness: 0.4,
			map: createBrushedMetalTexture(),
			normalMap: kit.uprightMat.normalMap,
			normalScale: new THREE.Vector2(0.3, 0.3),
		});
		const hazardMat = new THREE.MeshStandardMaterial({
			map: createHazardStripeTexture(),
			roughness: 0.78,
			metalness: 0.05,
		});
		const blackMat = new THREE.MeshStandardMaterial({ color: 0x171b21, metalness: 0.7, roughness: 0.42 });
		const signBackMat = new THREE.MeshStandardMaterial({ color: 0x2b3542, metalness: 0.85, roughness: 0.38 });

		// 按部件类型收集矩阵，最后统一实例化
		const frames: THREE.Matrix4[] = [];
		const drums: THREE.Matrix4[] = [];
		const bearings: THREE.Matrix4[] = [];
		const legs: THREE.Matrix4[] = [];
		const feet: THREE.Matrix4[] = [];
		const chains: THREE.Matrix4[] = [];
		const motors: THREE.Matrix4[] = [];
		const fins: THREE.Matrix4[] = [];
		const posts: THREE.Matrix4[] = [];
		const flanges: THREE.Matrix4[] = [];
		const rails: THREE.Matrix4[] = [];
		const signBacks: THREE.Matrix4[] = [];
		const signPoles: THREE.Matrix4[] = [];
		const brackets: THREE.Matrix4[] = [];

		// 两条接驳线沿 X 摆放于巷道端头两侧，滚筒轴向沿 Z（垂直于输送方向）
		const drumGeo = new THREE.CylinderGeometry(0.095, 0.095, 2.02, 14);
		drumGeo.rotateX(Math.PI / 2);
		const bearingGeo = new THREE.CylinderGeometry(0.055, 0.055, 0.09, 10);
		bearingGeo.rotateX(Math.PI / 2);
		const postGeo = new THREE.CylinderGeometry(0.09, 0.09, 1.2, 12);
		const flangeGeo = new THREE.CylinderGeometry(0.19, 0.19, 0.05, 14);
		const poleGeo = new THREE.CylinderGeometry(0.035, 0.035, 2.4, 10);
		const motorGeo = new THREE.CylinderGeometry(0.18, 0.18, 0.52, 16);
		motorGeo.rotateZ(Math.PI / 2);

		for (const p of this.stackerSlots()) {
			const gx = this.groupX[p] ?? 0;
			const az = this.aisleCenterZ(p);
			// 真实 AS/RS 巷道端头布局：堆垛机沿 X 在中间巷道行走，两侧是货架；
			// 出入库接驳线沿 X 摆放在巷道口左右两块空地（用户红框位置），各送一侧托盘，
			// 绝不再横在堆垛机正前方挡住行走轨道。缓存台留在巷道中心，业务口径不动。
			const conveyors = [
				{ side: -1, text: '入库', bg: '#1f8a4c' }, // -Z 侧（默认机位左侧）
				{ side: 1, text: '出库', bg: '#b5651d' }, // +Z 侧（默认机位右侧）
			];

			for (const c of conveyors) {
				// 输送线中心：X 落在巷道口外（与堆垛机待机位同段），Z 落在巷道两侧空地
				const tx = ZERO_X + DOCK_X_OFFSET + gx;
				const tz = az + c.side * DOCK_Z_OFFSET;

				// 输送线：深灰圆角底座 + 两侧折弯侧板遮挡滚筒端部 + 下方贯穿加强筋
				frames.push(matrixOf(tx, 0.15, tz, 7.0, 0.3, 2.3));
				frames.push(matrixOf(tx, 0.53, tz - 1.14, 7.0, 0.44, 0.14));
				frames.push(matrixOf(tx, 0.53, tz + 1.14, 7.0, 0.44, 0.14));
				frames.push(matrixOf(tx, 0.34, tz - 0.58, 6.8, 0.1, 0.12));
				frames.push(matrixOf(tx, 0.34, tz + 0.58, 6.8, 0.1, 0.12));
				// 滚筒均匀 9 根沿 X 排列，两端轴承藏在侧板内侧，不再"穿过方块"
				for (let i = 0; i < 9; i++) {
					const x = tx - 2.8 + i * 0.7;
					drums.push(matrixOf(x, 0.52, tz, 1, 1, 1));
					bearings.push(matrixOf(x, 0.52, tz - 1.02, 1, 1, 1));
					bearings.push(matrixOf(x, 0.52, tz + 1.02, 1, 1, 1));
				}
				for (const lx of [tx - 2.6, tx + 2.6]) {
					for (const lz of [tz - 0.85, tz + 0.85]) {
						legs.push(matrixOf(lx, 0.16, lz, 1, 1, 1));
						feet.push(matrixOf(lx, 0.025, lz, 0.34, 0.05, 0.34));
					}
				}
				// 侧面传动链条 + 驱动电机 + 散热鳍片
				chains.push(matrixOf(tx, 0.42, tz + 1.225, 6.6, 0.05, 0.035));
				chains.push(matrixOf(tx, 0.62, tz - 1.225, 6.6, 0.05, 0.035));
				motors.push(matrixOf(tx + 3.45, 0.44, tz + 1.2, 1, 1, 1));
				for (let i = 0; i < 5; i++) fins.push(matrixOf(tx + 3.23 + i * 0.11, 0.44, tz + 1.2, 0.03, 0.34, 0.34));

				// 安全柱：每条输送线外端两侧一组；法兰盘 + 黑黄条纹 + 横杆
				const postX = tx - 3.5;
				for (const sz of [tz - 1.5, tz + 1.5]) {
					flanges.push(matrixOf(postX, 0.025, sz, 1, 1, 1));
					posts.push(matrixOf(postX, 0.62, sz, 1, 1, 1));
				}
				rails.push(matrixOf(postX, 1.02, tz, 0.06, 0.06, 3.0));

				// 标识牌：CanvasTexture 印面 + 金属背板 + 立杆 + 支架，牌面朝 +Z
				const sx = tx + 3.0;
				const sz = tz + 0.95;
				signBacks.push(matrixOf(sx, 2.1, sz, 2.02, 0.68, 0.08));
				signPoles.push(matrixOf(sx - 1.0, 1.05, sz, 1, 1, 1));
				brackets.push(matrixOf(sx - 0.9, 2.1, sz, 0.28, 0.06, 0.06));
				const face = new THREE.Mesh(
					new THREE.PlaneGeometry(1.9, 0.6),
					new THREE.MeshBasicMaterial({
						map: createIndustrialSignTexture(c.text, c.bg, '#ffffff'),
						side: THREE.DoubleSide,
					})
				);
				face.position.set(sx, 2.1, sz + 0.05);
				this.root.add(face);
			}

			// 旧的巷道中央缓存地台已移除：出入库接驳改到两侧输送线后，
			// 它孤零零立在轨道中间既无业务作用又显得多余，货现在直接放输送台。
		}

		// 贴地黄黑警示带：PlaneGeometry 抬到 0.012，磨损斜纹贴图
		const hazardPlaneMat = new THREE.MeshStandardMaterial({
			map: createHazardStripeTexture(),
			roughness: 0.82,
			metalness: 0.04,
			polygonOffset: true,
			polygonOffsetFactor: -1,
		});
		const bandGeo = new THREE.PlaneGeometry(1, 1);
		for (const p of this.stackerSlots()) {
			const gx = this.groupX[p] ?? 0;
			const az = this.aisleCenterZ(p);
			const tx = ZERO_X + DOCK_X_OFFSET + gx;
			for (const [bx, bz, bw, bd] of [
				[tx, az - DOCK_Z_OFFSET - 1.55, 7.4, 0.28],
				[tx, az - DOCK_Z_OFFSET + 1.55, 7.4, 0.28],
				[tx, az + DOCK_Z_OFFSET - 1.55, 7.4, 0.28],
				[tx, az + DOCK_Z_OFFSET + 1.55, 7.4, 0.28],
			]) {
				const band = new THREE.Mesh(bandGeo, hazardPlaneMat);
				band.rotation.x = -Math.PI / 2;
				band.position.set(bx, 0.012, bz);
				band.scale.set(bw, bd, 1);
				band.receiveShadow = true;
				this.root.add(band);
			}
		}

		this.addInstanced(kit.roundedBox, frameMat, frames);
		this.addInstanced(drumGeo, kit.rollerMat, drums);
		this.addInstanced(bearingGeo, kit.railMat, bearings);
		this.addInstanced(postGeo, hazardMat, posts);
		this.addInstanced(flangeGeo, kit.flangeMat, flanges);
		this.addInstanced(kit.unitBox, blackMat, legs);
		this.addInstanced(kit.roundedBox, blackMat, feet);
		this.addInstanced(kit.unitBox, blackMat, chains);
		this.addInstanced(motorGeo, blackMat, motors);
		this.addInstanced(kit.unitBox, kit.flangeMat, fins);
		this.addInstanced(kit.unitBox, blackMat, rails);
		this.addInstanced(kit.roundedBox, signBackMat, signBacks);
		this.addInstanced(poleGeo, kit.railMat, signPoles);
		this.addInstanced(kit.unitBox, kit.railMat, brackets);
	}

	/** Canvas 文字牌（不透明底板 + 描边），用于巷道牌与出入库口牌 */
	private buildTextPlate(text: string, color: string, width: number, height: number): THREE.Mesh {
		const canvas = document.createElement('canvas');
		canvas.width = 512;
		canvas.height = 128;
		const ctx = canvas.getContext('2d');
		if (ctx) {
			ctx.fillStyle = '#0d1626';
			ctx.fillRect(0, 0, 512, 128);
			ctx.strokeStyle = color;
			ctx.lineWidth = 8;
			ctx.strokeRect(6, 6, 500, 116);
			ctx.fillStyle = color;
			ctx.font = 'bold 52px "Microsoft YaHei", sans-serif';
			ctx.textAlign = 'center';
			ctx.textBaseline = 'middle';
			ctx.fillText(text, 256, 66);
		}
		const mesh = new THREE.Mesh(
			new THREE.PlaneGeometry(width, height),
			new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(canvas), side: THREE.DoubleSide, transparent: true })
		);
		return mesh;
	}

	/** 贴地巷道编号：透明底描边字，俯视可读又不像一块黑板压在地面上 */
	private buildFloorMark(text: string, color: string, width: number, height: number): THREE.Mesh {
		const canvas = document.createElement('canvas');
		canvas.width = 256;
		canvas.height = 128;
		const ctx = canvas.getContext('2d');
		if (ctx) {
			ctx.clearRect(0, 0, 256, 128);
			ctx.fillStyle = color;
			ctx.font = 'bold 88px "Microsoft YaHei", sans-serif';
			ctx.textAlign = 'center';
			ctx.textBaseline = 'middle';
			ctx.fillText(text, 128, 68);
		}
		const mesh = new THREE.Mesh(
			new THREE.PlaneGeometry(width, height),
			new THREE.MeshBasicMaterial({
				map: new THREE.CanvasTexture(canvas),
				transparent: true,
				depthWrite: false,
				side: THREE.DoubleSide,
				toneMapped: false,
			})
		);
		mesh.rotation.x = -Math.PI / 2;
		return mesh;
	}

	/** 选中高亮框（半透明面 + 边框），只建一次，选中时挪过去 */
	private buildSelectionBox(): THREE.Group {
		const group = new THREE.Group();
		const geo = new THREE.BoxGeometry(CELL_BOX.w * 1.06, CELL_BOX.h * 1.06, CELL_BOX.d * 1.06);
		const face = new THREE.Mesh(
			geo,
			new THREE.MeshBasicMaterial({ color: 0x61d7ff, transparent: true, opacity: 0.12, depthWrite: false })
		);
		const edges = new THREE.LineSegments(
			new THREE.EdgesGeometry(geo),
			new THREE.LineBasicMaterial({ color: 0x61d7ff, transparent: true, opacity: 0.95 })
		);
		group.add(face, edges);
		group.visible = false;
		return group;
	}

	private focusCamera(): void {
		this.controls.target.copy(this.center).multiplyScalar(SCALE);
		this.setView('persp');
	}

	/**
	 * 格子世界坐标：X=列(ColNo)，Y=层(LayerNo)，Z=排中心 + 深位方向 × 前后位。
	 * 两排货架围绕 Z=0 对称，中间是共用巷道；深位朝远离巷道的一侧扩展。
	 */
	private cellPosition(cell: Board3DCell): THREE.Vector3 {
		const rowZ = this.rowZById.get(cell.aisleId) ?? 0;
		const rowX = this.rowXById.get(cell.aisleId) ?? 0;
		const deepSign = this.deepSignById.get(cell.aisleId) ?? 1;
		return new THREE.Vector3(
			ZERO_X + rowX + Math.max(1, cell.colNo) * CELL_W,
			BASE_Y + Math.max(1, cell.layerNo) * CELL_H,
			rowZ + deepSign * (Math.max(1, cell.depthNo) - 1) * DEPTH_GAP
		);
	}

	/** 容器外观：把快照里的类型/尺寸转成托盘层参数（缺失按标准托盘绘制） */
	private cellStyle(cell: Board3DCell): PalletStyle {
		return {
			type: cell.containerType ?? 1,
			long: cell.containerLong,
			wide: cell.containerWide,
			height: cell.containerHeight,
		};
	}

	/** 托盘在库位里的落位（格子中心偏下，托盘底面中心） */
	private cellPalletPos(cell: Board3DCell): THREE.Vector3 {
		const pos = this.cellPosition(cell);
		pos.y -= PALLET_DROP;
		return pos;
	}

	private cellColor(cell: Board3DCell): number {
		if (cell.status === 'DISABLED') return 0xd85c5c;
		if (cell.status === 'LOCKED') return 0xb07ad8;
		if (cell.hasTask) return 0xffc53d;
		// 缓存位（零点库位）：青色，和普通库位/托盘区分开
		if (cell.locationType === 'CACHE') return 0x2fd6ff;
		// 有托盘：有物料=青绿，空托盘=琥珀（与托盘层的「托盘/货箱」双口径一致）
		if (cell.hasPallet) return cell.hasCargo === false || cell.loadLevel === 0 ? 0xb08a4a : 0x2fa872;
		// 空闲库位不亮灯：真实货位没有 LED，只让有货/任务/异常库位发光，避免满屏蓝线
		return 0x17293c;
	}
	// endregion

	// region 动画
	/** 任务目标格子：入库看目标位，出库/移库看源位 */
	private findTaskCell(task: Board3DTask): Board3DCell | undefined {
		const id = task.optType === 0 ? task.targetLocationId : task.sourceLocationId;
		return id ? this.cells.get(id) : undefined;
	}

	/** 行走 → 升降 → 伸叉（货叉挂在载货台下，升降自动带着货叉） */
	private async moveToCell(stacker: Stacker, cell: Board3DCell): Promise<void> {
		const pos = this.cellPosition(cell);
		const palletY = pos.y - PALLET_DROP;
		// 货叉面高度 = 载货台 y + 0.16(货叉中心) + 0.06(半厚)，让托盘底面正好落在货叉上
		const carriageY = palletY - 0.22;
		await this.moveTo(stacker.group, new THREE.Vector3(pos.x, 0, stacker.home.z), 1100);
		await this.moveTo(stacker.carriage, new THREE.Vector3(0, carriageY, 0), 800);
		await this.moveTo(stacker.fork, new THREE.Vector3(0, 0, pos.z - stacker.home.z), 600);
	}

	/** 移库放货：货叉收回 → 行走到目标列 → 升降 → 伸叉放货 → 托盘落到目标位 */
	private async putDownAt(stacker: Stacker, source: Board3DCell, targetId: number): Promise<void> {
		const target = this.cells.get(targetId);
		if (!target) return;
		const pos = this.cellPosition(target);
		const carriageY = pos.y - PALLET_DROP - 0.22;
		await this.moveTo(stacker.fork, new THREE.Vector3(0, 0, 0), 400);
		await this.moveTo(stacker.group, new THREE.Vector3(pos.x, 0, stacker.home.z), 900);
		await this.moveTo(stacker.carriage, new THREE.Vector3(0, carriageY, 0), 700);
		await this.moveTo(stacker.fork, new THREE.Vector3(0, 0, pos.z - stacker.home.z), 600);
		// 放货：源实例回收，目标位生成新实例（装载分档/容器外观沿用货叉上的托盘）
		this.palletLayer?.remove(source.id);
		const drop = this.cellPalletPos(target);
		this.palletLayer?.upsert(target.id, drop.x, drop.y, drop.z, this.carryLevel, this.carryStyle ?? {});
		this.clearCarry();
	}

	/** 叉臂收回 → 载货台下降 → 整机退回默认待机位 */
	private async retract(stacker: Stacker): Promise<void> {
		await this.moveTo(stacker.fork, new THREE.Vector3(0, 0, 0), 500);
		await this.moveTo(stacker.carriage, new THREE.Vector3(0, 1, 0), 700);
		await this.moveTo(stacker.group, stacker.home.clone(), 1000);
	}

	/**
	 * 任务「设备操作已完成(3)」/「回调执行完(4)」后，堆垛机退回默认待机位（操作台原点）。
	 * 幂等：已经在原点时直接返回，避免状态 3 和 4 重复播放同一段退移动画。
	 */
	async returnHome(task: Board3DTask): Promise<void> {
		const cell = this.findTaskCell(task);
		const stacker = cell && this.stackerByAisle.get(cell.aisleId);
		if (!stacker || this.playing) return;
		// 原点判定：整机在默认位 + 货叉收回 + 载货台降到取货高度
		const atHome =
			stacker.group.position.distanceTo(stacker.home) < 0.02 &&
			Math.abs(stacker.fork.position.z) < 0.02 &&
			Math.abs(stacker.carriage.position.y - 1) < 0.05;
		if (atHome) return;
		this.playing = true;
		try {
			this.stage('退回操作台原点', 35);
			await this.retract(stacker);
			this.stage('已退回操作台原点', 100);
		} finally {
			this.playing = false;
		}
	}

	/**
	 * 接驳位托盘落位：堆垛机已走到巷道端头（cache.x），货叉侧伸到 ±Z 的输送线上。
	 * side=-1 → 入库线（-Z），side=1 → 出库线（+Z）；y 对齐滚筒顶。
	 */
	private cachePalletPos(stacker: Stacker, side: number): THREE.Vector3 {
		return new THREE.Vector3(stacker.cache.x, DOCK_PALLET_Y, stacker.cache.z + side * DOCK_Z_OFFSET);
	}

	/**
	 * 空载走到巷道端头接驳位 → 货叉侧伸到输送线上，准备放/取托盘。
	 * 行走时货叉收拢、载货台降到接驳高度；到位后再伸叉，避免边走边伸叉穿过货架。
	 */
	private async moveToCache(stacker: Stacker, side: number): Promise<void> {
		await this.moveTo(stacker.fork, new THREE.Vector3(0, 0, 0), 450);
		await this.moveTo(stacker.group, new THREE.Vector3(stacker.cache.x, 0, stacker.cache.z), 1100);
		await this.moveTo(stacker.carriage, new THREE.Vector3(0, DOCK_CARRIAGE_Y, 0), 700);
		await this.moveTo(stacker.fork, new THREE.Vector3(0, 0, side * DOCK_Z_OFFSET), 650);
	}

	/** 入库线上放一个待入库托盘（固定槽位 CACHE_ID，不占真实库位） */
	private ensureCachePallet(stacker: Stacker, level: number, style?: PalletStyle, side = -1): void {
		const pos = this.cachePalletPos(stacker, side);
		this.palletLayer?.upsert(CACHE_ID, pos.x, pos.y, pos.z, level, style ?? {});
	}

	/** 从缓存位取货：缓存托盘收回，改用目标库位 Id 的实例跟随货叉 */
	private attachCarryFromCache(stacker: Stacker, cellId: number, level: number, style?: PalletStyle): void {
		this.palletLayer?.remove(CACHE_ID);
		this.palletLayer?.remove(cellId);
		this.carryId = cellId;
		this.carryFork = stacker.fork;
		// level=0 时只画托盘；有物料时按 1/2/3 画对应高度的货箱
		this.carryLevel = level;
		this.carryStyle = style ?? {};
		// 先创建实例再逐帧 move，保证 syncCarry 能找到这个槽位
		this.palletLayer?.upsert(cellId, 0, 0, 0, this.carryLevel, this.carryStyle);
		this.syncCarry();
	}

	/** 只收叉，不改载货台高度（出库取货后先退叉再行走） */
	private async retractFork(stacker: Stacker): Promise<void> {
		await this.moveTo(stacker.fork, new THREE.Vector3(0, 0, 0), 450);
	}

	/** 出库放货：货叉已伸到出库线，托盘实例落到输送台上，清空搬运状态 */
	private dropCarryToCache(stacker: Stacker, side = 1): void {
		const level = this.carryLevel;
		const style = this.carryStyle ?? {};
		if (this.carryId !== null) this.palletLayer?.remove(this.carryId);
		const pos = this.cachePalletPos(stacker, side);
		this.palletLayer?.upsert(CACHE_ID, pos.x, pos.y, pos.z, level, style);
		this.clearCarry();
	}

	/** 库位取货：托盘实例改由货叉领着走（不重建 Mesh，只逐帧改矩阵） */
	private takeFromCell(stacker: Stacker, cell: Board3DCell, level: number, style?: PalletStyle): void {
		this.carryId = cell.id;
		this.carryFork = stacker.fork;
		// 空托盘只搬托盘；有物料按快照分档连货箱一起搬
		this.carryLevel = level;
		this.carryStyle = style ?? this.cellStyle(cell);
	}

	/** 放货到库位：托盘从货叉落到格子，仅改实例矩阵 */
	private dropCarryToCell(cell: Board3DCell): void {
		const pos = this.cellPalletPos(cell);
		if (this.carryId !== null) {
			this.palletLayer?.upsert(this.carryId, pos.x, pos.y, pos.z, this.carryLevel, this.carryStyle ?? {});
		}
		this.clearCarry();
	}

	/** 每帧把正在搬运的托盘实例对齐到货叉（货叉世界坐标 + 托盘底面偏移） */
	private syncCarry(): void {
		if (this.carryId === null || !this.carryFork) return;
		const pos = new THREE.Vector3();
		this.carryFork.getWorldPosition(pos);
		// getWorldPosition 含 root.scale(SCALE)，而实例矩阵是 root 局部坐标：
		// 不转回局部会让托盘按 SCALE 倍偏移，搬运时飞出库位/货架（放大后才暴露）
		this.root.worldToLocal(pos);
		// 逐帧只改位置（move），装载分档由 carryLevel 保存在托盘层，不会被刷成空托盘
		this.palletLayer?.move(this.carryId, pos.x, pos.y + 0.06, pos.z);
	}

	private clearCarry(): void {
		this.carryId = null;
		this.carryFork = null;
		this.carryLevel = 0;
		this.carryStyle = null;
	}

	/** 串行补间：同一时刻只有一个 tween，避免多段动画互相抢占 */
	private moveTo(obj: THREE.Object3D, to: THREE.Vector3, duration: number): Promise<void> {
		return new Promise((resolve) => {
			this.tween = { obj, from: obj.position.clone(), to, start: performance.now(), duration, resolve };
		});
	}

	private stepTween(now: number): void {
		const t = this.tween;
		if (!t) return;
		const p = Math.min(1, (now - t.start) / t.duration);
		const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
		t.obj.position.lerpVectors(t.from, t.to, eased);
		if (p >= 1) {
			this.tween = null;
			t.resolve();
		}
	}

	/** 相机补间：视角切换平滑过渡 */
	private tweenCameraTo(toPos: THREE.Vector3, toTarget: THREE.Vector3, duration = 700): void {
		this.camTween = {
			fromPos: this.camera.position.clone(),
			toPos,
			fromTarget: this.controls.target.clone(),
			toTarget,
			start: performance.now(),
			duration,
		};
	}

	private stepCamTween(now: number): void {
		const t = this.camTween;
		if (!t) return;
		const p = Math.min(1, (now - t.start) / t.duration);
		const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
		this.camera.position.lerpVectors(t.fromPos, t.toPos, eased);
		this.controls.target.lerpVectors(t.fromTarget, t.toTarget, eased);
		if (p >= 1) this.camTween = null;
	}
	// endregion

	// region 拾取
	/** 按下点：用于区分「拖拽旋转视角」与「单击」（OrbitControls 松手时浏览器仍会派发 click） */
	private downPoint = { x: 0, y: 0 };

	private handlePointerDown = (event: PointerEvent): void => {
		this.downPoint = { x: event.clientX, y: event.clientY };
	};

	/** 点击格子/托盘：Raycaster 命中实例 → userData 换回库位 → 回调页面弹详情；
	 * 未命中（点空白/地面/货架）→ 回调 onBlankClick 关闭详情弹框；
	 * 按下到松开位移 > 5px 视为拖拽旋转视角，不触发任何点击行为（防转视角误关/误开弹框） */
	private handleClick = (event: MouseEvent): void => {
		if (Math.hypot(event.clientX - this.downPoint.x, event.clientY - this.downPoint.y) > 5) return;
		const picked = this.pick(event);
		if (picked) {
			this.onCellClick(picked.cell, picked.point);
			return;
		}
		this.onBlankClick?.();
	};

	/** 移动时更新光标与原生 title，悬停即可看到库位码（不额外建 DOM/精灵） */
	private handlePointerMove = (event: PointerEvent): void => {
		const now = performance.now();
		if (now - this.lastHoverAt < 80) return;
		this.lastHoverAt = now;
		const picked = this.pick(event);
		this.renderer.domElement.style.cursor = picked ? 'pointer' : 'default';
		this.renderer.domElement.title = picked ? `库位 ${picked.cell.code}（点击查看详情）` : '';
	};

	private lastHoverAt = 0;

	/** 统一拾取：库位方格 + 托盘底面 + 货箱，三者都能点中同一个库位 */
	private pick(event: MouseEvent | PointerEvent): { cell: Board3DCell; point: { x: number; y: number } } | null {
		const rect = this.renderer.domElement.getBoundingClientRect();
		this.pointer.set(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1);
		this.raycaster.setFromCamera(this.pointer, this.camera);
		const targets: THREE.Object3D[] = [];
		if (this.cellLayer) targets.push(this.cellLayer.hitMesh);
		if (this.palletLayer) targets.push(this.palletLayer.palletMesh, this.palletLayer.feetMesh, this.palletLayer.deckMesh, this.palletLayer.cargoMesh);
		const hit = this.raycaster.intersectObjects(targets, false)[0];
		if (!hit || hit.instanceId === undefined) return null;
		const ids = hit.object.userData.cellIds as number[] | undefined;
		const id = ids?.[hit.instanceId] ?? 0;
		const cell = id ? this.cells.get(id) : undefined;
		if (!cell) return null;
		return { cell, point: { x: event.clientX - rect.left, y: event.clientY - rect.top } };
	}
	// endregion

	/** 释放单个对象树的几何体/材质/贴图 */
	private disposeObject(obj: THREE.Object3D): void {
		obj.traverse((child) => {
			const mesh = child as THREE.Mesh;
			mesh.geometry?.dispose();
			const mat = mesh.material as THREE.Material | THREE.Material[] | undefined;
			const materials = Array.isArray(mat) ? mat : mat ? [mat] : [];
			materials.forEach((m) => {
				(m as THREE.MeshStandardMaterial).map?.dispose();
				m.dispose();
			});
		});
	}
}

/** 构造「平移 + 缩放」矩阵（静态构件共用单位立方体，按需缩放即可复用几何体） */
function matrixOf(x: number, y: number, z: number, sx = 1, sy = 1, sz = 1): THREE.Matrix4 {
	const obj = new THREE.Object3D();
	obj.position.set(x, y, z);
	obj.scale.set(sx, sy, sz);
	obj.updateMatrix();
	return obj.matrix.clone();
}

/** 构造「平移 + Z 轴旋转 + 缩放」矩阵，用于货架斜撑等细节构件 */
function matrixRotZ(x: number, y: number, z: number, sx: number, sy: number, sz: number, rz: number): THREE.Matrix4 {
	const obj = new THREE.Object3D();
	obj.position.set(x, y, z);
	obj.rotation.z = rz;
	obj.scale.set(sx, sy, sz);
	obj.updateMatrix();
	return obj.matrix.clone();
}
