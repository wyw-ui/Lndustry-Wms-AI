#!/usr/bin/env node
/**
 * 第 43 轮 Q-1/N-1：前端 CI 门禁（显式状态，绝不把「ESLint 跑不起来」伪装成「lint 通过」）。
 *
 * 范围（第 43 轮 N-1 / 第 44 轮 C-1+N-2 加固）：
 *  - CI 必须显式 --ci --base <ref>（PR: origin/<base_ref>；push: HEAD~1），按
 *    `git merge-base <ref> HEAD` 改动文件检查，绝不把工作区 WIP / 未跟踪文件算入门禁；
 *    缺 --base、ref 不存在、merge-base 失败或 root commit 无父均 fail-closed（exit 1），
 *    绝不静默回退到「零检查」或「全工作区」。
 *  - 本地无 --base 时仅检查「已跟踪的 HEAD 差异」（staged + unstaged），排除 untracked WIP；
 *    也可显式传文件列表做精确检查。
 *
 * 步骤：
 *  1) ESLint（TS 6.0.3 锁定后已恢复执行）：与 HEAD 基线比对，仅阻断「新增 lint error」；
 *     历史 lint 债如实报告不误伤；若环境异常无法加载，输出 ESLINT=SKIPPED + [WARNING] +
 *     技术债编号与最长容忍期，超期直接阻断；lint_clean=false 与 PASS 视觉可区分。
 *  2) 范围化 TSC 类型门禁（阻断）：对本次改动/新增的 .ts 与 .vue 脚本执行类型检查，
 *     并与 HEAD 基线比对，仅阻断「新增类型错误」，避免历史类型债误伤（同时如实报告既有错误数）。
 *  3) 全量 TSC：容忍期内仅输出历史错误数报告（REPORT_ONLY），不冒充通过；FE-DEBT-1
 *     到期（2027-03-23）后若历史错误未清则自动阻断；到期前 30 天发预警。
 *
 * 用法：node scripts/frontend-gate.mjs [--ci] [--base <ref>] [--full-report] [file ...]
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import {
  ESLINT_DEBT_ID, ESLINT_DEBT_DUE, ESLINT_DEBT_WARN_DAYS, ESLINT_DEBT_DOC,
  runCmd, debtState, parseBaseArgv, gitBaseChangedFiles as gitBaseChangedFilesLib,
  parseGitFiles, eslintSkippedDecision, fullTscDecision, classifyEslintFailure,
} from './frontend-gate-lib.mjs';

const require = createRequire(import.meta.url);
const WEB_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const REPO_ROOT = path.dirname(WEB_ROOT);
const FULL_REPORT = process.argv.includes('--full-report');
const STRICT_CI = process.argv.includes('--ci') || process.env.GITHUB_ACTIONS === 'true';
const TMP_CONFIG = path.join(WEB_ROOT, 'tsconfig.gate.tmp.json');
const generated = [];

function run(cmd, args, opts = {}) {
  return runCmd(WEB_ROOT, cmd, args, opts);
}

/** 解析 ESLint -f json 输出（tolerate 前置告警行）；parsed=false 表示未产出合法 JSON 报告。 */
function collectEslintIssues(output, fallbackFile = '') {
  const start = output.indexOf('[');
  const end = output.lastIndexOf(']');
  const issues = { errors: new Set(), warnings: new Set(), errorCount: 0, warningCount: 0, parsed: false };
  if (start < 0 || end <= start) return issues;
  let rows;
  try {
    rows = JSON.parse(output.slice(start, end + 1));
    if (!Array.isArray(rows)) return issues;
  } catch {
    return issues;
  }
  issues.parsed = true;
  for (const row of rows || []) {
    const rel = fallbackFile || path.relative(WEB_ROOT, row.filePath || '').replace(/\\/g, '/');
    for (const m of row.messages || []) {
      const sig = `${rel}|${m.ruleId || 'parse'}|${m.message}`;
      if (m.severity === 2) { issues.errors.add(sig); issues.errorCount += 1; }
      else if (m.severity === 1) { issues.warnings.add(sig); issues.warningCount += 1; }
    }
  }
  return issues;
}

