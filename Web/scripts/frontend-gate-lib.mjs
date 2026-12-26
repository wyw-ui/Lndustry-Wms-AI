/**
 * 第 45 轮 C-2/N-2/N-3：前端门禁纯逻辑与 git 边界解析（供 frontend-gate.mjs 与 selfcheck 共用）。
 * 到期日硬编码于此，不读 config、不提供 env/CLI 绕过开关。
 */
import { execFileSync } from 'node:child_process';

export const ESLINT_DEBT_ID = 'FE-DEBT-1';
export const ESLINT_DEBT_DUE = '2027-03-23'; // 2026-12-23 起 90 天（含当日）
export const ESLINT_DEBT_WARN_DAYS = 30; // 到期前 30 天预警
export const ESLINT_DEBT_DOC = 'docs/前端技术债清单.md';

export function runCmd(cwd, cmd, args, opts = {}) {
  try {
    return { code: 0, output: execFileSync(cmd, args, { cwd, encoding: 'utf8', ...opts }) };
  } catch (err) {
    return { code: err.status ?? 1, output: `${err.stdout || ''}${err.stderr || ''}` };
  }
}

/** FE-DEBT-1 到期状态：ACTIVE / WARNING（到期前 ≤30 天）/ OVERDUE（次日 2027-03-24 起）。 */
export function debtState(today = new Date().toISOString().slice(0, 10)) {
  const dueMs = Date.parse(`${ESLINT_DEBT_DUE}T00:00:00Z`);
  const todayMs = Date.parse(`${today}T00:00:00Z`);
  const daysLeft = Math.ceil((dueMs - todayMs) / 86_400_000);
  if (daysLeft < 0) return { state: 'OVERDUE', daysLeft };
  if (daysLeft <= ESLINT_DEBT_WARN_DAYS) return { state: 'WARNING', daysLeft };
  return { state: 'ACTIVE', daysLeft };
}

/** 解析 --base 参数：严格模式缺参、空参或 ref 形如 --flag 均 fail-closed。 */
export function parseBaseArgv(argv, strictCi) {
  const baseIdx = argv.indexOf('--base');
  const baseRef = baseIdx >= 0 ? argv[baseIdx + 1] : null;
  if (baseIdx >= 0 && (!baseRef || baseRef.startsWith('--'))) {
    throw new Error('--base 需要一个 git ref（如 origin/main 或 HEAD~1）');
  }
  if (strictCi && !baseRef) {
    throw new Error(
      '[frontend-gate] --ci 模式必须显式传 --base <ref>（PR=origin/<base_ref>, push=HEAD~1）；' +
      '缺省不再静默通过或回退到「零检查 / 全工作区」',
    );
  }
  const cliFiles = argv.filter((a) => !a.startsWith('--') && a !== baseRef);
  return { baseRef, cliFiles };
}

/** ESLINT=SKIPPED（环境异常）决策：到期前仅警告、lint_clean=false；到期后阻断。 */
export function eslintSkippedDecision(debt) {
  return { blocked: debt.state === 'OVERDUE', lintClean: false };
}

/**
 * 第 47 轮 N-1：把「工具链兼容性异常」与「配置/解析器被破坏」严格分开。
 * 只有明确的工具链兼容特征才允许 ESLINT=SKIPPED（容忍期内警告、到期自动阻断）；
 * 指向 eslint.config / tsconfig、非法选项、模块缺失或 parser 加载失败一律 FAIL_CLOSED，
 * 杜绝「故意搞坏配置触发 SKIPPED 偷懒不清债务」。
 *
 * 第 48 轮 B-2（明确设计取舍）：两组正则存在真实重叠——例如 TS 7 升级导致 @typescript-eslint
 * 加载失败时，错误信息可能同时命中 `Failed to load parser` 与 `does not support TS`。
 * 这里**故意**让 CONFIG_BREAKAGE_PATTERNS 优先（宁可把工具链兼容误判为配置错误而 FAIL，
 * 也绝不把配置破坏误判为兼容异常而 SKIPPED 放行）：此类场景走 FAIL 立刻阻断、逼团队修好
 * 工具链，而不是用容忍期 SKIPPED 拖延。因此 FE-DEBT-1 容忍期实际只覆盖「明确的
 * typescript-eslint 不支持当前 TS」这类无配置/模块错误的纯兼容异常。
 */
