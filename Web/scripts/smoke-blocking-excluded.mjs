#!/usr/bin/env node
/**
 * 第 42 轮 P3-B：blocking_excluded「数据 → UI」渲染 smoke 测试。
 *
 * 覆盖范围：编译 index.vue 模板并对 mock /chat 响应执行 render，断言红色阻断块、
 * 波次号、原因、notice 与「按此原因重新提问」按钮确实渲染并可触发；
 * 同时静态校验 ai.ts 类型与 index.vue 读取链路。
 * 不覆盖：真实浏览器 E2E / 后端联调（现场验收 checklist 14.14 负责）。
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const Vue = require('vue');
const { parse, compileTemplate } = require('@vue/compiler-sfc');
const WEB_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const apiTs = fs.readFileSync(path.join(WEB_ROOT, 'src/api/wms/ai.ts'), 'utf8');
const vueSrc = fs.readFileSync(path.join(WEB_ROOT, 'src/views/wms/aiCopilot/index.vue'), 'utf8');

// 1) 静态断言：接口字段 → 消息对象 → 模板消费
assert.match(apiTs, /blocking_excluded\?:\s*AiBlockingExcluded\[\]/, 'ai.ts 缺少 blocking_excluded 类型');
assert.match(vueSrc, /data\?\.blocking_excluded/, 'index.vue 未读取 data.blocking_excluded');
assert.match(vueSrc, /aiMsg\.blockingExcluded\s*=/, 'index.vue 未把 blocking_excluded 写入消息对象');
assert.match(vueSrc, /m\.blockingExcluded/, '模板未消费 m.blockingExcluded');
assert.match(vueSrc, /function askAboutBlocking[\s\S]*?inputText\.value\s*=/,
  'askAboutBlocking 未把原因填入可编辑草稿');
assert.match(vueSrc, /function openCalibrationSop[\s\S]*?POST \/calibration/,
  'openCalibrationSop 未给出标定 SOP 引导');

// 2) Q-3：用 @vue/compiler-sfc 模板 AST 定位阻断块最小节点（fail-closed，绝不静默跳过）
const { descriptor, errors } = parse(vueSrc, { filename: 'index.vue' });
assert.equal(errors.length, 0, `SFC 解析错误: ${errors.map((e) => e.message).join('; ')}`);
assert.ok(descriptor.template && descriptor.template.ast, '模板 AST 不可用，无法进行阻断块渲染验证');
let targetNode = null;
function walkAst(node) {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { node.forEach(walkAst); return; }
  const source = String((node.loc && node.loc.source) || '');
  if (
    node.type === 1 &&
    source.includes('v-if="m.blockingExcluded') &&
    (!targetNode || source.length < targetNode.loc.source.length)
  ) {
    targetNode = node;
  }
  for (const key of ['children', 'content', 'branches']) {
    if (node[key]) walkAst(node[key]);
  }
}
walkAst(descriptor.template.ast);
assert.ok(targetNode, '模板 AST 中未找到 blockingExcluded 阻断块（提取失败即失败，禁止假绿）');
const fragment = String(targetNode.loc.source || '');
assert.ok(fragment.length > 100, `提取到的阻断块模板过短（len=${fragment.length}），疑似提取失败`);
assert.ok(fragment.includes('askAboutBlocking'), '阻断块模板缺少追问闭环回调');
const compiled = compileTemplate({
  source: `<div>${fragment}</div>`,
  filename: 'index.vue',
  id: 'smoke',
  compilerOptions: { expressionPlugins: ['typescript'] },
});
assert.equal(compiled.errors.length, 0, `模板编译错误: ${compiled.errors.join('; ')}`);

const renderBody = compiled.code
  .replace(/^import\s*\{([\s\S]*?)\}\s*from\s*["']vue["'];?/m,
    (_m, bindings) => `const {${bindings.replace(/(\w+)\s+as\s+(\w+)/g, '$1: $2')}} = Vue;`)
  .replace(/\bexport\s+function\s+render\b/, 'function render');
const render = new Function('Vue', `${renderBody}\nreturn render;`)(Vue);

const retryCalls = [];
const blocked = {
  waves: ['W-001', 'W-002'],
  reason: ['跨巷道数 4 超过上限 3', '未标定 asrs_3d 垂直代价'],
  notice: '不是 0 条建议，不可审批执行',
};
let sopCalls = 0;
const mockCtx = new Proxy({
  m: { pending: false, blockingExcluded: [blocked] },
  sending: false,
  askAboutBlocking: (b) => retryCalls.push(b),
  openCalibrationSop: () => { sopCalls += 1; },
}, {
  get(target, prop) {
    if (prop in target) return target[prop];
    if (prop === '$setup' || prop === '_' || typeof prop === 'symbol') return undefined;
    return () => {};
  },
});

const tree = render(mockCtx, []);
const texts = [];
const buttons = [];
function walk(node) {
  if (node == null) return;
  if (Array.isArray(node)) { node.forEach(walk); return; }
  if (typeof node === 'object') {
    if (typeof node.children === 'string') texts.push(node.children);
    else if (Array.isArray(node.children)) node.children.forEach(walk);
    if (node.props) {
      const cls = String(node.props.class || '');
      if (cls.includes('copilot__blocked-retry') && typeof node.props.onClick === 'function') {
        const label = Array.isArray(node.children)
          ? node.children.map((c) => (typeof c === 'string' ? c : '')).join('')
          : String(node.children || '');
        buttons.push({ label, onClick: node.props.onClick });
      }
      if (cls.includes('copilot__blocked')) texts.push(`__CLASS__:${cls}`);
    }
    if (Array.isArray(node.dynamicChildren)) node.dynamicChildren.forEach(walk);
  } else if (typeof node === 'string' || typeof node === 'number') {
    texts.push(String(node));
  }
}
walk(tree);
const joined = texts.join('\n');
assert.match(joined, /已阻断的波次（未进入建议中心，不可审批执行）/, '未渲染阻断块标题');
assert.match(joined, /波次 #W-001、#W-002 已阻断/, '未渲染波次号');
assert.match(joined, /原因：跨巷道数 4 超过上限 3/, '未渲染阻断原因');
assert.match(joined, /原因：未标定 asrs_3d 垂直代价/, '未渲染第二条阻断原因');
assert.match(joined, /不是 0 条建议，不可审批执行/, '未渲染「不是 0 条建议」提示');
assert.match(joined, /按此原因重新提问/, '未渲染追问闭环按钮');
assert.match(joined, /标定引导 SOP/, '未渲染标定引导 SOP 按钮');
assert.match(joined, /__CLASS__:copilot__blocked/, '未渲染红色阻断块容器');

const uniqueButtons = [...new Map(buttons.map((b) => [b.label.trim(), b])).values()];
assert.equal(uniqueButtons.length, 2, '阻断块应包含追问与标定 SOP 两个可点击按钮');
const retryBtn = uniqueButtons.find((b) => b.label.includes('按此原因重新提问'));
const sopBtn = uniqueButtons.find((b) => b.label.includes('标定引导 SOP'));
assert.ok(retryBtn && sopBtn, '按钮标签不匹配');
retryBtn.onClick();
assert.equal(retryCalls.length, 1, '点击追问按钮未触发 askAboutBlocking');
assert.deepEqual(retryCalls[0], blocked, '追问回调未收到对应阻断项');
sopBtn.onClick();
assert.equal(sopCalls, 1, '标定引导 SOP 按钮未触发回调');

console.log('SMOKE_BLOCKING_EXCLUDED=PASS (接口字段→消息对象→红色阻断块→追问与标定 SOP 闭环)');
