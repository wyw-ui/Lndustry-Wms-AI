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

// ===== 程序化纹理：全部 CanvasTexture，零外部资源；按 sRGB 解释颜色，统一 RepeatWrapping =====
/** 固定种子随机，保证每次构建/截图纹理一致 */
function seededRandom(seed: number): () => number {
	let state = seed >>> 0;
	return () => {
		state = (state * 1664525 + 1013904223) >>> 0;
		return state / 4294967296;
	};
}

function makeCanvasTexture(width: number, height: number, draw: (ctx: CanvasRenderingContext2D) => void): THREE.CanvasTexture {
	const canvas = document.createElement('canvas');
	canvas.width = width;
	canvas.height = height;
	const ctx = canvas.getContext('2d');
	if (ctx) draw(ctx);
	const texture = new THREE.CanvasTexture(canvas);
	texture.colorSpace = THREE.SRGBColorSpace;
	texture.wrapS = THREE.RepeatWrapping;
	texture.wrapT = THREE.RepeatWrapping;
	texture.anisotropy = 4;
	return texture;
}

/** 镀锌板：冷灰底 + 细密锌花，给立柱金属反射加微观层次 */
export function createGalvanizedTexture(): THREE.CanvasTexture {
	return makeCanvasTexture(256, 256, (ctx) => {
		const rnd = seededRandom(1042);
		ctx.fillStyle = '#bac6d2';
		ctx.fillRect(0, 0, 256, 256);
		for (let i = 0; i < 5200; i++) {
			const v = Math.floor(165 + rnd() * 80);
			ctx.fillStyle = `rgba(${v},${v + 4},${v + 10},${0.05 + rnd() * 0.16})`;
			ctx.fillRect(rnd() * 256, rnd() * 256, 1 + rnd() * 2, 1 + rnd() * 2);
		}
		ctx.strokeStyle = 'rgba(90,110,132,0.14)';
		ctx.lineWidth = 1;
		for (let i = -256; i < 512; i += 26) {
			ctx.beginPath();
			ctx.moveTo(i, 0);
			ctx.lineTo(i + 256, 256);
			ctx.stroke();
		}
		// 立柱安装孔：货架立柱上的长条冲压孔，深色孔身 + 下沿高光模拟凹陷
		for (let y = 14; y < 256; y += 24) {
			ctx.fillStyle = 'rgba(22,32,44,0.58)';
			ctx.fillRect(121, y, 13, 7);
			ctx.fillStyle = 'rgba(255,255,255,0.2)';
			ctx.fillRect(121, y + 7, 13, 1);
		}
	});
}

/** 拉丝钢：水平细纹 + 高光带，横梁/导轨/货叉共用 */
export function createBrushedMetalTexture(): THREE.CanvasTexture {
	return makeCanvasTexture(256, 256, (ctx) => {
		const rnd = seededRandom(7319);
		ctx.fillStyle = '#cbd5df';
		ctx.fillRect(0, 0, 256, 256);
		for (let y = 0; y < 256; y++) {
			const v = Math.floor(185 + rnd() * 58);
			ctx.fillStyle = `rgba(${v},${v + 4},${v + 8},${0.05 + rnd() * 0.11})`;
			ctx.fillRect(0, y, 256, 1);
		}
		const glow = ctx.createLinearGradient(0, 0, 0, 256);
		glow.addColorStop(0, 'rgba(255,255,255,0.22)');
		glow.addColorStop(0.45, 'rgba(255,255,255,0)');
		glow.addColorStop(1, 'rgba(30,50,70,0.16)');
		ctx.fillStyle = glow;
		ctx.fillRect(0, 0, 256, 256);
	});
}

/**
 * 划痕法线贴图：先画高度图（细密拉丝 + 随机斜划痕），再用 Sobel 算子转成切线空间法线。
 * 法线贴图必须保持 NoColorSpace——不能走 makeCanvasTexture 的 sRGB 口径，否则凹凸方向会反。
 */
