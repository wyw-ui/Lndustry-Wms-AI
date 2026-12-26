// 立体库货架系统：布局计算（按堆垛机分组，两排共享一条巷道）+ 实例化钢结构 + 真实库位托盘/货箱。
// 布局语义与 rack3d 保持一致：X=列(ColNo)、Y=层(LayerNo)、Z=排中心 + 深位方向，深位朝远离巷道一侧。
import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import {
	CELL_W,
	CELL_H,
	DEPTH_GAP,
	AISLE_HALF,
	RACK_FACE_OFFSET,
	BASE_Y,
	TOP_MARGIN,
	ZERO_X,
	PALLET_DROP,
	PALLET_W,
	PALLET_D,
	COL_BLOCK_GAP,
} from '../rack3d/dimensions';
import type { Board3DState, Board3DCell, Board3DAisle } from '../rack3d/types';
import type { TwinKit, TwinMaterials } from './twinMaterials';
import { disposeObject } from './twinMaterials';
import type { TwinTextures } from './twinTextures';

/** 托盘顶面高度（托盘几何自身高度） */
export const PALLET_TOP = 0.146;

export interface AisleSlot {
	aisleId: number;
	name: string;
	code: string;
	rowZ: number;
	rowX: number;
	/** +1/-1：从本排指向共享巷道 */
	aisleSign: number;
	/** +1/-1：深位背离巷道的方向 */
	deepSign: number;
	maxCol: number;
	maxLayer: number;
	hasDeep: boolean;
	height: number;
	frontZ: number;
	backZ: number;
	rackLen: number;
	x0: number;
}

export interface StackerGroup {
	key: string;
	code: string;
	name: string;
	deviceId: number | null;
	aisleZ: number;
	homeX: number;
	railStartX: number;
	railEndX: number;
	maxCol: number;
	maxLayer: number;
	height: number;
	slots: AisleSlot[];
}

export interface RackLayout {
	slots: Map<number, AisleSlot>;
	groups: StackerGroup[];
	cellPosition(cell: Board3DCell): THREE.Vector3;
}

