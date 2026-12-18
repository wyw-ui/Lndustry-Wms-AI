// 独立数字孪生场景：只负责建模/渲染/按分钟回放调度，不调业务接口。
// 真实布局来自 wmsBoard3D 快照（仓库/巷道/库位），调度来自仿真 /simulation/run 的 schedule。
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { CELL_W, CELL_H, DEPTH_GAP, AISLE_HALF, BASE_Y } from '../rack3d/dimensions';
import type { Board3DState, Board3DCell } from '../rack3d/types';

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

/** 把 MAPF 平面网格坐标映射到场景世界坐标（与库位 X/Z 布局同尺度） */
export function mapfGridToWorld(grid: [number, number], gridSize: [number, number]): [number, number] {
	const [row, col] = grid;
	const x = -26 + col * CELL_W;
	const z = -((row - (gridSize[0] - 1) / 2) * (AISLE_HALF * 2 + 3));
	return [x, z];
}

const COLOR = {
	idle: 0x2f6f8f,
	queued: 0xf2b21c,
	stacker: 0x38bdf8,
	agv: 0x4ade80,
	done: 0x1f7a4d,
	cell: 0x1d4e6b,
	cargo: 0xe0a458,
	frame: 0x2b6f8f,
	building: 0x1e4d6b,
};

export class TwinScene {
	private readonly scene = new THREE.Scene();
	private readonly camera = new THREE.PerspectiveCamera(48, 1, 0.1, 600);
	private readonly renderer: THREE.WebGLRenderer;
	private readonly controls: OrbitControls;
	private readonly root = new THREE.Group();
	private readonly cellMeshes = new Map<number, THREE.Mesh>();
	private readonly cellPositions = new Map<string, THREE.Vector3>();
	private readonly stackerMeshes = new Map<string, THREE.Group>();
	private readonly agvMeshes = new Map<string, THREE.Mesh>();
	private readonly taskLines: Array<{ line: THREE.Line; item: TwinScheduleItem }> = [];
	private schedule: TwinScheduleItem[] = [];
	private mapf: TwinMapfResult | null = null;
	private readonly mapfGroup = new THREE.Group();
	private readonly resizeObserver: ResizeObserver;

	constructor(private readonly container: HTMLElement) {
		this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
		this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
		this.renderer.setSize(container.clientWidth || 800, container.clientHeight || 500);
		container.appendChild(this.renderer.domElement);
		this.scene.background = new THREE.Color(0x061521);
		this.scene.fog = new THREE.Fog(0x061521, 80, 220);
		this.scene.add(this.root);
		this.camera.position.set(34, 30, 46);
		this.controls = new OrbitControls(this.camera, this.renderer.domElement);
		this.controls.target.set(0, 4, 0);
		this.controls.enableDamping = true;
		this.controls.update();
		this.scene.add(new THREE.HemisphereLight(0x9fd8ff, 0x0a1b2a, 1.2));
		const key = new THREE.DirectionalLight(0xffffff, 1.4);
		key.position.set(30, 50, 20);
		this.scene.add(key);
		this.resizeObserver = new ResizeObserver(() => this.resize());
		this.resizeObserver.observe(container);
		this.buildBuilding();
		this.animate();
	}

	private buildBuilding(): void {
		const floor = new THREE.Mesh(
			new THREE.PlaneGeometry(130, 90),
			new THREE.MeshStandardMaterial({ color: 0x0a2031, roughness: 0.9 })
		);
		floor.rotation.x = -Math.PI / 2;
		floor.position.y = -0.05;
		this.root.add(floor);
		const grid = new THREE.GridHelper(130, 52, 0x1d5f80, 0x12334a);
		grid.position.y = 0.02;
		this.root.add(grid);
		// 建筑级框架：立柱 + 顶梁，表达厂房边界而不是只画货架
		const frameMat = new THREE.MeshStandardMaterial({ color: COLOR.building, metalness: 0.5, roughness: 0.5 });
		for (const x of [-58, 58]) {
			for (const z of [-40, 40]) {
				const column = new THREE.Mesh(new THREE.BoxGeometry(0.8, 26, 0.8), frameMat);
				column.position.set(x, 13, z);
				this.root.add(column);
			}
		}
		for (const z of [-40, 40]) {
			const beam = new THREE.Mesh(new THREE.BoxGeometry(116, 0.8, 0.8), frameMat);
			beam.position.set(0, 26, z);
			this.root.add(beam);
		}
	}

	private clearGroup(group: THREE.Object3D): void {
		while (group.children.length) {
			const child = group.children.pop() as THREE.Object3D;
			child.traverse((node) => {
				const mesh = node as THREE.Mesh;
				if (mesh.geometry) mesh.geometry.dispose();
				if (mesh.material) {
					const material = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
					material.forEach((item) => item.dispose());
				}
			});
		}
	}

