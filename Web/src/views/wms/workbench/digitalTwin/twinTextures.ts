// 数字孪生 PBR 程序化贴图库：全部 CanvasTexture，零运行时依赖。
// 通用金属/木纹/纸箱复用 rack3d 的同源实现，这里补充浅色地坪、黄色箭头皮带、围栏网、采光带等大场景贴图。
import * as THREE from 'three';
import {
	createBrushedMetalTexture,
	createCorrugatedTexture,
	createGalvanizedTexture,
	createHazardStripeTexture,
	createRoughnessNoiseTexture,
	createScratchNormalTexture,
	createWallPanelTexture,
	createWoodTexture,
	createRollerDoorTexture,
} from '../rack3d/instanceLayers';

function seeded(seed: number): () => number {
	let state = seed >>> 0;
	return () => {
		state = (state * 1664525 + 1013904223) >>> 0;
		return state / 4294967296;
	};
}

function canvas(width: number, height: number, draw: (ctx: CanvasRenderingContext2D) => void): HTMLCanvasElement {
	const c = document.createElement('canvas');
	c.width = width;
	c.height = height;
	const ctx = c.getContext('2d');
	if (ctx) draw(ctx);
	return c;
}

function tex(c: HTMLCanvasElement, srgb: boolean, aniso: number): THREE.CanvasTexture {
	const t = new THREE.CanvasTexture(c);
	if (srgb) t.colorSpace = THREE.SRGBColorSpace;
	t.wrapS = t.wrapT = THREE.RepeatWrapping;
	t.anisotropy = aniso;
	return t;
}

/** 浅色抛光混凝土地坪：底色 + 云状斑驳 + 6m 伸缩缝 + 轮胎印，覆盖 24m × 24m */
function createFloorAlbedo(aniso: number): THREE.CanvasTexture {
	return tex(
		canvas(1024, 1024, (ctx) => {
			const rnd = seeded(8801);
			ctx.fillStyle = '#b7c0c8';
			ctx.fillRect(0, 0, 1024, 1024);
			// 大尺度明暗斑驳：模拟地坪使用后的反光不均
			for (let i = 0; i < 90; i++) {
				const x = rnd() * 1024;
				const y = rnd() * 1024;
				const r = 60 + rnd() * 220;
				const g = ctx.createRadialGradient(x, y, 0, x, y, r);
				const light = rnd() > 0.45;
				g.addColorStop(0, light ? `rgba(226,234,240,${0.05 + rnd() * 0.06})` : `rgba(128,140,152,${0.04 + rnd() * 0.06})`);
				g.addColorStop(1, 'rgba(0,0,0,0)');
				ctx.fillStyle = g;
				ctx.fillRect(x - r, y - r, r * 2, r * 2);
			}
			// 细骨料噪点
			for (let i = 0; i < 26000; i++) {
				const v = Math.floor(140 + rnd() * 90);
				ctx.fillStyle = `rgba(${v},${v + 6},${v + 12},${0.03 + rnd() * 0.07})`;
				ctx.fillRect(rnd() * 1024, rnd() * 1024, 1 + rnd() * 2, 1 + rnd() * 2);
			}
			// 轮胎/托盘拖拽擦痕
			ctx.lineCap = 'round';
			for (let i = 0; i < 26; i++) {
				ctx.strokeStyle = `rgba(86,96,106,${0.035 + rnd() * 0.05})`;
				ctx.lineWidth = 4 + rnd() * 14;
				const x = rnd() * 1024;
				const y = rnd() * 1024;
				ctx.beginPath();
				ctx.moveTo(x, y);
				ctx.bezierCurveTo(x + 80 + rnd() * 160, y + (rnd() - 0.5) * 90, x + 200, y + (rnd() - 0.5) * 160, x + 320 + rnd() * 180, y + (rnd() - 0.5) * 120);
				ctx.stroke();
			}
			// 伸缩缝：每 256px 一条（= 6m），深缝 + 受光边
			for (let p = 0; p <= 1024; p += 256) {
				ctx.fillStyle = 'rgba(78,90,102,0.55)';
				ctx.fillRect(p - 2, 0, 4, 1024);
				ctx.fillRect(0, p - 2, 1024, 4);
				ctx.fillStyle = 'rgba(240,246,250,0.30)';
				ctx.fillRect(p + 2, 0, 2, 1024);
				ctx.fillRect(0, p + 2, 1024, 2);
			}
		}),
		true,
		aniso
	);
}

