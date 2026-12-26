/**
 * 第 54 轮 FE-DEBT-1 全量清零机器门禁（CI 阻断）。
 *
 * 与 frontend-gate.mjs 互补：gate 只阻断「新增」错误并管理到期机制，
 * 本脚本断言当前存量债务已清零且不回潮。
 *
 * 机器检查范围（诚实口径，不把未检查的东西宣称为通过）：
 *  1) 全量 ESLint：src/ 下全部 .ts / .tsx / .vue，error=0 且 warning=0；
 *  2) 全量 tsc：全部 .ts 与全部 <script setup lang="ts"> SFC 脚本，error=0；
 *  3) 无效命名导入扫描：全部 .ts / .vue 的 import { _Foo } 形态（ESM 导出不存在），error=0；
 *  4) Options API SFC 排除清单锁定：scripts/options_api_sfc_exclusions.json 与实际文件集合一致，
 *     新增 Options API SFC 必须显式登记；该类文件由 ESLint + 无效导入扫描覆盖，
 *     不宣称已通过 tsc 全量类型检查（需 vue-tsc，项目未安装）。
 *
 * 实现约束：
 *  - 绝不向 src/ 写入临时文件，避免 ESLint/tsc 误扫生成物；
 *  - 使用 Web/.zero-debt-tmp/src 持久化镜像并逐文件原地覆盖，不做批量删除
 *    （兼容受限沙箱下的批量删除保护），同时保证相对 import 可解析；
 *  - 严格 fail-closed：src/ 出现历史残留临时文件、镜像出现过期源文件或过期生成物时直接阻断。
 */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const WEB_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC_ROOT = path.join(WEB_ROOT, 'src');
const TMP_ROOT = path.join(WEB_ROOT, '.zero-debt-tmp');
const TMP_SRC = path.join(TMP_ROOT, 'src');
const TMP_CONFIG = path.join(TMP_ROOT, 'tsconfig.zero-debt.tmp.json');
const EXCLUSIONS_FILE = path.join(WEB_ROOT, 'scripts', 'options_api_sfc_exclusions.json');
const GENERATED_SUFFIX = '.vue.zero.ts';

function run(cmd, args) {
  try {
    return { code: 0, output: execFileSync(cmd, args, { cwd: WEB_ROOT, encoding: 'utf8', maxBuffer: 128 * 1024 * 1024 }) };
  } catch (err) {
    return { code: err.status ?? 1, output: `${err.stdout || ''}${err.stderr || ''}` };
  }
}

function walkFiles(dir) {
  const out = [];
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walkFiles(full));
    else out.push(full);
  }
  return out;
}

/** 与 frontend-gate.mjs 相同的 tsconfig 归一（剥离注释/尾逗号/baseUrl）。 */
function loadBaseTsConfig() {
  const src = fs.readFileSync(path.join(WEB_ROOT, 'tsconfig.json'), 'utf8');
  const out = [];
  let i = 0, inStr = false, esc = false;
  while (i < src.length) {
    const ch = src[i];
    if (inStr) {
      out.push(ch);
      if (esc) esc = false;
      else if (ch === '\\') esc = true;
      else if (ch === '"') inStr = false;
      i += 1;
      continue;
    }
    if (ch === '"') { inStr = true; out.push(ch); i += 1; continue; }
    if (ch === '/' && src[i + 1] === '/') { while (i < src.length && src[i] !== '\n') i += 1; continue; }
    if (ch === '/' && src[i + 1] === '*') {
      i += 2;
      while (i + 1 < src.length && !(src[i] === '*' && src[i + 1] === '/')) i += 1;
      i += 2;
      continue;
    }
    out.push(ch);
    i += 1;
  }
  const cfg = JSON.parse(out.join('').replace(/,(\s*[}\]])/g, '$1'));
  delete cfg.compilerOptions.baseUrl;
  cfg.compilerOptions.paths = Object.fromEntries(
    Object.entries(cfg.compilerOptions.paths || {}).map(([k, vs]) => [
      k, vs.map((v) => (v.startsWith('./') || v.startsWith('../') ? v : `./${v}`)),
    ]),
  );
  // 模块增强文件必须先于普通文件加载，否则 TS 会先缓存 'vue' 的导出集合而忽略 mergeModels 增强
  cfg.files = ['src/types/vue35-compiler-compat.d.ts'];
  cfg.include = ['src/**/*', 'src/types/*.d.ts'];
  cfg.exclude = ['node_modules', 'dist'];
  return cfg;
}