/** 计算真实快照的货架布局：同一堆垛机的多排合并成一组，两排对称夹住共享巷道 */
export function computeRackLayout(state: Board3DState): RackLayout {
	const aisles = state.aisles ?? [];
	const maxColAll = Math.max(1, ...aisles.map((a) => a.maxCol || 1));
	const blockPitch = maxColAll * CELL_W + COL_BLOCK_GAP;
	const colOf = (a: Board3DAisle) => (a.colNo && a.colNo > 0 ? a.colNo : 1);
	const minCol = Math.min(...aisles.map(colOf), 1);
	const rowXOf = (a: Board3DAisle) => Math.max(0, colOf(a) - minCol) * blockPitch;

	// 分组 key：绑定了堆垛机的巷道按设备归组，未绑定设备的独立成组
	const groupsMap = new Map<string, Board3DAisle[]>();
	for (const aisle of aisles) {
		const key = aisle.stackerDeviceId != null
			? `dev:${aisle.stackerDeviceId}`
			: aisle.stackerCode
				? `code:${aisle.stackerCode}`
				: `aisle:${aisle.id}`;
		const list = groupsMap.get(key);
		if (list) list.push(aisle);
		else groupsMap.set(key, [aisle]);
	}
	const sortedGroups = [...groupsMap.values()].map((rows) =>
		[...rows].sort((a, b) => Number(!!a.isRelatedRow) - Number(!!b.isRelatedRow) || (a.rowNo ?? 0) - (b.rowNo ?? 0))
	);

	// 每组半宽按最大深位计算，组间沿 Z 依次排开
	const groupHalf = sortedGroups.map((rows) => {
		const maxDepth = Math.max(1, ...rows.map((a) => ((a.maxDepth ?? 1) > 1 || a.hasDoubleDepth ? 2 : 1)));
		const rowHalf = AISLE_HALF + RACK_FACE_OFFSET + (maxDepth - 1) * DEPTH_GAP;
		const bands = Math.max(1, Math.ceil(rows.length / 2));
		return rowHalf + (bands - 1) * rowHalf * 2;
	});
	const totalHalf = groupHalf.reduce((sum, h) => sum + h * 2, 0);
	let cursor = -totalHalf / 2;

	const slots = new Map<number, AisleSlot>();
	const groups: StackerGroup[] = [];
	sortedGroups.forEach((rows, gi) => {
		const half = groupHalf[gi];
		const pairCenter = cursor + half;
		cursor += half * 2;
		let aisleZ = pairCenter;
		let maxCol = 1;
		let maxLayer = 1;
		const slotList: AisleSlot[] = [];
		rows.forEach((aisle, rowIndex) => {
			const band = Math.floor(rowIndex / 2);
			const side = rowIndex % 2 === 0 ? 1 : -1;
			const center = pairCenter - band * half * 2;
			const rowZ = center + side * AISLE_HALF;
			const maxC = Math.max(1, aisle.maxCol || 1);
			const maxL = Math.max(1, aisle.maxLayer || 1);
			const hasDeep = (aisle.maxDepth ?? 1) > 1 || !!aisle.hasDoubleDepth;
			const slot: AisleSlot = {
				aisleId: aisle.id,
				name: aisle.name || aisle.code || `巷道${aisle.id}`,
				code: aisle.code || '',
				rowZ,
				rowX: rowXOf(aisle),
				aisleSign: -side,
				deepSign: side,
				maxCol: maxC,
				maxLayer: maxL,
				hasDeep,
				height: BASE_Y + maxL * CELL_H + TOP_MARGIN,
				frontZ: rowZ - side * RACK_FACE_OFFSET,
				backZ: rowZ + side * ((hasDeep ? DEPTH_GAP : 0) + RACK_FACE_OFFSET),
				rackLen: maxC * CELL_W,
				x0: ZERO_X + CELL_W / 2 + rowXOf(aisle),
			};
			slots.set(aisle.id, slot);
			slotList.push(slot);
			maxCol = Math.max(maxCol, maxC);
			maxLayer = Math.max(maxLayer, maxL);
			if (band === 0) aisleZ = center;
		});
		const first = rows[0];
		const height = BASE_Y + maxLayer * CELL_H + TOP_MARGIN;
		const railLen = maxCol * CELL_W + 10;
		const railStartX = ZERO_X + slotList[0].rowX - 4.5;
		groups.push({
			key: first.stackerDeviceId != null ? `dev:${first.stackerDeviceId}` : first.stackerCode || `aisle:${first.id}`,
			code: first.stackerCode || '',
			name: first.stackerName || '堆垛机',
			deviceId: first.stackerDeviceId ?? null,
			aisleZ,
			homeX: ZERO_X - 2.05,
			railStartX,
			railEndX: railStartX + railLen,
			maxCol,
			maxLayer,
			height,
			slots: slotList,
		});
	});

	const cellPosition = (cell: Board3DCell): THREE.Vector3 => {
		const slot = slots.get(cell.aisleId);
		const rowZ = slot?.rowZ ?? 0;
		const rowX = slot?.rowX ?? 0;
		const deepSign = slot?.deepSign ?? 1;
		return new THREE.Vector3(
			ZERO_X + rowX + Math.max(1, cell.colNo) * CELL_W,
			BASE_Y + Math.max(1, cell.layerNo) * CELL_H,
			rowZ + deepSign * (Math.max(1, cell.depthNo) - 1) * DEPTH_GAP
		);
	};
	return { slots, groups, cellPosition };
}