/** 地坪粗糙度：亮斑=更光滑（数值小），整体平均约 0.5 */
function createFloorRoughness(aniso: number): THREE.CanvasTexture {
	return tex(
		canvas(512, 512, (ctx) => {
			const rnd = seeded(4907);
			ctx.fillStyle = '#8c8c8c';
			ctx.fillRect(0, 0, 512, 512);
			for (let i = 0; i < 70; i++) {
				const x = rnd() * 512;
				const y = rnd() * 512;
				const r = 40 + rnd() * 150;
				const g = ctx.createRadialGradient(x, y, 0, x, y, r);
				const glossy = rnd() > 0.5;
				g.addColorStop(0, glossy ? `rgba(70,70,70,${0.25 + rnd() * 0.3})` : `rgba(176,176,176,${0.2 + rnd() * 0.3})`);
				g.addColorStop(1, 'rgba(140,140,140,0)');
				ctx.fillStyle = g;
				ctx.fillRect(x - r, y - r, r * 2, r * 2);
			}
			for (let i = 0; i < 9000; i++) {
				const v = Math.floor(110 + rnd() * 80);
				ctx.fillStyle = `rgba(${v},${v},${v},0.16)`;
				ctx.fillRect(rnd() * 512, rnd() * 512, 1 + rnd() * 2, 1 + rnd() * 2);
			}
		}),
		false,
		aniso
	);
}

/** 牛皮纸箱：瓦楞纹 + 封箱胶带 + 面单条码 + 向上箭头，512 全幅对应每个面 */
function createCardboard(aniso: number): THREE.CanvasTexture {
	return tex(
		canvas(512, 512, (ctx) => {
			const rnd = seeded(9511);
			ctx.fillStyle = '#c79f6d';
			ctx.fillRect(0, 0, 512, 512);
			// 瓦楞暗纹（竖向细条）
			for (let x = 0; x < 512; x += 8) {
				ctx.fillStyle = 'rgba(104,72,38,0.10)';
				ctx.fillRect(x, 0, 2, 512);
			}
			// 纸面纤维明暗
			for (let i = 0; i < 5200; i++) {
				const v = 150 + Math.floor(rnd() * 70);
				ctx.fillStyle = `rgba(${v},${v - 26},${v - 62},${0.05 + rnd() * 0.08})`;
				ctx.fillRect(rnd() * 512, rnd() * 512, 1 + rnd() * 3, 1 + rnd() * 2);
			}
			// 边框磨损压痕
			ctx.strokeStyle = 'rgba(92,62,30,0.30)';
			ctx.lineWidth = 5;
			ctx.strokeRect(2, 2, 508, 508);
			ctx.strokeStyle = 'rgba(255,236,204,0.20)';
			ctx.lineWidth = 2;
			ctx.strokeRect(7, 7, 498, 498);
			// 摇盖接缝 + 封箱胶带（横向跨过箱面）
			ctx.fillStyle = 'rgba(84,56,26,0.34)';
			ctx.fillRect(0, 148, 512, 4);
			ctx.fillStyle = 'rgba(182,146,98,0.62)';
			ctx.fillRect(0, 118, 512, 58);
			ctx.fillStyle = 'rgba(255,244,214,0.26)';
			ctx.fillRect(0, 122, 512, 5);
			ctx.fillStyle = 'rgba(70,44,18,0.22)';
			ctx.fillRect(0, 172, 512, 4);
			// 面单：白底 + 深蓝表头 + 条码
			ctx.fillStyle = 'rgba(250,249,244,0.96)';
			ctx.fillRect(262, 214, 200, 150);
			ctx.strokeStyle = 'rgba(60,58,52,0.65)';
			ctx.lineWidth = 3;
			ctx.strokeRect(262, 214, 200, 150);
			ctx.fillStyle = '#20466e';
			ctx.fillRect(262, 214, 200, 32);
			ctx.fillStyle = '#ffffff';
			ctx.font = 'bold 20px Arial, sans-serif';
			ctx.fillText('WMS  STORAGE', 274, 237);
			ctx.fillStyle = '#232c36';
			ctx.font = 'bold 17px Arial, sans-serif';
			ctx.fillText('SKU  A-2207', 276, 274);
			ctx.font = '14px Arial, sans-serif';
			ctx.fillText('LOT 2026-12   QTY 24', 276, 296);
			for (let x = 276; x < 450; x += 4 + Math.floor(rnd() * 5)) {
				ctx.fillStyle = '#1b242e';
				ctx.fillRect(x, 312, 1 + Math.floor(rnd() * 2), 42);
			}
			// 向上箭头 + 易碎标识
			ctx.strokeStyle = 'rgba(48,40,32,0.78)';
			ctx.lineWidth = 7;
			ctx.lineCap = 'round';
			ctx.lineJoin = 'round';
			for (const ox of [52, 104]) {
				ctx.beginPath();
				ctx.moveTo(ox, 300);
				ctx.lineTo(ox, 250);
				ctx.moveTo(ox - 16, 268);
				ctx.lineTo(ox, 248);
				ctx.lineTo(ox + 16, 268);
				ctx.stroke();
				ctx.fillStyle = 'rgba(48,40,32,0.78)';
				ctx.fillRect(ox - 22, 306, 44, 6);
			}
			ctx.fillStyle = 'rgba(190,52,44,0.85)';
			ctx.font = 'bold 24px Arial, sans-serif';
			ctx.fillText('FRAGILE', 52, 386);
			ctx.font = 'bold 17px Arial, sans-serif';
			ctx.fillText('小心轻放', 62, 412);
		}),
		true,
		aniso
	);
}

