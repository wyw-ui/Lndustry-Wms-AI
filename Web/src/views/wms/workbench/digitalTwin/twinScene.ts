// 工业级写实数字孪生场景。
// 数据来源分层：库位/巷道 = WMS 真实快照；厂房/设备/货物 = 全程序化 PBR 建模；
// 动作/路线 = 实时联动仿真（TwinFlow，可编程设备动作接口）或软件仿真 schedule 时间轴回放。
// 只负责建模/渲染/联动仿真，不调业务接口、不写业务数据。
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { HDRLoader } from 'three/examples/jsm/loaders/HDRLoader.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { CELL_W, PALLET_DROP } from '../rack3d/dimensions';
import type { Board3DState, Board3DCell } from '../rack3d/types';
import { createTwinTextures, type TwinTextures } from './twinTextures';
import { createTwinMaterials, TwinKit, disposeObject, type TwinMaterials } from './twinMaterials';
import { buildHall } from './twinHall';
import { computeRackLayout, buildRacks, type RackBuild } from './twinRacks';
import { buildEquipment, createStackerRig, createAgvRig, type EquipmentBuild, type StackerRig, type AgvRig } from './twinEquipment';
import { AGV, ROBOT, STACKER_CARRY_Y } from './twinLayout';
import { TwinFlow, type TwinDeviceAction } from './twinFlow';

export interface TwinScheduleItem {
	wave_no: string;
	order_numbers: string[];
	device_code: string;
	agv_id: string;
	arrive_minute: number;
	start_minute: number;
	stacker_finish_minute: number;
	finish_minute: number;
	wait_stacker_minutes: number;
	wait_agv_minutes: number;
	duration_minutes: number;
	pick_codes: string[];
}

/** MAPF 仿真结果（软件模型，data_source=simulation） */
export interface TwinMapfResult {
	ok: boolean;
	data_source: string;
	agent_count: number;
	makespan: number;
	wait_steps_total: number;
	congested_cells: number;
	grid_size?: [number, number];
	congestion_hotspots: Array<{ grid: [number, number]; location_codes: string[]; pass_count: number }>;
	paths: Record<string, [number, number][]>;
	goals: Array<{ agv_id: string; location_code: string; grid: [number, number] }>;
}

/** 把 MAPF 平面网格坐标映射到场景世界坐标（对齐 AGV 环线主通道走廊） */
export function mapfGridToWorld(grid: [number, number], gridSize: [number, number]): [number, number] {
	const [row, col] = grid;
	const centerZ = (AGV.laneOutZ + AGV.laneBackZ) / 2;
	return [-26 + col * CELL_W, centerZ + (row - (gridSize[0] - 1) / 2) * 1.15];
}

const COLOR = {
	idle: 0x2f8fb5,
	queued: 0xf2b21c,
	stacker: 0x38bdf8,
	agv: 0x4ade80,
	done: 0x1f7a4d,
};

const seg = (v: number, a: number, b: number): number => {
	const t = Math.min(1, Math.max(0, (v - a) / Math.max(1e-5, b - a)));
	return t * t * (3 - 2 * t);
};
const lerp = THREE.MathUtils.lerp;

export class TwinScene {
	readonly scene = new THREE.Scene();
	readonly camera = new THREE.PerspectiveCamera(50, 1, 0.1, 600);
	readonly renderer: THREE.WebGLRenderer;
	readonly composer: EffectComposer;
	private readonly controls: OrbitControls;
	private readonly root = new THREE.Group();
	private readonly dynGroup = new THREE.Group();
	private readonly mapfGroup = new THREE.Group();
	private readonly textures: TwinTextures;
	private readonly mats: TwinMaterials;
	private readonly kit: TwinKit;
	private readonly hall: THREE.Group;
	private readonly equip: EquipmentBuild;
	private rackBuild: RackBuild | null = null;
	private readonly cellPositions = new Map<string, THREE.Vector3>();
	private readonly cellsByCode = new Map<string, Board3DCell>();
	private readonly stackers = new Map<string, StackerRig>();
	private readonly agvs = new Map<string, AgvRig>();
	private readonly agvOrder: string[] = [];
	private taskRoutes: Array<{ mesh: THREE.Mesh; item: TwinScheduleItem }> = [];
	private readonly raycaster = new THREE.Raycaster();
	private readonly pointer = new THREE.Vector2();
	private downPoint = { x: 0, y: 0 };
	/** 点击库位 / 点击空白：由页面绑定，用于展示库位信息卡 */
	onCellClick?: (cell: Board3DCell) => void;
	onBlankClick?: () => void;
	private schedule: TwinScheduleItem[] = [];
	private mapf: TwinMapfResult | null = null;
	/** 实时联动控制器：无仿真 schedule 时持续运行完整物料流闭环；有 schedule 时为 null（切时间轴回放） */
	private flow: TwinFlow | null = null;
	private minute = 0;
	private playing = false;
	private disposed = false;
	private readonly resizeObserver: ResizeObserver;
	private envRT: THREE.WebGLRenderTarget | null = null;
	private lastFrame = performance.now();