/** 木托盘合并几何：5 块顶板 + 9 个墩块 + 3 根底板，原点在底面中心 */
export function createPalletGeometry(w = PALLET_W, d = PALLET_D): THREE.BufferGeometry {
	const parts: THREE.BufferGeometry[] = [];
	const board = (
		bw: number,
		bh: number,
		bd: number,
		x: number,
		y: number,
		z: number,
		uo: number,
		vo: number
	) => {
		const g = new THREE.BoxGeometry(bw, bh, bd);
		const uv = g.attributes.uv as THREE.BufferAttribute;
		for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * 0.85 + uo, uv.getY(i) * 0.2 + vo);
		g.translate(x, y, z);
		parts.push(g);
	};
	// 底板（3 根枕木）
	for (const z of [-(d / 2 - 0.09), 0, d / 2 - 0.09]) board(w, 0.026, 0.14, 0, 0.013, z, 0.02, 0.1);
	// 墩块（3×3）
	for (const x of [-(w / 2 - 0.17), 0, w / 2 - 0.17]) {
		for (const z of [-(d / 2 - 0.1), 0, d / 2 - 0.1]) board(0.17, 0.09, 0.15, x, 0.071, z, 0.3, 0.4);
	}
	// 顶板（5 块，板间留缝）
	const zs = [-0.68, -0.345, 0, 0.345, 0.68].map((v) => (v * d) / 1.52);
	zs.forEach((z, i) => board(w, 0.03, 0.15, 0, 0.131, z, (i * 0.17) % 1, 0.08 + i * 0.11));
	const merged = mergeGeometries(parts, false);
	parts.forEach((p) => p.dispose());
	if (!merged) throw new Error('pallet geometry merge failed');
	return merged;
}

/** 纸箱圆角几何（单位尺寸，用实例缩放成各规格） */
export function createCartonGeometry(): THREE.BufferGeometry {
	return new RoundedBoxGeometry(1, 1, 1, 2, 0.04);
}

/** 确定性伪随机：同一库位每次刷新货箱摆放稳定 */
function hash01(seed: number): () => number {
	let s = (Math.abs(Math.floor(seed)) % 2147483647) || 17;
	return () => {
		s = (s * 16807) % 2147483647;
		return (s - 1) / 2147483646;
	};
}

export interface RackBuild {
	group: THREE.Group;
	hitMesh: THREE.InstancedMesh | null;
	hitCodes: string[];
	cellsByCode: Map<string, Board3DCell>;
	cellPositions: Map<string, THREE.Vector3>;
	/** 仅重建托盘/货箱占用层（快照每 15 秒刷新时避免全量重建货架与设备动画） */
	setOccupancy(cells: Board3DCell[]): void;
}

interface OccupancyLayer {
	group: THREE.Group;
	cellsByCode: Map<string, Board3DCell>;
}

