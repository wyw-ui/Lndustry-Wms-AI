// 数字孪生联动控制器：驱动 纸箱皮带 → 机械手码垛 → 入库滚筒线 → 检验台 → 入库站台
// → 堆垛机入库/出库 → 出库滚筒线 → AGV 环线装卸 → 出库暂存接驳位
// 以及 AGV 入库配送（来料位取整托 → 入库线西端头落线 → 入库滚筒线 → 检验台 → 入库站台 → 堆垛机入库）
// 与 AGV 纸箱配送（独立纸箱专线：纸箱来料位取整托 → 纸箱上料接驳位卸托 → 拆托上料进纸箱供料线）的完整闭环节拍。
// 每个动作都按设备拆成可调度的“程序化动作序列”（dispatch 下发、逐步插值执行），
// 后续接真实硬件时：把 dispatch() 的动作映射为 PLC / 网关指令，把设备回传的位置与状态写回各子系统即可。
import * as THREE from 'three';
import { PALLET_DROP } from '../rack3d/dimensions';
import type { Board3DCell } from '../rack3d/types';
import type { AgvRig, EquipmentBuild, LoadUnit, StackerRig } from './twinEquipment';
import { PALLET_TOP } from './twinRacks';
import {
	AGV,
	CARTON_FEED_DOCK,
	CARTON_FEED_SPAWN_S,
	CARTON_SUPPLY,
	GANTRY,
	INBOUND_LAND_X,
	INBOUND_SUPPLY,
	INBOUND_Z,
	INSPECT_X,
	INSPECTION,
	LINE_TOP,
	OUTBOUND_LINE,
	OUTBOUND_Z,
	ROBOT,
	STACKER_CARRY_Y,
	STAGING,
	STATION_X,
} from './twinLayout';

/** 可编程设备动作（面向后期硬件对接：动作名与设备一一对应） */
export type TwinDeviceAction =
	| { device: 'robot'; action: 'cycle' | 'hold' | 'resume' }
	| { device: 'conveyor'; line: 'inbound' | 'outbound' | 'carton'; action: 'run' | 'stop' }
	| { device: 'inspection'; action: 'pass' }
	| { device: 'stacker'; deviceCode?: string; action: 'store' | 'retrieve'; cellCode: string }
	| { device: 'agv'; deviceId?: string; action: 'pause' | 'resume' };

export interface FlowContext {
	equip: EquipmentBuild;
	stackers: Map<string, StackerRig>;
	agvs: Map<string, AgvRig>;
	agvOrder: string[];
	cells: Board3DCell[];
	cellPositions: Map<string, THREE.Vector3>;
}

interface FeedItem {
	mesh: THREE.Mesh;
	s: number;
}

interface InboundItem {
	unit: LoadUnit;
	x: number;
	inspected: boolean;
	dwell: number;
}

interface OutboundItem {
	unit: LoadUnit;
	x: number;
}

interface ToolStep {
	x: number;
	y: number;
	z: number;
	dur: number;
	onStart?: () => void;
	onEnd?: () => void;
}

interface StackerPose {
	x: number;
	deckY: number;
	forkExt: number;
	carry: boolean;
}

interface StackerStep {
	x: number;
	deckY: number;
	forkExt: number;
	carry: boolean;
	dur: number;
	onStart?: () => void;
	onEnd?: () => void;
}

interface StackerJob {
	steps: StackerStep[];
	idx: number;
	t: number;
	started: boolean;
	from: StackerPose;
}

interface SupplyAnim {
	unit: LoadUnit;
	t: number;
	fromX: number;
	fromY: number;
	fromZ: number;
	ctrlX: number;
	ctrlY: number;
	toX: number;
	toY: number;
	toZ: number;
}

interface AgvState {
	u: number;
	mode:
		| 'gotoDock'
		| 'gotoPad'
		| 'loading'
		| 'unloading'
		| 'gotoInPick'
		| 'loadingIn'
		| 'gotoInDrop'
		| 'unloadingIn'
		| 'gotoCartonPick'
		| 'loadingCarton'
		| 'gotoCartonDrop'
		| 'unloadingCarton';
	bay: number;
	loaded: boolean;
	timer: number;
	paused: boolean;
	carryUnit: LoadUnit | null;
	/** 入库配送车：空载时可改去入库来料位取整托（兼具出库帮手） */
	inboundRunner: boolean;
	/** 纸箱配送车：只在纸箱来料位 ↔ 纸箱上料接驳位之间循环送整托纸箱 */
	cartonRunner: boolean;
}

/** 拆托桁架取箱周期：接驳位整托 → 端罩口落料位 */
interface GantryCycle {
	t: number;
	padUnit: LoadUnit;
	cartonIdx: number;
	slotX: number;
	slotRelZ: number;
	dip: number;
	picked: boolean;
	released: boolean;
}

const SLOT_OFFSETS: Array<[number, number]> = [
	[-0.39, -0.32],
	[0.39, -0.32],
	[-0.39, 0.32],
	[0.39, 0.32],
];
const PLACE_BASE_Y = LINE_TOP + PALLET_TOP + 0.25; // 码垛首层纸箱中心高度（托盘面 + 半箱高）
const CARTON_PICK_Y = ROBOT.beltTop + 0.25;
const PICK_ABOVE_Y = CARTON_PICK_Y + 0.42;
const LINE_SPEED_IN = 1.05;
const LINE_SPEED_OUT = 1.15;
const ITEM_GAP = 1.95;
const BELT_SPEED = 0.62;
const FEED_SPACING = 1.45;
const PICK_S = ROBOT.beltX0 - ROBOT.pickX;
const AGV_DWELL = 1.25; // AGV 停靠装/卸货耗时（抬升 → 平移 → 落位三段）
const AGV_DECK_Y = 0.62; // AGV 载货台托盘底面高度
const AGV_GAP = 2.9; // 环线车距保护（米，前后车中心间距）
const INBOUND_SUPPLY_INTERVAL = 85; // 来料位整托补给间隔（秒）：入库配送车间隔趟执行入库送货
const CARTON_SPAWN_S = CARTON_FEED_SPAWN_S; // 纸箱供料线投放点（拆托桁架落料位，皮带东端）
const CARTON_SUPPLY_INTERVAL = 79.2; // 纸箱来料位整托补给间隔（秒）：与接驳位拆托节拍匹配，纸箱车在来料位停靠等料

const smooth = (t: number): number => t * t * (3 - 2 * t);
const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;
const mod1 = (u: number): number => ((u % 1) + 1) % 1;