	setState(state: Board3DState, schedule: TwinScheduleItem[]): void {
		this.clearGroup(this.root);
		// clearGroup 会移除并释放 mapfGroup 子对象；这里重建一个干净图层并重绘已保存的 MAPF 结果
		this.mapfGroup.clear();
		this.root.add(this.mapfGroup);
		this.buildBuilding();
		this.cellMeshes.clear();
		this.cellPositions.clear();
		this.stackerMeshes.clear();
		this.agvMeshes.clear();
		this.taskLines.length = 0;
		this.schedule = schedule;

		const aisleOrder = state.aisles.map((aisle) => aisle.id);
		const aisleIndex = new Map(aisleOrder.map((id, index) => [id, index]));
		const cellByCode = new Map<string, Board3DCell>();
		const cellMaterial = new THREE.MeshStandardMaterial({ color: COLOR.cell, metalness: 0.35, roughness: 0.6 });
		const cargoMaterial = new THREE.MeshStandardMaterial({ color: COLOR.cargo, metalness: 0.1, roughness: 0.8 });

		for (const cell of state.cells) {
			cellByCode.set(cell.code, cell);
			const index = aisleIndex.get(cell.aisleId) ?? 0;
			const zCenter = (index - (aisleOrder.length - 1) / 2) * (AISLE_HALF * 2 + 3);
			const z = zCenter + (cell.depthNo === 2 ? DEPTH_GAP / 2 : -DEPTH_GAP / 2);
			const x = -26 + cell.colNo * CELL_W;
			const y = BASE_Y + (cell.layerNo - 1) * CELL_H;
			const position = new THREE.Vector3(x, y, z);
			this.cellPositions.set(cell.code, position);
			const mesh = new THREE.Mesh(new THREE.BoxGeometry(CELL_W * 0.82, CELL_H * 0.68, DEPTH_GAP * 0.8), cellMaterial.clone());
			mesh.position.copy(position);
			mesh.userData.cell = cell;
			this.root.add(mesh);
			this.cellMeshes.set(cell.id, mesh);
			if (cell.hasPallet) {
				const cargo = new THREE.Mesh(new THREE.BoxGeometry(CELL_W * 0.6, CELL_H * 0.3, DEPTH_GAP * 0.6), cargoMaterial);
				cargo.position.set(x, y - CELL_H * 0.28, z);
				this.root.add(cargo);
			}
		}

		// 堆垛机：按巷道里绑定的设备编码去重，一台设备一个可动画对象
		const stackerCodes = new Set<string>();
		for (const aisle of state.aisles) {
			const code = aisle.stackerCode || (aisle.stackerDeviceId ? `设备${aisle.stackerDeviceId}` : '');
			if (!code || stackerCodes.has(code)) continue;
			stackerCodes.add(code);
			const index = aisleIndex.get(aisle.id) ?? 0;
			const z = (index - (aisleOrder.length - 1) / 2) * (AISLE_HALF * 2 + 3);
			const group = new THREE.Group();
			const body = new THREE.Mesh(
				new THREE.BoxGeometry(2.2, 11, 1.7),
				new THREE.MeshStandardMaterial({ color: COLOR.stacker, metalness: 0.6, roughness: 0.35 })
			);
			body.position.y = 5.5;
			group.add(body);
			const fork = new THREE.Mesh(
				new THREE.BoxGeometry(3.2, 0.35, 1.1),
				new THREE.MeshStandardMaterial({ color: 0xf2b21c, metalness: 0.5 })
			);
			fork.position.set(0, 2.4, 0);
			group.add(fork);
			group.position.set(-26, 0, z);
			this.root.add(group);
			this.stackerMeshes.set(code, group);
		}

		// 虚拟 AGV：按仿真 schedule 里出现的编号建对象
		const agvIds = new Set(schedule.map((item) => item.agv_id).filter(Boolean));
		for (const id of agvIds) {
			const mesh = new THREE.Mesh(
				new THREE.BoxGeometry(3.4, 1.1, 2.2),
				new THREE.MeshStandardMaterial({ color: COLOR.agv, metalness: 0.4, roughness: 0.5 })
			);
			mesh.position.set(-30, 0.6, 0);
			mesh.visible = false;
			this.root.add(mesh);
			this.agvMeshes.set(id, mesh);
		}

		// 任务路径：按 pick_codes 的真实库位坐标连线，拥堵等待越长颜色越红
		for (const item of schedule) {
			const points = item.pick_codes
				.map((code) => this.cellPositions.get(code))
				.filter((value): value is THREE.Vector3 => Boolean(value));
			if (points.length < 2) continue;
			const geometry = new THREE.BufferGeometry().setFromPoints(points);
			const line = new THREE.Line(
				geometry,
				new THREE.LineBasicMaterial({ color: COLOR.idle, transparent: true, opacity: 0.85 })
			);
			this.root.add(line);
			this.taskLines.push({ line, item });
		}
		this.renderMapf();
	}