export function createScratchNormalTexture(): THREE.CanvasTexture {
	const size = 256;
	const hCanvas = document.createElement('canvas');
	hCanvas.width = hCanvas.height = size;
	const hctx = hCanvas.getContext('2d');
	if (!hctx) return new THREE.CanvasTexture(hCanvas);
	const rnd = seededRandom(3317);
	hctx.fillStyle = '#808080';
	hctx.fillRect(0, 0, size, size);
	for (let y = 0; y < size; y++) {
		const v = Math.round(128 + (rnd() - 0.5) * 26);
		hctx.fillStyle = `rgb(${v},${v},${v})`;
		hctx.fillRect(0, y, size, 1);
	}
	hctx.lineCap = 'round';
	for (let i = 0; i < 110; i++) {
		const x = rnd() * size;
		const y = rnd() * size;
		const len = 8 + rnd() * 46;
		hctx.strokeStyle = rnd() > 0.5 ? 'rgba(236,236,236,0.55)' : 'rgba(28,28,28,0.55)';
		hctx.lineWidth = 0.6 + rnd() * 1.1;
		hctx.beginPath();
		hctx.moveTo(x, y);
		hctx.lineTo(x + (rnd() > 0.5 ? len : -len), y + (rnd() - 0.5) * 5);
		hctx.stroke();
	}
	const src = hctx.getImageData(0, 0, size, size).data;
	const nCanvas = document.createElement('canvas');
	nCanvas.width = nCanvas.height = size;
	const nctx = nCanvas.getContext('2d');
	if (!nctx) return new THREE.CanvasTexture(nCanvas);
	const img = nctx.createImageData(size, size);
	const height = (x: number, y: number): number =>
		src[(((y + size) % size) * size + (x + size) % size) * 4] / 255;
	for (let y = 0; y < size; y++) {
		for (let x = 0; x < size; x++) {
			const nx = -(height(x + 1, y) - height(x - 1, y)) * 2.4;
			const ny = -(height(x, y + 1) - height(x, y - 1)) * 2.4;
			const len = Math.hypot(nx, ny, 1);
			const i = (y * size + x) * 4;
			img.data[i] = Math.round((nx / len * 0.5 + 0.5) * 255);
			img.data[i + 1] = Math.round((ny / len * 0.5 + 0.5) * 255);
			img.data[i + 2] = Math.round((1 / len * 0.5 + 0.5) * 255);
			img.data[i + 3] = 255;
		}
	}
	nctx.putImageData(img, 0, 0);
	const tex = new THREE.CanvasTexture(nCanvas);
	tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
	tex.anisotropy = 4;
	return tex;
}

/** 黄黑警示斜纹：45°条纹 + 擦痕脏污，用于贴地警示带与安全柱反光膜 */
export function createHazardStripeTexture(): THREE.CanvasTexture {
	return makeCanvasTexture(256, 256, (ctx) => {
		const rnd = seededRandom(6601);
		ctx.fillStyle = '#1b1b18';
		ctx.fillRect(0, 0, 256, 256);
		ctx.save();
		ctx.translate(128, 128);
		ctx.rotate(-Math.PI / 4);
		for (let i = -300; i < 512; i += 38) {
			ctx.fillStyle = '#e3b324';
			ctx.fillRect(i, -300, 19, 600);
		}
		ctx.restore();
		// 磨损：脏污 + 擦亮斑，避免刚喷漆的塑料感
		for (let i = 0; i < 1100; i++) {
			const a = 0.03 + rnd() * 0.2;
			ctx.fillStyle = rnd() > 0.5 ? `rgba(24,22,18,${a})` : `rgba(238,231,208,${a * 0.75})`;
			ctx.fillRect(rnd() * 256, rnd() * 256, 1 + rnd() * 5, 1 + rnd() * 2);
		}
	});
}

/**
 * 粗糙度噪点图：斑驳灰度，让黄色地台的反光"脏"起来。
 * roughnessMap 读的是灰度数据，必须 NoColorSpace，不能走 sRGB 口径。
 */
export function createRoughnessNoiseTexture(): THREE.CanvasTexture {
	const canvas = document.createElement('canvas');
	canvas.width = canvas.height = 256;
	const ctx = canvas.getContext('2d');
	if (!ctx) return new THREE.CanvasTexture(canvas);
	const rnd = seededRandom(4891);
	const img = ctx.createImageData(256, 256);
	for (let y = 0; y < 256; y++) {
		for (let x = 0; x < 256; x++) {
			// 低频斑块 + 高频颗粒
			const patch = Math.sin(x * 0.045) * Math.cos(y * 0.037) * 26;
			const grain = (rnd() - 0.5) * 44;
			const v = Math.max(40, Math.min(225, 138 + patch + grain));
			const i = (y * 256 + x) * 4;
			img.data[i] = img.data[i + 1] = img.data[i + 2] = v;
			img.data[i + 3] = 255;
		}
	}
	ctx.putImageData(img, 0, 0);
	const tex = new THREE.CanvasTexture(canvas);
	tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
	tex.anisotropy = 4;
	return tex;
}

