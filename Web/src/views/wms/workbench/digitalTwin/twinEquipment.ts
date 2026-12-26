// 数字孪生工艺设备：入库/出库滚筒线、检验台、纸箱皮带线、机器人码垛单元、库端站台、
// 出库暂存区、AGV 环线路线带、堆垛机机架、AGV 小车与可搬运货载单元池。
// 全部程序化建模（共享单位几何 + 实例化），只做视觉表现与联动仿真动画，不触碰 WMS 业务数据。
import * as THREE from 'three';
import { createPalletGeometry, createCartonGeometry, PALLET_TOP } from './twinRacks';
import type { TwinKit, TwinMaterials } from './twinMaterials';
import type { TwinTextures } from './twinTextures';
import {
	AGV,
	AGV_CARTON_LOOP_POINTS,
	AGV_LOOP_POINTS,
	CARTON_FEED_DOCK,
	CARTON_SUPPLY,
	CONVEYOR_HALF_W,
	GANTRY,
	INBOUND_LINE,
	INBOUND_SUPPLY,
	INBOUND_Z,
	INSPECT_X,
	OUTBOUND_LINE,
	OUTBOUND_Z,
	ROBOT,
	STAGING,
	STATION_PLATE_D,
	STATION_PLATE_W,
	STATION_X,
} from './twinLayout';

function seeded(seed: number): () => number {
	let s = (Math.abs(Math.floor(seed)) % 2147483647) || 13;
	return () => {
		s = (s * 16807) % 2147483647;
		return (s - 1) / 2147483646;
	};
}

function tiledPlane(w: number, h: number, u: number, v: number): THREE.PlaneGeometry {
	const geo = new THREE.PlaneGeometry(w, h);
	const uv = geo.attributes.uv as THREE.BufferAttribute;
	for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * u, uv.getY(i) * v);
	return geo;
}

/** 翻转 U 方向的贴图平面：让箭头纹理逆着 +X 也即沿 -X 方向指（纸箱线由东向西） */
function flippedTiledPlane(w: number, h: number, u: number, v: number): THREE.PlaneGeometry {
	const geo = new THREE.PlaneGeometry(w, h);
	const uv = geo.attributes.uv as THREE.BufferAttribute;
	for (let i = 0; i < uv.count; i++) uv.setXY(i, -uv.getX(i) * u, uv.getY(i) * v);
	return geo;
}

/** 堆垛机机架：沿 X 行走 + 载货台升降 + 三级伸缩货叉 + 钢丝绳 */
export interface StackerRig {
	root: THREE.Group;
	homeX: number;
	aisleZ: number;
	setPose(x: number, deckY: number, forkExt: number, carrying: boolean): void;
}

/** AGV 小车：前进方向 +X，带载货台、LiDAR、前后灯带 */
export interface AgvRig {
	root: THREE.Group;
	setPose(x: number, z: number, yaw: number, carrying: boolean): void;
}

/** 可搬运货载单元：托盘 + 两层 4 箱纸箱（可逐箱显现，供机械手码垛 / 堆垛机 / AGV / 暂存位流转） */
export interface LoadUnit {
	group: THREE.Group;
	cartons: THREE.Mesh[];
	active: boolean;
}

export interface RobotHandle {
	root: THREE.Group;
	carried: THREE.Mesh;
	/** 工具中心目标：抓取/放置纸箱的中心世界坐标（自动换算腕部高度） */
	setTool(x: number, y: number, z: number): void;
	setCarried(visible: boolean): void;
}

export interface InspectionHandle {
	lampMat: THREE.MeshStandardMaterial;
	beamMat: THREE.MeshBasicMaterial;
	beamMesh: THREE.Mesh;
}

export interface AgvLoopHandle {
	curve: THREE.CatmullRomCurve3;
	length: number;
	uDock: number;
	uInPick: number;
	uInDock: number;
	padUs: number[];
	padPoints: Array<{ x: number; z: number }>;
	sample(u: number): { x: number; z: number; yaw: number };
	/** 沿环线从 u 前进到 targetU 的弧长（0 ~ length） */
	forward(u: number, targetU: number): number;
}

/** 纸箱拆托桁架抓手：沿导轨行走 + 升降 + 吸盘搬运一只纸箱（跨过端罩顶板落到供料皮带头） */
export interface DepalletizerHandle {
	restX: number;
	dropX: number;
	beamZ: number;
	/** x 导轨位置；lift 相对零位升降量；carriedRelZ 非空时显示所搬纸箱（相对横梁的 Z 偏移） */
	setPose(x: number, lift: number, carriedRelZ: number | null): void;
}

/** 纸箱配送专线（独立小环线）：纸箱来料位 ↔ 纸箱上料接驳位，不与主环线共用路线 */
export interface CartonLoopHandle {
	curve: THREE.CatmullRomCurve3;
	length: number;
	uCartonPick: number;
	uCartonDrop: number;
	sample(u: number): { x: number; z: number; yaw: number };
	forward(u: number, targetU: number): number;
}

export interface EquipmentBuild {
	group: THREE.Group;
	flowGroup: THREE.Group;
	robot: RobotHandle;
	inspection: InspectionHandle;
	loop: AgvLoopHandle;
	cartonLoop: CartonLoopHandle;
	depalletizer: DepalletizerHandle;
	feedCartons: THREE.Mesh[];
	acquireUnit(): LoadUnit;
	releaseUnit(unit: LoadUnit): void;
	resetUnits(): void;
	/** 滚筒旋转 + 纸箱皮带贴图滚动（running=false 冻结） */
	update(dt: number, running: boolean): void;
}

const SLOT_OFFSETS: Array<[number, number]> = [
	[-0.39, -0.32],
	[0.39, -0.32],
	[-0.39, 0.32],
	[0.39, 0.32],
];