/** 对改动文件运行 ESLint 并解析 JSON。 */
function eslintCurrent(targets) {
  const out = run('node', ['node_modules/eslint/bin/eslint.js', '-f', 'json', ...targets]);
  return { ...collectEslintIssues(out.output), raw: out.output, code: out.code };
}

/**
 * 对 HEAD 基线内容跑同一套 ESLint 规则，不落地临时文件。
 * 使用 ESLint Node API 在同一进程内逐文件 lintText（filePath 与 CLI 完全一致，
 * 配置/覆盖规则逐字等价），避免每个文件 spawn 一次 CLI 导致大提交（数百文件）耗时线性放大。
 */
async function eslintBaseline(targets) {
  const errors = new Set();
  const warnings = new Set();
  if (!targets.length) return { errors, warnings };
  const { ESLint } = createRequire(path.join(WEB_ROOT, 'package.json'))('eslint');
  const engine = new ESLint({ cwd: WEB_ROOT });
  for (const rel of targets) {
    const old = headContent(rel);
    if (old == null) continue; // 新增文件基线为空
    const [result] = await engine.lintText(old, { filePath: path.resolve(WEB_ROOT, rel) });
    for (const m of result?.messages || []) {
      const sig = `${rel}|${m.ruleId || 'parse'}|${m.message}`;
      if (m.severity === 2) errors.add(sig);
      else if (m.severity === 1) warnings.add(sig);
    }
  }
  return { errors, warnings };
}

function tsVersion() {
  try {
    return require('typescript/package.json').version;
  } catch {
    return 'unknown';
  }
}

/** 按 --base <ref> 取 PR/push 的已提交改动文件（merge-base 语义，排除工作区 WIP）。 */
function gitBaseChangedFiles(baseRef) {
  return gitBaseChangedFilesLib(baseRef, REPO_ROOT);
}

/** 本地默认：仅已跟踪的 HEAD 差异（staged + unstaged），绝不扫 untracked WIP。 */
function gitTrackedChangedFiles() {
  const diff = run('git', ['-C', REPO_ROOT, 'diff', '--name-only', 'HEAD']);
  const staged = run('git', ['-C', REPO_ROOT, 'diff', '--cached', '--name-only', 'HEAD']);
  return parseGitFiles(`${diff.output}\n${staged.output}`);
}

/** 把 tsconfig.json 的注释/尾逗号安全剥离（保留字符串内容，如 "/@/*"）。 */
function loadBaseTsConfig() {
  const src = fs.readFileSync(path.join(WEB_ROOT, 'tsconfig.json'), 'utf8');
  const out = [];
  let i = 0;
  let inStr = false;
  let esc = false;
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
    if (ch === '/' && src[i + 1] === '/') {
      while (i < src.length && src[i] !== '\n') i += 1;
      continue;
    }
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
  // 模块增强文件先加载，避免 TS 先缓存 'vue' 导出集合而忽略 mergeModels 增强
  cfg.files = ['src/types/vue35-compiler-compat.d.ts'];
  return cfg;
}

function writeGateConfig(cfg) {
  fs.writeFileSync(TMP_CONFIG, JSON.stringify(cfg, null, 2), 'utf8');
}

function removeGateConfig() {
  if (fs.existsSync(TMP_CONFIG)) fs.unlinkSync(TMP_CONFIG);
}

function cleanup() {
  removeGateConfig();
  for (const p of generated.splice(0)) {
    if (fs.existsSync(p)) fs.unlinkSync(p);
  }
}

function normalizeGatePath(rel) {
  return rel.replace(/\.(gate|baseline)\.ts$/, '').replace(/^\./, '');
}