/** 扫描失效的 `_` 前缀命名导入：ESM 模块并不会导出 `_Foo` 这类名字。 */
function scanInvalidNamedImports(realFiles) {
  const issues = [];
  const namedImport = /import\s+(?:type\s+)?\{([^}]+)\}\s+from\s+['"][^'"]+['"]/g;
  for (const full of realFiles) {
    if (!/\.(ts|tsx|vue)$/.test(full)) continue;
    const rel = path.relative(WEB_ROOT, full).replace(/\\/g, '/');
    const raw = fs.readFileSync(full, 'utf8');
    const blocks = rel.endsWith('.vue')
      ? [...raw.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map((m) => m[1])
      : [raw];
    for (const code of blocks) {
      for (const m of code.matchAll(namedImport)) {
        for (const part of m[1].split(',')) {
          const spec = part.trim();
          if (!spec) continue;
          const local = spec.split(/\s+as\s+/).pop().trim();
          if (local.startsWith('_')) issues.push(`INVALID_NAMED_IMPORT:${rel}:${spec}`);
        }
      }
    }
  }
  return issues;
}

function checkExclusions(realFiles) {
  const locked = JSON.parse(fs.readFileSync(EXCLUSIONS_FILE, 'utf8'));
  const lockedSet = new Set(locked.files.map((x) => x.path));
  if (lockedSet.size !== locked.files.length) return ['EXCLUSIONS_DUPLICATE_ENTRY'];
  const { parse } = require('@vue/compiler-sfc');
  const actual = new Set();
  for (const full of realFiles) {
    if (!full.endsWith('.vue')) continue;
    const rel = path.relative(WEB_ROOT, full).replace(/\\/g, '/');
    const { descriptor } = parse(fs.readFileSync(full, 'utf8'), { filename: rel });
    if (descriptor.script && !descriptor.scriptSetup) actual.add(rel);
  }
  const issues = [];
  for (const rel of lockedSet) if (!actual.has(rel)) issues.push(`EXCLUSIONS_STALE:${rel}`);
  for (const rel of actual) if (!lockedSet.has(rel)) issues.push(`EXCLUSIONS_UNDISCLOSED_OPTIONS_API:${rel}`);
  return issues;
}

/**
 * 同步 src 镜像 + 物化全部 <script setup lang="ts"> SFC 脚本到镜像目录。
 * 返回问题列表（非空即 fail-closed）。
 */
function syncMirrorAndMaterialize(realFiles) {
  const issues = [];
  const { parse, compileScript } = require('@vue/compiler-sfc');
  const realRel = new Set(realFiles.map((f) => path.relative(SRC_ROOT, f).replace(/\\/g, '/')));
  const expectedGenerated = new Set();
  for (const rel of realRel) {
    if (!rel.endsWith('.vue')) continue;
    const { descriptor } = parse(fs.readFileSync(path.join(SRC_ROOT, rel), 'utf8'), { filename: rel });
    if (descriptor.scriptSetup && descriptor.scriptSetup.lang === 'ts') expectedGenerated.add(rel + GENERATED_SUFFIX);
  }
  const prevMirrorFiles = walkFiles(TMP_SRC);
  const staleSource = prevMirrorFiles
    .map((f) => path.relative(TMP_SRC, f).replace(/\\/g, '/'))
    .filter((rel) => !rel.endsWith(GENERATED_SUFFIX) && !realRel.has(rel));
  for (const rel of staleSource) issues.push(`MIRROR_STALE_SOURCE:${rel}`);
  const staleGenerated = prevMirrorFiles
    .map((f) => path.relative(TMP_SRC, f).replace(/\\/g, '/'))
    .filter((rel) => rel.endsWith(GENERATED_SUFFIX) && !expectedGenerated.has(rel));
  for (const rel of staleGenerated) issues.push(`MIRROR_STALE_GENERATED:${rel}`);
  if (issues.length) return issues;

  fs.mkdirSync(TMP_SRC, { recursive: true });
  // 逐文件原地覆盖写入（不使用 cpSync force：其在受限沙箱下会触发批量删除保护）
  for (const full of realFiles) {
    const target = path.join(TMP_SRC, path.relative(SRC_ROOT, full));
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, fs.readFileSync(full));
  }
  const langRoot = path.join(WEB_ROOT, 'lang');
  if (fs.existsSync(langRoot)) {
    for (const full of walkFiles(langRoot)) {
      const target = path.join(TMP_ROOT, 'lang', path.relative(langRoot, full));
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, fs.readFileSync(full));
    }
  }

  for (const rel of realRel) {
    if (!rel.endsWith('.vue')) continue;
    const full = path.join(SRC_ROOT, rel);
    const relPosix = rel.replace(/\\/g, '/');
    let descriptor;
    try {
      descriptor = parse(fs.readFileSync(full, 'utf8'), { filename: relPosix }).descriptor;
    } catch (err) {
      issues.push(`SFC_PARSE:${relPosix}:${err.message}`);
      continue;
    }
    if (!descriptor.scriptSetup || descriptor.scriptSetup.lang !== 'ts') continue;
    try {
      const script = compileScript(descriptor, { id: 'zero' });
      if (!script || !script.content) continue;
      const target = path.join(TMP_SRC, rel) + GENERATED_SUFFIX;
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, script.content, 'utf8');
    } catch (err) {
      issues.push(`SFC_COMPILE:${relPosix}:${err.message}`);
    }
  }
  return issues;
}