/** 三段式搬运姿态：垂直抬升 → 水平平移（带旋转归正）→ 垂直落位，不再斜向穿过设备 */
function transferPose(
	wIn: number,
	from: { x: number; y: number; z: number },
	to: { x: number; y: number; z: number }
): { x: number; y: number; z: number; move: number } {
	const w = Math.min(1, Math.max(0, wIn));
	const liftY = Math.max(from.y, to.y) + 0.12;
	const lift = smooth(Math.min(1, w / 0.18));
	const move = smooth(Math.min(1, Math.max(0, (w - 0.18) / 0.64)));
	const lower = smooth(Math.min(1, Math.max(0, (w - 0.82) / 0.18)));
	let y: number;
	if (w < 0.18) y = lerp(from.y, liftY, lift);
	else if (w < 0.82) y = liftY;
	else y = lerp(liftY, to.y, lower);
	return { x: lerp(from.x, to.x, move), y, z: lerp(from.z, to.z, move), move };
}

export class TwinFlow {
	private readonly ctx: FlowContext;
	private readonly equip: EquipmentBuild;

	private robotQueue: ToolStep[] = [];
	private robotStep: ToolStep | null = null;
	private robotT = -1;
	private robotStarted = false;
	private robotFrom: { x: number; y: number; z: number } = { x: ROBOT.pickX, y: PICK_ABOVE_Y, z: ROBOT.beltZ };
	private robotCur: { x: number; y: number; z: number } = { x: ROBOT.pickX, y: PICK_ABOVE_Y, z: ROBOT.beltZ };
	private robotHold = false;

	private feed: FeedItem[] = [];
	private feedPending: THREE.Mesh[] = []; // 机械手已取走、等待拆托桁架补投到皮带起点的纸箱网格
	private gantryCycle: GantryCycle | null = null;
	private inbound: InboundItem[] = [];
	private outbound: OutboundItem[] = [];
	private stationUnit: LoadUnit | null = null;
	private stationFull = false; // 码垛满托暂留工位，等前方（东侧）腾出安全距离再放行上入库线
	private needSupply = false; // 工位已放行满托，等待补一只新空托盘
	private supply: SupplyAnim | null = null;
	private placed = 0;

	private pickupUnit: LoadUnit | null = null; // 入库来料位上的整托（等 AGV 来取）
	private pickupTimer = 0;

	private cartonPickUnit: LoadUnit | null = null; // 纸箱来料位上的整托（等纸箱配送车来取）
	private cartonPickTimer = 0;
	private cartonPadUnit: LoadUnit | null = null; // 纸箱上料接驳位上的整托（拆托上料中）
	private cartonPadCount = 0;

	private stackerPose: StackerPose = { x: 0, deckY: 1.15, forkExt: 0, carry: false };
	private stackerJob: StackerJob | null = null;
	private storedCells: Array<{ code: string; unit: LoadUnit }> = [];
	private storeTargets: string[] = [];
	private storeIdx = 0;

	private agvStates: AgvState[] = [];
	private pads: Array<LoadUnit | null> = [];
	private running = { inbound: true, outbound: true, carton: true };
	private time = 0;

	constructor(ctx: FlowContext) {
		this.ctx = ctx;
		this.equip = ctx.equip;
		// 入库空库位候选（仅深度 1、真实空库位；用于仿真托盘演示入库，不改动真实库位外观）
		this.storeTargets = this.computeStoreTargets(ctx.cells);
		this.reset();
	}

	private computeStoreTargets(cells: Board3DCell[]): string[] {
		const empty = cells.filter(
			(c) => !c.hasPallet && (c.depthNo ?? 1) === 1 && /^\d+-\d+-\d+-\d+$/.test(c.code) && this.ctx.cellPositions.has(c.code)
		);
		const fallback = empty.length ? empty : cells.filter((c) => !c.hasPallet && this.ctx.cellPositions.has(c.code));
		fallback.sort((a, b) => (b.layerNo ?? 1) * 100 + (b.colNo ?? 1) * 10 - ((a.layerNo ?? 1) * 100 + (a.colNo ?? 1) * 10));
		return fallback.slice(0, 4).map((c) => c.code);
	}

	/** 快照增量刷新占用层后同步入库候选库位（不重置正在进行的联动节拍） */
	setCells(cells: Board3DCell[]): void {
		this.storeTargets = this.computeStoreTargets(cells);
	}

	private stackerRig(): StackerRig | null {
		return this.ctx.stackers.get('__default__') ?? this.ctx.stackers.values().next().value ?? null;
	}