/** 绿色皮带 + 黄色导向箭头（沿 U 方向）；repeat.x 控制每段长度 */
function createChevronBelt(aniso: number, bg: string, bgDark: string, arrow: string): THREE.CanvasTexture {
	return tex(
		canvas(512, 256, (ctx) => {
			const rnd = seeded(3121);
			const g = ctx.createLinearGradient(0, 0, 0, 256);
			g.addColorStop(0, bgDark);
			g.addColorStop(0.08, bg);
			g.addColorStop(0.5, bg);
			g.addColorStop(0.92, bg);
			g.addColorStop(1, bgDark);
			ctx.fillStyle = g;
			ctx.fillRect(0, 0, 512, 256);
			// 橡胶颗粒与纵向磨痕
			for (let i = 0; i < 6000; i++) {
				const v = rnd() > 0.5 ? 255 : 0;
				ctx.fillStyle = `rgba(${v},${v},${v},${0.015 + rnd() * 0.035})`;
				ctx.fillRect(rnd() * 512, rnd() * 256, 1 + rnd() * 3, 1 + rnd() * 2);
			}
			for (let i = 0; i < 22; i++) {
				ctx.fillStyle = `rgba(0,0,0,${0.03 + rnd() * 0.05})`;
				ctx.fillRect(0, rnd() * 256, 512, 1 + rnd() * 3);
			}
			// 黄色 V 形箭头（指向 +U）
			ctx.strokeStyle = arrow;
			ctx.lineWidth = 30;
			ctx.lineJoin = 'miter';
			ctx.lineCap = 'butt';
			for (const x of [128, 384]) {
				ctx.beginPath();
				ctx.moveTo(x - 46, 44);
				ctx.lineTo(x + 30, 128);
				ctx.lineTo(x - 46, 212);
				ctx.stroke();
			}
			// 箭头磨损
			for (let i = 0; i < 900; i++) {
				ctx.fillStyle = `rgba(20,40,30,${0.04 + rnd() * 0.08})`;
				ctx.fillRect(rnd() * 512, rnd() * 256, 1 + rnd() * 4, 1 + rnd() * 2);
			}
		}),
		true,
		aniso
	);
}

/** 围栏焊接网片：透明底 + 银灰钢丝网格；repeat 到每块网板 */
function createFenceMesh(aniso: number): THREE.CanvasTexture {
	return tex(
		canvas(128, 128, (ctx) => {
			ctx.clearRect(0, 0, 128, 128);
			const draw = (off: number, color: string, width: number) => {
				ctx.strokeStyle = color;
				ctx.lineWidth = width;
				for (let p = off; p <= 128; p += 32) {
					ctx.beginPath();
					ctx.moveTo(p, 0);
					ctx.lineTo(p, 128);
					ctx.stroke();
					ctx.beginPath();
					ctx.moveTo(0, p);
					ctx.lineTo(128, p);
					ctx.stroke();
				}
			};
			draw(3, 'rgba(70,82,94,0.9)', 3.2);
			draw(0, 'rgba(206,216,226,1)', 3.2);
		}),
		true,
		aniso
	);
}