/** 把 .ts 或 .vue 脚本落地为同目录临时 .ts，保证相对 import 可解析。 */
function materializeSource(rel, source, suffix) {
  const full = path.join(WEB_ROOT, rel);
  if (rel.endsWith('.vue')) {
    const { parse, compileScript } = require('@vue/compiler-sfc');
    const { descriptor, errors } = parse(source, { filename: rel });
    if (errors.length) throw new Error(`SFC 解析失败 ${rel}: ${errors.map((e) => e.message).join('; ')}`);
    // 与零债门禁一致：仅 tsc 检查 <script setup lang="ts">；Options API 依赖 vue-tsc，避免 this.* 误报
    if (!descriptor.scriptSetup || descriptor.scriptSetup.lang !== 'ts') return null;
    const script = compileScript(descriptor, { id: 'gate' });
    if (!script || !script.content) return null;
    // 禁止以点号开头：TypeScript 默认忽略点文件，会导致 SFC 脚本实际未被检查（第 54 轮修复）
    const target = path.join(path.dirname(full), `${path.basename(rel)}.${suffix}.ts`);
    fs.writeFileSync(target, script.content, 'utf8');
    generated.push(target);
    return path.relative(WEB_ROOT, target).replace(/\\/g, '/');
  }
  const target = path.join(path.dirname(full), `${path.basename(rel)}.${suffix}.ts`);
  fs.writeFileSync(target, source, 'utf8');
  generated.push(target);
  return path.relative(WEB_ROOT, target).replace(/\\/g, '/');
}

function headContent(rel) {
  const out = run('git', ['-C', REPO_ROOT, 'show', `HEAD:Web/${rel}`]);
  return out.code === 0 ? out.output : null;
}

/** 运行 tsc 并解析错误签名（忽略行号，按 文件+错误码+消息 去重）。 */
function collectTscErrors(include) {
  const cfg = loadBaseTsConfig();
  cfg.include = [...include, 'src/types/*.d.ts'];
  cfg.exclude = ['node_modules', 'dist'];
  writeGateConfig(cfg);
  const tsc = run('node', ['node_modules/typescript/bin/tsc', '-p', 'tsconfig.gate.tmp.json', '--noEmit', '--pretty', 'false']);
  removeGateConfig();
  const errors = new Set();
  for (const line of tsc.output.split(/\r?\n/)) {
    const m = line.match(/^(.+?)\((\d+),(\d+)\): error (TS\d+): (.*)$/);
    if (m) errors.add(`${normalizeGatePath(m[1])}|${m[4]}|${m[5]}`);
  }
  return errors;
}

let eslintState = 'PASS';
let scopedTscState = 'PASS';
let fullTscState = 'NOT_RUN';
let scopeMode = 'explicit-files';
let exitCode = 0;
const warnings = [];
const debt = debtState();