	/** 设置 MAPF 仿真结果并重绘拥堵热区（软件仿真图层） */
	setMapf(mapf: TwinMapfResult | null): void {
		this.mapf = mapf;
		this.renderMapf();
	}

	/** 用 MAPF 平面路径与拥堵热区在场景里叠加一层可视化 */
	private renderMapf(): void {
		this.mapfGroup.clear();
		const mapf = this.mapf;
		if (!mapf || !mapf.ok || !mapf.grid_size) return;
		const gridSize: [number, number] = [mapf.grid_size[0], mapf.grid_size[1]];

		// 每台 AGV 的避碰路径：细线，颜色随编号变化
		const palette = [0x61d7ff, 0x4ade80, 0xf2b21c, 0xe879f9, 0xfb7185, 0x38bdf8];
		Object.entries(mapf.paths || {}).forEach(([name, path], index) => {
			if (!path || path.length < 2) return;
			const points = path
				.map((cell) => {
					const [x, z] = mapfGridToWorld([cell[0], cell[1]], gridSize);
					return new THREE.Vector3(x, 0.35 + index * 0.03, z);
				});
			const line = new THREE.Line(
				new THREE.BufferGeometry().setFromPoints(points),
				new THREE.LineBasicMaterial({ color: palette[index % palette.length], transparent: true, opacity: 0.9 })
			);
			line.name = `mapf-path-${name}`;
			this.mapfGroup.add(line);
		});

		// 拥堵热区：被多 AGV 经过的平面格，按 pass_count 加高亮柱
		for (const spot of mapf.congestion_hotspots || []) {
			const [x, z] = mapfGridToWorld(spot.grid, gridSize);
			const intensity = Math.min(1, spot.pass_count / Math.max(2, mapf.agent_count));
			const height = 0.4 + intensity * 2.2;
			const pillar = new THREE.Mesh(
				new THREE.BoxGeometry(CELL_W * 0.7, height, DEPTH_GAP * 0.7),
				new THREE.MeshStandardMaterial({
					color: 0xff4d4d,
					emissive: 0xff2222,
					emissiveIntensity: intensity,
					transparent: true,
					opacity: 0.35 + intensity * 0.4,
				})
			);
			pillar.position.set(x, height / 2, z);
			pillar.name = `mapf-hotspot-${spot.grid.join('-')}`;
			this.mapfGroup.add(pillar);
		}
	}

	/** 按仿真分钟回放：排队/堆垛机作业/AGV 搬运/完成四段状态 */
	setTime(minute: number): void {
		for (const { line, item } of this.taskLines) {
			const material = line.material as THREE.LineBasicMaterial;
			if (minute < item.arrive_minute) material.color.setHex(COLOR.idle);
			else if (minute < item.start_minute) material.color.setHex(COLOR.queued);
			else if (minute < item.stacker_finish_minute) material.color.setHex(COLOR.stacker);
			else if (minute < item.finish_minute) material.color.setHex(COLOR.agv);
			else material.color.setHex(COLOR.done);
		}

		for (const mesh of this.stackerMeshes.values()) mesh.position.x = -26;
		for (const mesh of this.agvMeshes.values()) mesh.visible = false;

		for (const item of this.schedule) {
			const stacker = this.stackerMeshes.get(item.device_code);
			const targets = item.pick_codes
				.map((code) => this.cellPositions.get(code))
				.filter((value): value is THREE.Vector3 => Boolean(value));
			const target = targets[0];
			if (stacker && target && minute >= item.start_minute && minute < item.stacker_finish_minute) {
				stacker.position.x = target.x;
			}
			const agv = this.agvMeshes.get(item.agv_id);
			if (agv && target && minute >= item.stacker_finish_minute && minute < item.finish_minute) {
				const span = Math.max(0.01, item.finish_minute - item.stacker_finish_minute);
				const ratio = Math.min(1, Math.max(0, (minute - item.stacker_finish_minute) / span));
				agv.visible = true;
				agv.position.set(-30 + (target.x + 30) * ratio, 0.6, target.z);
			}
		}
	}

	resize(): void {
		const width = this.container.clientWidth;
		const height = this.container.clientHeight;
		if (!width || !height) return;
		this.camera.aspect = width / height;
		this.camera.updateProjectionMatrix();
		this.renderer.setSize(width, height);
	}

	private animate = (): void => {
		requestAnimationFrame(this.animate);
		this.controls.update();
		this.renderer.render(this.scene, this.camera);
	};

	dispose(): void {
		this.resizeObserver.disconnect();
		this.clearGroup(this.root);
		this.renderer.dispose();
		this.renderer.domElement.remove();
	}
}
