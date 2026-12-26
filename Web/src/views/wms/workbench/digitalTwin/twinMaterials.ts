// 数字孪生材质库：统一 PBR 材质 + 共享单位几何体 + 构件放置助手。
// 金属件统一叠加划痕法线 + 环境反射，油漆件用半金属度模拟粉末喷涂，地坪/围栏等走独立贴图。
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import type { TwinTextures } from './twinTextures';

export function createTwinMaterials(tex: TwinTextures) {
	const normalScale = new THREE.Vector2(0.22, 0.22);
	const std = (p: THREE.MeshStandardMaterialParameters) => new THREE.MeshStandardMaterial(p);
	const painted = (color: number, metalness = 0.42, roughness = 0.4, extra: Partial<THREE.MeshStandardMaterialParameters> = {}) =>
		std({
			color,
			metalness,
			roughness,
			normalMap: tex.scratch,
			normalScale,
			envMapIntensity: 0.95,
			...extra,
		});

	const materials = {
		// ===== 货架 =====
		rackUpright: painted(0x2c69d6, 0.52, 0.4),
		rackBrace: painted(0x2253ae, 0.5, 0.44),
		rackFlange: painted(0x1b3f7c, 0.58, 0.42),
		rackBeam: painted(0xf07c1e, 0.46, 0.36),
		beamEnd: painted(0x2b323d, 0.6, 0.45),
		darkSteel: painted(0x2d3744, 0.65, 0.46),
		rail: std({ color: 0xa9b7c5, map: tex.brushed, metalness: 0.92, roughness: 0.32, envMapIntensity: 1.0, normalMap: tex.scratch, normalScale }),
		sleeper: std({ color: 0x8d959d, roughness: 0.92, metalness: 0.02 }),
		busway: painted(0x49535f, 0.6, 0.5),
		busbar: std({ color: 0xc4813a, metalness: 0.9, roughness: 0.3, envMapIntensity: 1.1 }),
		hazard: std({ map: tex.hazard, color: 0xffffff, metalness: 0.25, roughness: 0.56, envMapIntensity: 0.6 }),
		rubber: std({ color: 0x1b2026, roughness: 0.92, metalness: 0.02 }),

		// ===== 设备涂装 =====
		machineYellow: painted(0xf2b01c, 0.36, 0.36),
		machineOrange: painted(0xee7a1c, 0.36, 0.38),
		machineDark: painted(0x232a33, 0.55, 0.46),
		machineGray: painted(0x8e99a5, 0.5, 0.42),
		machineWhite: painted(0xe9eef3, 0.22, 0.4),
		conveyorBlue: painted(0x2560ac, 0.48, 0.38),
		conveyorDark: painted(0x1f2833, 0.5, 0.46),
		steelBright: std({ color: 0xc9d4df, map: tex.brushed, metalness: 0.93, roughness: 0.27, envMapIntensity: 1.25, normalMap: tex.scratch, normalScale }),
		roller: std({ color: 0xd2dbe4, map: tex.brushed, metalness: 0.95, roughness: 0.22, envMapIntensity: 1.25 }),
		chainRail: std({ color: 0x8b96a2, metalness: 0.88, roughness: 0.3, envMapIntensity: 1.1 }),

		// ===== 皮带 / 围栏 =====
		belt: std({ map: tex.belt, color: 0xffffff, roughness: 0.62, metalness: 0.04, envMapIntensity: 0.5 }),
		fenceMesh: std({
			map: tex.fence,
			color: 0xffffff,
			metalness: 0.65,
			roughness: 0.38,
			alphaTest: 0.32,
			side: THREE.DoubleSide,
			envMapIntensity: 1.0,
		}),
		fencePost: painted(0xf2b01c, 0.36, 0.38),

		// ===== 货物 =====
		palletWood: std({ map: tex.wood, color: 0xf4e3cc, roughness: 0.84, metalness: 0.02, envMapIntensity: 0.45 }),
		palletBlock: std({ map: tex.wood, color: 0xd8bd9c, roughness: 0.88, metalness: 0.02, envMapIntensity: 0.4 }),
		cardboard: std({ map: tex.cardboard, color: 0xffffff, roughness: 0.88, metalness: 0.02, envMapIntensity: 0.45 }),
		wetSeal: std({ map: tex.corrugated, color: 0xffffff, roughness: 0.85, metalness: 0.02 }),
		plasticWrap: new THREE.MeshPhysicalMaterial({
			color: 0xe6f1fa,
			roughness: 0.14,
			metalness: 0,
			transparent: true,
			opacity: 0.3,
			clearcoat: 1,
			clearcoatRoughness: 0.1,
			envMapIntensity: 1.6,
			depthWrite: false,
			side: THREE.DoubleSide,
		}),
		binBlue: new THREE.MeshPhysicalMaterial({ color: 0x2a6ac6, roughness: 0.42, metalness: 0.04, clearcoat: 0.6, clearcoatRoughness: 0.3, envMapIntensity: 0.9 }),
		binGreen: new THREE.MeshPhysicalMaterial({ color: 0x2c9c64, roughness: 0.42, metalness: 0.04, clearcoat: 0.6, clearcoatRoughness: 0.3, envMapIntensity: 0.9 }),
		glass: new THREE.MeshPhysicalMaterial({
			color: 0xcfe6fa,
			roughness: 0.05,
			metalness: 0,
			transparent: true,
			opacity: 0.24,
			envMapIntensity: 1.7,
			depthWrite: false,
			side: THREE.DoubleSide,
		}),

		// ===== 建筑 =====
		floor: std({
			map: tex.floor,
			color: 0xffffff,
			roughnessMap: tex.floorRough,
			roughness: 1.0,
			metalness: 0.05,
			envMapIntensity: 0.5,
			side: THREE.DoubleSide,
		}),
		wall: std({ map: tex.wall, color: 0xffffff, roughness: 0.82, metalness: 0.08, envMapIntensity: 0.45, side: THREE.DoubleSide }),
		// 屋面法线朝下：仅从室内可见（单面），相机从厂房上方看时不会整屏遮挡成灰格
		roof: std({ map: tex.roof, color: 0xffffff, roughness: 0.78, metalness: 0.12, envMapIntensity: 0.4 }),
		concrete: std({ map: tex.roughNoise, color: 0x9aa3ab, roughness: 0.92, metalness: 0.02 }),
		columnSteel: painted(0x9ba8b6, 0.5, 0.42),
		trussSteel: painted(0x7f8c9a, 0.55, 0.45),
		lineYellow: std({ color: 0xf3bd1f, roughness: 0.62, metalness: 0.05, envMapIntensity: 0.5 }),
		lineWhite: std({ color: 0xe8edf0, roughness: 0.66, metalness: 0.04 }),
		ground: std({ map: tex.roughNoise, color: 0x3a4652, roughness: 0.96, metalness: 0.02 }),
		lane: std({ map: tex.lane, color: 0xffffff, roughness: 0.7, metalness: 0.04, envMapIntensity: 0.45 }),
		sky: new THREE.MeshBasicMaterial({ map: tex.sky, color: 0xffffff, toneMapped: true, fog: false }),
		rollerDoor: std({ map: tex.rollerDoor, color: 0xdfe6ec, roughness: 0.5, metalness: 0.45, envMapIntensity: 0.8 }),
		pipeRed: painted(0xc0392b, 0.35, 0.45),
		pipeSilver: painted(0xb6c2cd, 0.7, 0.35),

		// ===== 灯光 / 屏幕 =====
		lampBody: painted(0xcdd5dd, 0.6, 0.36),
		lampFace: std({ color: 0xffffff, emissive: 0xfff3d4, emissiveIntensity: 3.4, roughness: 0.4, metalness: 0.0 }),
		ledCyan: std({ color: 0x0a3b50, emissive: 0x33d5ff, emissiveIntensity: 2.6, roughness: 0.3 }),
		ledGreen: std({ color: 0x0b3a24, emissive: 0x3ce27a, emissiveIntensity: 2.6, roughness: 0.3 }),
		ledAmber: std({ color: 0x4a2f05, emissive: 0xffa41c, emissiveIntensity: 2.8, roughness: 0.3 }),
		ledRed: std({ color: 0x4a0d0d, emissive: 0xff3b30, emissiveIntensity: 2.2, roughness: 0.3 }),
		screen: std({ map: tex.monitor, emissive: 0x9fd8ff, emissiveMap: tex.monitor, emissiveIntensity: 0.9, roughness: 0.3, metalness: 0.1 }),
		beacon: std({ color: 0xff9b2a, emissive: 0xff8a1e, emissiveIntensity: 2.4, roughness: 0.35, transparent: true, opacity: 0.92 }),
	};

	return {
		...materials,
		/** 释放全部材质（贴图由 TwinTextures 统一释放） */
		dispose(): void {
			Object.values(materials).forEach((m) => m.dispose());
		},
	};
}