	/** 复位并布置初始动态（相当于上电复位后的现场快照） */
	reset(): void {
		this.equip.resetUnits();
		this.equip.robot.setCarried(false);
		this.equip.robot.setTool(ROBOT.pickX, PICK_ABOVE_Y, ROBOT.beltZ);
		this.robotQueue = [];
		this.robotStep = null;
		this.robotT = -1;
		this.robotStarted = false;
		this.robotCur = { x: ROBOT.pickX, y: PICK_ABOVE_Y, z: ROBOT.beltZ };
		this.robotHold = false;
		this.inbound = [];
		this.outbound = [];
		this.storedCells = [];
		this.storeIdx = 0;
		this.supply = null;
		this.stationFull = false;
		this.needSupply = false;
		this.pickupUnit = null;
		this.pickupTimer = 0;
		this.cartonPickUnit = null;
		this.cartonPickTimer = 0;
		this.cartonPadUnit = null;
		this.cartonPadCount = 0;
		this.placed = 0;
		this.time = 0;
		this.running = { inbound: true, outbound: true, carton: true };
		this.feedPending = [];
		this.gantryCycle = null;
		this.equip.depalletizer.setPose(this.equip.depalletizer.restX, 0, null);

		// 码垛工位：一只空托盘等待机械手码垛
		const stUnit = this.equip.acquireUnit();
		for (const c of stUnit.cartons) c.visible = false;
		stUnit.group.position.set(ROBOT.stationX, LINE_TOP, ROBOT.stationZ);
		this.stationUnit = stUnit;

		// 入库线起始为空线：所有整托都由码垛满托放行或 AGV 入库配送真实驶入，检验台只在托盘停检时占用
		// 入库来料位：一只满载整托等待 AGV 配送上线
		const pickUnit = this.equip.acquireUnit();
		pickUnit.group.position.set(INBOUND_SUPPLY.x, 0.03, INBOUND_SUPPLY.z);
		this.pickupUnit = pickUnit;

		// 纸箱来料位：一只满载整托等待纸箱配送车取走
		const cartonPick = this.equip.acquireUnit();
		for (const c of cartonPick.cartons) c.visible = true;
		cartonPick.group.position.set(CARTON_SUPPLY.x, 0.03, CARTON_SUPPLY.z);
		this.cartonPickUnit = cartonPick;

		// 纸箱上料接驳位：一只满载整托等待拆托桁架逐箱送上供料皮带
		const cartonPad = this.equip.acquireUnit();
		for (const c of cartonPad.cartons) c.visible = true;
		cartonPad.group.position.set(CARTON_FEED_DOCK.x, 0.03, CARTON_FEED_DOCK.z);
		this.cartonPadUnit = cartonPad;
		this.cartonPadCount = cartonPad.cartons.length;

		// 出库线：一托出库托盘驶向 AGV 装卸位
		const seedOut = this.equip.acquireUnit();
		seedOut.group.position.set(-19.5, LINE_TOP, OUTBOUND_Z);
		this.outbound.push({ unit: seedOut, x: -19.5 });

		// 纸箱皮带线：排队的纸箱（满列在途，之后由拆托桁架逐箱补投）
		this.feed = this.equip.feedCartons.map((mesh, i) => {
			const s = PICK_S - i * FEED_SPACING;
			mesh.position.set(ROBOT.beltX0 - s, CARTON_PICK_Y, ROBOT.beltZ);
			mesh.visible = true;
			return { mesh, s };
		});

		// 堆垛机回待机位
		const rig = this.stackerRig();
		this.stackerPose = { x: rig ? rig.homeX : -6.05, deckY: 1.15, forkExt: 0, carry: false };
		this.stackerJob = null;
		rig?.setPose(this.stackerPose.x, 1.15, 0, false);

		// AGV：AGV-1 满载在途送往暂存区；AGV-2 空载驶向装卸位；AGV-3 入库配送车驶向来料位；AGV-4 纸箱配送车沿纸箱专线驶向纸箱来料位
		const loop = this.equip.loop;
		const cartonLoop = this.equip.cartonLoop;
		this.pads = STAGING.xs.map(() => null);
		this.agvStates = this.ctx.agvOrder.map((id, i) => {
			const inboundRunner = i === 2;
			const cartonRunner = i === 3;
			const path = cartonRunner ? cartonLoop : loop;
			const st: AgvState = {
				u: inboundRunner
					? mod1(loop.uInPick - 3.2 / loop.length)
					: cartonRunner
						? mod1(cartonLoop.uCartonPick - 3.2 / cartonLoop.length)
						: mod1(loop.uDock + (i === 0 ? 0.16 : 0.55 + (i - 1) * 0.14)),
				mode: inboundRunner ? 'gotoInPick' : cartonRunner ? 'gotoCartonPick' : i === 0 ? 'gotoPad' : 'gotoDock',
				bay: i % STAGING.xs.length,
				loaded: false,
				timer: 0,
				paused: false,
				carryUnit: null,
				inboundRunner,
				cartonRunner,
			};
			if (i === 0) {
				const unit = this.equip.acquireUnit();
				unit.group.visible = false;
				st.loaded = true;
				st.carryUnit = unit;
			}
			const s = path.sample(st.u);
			this.ctx.agvs.get(id)?.setPose(s.x, s.z, s.yaw, st.loaded);
			return st;
		});
		this.updateInspectionVisual(0);
	}

	/** 可编程设备动作入口：返回是否受理（对应硬件对接时的指令下发确认） */
	dispatch(action: TwinDeviceAction): boolean {
		switch (action.device) {
			case 'robot':
				if (action.action === 'hold') this.robotHold = true;
				else if (action.action === 'resume') this.robotHold = false;
				return true;
			case 'conveyor':
				this.running[action.line] = action.action === 'run';
				return true;
			case 'inspection': {
				const it = this.inbound.find((i) => !i.inspected && i.x >= INSPECT_X - 0.01);
				if (it) {
					it.inspected = true;
					return true;
				}
				return false;
			}
			case 'stacker': {
				if (this.stackerJob) return false;
				if (action.action === 'store') {
					const item = this.inbound[0];
					if (!item || Math.abs(item.x - STATION_X) > 0.03) return false;
					if (!this.ctx.cellPositions.has(action.cellCode)) return false;
					this.inbound.shift();
					this.beginStore(item, action.cellCode);
					return true;
				}
				const i = this.storedCells.findIndex((s) => s.code === action.cellCode);
				if (i < 0) return false;
				if (i > 0) this.storedCells.unshift(this.storedCells.splice(i, 1)[0]);
				this.beginRetrieve();
				return true;
			}
			case 'agv': {
				let ok = false;
				this.agvStates.forEach((st, i) => {
					if (!action.deviceId || this.ctx.agvOrder[i] === action.deviceId) {
						st.paused = action.action === 'pause';
						ok = true;
					}
				});
				return ok;
			}
		}
	}

	update(dt: number): void {
		this.time += dt;
		this.updateFeed(dt);
		this.updateSupply(dt);
		this.updateRobot(dt);
		this.updateInbound(dt);
		this.updateOutbound(dt);
		this.updateInspectionVisual(dt);
		this.updateGantry(dt);
		this.updateStacker(dt);
		this.updateTrigger();
		this.updateAgvs(dt);
	}

	// ===== 纸箱皮带 =====
	private updateFeed(dt: number): void {
		const move = this.running.carton ? BELT_SPEED * dt : 0;
		for (let i = 0; i < this.feed.length; i++) {
			const f = this.feed[i];
			const ahead = i === 0 ? null : this.feed[i - 1];
			const limit = ahead ? ahead.s - FEED_SPACING : PICK_S;
			if (f.s < limit) f.s = Math.min(limit, f.s + move);
			f.mesh.position.set(ROBOT.beltX0 - f.s, CARTON_PICK_Y, ROBOT.beltZ);
		}
	}

	private frontCartonReady(): boolean {
		return this.feed.length > 0 && this.feed[0].s >= PICK_S - 0.05;
	}

	private takeFeedCarton(): void {
		const f = this.feed[0];
		if (f && f.s >= PICK_S - 0.15) {
			this.feed.shift();
			f.mesh.visible = false;
			// 机械手取走的纸箱进入待补队列，由拆托桁架落料时重新投放到皮带起点（纸箱总数守恒，不再凭空重生）
			this.feedPending.push(f.mesh);
		}
		this.equip.robot.setCarried(true);
	}

