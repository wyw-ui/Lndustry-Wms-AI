// ============================================================================
// 实例化图层：库位格子 / 托盘 / 货箱全部使用 InstancedMesh。
//
// 【为什么要实例化】WMS 仓库动辄上千个库位、上千个货箱，如果每个箱子都建一个
//   Mesh，就会有上千次 Draw Call，帧率直接掉到个位数。InstancedMesh 把同几何体、
//   同材质的对象合并成「一次绘制调用」，上千个箱子也只占 1 个 Draw Call。
//
// 【动画口径】本文件只维护「槽位 → 实例矩阵」：
//   · 库位层：一次构建后静态不变；
//   · 托盘层：move/upsert/remove 只改对应实例的矩阵，Three.js 下一帧自动生效，
//     不需要重建 Mesh，也不会触发 Vue 重渲染（动画走渲染循环，不 occupation 响应式）。
//   页面把后端快照（Vue ref）交给 threeScene.render → 这里重新铺实例矩阵，
//   数据变化 = 矩阵变化，保持「数据驱动」。
//
// 【拾取口径】两个 InstancedMesh 的 userData 都带 cellIds / cellCodes（按实例下标），
//   Raycaster 命中后拿 instanceId 即可换回库位 Id 与库位码。
// ============================================================================
import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { MM_SCALE, PALLET_W, PALLET_D, MAX_W, MAX_D } from './dimensions';
import type { CellBoxSize } from './dimensions';

// 尺寸口径统一由 dimensions.ts 派生（含统一放大比例 SCALE），本文件不再维护固定数值
export type { CellBoxSize } from './dimensions';

/** 容器外观参数：类型 + 长宽高(mm)，来自后端快照或登录只读的容器查询 */
export interface PalletStyle {
	/** 1托盘 2料箱 3周转箱 4铁笼 */
	type?: number;
	long?: number | null;
	wide?: number | null;
	height?: number | null;
}

/** 货箱颜色板：按库位 Id 取色，保证同一库位每次加载颜色稳定 */
const CARGO_COLORS = [0xd8b56a, 0x6fbf8f, 0xd8895a, 0x5aa5c9, 0xc9ced6, 0xb0885a];

// MM_SCALE / PALLET_W / PALLET_D / MAX_W / MAX_D 统一从 dimensions.ts 导入：
// 容器 footprint 由库位格子尺寸派生，场景整体放大时随 root 等比缩放。

/**
 * 容器类型的视觉参数（P0 只做「颜色 + 比例」区分）：
 *   · 托盘：木质底板 + 3 条支脚 + 面板；
 *   · 料箱/周转箱/铁笼：按容器高度生成箱体，顶面用浅色面板勾边。
 */
const CONTAINER_PROFILE: Record<number, { bodyH: number; feetH: number; deckH: number; body: number; deck: number }> = {
	1: { bodyH: 0.06, feetH: 0.09, deckH: 0.05, body: 0x8a6537, deck: 0xc09a63 },
	2: { bodyH: 0.5, feetH: 0, deckH: 0.04, body: 0x2f6fbf, deck: 0x7fb3e8 },
	3: { bodyH: 0.32, feetH: 0, deckH: 0.04, body: 0x2f9e6a, deck: 0x82d9ae },
	4: { bodyH: 0.9, feetH: 0, deckH: 0.05, body: 0x5a6675, deck: 0x93a2b5 },
};

/** 单个实例的外观快照：尺寸/高度只在 upsert 时算一次，逐帧动画直接复用 */
interface ContainerLook {
	bodyH: number;
	feetH: number;
	deckH: number;
	topY: number;
	w: number;
	d: number;
	body: number;
	deck: number;
}

/** 库位层构建参数：一个库位 = 一个实例 */
export interface CellInstance {
	id: number;
	code: string;
	x: number;
	y: number;
	z: number;
	color: number;
	hasTask: boolean;
	/** 巷道方向（±1）：指示灯条要贴在靠巷道的一侧，双排货架才不会贴反 */
	aisleSign: number;
}

