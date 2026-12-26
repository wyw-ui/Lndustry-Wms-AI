#!/usr/bin/env node
/**
 * 第 50 轮：decision_usable / unpredicted / model_assumptions / auto_vs_best_alternative
 * 「数据契约 → 纯函数护栏 → UI 强制降级」渲染 smoke 测试。
 *
 * 与 smoke-blocking-excluded.mjs 同口径：@vue/compiler-sfc 提取模板最小节点并真实 render，
 * 断言警示文案确实渲染，不依赖 LLM 文本或文档承诺。
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { AUTH_SCOPE_NOTICE, AUDIT_ONLY_EXECUTED_LABEL, AUDIT_ONLY_NOTICE, deriveDecisionGuard } from '../src/utils/decisionGuard.ts';

const require = createRequire(import.meta.url);
const Vue = require('vue');
const { parse, compileTemplate } = require('@vue/compiler-sfc');
const WEB_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const vueSrc = fs.readFileSync(path.join(WEB_ROOT, 'src/views/wms/aiCopilot/index.vue'), 'utf8');

// 1) 静态链路：真实 tool_calls → deriveDecisionGuard → 模板消费
assert.match(vueSrc, /deriveDecisionGuard\(aiMsg\.toolCalls\)/, 'index.vue 未派生决策护栏');
assert.match(vueSrc, /m\.decisionGuard/, '模板未消费 m.decisionGuard');

// 2) 纯函数行为：决策护栏必须来自结构化字段，不依赖 LLM 文本
const toolCalls = [
  {
    tool: 'forecast_demand',
    ok: true,
    result: {
      data: [
        { sku_code: 'AI-MOTOR-01', forecast_qty: '93.48', decision_usable: false, confidence: 'low', degraded: true },
        { sku_code: 'AI-GEAR-01', forecast_qty: null, decision_usable: false, unpredicted: true },
      ],
      meta: { forecast_quality: { degraded: true, wmape_pct: 18.7 } },
    },
  },
  {
    tool: 'simulation.run',
    ok: true,
    result: {
      data: {
        model_assumptions: {
          no_lift: true,
          multi_layer_mapf: false,
          disclaimer: '仿真未建模提升机换层与站台排队，7.3 分钟为相对坐标估算，不得作为现场完工时间承诺。',
        },
      },
    },
  },
  {
    tool: 'suggest_waves',
    ok: true,
    result: {
      data: [],
      meta: {
        auto_vs_best_alternative: {
          comparable: true,
          auto_is_best: false,
          selected_strategy: 'SKU',
          auto_score: 17.75,
          best_score: 16.68,
          auto_vs_best_alternative_delta_pct: 6.4,
          candidates_evaluated: ['AUTO', 'SKU', 'PRIORITY'],
          excluded_candidates: [{ strategy: 'CATEGORY', reason: '合成压测 150/300 单显著劣化',
            exclusion_basis: 'synthetic_stress_test', confidence: 'low', exclusion_provisional: true }],
          weight_calibrated: false,
          weights: {
            max_urgent_count: 4,
            uncovered_weight_mode: 'total_urgent',
            weight_floor_applied: false,
            large_batch_veto_risk: false,
          },
        },
        objective_weights: {
          max_urgent_count: 4,
          uncovered_weight_mode: 'total_urgent',
          weight_floor_applied: false,
          large_batch_veto_risk: false,
        },
        score_comparison: {
          savings_demotion: { demoted: true, threshold_pct: 10, min_consecutive_batches: 2 },
        },
      },
    },
  },
  {
    tool: 'suggest_reslot',
    ok: true,
    result: {
      data: {
        suggestions: [],
        data_quality: {
          deprecated: true,
          deprecated_fields: ['confidence', 'recommendation_confidence'],
          input_quality_confidence: 1.0,
          interpretation_warning: 'input_quality_confidence 不是推荐正确率；0 建议 + 1.00 仅表示输入数据完整但样本不足/无满足规则的建议，须现场逐条验收。',
        },
      },
    },
  },
];
const guard = deriveDecisionGuard(toolCalls);
assert.equal(guard.forecastUnusableCount, 2);
assert.equal(guard.unpredictedCount, 1);
assert.match(guard.degradationNotice, /decision_usable=false/);
assert.match(guard.degradationNotice, /unpredicted=true/);
assert.match(guard.degradationNotice, /WMAPE 18\.7%/);
// 第 51 轮 §3.2 / 第 57 轮 P1-C：interval_display_policy=hide_when_decision_unusable
assert.match(guard.intervalNotice, /预测区间已默认隐藏/);
assert.match(guard.intervalNotice, /不作为补货依据/);
assert.match(guard.intervalNotice, /劣于零宽参照/);
assert.match(guard.globalDecisionNotice, /全局决策可用性=false/);
// 第 57 轮 P1-G：旧字段 deprecated + 0 建议 + 1.00 强提示
assert.match(guard.reslotNotice, /不是推荐正确率/);
assert.match(guard.reslotNotice, /deprecated=true/);
assert.match(guard.assumptionNotice, /不得作为现场完工时间承诺/);
assert.match(guard.autoNotice, /在线选择 SKU/);
// 第 51 轮 §3.1：auto_is_best=false 与 weight_calibrated=false 必须同时展示
assert.match(guard.autoNotice, /auto_is_best=false/);
assert.match(guard.autoNotice, /weight_calibrated=false/);
assert.match(guard.autoNotice, /未评估 CATEGORY/);
assert.match(guard.autoNotice, /exclusion_provisional=true/);
assert.match(guard.autoNotice, /现场 ≥8 周真实回测复核/);
// 第 56 轮 P1-1/P1-2/P1-4：权重口径、SAVINGS 仅诊断与合成数据边界
assert.match(guard.autoNotice, /max_urgent_count=4/);
assert.match(guard.autoNotice, /uncovered_weight_mode=total_urgent/);
assert.match(guard.autoNotice, /weight_floor_applied=false/);
assert.match(guard.autoNotice, /禁止跨批直接比 score/);
assert.match(guard.savingsNotice, /实验\/仅诊断/);
assert.match(guard.savingsNotice, /业务签字/);
assert.match(guard.savingsNotice, /合成降级非永久结论/);
assert.match(guard.savingsNotice, /basis=synthetic_stress_test/);
assert.equal(guard.syntheticNotice, '合成数据只证明框架弹性，不是客户精度承诺');
assert.deepEqual(deriveDecisionGuard([]), {
  forecastUnusableCount: 0, unpredictedCount: 0, forecastQuality: null,
  modelAssumptions: null, autoComparison: null,
  degradationNotice: null, intervalNotice: null, assumptionNotice: null, autoNotice: null,
  objectiveWeights: null, syntheticNotice: null, savingsNotice: null,
  reslotNotice: null, globalDecisionNotice: null,
  asrsBlockingNotice: null, authScopeNotice: AUTH_SCOPE_NOTICE,
});
// 第 59 轮 P0-A/P0-C：单账号身份自述不可验证 + ASRS 未标定红色阻断
assert.match(AUTH_SCOPE_NOTICE, /身份不可验证/);
assert.match(AUTH_SCOPE_NOTICE, /approval_identity_trust=unverified_claimed_only/);
assert.match(AUTH_SCOPE_NOTICE, /M-1 恒 BLOCKED/);
const asrsGuard = deriveDecisionGuard([{
  tool: 'suggest_locations', ok: true,
  result: { data: [], meta: { blocking: true, suggestion_center_whitelisted: false,
    auto_approve_allowed: false, reason_code: 'asrs_distance_uncalibrated' } },
}]);
assert.match(asrsGuard.asrsBlockingNotice, /blocking=true/);
assert.match(asrsGuard.asrsBlockingNotice, /suggestion_center_whitelisted=false/);
assert.match(asrsGuard.asrsBlockingNotice, /auto_approve_allowed=false/);
assert.match(vueSrc, /copilot__auth-scope/);

// 3) 模板 AST 提取 + 真实渲染
const { descriptor, errors } = parse(vueSrc, { filename: 'index.vue' });
assert.equal(errors.length, 0, `SFC 解析错误: ${errors.map((e) => e.message).join('; ')}`);
let targetNode = null;
function walkAst(node) {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { node.forEach(walkAst); return; }
  const source = String((node.loc && node.loc.source) || '');
  if (node.type === 1 && source.includes('v-if="m.decisionGuard &&') &&
      source.includes('copilot__decision-guard-title') &&
      (!targetNode || source.length < targetNode.loc.source.length)) {
    targetNode = node;
  }
  for (const key of ['children', 'content', 'branches']) {
    if (node[key]) walkAst(node[key]);
  }
}
walkAst(descriptor.template.ast);
assert.ok(targetNode, '模板 AST 中未找到 decisionGuard 护栏块（提取失败即失败，禁止假绿）');
const fragment = String(targetNode.loc.source || '');
assert.ok(fragment.length > 100, `提取到的护栏块模板过短（len=${fragment.length}），疑似提取失败`);
const compiled = compileTemplate({
  source: `<div>${fragment}</div>`,
  filename: 'index.vue',
  id: 'decision-guard-smoke',
  compilerOptions: { expressionPlugins: ['typescript'] },
});
assert.equal(compiled.errors.length, 0, `模板编译错误: ${compiled.errors.join('; ')}`);
const renderBody = compiled.code
  .replace(/^import\s*\{([\s\S]*?)\}\s*from\s*["']vue["'];?/m,
    (_m, bindings) => `const {${bindings.replace(/(\w+)\s+as\s+(\w+)/g, '$1: $2')}} = Vue;`)
  .replace(/\bexport\s+function\s+render\b/, 'function render');
const render = new Function('Vue', `${renderBody}\nreturn render;`)(Vue);
const mockCtx = new Proxy({
  m: { pending: false, decisionGuard: guard },
}, {
  get(target, prop) {
    if (prop in target) return target[prop];
    if (prop === '$setup' || prop === '_' || typeof prop === 'symbol') return undefined;
    return () => {};
  },
});
const texts = [];
function walk(node) {
  if (node == null) return;
  if (Array.isArray(node)) { node.forEach(walk); return; }
  if (typeof node === 'object') {
    if (typeof node.children === 'string') texts.push(node.children);
    else if (Array.isArray(node.children)) node.children.forEach(walk);
    if (node.props && String(node.props.class || '').includes('copilot__decision-guard')) {
      texts.push(`__CLASS__:${node.props.class}`);
    }
    if (Array.isArray(node.dynamicChildren)) node.dynamicChildren.forEach(walk);
  } else if (typeof node === 'string' || typeof node === 'number') {
    texts.push(String(node));
  }
}
walk(render(mockCtx, []));
const joined = texts.join('\n');
assert.match(joined, /决策护栏（数据契约强制，不可忽略）/);
assert.match(joined, /不得以点预测作为补货依据/);
assert.match(joined, /预测区间已默认隐藏/);
assert.match(joined, /全局决策可用性=false/);
assert.match(joined, /0 建议 \+ 1\.00/);
assert.match(joined, /不得作为现场完工时间承诺/);
assert.match(joined, /在线选择 SKU/);
assert.match(joined, /auto_is_best=false/);
assert.match(joined, /weight_calibrated=false/);
assert.match(joined, /未评估 CATEGORY/);
assert.match(joined, /max_urgent_count=4/);
assert.match(joined, /SAVINGS 已自动降级为「实验\/仅诊断」/);
assert.match(joined, /合成数据只证明框架弹性，不是客户精度承诺/);
assert.match(joined, /__CLASS__:copilot__decision-guard/);

// 第 59 轮 P0-C：ASRS 未标定红块真实渲染（AST 提取 + 编译 + render，禁止假绿）
let asrsBlockNode = null;
function walkAstForAsrs(node) {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { node.forEach(walkAstForAsrs); return; }
  const source = String((node.loc && node.loc.source) || '');
  if (node.type === 1 && source.includes('m.decisionGuard.asrsBlockingNotice') &&
      source.includes('copilot__blocked-title') &&
      (!asrsBlockNode || source.length < asrsBlockNode.loc.source.length)) {
    asrsBlockNode = node;
  }
  for (const key of ['children', 'content', 'branches']) {
    if (node[key]) walkAstForAsrs(node[key]);
  }
}
walkAstForAsrs(descriptor.template.ast);
assert.ok(asrsBlockNode, '模板 AST 中未找到 ASRS 红色阻断块');
const compiledAsrs = compileTemplate({
  source: `<div>${asrsBlockNode.loc.source}</div>`,
  filename: 'index.vue',
  id: 'asrs-blocked-smoke',
  compilerOptions: { expressionPlugins: ['typescript'] },
});
assert.equal(compiledAsrs.errors.length, 0, `ASRS 阻断块编译错误: ${compiledAsrs.errors.join('; ')}`);
const asrsRenderBody = compiledAsrs.code
  .replace(/^import\s*\{([\s\S]*?)\}\s*from\s*["']vue["'];?/m,
    (_m, bindings) => `const {${bindings.replace(/(\w+)\s+as\s+(\w+)/g, '$1: $2')}} = Vue;`)
  .replace(/\bexport\s+function\s+render\b/, 'function render');
const renderAsrs = new Function('Vue', `${asrsRenderBody}\nreturn render;`)(Vue);
const asrsTexts = [];
function walkAsrs(node) {
  if (node == null) return;
  if (Array.isArray(node)) { node.forEach(walkAsrs); return; }
  if (typeof node === 'object') {
    if (typeof node.children === 'string') asrsTexts.push(node.children);
    else if (Array.isArray(node.children)) node.children.forEach(walkAsrs);
    if (Array.isArray(node.dynamicChildren)) node.dynamicChildren.forEach(walkAsrs);
  } else if (typeof node === 'string' || typeof node === 'number') {
    asrsTexts.push(String(node));
  }
}
walkAsrs(renderAsrs(new Proxy({ m: { pending: false, decisionGuard: asrsGuard } }, {
  get(target, prop) {
    if (prop in target) return target[prop];
    if (prop === '$setup' || prop === '_' || typeof prop === 'symbol') return undefined;
    return () => {};
  },
}), []));
assert.match(asrsTexts.join('\n'), /多层立库未标定\/阻断/);
assert.match(asrsTexts.join('\n'), /blocking=true/);

// 第 61 轮 P1-15：AuditOnlyExecutor 的 executed 不得误读为已写业务库
assert.match(AUDIT_ONLY_EXECUTED_LABEL, /未写库/);
assert.match(AUDIT_ONLY_NOTICE, /未写业务库/);
assert.ok(vueSrc.includes('AUDIT_ONLY_EXECUTED_LABEL'), 'statusLabel 未使用审计执行状态常量');
assert.ok(vueSrc.includes('data-testid="audit-only-notice"'), '审批日志未展示仅审计未写库提示');

console.log('SMOKE_DECISION_GUARD=PASS (契约字段→决策护栏纯函数→UI 强制降级与假设展示)');