/** 工业标识牌：底色 + 内嵌阴影 + 白色描边 + 文字投影，替代纯色文字块 */
export function createIndustrialSignTexture(text: string, bg: string, fg: string): THREE.CanvasTexture {
	return makeCanvasTexture(512, 160, (ctx) => {
		const rnd = seededRandom(1207);
		ctx.fillStyle = bg;
		ctx.fillRect(0, 0, 512, 160);
		// 内嵌面板：先画一层深色阴影再缩回底色，形成冲压面板的厚度感
		ctx.fillStyle = 'rgba(0,0,0,0.38)';
		ctx.fillRect(10, 10, 492, 140);
		ctx.fillStyle = bg;
		ctx.fillRect(14, 14, 484, 132);
		ctx.strokeStyle = fg;
		ctx.lineWidth = 5;
		ctx.strokeRect(23, 23, 466, 114);
		ctx.strokeStyle = 'rgba(255,255,255,0.35)';
		ctx.lineWidth = 1.5;
		ctx.strokeRect(31, 31, 450, 98);
		ctx.font = 'bold 70px "Microsoft YaHei", sans-serif';
		ctx.textAlign = 'center';
		ctx.textBaseline = 'middle';
		ctx.fillStyle = 'rgba(0,0,0,0.5)';
		ctx.fillText(text, 259, 85);
		ctx.fillStyle = fg;
		ctx.fillText(text, 256, 81);
		// 轻微户外磨损
		for (let i = 0; i < 260; i++) {
			ctx.fillStyle = `rgba(255,255,255,${rnd() * 0.08})`;
			ctx.fillRect(rnd() * 512, rnd() * 160, 1 + rnd() * 3, 1);
		}
	});
}

/** 木纹：托盘面板/支脚专用，柔和年轮线 + 节点 */
export function createWoodTexture(): THREE.CanvasTexture {
	return makeCanvasTexture(256, 256, (ctx) => {
		const rnd = seededRandom(2177);
		ctx.fillStyle = '#c69a63';
		ctx.fillRect(0, 0, 256, 256);
		for (let y = 0; y < 256; y += 2) {
			const wave = Math.sin(y * 0.06) * 7 + Math.sin(y * 0.017) * 12;
			const v = Math.floor(150 + rnd() * 45);
			ctx.strokeStyle = `rgba(${v - 40},${v - 62},${v - 84},${0.12 + rnd() * 0.16})`;
			ctx.lineWidth = 0.8 + rnd() * 1.2;
			ctx.beginPath();
			ctx.moveTo(0, y + wave * 0.3);
			ctx.bezierCurveTo(80, y + wave, 170, y - wave * 0.5, 256, y + wave * 0.2);
			ctx.stroke();
		}
		for (let i = 0; i < 4; i++) {
			const x = 30 + rnd() * 196;
			const y = 30 + rnd() * 196;
			ctx.strokeStyle = 'rgba(92,58,28,0.22)';
			ctx.lineWidth = 2;
			ctx.beginPath();
			ctx.ellipse(x, y, 9 + rnd() * 8, 4 + rnd() * 4, 0, 0, Math.PI * 2);
			ctx.stroke();
		}
		// 板条拼缝：托盘面板近看是几块木板拼起来，不是一整块同色板
		for (let y = 64; y < 256; y += 64) {
			ctx.fillStyle = 'rgba(70,42,18,0.40)';
			ctx.fillRect(0, y - 2, 256, 4);
			ctx.fillStyle = 'rgba(255,226,180,0.13)';
			ctx.fillRect(0, y + 2, 256, 2);
		}
	});
}

