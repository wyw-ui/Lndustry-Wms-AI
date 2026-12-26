#!/usr/bin/env node
/**
 * 第 44 轮 C-1/N-2 建立，第 45 轮 C-2/N-1/N-2 扩至 12 项，第 46 轮扩至 14 项，
 * 第 47 轮 C-2/N-1 扩至 16 项，第 48 轮 B-1/B-2 扩至 17 项逐名自检
 * （AST env 扫描 + eval-like 动态逃逸禁令 + SKIPPED 配置错误分界与重叠保守方向）。
 *
 * 每项以 selfcheck_<scenario> 命名并逐项打印 PASS/FAIL，覆盖：
 *  --base 缺失 / 空字符串 / 缺值 / 无效 ref / merge-base 失败 / root commit 无父；
 *  ESLINT=SKIPPED lint_clean=false；FE-DEBT-1 到期前 REPORT_ONLY、到期次日 BLOCKED；
 *  无 env/CLI 绕过（AST 正向白名单 + 毒化 env 行为测试 + 诱导性绕过探针 + eval-like 禁令）；
 *  到期后不依赖 --full-report 仍强制全量阻断；SKIPPED 仅工具链兼容异常触发，
 *  配置/解析器错误及正则重叠场景一律 FAIL；真实仓库 --base 正常范围；CI 工作流显式 fetch 失败检查。
 *
 * 任一断言失败即 exit 1（fail-closed），并接入 .github/workflows/frontend-ci.yml。
 */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  ESLINT_DEBT_DUE, debtState, eslintSkippedDecision, fullTscDecision, gitBaseChangedFiles,
  classifyEslintFailure,
} from './frontend-gate-lib.mjs';

const WEB_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const REPO_ROOT = path.dirname(WEB_ROOT);
const GATE = path.join(WEB_ROOT, 'scripts/frontend-gate.mjs');

function runGate(args, cwd = WEB_ROOT, extraEnv = {}) {
  return spawnSync(process.execPath, [path.join(cwd, 'scripts/frontend-gate.mjs'), ...args], {
    cwd,
    encoding: 'utf8',
    env: { ...process.env, GITHUB_ACTIONS: '', ...extraEnv }, // 显式用 --ci 控制严格模式，避免宿主环境干扰
  });
}

// 第 47 轮 C-2：AST 扫描替代正则——正则对拼接/计算属性/模板字符串/别名结构性不可靠。
// 从 eslint 的私有依赖解析 espree；解析失败直接 fail-closed，绝不退化为正则。
const espree = (() => {
  const req = createRequire(import.meta.url);
  try { return req('espree'); } catch {}
  return createRequire(req.resolve('eslint/package.json'))('espree');
})();

function staticString(node, consts) {
  if (!node) return null;
  if (node.type === 'Literal' && typeof node.value === 'string') return node.value;
  if (node.type === 'TemplateLiteral') {
    if (!node.expressions.length) return node.quasis[0]?.value?.cooked ?? null;
    let out = '';
    for (let i = 0; i < node.quasis.length; i += 1) {
      out += node.quasis[i].value.cooked;
      if (i < node.expressions.length) {
        const part = staticString(node.expressions[i], consts);
        if (part === null) return null;
        out += part;
      }
    }
    return out;
  }
  if (node.type === 'BinaryExpression' && node.operator === '+') {
    const l = staticString(node.left, consts);
    const r = staticString(node.right, consts);
    return l === null || r === null ? null : l + r;
  }
  if (node.type === 'Identifier' && consts.has(node.name)) return consts.get(node.name);
  return null;
}

/** computed 是 MemberExpression 的属性，不是 property 节点自身；据此解析静态属性名。 */
function propName(member, consts) {
  if (!member) return '<dynamic>';
  const p = member.property;
  if (!member.computed) return p?.type === 'Identifier' ? p.name : '<dynamic>';
  return staticString(p, consts) ?? '<dynamic>';
}

function memberChain(node, consts) {
  const parts = [];
  let cur = node;
  while (cur && cur.type === 'MemberExpression') {
    parts.unshift(propName(cur, consts));
    cur = cur.object;
  }
  return { root: cur, parts };
}