/**
 * 托盘 + 货箱实例层。
 * 槽位按需分配、删除后回收；未使用的槽位用零缩放矩阵隐藏，不参与渲染与拾取。
 *
 * 【空容器 / 有货容器的可视区分】这是本层最重要的口径：
 *   · 只有托盘/料箱、没有装载明细（loadLevel=0）→ 只画容器本身，不画货箱；
 *   · 容器上有物料（loadLevel=1/2/3）→ 容器顶部再画一个货箱，高度按装载分档缩放。
 *   这样现场一眼就能区分「空托盘占位」和「托盘+物料」。
 */
export class PalletInstances {
	readonly group = new THREE.Group();
	/** 容器主体（托盘底板 / 料箱箱体） */
	readonly palletMesh: THREE.InstancedMesh;
	/** 托盘支脚：其他容器类型零高度隐藏 */
	readonly feetMesh: THREE.InstancedMesh;
	/** 顶面板：木托盘面板 / 料箱箱沿 */
	readonly deckMesh: THREE.InstancedMesh;
	readonly cargoMesh: THREE.InstancedMesh;

	private readonly capacity: number;
	private readonly cellHeight: number;
	private readonly indexById = new Map<number, number>();
	/** 每个容器实例的装载分档：0空 1少量 2半载 3满载 */
	private readonly levelById = new Map<number, number>();
	/** 每个容器实例的尺寸/配色：类型或尺寸变化时更新 */
	private readonly lookById = new Map<number, ContainerLook>();
	private readonly freeIndexes: number[] = [];
	private readonly dummy = new THREE.Object3D();
	private nextIndex = 0;

	/** 装载分档 → 货箱高度比例（0 档不画货箱） */
	private static readonly LEVEL_SCALE = [0, 0.42, 0.7, 1];

	constructor(capacity: number, cellHeight: number) {
		this.capacity = Math.max(8, capacity);
		this.cellHeight = cellHeight;

		// 几何体统一 1×1×1、原点在底面中心：实例矩阵只写位置 + 缩放，就能按容器尺寸还原
		const unit = () => {
			const geo = new THREE.BoxGeometry(1, 1, 1);
			geo.translate(0, 0.5, 0);
			return geo;
		};
		const bodyGeo = unit();
		const deckGeo = unit();
		// 托盘支脚：3 个方块合并成一个几何体，仍然只占 1 个 Draw Call
		const feetGeo = mergeGeometries(
			[-0.41, 0, 0.41].map((x) => {
				const g = new THREE.BoxGeometry(0.18, 1, 1);
				g.translate(x, 0.5, 0);
				return g;
			})
		)!;
		const cargoGeo = unit();

		const bodyMat = new THREE.MeshStandardMaterial({ roughness: 0.82, metalness: 0.05 });
		const feetMat = new THREE.MeshStandardMaterial({ roughness: 0.9 });
		const deckMat = new THREE.MeshStandardMaterial({ roughness: 0.72 });
		const cargoMat = new THREE.MeshStandardMaterial({ roughness: 0.7, metalness: 0.05 });

		this.palletMesh = new THREE.InstancedMesh(bodyGeo, bodyMat, this.capacity);
		this.feetMesh = new THREE.InstancedMesh(feetGeo, feetMat, this.capacity);
		this.deckMesh = new THREE.InstancedMesh(deckGeo, deckMat, this.capacity);
		this.cargoMesh = new THREE.InstancedMesh(cargoGeo, cargoMat, this.capacity);

		const hidden = new THREE.Matrix4().makeScale(0, 0, 0);
		for (const mesh of [this.palletMesh, this.feetMesh, this.deckMesh, this.cargoMesh]) {
			mesh.count = this.capacity;
			mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
			// 实例会跟随货叉移动，禁用视锥剔除，避免包围球未更新时整层闪没
			mesh.frustumCulled = false;
			mesh.userData.cellIds = new Array<number>(this.capacity).fill(0);
			mesh.userData.cellCodes = new Array<string>(this.capacity).fill('');
			for (let i = 0; i < this.capacity; i++) mesh.setMatrixAt(i, hidden);
			mesh.instanceMatrix.needsUpdate = true;
		}
		this.group.add(this.palletMesh, this.feetMesh, this.deckMesh, this.cargoMesh);
	}