	// ===== 机械手码垛 =====
	private buildCartonCycle(placed: number, isLast: boolean): ToolStep[] {
		const [ox, oz] = SLOT_OFFSETS[placed % 4];
		const bx = ROBOT.stationX + ox;
		const bz = ROBOT.stationZ + oz;
		const py = PLACE_BASE_Y + Math.floor(placed / 4) * ROBOT.layerPitch;
		return [
			{ x: ROBOT.pickX, y: PICK_ABOVE_Y, z: ROBOT.beltZ, dur: 0.66 },
			{ x: ROBOT.pickX, y: CARTON_PICK_Y, z: ROBOT.beltZ, dur: 0.32, onEnd: () => this.takeFeedCarton() },
			{ x: ROBOT.pickX, y: PICK_ABOVE_Y, z: ROBOT.beltZ, dur: 0.3 },
			{ x: bx, y: py + 0.42, z: bz, dur: 0.64 },
			{ x: bx, y: py, z: bz, dur: 0.32, onEnd: () => this.onPlaced(placed, isLast) },
			{ x: bx, y: py + 0.42, z: bz, dur: 0.32 },
		];
	}

	private onPlaced(placed: number, isLast: boolean): void {
		this.equip.robot.setCarried(false);
		const unit = this.stationUnit;
		if (unit) unit.cartons[placed].visible = true;
		this.placed = placed + 1;
		if (isLast && unit) this.stationFull = true;
	}

	/** 入库线按 x 降序（东→西）插入托盘，保持队列有序 */
	private insertInbound(item: InboundItem): void {
		let i = 0;
		while (i < this.inbound.length && this.inbound[i].x >= item.x) i++;
		this.inbound.splice(i, 0, item);
	}

	/** 码垛工位及其东侧一段线体没有过路整托时，才允许从空托盘库补新空托盘 */
	private stationZoneClear(): boolean {
		for (const it of this.inbound) {
			if (it.x > ROBOT.stationX - 4.3 && it.x < ROBOT.stationX + ITEM_GAP - 0.05) return false;
		}
		return true;
	}

	private updateSupply(dt: number): void {
		// 满托出站：东侧留出一个托位间隔后放行到入库线，并触发补空托盘
		if (this.stationFull && this.stationUnit) {
			let aheadClear = true;
			for (const it of this.inbound) {
				if (it.x > ROBOT.stationX - 0.01 && it.x < ROBOT.stationX + ITEM_GAP - 0.02) {
					aheadClear = false;
					break;
				}
			}
			if (aheadClear) {
				const unit = this.stationUnit;
				this.stationUnit = null;
				this.stationFull = false;
				this.insertInbound({ unit, x: ROBOT.stationX, inspected: false, dwell: 0 });
				this.needSupply = true;
			}
		}
		const sup = this.supply;
		if (sup) {
			// 从空托盘库补一只新托盘（二次贝塞尔弧线滑入工位）
			sup.t += dt / 0.95;
			const e = smooth(Math.min(1, sup.t));
			const x = (1 - e) * (1 - e) * sup.fromX + 2 * (1 - e) * e * sup.ctrlX + e * e * sup.toX;
			const y = (1 - e) * (1 - e) * sup.fromY + 2 * (1 - e) * e * sup.ctrlY + e * e * sup.toY;
			const z = lerp(sup.fromZ, sup.toZ, e);
			sup.unit.group.position.set(x, y, z);
			sup.unit.group.rotation.y = (1 - e) * 0.06;
			if (sup.t >= 1) {
				sup.unit.group.position.set(ROBOT.stationX, LINE_TOP, ROBOT.stationZ);
				sup.unit.group.rotation.y = 0;
				this.stationUnit = sup.unit;
				this.placed = 0;
				this.supply = null;
			}
			return;
		}
		if (!this.needSupply || this.stationUnit) return;
		if (!this.stationZoneClear()) return;
		this.needSupply = false;
		const next = this.equip.acquireUnit();
		for (const c of next.cartons) c.visible = false;
		next.group.rotation.y = 0.06;
		next.group.position.set(ROBOT.palmX, 0.86, ROBOT.palmZ);
		this.supply = {
			unit: next,
			t: 0,
			fromX: ROBOT.palmX,
			fromY: 0.86,
			fromZ: ROBOT.palmZ,
			ctrlX: (ROBOT.palmX + ROBOT.stationX) / 2,
			ctrlY: 1.5,
			toX: ROBOT.stationX,
			toY: LINE_TOP,
			toZ: ROBOT.stationZ,
		};
	}

	private updateRobot(dt: number): void {
		const rb = this.equip.robot;
		if (this.robotStep) {
			const step = this.robotStep;
			if (!this.robotStarted) {
				this.robotStarted = true;
				this.robotFrom = { ...this.robotCur };
				step.onStart?.();
			}
			this.robotT += dt;
			const w = Math.min(1, this.robotT / Math.max(0.01, step.dur));
			const e = smooth(w);
			this.robotCur = {
				x: lerp(this.robotFrom.x, step.x, e),
				y: lerp(this.robotFrom.y, step.y, e),
				z: lerp(this.robotFrom.z, step.z, e),
			};
			rb.setTool(this.robotCur.x, this.robotCur.y, this.robotCur.z);
			if (w >= 1) {
				this.robotStep = null;
				this.robotT = -1;
				step.onEnd?.();
			}
			return;
		}
		if (this.robotHold) return;
		if (this.robotQueue.length) {
			this.robotStep = this.robotQueue.shift()!;
			this.robotT = 0;
			this.robotStarted = false;
			return;
		}
		if (this.stationUnit && !this.supply && this.placed < 8 && this.frontCartonReady()) {
			const isLast = this.placed === 7;
			this.robotQueue = this.buildCartonCycle(this.placed, isLast);
			this.robotStep = this.robotQueue.shift()!;
			this.robotT = 0;
			this.robotStarted = false;
		}
	}

	// ===== 入库滚筒线 =====
	private updateInbound(dt: number): void {
		// 码垛工位占位期间（码垛中 / 补托盘弧线飞行中 / 满托待放行），西侧来托在工位后方排队让行
		const stationBusy = !!this.stationUnit || !!this.supply || this.stationFull;
		let aheadX: number | null = null;
		for (const it of this.inbound) {
			let limit = aheadX !== null ? aheadX - ITEM_GAP : STATION_X;
			if (stationBusy && it.x < ROBOT.stationX - 0.05) limit = Math.min(limit, ROBOT.stationX - ITEM_GAP);
			if (!it.inspected) {
				const stopAt = Math.min(limit, INSPECT_X);
				if (it.x >= INSPECT_X - 0.01) {
					it.dwell += dt;
					if (it.dwell >= INSPECTION.dwellSeconds) it.inspected = true;
				} else if (it.x < stopAt && this.running.inbound) {
					it.x = Math.min(stopAt, it.x + LINE_SPEED_IN * dt);
				}
			} else if (it.x < limit && this.running.inbound) {
				it.x = Math.min(limit, it.x + LINE_SPEED_IN * dt);
			}
			it.unit.group.position.set(it.x, LINE_TOP, INBOUND_Z);
			aheadX = it.x;
		}
	}