export function createStackerRig(kit: TwinKit, mats: TwinMaterials, cfg: { homeX: number; aisleZ: number; height: number }): StackerRig {
	const { homeX, aisleZ, height } = cfg;
	const root = new THREE.Group();
	root.name = 'stacker';

	// ===== 行走底盘 =====
	kit.roundMesh(root, mats.machineYellow, [2.35, 0.44, 1.38], [0, 0.66, 0]);
	kit.boxMesh(root, mats.machineDark, [1.95, 0.2, 0.94], [0, 0.36, 0]);
	for (const wx of [-0.72, 0.72]) {
		for (const wz of [-0.5, 0.5]) {
			kit.cylMesh(root, mats.rail, 0.2, 0.17, [wx, 0.28, wz], [Math.PI / 2, 0, 0], 20);
		}
	}
	for (const sx of [-1, 1]) {
		kit.boxMesh(root, mats.machineDark, [0.1, 0.3, 1.2], [sx * 1.17, 0.58, 0]);
		kit.boxMesh(root, mats.rubber, [0.08, 0.2, 0.9], [sx * 1.23, 0.34, 0]);
		for (const sz of [-0.32, 0.32]) kit.boxMesh(root, mats.ledCyan, [0.05, 0.08, 0.2], [sx * 1.205, 0.8, sz]);
	}
	kit.boxMesh(root, mats.machineWhite, [0.7, 0.26, 0.02], [0, 0.62, 0.7]);
	kit.boxMesh(root, mats.machineDark, [0.7, 0.26, 0.02], [0, 0.62, -0.7]);
	kit.cylMesh(root, mats.ledAmber, 0.07, 0.14, [-1.02, 0.95, 0.48], undefined, 14);
	kit.cylMesh(root, mats.machineDark, 0.085, 0.05, [-1.02, 0.89, 0.48], undefined, 14);
	kit.boxMesh(root, mats.machineGray, [0.5, 0.6, 0.22], [0.55, 0.68, 0.76]);

	// ===== 双立柱门架 + 横撑/斜撑 =====
	const mastBase = 0.86;
	const mastH = height - mastBase - 0.04;
	for (const mx of [-0.8, 0.8]) {
		kit.roundMesh(root, mats.machineYellow, [0.26, mastH, 0.34], [mx, mastBase + mastH / 2, 0]);
		kit.boxMesh(root, mats.machineDark, [0.3, 0.16, 0.38], [mx, mastBase + 0.08, 0]);
		kit.boxMesh(root, mats.machineDark, [0.3, 0.12, 0.38], [mx, height - 0.12, 0]);
	}
	const tieYs: number[] = [];
	for (let y = 1.55; y <= height - 1.2; y += 1.55) tieYs.push(y);
	for (const y of tieYs) kit.boxMesh(root, mats.machineYellow, [1.36, 0.12, 0.2], [0, y, 0]);
	for (let i = 0; i < tieYs.length - 1; i++) {
		const y0 = tieYs[i];
		const y1 = tieYs[i + 1];
		const len = Math.hypot(1.6, y1 - y0);
		const ang = Math.atan2(y1 - y0, 1.6) * (i % 2 === 0 ? 1 : -1);
		kit.boxMesh(root, mats.machineYellow, [len, 0.075, 0.085], [0, (y0 + y1) / 2, 0], [0, 0, ang]);
	}

	// ===== 顶部横梁 + 天轨导轮 + 卷扬机构 =====
	kit.boxMesh(root, mats.machineYellow, [0.52, 0.3, 1.5], [0, height + 0.12, 0]);
	for (const wx of [-0.32, 0.32]) {
		for (const wz of [-0.5, 0.5]) {
			kit.cylMesh(root, mats.machineDark, 0.1, 0.12, [wx, height + 0.065, wz], [Math.PI / 2, 0, 0], 16);
		}
	}
	kit.cylMesh(root, mats.machineDark, 0.17, 0.16, [0, height + 0.42, 0.34], [Math.PI / 2, 0, 0], 18);
	kit.boxMesh(root, mats.machineGray, [0.34, 0.22, 0.3], [0, height + 0.38, -0.36]);

	// ===== 载货台（原点 = 台面顶面；台面沿 Z 加长至 2.6 m 托住大行程货叉） =====
	const carriage = new THREE.Group();
	carriage.position.y = 1.15;
	root.add(carriage);
	kit.boxMesh(carriage, mats.machineDark, [1.9, 0.1, 2.6], [0, -0.05, 0]);
	for (const sx of [-1, 1]) {
		kit.roundMesh(carriage, mats.machineYellow, [0.14, 0.26, 2.6], [sx * 0.98, 0.02, 0]);
		for (const sz of [-1, 1]) {
			kit.boxMesh(carriage, mats.machineDark, [0.56, 0.34, 0.1], [sx * 0.8, 0.02, sz * 1.22]);
			kit.cylMesh(carriage, mats.rail, 0.065, 0.16, [sx * 0.96, 0.02, sz * 1.18], [0, 0, 0], 12);
			kit.cylMesh(carriage, mats.rail, 0.065, 0.16, [sx * 0.64, 0.02, sz * 1.18], [0, 0, 0], 12);
		}
	}
	for (const sz of [-1, 1]) kit.boxMesh(carriage, mats.machineYellow, [1.96, 0.16, 0.1], [0, -0.02, sz * 1.25]);
	for (const sx of [-1, 1]) {
		kit.boxMesh(carriage, mats.machineYellow, [0.055, 0.055, 2.5], [sx * 0.97, 0.62, 0]);
		for (const sz of [-1.2, 0, 1.2]) kit.boxMesh(carriage, mats.machineYellow, [0.05, 0.58, 0.05], [sx * 0.97, 0.33, sz]);
	}
	for (const sz of [-1, 1]) {
		kit.boxMesh(carriage, mats.machineYellow, [1.94, 0.05, 0.05], [0, 0.5, sz * 1.22]);
		kit.boxMesh(carriage, mats.machineYellow, [1.94, 0.05, 0.05], [0, 0.62, sz * 1.22]);
	}
	kit.boxMesh(carriage, mats.ledAmber, [1.3, 0.05, 0.04], [0, 0.68, 1.24]);

	// ===== 三级伸缩货叉（stage1 3.0 m / stage2 3.4 m，深位 5 m 行程不脱节） =====
	const stage1 = new THREE.Group();
	stage1.position.set(0, 0.02, 0);
	carriage.add(stage1);
	for (const sx of [-0.5, 0.5]) {
		kit.boxMesh(stage1, mats.rail, [0.15, 0.09, 3.0], [sx, 0.06, 0]);
	}
	for (const sz of [-1.3, 1.3]) kit.boxMesh(stage1, mats.machineDark, [1.16, 0.08, 0.1], [0, 0.05, sz]);
	const stage2 = new THREE.Group();
	stage1.add(stage2);
	for (const sx of [-0.5, 0.5]) {
		kit.boxMesh(stage2, mats.steelBright, [0.2, 0.075, 3.4], [sx, 0.12, 0]);
	}
	kit.boxMesh(stage2, mats.machineDark, [1.18, 0.09, 0.14], [0, 0.11, -1.5]);
	kit.boxMesh(stage2, mats.machineDark, [1.18, 0.09, 0.14], [0, 0.11, 1.5]);

	// 载货托盘（搬运中显示：托盘 + 2 层 × 4 箱）
	const carry = new THREE.Group();
	carry.position.y = 0.16;
	stage2.add(carry);
	const palletGeo = createPalletGeometry();
	const palletMesh = new THREE.Mesh(palletGeo, mats.palletWood);
	palletMesh.castShadow = true;
	palletMesh.receiveShadow = true;
	carry.add(palletMesh);
	const cartonGeo = createCartonGeometry();
	for (let layer = 0; layer < 2; layer++) {
		for (const [ox, oz] of SLOT_OFFSETS) {
			const c = new THREE.Mesh(cartonGeo, mats.cardboard);
			c.scale.set(0.7, 0.5, 0.54);
			c.position.set(ox, PALLET_TOP + 0.25 + layer * 0.51, oz);
			c.castShadow = true;
			carry.add(c);
		}
	}
	carry.visible = false;

	// ===== 钢丝绳（随载货台高度伸缩） =====
	const cableGeo = new THREE.CylinderGeometry(0.02, 0.02, 1, 6);
	const cableL = new THREE.Mesh(cableGeo, mats.rubber);
	const cableR = new THREE.Mesh(cableGeo, mats.rubber);
	cableL.position.x = -0.5;
	cableR.position.x = 0.5;
	root.add(cableL, cableR);

	const setPose = (x: number, deckY: number, forkExt: number, carrying: boolean): void => {
		root.position.set(x, 0, aisleZ);
		carriage.position.y = deckY;
		stage1.position.z = forkExt * 0.42;
		stage2.position.z = forkExt * 0.58;
		carry.visible = carrying;
		const top = height - 0.02;
		const bottom = deckY + 0.78;
		const h = Math.max(0.15, top - bottom);
		for (const cable of [cableL, cableR]) {
			cable.scale.y = h;
			cable.position.y = (top + bottom) / 2;
		}
	};
	setPose(homeX, 1.15, 0, false);
	return { root, homeX, aisleZ, setPose };
}