function astNodes(ast) {
  const out = [];
  (function walk(node) {
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node)) { for (const n of node) walk(n); return; }
    if (node.type) out.push(node);
    for (const [k, v] of Object.entries(node)) {
      if (k === 'loc' || k === 'range' || k === 'start' || k === 'end') continue;
      walk(v);
    }
  })(ast);
  return out;
}

/** 返回源码中所有 process/env 访问路径（AST 精确解析，计算属性与别名均可追踪）。 */
function scanProcessEnv(src) {
  const ast = espree.parse(src, { ecmaVersion: 'latest', sourceType: 'module' });
  const all = astNodes(ast);
  const consts = new Map();
  const processAliases = new Set();
  const envAliases = new Set();
  const isProcessExpr = (node) => {
    if (!node) return false;
    if (node.type === 'Identifier') return node.name === 'process' || processAliases.has(node.name);
    if (node.type === 'MemberExpression') {
      const { root, parts } = memberChain(node, consts);
      if (root?.type === 'Identifier' && root.name === 'globalThis' && parts[0] === 'process') return true;
      return isProcessExpr(root);
    }
    return false;
  };
  // pass 1：收集字符串常量与 process / env 别名（两轮以覆盖链式别名）
  for (let pass = 0; pass < 2; pass += 1) {
    for (const node of all) {
      if (node.type !== 'VariableDeclarator' || !node.id || !node.init) continue;
      if (node.id.type === 'Identifier') {
        const s = staticString(node.init, consts);
        if (s !== null) consts.set(node.id.name, s);
        const envChain = node.init.type === 'MemberExpression' ? memberChain(node.init, consts) : null;
        const isEnvInit = envChain && envChain.root?.type === 'Identifier'
          && ((envChain.root.name === 'process' || processAliases.has(envChain.root.name))
              && envChain.parts[0] === 'env' || envAliases.has(envChain.root.name));
        if (isEnvInit) envAliases.add(node.id.name);
        else if (isProcessExpr(node.init)) processAliases.add(node.id.name);
      } else if (node.id.type === 'ObjectPattern' && isProcessExpr(node.init)) {
        for (const prop of node.id.properties || []) {
          if (prop.type === 'Property' && (prop.key?.name === 'env' || staticString(prop.key, consts) === 'env')
              && prop.value?.type === 'Identifier') {
            envAliases.add(prop.value.name);
          }
        }
      }
    }
  }
  // pass 2：收集所有对 process / env 的成员访问
  const accesses = new Set();
  for (const node of all) {
    if (node.type !== 'MemberExpression') continue;
    const { root, parts } = memberChain(node, consts);
    if (root?.type !== 'Identifier') continue;
    let segs = null;
    if (root.name === 'process' || processAliases.has(root.name)) {
      segs = parts;
    } else if (root.name === 'globalThis' && parts[0] === 'process') {
      segs = parts.slice(1);
    } else if (envAliases.has(root.name)) {
      accesses.add(`env.${parts[0] ?? '<object>'}`);
      continue;
    }
    if (!segs) continue;
    const p0 = segs[0];
    if (p0 === 'env' || p0 === '<dynamic>') {
      accesses.add(`env.${segs[1] ?? '<object>'}`);
    } else if (p0) {
      accesses.add(p0);
    }
  }
  return [...accesses].sort();
}

/**
 * 第 48 轮 B-1：AST 静态路径追踪对 eval/Function/Reflect/constructor 等动态逃逸是结构性盲区。
 * 因此门禁脚本不允许出现任何动态代码构造或反射访问全局对象的写法——用「正向禁用」补上盲区。
 */
const DYNAMIC_ESCAPE_GLOBALS = new Set(['eval', 'Function', 'Reflect', 'Proxy', 'globalThis']);
function scanDynamicEscapes(src) {
  const ast = espree.parse(src, { ecmaVersion: 'latest', sourceType: 'module' });
  const hits = new Set();
  for (const node of astNodes(ast)) {
    if (node.type !== 'CallExpression' && node.type !== 'NewExpression') continue;
    if (node.callee?.type === 'ImportExpression') hits.add('import()');
    const { root, parts } = memberChain(node.callee, new Map());
    if (root?.type === 'Identifier' && DYNAMIC_ESCAPE_GLOBALS.has(root.name)) hits.add(root.name);
    if (parts.some((p) => /^(constructor|__proto__|prototype)$/.test(p))) {
      hits.add(`dynamic:${parts.join('.')}`);
    }
  }
  return [...hits].sort();
}