	/**
	 * 新增或覆盖一个容器；同 Id 复用原实例，保证动画中途刷新不会跳位。
	 * level 不传时沿用该实例上一次的装载分档；style 不传时沿用上一次的容器外观。
	 */
	upsert(id: number, x: number, y: number, z: number, level?: number, style?: PalletStyle): void {
		let index = this.indexById.get(id);
		if (index === undefined) {
			index = this.freeIndexes.pop() ?? this.nextIndex++;
			if (index >= this.capacity) return; // 容量已按库位数预留，正常不会走到这里
			this.indexById.set(id, index);
		}
		if (level !== undefined) this.levelById.set(id, Math.max(0, Math.min(3, Math.round(level))));
		if (style) this.lookById.set(id, this.lookOf(style));
		const look = this.lookById.get(id) ?? this.lookOf({});
		this.writeMatrix(index, x, y, z, this.levelById.get(id) ?? 0, look);

		// 容器类型/尺寸不同 → 实例颜色不同；货箱仍按库位 Id 取色，保证同一库位颜色稳定
		this.palletMesh.setColorAt(index, new THREE.Color(look.body));
		this.feetMesh.setColorAt(index, new THREE.Color(look.body));
		this.deckMesh.setColorAt(index, new THREE.Color(look.deck));
		this.cargoMesh.setColorAt(index, new THREE.Color(CARGO_COLORS[Math.abs(id) % CARGO_COLORS.length]));
		this.palletMesh.userData.cellIds[index] = id;
		this.feetMesh.userData.cellIds[index] = id;
		this.deckMesh.userData.cellIds[index] = id;
		this.cargoMesh.userData.cellIds[index] = id;
		for (const mesh of [this.palletMesh, this.feetMesh, this.deckMesh, this.cargoMesh]) {
			if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
		}
	}

	/** 只更新已有容器的位置（动画逐帧调用，O(1)，不重建任何对象） */
	move(id: number, x: number, y: number, z: number): void {
		const index = this.indexById.get(id);
		if (index === undefined) return;
		const look = this.lookById.get(id) ?? this.lookOf({});
		this.writeMatrix(index, x, y, z, this.levelById.get(id) ?? 0, look);
	}

	/** 单独改装载分档（盘点/入库后数量变化时用；位置保持不变） */
	setLevel(id: number, level: number): void {
		this.levelById.set(id, Math.max(0, Math.min(3, Math.round(level))));
	}

	/** 移除容器并回收实例槽位（出库离场 / 移库源位清空） */
	remove(id: number): void {
		const index = this.indexById.get(id);
		if (index === undefined) return;
		const hidden = new THREE.Matrix4().makeScale(0, 0, 0);
		for (const mesh of [this.palletMesh, this.feetMesh, this.deckMesh, this.cargoMesh]) {
			mesh.setMatrixAt(index, hidden);
			mesh.instanceMatrix.needsUpdate = true;
			mesh.userData.cellIds[index] = 0;
		}
		this.indexById.delete(id);
		this.levelById.delete(id);
		this.lookById.delete(id);
		this.freeIndexes.push(index);
	}

	/** 释放 GPU 资源 */
	dispose(): void {
		for (const mesh of [this.palletMesh, this.feetMesh, this.deckMesh, this.cargoMesh]) {
			mesh.geometry.dispose();
			(mesh.material as THREE.Material).dispose();
			mesh.instanceColor?.dispose();
		}
		this.group.clear();
	}