/** 厂房屋面压型钢板：浅灰梯形肋条，覆盖 8m × 8m */
function createRoofDeck(aniso: number): THREE.CanvasTexture {
	return tex(
		canvas(256, 256, (ctx) => {
			ctx.fillStyle = '#cfd6dc';
			ctx.fillRect(0, 0, 256, 256);
			for (let x = 0; x < 256; x += 32) {
				const g = ctx.createLinearGradient(x, 0, x + 32, 0);
				g.addColorStop(0, 'rgba(70,84,98,0.35)');
				g.addColorStop(0.18, 'rgba(255,255,255,0.30)');
				g.addColorStop(0.55, 'rgba(220,230,238,0.1)');
				g.addColorStop(0.86, 'rgba(84,98,112,0.16)');
				g.addColorStop(1, 'rgba(52,64,78,0.40)');
				ctx.fillStyle = g;
				ctx.fillRect(x, 0, 32, 256);
			}
			// 横向檩条阴影
			for (let y = 0; y < 256; y += 128) {
				ctx.fillStyle = 'rgba(58,72,86,0.28)';
				ctx.fillRect(0, y, 256, 6);
				ctx.fillStyle = 'rgba(255,255,255,0.18)';
				ctx.fillRect(0, y + 6, 256, 2);
			}
		}),
		true,
		aniso
	);
}

/** 高窗采光：亮白到天蓝的渐变 + 淡云，贴在自发光窗面上 */
function createSkyGlow(aniso: number): THREE.CanvasTexture {
	return tex(
		canvas(256, 256, (ctx) => {
			const rnd = seeded(7734);
			const g = ctx.createLinearGradient(0, 0, 0, 256);
			g.addColorStop(0, '#ffffff');
			g.addColorStop(0.55, '#e4f2ff');
			g.addColorStop(1, '#b9d8f2');
			ctx.fillStyle = g;
			ctx.fillRect(0, 0, 256, 256);
			for (let i = 0; i < 16; i++) {
				const x = rnd() * 256;
				const y = rnd() * 190;
				const r = 24 + rnd() * 50;
				const cg = ctx.createRadialGradient(x, y, 0, x, y, r);
				cg.addColorStop(0, 'rgba(255,255,255,0.55)');
				cg.addColorStop(1, 'rgba(255,255,255,0)');
				ctx.fillStyle = cg;
				ctx.fillRect(x - r, y - r, r * 2, r * 2);
			}
		}),
		true,
		aniso
	);
}

/** 工业标识牌：深蓝渐变底 + 左侧色条 + 主标题/英文副标题，1024×256 */
function createSignboard(title: string, subtitle: string, accent: string, dark: boolean, aniso: number): THREE.CanvasTexture {
	return tex(
		canvas(1024, 256, (ctx) => {
			const rnd = seeded(6602 + title.length * 17);
			const g = ctx.createLinearGradient(0, 0, 0, 256);
			if (dark) {
				g.addColorStop(0, '#16283c');
				g.addColorStop(1, '#0b1624');
			} else {
				g.addColorStop(0, '#13508f');
				g.addColorStop(1, '#0a315e');
			}
			ctx.fillStyle = g;
			ctx.fillRect(0, 0, 1024, 256);
			ctx.strokeStyle = 'rgba(255,255,255,0.28)';
			ctx.lineWidth = 4;
			ctx.strokeRect(10, 10, 1004, 236);
			ctx.fillStyle = accent;
			ctx.fillRect(36, 48, 14, 160);
			ctx.fillStyle = '#ffffff';
			ctx.font = 'bold 92px "Microsoft YaHei", "PingFang SC", sans-serif';
			ctx.textBaseline = 'middle';
			ctx.fillText(title, 78, 108);
			ctx.fillStyle = 'rgba(190,222,250,0.86)';
			ctx.font = 'bold 34px Arial, sans-serif';
			ctx.fillText(subtitle, 82, 192);
			// 右侧装饰刻度
			ctx.fillStyle = accent;
			for (let i = 0; i < 5; i++) ctx.fillRect(872 + i * 24, 48, 10, 34 + i * 26);
			// 轻微灰尘
			for (let i = 0; i < 240; i++) {
				ctx.fillStyle = `rgba(255,255,255,${rnd() * 0.05})`;
				ctx.fillRect(rnd() * 1024, rnd() * 256, 1 + rnd() * 3, 1);
			}
		}),
		true,
		aniso
	);
}