export type TwinMaterials = ReturnType<typeof createTwinMaterials>;

/** 共享单位几何体：所有方块/圆角块用 scale 摆放，1 份几何体撑起整个场景 */
export class TwinKit {
	readonly box = new THREE.BoxGeometry(1, 1, 1);
	readonly rounded = new RoundedBoxGeometry(1, 1, 1, 2, 0.06);
	readonly dummy = new THREE.Object3D();

	constructor(readonly mats: TwinMaterials) {}

	/** 普通方块 */
	boxMesh(
		parent: THREE.Object3D,
		mat: THREE.Material,
		size: [number, number, number],
		pos: [number, number, number],
		rot?: [number, number, number],
		opts?: { cast?: boolean; receive?: boolean }
	): THREE.Mesh {
		const mesh = new THREE.Mesh(this.box, mat);
		mesh.userData.sharedGeo = true;
		mesh.scale.set(size[0], size[1], size[2]);
		mesh.position.set(pos[0], pos[1], pos[2]);
		if (rot) mesh.rotation.set(rot[0], rot[1], rot[2]);
		mesh.castShadow = opts?.cast ?? true;
		mesh.receiveShadow = opts?.receive ?? true;
		parent.add(mesh);
		return mesh;
	}

	/** 圆角方块：边缘高光更接近真实倒角钣金 */
	roundMesh(
		parent: THREE.Object3D,
		mat: THREE.Material,
		size: [number, number, number],
		pos: [number, number, number],
		rot?: [number, number, number],
		opts?: { cast?: boolean; receive?: boolean }
	): THREE.Mesh {
		const mesh = new THREE.Mesh(this.rounded, mat);
		mesh.userData.sharedGeo = true;
		mesh.scale.set(size[0], size[1], size[2]);
		mesh.position.set(pos[0], pos[1], pos[2]);
		if (rot) mesh.rotation.set(rot[0], rot[1], rot[2]);
		mesh.castShadow = opts?.cast ?? true;
		mesh.receiveShadow = opts?.receive ?? true;
		parent.add(mesh);
		return mesh;
	}