	/** 容器外观：类型定配色/基础高度，mm 尺寸定 footprint（缺失回退标准托盘） */
	private lookOf(style: PalletStyle): ContainerLook {
		const type = style.type && style.type > 0 ? style.type : 1;
		const profile = CONTAINER_PROFILE[type] ?? CONTAINER_PROFILE[1];
		const longMm = Number(style.long) || 0;
		const wideMm = Number(style.wide) || 0;
		const heightMm = Number(style.height) || 0;
		const w = clamp(longMm > 0 ? longMm * MM_SCALE : PALLET_W, 0.6, MAX_W);
		const d = clamp(wideMm > 0 ? wideMm * MM_SCALE : PALLET_D, 0.5, MAX_D);
		// 料箱/周转箱/铁笼按容器高度还原；托盘保持固定托盘厚度（高度字段是整托高度，不参与）
		const bodyH =
			type === 1 ? profile.bodyH : clamp(heightMm > 0 ? heightMm * MM_SCALE : profile.bodyH, 0.22, this.cellHeight * 0.5);
		const feetH = type === 1 ? profile.feetH : 0;
		return {
			bodyH,
			feetH,
			deckH: profile.deckH,
			topY: bodyH + feetH + profile.deckH,
			w,
			d,
			body: profile.body,
			deck: profile.deck,
		};
	}

	private writeMatrix(index: number, x: number, y: number, z: number, level: number, look: ContainerLook): void {
		// 底板 + 支脚 + 面板：从下往上叠，全部以容器底面中心为原点
		this.writePart(this.palletMesh, index, x, y, z, look.w, look.bodyH, look.d);
		this.writePart(this.feetMesh, index, x, y + look.bodyH, z, look.w, look.feetH, look.d);
		const deckY = y + look.bodyH + look.feetH;
		this.writePart(this.deckMesh, index, x, deckY, z, look.w * 1.04, look.deckH, look.d * 1.04);

		// 货箱：空容器零高度隐藏；有货按装载分档叠在容器顶部，并限制不超过层高
		const cargoScale = PalletInstances.LEVEL_SCALE[level] ?? 0;
		const cargoH = Math.min(this.cellHeight * 0.46 * cargoScale, Math.max(0, this.cellHeight * 0.92 - look.topY));
		this.writePart(this.cargoMesh, index, x, y + look.topY, z, look.w * 0.82, cargoH, look.d * 0.8);

		for (const mesh of [this.palletMesh, this.feetMesh, this.deckMesh, this.cargoMesh]) {
			mesh.instanceMatrix.needsUpdate = true;
		}
	}

	/** 写一个「底面中心 + 尺寸」的实例矩阵；高度为 0 时用极小值代替，等价于隐藏 */
	private writePart(
		mesh: THREE.InstancedMesh,
		index: number,
		x: number,
		y: number,
		z: number,
		w: number,
		h: number,
		d: number
	): void {
		this.dummy.position.set(x, y, z);
		this.dummy.rotation.set(0, 0, 0);
		this.dummy.scale.set(w, h > 0 ? h : 0.0001, d);
		this.dummy.updateMatrix();
		mesh.setMatrixAt(index, this.dummy.matrix);
	}
}

/**
 * 库位实例层：半透明可点击方格（1 个 InstancedMesh）+ 合并后的边框线
 * （普通库位与任务库位各 1 个 LineSegments），总共 3 次 Draw Call。
 */
export class CellInstances {
	readonly group = new THREE.Group();
	readonly hitMesh: THREE.InstancedMesh;
	/** 库位指示灯条：贴着格子前沿，颜色跟随状态，作业中一眼可见 */
	readonly ledMesh: THREE.InstancedMesh;