/** 真实库位占用层：托盘 / 料箱 / 周转箱 / 货箱（可独立重建） */
function buildOccupancyLayer(
	cells: Board3DCell[],
	layout: RackLayout,
	mats: TwinMaterials,
	kit: TwinKit
): OccupancyLayer {
	const group = new THREE.Group();
	group.name = 'occupancy';
	const palletM: THREE.Matrix4[] = [];
	const palletC: THREE.Color[] = [];
	const cartonM: THREE.Matrix4[] = [];
	const cartonC: THREE.Color[] = [];
	const binM: THREE.Matrix4[] = [];
	const binRimM: THREE.Matrix4[] = [];
	const toteM: THREE.Matrix4[] = [];
	const toteRimM: THREE.Matrix4[] = [];
	const cellsByCode = new Map<string, Board3DCell>();

	const pushCarton = (x: number, y: number, z: number, w: number, h: number, d: number, ry: number, tint: number) => {
		cartonM.push(kit.matrix(x, y + h / 2, z, w, h, d, 0, ry, 0));
		cartonC.push(new THREE.Color(tint, tint * 0.975, tint * 0.94));
	};

	for (const cell of cells) {
		cellsByCode.set(cell.code, cell);
		if (!cell.hasPallet) continue;
		const pos = layout.cellPosition(cell);
		const baseY = pos.y - PALLET_DROP;
		const type = cell.containerType || 1;
		const rnd = hash01(cell.id);
		if (type === 2) {
			binM.push(kit.matrix(pos.x, baseY + 0.27, pos.z, 1.72, 0.54, 1.26));
			binRimM.push(kit.matrix(pos.x, baseY + 0.56, pos.z, 1.8, 0.06, 1.34));
			continue;
		}
		if (type === 3) {
			toteM.push(kit.matrix(pos.x, baseY + 0.19, pos.z, 1.26, 0.38, 0.94));
			toteRimM.push(kit.matrix(pos.x, baseY + 0.4, pos.z, 1.32, 0.05, 1.0));
			continue;
		}
		// 默认木托盘：实例化合并几何，按库位 Id 给轻微木色差异
		const jitterYaw = (rnd() - 0.5) * 0.05;
		palletM.push(kit.matrix(pos.x + (rnd() - 0.5) * 0.04, baseY, pos.z + (rnd() - 0.5) * 0.04, 1, 1, 1, 0, jitterYaw, 0));
		const t = 0.9 + rnd() * 0.14;
		palletC.push(new THREE.Color(t, t * 0.975, t * 0.94));

		if (!cell.hasCargo) continue;
		const load = Math.max(1, Math.min(3, cell.loadLevel || 2));
		const cw = 0.7;
		const cd = 0.54;
		const ch = 0.5;
		const gy = baseY + PALLET_TOP;
		const slots: Array<[number, number]> = [
			[-0.39, -0.325],
			[0.39, -0.325],
			[-0.39, 0.325],
			[0.39, 0.325],
		];
		if (load >= 2) {
			for (const [ox, oz] of slots) {
				const hh = ch * (0.95 + rnd() * 0.08);
				pushCarton(pos.x + ox + (rnd() - 0.5) * 0.03, gy, pos.z + oz + (rnd() - 0.5) * 0.03, cw, hh, cd, (rnd() - 0.5) * 0.07, 0.93 + rnd() * 0.1);
			}
		} else {
			pushCarton(pos.x - 0.38, gy, pos.z - 0.3, cw, ch * 0.98, cd, 0.03, 0.97);
			pushCarton(pos.x + 0.38, gy, pos.z - 0.3, cw, ch * 0.94, cd, -0.02, 0.92);
		}
		if (load >= 3) {
			for (const [ox, oz] of slots) {
				const hh = ch * (0.94 + rnd() * 0.08);
				pushCarton(pos.x + ox * 0.96 + (rnd() - 0.5) * 0.05, gy + ch + 0.02, pos.z + oz + (rnd() - 0.5) * 0.05, cw * 0.97, hh, cd, (rnd() - 0.5) * 0.1, 0.9 + rnd() * 0.1);
			}
		} else if (load === 2) {
			pushCarton(pos.x - 0.37, gy + ch + 0.02, pos.z + 0.02, cw * 0.96, ch * 0.94, cd, 0.05, 0.94);
			pushCarton(pos.x + 0.4, gy + ch + 0.02, pos.z - 0.04, cw * 0.94, ch * 0.9, cd * 0.95, -0.06, 0.9);
		}
	}

	if (palletM.length) {
		const palletGeo = createPalletGeometry();
		const mesh = new THREE.InstancedMesh(palletGeo, mats.palletWood, palletM.length);
		palletM.forEach((m, i) => {
			mesh.setMatrixAt(i, m);
			mesh.setColorAt(i, palletC[i]);
		});
		mesh.instanceMatrix.needsUpdate = true;
		if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
		mesh.castShadow = true;
		mesh.receiveShadow = true;
		mesh.computeBoundingSphere();
		group.add(mesh);
	}
	if (cartonM.length) {
		const cartonGeo = createCartonGeometry();
		const mesh = new THREE.InstancedMesh(cartonGeo, mats.cardboard, cartonM.length);
		cartonM.forEach((m, i) => {
			mesh.setMatrixAt(i, m);
			mesh.setColorAt(i, cartonC[i]);
		});
		mesh.instanceMatrix.needsUpdate = true;
		if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
		mesh.castShadow = true;
		mesh.receiveShadow = true;
		mesh.computeBoundingSphere();
		group.add(mesh);
	}
	const addSimple = (list: THREE.Matrix4[], mat: THREE.Material, round = false) => {
		if (!list.length) return;
		const geo = round ? kit.rounded : kit.box;
		const mesh = new THREE.InstancedMesh(geo, mat, list.length);
		list.forEach((m, i) => mesh.setMatrixAt(i, m));
		mesh.instanceMatrix.needsUpdate = true;
		mesh.castShadow = true;
		mesh.receiveShadow = true;
		mesh.computeBoundingSphere();
		mesh.userData.sharedGeo = true;
		group.add(mesh);
	};
	addSimple(binM, mats.binBlue, true);
	addSimple(binRimM, mats.binBlue, true);
	addSimple(toteM, mats.binGreen, true);
	addSimple(toteRimM, mats.binGreen, true);
	return { group, cellsByCode };
}