export function createAgvRig(kit: TwinKit, mats: TwinMaterials): AgvRig {
	const root = new THREE.Group();
	root.name = 'agv';
	kit.roundMesh(root, mats.conveyorBlue, [2.2, 0.32, 1.72], [0, 0.36, 0]);
	kit.roundMesh(root, mats.machineDark, [2.26, 0.14, 1.8], [0, 0.18, 0]);
	kit.boxMesh(root, mats.steelBright, [1.94, 0.05, 1.64], [0, 0.545, 0]);
	kit.boxMesh(root, mats.machineDark, [1.86, 0.05, 1.56], [0, 0.59, 0]);
	for (const wx of [-0.62, 0.62]) {
		for (const wz of [-0.78, 0.78]) {
			kit.cylMesh(root, mats.rubber, 0.15, 0.12, [wx, 0.15, wz], [Math.PI / 2, 0, 0], 16);
		}
	}
	for (const sx of [-1, 1]) kit.roundMesh(root, mats.rubber, [0.14, 0.22, 1.5], [sx * 1.11, 0.3, 0]);
	kit.boxMesh(root, mats.ledCyan, [0.04, 0.07, 0.78], [1.085, 0.45, 0]);
	kit.boxMesh(root, mats.ledRed, [0.04, 0.055, 0.58], [-1.085, 0.45, 0]);
	// LiDAR 移到托盘前沿外侧，避免穿过托盘与纸箱
	kit.cylMesh(root, mats.machineDark, 0.09, 0.2, [1.04, 0.62, 0], undefined, 16);
	kit.cylMesh(root, mats.ledCyan, 0.076, 0.04, [1.04, 0.74, 0], undefined, 16);
	for (const sz of [-1, 1]) {
		kit.boxMesh(root, mats.machineYellow, [1.5, 0.06, 0.02], [0, 0.34, sz * 0.868]);
	}
	// 车载托盘货物（托盘 + 2 层 × 4 箱，与线边货载一致）
	const cargo = new THREE.Group();
	cargo.position.y = 0.62;
	const palletGeo = createPalletGeometry();
	const pm = new THREE.Mesh(palletGeo, mats.palletWood);
	pm.castShadow = true;
	pm.receiveShadow = true;
	cargo.add(pm);
	const cartonGeo = createCartonGeometry();
	for (let layer = 0; layer < 2; layer++) {
		for (const [ox, oz] of SLOT_OFFSETS) {
			const c = new THREE.Mesh(cartonGeo, mats.cardboard);
			c.scale.set(0.7, 0.5, 0.54);
			c.position.set(ox, PALLET_TOP + 0.25 + layer * 0.51, oz);
			c.castShadow = true;
			cargo.add(c);
		}
	}
	cargo.visible = false;
	root.add(cargo);

	const setPose = (x: number, z: number, yaw: number, carrying: boolean): void => {
		root.position.set(x, 0, z);
		root.rotation.y = yaw;
		cargo.visible = carrying;
	};
	return { root, setPose };
}