	private updateOutbound(dt: number): void {
		let prev: OutboundItem | null = null;
		for (const it of this.outbound) {
			const minX = prev ? prev.x + ITEM_GAP : OUTBOUND_LINE.x0 + 0.9;
			if (it.x > minX && this.running.outbound) it.x = Math.max(minX, it.x - LINE_SPEED_OUT * dt);
			it.unit.group.position.set(it.x, LINE_TOP, OUTBOUND_Z);
			prev = it;
		}
	}

	// ===== 检验台灯效 =====
	private updateInspectionVisual(_dt: number): void {
		const busy = this.inbound.some((it) => !it.inspected && it.x >= INSPECT_X - 0.01);
		const { lampMat, beamMat, beamMesh } = this.equip.inspection;
		beamMesh.visible = busy;
		if (busy) {
			const pulse = 0.5 + 0.5 * Math.sin(this.time * 18);
			beamMat.opacity = 0.1 + 0.16 * pulse;
			lampMat.emissive.setHex(0x3ce27a);
			lampMat.color.setHex(0x0b3a24);
			lampMat.emissiveIntensity = 1.6 + pulse * 1.8;
		} else {
			lampMat.emissive.setHex(0xffa41c);
			lampMat.color.setHex(0x4a2f05);
			lampMat.emissiveIntensity = 0.9 + 0.25 * Math.sin(this.time * 2.2);
		}
	}

	// ===== 纸箱拆托桁架：接驳位整托 → 逐箱取放 → 端罩口落料到供料皮带起点 =====
	private updateGantry(dt: number): void {
		const g = this.equip.depalletizer;
		const D = GANTRY.duration;
		if (!this.gantryCycle) {
			// 只有机械手取走一只纸箱（腾出待补网格）后才启动下一周期，保证皮带不凭空多箱；接驳位正在换托时也不取箱
			const dockBusy = this.agvStates.some((a) => a.mode === 'unloadingCarton');
			if (!this.cartonPadUnit || this.cartonPadCount <= 0 || !this.running.carton || !this.feedPending.length || dockBusy) {
				g.setPose(g.restX, 0, null);
				return;
			}
			const idx = this.cartonPadCount - 1;
			const [ox, oz] = SLOT_OFFSETS[idx % 4];
			this.gantryCycle = {
				t: 0,
				padUnit: this.cartonPadUnit,
				cartonIdx: idx,
				slotX: CARTON_FEED_DOCK.x + ox,
				slotRelZ: GANTRY.padRelZ + oz,
				dip: idx >= 4 ? GANTRY.upperDip : GANTRY.lowerDip,
				picked: false,
				released: false,
			};
		}
		const cy = this.gantryCycle;
		cy.t += dt;
		const w = Math.min(1, cy.t / D);
		const pickNow = (): void => {
			if (cy.picked) return;
			cy.picked = true;
			this.cartonPadCount = Math.max(0, this.cartonPadCount - 1);
			const c = cy.padUnit.cartons[cy.cartonIdx];
			if (c) c.visible = false;
		};
		let x: number;
		let lift: number;
		let relZ: number | null = null;
		if (w < 0.18) {
			x = lerp(g.restX, cy.slotX, smooth(w / 0.18));
			lift = 0;
		} else if (w < 0.32) {
			x = cy.slotX;
			lift = lerp(0, cy.dip, smooth((w - 0.18) / 0.14));
		} else if (w < 0.46) {
			pickNow();
			x = cy.slotX;
			lift = lerp(cy.dip, GANTRY.carryLift, smooth((w - 0.32) / 0.14));
			relZ = cy.slotRelZ;
		} else if (w < 0.76) {
			pickNow();
			const e = smooth((w - 0.46) / 0.3);
			x = lerp(cy.slotX, g.dropX, e);
			lift = GANTRY.carryLift;
			relZ = lerp(cy.slotRelZ, GANTRY.beltRelZ, e);
		} else if (w < 0.84) {
			x = g.dropX;
			lift = lerp(GANTRY.carryLift, GANTRY.dropLift, smooth((w - 0.76) / 0.08));
			relZ = GANTRY.beltRelZ;
		} else if (w < 1) {
			if (!cy.released) {
				cy.released = true;
				const mesh = this.feedPending.pop();
				if (mesh) {
					const rear = this.feed[this.feed.length - 1];
					const sMax = rear ? rear.s - FEED_SPACING : PICK_S;
					const s = Math.min(CARTON_SPAWN_S, sMax);
					mesh.position.set(ROBOT.beltX0 - s, CARTON_PICK_Y, ROBOT.beltZ);
					mesh.visible = true;
					this.feed.push({ mesh, s });
				}
			}
			const e = smooth((w - 0.84) / 0.16);
			x = lerp(g.dropX, g.restX, e);
			lift = lerp(GANTRY.dropLift, 0, e);
			relZ = null;
		} else {
			g.setPose(g.restX, 0, null);
			this.gantryCycle = null;
			return;
		}
		g.setPose(x, lift, relZ);
	}

	// ===== 堆垛机：取货 / 送货 =====
	private updateStacker(dt: number): void {
		const rig = this.stackerRig();
		const job = this.stackerJob;
		if (!job) return;
		const step = job.steps[job.idx];
		if (!step) {
			this.stackerJob = null;
			return;
		}
		if (!job.started) {
			job.started = true;
			job.from = { ...this.stackerPose };
			step.onStart?.();
		}
		job.t += dt;
		const w = Math.min(1, job.t / Math.max(0.01, step.dur));
		const e = smooth(w);
		const pose: StackerPose = {
			x: lerp(job.from.x, step.x, e),
			deckY: lerp(job.from.deckY, step.deckY, e),
			forkExt: lerp(job.from.forkExt, step.forkExt, e),
			carry: step.carry,
		};
		this.stackerPose = pose;
		rig?.setPose(pose.x, pose.deckY, pose.forkExt, pose.carry);
		if (w >= 1) {
			job.idx++;
			job.t = 0;
			job.started = false;
			step.onEnd?.();
			if (job.idx >= job.steps.length) this.stackerJob = null;
		}
	}