export const TOOLCHAIN_INCOMPAT_PATTERNS = [
  /does not support TS/i,
  /not officially supported/i,
  /Oops! Something went wrong[\s\S]{0,400}typescript-eslint/i,
  /Error: .*parser/i,
];
export const CONFIG_BREAKAGE_PATTERNS = [
  /eslint\.config|tsconfig(?:\.json)?/i,
  /Invalid options|Invalid configuration|Cannot find module|Failed to load (?:parser|plugin|config)|Configuration for rule|couldn't find the config|could not find the config/i,
];

export function classifyEslintFailure(raw, tsVersion = 'unknown') {
  // B-2：配置破坏优先（fail-closed），重叠时绝不放行 SKIPPED
  const text = String(raw || '');
  const configHit = CONFIG_BREAKAGE_PATTERNS.find((p) => p.test(text))?.source || null;
  if (configHit) {
    return { skip: false, reason: 'config_error', pattern: configHit, tsVersion };
  }
  const compatHit = TOOLCHAIN_INCOMPAT_PATTERNS.find((p) => p.test(text))?.source || null;
  if (compatHit) {
    return { skip: true, reason: 'toolchain_incompat', pattern: compatHit, tsVersion };
  }
  return { skip: false, reason: 'other_error', pattern: null, tsVersion };
}

/** 全量 TSC 决策：到期前 REPORT_ONLY（非阻断）；到期后仍有历史错误则 BLOCKED。 */
export function fullTscDecision(count, debt) {
  const blocked = count > 0 && debt.state === 'OVERDUE';
  return { blocked, state: blocked ? 'BLOCKED' : 'REPORT_ONLY' };
}

export function parseGitFiles(output) {
  const files = [];
  for (const raw of output.split(/\r?\n/)) {
    const p = raw.trim().replace(/\\/g, '/');
    if (!p.startsWith('Web/')) continue;
    const rel = p.slice(4);
    if (/^src\/.+\.(ts|tsx|vue)$/.test(rel)) files.push(rel);
  }
  return [...new Set(files)];
}

/** 按 --base <ref> 取已提交改动文件；ref 不存在 / merge-base 失败 / root commit 无父均显式抛错。 */
export function gitBaseChangedFiles(baseRef, repoRoot) {
  const rev = runCmd(repoRoot, 'git', ['-C', repoRoot, 'rev-parse', '--verify', '--quiet', `${baseRef}^{commit}`]);
  if (rev.code !== 0) {
    const commitCount = runCmd(repoRoot, 'git', ['-C', repoRoot, 'rev-list', '--count', 'HEAD']).output.trim();
    const hint = commitCount === '1'
      ? 'root commit 无父提交：无法计算 HEAD~1 的 base diff；请传入有效基线 ref（不得静默跳过或回退全工作区）'
      : `无法解析基线 ref ${baseRef}（检查 fetch-depth: 0 及 PR 事件是否已 fetch 基线分支）`;
    throw new Error(`[frontend-gate] --base 无效：${hint}`);
  }
  const mergeBase = runCmd(repoRoot, 'git', ['-C', repoRoot, 'merge-base', baseRef, 'HEAD']);
  if (mergeBase.code !== 0) {
    throw new Error(`[frontend-gate] 无法计算 ${baseRef} 与 HEAD 的 merge-base：${mergeBase.output.trim()}；拒绝静默回退`);
  }
  const diff = runCmd(repoRoot, 'git', ['-C', repoRoot, 'diff', '--name-only', `${mergeBase.output.trim()}...HEAD`]);
  if (diff.code !== 0) throw new Error(`[frontend-gate] 无法计算 --base ${baseRef} 的改动文件：${diff.output.trim()}`);
  return parseGitFiles(diff.output);
}