/** 控制柜屏幕：青蓝色运行看板 */
function createMonitorScreen(aniso: number): THREE.CanvasTexture {
	return tex(
		canvas(256, 192, (ctx) => {
			ctx.fillStyle = '#061a2b';
			ctx.fillRect(0, 0, 256, 192);
			ctx.fillStyle = '#0ea5e9';
			ctx.fillRect(0, 0, 256, 26);
			ctx.fillStyle = '#e0f2fe';
			ctx.font = 'bold 17px "Microsoft YaHei", sans-serif';
			ctx.fillText('WMS 调度终端', 12, 19);
			const colors = ['#38bdf8', '#4ade80', '#facc15', '#fb923c', '#a78bfa'];
			for (let i = 0; i < 5; i++) {
				ctx.fillStyle = 'rgba(56,189,248,0.14)';
				ctx.fillRect(14, 42 + i * 27, 228, 20);
				ctx.fillStyle = colors[i];
				ctx.fillRect(20, 47 + i * 27, 70 + ((i * 43) % 120), 10);
			}
		}),
		true,
		aniso
	);
}

export interface TwinTextures {
	floor: THREE.CanvasTexture;
	floorRough: THREE.CanvasTexture;
	cardboard: THREE.CanvasTexture;
	belt: THREE.CanvasTexture;
	lane: THREE.CanvasTexture;
	fence: THREE.CanvasTexture;
	roof: THREE.CanvasTexture;
	wall: THREE.CanvasTexture;
	sky: THREE.CanvasTexture;
	wood: THREE.CanvasTexture;
	corrugated: THREE.CanvasTexture;
	hazard: THREE.CanvasTexture;
	galvanized: THREE.CanvasTexture;
	brushed: THREE.CanvasTexture;
	scratch: THREE.CanvasTexture;
	roughNoise: THREE.CanvasTexture;
	rollerDoor: THREE.CanvasTexture;
	monitor: THREE.CanvasTexture;
	sign(title: string, subtitle: string, theme?: 'blue' | 'green' | 'amber' | 'dark'): THREE.CanvasTexture;
	dispose(): void;
}

export function createTwinTextures(maxAniso: number): TwinTextures {
	const aniso = Math.min(8, Math.max(1, maxAniso));
	const owned: THREE.Texture[] = [];
	const own = <T extends THREE.Texture>(t: T): T => {
		t.anisotropy = aniso;
		owned.push(t);
		return t;
	};

	const floor = own(createFloorAlbedo(aniso));
	const floorRough = own(createFloorRoughness(aniso));
	const cardboard = own(createCardboard(aniso));
	const belt = own(createChevronBelt(aniso, '#17945a', '#0b5f38', '#f5c62c'));
	const lane = own(createChevronBelt(aniso, '#1c8a56', '#116040', 'rgba(245,198,44,0.92)'));
	const fence = own(createFenceMesh(aniso));
	const roof = own(createRoofDeck(aniso));
	const wall = own(createWallPanelTexture());
	const sky = own(createSkyGlow(aniso));
	const wood = own(createWoodTexture());
	const corrugated = own(createCorrugatedTexture());
	const hazard = own(createHazardStripeTexture());
	const galvanized = own(createGalvanizedTexture());
	const brushed = own(createBrushedMetalTexture());
	const scratch = own(createScratchNormalTexture());
	const roughNoise = own(createRoughnessNoiseTexture());
	const rollerDoor = own(createRollerDoorTexture());
	const monitor = own(createMonitorScreen(aniso));

	const signCache = new Map<string, THREE.CanvasTexture>();
	const signThemes: Record<string, [string, boolean]> = {
		blue: ['#5fd0ff', false],
		green: ['#5ff09e', false],
		amber: ['#ffc53d', false],
		dark: ['#7dd3fc', true],
	};

	return {
		floor,
		floorRough,
		cardboard,
		belt,
		lane,
		fence,
		roof,
		wall,
		sky,
		wood,
		corrugated,
		hazard,
		galvanized,
		brushed,
		scratch,
		roughNoise,
		rollerDoor,
		monitor,
		sign(title, subtitle, theme = 'blue') {
			const key = `${title}|${subtitle}|${theme}`;
			const cached = signCache.get(key);
			if (cached) return cached;
			const [accent, dark] = signThemes[theme] ?? signThemes.blue;
			const t = own(createSignboard(title, subtitle, accent, dark, aniso));
			signCache.set(key, t);
			return t;
		},
		dispose() {
			owned.forEach((t) => t.dispose());
			owned.length = 0;
			signCache.clear();
		},
	};
}