	constructor(private readonly container: HTMLElement) {
		const width = container.clientWidth || 960;
		const height = container.clientHeight || 540;
		this.camera.aspect = width / height;
		this.camera.updateProjectionMatrix();
		const pixelRatio = Math.min(window.devicePixelRatio || 1, 1.5);
		this.renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'high-performance', preserveDrawingBuffer: true });
		this.renderer.setPixelRatio(pixelRatio);
		this.renderer.setSize(width, height);
		this.renderer.outputColorSpace = THREE.SRGBColorSpace;
		this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
		this.renderer.toneMappingExposure = 0.92;
		this.renderer.shadowMap.enabled = true;
		this.renderer.shadowMap.type = THREE.PCFShadowMap;
		container.appendChild(this.renderer.domElement);

		this.textures = createTwinTextures(this.renderer.capabilities.getMaxAnisotropy());
		this.mats = createTwinMaterials(this.textures);
		this.kit = new TwinKit(this.mats);

		this.scene.background = new THREE.Color(0x0a1a2b);
		this.scene.add(this.root);
		this.root.add(this.dynGroup, this.mapfGroup);

		// 后期链路：HalfFloat MSAA 缓冲 → 场景 → 泛光 → ACES/sRGB 输出
		const rt = new THREE.WebGLRenderTarget(width * pixelRatio, height * pixelRatio, {
			type: THREE.HalfFloatType,
			samples: 4,
		});
		this.composer = new EffectComposer(this.renderer, rt);
		this.composer.setPixelRatio(pixelRatio);
		this.composer.setSize(width, height);
		this.composer.addPass(new RenderPass(this.scene, this.camera));
		this.composer.addPass(new UnrealBloomPass(new THREE.Vector2(width, height), 0.24, 0.45, 1.0));
		this.composer.addPass(new OutputPass());

		// 环境光照：先烘焙室内环境兜底，HDRI 到达后替换
		const pmrem = new THREE.PMREMGenerator(this.renderer);
		const room = new RoomEnvironment();
		this.envRT = pmrem.fromScene(room, 0.04);
		this.scene.environment = this.envRT.texture;
		this.scene.environmentIntensity = 0.5;
		room.dispose();
		new HDRLoader().load(
			'/env/small_hangar_01_1k.hdr',
			(hdr) => {
				if (this.disposed) {
					hdr.dispose();
					pmrem.dispose();
					return;
				}
				const rtEnv = pmrem.fromEquirectangular(hdr);
				hdr.dispose();
				pmrem.dispose();
				const old = this.envRT;
				this.envRT = rtEnv;
				this.scene.environment = rtEnv.texture;
				old?.dispose();
			},
			undefined,
			() => {
				pmrem.dispose();
			}
		);

		this.camera.position.set(-35.7, 12.0, 22.4);
		this.controls = new OrbitControls(this.camera, this.renderer.domElement);
		this.controls.enableDamping = true;
		this.controls.dampingFactor = 0.07;
		this.controls.maxPolarAngle = Math.PI / 2 - 0.03;
		this.controls.minDistance = 5;
		this.controls.maxDistance = 170;
		this.setViewPreset('overview');

		this.buildLighting();

		// 静态：工业厂房 + 工艺设备（输送线/检验台/机械手码垛单元/暂存区/AGV 环线）
		const hall = buildHall(this.mats, this.textures, this.kit);
		this.hall = hall.group;
		this.root.add(this.hall);
		for (const [x, y, z] of hall.lightSpots) {
			const pt = new THREE.PointLight(0xfff1d8, 16, 30, 2);
			pt.position.set(x, y, z);
			this.scene.add(pt);
		}
		this.equip = buildEquipment(this.mats, this.textures, this.kit);
		this.root.add(this.equip.group);

		this.resizeObserver = new ResizeObserver(() => this.resize());
		this.resizeObserver.observe(container);
		this.renderer.domElement.addEventListener('pointerdown', this.handlePointerDown);
		this.renderer.domElement.addEventListener('click', this.handleClick);
		this.lastFrame = performance.now();
		this.animate();
	}

	/** 主光（阳光穿采光带） + 天光半球 + 冷色补光，软阴影 */
	private buildLighting(): void {
		this.scene.add(new THREE.HemisphereLight(0xe8f3ff, 0x5b6672, 0.5));
		const sun = new THREE.DirectionalLight(0xfff0d8, 1.75);
		sun.position.set(30, 46, 24);
		sun.target.position.set(-2, 0, 2);
		sun.castShadow = true;
		sun.shadow.mapSize.set(2048, 2048);
		sun.shadow.camera.near = 4;
		sun.shadow.camera.far = 140;
		sun.shadow.camera.left = -46;
		sun.shadow.camera.right = 46;
		sun.shadow.camera.top = 42;
		sun.shadow.camera.bottom = -42;
		sun.shadow.bias = -0.0004;
		sun.shadow.normalBias = 0.035;
		this.scene.add(sun, sun.target);
		const fill = new THREE.DirectionalLight(0xbcd8ff, 0.35);
		fill.position.set(-32, 24, 30);
		this.scene.add(fill);
	}

	/** 重建快照驱动的立库货架 + 堆垛机 + AGV + 任务路线 */
	setState(state: Board3DState, schedule: TwinScheduleItem[]): void {
		this.clearDynamic();
		this.schedule = schedule ?? [];

		const layout = computeRackLayout(state);
		const racks = buildRacks(state, layout, this.mats, this.textures, this.kit);
		this.dynGroup.add(racks.group);
		this.rackBuild = racks;
		for (const [code, pos] of racks.cellPositions) this.cellPositions.set(code, pos);
		for (const [code, cell] of racks.cellsByCode) this.cellsByCode.set(code, cell);

		// 堆垛机（按设备分组，一个堆垛机对应一条共享巷道）
		for (const grp of layout.groups) {
			const rig = createStackerRig(this.kit, this.mats, {
				homeX: grp.homeX,
				aisleZ: grp.aisleZ,
				height: grp.height,
			});
			this.dynGroup.add(rig.root);
			if (grp.code) this.stackers.set(grp.code, rig);
			if (grp.name) this.stackers.set(grp.name, rig);
			this.stackers.set(grp.key, rig);
			if (!this.stackers.has('__default__')) this.stackers.set('__default__', rig);
		}

		// AGV 小车：始终在场（实时联动默认 4 台：2 台出库转运 + 1 台入库配送 + 1 台纸箱配送；回放模式按 schedule 的 agv_id 去重）
		const loop = this.equip.loop;
		const schedIds = [...new Set(this.schedule.map((s) => s.agv_id).filter(Boolean))];
		const ids = schedIds.length ? schedIds : ['AGV-1', 'AGV-2', 'AGV-3', 'AGV-4'];
		ids.forEach((id, idx) => {
			const rig = createAgvRig(this.kit, this.mats);
			const s = loop.sample(loop.uDock + idx * 0.14);
			rig.setPose(s.x, s.z, s.yaw, false);
			this.dynGroup.add(rig.root);
			this.agvs.set(id, rig);
			this.agvOrder.push(id);
		});

		// 任务路线：库位取货连线（时间轴回放时随任务状态变色）
		this.schedule.forEach((item) => {
			const pts = item.pick_codes
				.map((code) => this.cellPositions.get(code))
				.filter((v): v is THREE.Vector3 => !!v);
			if (pts.length >= 2) {
				const curve = new THREE.CatmullRomCurve3(pts.map((p) => new THREE.Vector3(p.x, p.y + 0.35, p.z)));
				const mat = new THREE.MeshBasicMaterial({ color: COLOR.idle, transparent: true, opacity: 0.5 });
				mat.userData.owned = true;
				const mesh = new THREE.Mesh(new THREE.TubeGeometry(curve, 48, 0.035, 5, false), mat);
				this.dynGroup.add(mesh);
				this.taskRoutes.push({ mesh, item });
			}
		});

		this.renderMapf();
		if (this.schedule.length === 0) {
			// 实时联动模式：机械手 ↔ 入库线 ↔ 检验台 ↔ 堆垛机 ↔ 出库线 ↔ AGV ↔ 暂存接驳位 闭环节拍
			this.flow = new TwinFlow({
				equip: this.equip,
				stackers: this.stackers,
				agvs: this.agvs,
				agvOrder: this.agvOrder,
				cells: state.cells,
				cellPositions: this.cellPositions,
			});
		} else {
			this.prepareReplayStatic();
		}
		this.setTime(this.minute);
	}

	/** 回放模式：隐藏联动货载、机械手复位、检验台待机灯色 */
	private prepareReplayStatic(): void {
		this.equip.resetUnits();
		this.equip.robot.setCarried(false);
		this.equip.robot.setTool(ROBOT.pickX, ROBOT.beltTop + 0.24 + 0.42, ROBOT.beltZ);
		const { lampMat, beamMesh } = this.equip.inspection;
		beamMesh.visible = false;
		lampMat.emissive.setHex(0xffa41c);
		lampMat.color.setHex(0x4a2f05);
		lampMat.emissiveIntensity = 1.2;
	}

	/** 可编程设备动作下发（实时联动模式）：后期接硬件时把动作映射为 PLC/网关指令 */
	dispatchDeviceAction(action: TwinDeviceAction): boolean {
		return this.flow ? this.flow.dispatch(action) : false;
	}

	private clearDynamic(): void {
		this.flow = null;
		for (const child of [...this.dynGroup.children]) {
			this.dynGroup.remove(child);
			disposeObject(child);
		}
		this.rackBuild = null;
		this.taskRoutes = [];
		this.stackers.clear();
		this.agvs.clear();
		this.agvOrder.length = 0;
		this.cellPositions.clear();
		this.cellsByCode.clear();
	}

	/** 设置 MAPF 结果并重绘路径/拥堵热区（软件仿真图层） */
	setMapf(mapf: TwinMapfResult | null): void {
		this.mapf = mapf;
		this.renderMapf();
	}

	private renderMapf(): void {
		for (const child of [...this.mapfGroup.children]) {
			this.mapfGroup.remove(child);
			disposeObject(child);
		}
		const mapf = this.mapf;
		if (!mapf || !mapf.ok || !mapf.paths) return;
		const gridSize: [number, number] = mapf.grid_size ?? [1, 1];
		const palette = [0x61d7ff, 0x4ade80, 0xf2b21c, 0xe879f9, 0xfb7185, 0x38bdf8];
		Object.entries(mapf.paths).forEach(([name, path], idx) => {
			if (!path || path.length < 2) return;
			const points = path.map((cell) => {
				const [x, z] = mapfGridToWorld([cell[0], cell[1]], gridSize);
				return new THREE.Vector3(x, 0.09 + idx * 0.012, z);
			});
			const line = new THREE.Line(
				new THREE.BufferGeometry().setFromPoints(points),
				new THREE.LineBasicMaterial({ color: palette[idx % palette.length], transparent: true, opacity: 0.9 })
			);
			line.name = `mapf-path-${name}`;
			this.mapfGroup.add(line);
		});
		for (const spot of mapf.congestion_hotspots || []) {
			const [x, z] = mapfGridToWorld(spot.grid, gridSize);
			const intensity = Math.min(1, spot.pass_count / Math.max(2, mapf.agent_count));
			const height = 0.5 + intensity * 2.2;
			const pillar = new THREE.Mesh(
				new THREE.BoxGeometry(CELL_W * 0.4, height, 1.1),
				new THREE.MeshStandardMaterial({
					color: 0xff4d4d,
					emissive: 0xff2222,
					emissiveIntensity: intensity,
					transparent: true,
					opacity: 0.3 + intensity * 0.4,
				})
			);
			pillar.position.set(x, height / 2, z);
			pillar.name = `mapf-hotspot-${spot.grid.join('-')}`;
			this.mapfGroup.add(pillar);
		}
	}

	/** 按仿真分钟回放（有 schedule 时）：堆垛机行走/升降/货叉、AGV 沿环线搬运、任务路线状态色 */
	setTime(minute: number): void {
		this.minute = minute;
		for (const { mesh, item } of this.taskRoutes) {
			const mat = mesh.material as THREE.MeshBasicMaterial;
			if (minute < item.arrive_minute) mat.color.setHex(COLOR.idle);
			else if (minute < item.start_minute) mat.color.setHex(COLOR.queued);
			else if (minute < item.stacker_finish_minute) mat.color.setHex(COLOR.stacker);
			else if (minute < item.finish_minute) mat.color.setHex(COLOR.agv);
			else mat.color.setHex(COLOR.done);
		}
		// 实时联动模式由 TwinFlow 持续驱动，不随仿真时间轴复位
		if (this.flow) return;

		for (const rig of this.stackers.values()) rig.setPose(rig.homeX, 1.15, 0, false);
		const loop = this.equip.loop;
		const dock = loop.sample(loop.uDock);
		this.agvOrder.forEach((id) => {
			this.agvs.get(id)?.setPose(dock.x, dock.z, dock.yaw, false);
		});

		this.schedule.forEach((item, i) => {
			const target = item.pick_codes.map((code) => this.cellPositions.get(code)).find(Boolean);
			// ---- 堆垛机：巷道口 ⇄ 目标库位，含升降 / 三级货叉伸缩 / 取货 ----
			const rig = this.stackers.get(item.device_code) ?? this.stackers.get('__default__');
			if (rig && target && minute >= item.start_minute && minute < item.stacker_finish_minute) {
				const ratio = THREE.MathUtils.clamp(
					(minute - item.start_minute) / Math.max(0.01, item.stacker_finish_minute - item.start_minute),
					0,
					1
				);
				const p1 = seg(ratio, 0, 0.4);
				const p2 = seg(ratio, 0.4, 0.52);
				const p3 = seg(ratio, 0.52, 0.6);
				const p4 = seg(ratio, 0.6, 0.72);
				const p5 = seg(ratio, 0.72, 1);
				const pickY = target.y - PALLET_DROP - STACKER_CARRY_Y;
				const x = lerp(lerp(rig.homeX, target.x, p1), rig.homeX, p5);
				const deckY = lerp(lerp(1.15, pickY, p1), 1.15, p5) + 0.16 * p3 * (1 - p5);
				const dir = Math.sign(target.z - rig.aisleZ) || 1;
				const delta = Math.abs(target.z - rig.aisleZ) || 2.8;
				rig.setPose(x, deckY, dir * delta * (p2 - p4), p3 > 0.01 && p5 < 0.92);
			}
			// ---- AGV：从装卸位沿环线载货驶向对应暂存接驳位 ----
			const agv = this.agvs.get(item.agv_id);
			if (!agv) return;
			const bay = i % loop.padUs.length;
			const padU = loop.padUs[bay];
			const pad = loop.sample(padU);
			if (minute >= item.finish_minute) {
				agv.setPose(pad.x, pad.z, pad.yaw, false);
			} else if (minute >= item.stacker_finish_minute) {
				const ratio = THREE.MathUtils.clamp(
					(minute - item.stacker_finish_minute) / Math.max(0.01, item.finish_minute - item.stacker_finish_minute),
					0,
					1
				);
				const eased = THREE.MathUtils.clamp(ratio * 0.75 + ratio * ratio * (3 - 2 * ratio) * 0.25, 0, 1);
				const dist = loop.forward(loop.uDock, padU) * eased;
				const s = loop.sample(loop.uDock + dist / loop.length);
				agv.setPose(s.x, s.z, s.yaw, true);
			}
		});
	}

	/** 视角预设：厂房全景 / 立库巷道 / 码垛工位 / 俯瞰布局 */
	setViewPreset(preset: string): void {
		const aspect = Math.max(0.35, this.camera.aspect || 1);
		const views: Record<string, { pos: [number, number, number]; target: [number, number, number]; fov: number }> = {
			// 全景按宽高比分两套取景：宽屏从西南高位斜俯视整条产线；竖窄画幅拉近放宽视场
			overview:
				aspect < 0.95
					? { pos: [-34.0, 11.2, 21.3], target: [-0.5, 1.1, 7.8], fov: 74 }
					: { pos: [-35.7, 12.0, 22.4], target: [-1.2, 1.2, 8.0], fov: 63 },
			aisle: { pos: [-4.8, 4.2, 1.25], target: [12.5, 3.1, -0.35], fov: 55 },
			station: { pos: [-15.5, 4.6, 17.6], target: [-25.4, 1.5, 8.6], fov: 48 },
			top: { pos: [-2, 0, 8.3], target: [-2, 0, 8], fov: aspect < 0.95 ? 52 : 42 },
		};
		const view = views[preset] || views.overview;
		if (view === views.top) {
			// 俯瞰高度按画面宽高比自适应：横向覆盖 x∈[-37.5, 33.5]，纵向覆盖 z∈[-8.5, 24.5]
			const tanHalf = Math.tan(THREE.MathUtils.degToRad(view.fov / 2));
			view.pos[1] = Math.max(16.5 / tanHalf, 35.5 / (tanHalf * aspect));
		}
		this.camera.fov = view.fov;
		this.camera.updateProjectionMatrix();
		this.camera.position.set(...view.pos);
		this.controls.target.set(...view.target);
		this.controls.update();
	}

	/** 播放状态驱动输送线/机械臂等持续动画（回放模式用） */
	setPlaying(playing: boolean): void {
		this.playing = playing;
	}

	resize(): void {
		const width = this.container.clientWidth;
		const height = this.container.clientHeight;
		if (!width || !height) return;
		const pr = Math.min(window.devicePixelRatio || 1, 1.5);
		this.camera.aspect = width / height;
		this.camera.updateProjectionMatrix();
		this.renderer.setPixelRatio(pr);
		this.renderer.setSize(width, height);
		this.composer.setPixelRatio(pr);
		this.composer.setSize(width, height);
	}

	// region 库位拾取：拖拽旋转视角不误触发，点击空白关闭详情
	private handlePointerDown = (event: PointerEvent): void => {
		this.downPoint = { x: event.clientX, y: event.clientY };
	};

	private handleClick = (event: MouseEvent): void => {
		if (Math.hypot(event.clientX - this.downPoint.x, event.clientY - this.downPoint.y) > 5) return;
		const cell = this.pickCell(event);
		if (cell) this.onCellClick?.(cell);
		else this.onBlankClick?.();
	};

	private pickCell(event: MouseEvent): Board3DCell | null {
		const hitMesh = this.rackBuild?.hitMesh;
		if (!hitMesh || !this.rackBuild) return null;
		const rect = this.renderer.domElement.getBoundingClientRect();
		this.pointer.set(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1);
		this.raycaster.setFromCamera(this.pointer, this.camera);
		const hit = this.raycaster.intersectObject(hitMesh, false)[0];
		if (hit?.instanceId === undefined) return null;
		return this.cellsByCode.get(this.rackBuild.hitCodes[hit.instanceId]) ?? null;
	}
	// endregion

	private animate = (): void => {
		if (this.disposed) return;
		requestAnimationFrame(this.animate);
		const now = performance.now();
		const dt = Math.min(0.05, Math.max(0, (now - this.lastFrame) / 1000));
		this.lastFrame = now;
		// 实时联动模式设备持续运行；回放模式随播放键驱动滚筒/皮带
		this.equip.update(dt, this.flow ? true : this.playing);
		this.flow?.update(dt);
		this.controls.update();
		this.composer.render();
	};

	dispose(): void {
		this.disposed = true;
		this.resizeObserver.disconnect();
		this.renderer.domElement.removeEventListener('pointerdown', this.handlePointerDown);
		this.renderer.domElement.removeEventListener('click', this.handleClick);
		this.clearDynamic();
		for (const child of [...this.mapfGroup.children]) {
			this.mapfGroup.remove(child);
			disposeObject(child);
		}
		disposeObject(this.hall);
		disposeObject(this.equip.group);
		this.textures.dispose();
		this.mats.dispose();
		this.kit.dispose();
		this.envRT?.dispose();
		this.composer.dispose();
		this.renderer.dispose();
		this.renderer.domElement.remove();
	}
}
