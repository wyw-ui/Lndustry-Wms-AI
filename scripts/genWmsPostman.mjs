// 生成 WMS 业务接口 Postman 集合
// 扫描 Web/src/views/wms 下所有页面，解析其调用的「业务接口」与对应按钮，
// 输出与前端目录结构一一对应的 Postman 集合（.json）。
import fs from 'fs';
import path from 'path';

const ROOT = 'c:/Users/lenovo/Documents/Default Project/Admin.NET';
const API_FILE = path.join(ROOT, 'Web/src/api/wms/index.ts');
const VIEWS = path.join(ROOT, 'Web/src/views/wms');
const OUT_DIR = path.join(ROOT, 'postman');
const OUT_FILE = path.join(OUT_DIR, 'WMS业务接口.postman_collection.json');

// 业务 API 白名单（业务单据/操作链路，不含基础资料 CRUD）
const BUSINESS_APIS = new Set([
  'wmsInboundReserveApi', 'wmsInboundOrderApi', 'wmsQcOrderApi', 'wmsPutawayTaskApi',
  'wmsOutboundReserveApi', 'wmsOutboundOrderApi', 'wmsWaveApi', 'wmsPickTaskApi',
  'wmsRecheckOrderApi', 'wmsInventoryApi', 'wmsInventoryHistoryApi', 'wmsMovementApi',
  'wmsCheckOrderApi', 'wmsWorkbenchApi', 'wmsTaskApi'
]);
// wmsLocationApi 同时含基础 CRUD 与库位看板业务方法，这里只保留业务方法
const LOCATION_BUSINESS_METHODS = new Set([
  'getBoard', 'startInOut', 'getMoveTargets', 'getMoveSources',
  'getMoveTargetsByWarehouse', 'move', 'check', 'deviceInOut'
]);

function isBusiness(api, method) {
  if (BUSINESS_APIS.has(api)) return true;
  if (api === 'wmsLocationApi' && LOCATION_BUSINESS_METHODS.has(method)) return true;
  return false;
}

// ---------- 1. 解析 api 定义 ----------
const apiText = fs.readFileSync(API_FILE, 'utf8');
const apis = {}; // apiName -> { method -> {url, http, comment} }