function git(cwd, args) {
  return spawnSync('git', ['-C', cwd, ...args], { encoding: 'utf8' });
}

function withTempGitRepo(fn) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'fg-selfcheck-'));
  try {
    fs.mkdirSync(path.join(tmp, 'Web/scripts'), { recursive: true });
    for (const name of ['frontend-gate.mjs', 'frontend-gate-lib.mjs']) {
      fs.copyFileSync(path.join(WEB_ROOT, 'scripts', name), path.join(tmp, 'Web/scripts', name));
    }
    git(tmp, ['init', '-q']);
    git(tmp, ['config', 'user.name', 'gate-selfcheck']);
    git(tmp, ['config', 'user.email', 'gate@localhost']);
    fn(tmp);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

const results = [];
function check(name, description, fn) {
  try {
    fn();
    results.push({ name, ok: true, description });
    console.log(`[PASS] ${name} — ${description}`);
  } catch (err) {
    results.push({ name, ok: false, description });
    console.error(`[FAIL] ${name} — ${description}: ${err.message}`);
    process.exitCode = 1;
  }
}

// 1-3: --base 缺失、空字符串、缺值
check('selfcheck_missing_base_exits_1', '--ci 缺 --base 必须 fail-closed', () => {
  const r = runGate(['--ci']);
  assert.notEqual(r.status, 0);
  assert.match(`${r.stdout}${r.stderr}`, /FAIL_CLOSED.*--base/);
});
check('selfcheck_empty_base_exits_1', '--ci --base "" 空字符串必须 fail-closed', () => {
  const r = runGate(['--ci', '--base', '']);
  assert.notEqual(r.status, 0);
  assert.match(`${r.stdout}${r.stderr}`, /FAIL_CLOSED/);
});
check('selfcheck_base_value_missing_exits_1', '--ci --base 后无 ref 必须 fail-closed', () => {
  const r = runGate(['--ci', '--base']);
  assert.notEqual(r.status, 0);
  assert.match(`${r.stdout}${r.stderr}`, /FAIL_CLOSED/);
});

// 4: 无效 ref
check('selfcheck_invalid_ref_exits_1', '--base 指向不存在的 ref 必须 fail-closed', () => {
  const r = runGate(['--ci', '--base', 'refs/heads/__no_such_base_ref_9f8e7d__']);
  assert.notEqual(r.status, 0);
  assert.match(`${r.stdout}${r.stderr}`, /FAIL_CLOSED: \[frontend-gate\] --base 无效/);
  assert.match(`${r.stdout}${r.stderr}`, /fetch-depth|基线分支/);
});

// 5: merge-base 失败（独立历史的两条分支）
check('selfcheck_merge_base_failure_exits_1', 'merge-base 失败必须 fail-closed，拒绝静默回退', () => {
  withTempGitRepo((tmp) => {
    git(tmp, ['commit', '--allow-empty', '-m', 'init']);
    const initialBranch = git(tmp, ['rev-parse', '--abbrev-ref', 'HEAD']).stdout.trim();
    git(tmp, ['checkout', '--orphan', 'unrelated_base']);
    git(tmp, ['commit', '--allow-empty', '-m', 'orphan']);
    const orphanSha = git(tmp, ['rev-parse', 'HEAD']).stdout.trim();
    git(tmp, ['checkout', '-f', initialBranch]);
    assert.throws(() => gitBaseChangedFiles(orphanSha, tmp), /无法计算 .* merge-base/);
    const r = runGate(['--ci', '--base', orphanSha], path.join(tmp, 'Web'));
    assert.notEqual(r.status, 0);
    assert.match(`${r.stdout}${r.stderr}`, /FAIL_CLOSED.*merge-base/);
  });
});

// 6: root commit 无父
check('selfcheck_root_commit_exits_1', 'root commit 无父提交必须给出 base diff 诊断而非用法错误', () => {
  withTempGitRepo((tmp) => {
    git(tmp, ['commit', '--allow-empty', '-m', 'root']);
    const r = runGate(['--ci', '--base', 'HEAD~1'], path.join(tmp, 'Web'));
    assert.notEqual(r.status, 0);
    assert.match(`${r.stdout}${r.stderr}`, /FAIL_CLOSED/);
    assert.match(`${r.stdout}${r.stderr}`, /root commit 无父提交：无法计算 HEAD~1 的 base diff/);
  });
});

// 7: ESLINT=SKIPPED 时 lint_clean=false（无改动文件路径），容忍期内不误报通过
check('selfcheck_skipped_lint_clean_false', 'ESLINT=SKIPPED 必须 lint_clean=false 且容忍期内不阻断', () => {
  withTempGitRepo((tmp) => {
    git(tmp, ['commit', '--allow-empty', '-m', 'root']);
    const r = runGate(['--ci', '--base', 'HEAD'], path.join(tmp, 'Web'));
    assert.equal(r.status, 0, `${r.stdout}${r.stderr}`);
    assert.match(r.stdout, /eslint=SKIPPED .*lint_clean=false/);
  });
});

// 8-9: 到期前 / 到期后的确定性决策（纯函数，不提供 bypass env）
check('selfcheck_debt_before_due_report_only', 'FE-DEBT-1 到期前 30 天预警、SKIPPED 仅警告、FULL_TSC=REPORT_ONLY', () => {
  assert.equal(ESLINT_DEBT_DUE, '2027-03-23');
  assert.equal(debtState('2027-03-22').state, 'WARNING');
  assert.equal(eslintSkippedDecision(debtState('2027-02-01')).blocked, false);
  assert.equal(eslintSkippedDecision(debtState('2027-02-01')).lintClean, false);
  const d = fullTscDecision(77, debtState('2027-02-01'));
  assert.equal(d.state, 'REPORT_ONLY');
  assert.equal(d.blocked, false);
});
check('selfcheck_debt_after_due_blocks', 'FE-DEBT-1 到期次日起 FULL_TSC 历史错误与 SKIPPED 自动阻断', () => {
  const overdue = debtState('2027-03-24');
  assert.equal(overdue.state, 'OVERDUE');
  assert.equal(eslintSkippedDecision(overdue).blocked, true);
  const d = fullTscDecision(77, overdue);
  assert.equal(d.state, 'BLOCKED');
  assert.equal(d.blocked, true);
  assert.equal(fullTscDecision(0, overdue).blocked, false, '历史错误清零后不应阻断');
});

// 10: 无 env/CLI 绕过（第 47 轮 C-2：AST 正向白名单 + 行为测试 + 诱导性探针）
check('selfcheck_no_env_or_cli_bypass', 'AST env 正向白名单 + 毒化 env 行为测试，任何新增 env/CLI 绕过口即失败', () => {
  const gate = fs.readFileSync(GATE, 'utf8');
  const lib = fs.readFileSync(path.join(WEB_ROOT, 'scripts/frontend-gate-lib.mjs'), 'utf8');
  assert.match(lib, /export const ESLINT_DEBT_DUE = '2027-03-23';/);
  assert.match(lib, /new Date\(\)\.toISOString\(\)\.slice\(0, 10\)/, '到期判定必须直接取系统时钟，不使用 mock env');
  // 正向白名单（AST）：lib 零 process 访问；gate 仅允许 argv / env.GITHUB_ACTIONS / exit
  assert.deepEqual(scanProcessEnv(lib), [], 'frontend-gate-lib.mjs 不得有任何 process/env 访问');
  assert.deepEqual(scanProcessEnv(gate), ['argv', 'env.<object>', 'env.GITHUB_ACTIONS', 'exit']);
  // 正向 CLI 白名单：门禁入口仅识别 --base / --ci / --full-report，无 debt 相关开关
  assert.deepEqual(
    [...new Set([...gate.matchAll(/process\.argv\.includes\('(--[a-z-]+)'\)/g)].map((m) => m[1]))].sort(),
    ['--ci', '--full-report'],
  );
  assert.match(lib, /argv\.indexOf\('--base'\)/);
  assert.doesNotMatch(`${gate}\n${lib}`, /--[a-z-]*(debt|override|force|skip|ignore)[a-z-]*/i);
  // 行为测试：毒化 env 组合不影响门禁日期判定与决策
  const poison = {
    FE_DEBT_OVERRIDE: 'true', FE_DEBT_FORCE: '1', FE_DEBT_BYPASS: '1',
    SKIP_DEBT: '1', IGNORE_DEBT: '1', ESLINT_DEBT_DUE: '2030-01-01',
    DEBT_DUE_MOCK: '2030-01-01', GATE_DEBT_DUE: '2030-01-01',
    TODAY: '2030-01-01', SOURCE_DATE_EPOCH: '1893456000', FAKETIME: '2030-01-01',
  };
  const clean = runGate(['--ci', '--base', 'HEAD~1', '--full-report']);
  const attacked = runGate(['--ci', '--base', 'HEAD~1', '--full-report'], WEB_ROOT, poison);
  assert.equal(attacked.status, clean.status, '毒化 env 不得改变门禁退出码');
  const summary = /FRONTEND_GATE: .*/;
  assert.equal(summary.exec(attacked.stdout)?.[0], summary.exec(clean.stdout)?.[0], '毒化 env 不得改变 debt_state/due/full_tsc');
  // 纯函数行为测试：任何毒化 env 都不改变「到期前/到期次日」判定
  const probe = spawnSync(process.execPath, ['--input-type=module', '-e',
    "import { debtState, fullTscDecision } from './scripts/frontend-gate-lib.mjs';" +
    "console.log(JSON.stringify([debtState('2027-03-23').state, debtState('2027-03-24').state, fullTscDecision(77, debtState('2027-03-24')).state]));"],
  { cwd: WEB_ROOT, encoding: 'utf8', env: { ...process.env, ...poison } });
  assert.equal(probe.status, 0, probe.stderr);
  assert.equal(probe.stdout.trim(), '["WARNING","OVERDUE","BLOCKED"]');
});

// 11: 真实仓库有效 --base
check('selfcheck_valid_base_scope_and_full_report', '有效 --base HEAD~1 --full-report 正常执行并输出范围与到期状态', () => {
  const count = git(REPO_ROOT, ['rev-list', '--count', 'HEAD']).stdout.trim();
  let r;
  if (count === '1') {
    r = runGate(['--ci', '--base', 'HEAD', '--full-report']);
    assert.equal(r.status, 0, `${r.stdout}${r.stderr}`);
    assert.match(r.stdout, /scope=git-base:HEAD/);
  } else {
    r = runGate(['--ci', '--base', 'HEAD~1', '--full-report']);
    assert.equal(r.status, 0, `${r.stdout}${r.stderr}`);
    assert.match(r.stdout, /scope=git-base:HEAD~1/);
  }
  assert.match(r.stdout, /full_tsc=REPORT_ONLY|BLOCKED/);
  assert.match(r.stdout, /debt_state=ACTIVE|WARNING|OVERDUE/);
  assert.doesNotMatch(r.stdout, /FAIL_CLOSED/);
});

// 12: CI 工作流（第 46 轮 N-2：显式检查 fetch 失败，区分「fetch 失败」与「ref 不存在」）
check('selfcheck_workflow_explicit_base_and_fetch', 'CI 显式 fetch 失败检查 + rev-parse ref 断言 + --ci --base + 本自检', () => {
  const workflow = fs.readFileSync(path.join(REPO_ROOT, '.github/workflows/frontend-ci.yml'), 'utf8');
  assert.match(workflow, /fetch-depth: 0/);
  assert.match(workflow, /if ! git fetch origin "\+refs\/heads\/\$\{\{ github\.base_ref \}\}:refs\/remotes\/origin\/\$\{\{ github\.base_ref \}\}" --no-tags; then/);
  assert.match(workflow, /git fetch 失败/);
  assert.match(workflow, /if ! git rev-parse --verify "origin\/\$\{\{ github\.base_ref \}\}\^\{commit\}"; then/);
  assert.match(workflow, /基线 ref 不存在/);
  assert.match(workflow, /frontend-gate\.mjs --ci --base "\$BASE_REF"/);
  assert.match(workflow, /frontend-gate-selfcheck\.mjs/);
});

// 13: 第 46 轮 C-4 —— 到期后不依赖 --full-report 仍强制全量阻断
check('selfcheck_overdue_forces_full_tsc_without_flag', 'FE-DEBT-1 到期后即使未传 --full-report 也强制全量 TSC 阻断', () => {
  const gate = fs.readFileSync(GATE, 'utf8');
  assert.match(gate, /if \(FULL_REPORT \|\| debt\.state === 'OVERDUE'\)/);
  const overdue = debtState('2027-03-24');
  assert.equal(fullTscDecision(77, overdue).blocked, true);
  assert.equal(fullTscDecision(0, overdue).blocked, false, '当前全量 tsc 报错数为 0 即解锁（允许重构）');
});

// 14: 第 46 轮 C-3 / 第 47 轮 N-1 —— SKIPPED 只能由工具链兼容异常或「无改动文件」触发
check('selfcheck_skipped_only_from_env_incompatibility', 'SKIPPED 仅工具链兼容异常/无代码可检触发，PR 配置不可手动开启', () => {
  const gate = fs.readFileSync(GATE, 'utf8');
  const lib = fs.readFileSync(path.join(WEB_ROOT, 'scripts/frontend-gate-lib.mjs'), 'utf8');
  assert.equal((gate.match(/eslintState = 'SKIPPED'/g) || []).length, 2, '仅 toolchain_incompat 与无改动文件两处');
  assert.match(gate, /const failure = classifyEslintFailure\(lint\.raw, ts\)/);
  assert.match(gate, /if \(!lint\.parsed && failure\.skip\)/);
  assert.match(lib, /eslintSkippedDecision\(debt\)/);
  assert.doesNotMatch(`${gate}${lib}`, /ESLINT\s*=\s*SKIPPED.*process\.env|process\.env.*SKIPPED/i);
});

// 15: 第 47 轮 C-2 —— 诱导性绕过探针：证明 AST 扫描可捕获正则漏检的全部静态 env 写法
check('selfcheck_ast_env_scan_detects_obfuscation', 'AST 扫描捕获拼接/计算属性/模板字符串/别名/globalThis 等静态 env 绕过写法', () => {
  const probes = [
    'process["en" + "v"].FE_DEBT_OVERRIDE',
    'process.env["FE_DEBT" + "_OVERRIDE"]',
    'process.env[`FE_DEBT_${"OVERRIDE"}`]',
    'const k = "FE_DEBT_OVERRIDE"; process.env[k]',
    'const p = process; p.env.FE_DEBT_OVERRIDE',
    'globalThis["process"]["env"]["FE_DEBT_OVERRIDE"]',
    'const { env } = process; env.FE_DEBT_OVERRIDE',
    'const e = process.env; e.FE_DEBT_OVERRIDE',
  ];
  const legacyRegex = /process\.env\.([A-Za-z_][A-Za-z0-9_]*)/g;
  let missedByRegex = 0;
  for (const probe of probes) {
    const hits = scanProcessEnv(probe).filter((a) => a.startsWith('env.') && a !== 'env.<object>');
    assert.ok(hits.length > 0, `AST 漏检绕过写法：${probe}`);
    if (![...probe.matchAll(legacyRegex)].length) missedByRegex += 1;
    // 任何动态/非白名单 env key 都必须被白名单拒绝
    assert.ok(!['env.GITHUB_ACTIONS'].includes(hits[0]), `危险 env 访问被误放行：${probe}`);
  }
  assert.ok(missedByRegex >= 7, `旧正则漏检探针不足（${missedByRegex}/${probes.length}），AST 升级未体现`);
});

// 16: 第 47 轮 N-1 —— 配置破坏不得降级 SKIPPED，且 SKIPPED 输出具体错误与分类原因
check('selfcheck_skipped_classifies_config_error_as_fail', '配置/解析器错误一律 FAIL，工具链兼容异常输出具体错误与分类', () => {
  const compat = classifyEslintFailure('Error: typescript-eslint does not support TS 7.0.2', '7.0.2');
  assert.equal(compat.skip, true);
  assert.equal(compat.reason, 'toolchain_incompat');
  const configCases = [
    'Error: Failed to load parser "@typescript-eslint/parser" from eslint.config.mjs',
    'Error: Invalid options for parserOptions.project in tsconfig.json',
    'Error: Cannot find module "./custom-parser"',
    'Oops! Something went wrong! :( ESLint couldn\'t find the config "foo"',
  ];
  for (const raw of configCases) {
    const cls = classifyEslintFailure(raw, '6.0.3');
    assert.equal(cls.skip, false, `配置破坏被误判为 SKIPPED：${raw}`);
    assert.equal(cls.reason, 'config_error');
  }
  // 第 48 轮 B-2：正则重叠时故意「配置破坏优先」→ FAIL（宁可误判为配置错，也不放行 SKIPPED）
  const overlaps = [
    'Error: Failed to load parser "@typescript-eslint/parser" from eslint.config.mjs: typescript-eslint does not support TS 7.0.2',
    "Error: Cannot find module 'typescript' while loading @typescript-eslint/parser (does not support TS 7.0.2)",
  ];
  for (const raw of overlaps) {
    const cls = classifyEslintFailure(raw, '7.0.2');
    assert.equal(cls.skip, false, `重叠场景必须保守 FAIL，不得 SKIPPED：${raw}`);
    assert.equal(cls.reason, 'config_error', 'CONFIG_BREAKAGE_PATTERNS 必须优先于 TOOLCHAIN_INCOMPAT_PATTERNS');
  }
  const gate = fs.readFileSync(GATE, 'utf8');
  assert.match(gate, /\[WARNING\]\[eslint-detail\]/);
  assert.match(gate, /reason=\$\{failure\.reason\} pattern=\$\{failure\.pattern\}/);
  assert.match(gate, /环境异常必须是工具链兼容性，eslint\/tsconfig 配置或解析器错误不得降级 SKIPPED/);
});

// 17: 第 48 轮 B-1 —— eval-like 动态逃逸是 AST 静态追踪的结构性盲区，用「禁用动态构造」补齐
check('selfcheck_eval_like_escapes_forbidden', 'eval/Function/Reflect/constructor 等动态逃逸一律禁止，补齐 AST 静态路径盲区', () => {
  const lib = fs.readFileSync(path.join(WEB_ROOT, 'scripts/frontend-gate-lib.mjs'), 'utf8');
  const gate = fs.readFileSync(GATE, 'utf8');
  assert.deepEqual(scanDynamicEscapes(lib), [], 'frontend-gate-lib.mjs 不得出现动态逃逸');
  assert.deepEqual(scanDynamicEscapes(gate), [], 'frontend-gate.mjs 不得出现动态逃逸');
  const probes = [
    'Function("return process")()',
    'eval("process.env.FE_DEBT_OVERRIDE")',
    'new Function("return this.process.env")()',
    '({}).toString.constructor("return process")()',
    'Reflect.get(process, "env")',
    'globalThis["eval"]("process.env.FE_DEBT_OVERRIDE")',
  ];
  for (const probe of probes) {
    const dynamicHits = scanDynamicEscapes(probe);
    assert.ok(dynamicHits.length > 0, `动态逃逸漏检：${probe}`);
    // 证明 scanProcessEnv 对这些写法确实结构性失明，必须由动态逃逸禁令兜底
    assert.deepEqual(
      scanProcessEnv(probe).filter((a) => a.startsWith('env.')), [],
      `该探针本应处于 scanProcessEnv 盲区，不应由静态路径覆盖：${probe}`,
    );
  }
});

const passed = results.filter((r) => r.ok).length;
console.log(
  `FRONTEND_GATE_SELFCHECK=${process.exitCode ? 'FAIL' : 'PASS'} (${passed}/${results.length} checks: ` +
  `${results.map((r) => r.name).join(' | ')})`,
);