/** 瓦楞纸 + 标签面：货箱六面贴图，近看能读出「纸箱」而不是纯色块 */
export function createCorrugatedTexture(): THREE.CanvasTexture {
	return makeCanvasTexture(256, 256, (ctx) => {
		const rnd = seededRandom(951);
		ctx.fillStyle = '#d0b184';
		ctx.fillRect(0, 0, 256, 256);
		ctx.fillStyle = 'rgba(112,78,40,0.12)';
		for (let x = 0; x < 256; x += 8) ctx.fillRect(x, 0, 2, 256);
		for (let y = 0; y < 256; y += 3) {
			ctx.fillStyle = `rgba(255,245,220,${0.02 + rnd() * 0.05})`;
			ctx.fillRect(0, y, 256, 1);
		}
		// 封箱胶带：中缝一条半透明棕色胶带，纸箱从"彩色块"变成真实包装
		ctx.fillStyle = 'rgba(178,142,94,0.46)';
		ctx.fillRect(116, 0, 26, 138);
		ctx.fillStyle = 'rgba(255,240,205,0.18)';
		ctx.fillRect(118, 0, 3, 138);
		// 箱体棱边压痕：顶面与侧面的折线，近景更像折叠纸箱
		ctx.strokeStyle = 'rgba(96,66,34,0.28)';
		ctx.lineWidth = 2;
		ctx.beginPath();
		ctx.moveTo(0, 3);
		ctx.lineTo(256, 3);
		ctx.moveTo(3, 0);
		ctx.lineTo(3, 256);
		ctx.stroke();
		// 标签：浅底 + 深色表头 + 条码，尺寸控制在箱面中部偏下
		ctx.fillStyle = 'rgba(250,248,240,0.92)';
		ctx.fillRect(34, 138, 188, 92);
		ctx.strokeStyle = 'rgba(60,58,52,0.6)';
		ctx.lineWidth = 2;
		ctx.strokeRect(34, 138, 188, 92);
		ctx.fillStyle = '#2b4d74';
		ctx.fillRect(34, 138, 188, 20);
		ctx.fillStyle = '#ffffff';
		ctx.font = 'bold 13px Arial, sans-serif';
		ctx.fillText('WMS  LABEL', 44, 153);
		ctx.fillStyle = '#222a33';
		ctx.font = '10px Arial, sans-serif';
		ctx.fillText('LOT / SKU / QTY', 44, 174);
		for (let x = 44; x < 210; x += 5 + Math.floor(rnd() * 4)) {
			ctx.fillRect(x, 184, 1 + Math.floor(rnd() * 2), 34);
		}
	});
}

/** 环氧地坪：细噪点 + 分区接缝 + 柔和光带，铺地后不再有「网格纸」观感 */
export function createEpoxyTexture(): THREE.CanvasTexture {
	return makeCanvasTexture(512, 512, (ctx) => {
		const rnd = seededRandom(3391);
		ctx.fillStyle = '#18293b';
		ctx.fillRect(0, 0, 512, 512);
		for (let i = 0; i < 24000; i++) {
			const v = Math.floor(38 + rnd() * 60);
			ctx.fillStyle = `rgba(${v},${v + 10},${v + 20},${0.02 + rnd() * 0.05})`;
			ctx.fillRect(rnd() * 512, rnd() * 512, 1 + rnd() * 2, 1 + rnd() * 2);
		}
		// 地坪分区缝：淡色双线，避免规则黑网格
		ctx.strokeStyle = 'rgba(145,170,195,0.08)';
		ctx.lineWidth = 3;
		for (const p of [0, 256, 512]) {
			ctx.beginPath();
			ctx.moveTo(p, 0);
			ctx.lineTo(p, 512);
			ctx.moveTo(0, p);
			ctx.lineTo(512, p);
			ctx.stroke();
		}
		const glow = ctx.createLinearGradient(0, 0, 512, 512);
		glow.addColorStop(0, 'rgba(255,255,255,0.06)');
		glow.addColorStop(0.5, 'rgba(255,255,255,0)');
		glow.addColorStop(1, 'rgba(10,24,42,0.14)');
		ctx.fillStyle = glow;
		ctx.fillRect(0, 0, 512, 512);
	});
}