// 切块：export const xxxApi = { ... \n};
const blockRe = /export const (\w+Api)\s*=\s\{/g;
let m;
const blocks = [];
while ((m = blockRe.exec(apiText))) {
  const start = m.index;
  const end = apiText.indexOf('\n};', start);
  if (end < 0) continue;
  blocks.push({ name: m[1], body: apiText.slice(start, end + 3) });
}
const CRUDFROM = ['getPage', 'getDetail', 'getList', 'add', 'update', 'remove'];

for (const blk of blocks) {
  const apiName = blk.name;
  const body = blk.body;
  const methods = {};
  // createCrudApi('/api/xxx') 展开
  const crudBase = /createCrudApi\(\s*['"]([^'"]+)['"]\s*\)/.exec(body);
  if (crudBase) {
    const base = crudBase[1];
    for (const cm of CRUDFROM) {
      const path = cm === 'getDetail' ? '/detail' : cm === 'getList' ? '/list'
        : cm === 'remove' ? '/delete' : '/' + cm;
      methods[cm] = {
        url: base + path,
        http: cm.startsWith('get') ? 'GET' : 'POST',
        comment: cm === 'getPage' ? '分页查询' : cm === 'getDetail' ? '详情' :
          cm === 'getList' ? '全部列表' : cm === 'add' ? '新增' :
          cm === 'update' ? '编辑' : '删除'
      };
    }
  }
  // 手写方法：name: (...) => request.METHOD('url', ...)
  const methodRe = /(\w+)\s*:\s*\([^)]*\)\s*=>\s*request\.(get|post|put|delete|patch)\(\s*['"`]([^'"`]+)['"`]/g;
  let mm;
  while ((mm = methodRe.exec(body))) {
    methods[mm[1]] = { url: mm[3], http: mm[2].toUpperCase(), comment: '' };
  }
  // 方法前的 JSDoc 注释
  const docRe = /(\/\*\*[\s\S]*?\*\/)\s*(\w+)\s*:/g;
  let dm;
  while ((dm = docRe.exec(body))) {
    const key = dm[2];
    if (methods[key]) {
      methods[key].comment = dm[1].replace(/\/\*\*|\*\/|\*/g, '').replace(/\s+/g, ' ').trim();
    }
  }
  apis[apiName] = methods;
}

// ---------- 2. 扫描 vue 页面 ----------
function listVue(dir, rel, out) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    const r = path.join(rel, e.name);
    if (e.isDirectory()) listVue(p, r, out);
    else if (e.name.endsWith('.vue')) out.push({ file: p, rel: r.replace(/\\/g, '/') });
  }
}
const vueFiles = [];
listVue(VIEWS, '', vueFiles);

// 提取一个 vue 的「页面 -> 调用的业务接口 + 按钮」
function analyzeVue(file) {
  const src = fs.readFileSync(file, 'utf8');
  // 提取所有 <template>（含 <template #footer> 等具名插槽），拼接后扫描按钮
  const tplBlocks = [...src.matchAll(/<template[^>]*>([\s\S]*?)<\/template>/gi)].map((m) => m[1]);
  const tpl = tplBlocks.join('\n');
  const scriptMatch = /<script[^>]*>([\s\S]*?)<\/script>/i.exec(src);
  const script = scriptMatch ? scriptMatch[1] : '';

  // 导入的 api 名
  const importRe = /import\s*\{([^}]+)\}\s*from\s*['"]([^'"]*api\/wms)['"]/g;
  const imported = new Set();
  let im;
  while ((im = importRe.exec(script))) {
    im[1].split(',').forEach((s) => { const n = s.trim(); if (n) imported.add(n); });
  }

  // 逐行定位调用所在函数
  const lines = script.split('\n');
  let curFn = '';
  const fnStack = [];
  const calls = []; // {api, method, fn}
  const fnRe = /^\s*(?:const|function|async\s+function|let)\s+([A-Za-z_$][\w$]*)\s*(?::[^\=]*)?\s*=\s*(?:async\s*)?\(|^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|^\s*(?!if\b|for\b|while\b|switch\b|catch\b|else\b|return\b|typeof\b)([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{/;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const f = fnRe.exec(line);
    if (f) { curFn = f[1] || f[2] || f[3] || curFn; fnStack.push(curFn); }
    if (/^\s*\}/.test(line) && fnStack.length) curFn = fnStack.pop() || '';
    const callRe = /(\bwms\w+Api)\.(\w+)\s*\(/g;
    let c;
    while ((c = callRe.exec(line))) {
      if (imported.has(c[1])) calls.push({ api: c[1], method: c[2], fn: curFn });
    }
  }

  // 按钮：<el-button ... @click="fn(...)">文本</el-button> 及常见变体
  const btnRe = /<(el-button|el-link|el-dropdown-item|el-tag[^>]*clickable)[^>]*@click="(\w+)(?:\([^)]*\))?\"?[^>]*>([\s\S]*?)<\/\1>/g;
  const buttons = {}; // fn -> [text]
  let b;
  while ((b = btnRe.exec(tpl))) {
    const fn = b[2];
    const text = b[3].replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim();
    if (!buttons[fn]) buttons[fn] = [];
    if (text && !buttons[fn].includes(text)) buttons[fn].push(text);
  }

  // 聚合：api.method -> { fns:Set, buttons:Set }
  const agg = {};
  for (const c of calls) {
    if (!isBusiness(c.api, c.method)) continue;
    const key = `${c.api}.${c.method}`;
    if (!agg[key]) agg[key] = { api: c.api, method: c.method, fns: new Set(), buttons: new Set() };
    if (c.fn) agg[key].fns.add(c.fn);
    if (buttons[c.fn]) buttons[c.fn].forEach((t) => agg[key].buttons.add(t));
  }
  return agg;
}

// ---------- 3. 组装页面树 ----------
// pageKey(rel 去掉 index.vue) -> { rel, apis:{key->{...}} }
const pages = {};
for (const v of vueFiles) {
  const agg = analyzeVue(v.file);
  if (Object.keys(agg).length === 0) continue;
  let pageKey = v.rel.replace(/index\.vue$/, '').replace(/\/$/, '');
  if (pageKey === '') pageKey = v.rel.replace(/\.vue$/, '');
  if (!pages[pageKey]) pages[pageKey] = { rel: v.rel, agg };
  else Object.assign(pages[pageKey].agg, agg);
}

// ---------- 4. 生成 Postman 集合 ----------
let seq = 0;
function makeRequest(key, info) {
  const def = apis[info.api]?.[info.method];
  if (!def) return null;
  seq++;
  const callerFns = [...info.fns].filter(Boolean);
  const btns = [...info.buttons].filter(Boolean);
  const descLines = [
    `[接口编号 #${seq}]`,
    `来源代码：${info.api}.${info.method}`,
    `后端路由：${def.http} ${def.url}`,
    `对应页面：${pages[key] ? pages[key].rel : key}`,
    `调用函数：${callerFns.length ? callerFns.join('、') : '（未匹配到函数，可能由子组件/工具调用）'}`,
    `对应按钮/功能：${btns.length ? btns.map((t) => `「${t}」`).join('、') : '（无独立按钮，由以上函数触发）'}`,
    '',
    `接口说明：${def.comment || '（前端 api 层未标注）'}`
  ];
  const raw = `{{baseUrl}}${def.url}`;
  return {
    name: `#${seq} ${info.method} · ${def.url.replace(/^\/api\//, '')}`,
    request: {
      method: def.http,
      header: def.http === 'POST'
        ? [{ key: 'Content-Type', value: 'application/json' }]
        : [],
      url: { raw, host: ['{{baseUrl}}'], path: def.url.split('/').filter(Boolean) },
      description: descLines.join('\n')
    }
  };
}

// 目录结构：子目录 -> 页面 -> requests
function buildTree() {
  // 收集子目录层级
  const rootFolders = {};
  for (const pageKey of Object.keys(pages)) {
    const parts = pageKey.split('/');
    const top = parts[0];
    if (!rootFolders[top]) rootFolders[top] = {};
    rootFolders[top][pageKey] = pages[pageKey];
  }
  const items = [];
  for (const top of Object.keys(rootFolders).sort()) {
    const pageMap = rootFolders[top];
    const pageItems = [];
    for (const pageKey of Object.keys(pageMap).sort()) {
      const page = pageMap[pageKey];
      const reqs = [];
      for (const key of Object.keys(page.agg).sort()) {
        const r = makeRequest(pageKey, page.agg[key]);
        if (r) reqs.push(r);
      }
      if (reqs.length) {
        pageItems.push({
          name: pageKey,
          description: `前端页面：${page.rel}`,
          item: reqs
        });
      }
    }
    items.push({ name: top, item: pageItems });
  }
  return items;
}

const collection = {
  info: {
    name: 'WMS 业务接口（与前端页面一一对应）',
    description: '由 scripts/genWmsPostman.mjs 自动生成。目录结构对应 Web/src/views/wms；每个接口备注含编号、后端路由、对应页面与按钮。baseUrl 变量请改为实际后端地址。',
    schema: 'https://schema.getpostman.com/json/collection/v2.1.0/collection.json'
  },
  variable: [{ key: 'baseUrl', value: 'http://localhost:5000', type: 'string' }],
  item: buildTree()
};

fs.mkdirSync(OUT_DIR, { recursive: true });
fs.writeFileSync(OUT_FILE, JSON.stringify(collection, null, 2), 'utf8');
console.log(`生成完成：${OUT_FILE}`);
console.log(`业务页面数：${Object.keys(pages).length}，接口条目数：${seq}`);