// 0) fail-closed：src/ 不得出现历史残留临时文件
const realFiles = walkFiles(SRC_ROOT);
const stray = realFiles.filter((f) => f.endsWith(GENERATED_SUFFIX) || /\.(gate|baseline)\.ts$/.test(f));
const preIssues = stray.map((f) => `SRC_STRAY:${path.relative(WEB_ROOT, f)}`);

// 1) 全量 ESLint 直接针对真实 src/，此时不存在任何生成物
const eslint = run('node', ['node_modules/eslint/bin/eslint.js', '-f', 'json', 'src']);
let eslintErrors = 0, eslintWarnings = 0;
const samples = [];
try {
  const reports = JSON.parse(eslint.output);
  for (const f of reports) {
    eslintErrors += f.errorCount;
    eslintWarnings += f.warningCount;
    for (const m of f.messages) {
      if (samples.length < 10) samples.push(`${f.filePath}:${m.line} ${m.ruleId || 'parse'} ${m.message}`);
    }
  }
} catch {
  eslintErrors = 1;
  samples.push(`ESLint 未产出合法 JSON 报告: ${eslint.output.slice(0, 400)}`);
}

// 2) 全量 .ts + <script setup lang="ts"> SFC 脚本 tsc 在镜像目录执行（fail-closed）
let tscOutput = '';
let sfcIssues = [...preIssues];
try {
  sfcIssues.push(...scanInvalidNamedImports(realFiles));
  sfcIssues.push(...checkExclusions(realFiles));
  sfcIssues.push(...syncMirrorAndMaterialize(realFiles));
  if (sfcIssues.length === 0) {
    fs.mkdirSync(TMP_ROOT, { recursive: true });
    fs.writeFileSync(TMP_CONFIG, JSON.stringify(loadBaseTsConfig(), null, 2), 'utf8');
    tscOutput = run('node', ['node_modules/typescript/bin/tsc', '-p', '.zero-debt-tmp/tsconfig.zero-debt.tmp.json', '--noEmit', '--pretty', 'false']).output;
  }
} catch (err) {
  sfcIssues.push(`MIRROR_ERROR:${err.message}`);
}
const tscErrors = tscOutput.split(/\r?\n/).filter((l) => /error TS\d+:/.test(l));

const ok = eslintErrors === 0 && eslintWarnings === 0 && tscErrors.length === 0 && sfcIssues.length === 0;
const generatedCount = walkFiles(TMP_SRC).filter((f) => f.endsWith(GENERATED_SUFFIX)).length;
const excludedCount = JSON.parse(fs.readFileSync(EXCLUSIONS_FILE, 'utf8')).files.length;
console.log(`[frontend-debt-zero] eslint_errors=${eslintErrors} eslint_warnings=${eslintWarnings} tsc_errors=${tscErrors.length} sfc_issues=${sfcIssues.length} setup_sfc_materialized=${generatedCount} options_api_excluded=${excludedCount} coverage_boundary=options_api_${excludedCount}_excluded_from_tsc;ts7_not_rerun;human_signoff_pending;lint_and_tsc_only`);
if (!ok) {
  for (const s of samples) console.log(`  - ESLINT: ${s}`);
  for (const s of sfcIssues.slice(0, 10)) console.log(`  - SFC: ${s}`);
  for (const s of tscErrors.slice(0, 10)) console.log(`  - TSC: ${s}`);
  console.log('[frontend-debt-zero] FAIL: FE-DEBT-1 存量债务未清零或发生回潮');
  process.exit(1);
}
console.log('[frontend-debt-zero] PASS: FE-DEBT-1a~1e 全量清零（ESLint 0 error / 0 warning；全量 .ts + <script setup lang="ts"> SFC tsc 0 error；无效命名导入 0；Options API 排除清单锁定）');
