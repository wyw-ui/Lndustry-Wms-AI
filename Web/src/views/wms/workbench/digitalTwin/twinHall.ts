// 数字孪生工业厂房：浅色抛光地坪 + 彩钢墙面 + 钢柱/桁架/高窗/工矿灯 + 地面标线 + 装卸口 + 制度标牌。
// 只负责静态建筑与场景陈设，不触碰 WMS 业务数据。
import * as THREE from 'three';
import type { TwinKit, TwinMaterials } from './twinMaterials';
import type { TwinTextures } from './twinTextures';

export const HALL = { minX: -36, maxX: 38, minZ: -15, maxZ: 25, height: 14 } as const;

export interface HallResult {
	group: THREE.Group;
	/** 需要由场景持有的局部灯位（吊灯下方补光点） */
	lightSpots: Array<[number, number, number]>;
}

/** 生成 UV 按重复次数放大的平面几何（贴图自身 repeat 保持 1） */
function tiledPlane(w: number, h: number, u: number, v: number): THREE.PlaneGeometry {
	const geo = new THREE.PlaneGeometry(w, h);
	const uv = geo.attributes.uv as THREE.BufferAttribute;
	for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * u, uv.getY(i) * v);
	return geo;
}

function instanced(kit: TwinKit, mat: THREE.Material, matrices: THREE.Matrix4[], cast = false, receive = true): THREE.InstancedMesh {
	const mesh = new THREE.InstancedMesh(kit.box, mat, matrices.length);
	matrices.forEach((m, i) => mesh.setMatrixAt(i, m));
	mesh.instanceMatrix.needsUpdate = true;
	mesh.computeBoundingSphere();
	mesh.castShadow = cast;
	mesh.receiveShadow = receive;
	return mesh;
}