	/** 圆柱（轴默认沿 Y） */
	cylMesh(
		parent: THREE.Object3D,
		mat: THREE.Material,
		radius: number,
		height: number,
		pos: [number, number, number],
		rot?: [number, number, number],
		segments = 16
	): THREE.Mesh {
		const geo = new THREE.CylinderGeometry(radius, radius, height, segments);
		const mesh = new THREE.Mesh(geo, mat);
		mesh.position.set(pos[0], pos[1], pos[2]);
		if (rot) mesh.rotation.set(rot[0], rot[1], rot[2]);
		mesh.castShadow = true;
		mesh.receiveShadow = true;
		parent.add(mesh);
		return mesh;
	}

	/** 写入实例矩阵（平移 + 缩放 + 可选欧拉角） */
	matrix(
		x: number,
		y: number,
		z: number,
		sx: number,
		sy: number,
		sz: number,
		rx = 0,
		ry = 0,
		rz = 0
	): THREE.Matrix4 {
		this.dummy.position.set(x, y, z);
		this.dummy.rotation.set(rx, ry, rz);
		this.dummy.scale.set(sx, sy, sz);
		this.dummy.updateMatrix();
		return this.dummy.matrix.clone();
	}

	dispose(): void {
		this.box.dispose();
		this.rounded.dispose();
	}
}

/** 给对象下所有网格打开投影/接收阴影 */
export function enableShadows(object: THREE.Object3D, cast = true, receive = true): void {
	object.traverse((node) => {
		const mesh = node as THREE.Mesh;
		if (!mesh.isMesh) return;
		if (mesh.userData.noShadow) return;
		mesh.castShadow = cast;
		mesh.receiveShadow = receive;
	});
}

/** 深拷贝释放：几何体总是释放；材质仅在 userData.owned 时释放（共享材质不能误杀） */
export function disposeObject(root: THREE.Object3D): void {
	root.traverse((node) => {
		const mesh = node as THREE.Mesh;
		const geo = (node as THREE.Mesh).geometry as THREE.BufferGeometry | undefined;
		if (geo && !mesh.userData?.sharedGeo && (mesh.isMesh || (node as THREE.Line).isLine || (node as THREE.Points).isPoints || (node as THREE.Sprite).isSprite)) {
			geo.dispose();
		}
		const mat = (mesh as THREE.Mesh).material as THREE.Material | THREE.Material[] | undefined;
		if (!mat) return;
		(Array.isArray(mat) ? mat : [mat]).forEach((m) => {
			if (m?.userData?.owned) m.dispose();
		});
	});
}