	private updateTrigger(): void {
		if (this.stackerJob) return;
		const front = this.inbound[0];
		const atStation = !!front && Math.abs(front.x - STATION_X) <= 0.03;
		const lastOut = this.outbound[this.outbound.length - 1];
		const outClear = !lastOut || lastOut.x <= STATION_X - ITEM_GAP + 0.01;
		if (this.storedCells.length > 0 && outClear && this.outbound.length < 5) {
			this.beginRetrieve();
			return;
		}
		if (atStation && this.storedCells.length < 2) {
			const code = this.nextStoreCell();
			if (code) {
				const item = this.inbound.shift()!;
				this.beginStore(item, code);
			}
		}
	}

	private nextStoreCell(): string | null {
		const n = this.storeTargets.length;
		if (!n) return null;
		for (let k = 0; k < n; k++) {
			const idx = (this.storeIdx + k) % n;
			const code = this.storeTargets[idx];
			if (this.storedCells.some((s) => s.code === code)) continue;
			this.storeIdx = idx + 1;
			return code;
		}
		return null;
	}

	private beginStore(item: InboundItem, code: string): void {
		const rig = this.stackerRig();
		const pos = this.ctx.cellPositions.get(code);
		if (!rig || !pos) {
			this.equip.releaseUnit(item.unit);
			return;
		}
		const cellBaseY = pos.y - PALLET_DROP;
		const cellX = pos.x;
		const cellDeck = cellBaseY - STACKER_CARRY_Y;
		const cellDir = Math.sign(pos.z - rig.aisleZ) || 1;
		const cellExt = Math.max(2.6, Math.abs(pos.z - rig.aisleZ));
		const sDir = Math.sign(INBOUND_Z - rig.aisleZ) || 1;
		const sExt = Math.abs(INBOUND_Z - rig.aisleZ);
		const sDeck = LINE_TOP - STACKER_CARRY_Y;
		let px = this.stackerPose.x;
		let py = this.stackerPose.deckY;
		const steps: StackerStep[] = [];
		const td = (x: number, deckY: number): number => {
			const d = Math.max(0.7, Math.abs(x - px) / 4.2, Math.abs(deckY - py) / 1.9);
			px = x;
			py = deckY;
			return d;
		};
		const fd = (ext: number): number => 0.42 + Math.abs(ext) * 0.1;
		const push = (
			x: number,
			deckY: number,
			forkExt: number,
			carry: boolean,
			dur: number,
			onStart?: () => void,
			onEnd?: () => void
		): void => {
			steps.push({ x, deckY, forkExt, carry, dur, onStart, onEnd });
		};
		// 1) 行至入库站台 → 2) 货叉伸出取货 → 3) 微提取走 → 4) 缩回
		push(STATION_X, sDeck, 0, false, td(STATION_X, sDeck));
		push(STATION_X, sDeck, sDir * sExt, false, fd(sExt));
		push(STATION_X, sDeck + 0.16, sDir * sExt, true, 0.32, () => {
			item.unit.group.visible = false;
		});
		push(STATION_X, sDeck + 0.16, 0, true, fd(sExt));
		// 5) 行走 + 升降到目标空库位 → 6) 货叉伸出 → 7) 放货下沉 → 8) 缩回
		push(cellX, cellDeck, 0, true, td(cellX, cellDeck));
		push(cellX, cellDeck, cellDir * cellExt, true, fd(cellExt));
		push(cellX, cellDeck, cellDir * cellExt, true, 0.32, undefined, () => {
			item.unit.group.rotation.y = 0;
			item.unit.group.position.set(cellX, cellBaseY, pos.z);
			item.unit.group.visible = true;
			this.storedCells.push({ code, unit: item.unit });
		});
		push(cellX, cellDeck, 0, false, fd(cellExt));
		this.stackerJob = { steps, idx: 0, t: 0, started: false, from: { ...this.stackerPose } };
	}

	private beginRetrieve(): void {
		const rig = this.stackerRig();
		const entry = this.storedCells.shift();
		if (!entry) return;
		const pos = this.ctx.cellPositions.get(entry.code);
		if (!rig || !pos) {
			this.equip.releaseUnit(entry.unit);
			return;
		}
		const cellBaseY = pos.y - PALLET_DROP;
		const cellX = pos.x;
		const cellDeck = cellBaseY - STACKER_CARRY_Y;
		const cellDir = Math.sign(pos.z - rig.aisleZ) || 1;
		const cellExt = Math.max(2.6, Math.abs(pos.z - rig.aisleZ));
		const oDir = Math.sign(OUTBOUND_Z - rig.aisleZ) || -1;
		const oExt = Math.abs(OUTBOUND_Z - rig.aisleZ);
		const oDeck = LINE_TOP - STACKER_CARRY_Y;
		let px = this.stackerPose.x;
		let py = this.stackerPose.deckY;
		const steps: StackerStep[] = [];
		const td = (x: number, deckY: number): number => {
			const d = Math.max(0.7, Math.abs(x - px) / 4.2, Math.abs(deckY - py) / 1.9);
			px = x;
			py = deckY;
			return d;
		};
		const fd = (ext: number): number => 0.42 + Math.abs(ext) * 0.1;
		const push = (
			x: number,
			deckY: number,
			forkExt: number,
			carry: boolean,
			dur: number,
			onStart?: () => void,
			onEnd?: () => void
		): void => {
			steps.push({ x, deckY, forkExt, carry, dur, onStart, onEnd });
		};
		// 1) 行至库位 → 2) 货叉伸出 → 3) 微提取出 → 4) 缩回
		push(cellX, cellDeck, 0, false, td(cellX, cellDeck));
		push(cellX, cellDeck, cellDir * cellExt, false, fd(cellExt));
		push(cellX, cellDeck + 0.16, cellDir * cellExt, true, 0.32, () => {
			entry.unit.group.visible = false;
		});
		push(cellX, cellDeck + 0.16, 0, true, fd(cellExt));
		// 5) 行至出库站台 → 6) 货叉伸出 → 7) 放货 → 8) 缩回
		push(STATION_X, oDeck, 0, true, td(STATION_X, oDeck));
		push(STATION_X, oDeck, oDir * oExt, true, fd(oExt));
		push(STATION_X, oDeck, oDir * oExt, true, 0.32, undefined, () => {
			entry.unit.group.rotation.y = 0;
			entry.unit.group.position.set(STATION_X, LINE_TOP, OUTBOUND_Z);
			entry.unit.group.visible = true;
			this.outbound.push({ unit: entry.unit, x: STATION_X });
		});
		push(STATION_X, oDeck, 0, false, fd(oExt));
		this.stackerJob = { steps, idx: 0, t: 0, started: false, from: { ...this.stackerPose } };
	}