export function buildHall(mats: TwinMaterials, tex: TwinTextures, kit: TwinKit): HallResult {
	const { minX, maxX, minZ, maxZ, height: H } = HALL;
	const W = maxX - minX;
	const D = maxZ - minZ;
	const cx = (minX + maxX) / 2;
	const cz = (minZ + maxZ) / 2;
	const group = new THREE.Group();
	group.name = 'hall';

	// ===== 场区外地面（俯视时厂房不悬空） =====
	const apron = new THREE.Mesh(tiledPlane(280, 280, 280 / 24, 280 / 24), mats.ground);
	apron.rotation.x = -Math.PI / 2;
	apron.position.set(cx, -0.03, cz);
	apron.receiveShadow = true;
	apron.userData.noShadow = true;
	group.add(apron);

	// ===== 地坪 =====
	const floor = new THREE.Mesh(tiledPlane(W, D, W / 24, D / 24), mats.floor);
	floor.rotation.x = -Math.PI / 2;
	floor.position.set(cx, 0, cz);
	floor.receiveShadow = true;
	group.add(floor);

	// ===== 四面粉刷彩钢墙（朝内） =====
	const wallMat = mats.wall;
	const addWall = (w: number, pos: [number, number, number], rotY: number) => {
		const wall = new THREE.Mesh(tiledPlane(w, H, w / 7, H / 7), wallMat);
		wall.position.set(pos[0], pos[1], pos[2]);
		wall.rotation.y = rotY;
		wall.receiveShadow = true;
		group.add(wall);
	};
	addWall(W, [cx, H / 2, minZ], 0);
	addWall(W, [cx, H / 2, maxZ], Math.PI);
	addWall(D, [minX, H / 2, cz], Math.PI / 2);
	addWall(D, [maxX, H / 2, cz], -Math.PI / 2);
	// 墙脚踢脚（混凝土勒脚）
	kit.boxMesh(group, mats.concrete, [W, 0.9, 0.14], [cx, 0.45, minZ + 0.07], undefined, { cast: false });
	kit.boxMesh(group, mats.concrete, [W, 0.9, 0.14], [cx, 0.45, maxZ - 0.07], undefined, { cast: false });
	kit.boxMesh(group, mats.concrete, [0.14, 0.9, D], [minX + 0.07, 0.45, cz], undefined, { cast: false });
	kit.boxMesh(group, mats.concrete, [0.14, 0.9, D], [maxX - 0.07, 0.45, cz], undefined, { cast: false });

	// ===== 钢柱（带柱脚与警示带） =====
	const colXs = [-34, -26, -18, -10, -2, 6, 14, 22, 30, 37];
	const colZsLong = [minZ + 0.55, maxZ - 0.55];
	const colZsShort = [-6, 2, 10, 18];
	const hazardM: THREE.Matrix4[] = [];
	for (const x of colXs) {
		for (const z of colZsLong) {
			kit.boxMesh(group, mats.columnSteel, [0.56, H, 0.46], [x, H / 2, z]);
			kit.boxMesh(group, mats.darkSteel, [1.0, 0.14, 0.86], [x, 0.07, z]);
			hazardM.push(kit.matrix(x, 0.85, z, 0.6, 1.3, 0.5));
		}
	}
	const colZsEast = [-6, 2, 13.0, 22.0]; // 东墙柱避开卷帘门（z 6.55..12.45 / 13.55..19.45）
	for (const z of colZsShort) {
		const x = minX + 0.55;
		kit.boxMesh(group, mats.columnSteel, [0.46, H, 0.56], [x, H / 2, z]);
		kit.boxMesh(group, mats.darkSteel, [0.86, 0.14, 1.0], [x, 0.07, z]);
		hazardM.push(kit.matrix(x, 0.85, z, 0.5, 1.3, 0.6));
	}
	for (const z of colZsEast) {
		const x = maxX - 0.55;
		kit.boxMesh(group, mats.columnSteel, [0.46, H, 0.56], [x, H / 2, z]);
		kit.boxMesh(group, mats.darkSteel, [0.86, 0.14, 1.0], [x, 0.07, z]);
		hazardM.push(kit.matrix(x, 0.85, z, 0.5, 1.3, 0.6));
	}
	group.add(instanced(kit, mats.hazard, hazardM, false, true));

	// 墙面横向檩条（girt），让大墙不再是一张空白纸
	kit.boxMesh(group, mats.trussSteel, [W - 1, 0.22, 0.16], [cx, 5.6, minZ + 0.12], undefined, { cast: false });
	kit.boxMesh(group, mats.trussSteel, [W - 1, 0.22, 0.16], [cx, 10.4, minZ + 0.12], undefined, { cast: false });
	kit.boxMesh(group, mats.trussSteel, [0.16, 0.22, D - 1], [minX + 0.12, 5.6, cz], undefined, { cast: false });
	kit.boxMesh(group, mats.trussSteel, [0.16, 0.22, D - 1], [minX + 0.12, 10.4, cz], undefined, { cast: false });
	// 东墙檩条避开卷帘门头（z 6.55..12.45 / 13.55..19.45），与南北西三墙对齐改为两段式
	kit.boxMesh(group, mats.trussSteel, [0.16, 0.22, 21], [maxX - 0.12, 5.6, -4], undefined, { cast: false });
	kit.boxMesh(group, mats.trussSteel, [0.16, 0.22, 1], [maxX - 0.12, 5.6, 13], undefined, { cast: false });
	kit.boxMesh(group, mats.trussSteel, [0.16, 0.22, 5], [maxX - 0.12, 5.6, 22], undefined, { cast: false });
	kit.boxMesh(group, mats.trussSteel, [0.16, 0.22, D - 1], [maxX - 0.12, 11.9, cz], undefined, { cast: false });

	// ===== 高窗采光带：发光天光 + 窗框 + 竖梃 =====
	const frameM: THREE.Matrix4[] = [];
	const addWindowBand = (
		alongX: boolean,
		fixed: number,
		bays: Array<[number, number]>,
		y0: number,
		y1: number,
		facing: 1 | -1
	) => {
		const h = y1 - y0;
		const yc = (y0 + y1) / 2;
		for (const [a, b] of bays) {
			const len = b - a;
			const mid = (a + b) / 2;
			const pane = new THREE.Mesh(new THREE.PlaneGeometry(len, h), mats.sky);
			pane.userData.noShadow = true;
			pane.castShadow = false;
			pane.receiveShadow = false;
			if (alongX) {
				pane.position.set(mid, yc, fixed);
				pane.rotation.y = facing > 0 ? 0 : Math.PI;
			} else {
				pane.position.set(fixed, yc, mid);
				pane.rotation.y = facing > 0 ? Math.PI / 2 : -Math.PI / 2;
			}
			group.add(pane);
			// 外框 + 竖梃（实例化，全部投进同一批框料）
			const off = facing * 0.05;
			const box = (u: number, y: number, lu: number, ly: number) => {
				if (alongX) frameM.push(kit.matrix(u, y, fixed + off, lu, ly, 0.12));
				else frameM.push(kit.matrix(fixed + off, y, u, 0.12, ly, lu));
			};
			box(mid, y0, len + 0.18, 0.16);
			box(mid, y1, len + 0.18, 0.16);
			box(a, yc, 0.16, h + 0.16);
			box(b, yc, 0.16, h + 0.16);
			const mullions = Math.max(2, Math.round(len / 1.55));
			for (let i = 1; i < mullions; i++) box(a + (len * i) / mullions, yc, 0.09, h);
			box(mid, yc + h * 0.12, len, 0.08);
		}
	};
	const spanCols = (cols: number[], gap: number, _z = 0): Array<[number, number]> => {
		const bays: Array<[number, number]> = [];
		for (let i = 0; i < cols.length - 1; i++) bays.push([cols[i] + gap, cols[i + 1] - gap]);
		return bays;
	};
	// 北墙（远墙）：高窗带 6.5 → 9.9m
	addWindowBand(true, minZ + 0.06, spanCols(colXs, 1.15), 6.5, 9.9, 1);
	// 西墙：沿 Z 的窗带
	const sideCols = [minZ + 1, ...colZsShort, maxZ - 1];
	addWindowBand(false, minX + 0.06, spanCols(sideCols, 1.1), 6.5, 9.9, 1);
	// 南墙（相机身后）与东墙：同样开窗，保证环视时不穿帮
	addWindowBand(true, maxZ - 0.06, spanCols(colXs, 1.15), 6.5, 9.9, -1);
	addWindowBand(false, maxX - 0.06, spanCols([minZ + 1, ...colZsEast, maxZ - 1], 1.1), 8.6, 11.2, -1);
	group.add(instanced(kit, mats.darkSteel, frameM, false, false));

	// ===== 屋面压型钢板 + 采光带 =====
	const roof = new THREE.Mesh(tiledPlane(W, D, W / 8, D / 8), mats.roof);
	roof.rotation.x = Math.PI / 2;
	roof.position.set(cx, H, cz);
	group.add(roof);
	for (const z of [-6, 10]) {
		const skylight = new THREE.Mesh(new THREE.PlaneGeometry(24, 2.2), mats.sky);
		skylight.rotation.x = Math.PI / 2;
		skylight.position.set(2, H - 0.06, z);
		skylight.userData.noShadow = true;
		group.add(skylight);
	}

	// ===== 钢结构屋架（沿 Z 跨越） + 纵向系杆，全部实例化 =====
	const trussM: THREE.Matrix4[] = [];
	const trussXs: number[] = [];
	for (let x = minX + 2; x <= maxX - 2; x += 8) trussXs.push(x);
	for (const x of trussXs) {
		trussM.push(kit.matrix(x, 13.45, cz, 0.24, 0.3, D - 0.6));
		trussM.push(kit.matrix(x, 12.25, cz, 0.2, 0.26, D - 0.6));
		const segs = Math.round((D - 2) / 2.4);
		const run = (D - 2) / segs;
		const webLen = Math.hypot(run, 1.2);
		const ang = Math.atan2(run, 1.2);
		for (let i = 0; i <= segs; i++) {
			const z = minZ + 1 + run * i;
			trussM.push(kit.matrix(x, 12.85, z, 0.14, 1.2, 0.14));
			if (i < segs) {
				const z2 = minZ + 1 + run * (i + 0.5);
				trussM.push(kit.matrix(x, 12.85, z2, 0.12, webLen, 0.12, (i % 2 === 0 ? 1 : -1) * ang));
			}
		}
	}
	for (const z of [minZ + 4, ...colZsShort.flatMap((v) => [v]), maxZ - 4]) {
		trussM.push(kit.matrix(cx, 13.72, z, W - 1, 0.16, 0.16));
	}
	group.add(instanced(kit, mats.trussSteel, trussM, false, false));

	// ===== 工矿灯阵列（吊杆 + 灯体 + 发光面），发光面交给 Bloom 产生光晕 =====
	const lampBodyM: THREE.Matrix4[] = [];
	const lampFaceM: THREE.Matrix4[] = [];
	const rodM: THREE.Matrix4[] = [];
	const lampXs = [-28, -19.5, -11, -2.5, 6, 14.5, 23, 31.5];
	const lampZs = [-6, 2, 10, 18]; // 与屋架纵向系杆/檩条对齐，吊杆顶端落在系杆底面
	const lightSpots: Array<[number, number, number]> = [];
	for (const x of lampXs) {
		for (const z of lampZs) {
			lampBodyM.push(kit.matrix(x, 10.92, z, 2.3, 0.14, 0.72));
			lampFaceM.push(kit.matrix(x, 10.84, z, 2.05, 0.04, 0.5));
			rodM.push(kit.matrix(x - 0.8, 12.32, z, 0.035, 2.64, 0.035));
			rodM.push(kit.matrix(x + 0.8, 12.32, z, 0.035, 2.64, 0.035));
		}
	}
	group.add(instanced(kit, mats.lampBody, lampBodyM, false, false));
	group.add(instanced(kit, mats.lampFace, lampFaceM, false, false));
	group.add(instanced(kit, mats.machineDark, rodM, false, false));
	// 重点工位补光：码垛单元 / 检验台 / 立库 / 出库暂存与 AGV 接驳 / 出库站台
	lightSpots.push([-25.5, 9.6, 9.5], [-15.5, 9.6, 5.2], [3, 9.6, 0], [21, 9.6, 13], [-30.5, 9.6, -4]);

	// ===== 墙面管线：消防红管 + 银灰穿线管 + 吊卡 =====
	const pipeLen = W - 3;
	const firePipe = kit.cylMesh(group, mats.pipeRed, 0.11, pipeLen, [cx, 11.9, minZ + 0.42], [0, 0, Math.PI / 2], 12);
	firePipe.castShadow = false;
	const airPipe = kit.cylMesh(group, mats.pipeSilver, 0.16, pipeLen, [cx, 12.45, minZ + 0.5], [0, 0, Math.PI / 2], 12);
	airPipe.castShadow = false;
	const hangerM: THREE.Matrix4[] = [];
	for (const x of colXs) hangerM.push(kit.matrix(x, 12.15, minZ + 0.46, 0.07, 0.5, 0.07));
	group.add(instanced(kit, mats.darkSteel, hangerM, false, false));

	// ===== 地面标线（薄片，浮在地坪上方 1.6cm，避免与地坪 Z-Fight） =====
	const lineY = 0.016;
	const laneLine = (x1: number, z1: number, x2: number, z2: number, width: number, mat: THREE.Material, y = lineY) => {
		const len = Math.hypot(x2 - x1, z2 - z1);
		if (len < 0.01) return;
		const mesh = kit.boxMesh(
			group,
			mat,
			[len, 0.012, width],
			[(x1 + x2) / 2, y, (z1 + z2) / 2],
			[0, -Math.atan2(z2 - z1, x2 - x1), 0],
			{ cast: false, receive: true }
		);
		mesh.userData.noShadow = true;
	};
	const rectLines = (x0: number, z0: number, x1: number, z1: number, w: number, mat: THREE.Material) => {
		laneLine(x0, z0, x1, z0, w, mat);
		laneLine(x0, z1, x1, z1, w, mat);
		laneLine(x0, z0, x0, z1, w, mat);
		laneLine(x1, z0, x1, z1, w, mat);
	};

	// 立库区黄线围框（含堆垛机地轨与库端站台）
	rectLines(-9.0, -6.6, 16.4, 6.6, 0.16, mats.lineYellow);
	// 机器人码垛单元外围作业区（西 / 南 / 东 三边，北侧临入库线不封口）
	laneLine(-29.95, 6.25, -29.95, 13.95, 0.14, mats.lineYellow);
	laneLine(-29.95, 13.95, -21.65, 13.95, 0.14, mats.lineYellow);
	laneLine(-21.65, 6.25, -21.65, 13.95, 0.14, mats.lineYellow);
	// 入库输送线两侧安全线（南侧贯通至线头，北侧避开机器人单元）
	laneLine(-30.9, 3.95, -5.35, 3.95, 0.1, mats.lineYellow);
	laneLine(-21.5, 6.45, -5.35, 6.45, 0.1, mats.lineYellow);
	// 出库输送线两侧安全线（贯通至西端 AGV 装卸位）
	laneLine(-33.0, -3.9, -5.35, -3.9, 0.1, mats.lineYellow);
	laneLine(-33.0, -6.5, -5.35, -6.5, 0.1, mats.lineYellow);
	// 出库暂存区 6 个库位框
	const stagingXs = [17.6, 22.0, 26.4];
	const stagingZs = [10.9, 15.1];
	for (const sx of stagingXs) {
		for (const sz of stagingZs) rectLines(sx - 1.75, sz - 1.55, sx + 1.75, sz + 1.55, 0.09, mats.lineYellow);
	}
	// 装卸口前作业区（警示斜纹边框）
	for (const z of [9.5, 16.5]) {
		const stripMat = mats.hazard;
		const hat = kit.boxMesh(group, stripMat, [0.3, 0.012, 6.4], [33.8, 0.02, z], undefined, { cast: false });
		hat.userData.noShadow = true;
	}

	// ===== 东墙装卸货月台（卷帘门 + 门框 + 防撞柱 + 登车桥） =====
	for (const [z, no] of [
		[9.5, '01'],
		[16.5, '02'],
	] as Array<[number, string]>) {
		const door = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 5.0), mats.rollerDoor);
		door.position.set(maxX - 0.08, 2.5, z);
		door.rotation.y = -Math.PI / 2;
		door.receiveShadow = true;
		group.add(door);
		kit.boxMesh(group, mats.hazard, [0.3, 0.5, 5.9], [maxX - 0.28, 5.25, z]);
		kit.boxMesh(group, mats.hazard, [0.3, 5.2, 0.36], [maxX - 0.28, 2.6, z - 2.85]);
		kit.boxMesh(group, mats.hazard, [0.3, 5.2, 0.36], [maxX - 0.28, 2.6, z + 2.85]);
		// 防撞柱
		for (const dz of [-3.2, 3.2]) {
			kit.cylMesh(group, mats.machineYellow, 0.14, 1.15, [maxX - 1.0, 0.575, z + dz], undefined, 14);
			kit.cylMesh(group, mats.darkSteel, 0.16, 0.12, [maxX - 1.0, 1.16, z + dz], undefined, 14);
		}
		// 登车桥平台
		kit.boxMesh(group, mats.darkSteel, [3.4, 0.1, 4.6], [maxX - 2.1, 0.05, z]);
		kit.boxMesh(group, mats.steelBright, [3.0, 0.04, 4.2], [maxX - 2.1, 0.11, z], undefined, { cast: false });
		// 门头标牌
		const signBoard = new THREE.Mesh(
			new THREE.PlaneGeometry(4.6, 1.15),
			new THREE.MeshStandardMaterial({ map: tex.sign(`装车口 ${no}`, `LOADING DOCK ${no}`, 'amber'), roughness: 0.5, metalness: 0.1 })
		);
		(signBoard.material as THREE.Material).userData.owned = true;
		signBoard.position.set(maxX - 0.3, 6.5, z);
		signBoard.rotation.y = -Math.PI / 2;
		group.add(signBoard);
	}

	// ===== 墙面大牌 =====
	const wallSign = (title: string, sub: string, w: number, h: number, pos: [number, number, number], rotY: number, theme: 'blue' | 'green' | 'amber' | 'dark' = 'blue') => {
		const mat = new THREE.MeshStandardMaterial({ map: tex.sign(title, sub, theme), roughness: 0.45, metalness: 0.15, envMapIntensity: 0.5 });
		mat.userData.owned = true;
		const board = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
		board.position.set(pos[0], pos[1], pos[2]);
		board.rotation.y = rotY;
		group.add(board);
	};
	wallSign('智能立体库', 'AS/RS-01  ·  WMS DIGITAL TWIN', 12, 1.25, [4.2, 11.34, minZ + 0.38], 0, 'blue');
	wallSign('出库暂存区', 'OUTBOUND STAGING', 8, 1.25, [24, 11.34, minZ + 0.38], 0, 'green');
	wallSign('入库输送线', 'INBOUND CONVEYOR', 7.2, 1.25, [-17, 11.34, maxZ - 0.38], Math.PI, 'dark');

	// ===== 调度控制室（玻璃观察亭） =====
	const cabin = new THREE.Group();
	cabin.position.set(-30.4, 0, -10.6);
	const cw = 7.2;
	const cd = 4.4;
	kit.boxMesh(cabin, mats.concrete, [cw + 0.5, 0.16, cd + 0.5], [0, 0.08, 0]);
	kit.boxMesh(cabin, mats.machineWhite, [cw, 3.25, cd], [0, 1.78, 0]);
	// 正面与侧面的玻璃观察窗
	const glassFront = new THREE.Mesh(new THREE.PlaneGeometry(cw - 0.9, 1.45), mats.glass);
	glassFront.position.set(0, 2.35, cd / 2 + 0.02);
	cabin.add(glassFront);
	const glassSide = new THREE.Mesh(new THREE.PlaneGeometry(cd - 0.9, 1.45), mats.glass);
	glassSide.position.set(cw / 2 + 0.02, 2.35, 0);
	glassSide.rotation.y = Math.PI / 2;
	cabin.add(glassSide);
	// 窗框
	kit.boxMesh(cabin, mats.darkSteel, [cw - 0.8, 0.1, 0.12], [0, 1.6, cd / 2 + 0.05]);
	kit.boxMesh(cabin, mats.darkSteel, [cw - 0.8, 0.1, 0.12], [0, 3.1, cd / 2 + 0.05]);
	for (const x of [-(cw - 0.9) / 2, -(cw - 0.9) / 6, (cw - 0.9) / 6, (cw - 0.9) / 2]) {
		kit.boxMesh(cabin, mats.darkSteel, [0.1, 1.55, 0.12], [x, 2.35, cd / 2 + 0.05]);
	}
	// 室内灯带（透过玻璃可见）
	kit.boxMesh(cabin, mats.lampFace, [cw - 1.4, 0.06, 0.3], [0, 3.1, cd / 2 - 0.5], undefined, { cast: false });
	// 门
	kit.boxMesh(cabin, mats.conveyorBlue, [1.1, 2.15, 0.08], [cw / 2 - 1.3, 1.18, cd / 2 + 0.05]);
	// 屋顶 + 顶牌
	kit.boxMesh(cabin, mats.conveyorBlue, [cw + 0.5, 0.24, cd + 0.5], [0, 3.55, 0]);
	kit.boxMesh(cabin, mats.darkSteel, [0.1, 1.2, 0.1], [-2.4, 4.2, cd / 2 - 0.2]);
	kit.boxMesh(cabin, mats.darkSteel, [0.1, 1.2, 0.1], [2.4, 4.2, cd / 2 - 0.2]);
	const cabinSignMat = new THREE.MeshStandardMaterial({ map: tex.sign('数字孪生调度中心', 'DIGITAL TWIN CONTROL ROOM', 'blue'), roughness: 0.45, metalness: 0.15 });
	cabinSignMat.userData.owned = true;
	const cabinSign = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 1.4), cabinSignMat);
	cabinSign.position.set(0, 4.35, cd / 2 - 0.1);
	cabin.add(cabinSign);
	group.add(cabin);

	return { group, lightSpots };
}