/** 厂房彩钢压型板：竖向肋条 + 铆钉 + 轻微污渍，替代空旷场景里的纯色背景墙 */
export function createWallPanelTexture(): THREE.CanvasTexture {
	return makeCanvasTexture(256, 256, (ctx) => {
		const rnd = seededRandom(6607);
		ctx.fillStyle = '#8d9aa8';
		ctx.fillRect(0, 0, 256, 256);
		for (let x = 0; x < 256; x += 32) {
			const shine = ctx.createLinearGradient(x, 0, x + 32, 0);
			shine.addColorStop(0, 'rgba(24,38,54,0.38)');
			shine.addColorStop(0.35, 'rgba(255,255,255,0.14)');
			shine.addColorStop(0.72, 'rgba(255,255,255,0.03)');
			shine.addColorStop(1, 'rgba(24,38,54,0.34)');
			ctx.fillStyle = shine;
			ctx.fillRect(x, 0, 32, 256);
			ctx.fillStyle = 'rgba(36,52,68,0.35)';
			ctx.fillRect(x, 0, 2, 256);
		}
		for (let i = 0; i < 1500; i++) {
			ctx.fillStyle = `rgba(48,62,78,${0.02 + rnd() * 0.07})`;
			ctx.fillRect(rnd() * 256, rnd() * 256, 1 + rnd() * 3, 1 + rnd() * 5);
		}
		ctx.fillStyle = 'rgba(30,45,60,0.45)';
		for (let y = 16; y < 256; y += 64) {
			for (let x = 8; x < 256; x += 32) ctx.fillRect(x, y, 3, 3);
		}
	});
}

/** 电动卷帘门：横向帘片 + 警示斜纹，给厂房端墙一个明确的物流出入口 */
export function createRollerDoorTexture(): THREE.CanvasTexture {
	return makeCanvasTexture(256, 256, (ctx) => {
		ctx.fillStyle = '#b9c3cb';
		ctx.fillRect(0, 0, 256, 256);
		for (let y = 0; y < 256; y += 14) {
			ctx.fillStyle = 'rgba(40,54,68,0.30)';
			ctx.fillRect(0, y, 256, 3);
			ctx.fillStyle = 'rgba(255,255,255,0.30)';
			ctx.fillRect(0, y + 4, 256, 2);
		}
		ctx.fillStyle = 'rgba(232,178,32,0.55)';
		for (let x = -256; x < 512; x += 30) {
			ctx.beginPath();
			ctx.moveTo(x, 0);
			ctx.lineTo(x + 9, 0);
			ctx.lineTo(x + 9 + 40, 40);
			ctx.lineTo(x + 40, 40);
			ctx.closePath();
			ctx.fill();
			ctx.beginPath();
			ctx.moveTo(x + 40, 216);
			ctx.lineTo(x + 49, 216);
			ctx.lineTo(x + 89, 256);
			ctx.lineTo(x + 80, 256);
			ctx.closePath();
			ctx.fill();
		}
	});
}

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

		// 贴图负责微观质感，instanceColor 继续负责容器/货箱配色，draw call 不变
		const wood = createWoodTexture();
		const bodyMat = new THREE.MeshStandardMaterial({
			map: createBrushedMetalTexture(),
			roughness: 0.62,
			metalness: 0.18,
			envMapIntensity: 0.9,
		});
		const feetMat = new THREE.MeshStandardMaterial({ map: wood, roughness: 0.88, metalness: 0.02 });
		const deckMat = new THREE.MeshStandardMaterial({ map: wood, roughness: 0.76, metalness: 0.03 });
		const cargoMat = new THREE.MeshStandardMaterial({
			map: createCorrugatedTexture(),
			roughness: 0.82,
			metalness: 0.04,
			envMapIntensity: 0.7,
		});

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
			// 托盘/货箱参与柔和阴影，实例网格仍是各 1 个 Draw Call
			mesh.castShadow = true;
			mesh.receiveShadow = true;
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
			const material = mesh.material as THREE.MeshStandardMaterial;
			material.map?.dispose();
			material.dispose();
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
		// 拾取面片只承担点选命中，不做「彩色玻璃盒」：真实立库看不到半透明货位，
		// 状态改由前沿 LED + 低亮边框表达，纸箱/托盘才能露出来。
		const mat = new THREE.MeshStandardMaterial({
			transparent: true,
			opacity: 0.02,
			depthWrite: false,
			roughness: 0.9,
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
		const normal = buildBoxEdges(cells.filter((c) => !c.hasTask), box, 0x3f6ea8, 0.18);
		const task = buildBoxEdges(cells.filter((c) => c.hasTask), box, 0xffc53d, 0.88);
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