	// ===== AGV 环线：出库装卸（出库线末端 ↔ 暂存接驳位）+ 入库配送（来料位 ↔ 入库线西端头）+ 纸箱配送（纸箱来料位 ↔ 纸箱上料接驳位）=====
	/** 入库线西端头（落线位 ↔ 码垛工位）无整托占用时才允许派入库配送车 */
	private inboundHeadClear(): boolean {
		for (const it of this.inbound) {
			if (it.x > INBOUND_LAND_X - 0.6 && it.x < ROBOT.stationX + 0.6) return false;
		}
		return true;
	}

	private canRunInbound(): boolean {
		return !!this.pickupUnit && this.inboundHeadClear();
	}

	/** 纸箱上料接驳位余量 ≤2 箱且桁架不在取箱途中时才允许新整托上位（旧空托回收） */
	private cartonDropFree(): boolean {
		return !this.cartonPadUnit || (this.cartonPadCount <= 2 && !this.gantryCycle);
	}

	private updateAgvs(dt: number): void {
		const loop = this.equip.loop;
		const cartonLoop = this.equip.cartonLoop;
		// 来料位整托补给：被取走后延时补下一托
		if (!this.pickupUnit) {
			this.pickupTimer -= dt;
			if (this.pickupTimer <= 0) {
				const unit = this.equip.acquireUnit();
				unit.group.position.set(INBOUND_SUPPLY.x, 0.03, INBOUND_SUPPLY.z);
				unit.group.visible = true;
				this.pickupUnit = unit;
			}
		}
		// 纸箱来料位整托补给
		if (!this.cartonPickUnit) {
			this.cartonPickTimer -= dt;
			if (this.cartonPickTimer <= 0) {
				const unit = this.equip.acquireUnit();
				for (const c of unit.cartons) c.visible = true;
				unit.group.position.set(CARTON_SUPPLY.x, 0.03, CARTON_SUPPLY.z);
				unit.group.rotation.y = 0;
				unit.group.visible = true;
				this.cartonPickUnit = unit;
			}
		}
		// 纸箱上料接驳位的拆托上料由拆托桁架按节拍逐箱完成（见 updateGantry）
		for (let i = 0; i < this.agvStates.length; i++) {
			const st = this.agvStates[i];
			const rig = this.ctx.agvs.get(this.ctx.agvOrder[i]);
			if (!rig) continue;
			// 纸箱配送车走独立纸箱专线，其余 AGV 走主环线
			const lp = st.cartonRunner ? cartonLoop : loop;
			if (
				st.mode === 'loading' ||
				st.mode === 'unloading' ||
				st.mode === 'loadingIn' ||
				st.mode === 'unloadingIn' ||
				st.mode === 'loadingCarton' ||
				st.mode === 'unloadingCarton'
			) {
				// 停靠装卸：货载在 AGV 载货台 ↔ 出库线末端 / 暂存接驳位 / 入库来料位 / 入库线西端头 / 纸箱接驳位之间三段式过渡（抬升→平移→落位）
				st.timer -= dt;
				const s = lp.sample(st.u);
				const w = smooth(Math.min(1, Math.max(0, 1 - st.timer / AGV_DWELL)));
				rig.setPose(s.x, s.z, s.yaw, false);
				const unit = st.carryUnit;
				if (unit) {
					const deck = { x: s.x, y: AGV_DECK_Y, z: s.z };
					if (st.mode === 'unloading') {
						const pad = loop.padPoints[st.bay % loop.padPoints.length];
						const p = transferPose(w, deck, { x: pad.x, y: 0.03, z: STAGING.padZ });
						unit.group.position.set(p.x, p.y, p.z);
						unit.group.rotation.y = s.yaw * (1 - p.move);
					} else if (st.mode === 'unloadingCarton') {
						const p = transferPose(w, deck, { x: CARTON_FEED_DOCK.x, y: 0.03, z: CARTON_FEED_DOCK.z });
						unit.group.position.set(p.x, p.y, p.z);
						unit.group.rotation.y = s.yaw * (1 - p.move);
					} else if (st.mode === 'loading') {
						const p = transferPose(w, { x: OUTBOUND_LINE.x0 + 0.9, y: LINE_TOP, z: OUTBOUND_Z }, deck);
						unit.group.position.set(p.x, p.y, p.z);
						unit.group.rotation.y = s.yaw * p.move;
					} else if (st.mode === 'unloadingIn') {
						const p = transferPose(w, deck, { x: INBOUND_LAND_X, y: LINE_TOP, z: INBOUND_Z });
						unit.group.position.set(p.x, p.y, p.z);
						unit.group.rotation.y = s.yaw * (1 - p.move);
					} else {
						const src = st.mode === 'loadingIn' ? INBOUND_SUPPLY : CARTON_SUPPLY;
						const p = transferPose(w, { x: src.x, y: 0.03, z: src.z }, deck);
						unit.group.position.set(p.x, p.y, p.z);
						unit.group.rotation.y = s.yaw * p.move;
					}
				}
				if (st.timer <= 0) this.finishAgvStop(st);
				continue;
			}
			if (st.paused) {
				const s = lp.sample(st.u);
				rig.setPose(s.x, s.z, s.yaw, st.loaded);
				continue;
			}
			// 入库配送车：空载且来料位有货、入库线西端头有空位时改去来料位取整托
			if (st.mode === 'gotoDock' && !st.loaded && st.inboundRunner && this.canRunInbound()) st.mode = 'gotoInPick';
			let targetU = loop.uDock;
			let wantStop: boolean;
			if (st.cartonRunner) {
				// 纸箱配送专线：来料位 ↔ 纸箱上料接驳位。两处都固定停靠等条件（没来料/接驳位未空出就原地等，不再绕圈）
				if (st.mode === 'gotoCartonPick') targetU = cartonLoop.uCartonPick;
				else targetU = cartonLoop.uCartonDrop;
				wantStop = true;
			} else if (st.mode === 'gotoPad') {
				targetU = loop.padUs[st.bay % loop.padUs.length];
				wantStop = true;
			} else if (st.mode === 'gotoInPick') {
				targetU = loop.uInPick;
				wantStop = true;
			} else if (st.mode === 'gotoInDrop') {
				targetU = loop.uInDock;
				wantStop = true;
			} else {
				const outReady = this.outbound.length > 0 && this.outbound[0].x <= OUTBOUND_LINE.x0 + 0.92;
				wantStop = !st.loaded && outReady;
			}
			const dist = lp.forward(st.u, targetU);
			let v: number = AGV.speed;
			if (wantStop && dist < 3.0) v = Math.max(0.25, 0.25 + dist * 0.95);
			let advance = v * dt; // 米
			// 车距保护：同一条路线（主环线 / 纸箱专线）上跟紧前方最近车辆，留出安全间距，避免重叠
			let gap = lp.length;
			for (let j = 0; j < this.agvStates.length; j++) {
				if (j === i) continue;
				const other = this.agvStates[j];
				if (other.cartonRunner !== st.cartonRunner) continue;
				const d = lp.forward(st.u, other.u);
				if (d > 0.001 && d < gap) gap = d;
			}
			if (gap < lp.length) advance = Math.min(advance, Math.max(0, gap - AGV_GAP));
			const step = advance / lp.length; // u 占比
			if (wantStop && advance >= dist) {
				st.u = targetU;
				const sv = lp.sample(st.u);
				let beginStop = true;
				if (st.cartonRunner) {
					if (st.mode === 'gotoCartonPick') {
						const unit = this.cartonPickUnit;
						if (unit) {
							this.cartonPickUnit = null;
							this.cartonPickTimer = CARTON_SUPPLY_INTERVAL;
							st.mode = 'loadingCarton';
							st.carryUnit = unit;
							unit.group.position.set(CARTON_SUPPLY.x, 0.03, CARTON_SUPPLY.z);
							unit.group.rotation.y = 0;
							unit.group.visible = true;
						} else {
							beginStop = false;
						}
					} else if (this.cartonDropFree()) {
						st.mode = 'unloadingCarton';
						if (st.carryUnit) {
							st.carryUnit.group.position.set(sv.x, AGV_DECK_Y, sv.z);
							st.carryUnit.group.rotation.y = sv.yaw;
							st.carryUnit.group.visible = true;
						}
					} else {
						beginStop = false;
					}
				} else if (st.mode === 'gotoPad') {
					st.mode = 'unloading';
					if (st.carryUnit) {
						st.carryUnit.group.position.set(sv.x, AGV_DECK_Y, sv.z);
						st.carryUnit.group.rotation.y = sv.yaw;
						st.carryUnit.group.visible = true;
					}
				} else if (st.mode === 'gotoInDrop') {
					st.mode = 'unloadingIn';
					if (st.carryUnit) {
						st.carryUnit.group.position.set(sv.x, AGV_DECK_Y, sv.z);
						st.carryUnit.group.rotation.y = sv.yaw;
						st.carryUnit.group.visible = true;
					}
				} else if (st.mode === 'gotoInPick') {
					const unit = this.pickupUnit;
					if (unit) {
						this.pickupUnit = null;
						this.pickupTimer = INBOUND_SUPPLY_INTERVAL;
						st.mode = 'loadingIn';
						st.carryUnit = unit;
						unit.group.position.set(INBOUND_SUPPLY.x, 0.03, INBOUND_SUPPLY.z);
						unit.group.rotation.y = 0;
						unit.group.visible = true;
					} else {
						st.mode = 'gotoDock';
					}
				} else {
					st.mode = 'loading';
					const item = this.outbound.shift();
					if (item) {
						st.carryUnit = item.unit;
						item.unit.group.position.set(OUTBOUND_LINE.x0 + 0.9, LINE_TOP, OUTBOUND_Z);
						item.unit.group.rotation.y = 0;
						item.unit.group.visible = true;
					}
				}
				if (beginStop) st.timer = AGV_DWELL;
			} else {
				st.u = mod1(st.u + step);
			}
			const s = lp.sample(st.u);
			const carrying = st.loaded && (st.mode === 'gotoPad' || st.mode === 'gotoInDrop' || st.mode === 'gotoCartonDrop');
			rig.setPose(s.x, s.z, s.yaw, carrying);
		}
	}