(async () => {
try {
  const argv = process.argv.slice(2);
  const { baseRef, cliFiles } = parseBaseArgv(argv, STRICT_CI);
  if (debt.state === 'WARNING') {
    warnings.push(
      `${ESLINT_DEBT_ID} 到期预警：距 ${ESLINT_DEBT_DUE} 剩余 ${debt.daysLeft} 天；` +
      `到期后 FULL_TSC 历史错误与 ESLINT=SKIPPED 将由门禁自动阻断（见 ${ESLINT_DEBT_DOC}）`,
    );
  }
  let changed;
  if (cliFiles.length) {
    changed = cliFiles;
    scopeMode = 'explicit-files';
  } else if (baseRef) {
    changed = gitBaseChangedFiles(baseRef);
    scopeMode = `git-base:${baseRef}`;
    console.log(`[frontend-gate] CI 门禁范围=PR/push 已提交改动（merge-base ${baseRef}...HEAD），不扫工作区 WIP`);
  } else {
    changed = gitTrackedChangedFiles();
    scopeMode = 'tracked-working-tree-diff';
    console.log('[frontend-gate] 本地门禁范围=已跟踪 HEAD 差异（staged+unstaged），排除 untracked WIP');
  }
  console.log(`[frontend-gate] SCOPE=${scopeMode} 检查文件: ${changed.length ? changed.join(', ') : '(无改动 TS/Vue 文件)'}`);

  // 1) ESLint 门禁：与 HEAD 基线比对，仅阻断新增 lint error（历史债不误伤）
  const eslintTarget = changed.filter((f) => !f.startsWith('.'));
  if (eslintTarget.length) {
    const lint = eslintCurrent(eslintTarget);
    const ts = tsVersion();
    // 第 47 轮 N-1：仅明确的工具链兼容异常可走 SKIPPED；配置破坏与未产出 JSON 一律 FAIL_CLOSED
    const failure = classifyEslintFailure(lint.raw, ts);
    const detailLines = lint.raw.split(/\r?\n/).map((l) => l.trim())
      .filter((l) => l && /error|does not support|Oops|parser|Invalid|Cannot find/i.test(l))
      .slice(0, 10);
    if (!lint.parsed && failure.skip) {
      eslintState = 'SKIPPED';
      const { blocked: overdue, lintClean } = eslintSkippedDecision(debt);
      warnings.push(
        `ESLint 当前环境不可运行（toolchain_incompat: ${failure.pattern}；typescript-eslint 与 TypeScript ${ts} 不兼容），` +
        `本次未执行 lint 规则检查；已登记技术债 ${ESLINT_DEBT_ID}（${ESLINT_DEBT_DOC}），容忍期至 ${ESLINT_DEBT_DUE}（含当日）` +
        `${overdue ? '【已超期，门禁阻断】' : '（到期前仅警告，到期次日自动阻断 CI）'}；已由范围化 tsc 类型门禁兜底`,
      );
      console.log(
        `[WARNING] ESLINT=SKIPPED debt=${ESLINT_DEBT_ID} due=${ESLINT_DEBT_DUE} lint_clean=${lintClean} ` +
        `reason=${failure.reason} pattern=${failure.pattern} ts=${ts}: ` +
        (detailLines[0] || '环境不兼容'),
      );
      for (const line of detailLines) console.log(`[WARNING][eslint-detail] ${line}`);
      if (overdue) {
        exitCode = 1;
        console.error(`[frontend-gate] FE_DEBT_OVERDUE: ${ESLINT_DEBT_ID} 超过 ${ESLINT_DEBT_DUE}，不再允许 ESLINT=SKIPPED`);
      }
    } else if (!lint.parsed) {
      eslintState = 'FAIL';
      exitCode = 1;
      console.error(
        `[frontend-gate] ESLINT=FAIL (未产出合法 JSON 报告，reason=${failure.reason}, pattern=${failure.pattern || 'none'}): ` +
        '环境异常必须是工具链兼容性，eslint/tsconfig 配置或解析器错误不得降级 SKIPPED',
      );
      for (const line of detailLines) console.error(`[frontend-gate][eslint-detail] ${line}`);
    } else {
      const base = await eslintBaseline(eslintTarget);
      const newErrors = [...lint.errors].filter((e) => !base.errors.has(e));
      if (newErrors.length) {
        eslintState = 'FAIL';
        exitCode = 1;
        console.error('[frontend-gate] ESLINT=FAIL (新增 lint error):\n' + newErrors.join('\n'));
      } else {
        eslintState = 'PASS';
        console.log(
          `[frontend-gate] ESLINT=PASS (新增 lint error=0，既有历史 error=${lint.errorCount}，warning=${lint.warningCount})`,
        );
        if (lint.errorCount || lint.warningCount) {
          warnings.push(
            `改动文件内存在 ${lint.errorCount} 处 HEAD 基线既有的 lint error、${lint.warningCount} 处 warning（非本次引入，已登记待还债）`,
          );
        }
      }
    }
  } else {
    eslintState = 'SKIPPED';
    warnings.push('本次无改动 TS/Vue 文件，ESLint 未运行（无代码可检，非环境降级）');
  }

  // 2) 范围化 TSC：当前版本 vs HEAD 基线，阻断新增类型错误
  const currentPaths = [];
  const baselinePaths = [];
  for (const rel of changed) {
    try {
      const cur = materializeSource(rel, fs.readFileSync(path.join(WEB_ROOT, rel), 'utf8'), 'gate');
      if (cur) currentPaths.push(cur);
      const old = headContent(rel);
      if (old != null) {
        const base = materializeSource(rel, old, 'baseline');
        if (base) baselinePaths.push(base);
      }
    } catch (err) {
      scopedTscState = 'FAIL';
      exitCode = 1;
      console.error(`[frontend-gate] ${err.message}`);
    }
  }
  if (scopedTscState !== 'FAIL') {
    const baselineErrors = baselinePaths.length ? collectTscErrors(baselinePaths) : new Set();
    const currentErrors = currentPaths.length ? collectTscErrors(currentPaths) : new Set();
    const newErrors = [...currentErrors].filter((e) => !baselineErrors.has(e));
    if (newErrors.length) {
      scopedTscState = 'FAIL';
      exitCode = 1;
      console.error('[frontend-gate] SCOPED_TSC=FAIL (新增类型错误):\n' + newErrors.join('\n'));
    } else {
      console.log(`[frontend-gate] SCOPED_TSC=PASS (新增类型错误=0，既有历史错误=${currentErrors.size})`);
      if (currentErrors.size) warnings.push(`改动文件内存在 ${currentErrors.size} 处 HEAD 基线既有的类型错误（非本次引入，已登记待还债）`);
    }
  }

  // 3) 全量 TSC 历史错误报告（容忍期内 REPORT_ONLY；FE-DEBT-1 到期未清则自动阻断）
  // 第 46 轮 C-4：到期后即使未显式传 --full-report 也强制跑全量 TSC，杜绝「漏传参数绕过阻断」
  if (FULL_REPORT || debt.state === 'OVERDUE') {
    // 全量 TSC 前必须先清理范围化检查的临时落地文件，否则它们会被 include 误扫（第 54 轮修复）
    cleanup();
    const cfg = loadBaseTsConfig();
    writeGateConfig(cfg);
    const full = run('node', ['node_modules/typescript/bin/tsc', '-p', 'tsconfig.gate.tmp.json', '--noEmit', '--pretty', 'false']);
    const count = (full.output.match(/error TS\d+:/g) || []).length;
    const decision = fullTscDecision(count, debt);
    const blocked = decision.blocked;
    fullTscState = decision.state;
    console.log(
      `[frontend-gate] FULL_TSC=${fullTscState} (${blocked ? 'FE-DEBT-1 到期未清，阻断' : 'non-blocking'}, ` +
      `errors=${count}, ts=${tsVersion()}) ` +
      `[coverage-boundary] options_api_7_excluded_from_tsc;ts7_not_rerun;human_signoff_pending;lint_and_tsc_only`,
    );
    if (count) {
      warnings.push(
        `全量 TS ${tsVersion()} 类型检查存在 ${count} 处历史错误（非本次改动引入，` +
        `${blocked ? `FE-DEBT-1 已超 ${ESLINT_DEBT_DUE}，转为阻断` : '当前仅报告不阻断'}）`,
      );
    }
    if (blocked) {
      exitCode = 1;
      console.error(
        `[frontend-gate] FE_DEBT_OVERDUE: ${ESLINT_DEBT_ID} 到期日 ${ESLINT_DEBT_DUE} 已过，` +
        `全量类型错误 ${count} 处未清，FULL_TSC 由 REPORT_ONLY 升级为阻断`,
      );
    }
  }

  for (const w of warnings) console.log(`[WARNING] ${w}`);
  console.log(
    `FRONTEND_GATE: scope=${scopeMode} eslint=${eslintState} scoped_tsc=${scopedTscState} ` +
    `full_tsc=${fullTscState} lint_clean=${eslintState === 'PASS'} ` +
    `debt=${ESLINT_DEBT_ID} due=${ESLINT_DEBT_DUE} debt_state=${debt.state}`,
  );
} catch (err) {
  exitCode = 1;
  console.error(`[frontend-gate] FAIL_CLOSED: ${err.message}`);
} finally {
  try {
    cleanup();
  } catch (err) {
    exitCode = 1;
    console.error(`[frontend-gate] FAIL_CLOSED_CLEANUP: ${err?.message || err}`);
  }
}
})().catch((err) => {
  exitCode = 1;
  console.error(`[frontend-gate] FAIL_CLOSED_UNHANDLED: ${err?.message || err}`);
}).finally(() => process.exit(exitCode));