export function buildEquipment(mats: TwinMaterials, tex: TwinTextures, kit: TwinKit): EquipmentBuild {
	const group = new THREE.Group();
	group.name = 'equipment';
	const flowGroup = new THREE.Group();
	flowGroup.name = 'flow-units';
	group.add(flowGroup);

	const palletGeo = createPalletGeometry();
	const cartonGeo = createCartonGeometry();
	const rand = seeded(20261218);

	const addSign = (
		title: string,
		subtitle: string,
		theme: 'blue' | 'green' | 'amber' | 'dark',
		w: number,
		h: number,
		pos: [number, number, number],
		rotY: number
	): THREE.Mesh => {
		const mat = new THREE.MeshStandardMaterial({ map: tex.sign(title, subtitle, theme), roughness: 0.45, metalness: 0.15 });
		mat.userData.owned = true;
		const board = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
		board.position.set(pos[0], pos[1], pos[2]);
		board.rotation.y = rotY;
		group.add(board);
		return board;
	};

	/** 在 parent 下放一托静态货：layers 每层纸箱数（满层 4 箱），返回堆顶高度 */
	const addPalletStack = (
		parent: THREE.Object3D,
		x: number,
		baseY: number,
		z: number,
		layers: number[],
		opts: { yaw?: number; wrap?: boolean; carton?: [number, number, number] } = {}
	): number => {
		const pallet = new THREE.Mesh(palletGeo, mats.palletWood);
		pallet.position.set(x, baseY, z);
		pallet.rotation.y = opts.yaw ?? 0;
		pallet.castShadow = true;
		pallet.receiveShadow = true;
		parent.add(pallet);
		const [cw, ch, cd] = opts.carton ?? [0.7, 0.5, 0.54];
		const slots: Array<[number, number]> = [
			[-0.39, -0.32],
			[0.39, -0.32],
			[-0.39, 0.32],
			[0.39, 0.32],
		];
		let y = baseY + PALLET_TOP;
		for (let li = 0; li < layers.length; li++) {
			const count = Math.min(4, layers[li]);
			for (let k = 0; k < count; k++) {
				const [ox, oz] = slots[k];
				const hh = ch * (0.95 + rand() * 0.05);
				const box = new THREE.Mesh(cartonGeo, mats.cardboard);
				box.scale.set(cw, hh, cd);
				box.position.set(x + ox + (rand() - 0.5) * 0.04, y + hh / 2, z + oz + (rand() - 0.5) * 0.04);
				box.rotation.y = (rand() - 0.5) * 0.08;
				box.castShadow = true;
				box.receiveShadow = true;
				parent.add(box);
			}
			y += ch + 0.015;
		}
		if (opts.wrap) {
			const stackH = y - (baseY + PALLET_TOP);
			const wrap = kit.boxMesh(
				parent,
				mats.plasticWrap,
				[1.68, stackH + 0.06, 1.42],
				[x, baseY + PALLET_TOP + stackH / 2, z],
				undefined,
				{ cast: false, receive: false }
			);
			wrap.renderOrder = 2;
		}
		return y;
	};

	// =====================================================================
	// 1. 滚筒输送线（入库 z=+5.2 / 出库 z=-5.2） + 站台
	// =====================================================================
	const rollerBanks: Array<{ update(spin: number): void }> = [];
	const buildRollerLine = (x0: number, x1: number, z: number, top: number): void => {
		const xs: number[] = [];
		for (let x = x0 + 0.1; x <= x1 - 0.09; x += 0.2) xs.push(x);
		const len = x1 - x0;
		const cx = (x0 + x1) / 2;
		const rollerGeo = new THREE.CylinderGeometry(0.065, 0.065, 1.78, 14);
		rollerGeo.rotateX(Math.PI / 2);
		const bank = new THREE.InstancedMesh(rollerGeo, mats.roller, xs.length);
		bank.castShadow = true;
		bank.receiveShadow = true;
		const dummy = new THREE.Object3D();
		const updateBank = (spin: number): void => {
			for (let i = 0; i < xs.length; i++) {
				dummy.position.set(xs[i], top - 0.065, z);
				dummy.rotation.set(0, 0, spin);
				dummy.updateMatrix();
				bank.setMatrixAt(i, dummy.matrix);
			}
			bank.instanceMatrix.needsUpdate = true;
		};
		updateBank(0);
		bank.computeBoundingSphere();
		group.add(bank);
		rollerBanks.push({ update: updateBank });

		for (const sz of [-1, 1]) {
			kit.boxMesh(group, mats.conveyorBlue, [len + 0.2, 0.24, 0.12], [cx, top - 0.08, z + sz * (CONVEYOR_HALF_W + 0.05)]);
			kit.boxMesh(group, mats.conveyorDark, [len, 0.14, 0.05], [cx, top - 0.12, z + sz * (CONVEYOR_HALF_W - 0.005)]);
		}
		for (let x = x0 + 0.5; x <= x1 - 0.3; x += 2.4) {
			for (const sz of [-1, 1]) {
				kit.boxMesh(group, mats.machineDark, [0.1, top - 0.2, 0.1], [x, (top - 0.2) / 2, z + sz * 0.92]);
				kit.boxMesh(group, mats.machineDark, [0.34, 0.04, 0.34], [x, 0.02, z + sz * 0.92]);
			}
			kit.boxMesh(group, mats.machineDark, [0.07, 0.07, 1.84], [x, 0.38, z]);
		}
	};
	buildRollerLine(INBOUND_LINE.x0, INBOUND_LINE.x1, INBOUND_LINE.z, INBOUND_LINE.top);
	buildRollerLine(OUTBOUND_LINE.x0, OUTBOUND_LINE.x1, OUTBOUND_LINE.z, OUTBOUND_LINE.top);

	// 驱动电机：入库线西段北侧（避让 AGV 落线停靠位）+ 出库线西端外侧
	kit.boxMesh(group, mats.machineDark, [0.66, 0.38, 0.32], [INBOUND_LINE.x0 + 0.9, 0.74, INBOUND_Z + 1.22]);
	kit.cylMesh(group, mats.steelBright, 0.1, 0.26, [INBOUND_LINE.x0 + 0.62, 0.74, INBOUND_Z + 1.06], [Math.PI / 2, 0, 0], 14);
	kit.boxMesh(group, mats.machineDark, [0.66, 0.38, 0.32], [OUTBOUND_LINE.x0 + 0.5, 0.74, OUTBOUND_Z - 1.22]);
	kit.cylMesh(group, mats.steelBright, 0.1, 0.26, [OUTBOUND_LINE.x0 + 0.2, 0.74, OUTBOUND_Z - 1.06], [Math.PI / 2, 0, 0], 14);

	// 库端站台（入库 / 出库链式移载台）
	const buildStationPlate = (x: number, z: number): void => {
		kit.boxMesh(group, mats.machineDark, [STATION_PLATE_W - 0.18, 0.66, STATION_PLATE_D - 0.18], [x, 0.33, z]);
		kit.boxMesh(group, mats.steelBright, [STATION_PLATE_W, 0.1, STATION_PLATE_D], [x, 0.87, z]);
		for (const oz of [-0.55, 0.55]) {
			kit.boxMesh(group, mats.chainRail, [STATION_PLATE_W - 0.5, 0.022, 0.15], [x, 0.91, z + oz]);
		}
		for (const sx of [-1, 1]) {
			for (const sz of [-1, 1]) {
				kit.boxMesh(group, mats.machineDark, [0.16, 0.06, 0.16], [x + sx * (STATION_PLATE_W / 2 - 0.22), 0.03, z + sz * (STATION_PLATE_D / 2 - 0.22)]);
			}
			kit.boxMesh(group, mats.machineYellow, [0.08, 0.16, STATION_PLATE_D - 0.2], [x + sx * (STATION_PLATE_W / 2 - 0.04), 0.78, z]);
		}
	};
	buildStationPlate(STATION_X, INBOUND_Z);
	buildStationPlate(STATION_X, OUTBOUND_Z);

	// 站台标牌（立柱式）
	const stationSign = (title: string, sub: string, theme: 'blue' | 'amber', z: number): void => {
		for (const dx of [-0.95, 0.95]) {
			kit.boxMesh(group, mats.columnSteel, [0.06, 2.0, 0.06], [STATION_X + dx, 1.0, z + 0.05]);
			kit.boxMesh(group, mats.columnSteel, [0.24, 0.03, 0.24], [STATION_X + dx, 0.015, z + 0.05]);
		}
		addSign(title, sub, theme, 2.3, 0.56, [STATION_X, 1.92, z], 0);
	};
	stationSign('入库站台', 'INBOUND P&D · STACKER PICK', 'blue', INBOUND_Z + 1.68);
	stationSign('出库站台', 'OUTBOUND P&D · STACKER DROP', 'amber', OUTBOUND_Z - 1.68);

	// =====================================================================
	// 2. 检验台（入库线上：扫码 / 称重 / 外形检测龙门 + 光幕 + 扫描光带）
	// =====================================================================
	let inspection: InspectionHandle;
	{
		const ix = INSPECT_X;
		const iz = INBOUND_Z;
		for (const sz of [-1, 1]) {
			for (const sx of [-1, 1]) {
				kit.boxMesh(group, mats.machineDark, [0.16, 2.55, 0.16], [ix + sx * 0.55, 1.275, iz + sz * 1.38]);
				kit.boxMesh(group, mats.machineDark, [0.34, 0.05, 0.34], [ix + sx * 0.55, 0.025, iz + sz * 1.38]);
				kit.boxMesh(group, mats.machineYellow, [0.18, 0.5, 0.18], [ix + sx * 0.55, 0.3, iz + sz * 1.38]);
			}
			kit.boxMesh(group, mats.machineDark, [1.42, 0.16, 0.2], [ix, 2.5, iz + sz * 1.38]);
			kit.boxMesh(group, mats.machineWhite, [0.5, 0.14, 0.22], [ix, 2.4, iz + sz * 1.18]);
			kit.boxMesh(group, mats.ledCyan, [0.035, 1.15, 0.035], [ix, 1.6, iz + sz * 1.29]);
		}
		for (const sx of [-1, 1]) kit.boxMesh(group, mats.machineDark, [0.2, 0.16, 2.96], [ix + sx * 0.55, 2.5, iz]);
		kit.boxMesh(group, mats.machineWhite, [0.62, 0.16, 1.3], [ix, 2.52, iz]);
		kit.boxMesh(group, mats.ledCyan, [0.7, 0.04, 1.1], [ix, 2.43, iz]);
		// 称重台面 + 称重传感器（滚筒下方）
		kit.boxMesh(group, mats.steelBright, [1.1, 0.04, 1.5], [ix, 0.76, iz], undefined, { cast: false });
		for (const sz of [-1, 1]) {
			for (const sx of [-0.45, 0.45]) {
				kit.cylMesh(group, mats.machineYellow, 0.055, 0.1, [ix + sx, 0.81, iz + sz * 0.55], undefined, 10);
			}
		}
		// 南侧操作台（带屏）
		kit.boxMesh(group, mats.machineDark, [0.52, 0.92, 0.34], [ix + 1.2, 0.46, iz + 1.62]);
		kit.boxMesh(group, mats.machineDark, [0.62, 0.05, 0.44], [ix + 1.2, 0.025, iz + 1.62]);
		const consoleG = new THREE.Group();
		consoleG.position.set(ix + 1.2, 1.12, iz + 1.62);
		consoleG.rotation.x = -0.34;
		kit.boxMesh(consoleG, mats.machineGray, [0.6, 0.44, 0.14], [0, 0, 0]);
		const scr = new THREE.Mesh(new THREE.PlaneGeometry(0.5, 0.3), mats.screen);
		scr.position.set(0, 0.02, 0.075);
		consoleG.add(scr);
		group.add(consoleG);
		// 专用三色信号灯（仅绿灯珠可编程发光）
		const lampMat = new THREE.MeshStandardMaterial({ color: 0x4a2f05, emissive: 0xffa41c, emissiveIntensity: 1.3, roughness: 0.35 });
		lampMat.userData.owned = true;
		kit.cylMesh(group, mats.machineDark, 0.04, 0.36, [ix - 0.38, 2.72, iz + 1.38], undefined, 10);
		const lampMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.15, 16), lampMat);
		lampMesh.position.set(ix - 0.38, 2.97, iz + 1.38);
		lampMesh.castShadow = true;
		group.add(lampMesh);
		// 顶部检验台标牌
		for (const dx of [-0.85, 0.85]) kit.boxMesh(group, mats.columnSteel, [0.05, 0.42, 0.05], [ix + dx, 2.78, iz + 1.38]);
		addSign('检验台', 'INSPECTION · SCAN / WEIGH / PROFILE', 'blue', 2.6, 0.6, [ix, 3.14, iz + 1.4], 0);
		// 扫描光带（检验时显示）
		const beamMat = new THREE.MeshBasicMaterial({ color: 0x4de3ff, transparent: true, opacity: 0.2, depthWrite: false, side: THREE.DoubleSide });
		beamMat.userData.owned = true;
		const beamMesh = new THREE.Mesh(new THREE.PlaneGeometry(1.9, 1.35), beamMat);
		beamMesh.position.set(ix, 1.6, iz);
		beamMesh.rotation.y = Math.PI / 2;
		beamMesh.visible = false;
		group.add(beamMesh);
		inspection = { lampMat, beamMat, beamMesh };
	}

	// =====================================================================
	// 3. 纸箱供料皮带线（绿色箭头皮带，东 → 西 进入码垛单元）
	// =====================================================================
	const feedCartons: THREE.Mesh[] = [];
	{
		const x0 = ROBOT.beltX0;
		const x1 = ROBOT.beltX1;
		const len = x0 - x1;
		const cx = (x0 + x1) / 2;
		const w = 1.18;
		const z = ROBOT.beltZ;
		const top = ROBOT.beltTop;
		const surf = new THREE.Mesh(flippedTiledPlane(len, w, len / 2.4, 1), mats.belt);
		surf.rotation.x = -Math.PI / 2;
		surf.position.set(cx, top, z);
		surf.receiveShadow = true;
		group.add(surf);
		for (const sz of [-1, 1]) {
			kit.boxMesh(group, mats.conveyorBlue, [len + 0.24, 0.2, 0.1], [cx, top - 0.12, z + sz * (w / 2 + 0.06)]);
			kit.boxMesh(group, mats.conveyorDark, [len, 0.3, 0.05], [cx, top - 0.29, z + sz * (w / 2 + 0.01)]);
		}
		for (const ex of [x0, x1]) {
			kit.cylMesh(group, mats.steelBright, 0.125, w + 0.08, [ex, top - 0.125, z], [Math.PI / 2, 0, 0], 18);
		}
		for (let x = x1 + 0.8; x <= x0 - 0.4; x += 2.6) {
			for (const sz of [-1, 1]) {
				kit.boxMesh(group, mats.conveyorBlue, [0.09, top - 0.4, 0.09], [x, (top - 0.4) / 2 + 0.04, z + sz * (w / 2 + 0.02)]);
				kit.boxMesh(group, mats.machineDark, [0.28, 0.04, 0.28], [x, 0.02, z + sz * (w / 2 + 0.02)]);
			}
			kit.boxMesh(group, mats.conveyorBlue, [0.07, 0.07, w + 0.1], [x, 0.24, z]);
		}
		// 上料端罩（门式进料框，跨于皮带东端落料口东侧：桁架从罩顶上方跨过，在罩口西侧落料）
		const hoodX = x0 + 1.05;
		for (const hx of [hoodX - 0.55, hoodX + 0.55]) {
			for (const sz of [-1, 1]) {
				kit.boxMesh(group, mats.machineYellow, [0.12, 1.42, 0.12], [hx, 0.71, z + sz * (w / 2 + 0.22)]);
			}
		}
		kit.boxMesh(group, mats.machineWhite, [1.2, 0.08, w + 0.6], [hoodX, 1.42, z]);
		kit.boxMesh(group, mats.ledGreen, [1.1, 0.06, 0.1], [hoodX, 1.5, z + w / 2 + 0.22]);
		// 上料端标牌
		for (const sx of [hoodX - 0.6, hoodX + 0.6]) {
			kit.boxMesh(group, mats.columnSteel, [0.05, 2.1, 0.05], [sx, 1.05, z + w / 2 + 0.44]);
		}
		addSign('纸箱供料线', 'CARTON FEED · RB-01', 'amber', 1.9, 0.46, [hoodX, 2.16, z + w / 2 + 0.46], 0);
		// 供料皮带上的纸箱（位置与显隐由联动控制器 / 拆托桁架驱动）
		const feedGeo = cartonGeo;
		for (let i = 0; i < 7; i++) {
			const c = new THREE.Mesh(feedGeo, mats.cardboard);
			c.scale.set(0.7, 0.5, 0.54);
			c.position.set(x0, top + 0.25, z);
			c.rotation.y = 0;
			c.castShadow = true;
			c.visible = false;
			group.add(c);
			feedCartons.push(c);
		}
	}

	// =====================================================================
	// 4. 机器人码垛单元（围栏 + 六轴机械臂 IK + 空托盘库 + 电控柜）
	// =====================================================================
	let robotHandle: RobotHandle;
	{
		const cell = ROBOT.cell;
		const postDone = new Set<string>();
		const addPost = (px: number, pz: number): void => {
			const key = `${px.toFixed(2)}|${pz.toFixed(2)}`;
			if (postDone.has(key)) return;
			postDone.add(key);
			kit.cylMesh(group, mats.fencePost, 0.048, 2.0, [px, 1.0, pz], undefined, 12);
			kit.cylMesh(group, mats.machineDark, 0.115, 0.05, [px, 0.025, pz], undefined, 12);
		};
		const fenceRun = (x1: number, z1: number, x2: number, z2: number): void => {
			const dx = x2 - x1;
			const dz = z2 - z1;
			const len = Math.hypot(dx, dz);
			const n = Math.max(1, Math.round(len / 2.05));
			const yaw = Math.atan2(-dz, dx);
			for (let i = 0; i <= n; i++) addPost(x1 + (dx * i) / n, z1 + (dz * i) / n);
			for (let i = 0; i < n; i++) {
				const sx = x1 + (dx * (i + 0.5)) / n;
				const sz = z1 + (dz * (i + 0.5)) / n;
				const segLen = len / n - 0.1;
				const panel = new THREE.Mesh(tiledPlane(segLen, 1.74, segLen / 0.8, 1.74 / 0.8), mats.fenceMesh);
				panel.position.set(sx, 1.0, sz);
				panel.rotation.y = yaw;
				panel.castShadow = false;
				panel.receiveShadow = false;
				group.add(panel);
			}
			const midX = (x1 + x2) / 2;
			const midZ = (z1 + z2) / 2;
			kit.boxMesh(group, mats.fencePost, [len + 0.06, 0.055, 0.055], [midX, 1.9, midZ], [0, yaw, 0]);
			kit.boxMesh(group, mats.machineDark, [len + 0.06, 0.05, 0.05], [midX, 0.12, midZ], [0, yaw, 0]);
		};
		// 南 / 西 / 北(两段留交接口) / 东(两段留皮带领口)
		fenceRun(cell.minX, cell.maxZ, cell.maxX, cell.maxZ);
		fenceRun(cell.minX, cell.maxZ, cell.minX, cell.minZ);
		fenceRun(cell.minX, cell.minZ, ROBOT.doorNorth[0], cell.minZ);
		fenceRun(ROBOT.doorNorth[1], cell.minZ, cell.maxX, cell.minZ);
		fenceRun(cell.maxX, cell.maxZ, cell.maxX, ROBOT.doorEastZ[1]);
		fenceRun(cell.maxX, ROBOT.doorEastZ[0], cell.maxX, cell.minZ);

		// 围栏顶部工位标牌
		for (const dx of [-1.7, 1.7]) {
			kit.boxMesh(group, mats.columnSteel, [0.06, 2.9, 0.06], [(cell.minX + cell.maxX) / 2 + dx, 1.45, cell.maxZ + 0.12]);
		}
		addSign('机器人码垛工作站', 'ROBOT PALLETIZING CELL · RB-01', 'amber', 3.25, 0.78, [(cell.minX + cell.maxX) / 2, 2.55, cell.maxZ + 0.16], 0);

		// ---- 码垛机械臂（六轴 IK：腰转 / 大臂 / 小臂 / 腕部补偿） ----
		const robot = new THREE.Group();
		robot.position.set(ROBOT.baseX, 0, ROBOT.baseZ);
		kit.boxMesh(robot, mats.machineDark, [1.3, 0.12, 1.3], [0, 0.06, 0]);
		for (const bx of [-0.5, 0.5]) for (const bz of [-0.5, 0.5]) kit.cylMesh(robot, mats.rail, 0.05, 0.06, [bx, 0.14, bz], undefined, 10);
		kit.roundMesh(robot, mats.machineYellow, [0.88, 0.56, 0.88], [0, 0.4, 0]);
		kit.cylMesh(robot, mats.machineDark, 0.47, 0.12, [0, 0.15, 0], undefined, 26);
		const waist = new THREE.Group();
		waist.position.y = 0.72;
		robot.add(waist);
		kit.roundMesh(waist, mats.machineYellow, [0.68, 0.36, 0.76], [0, 0.16, 0]);
		kit.boxMesh(waist, mats.machineDark, [0.4, 0.14, 0.78], [-0.18, 0.32, 0]);
		const shoulder = new THREE.Group();
		shoulder.position.set(0, 0.65, 0);
		waist.add(shoulder);
		kit.cylMesh(shoulder, mats.machineYellow, 0.28, 0.62, [0, 0, 0], [Math.PI / 2, 0, 0], 22);
		kit.cylMesh(shoulder, mats.machineDark, 0.13, 0.66, [0, 0, 0], [Math.PI / 2, 0, 0], 16);
		kit.roundMesh(shoulder, mats.machineYellow, [2.02, 0.38, 0.42], [1.0, 0, 0]);
		kit.boxMesh(shoulder, mats.machineDark, [1.15, 0.16, 0.44], [1.0, 0.0, 0]);
		kit.cylMesh(shoulder, mats.rubber, 0.035, 1.45, [0.92, 0.22, 0.12], [0, 0, Math.PI / 2], 10);
		kit.boxMesh(shoulder, mats.machineDark, [0.62, 0.42, 0.52], [-0.28, 0.22, 0]);
		const elbow = new THREE.Group();
		elbow.position.set(2.1, 0, 0);
		shoulder.add(elbow);
		kit.cylMesh(elbow, mats.machineYellow, 0.23, 0.5, [0, 0, 0], [Math.PI / 2, 0, 0], 20);
		kit.roundMesh(elbow, mats.machineYellow, [1.82, 0.27, 0.34], [0.92, 0, 0]);
		kit.boxMesh(elbow, mats.machineDark, [0.46, 0.22, 0.36], [0.34, 0.2, 0]);
		kit.cylMesh(elbow, mats.rubber, 0.028, 1.3, [1.0, 0.16, 0.1], [0, 0, Math.PI / 2], 10);
		const wrist = new THREE.Group();
		wrist.position.set(1.9, 0, 0);
		elbow.add(wrist);
		kit.cylMesh(wrist, mats.machineDark, 0.135, 0.3, [0.12, 0, 0], [0, 0, Math.PI / 2], 16);
		kit.cylMesh(wrist, mats.steelBright, 0.2, 0.05, [0.29, 0, 0], [0, 0, Math.PI / 2], 20);
		kit.roundMesh(wrist, mats.machineDark, [0.1, 0.5, 0.6], [0.36, 0, 0]);
		for (const cy of [-0.17, 0.17]) {
			for (const cz of [-0.21, 0.21]) {
				kit.cylMesh(wrist, mats.rubber, 0.05, 0.1, [0.46, cy, cz], [0, 0, Math.PI / 2], 12);
			}
		}
		kit.boxMesh(wrist, mats.ledGreen, [0.03, 0.1, 0.42], [0.41, 0, 0]);
		// 抓取中的纸箱（工具局部 +X = 向下；中心距腕关节 0.75）
		const carried = new THREE.Mesh(cartonGeo, mats.cardboard);
		carried.scale.set(0.5, 0.54, 0.7);
		carried.position.set(0.75, 0, 0);
		carried.castShadow = true;
		carried.visible = false;
		wrist.add(carried);
		group.add(robot);

		const L1 = 2.1;
		const L2 = 1.9;
		const GRIP = 0.5;
		const SH_Y = 1.37;
		const bx = ROBOT.baseX;
		const bz = ROBOT.baseZ;
		const setIK = (tx: number, gy: number, tz: number): void => {
			const dx = tx - bx;
			const dz = tz - bz;
			waist.rotation.y = Math.atan2(-dz, dx);
			const r = Math.hypot(dx, dz);
			const yr = gy + GRIP - SH_Y;
			const D = Math.min(L1 + L2 - 0.03, Math.max(0.3, Math.hypot(r, yr)));
			const base = Math.atan2(yr, r);
			const a = Math.acos(Math.min(1, Math.max(-1, (D * D + L1 * L1 - L2 * L2) / (2 * D * L1))));
			const g = Math.acos(Math.min(1, Math.max(-1, (L1 * L1 + L2 * L2 - D * D) / (2 * L1 * L2))));
			const th1 = base + a;
			const th2 = -(Math.PI - g);
			shoulder.rotation.z = th1;
			elbow.rotation.z = th2;
			wrist.rotation.z = -Math.PI / 2 - (th1 + th2);
		};
		const setTool = (x: number, y: number, z: number): void => setIK(x, y + 0.25, z);
		robotHandle = { root: robot, carried, setTool, setCarried: (v) => (carried.visible = v) };
		setTool(ROBOT.pickX, ROBOT.beltTop + 0.25 + 0.42, ROBOT.beltZ);
	}

	// ---- 空托盘库（入库线西侧围栏内西北角：叠放 5 只托盘 + 导向柱） ----
	{
		const px0 = ROBOT.palmX;
		const pz0 = ROBOT.palmZ;
		kit.boxMesh(group, mats.machineDark, [2.0, 0.1, 1.86], [px0, 0.05, pz0]);
		for (let i = 0; i < 5; i++) {
			const p = new THREE.Mesh(palletGeo, mats.palletWood);
			p.position.set(px0, 0.1 + i * 0.152, pz0);
			p.rotation.y = ((i % 3) - 1) * 0.02;
			p.castShadow = true;
			p.receiveShadow = true;
			group.add(p);
		}
		for (const pz of [-0.86, 0.86]) {
			kit.boxMesh(group, mats.machineYellow, [0.07, 1.25, 0.07], [px0 - 1.0, 0.625, pz0 + pz]);
			kit.boxMesh(group, mats.machineYellow, [0.07, 0.5, 0.07], [px0 + 1.0, 0.25, pz0 + pz]);
		}
	}

	// ---- 入库来料位（AGV 整托上料接驳位：底板 + 四角黄黑标识 + 导向立牌） ----
	{
		const spx = INBOUND_SUPPLY.x;
		const spz = INBOUND_SUPPLY.z;
		const pw = 1.9;
		const pd = 1.8;
		kit.boxMesh(group, mats.concrete, [pw, 0.030, pd], [spx, 0.015, spz], undefined, { cast: false });
		for (const sx of [-1, 1]) {
			for (const sz of [-1, 1]) {
				const px = spx + sx * (pw / 2 - 0.04);
				const pz = spz + sz * (pd / 2 - 0.04);
				kit.boxMesh(group, mats.hazard, [0.4, 0.014, 0.1], [px, 0.024, pz], [0, 0, 0], { cast: false });
				kit.boxMesh(group, mats.hazard, [0.1, 0.014, 0.4], [px - sx * 0.15, 0.024, pz - sz * 0.15], [0, 0, 0], { cast: false });
			}
		}
		kit.cylMesh(group, mats.columnSteel, 0.04, 1.35, [spx - 0.55, 0.675, spz - 1.12], undefined, 10);
		addSign('入库来料位', 'INBOUND SUPPLY · AGV PICK', 'blue', 1.5, 0.38, [spx, 1.42, spz - 1.12], 0);
	}

	// ---- 纸箱来料位（AGV 整托上料接驳位：底板 + 四角黄黑标识 + 导向立牌） ----
	{
		const sx = CARTON_SUPPLY.x;
		const sz = CARTON_SUPPLY.z;
		const pw = CARTON_SUPPLY.padW;
		const pd = CARTON_SUPPLY.padD;
		kit.boxMesh(group, mats.concrete, [pw, 0.030, pd], [sx, 0.015, sz], undefined, { cast: false });
		for (const ix of [-1, 1]) {
			for (const iz of [-1, 1]) {
				const px = sx + ix * (pw / 2 - 0.04);
				const pz = sz + iz * (pd / 2 - 0.04);
				kit.boxMesh(group, mats.hazard, [0.4, 0.014, 0.1], [px, 0.024, pz], [0, 0, 0], { cast: false });
				kit.boxMesh(group, mats.hazard, [0.1, 0.014, 0.4], [px - ix * 0.15, 0.024, pz - iz * 0.15], [0, 0, 0], { cast: false });
			}
		}
		const signZ = sz - pd / 2 - 0.28;
		kit.cylMesh(group, mats.columnSteel, 0.04, 1.35, [sx - 0.55, 0.675, signZ], undefined, 10);
		addSign('纸箱来料位', 'CARTON SUPPLY · AGV PICK', 'blue', 1.6, 0.4, [sx, 1.42, signZ], 0);
	}

	// ---- 纸箱上料接驳位（AGV 卸整托 → 拆托上料进纸箱供料线上料端：底板 + 四角黄黑标识 + 立牌 + 拆托桁架） ----
	let depalletizer: DepalletizerHandle;
	{
		const dx = CARTON_FEED_DOCK.x;
		const dz = CARTON_FEED_DOCK.z;
		const pw = CARTON_FEED_DOCK.padW;
		const pd = CARTON_FEED_DOCK.padD;
		kit.boxMesh(group, mats.concrete, [pw, 0.030, pd], [dx, 0.015, dz], undefined, { cast: false });
		for (const ix of [-1, 1]) {
			for (const iz of [-1, 1]) {
				const px = dx + ix * (pw / 2 - 0.04);
				const pz = dz + iz * (pd / 2 - 0.04);
				kit.boxMesh(group, mats.hazard, [0.4, 0.014, 0.1], [px, 0.024, pz], [0, 0, 0], { cast: false });
				kit.boxMesh(group, mats.hazard, [0.1, 0.014, 0.4], [px - ix * 0.15, 0.024, pz - iz * 0.15], [0, 0, 0], { cast: false });
			}
		}
		const signZ = dz - pd / 2 - 0.28;
		kit.cylMesh(group, mats.columnSteel, 0.04, 1.35, [dx - 0.75, 0.675, signZ], undefined, 10);
		addSign('纸箱上料接驳位', 'CARTON FEED · AGV DROP', 'amber', 2.1, 0.42, [dx, 1.42, signZ], 0);
		// 拆托上料桁架：双导轨自端罩东侧立柱伸到落料点上方（从端罩顶板上方跨过），取箱横梁 + 升降杆 + 吸盘抓手 + 随行纸箱
		const railY = GANTRY.railY;
		const rx0 = GANTRY.dropX - 0.38;
		const rx1 = dx + 1.35;
		const rcx = (rx0 + rx1) / 2;
		const rlen = rx1 - rx0;
		for (const rz of [10.15, 11.55]) {
			kit.boxMesh(group, mats.conveyorBlue, [rlen, 0.1, 0.08], [rcx, railY, rz]);
			kit.boxMesh(group, mats.machineYellow, [0.1, railY + 0.04, 0.1], [rx1 - 0.05, (railY + 0.04) / 2, rz]);
			kit.boxMesh(group, mats.machineDark, [0.3, 0.03, 0.3], [rx1 - 0.05, 0.015, rz]);
		}
		const gantry = new THREE.Group();
		gantry.position.set(GANTRY.restX, GANTRY.baseY, GANTRY.beamZ);
		kit.boxMesh(gantry, mats.machineYellow, [0.16, 0.14, 1.58], [0, 0, 0]);
		kit.boxMesh(gantry, mats.darkSteel, [0.12, 0.46, 0.12], [0, -0.3, 0]);
		kit.boxMesh(gantry, mats.steelBright, [0.82, 0.05, 0.64], [0, -0.51, 0]);
		const gantryCarton = new THREE.Mesh(cartonGeo, mats.cardboard);
		gantryCarton.scale.set(0.7, 0.5, 0.54);
		gantryCarton.position.set(0, -0.785, 0);
		gantryCarton.castShadow = true;
		gantryCarton.receiveShadow = true;
		gantryCarton.visible = false;
		gantry.add(gantryCarton);
		group.add(gantry);
		depalletizer = {
			restX: GANTRY.restX,
			dropX: GANTRY.dropX,
			beamZ: GANTRY.beamZ,
			setPose: (x, lift, carriedRelZ) => {
				gantry.position.set(x, GANTRY.baseY + lift, GANTRY.beamZ);
				gantryCarton.visible = carriedRelZ !== null;
				if (carriedRelZ !== null) gantryCarton.position.z = carriedRelZ;
			},
		};
	}

	// ---- 电控柜 + 三色信号灯（单元东侧外） ----
	{
		const cabX = -21.15;
		const cabZ = 12.7;
		kit.boxMesh(group, mats.machineDark, [0.72, 0.08, 0.5], [cabX, 0.04, cabZ]);
		kit.boxMesh(group, mats.machineGray, [0.64, 1.46, 0.42], [cabX, 0.81, cabZ]);
		const scr = new THREE.Mesh(new THREE.PlaneGeometry(0.36, 0.26), mats.screen);
		scr.position.set(cabX, 1.22, cabZ + 0.215);
		group.add(scr);
		for (let i = 0; i < 3; i++) {
			kit.boxMesh(group, i === 0 ? mats.ledGreen : i === 1 ? mats.ledAmber : mats.ledRed, [0.06, 0.05, 0.02], [cabX - 0.18 + i * 0.12, 0.86, cabZ + 0.215]);
		}
		kit.cylMesh(group, mats.machineDark, 0.035, 0.42, [cabX + 0.2, 1.75, cabZ], undefined, 10);
		kit.cylMesh(group, mats.machineDark, 0.075, 0.07, [cabX + 0.2, 1.99, cabZ], undefined, 14);
		// 三色信号灯：运行中仅绿灯点亮，黄/红熄灭（不再三灯常亮）
		const stackMats = [
			[new THREE.MeshStandardMaterial({ color: 0x0b3a24, emissive: 0x3ce27a, emissiveIntensity: 2.4, roughness: 0.3 }), 2.08],
			[new THREE.MeshStandardMaterial({ color: 0x2a1c08, emissive: 0xffa41c, emissiveIntensity: 0.16, roughness: 0.3 }), 2.2],
			[new THREE.MeshStandardMaterial({ color: 0x2a1010, emissive: 0xff3b30, emissiveIntensity: 0.1, roughness: 0.3 }), 2.32],
		] as Array<[THREE.MeshStandardMaterial, number]>;
		for (const [mat, y] of stackMats) {
			mat.userData.owned = true;
			const lamp = new THREE.Mesh(new THREE.CylinderGeometry(0.068, 0.068, 0.11, 14), mat);
			lamp.position.set(cabX + 0.2, y, cabZ);
			lamp.castShadow = true;
			group.add(lamp);
		}
	}

	// =====================================================================
	// 5. 出库暂存货位（3×2 库位） + AGV 卸货接驳位
	// =====================================================================
	{
		const bays: Array<[number, number, number[] | null, { wrap?: boolean; kind?: 'double' | 'bins' }]> = [
			[17.6, 10.9, [4, 4, 3], {}],
			[22.0, 10.9, [4, 4], { wrap: true }],
			[26.4, 10.9, [4, 3], {}],
			[17.6, 15.1, null, { kind: 'double' }],
			[22.0, 15.1, [4, 4, 2], {}],
			[26.4, 15.1, null, { kind: 'bins' }],
		];
		let bayNo = 0;
		for (const [bx, bz, layers, opt] of bays) {
			bayNo++;
			if (layers) {
				addPalletStack(group, bx, 0, bz, layers, { wrap: opt.wrap });
			} else if (opt.kind === 'double') {
				// 沿 Z 前后排两托：北侧叠两空托、南侧一托码货，均在库位框内不互穿
				for (let i = 0; i < 2; i++) {
					const p = new THREE.Mesh(palletGeo, mats.palletWood);
					p.position.set(bx, i * 0.152, bz - 0.77);
					p.rotation.y = 0.03 * i;
					p.castShadow = true;
					p.receiveShadow = true;
					group.add(p);
				}
				addPalletStack(group, bx, 0, bz + 0.77, [4]);
			} else {
				const p = new THREE.Mesh(palletGeo, mats.palletWood);
				p.position.set(bx, 0, bz);
				p.castShadow = true;
				p.receiveShadow = true;
				group.add(p);
				kit.roundMesh(group, mats.binBlue, [1.5, 0.52, 1.1], [bx - 0.02, PALLET_TOP + 0.26, bz - 0.1]);
				kit.roundMesh(group, mats.binBlue, [1.58, 0.06, 1.18], [bx - 0.02, PALLET_TOP + 0.54, bz - 0.1]);
				kit.roundMesh(group, mats.binGreen, [1.14, 0.36, 0.86], [bx + 0.02, 0.18, bz + 0.98]);
				kit.roundMesh(group, mats.binGreen, [1.2, 0.04, 0.92], [bx + 0.02, 0.38, bz + 0.98]);
			}
			const sx = bx - 1.9;
			const sz = bz + 1.72;
			kit.cylMesh(group, mats.columnSteel, 0.03, 1.35, [sx, 0.675, sz], undefined, 10);
			addSign(`暂存位 0${bayNo}`, `OUTBOUND STAGE ${bayNo}`, 'green', 1.3, 0.32, [sx + 0.42, 1.42, sz], 0);
		}
		// AGV 卸货接驳位（3 个，紧贴暂存位南缘、南边搭接 AGV 主通道）：底板 + 四角黄黑标识
		for (const bx of STAGING.xs) {
			kit.boxMesh(group, mats.concrete, [STAGING.padW, 0.030, STAGING.padD], [bx, 0.015, STAGING.padZ], undefined, { cast: false });
			for (const sx of [-1, 1]) {
				for (const sz of [-1, 1]) {
					const px = bx + sx * (STAGING.padW / 2 - 0.04);
					const pz = STAGING.padZ + sz * (STAGING.padD / 2 - 0.04);
					kit.boxMesh(group, mats.hazard, [0.4, 0.014, 0.1], [px, 0.024, pz], [0, 0, 0], { cast: false });
					kit.boxMesh(group, mats.hazard, [0.1, 0.014, 0.4], [px - sx * 0.15, 0.024, pz - sz * 0.15], [0, 0, 0], { cast: false });
				}
			}
		}
		// 暂存区入口导向立牌（立牌在接驳位排西侧、主通道北侧，不挡道）
		kit.cylMesh(group, mats.columnSteel, 0.05, 2.9, [15.1, 1.45, 17.3], undefined, 12);
		addSign('出库暂存区', 'OUTBOUND STAGING · 6 BAYS', 'green', 2.7, 0.68, [15.1, 2.6, 17.45], 0);
	}

	// =====================================================================
	// 6. AGV 路线：出库/入库主环线 + 纸箱配送专线（各自曲线 + 地面箭头路线带 + 黄色边线）
	// =====================================================================
	const buildPath = (points: Array<[number, number]>) => {
		const curve = new THREE.CatmullRomCurve3(
			points.map(([x, z]) => new THREE.Vector3(x, 0, z)),
			true,
			'centripetal'
		);
		curve.arcLengthDivisions = 600;
		const length = curve.getLength();
		const sample = (u: number): { x: number; z: number; yaw: number } => {
			const uu = ((u % 1) + 1) % 1;
			const p = curve.getPointAt(uu);
			const t = curve.getTangentAt(uu);
			return { x: p.x, z: p.z, yaw: Math.atan2(-t.z, t.x) };
		};
		const nearestU = (tx: number, tz: number): number => {
			let best = 0;
			let bd = Infinity;
			const N = 900;
			for (let i = 0; i < N; i++) {
				const u = i / N;
				const p = curve.getPointAt(u);
				const d = (p.x - tx) * (p.x - tx) + (p.z - tz) * (p.z - tz);
				if (d < bd) {
					bd = d;
					best = u;
				}
			}
			return best;
		};
		const forward = (u: number, targetU: number): number => {
			const d = (((targetU - u) % 1) + 1) % 1;
			return d * length;
		};
		// 路线带网格：沿曲线采样左右偏移点，u = 弧长 / 4.8 让箭头纹理连续
		const buildRibbon = (width: number, y: number, material: THREE.Material): THREE.Mesh => {
			const segs = 420;
			const pos: number[] = [];
			const uv: number[] = [];
			const idx: number[] = [];
			for (let i = 0; i <= segs; i++) {
				const u = (i % segs) / segs;
				const p = curve.getPointAt(u);
				const t = curve.getTangentAt(u);
				const nx = -t.z;
				const nz = t.x;
				const s = (i / segs) * length;
				pos.push(p.x + nx * (width / 2), y, p.z + nz * (width / 2), p.x - nx * (width / 2), y, p.z - nz * (width / 2));
				uv.push((s / 4.8) % 64, 1, (s / 4.8) % 64, 0);
				if (i < segs) {
					const a = i * 2;
					idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3);
				}
			}
			const geo = new THREE.BufferGeometry();
			geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
			geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
			geo.setIndex(idx);
			geo.computeVertexNormals();
			const mesh = new THREE.Mesh(geo, material);
			mesh.castShadow = false;
			mesh.receiveShadow = true;
			group.add(mesh);
			return mesh;
		};
		buildRibbon(2.5, 0.014, mats.lineYellow);
		buildRibbon(2.26, 0.022, mats.lane);
		return { curve, length, sample, nearestU, forward };
	};
	const mainPath = buildPath(AGV_LOOP_POINTS);
	const loop: AgvLoopHandle = {
		curve: mainPath.curve,
		length: mainPath.length,
		sample: mainPath.sample,
		forward: mainPath.forward,
		uDock: mainPath.nearestU(AGV.dockX, AGV.dockZ),
		uInPick: mainPath.nearestU(AGV.dockX, AGV.inPickZ),
		uInDock: mainPath.nearestU(AGV.dockX, AGV.inDockZ),
		padUs: STAGING.xs.map((x) => mainPath.nearestU(x, AGV.laneOutZ)),
		padPoints: STAGING.xs.map((x) => ({ x, z: AGV.laneOutZ })),
	};
	const cartonPath = buildPath(AGV_CARTON_LOOP_POINTS);
	const cartonLoop: CartonLoopHandle = {
		curve: cartonPath.curve,
		length: cartonPath.length,
		sample: cartonPath.sample,
		forward: cartonPath.forward,
		uCartonPick: cartonPath.nearestU(CARTON_SUPPLY.x, CARTON_SUPPLY.agvZ),
		uCartonDrop: cartonPath.nearestU(CARTON_FEED_DOCK.x, CARTON_FEED_DOCK.agvZ),
	};

	// =====================================================================
	// 7. 联动货载单元池（托盘 + 8 箱，按需借出 / 归还）
	// =====================================================================
	const units: LoadUnit[] = [];
	const makeUnit = (): LoadUnit => {
		const g = new THREE.Group();
		const pallet = new THREE.Mesh(palletGeo, mats.palletWood);
		pallet.castShadow = true;
		pallet.receiveShadow = true;
		g.add(pallet);
		const cartons: THREE.Mesh[] = [];
		for (let layer = 0; layer < 2; layer++) {
			for (const [ox, oz] of SLOT_OFFSETS) {
				const c = new THREE.Mesh(cartonGeo, mats.cardboard);
				c.scale.set(0.7, 0.5, 0.54);
				c.position.set(ox, PALLET_TOP + 0.25 + layer * 0.51, oz);
				c.castShadow = true;
				c.receiveShadow = true;
				g.add(c);
				cartons.push(c);
			}
		}
		g.visible = false;
		flowGroup.add(g);
		return { group: g, cartons, active: false };
	};
	const acquireUnit = (): LoadUnit => {
		let unit = units.find((u) => !u.active);
		if (!unit) {
			unit = makeUnit();
			units.push(unit);
		}
		unit.active = true;
		unit.group.visible = true;
		unit.group.rotation.y = 0;
		return unit;
	};
	const releaseUnit = (unit: LoadUnit): void => {
		unit.active = false;
		unit.group.visible = false;
	};
	const resetUnits = (): void => {
		for (const u of units) {
			u.active = false;
			u.group.visible = false;
		}
		for (const c of feedCartons) c.visible = false;
	};

	// =====================================================================
	// 8. 静态设备动画：滚筒旋转 + 纸箱皮带贴图滚动
	// =====================================================================
	let spin = 0;
	const update = (dt: number, running: boolean): void => {
		if (!running) return;
		spin += dt * 3.2;
		for (const bank of rollerBanks) bank.update(spin);
		tex.belt.offset.x = (tex.belt.offset.x - (dt * 0.62) / 2.4) % 1;
	};

	return {
		group,
		flowGroup,
		robot: robotHandle,
		inspection,
		loop,
		cartonLoop,
		depalletizer,
		feedCartons,
		acquireUnit,
		releaseUnit,
		resetUnits,
		update,
	};
}