	private finishAgvStop(st: AgvState): void {
		const loop = this.equip.loop;
		if (st.mode === 'loading') {
			if (st.carryUnit) {
				st.carryUnit.group.visible = false;
				st.loaded = true;
			}
			st.mode = 'gotoPad';
		} else if (st.mode === 'unloading') {
			st.loaded = false;
			const unit = st.carryUnit;
			st.carryUnit = null;
			const bay = st.bay % STAGING.xs.length;
			if (unit) {
				const old = this.pads[bay];
				if (old) this.equip.releaseUnit(old);
				unit.group.rotation.y = 0;
				unit.group.position.set(loop.padPoints[bay].x, 0.03, STAGING.padZ);
				unit.group.visible = true;
				this.pads[bay] = unit;
			}
			st.mode = 'gotoDock';
		} else if (st.mode === 'loadingIn') {
			if (st.carryUnit) {
				st.carryUnit.group.visible = false;
				st.loaded = true;
			}
			st.mode = 'gotoInDrop';
		} else if (st.mode === 'unloadingIn') {
			st.loaded = false;
			const unit = st.carryUnit;
			st.carryUnit = null;
			if (unit) {
				unit.group.rotation.y = 0;
				unit.group.position.set(INBOUND_LAND_X, LINE_TOP, INBOUND_Z);
				unit.group.visible = true;
				this.insertInbound({ unit, x: INBOUND_LAND_X, inspected: false, dwell: 0 });
			}
			st.mode = 'gotoDock';
		} else if (st.mode === 'loadingCarton') {
			if (st.carryUnit) {
				st.carryUnit.group.visible = false;
				st.loaded = true;
			}
			st.mode = 'gotoCartonDrop';
		} else if (st.mode === 'unloadingCarton') {
			st.loaded = false;
			const unit = st.carryUnit;
			st.carryUnit = null;
			if (unit) {
				const old = this.cartonPadUnit;
				if (old) this.equip.releaseUnit(old);
				unit.group.rotation.y = 0;
				unit.group.position.set(CARTON_FEED_DOCK.x, 0.03, CARTON_FEED_DOCK.z);
				unit.group.visible = true;
				for (const c of unit.cartons) c.visible = true;
				this.cartonPadUnit = unit;
				this.cartonPadCount = unit.cartons.length;
			}
			st.mode = 'gotoCartonPick';
		} else {
			st.mode = st.cartonRunner ? 'gotoCartonPick' : 'gotoDock';
		}
	}
}