export function buildRacks(
	state: Board3DState,
	layout: RackLayout,
	mats: TwinMaterials,
	tex: TwinTextures,
	kit: TwinKit
): RackBuild {
	const group = new THREE.Group();
	group.name = 'racks';

	const uprights: THREE.Matrix4[] = [];
	const flanges: THREE.Matrix4[] = [];
	const bracesX: THREE.Matrix4[] = [];
	const tiesZ: THREE.Matrix4[] = [];
	const beams: THREE.Matrix4[] = [];
	const beamEnds: THREE.Matrix4[] = [];
	const kickplates: THREE.Matrix4[] = [];
	const rails: THREE.Matrix4[] = [];
	const sleepers: THREE.Matrix4[] = [];
	const busways: THREE.Matrix4[] = [];
	const busbars: THREE.Matrix4[] = [];
	const bumpers: THREE.Matrix4[] = [];
	const safetyPosts: THREE.Matrix4[] = [];

	// ===== 货架钢结构（每排独立构建） =====
	for (const slot of layout.slots.values()) {
		const { rowZ: _rowZ, maxCol, maxLayer, height, frontZ, backZ, aisleSign, x0, rackLen } = slot;
		const xMid = x0 + rackLen / 2;
		for (let c = 0; c <= maxCol; c++) {
			const x = x0 + c * CELL_W;
			for (const z of [frontZ, backZ]) {
				uprights.push(kit.matrix(x, height / 2, z, 0.18, height, 0.2));
				flanges.push(kit.matrix(x, 0.055, z, 0.46, 0.11, 0.46));
				// 柱间 Z 向拉结：把前后两片框架连成整体，双深货架的纵深结构一目了然
				for (let l = 0; l <= maxLayer; l++) {
					const beamY = Math.max(0.12, BASE_Y + l * CELL_H - PALLET_DROP - 0.28);
					tiesZ.push(kit.matrix(x, beamY, (frontZ + backZ) / 2, 0.1, 0.12, Math.abs(backZ - frontZ)));
				}
				// 顶部拉结
				tiesZ.push(kit.matrix(x, height - 0.06, (frontZ + backZ) / 2, 0.08, 0.08, Math.abs(backZ - frontZ)));
			}
		}
		// 柱间斜撑（正面/背面，底部 + 顶部各一道）
		const braceLen = Math.hypot(CELL_W - 0.18, 1.0);
		const braceAng = Math.atan2(1.0, CELL_W - 0.18);
		for (let c = 0; c < maxCol; c++) {
			const bx = x0 + (c + 0.5) * CELL_W;
			for (const z of [frontZ, backZ]) {
				bracesX.push(kit.matrix(bx, 0.66, z, braceLen, 0.07, 0.08, 0, 0, braceAng));
				bracesX.push(kit.matrix(bx, height - 0.66, z, braceLen, 0.07, 0.08, 0, 0, -braceAng));
			}
		}
		// 每层每跨：橙色横梁 + 梁端连接件
		const beamLen = CELL_W - 0.2;
		for (let l = 0; l <= maxLayer; l++) {
			const beamY = Math.max(0.12, BASE_Y + l * CELL_H - PALLET_DROP - 0.28);
			for (let c = 0; c < maxCol; c++) {
				const bx = x0 + (c + 0.5) * CELL_W;
				for (const z of [frontZ, backZ]) {
					beams.push(kit.matrix(bx, beamY, z, beamLen, 0.16, 0.12));
					for (const dx of [-1, 1]) {
						beamEnds.push(kit.matrix(bx + dx * (beamLen / 2 + 0.015), beamY + 0.02, z, 0.09, 0.27, 0.19));
					}
				}
			}
		}
		// 每层每跨：两根纵向托梁（沿纵深方向托住托盘底板，单深/深位通用；顶面 = 托盘底，底面 = 横梁顶）
		for (let l = 1; l <= maxLayer; l++) {
			const cellBaseY = BASE_Y + l * CELL_H - PALLET_DROP;
			const depth = Math.abs(backZ - frontZ);
			const zMid = (frontZ + backZ) / 2;
			for (let c = 0; c < maxCol; c++) {
				const bx = x0 + (c + 0.5) * CELL_W;
				for (const dx of [-1, 1]) {
					tiesZ.push(kit.matrix(bx + dx * 0.72, cellBaseY - 0.1, zMid, 0.1, 0.2, depth));
				}
			}
		}
		// 巷道侧防撞护脚（每跨一段黄黑警示板）
		for (let c = 0; c < maxCol; c++) {
			const bx = x0 + (c + 0.5) * CELL_W;
			kickplates.push(kit.matrix(bx, 0.21, frontZ + aisleSign * 0.15, CELL_W - 0.28, 0.34, 0.06));
		}
		// 顶部拉杆
		for (const z of [frontZ, backZ]) uprights.push(kit.matrix(xMid, height + 0.02, z, rackLen, 0.08, 0.08));
	}

	// ===== 堆垛机巷道共用设施（轨道 / 轨枕 / 滑触线 / 端头限位 / 光栅柱） =====
	for (const grp of layout.groups) {
		const { aisleZ, height, railStartX, railEndX } = grp;
		const railLen = railEndX - railStartX;
		const railMid = (railStartX + railEndX) / 2;
		for (const off of [-0.5, 0.5]) {
			rails.push(kit.matrix(railMid, 0.04, aisleZ + off, railLen, 0.08, 0.15));
			rails.push(kit.matrix(railMid, height - 0.1, aisleZ + off, railLen, 0.13, 0.12));
		}
		for (let x = railStartX + 0.6; x <= railEndX - 0.4; x += 2.2) {
			sleepers.push(kit.matrix(x, 0.01, aisleZ, 0.34, 0.02, 1.72));
		}
		busways.push(kit.matrix(railMid, height - 0.56, aisleZ - 1.08, railLen, 0.18, 0.3));
		busbars.push(kit.matrix(railMid, height - 0.43, aisleZ - 1.08, railLen, 0.04, 0.1));
		// 端头缓冲器 + 急停柱
		for (const off of [-0.62, 0.62]) {
			bumpers.push(kit.matrix(railEndX - 0.3, 0.52, aisleZ + off, 0.24, 0.72, 0.24));
		}
		bumpers.push(kit.matrix(railEndX + 0.15, 0.9, aisleZ + 1.0, 0.18, 1.7, 0.18));
		// 巷道入口安全光栅柱（黄黑立柱）
		for (const off of [-1.95, 1.95]) {
			safetyPosts.push(kit.matrix(railStartX - 0.35, 0.92, aisleZ + off, 0.14, 1.84, 0.14));
			safetyPosts.push(kit.matrix(railStartX - 0.35, 0.06, aisleZ + off, 0.34, 0.12, 0.34));
		}
		// 入口标牌：门架 + 双面牌
		const signX = railStartX - 0.5;
		for (const off of [-1.7, 1.7]) {
			kit.cylMesh(group, mats.columnSteel, 0.07, 4.1, [signX, 2.05, aisleZ + off], undefined, 10);
		}
		const signMat = new THREE.MeshStandardMaterial({
			map: tex.sign(`巷道 ${String(grp.slots[0]?.code || '01').replace(/[^0-9]/g, '') || '01'}`, `STACKER ${grp.code.toUpperCase()} · ${grp.name} · ${grp.slots.length} 排`, 'blue'),
			roughness: 0.45,
			metalness: 0.15,
		});
		signMat.userData.owned = true;
		const signBoard = new THREE.Mesh(new THREE.PlaneGeometry(3.5, 0.88), signMat);
		signBoard.position.set(signX - 0.09, 3.9, aisleZ);
		signBoard.rotation.y = -Math.PI / 2;
		group.add(signBoard);
	}

	const addInst = (
		geo: THREE.BufferGeometry,
		mat: THREE.Material,
		list: THREE.Matrix4[],
		shared = true,
		cast = true
	): THREE.InstancedMesh | null => {
		if (!list.length) return null;
		const mesh = new THREE.InstancedMesh(geo, mat, list.length);
		list.forEach((m, i) => mesh.setMatrixAt(i, m));
		mesh.instanceMatrix.needsUpdate = true;
		mesh.computeBoundingSphere();
		mesh.castShadow = cast;
		mesh.receiveShadow = true;
		if (shared) mesh.userData.sharedGeo = true;
		group.add(mesh);
		return mesh;
	};
	addInst(kit.rounded, mats.rackUpright, uprights);
	addInst(kit.rounded, mats.rackFlange, flanges);
	addInst(kit.box, mats.rackBrace, bracesX);
	addInst(kit.box, mats.rackUpright, tiesZ);
	addInst(kit.rounded, mats.rackBeam, beams);
	addInst(kit.box, mats.beamEnd, beamEnds);
	addInst(kit.box, mats.hazard, kickplates);
	addInst(kit.box, mats.rail, rails);
	addInst(kit.box, mats.sleeper, sleepers);
	addInst(kit.box, mats.busway, busways);
	addInst(kit.box, mats.busbar, busbars);
	addInst(kit.box, mats.darkSteel, bumpers);
	addInst(kit.box, mats.hazard, safetyPosts);

	// ===== 真实库位：隐藏拾取体（静态） + 可增量重建的占用层 =====
	const hitM: THREE.Matrix4[] = [];
	const hitCodes: string[] = [];
	const cellPositions = new Map<string, THREE.Vector3>();

	for (const cell of state.cells) {
		const pos = layout.cellPosition(cell);
		cellPositions.set(cell.code, pos.clone());
		hitM.push(kit.matrix(pos.x, pos.y + CELL_H * 0.1, pos.z, CELL_W * 0.92, CELL_H * 0.86, DEPTH_GAP * 0.8));
		hitCodes.push(cell.code);
	}

	let occupancy = buildOccupancyLayer(state.cells, layout, mats, kit);
	group.add(occupancy.group);
	const cellsByCode = occupancy.cellsByCode;
	const setOccupancy = (cells: Board3DCell[]) => {
		group.remove(occupancy.group);
		disposeObject(occupancy.group);
		occupancy = buildOccupancyLayer(cells, layout, mats, kit);
		group.add(occupancy.group);
		cellsByCode.clear();
		for (const [code, cell] of occupancy.cellsByCode) cellsByCode.set(code, cell);
	};

	// 隐藏拾取体：visible=false 不参与绘制，但 Raycaster 仍可命中
	let hitMesh: THREE.InstancedMesh | null = null;
	if (hitM.length) {
		const geo = new THREE.BoxGeometry(1, 1, 1);
		const mat = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false });
		hitMesh = new THREE.InstancedMesh(geo, mat, hitM.length);
		hitM.forEach((m, i) => hitMesh!.setMatrixAt(i, m));
		hitMesh.instanceMatrix.needsUpdate = true;
		hitMesh.computeBoundingSphere();
		hitMesh.visible = false;
		group.add(hitMesh);
	}

	return { group, hitMesh, hitCodes, cellsByCode, cellPositions, setOccupancy };
}