	constructor(cells: CellInstance[], box: CellBoxSize) {
		const geo = new THREE.BoxGeometry(box.w, box.h, box.d);
		const mat = new THREE.MeshStandardMaterial({
			transparent: true,
			opacity: 0.16,
			depthWrite: false,
			roughness: 0.6,
		});
		this.hitMesh = new THREE.InstancedMesh(geo, mat, Math.max(1, cells.length));
		this.hitMesh.count = cells.length;
		this.hitMesh.frustumCulled = false;
		this.hitMesh.userData.cellIds = cells.map((c) => c.id);
		this.hitMesh.userData.cellCodes = cells.map((c) => c.code);

		// 指示灯条：薄薄一条贴在库位前沿，替代参考页面里的库位 LED
		const ledGeo = new THREE.BoxGeometry(box.w * 0.92, 0.07, 0.08);
		const ledMat = new THREE.MeshBasicMaterial({ toneMapped: false });
		this.ledMesh = new THREE.InstancedMesh(ledGeo, ledMat, Math.max(1, cells.length));
		this.ledMesh.count = cells.length;
		this.ledMesh.frustumCulled = false;

		const dummy = new THREE.Object3D();
		cells.forEach((cell, index) => {
			dummy.position.set(cell.x, cell.y, cell.z);
			dummy.updateMatrix();
			this.hitMesh.setMatrixAt(index, dummy.matrix);
			this.hitMesh.setColorAt(index, new THREE.Color(cell.color));

			dummy.position.set(cell.x, cell.y - box.h / 2, cell.z + (cell.aisleSign ?? -1) * (box.d / 2 + 0.02));
			dummy.updateMatrix();
			this.ledMesh.setMatrixAt(index, dummy.matrix);
			this.ledMesh.setColorAt(index, new THREE.Color(cell.color));
		});
		this.hitMesh.instanceMatrix.needsUpdate = true;
		if (this.hitMesh.instanceColor) this.hitMesh.instanceColor.needsUpdate = true;
		this.ledMesh.instanceMatrix.needsUpdate = true;
		if (this.ledMesh.instanceColor) this.ledMesh.instanceColor.needsUpdate = true;
		this.group.add(this.hitMesh, this.ledMesh);

		// 边框按「普通 / 任务」分组一次性合并，避免每个库位一条 LineSegments
		const normal = buildBoxEdges(cells.filter((c) => !c.hasTask), box, 0x3f6ea8, 0.55);
		const task = buildBoxEdges(cells.filter((c) => c.hasTask), box, 0xffc53d, 0.9);
		if (normal) this.group.add(normal);
		if (task) this.group.add(task);
	}

	dispose(): void {
		this.hitMesh.geometry.dispose();
		(this.hitMesh.material as THREE.Material).dispose();
		this.hitMesh.instanceColor?.dispose();
		this.ledMesh.geometry.dispose();
		(this.ledMesh.material as THREE.Material).dispose();
		this.ledMesh.instanceColor?.dispose();
		this.group.traverse((child) => {
			const line = child as THREE.LineSegments;
			line.geometry?.dispose();
			(line.material as THREE.Material | undefined)?.dispose();
		});
		this.group.clear();
	}
}

/**
 * 把一批「中心点 + 尺寸」的立方体边框合并成一个 LineSegments。
 * 上千个库位也只有一次 Draw Call，专门解决「每格一条边框线」的性能问题。
 */
export function buildBoxEdges(
	points: { x: number; y: number; z: number }[],
	box: CellBoxSize,
	color: number,
	opacity: number
): THREE.LineSegments | null {
	if (!points.length) return null;
	const hw = box.w / 2;
	const hh = box.h / 2;
	const hd = box.d / 2;
	const corners = [
		[-hw, -hh, -hd],
		[hw, -hh, -hd],
		[hw, -hh, hd],
		[-hw, -hh, hd],
		[-hw, hh, -hd],
		[hw, hh, -hd],
		[hw, hh, hd],
		[-hw, hh, hd],
	];
	const edges = [
		[0, 1],
		[1, 2],
		[2, 3],
		[3, 0],
		[4, 5],
		[5, 6],
		[6, 7],
		[7, 4],
		[0, 4],
		[1, 5],
		[2, 6],
		[3, 7],
	];
	const positions = new Float32Array(points.length * edges.length * 2 * 3);
	let cursor = 0;
	for (const point of points) {
		for (const [a, b] of edges) {
			const pa = corners[a];
			const pb = corners[b];
			positions[cursor++] = point.x + pa[0];
			positions[cursor++] = point.y + pa[1];
			positions[cursor++] = point.z + pa[2];
			positions[cursor++] = point.x + pb[0];
			positions[cursor++] = point.y + pb[1];
			positions[cursor++] = point.z + pb[2];
		}
	}
	const geometry = new THREE.BufferGeometry();
	geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
	return new THREE.LineSegments(geometry, new THREE.LineBasicMaterial({ color, transparent: true, opacity }));
}

/** 数值夹逼：容器尺寸/高度兜底，避免异常配置把模型画穿 */
function clamp(value: number, min: number, max: number): number {
	return Math.min(max, Math.max(min, value));
}
