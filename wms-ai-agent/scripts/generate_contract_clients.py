"""契约真源 → 前端常量与接口总览生成/漂移校验。

第 49 轮：支持 --check（CI 门禁），改 api-contract.json 未执行 sync 即失败。
第 55 轮（P0-1）：审批状态机以 app/audit/state.py 为唯一真源，本脚本同步派生
api-contract.json 的 auditStateMachine、前端 AUDIT_STATE_MACHINE 常量与接口总览章节，
并断言所有非法迁移（含禁止 FAILED → retry → APPROVED）。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
AGENT_ROOT = ROOT / "wms-ai-agent"
STATE_SOURCE = AGENT_ROOT / "app" / "audit" / "state.py"
CONTRACT = AGENT_ROOT / "config" / "api-contract.json"
OUTPUT = ROOT / "Web" / "src" / "api" / "wms" / "contract.generated.ts"
DOC_OUTPUT = AGENT_ROOT / "docs" / "接口总览.md"
DOCGEN_BUILDER = AGENT_ROOT / "scripts" / "docgen" / "build_doc.py"


def load_state_machine() -> Any:
    """直接加载 app/audit/state.py 模块，不复制、不重写迁移表。"""
    spec = importlib.util.spec_from_file_location("_wms_audit_state_truth", STATE_SOURCE)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载状态机真源：{STATE_SOURCE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_audit_state_machine_contract() -> dict[str, Any]:
    """从 app/audit/state.py 派生契约段（所有迁移逐字取自 ALLOWED_TRANSITIONS）。"""
    sm = load_state_machine()
    transitions = {str(k): dict(v) for k, v in sm.ALLOWED_TRANSITIONS.items()}
    states = sorted(transitions)
    terminal = sorted(k for k in states if not transitions[k])
    known_actions = sorted({action for row in transitions.values() for action in row})
    forbidden = [
        {"from": st, "action": action, "reason": "ALLOWED_TRANSITIONS 未授权该迁移"}
        for st in states
        for action in known_actions
        if action not in transitions[st]
    ]
    return {
        "sourceOfTruth": "app/audit/state.py",
        "states": states,
        "actions": known_actions,
        "transitions": transitions,
        "terminalStates": terminal,
        "failedRetryTarget": transitions.get(sm.FAILED, {}).get("retry"),
        "failedRetryRequiresManualReapproval": True,
        "explicitlyForbidden": [
            {
                "from": sm.FAILED,
                "action": "retry",
                "target": sm.APPROVED,
                "reason": "失败重试必须先回 PENDING 重新人工审批，禁止自动执行或沿用首次批准",
            }
        ],
        "forbiddenTransitionCount": len(forbidden),
    }


def assert_illegal_transitions(state_machine: dict[str, Any]) -> list[str]:
    """CI 断言：所有非法迁移必然抛 AuditConflict，且 FAILED.retry 必回 PENDING。"""
    sm = load_state_machine()
    failures: list[str] = []
    if state_machine.get("failedRetryTarget") != sm.PENDING:
        failures.append(
            f"FAILED.retry 必须回 {sm.PENDING!r}，实际 {state_machine.get('failedRetryTarget')!r}"
        )
    if state_machine.get("transitions", {}).get(sm.FAILED, {}).get("retry") != sm.PENDING:
        failures.append("auditStateMachine.transitions 与 app/audit/state.py::ALLOWED_TRANSITIONS 漂移")
    for status, actions in state_machine.get("transitions", {}).items():
        for action, expected in actions.items():
            try:
                actual = sm.transition(status, action)
            except Exception as exc:  # noqa: BLE001
                failures.append(f"合法迁移 {status}/{action} 被 state.py 拒绝：{exc}")
                continue
            if actual != expected:
                failures.append(f"迁移 {status}/{action} 目标漂移：契约={expected!r} 源码={actual!r}")
    for status in state_machine.get("states", []):
        for action in state_machine.get("actions", []):
            if action in state_machine.get("transitions", {}).get(status, {}):
                continue
            try:
                actual = sm.transition(status, action)
            except sm.AuditConflict:
                continue
            except Exception as exc:  # noqa: BLE001
                failures.append(f"非法迁移 {status}/{action} 抛出非 AuditConflict：{exc}")
                continue
            failures.append(f"非法迁移 {status}/{action} 未被拒绝，返回 {actual!r}")
    return failures


def ts_value(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_endpoint_block(name: str, endpoints: dict[str, dict]) -> str:
    lines = [f"export const {name} = {{"]
    for key, ep in endpoints.items():
        lines.append(
            "  "
            + ts_value(key)
            + ": { path: "
            + ts_value(str(ep.get("path", "")))
            + ", method: "
            + ts_value(str(ep.get("method", "GET")))
            + ", auth: "
            + ts_value(str(ep.get("auth", "none")))
            + ", risk: "
            + ts_value(str(ep.get("risk", "read")))
            + " } as const,"
        )
    lines.append("} as const;")
    return "\n".join(lines)


def generate_markdown(data: dict[str, Any]) -> str:
    ai = data["services"]["ai"]["endpoints"]
    wms = data["services"]["wms"]["endpoints"]
    mappings = data.get("executionMappings") or {}

    lines = [
        "# WMS AI 产品接口总览",
        "",
        "> **本文件由 `wms-ai-agent/config/api-contract.json` 自动生成，请勿手改。**",
        "> 唯一真源是 `config/api-contract.json`；前端 `Web/src/api/wms/contract.generated.ts` 由脚本生成，",
        "> 后端 `ExecutionConfig` 通过 `contract_ref` 读取。改接口只改契约 JSON，然后执行：",
        "> `pnpm run sync-api-contract`（或 `python wms-ai-agent/scripts/generate_contract_clients.py`）。",
        "",
        f"- 契约版本：{data.get('schemaVersion', '')}",
        f"- 更新时间：{data.get('updatedAt', '')}",
        "- AI 服务默认端口：8100（可由 `VITE_AI_API_URL` 覆盖）",
        "- WMS 后端：开发态通过 `/api` 代理到 `VITE_API_URL`，生产同源部署",
        "- `/ocr/reconcile` 的 `ok` 与 `business_ok` 均表示三单业务核对通过，不表示 OCR 引擎调用成功；引擎状态请读 `/ocr/status`。",
        "",
        "## 一、接口修改规则",
        "",
        "1. 在 `config/api-contract.json` 改 `services.ai.endpoints` 或 `services.wms.endpoints`。",
        "2. 执行 `pnpm run sync-api-contract` 重新生成前端常量。",
        "3. 前端代码只允许使用 `AI_ENDPOINTS.xxx.path` / `WMS_ENDPOINTS['xxx'].path` / `bindPath()`；",
        "   页面里禁止再出现新的 `/api/` 或 `/suggestions/...` 字面量。",
        "4. 后端执行器配置只允许写 `contract_ref: <端点key>`，路径不得重复出现在 `execution*.yaml`。",
        "5. 生产灰度新增接口必须先在此登记 auth / risk / caller / 幂等口径。",
        "",
        "## 二、AI 服务接口（8100）",
        "",
        "| Key | Method | Path | Auth | Risk | Caller |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for key, ep in ai.items():
        callers = "、".join(ep.get("caller") or []) or "-"
        lines.append(
            f"| `{key}` | {ep.get('method', '')} | `{ep.get('path', '')}` | "
            f"{ep.get('auth', '')} | {ep.get('risk', '')} | {callers} |"
        )

    lines.extend(
        [
            "",
            "## 三、WMS 业务接口（5005 / 同源代理）",
            "",
            "前端业务页面调用持有 Admin.NET 登录 token（`Authorization: Bearer ...`）；",
            "AI 服务 api 模式真实写库使用服务账号令牌 `WMS_API_TOKEN` + 审批留痕（单账号现场口径，不做用户级权限校验）；鉴权失败可能是 HTTP 200 + `body.code != 200`，前端必须校验 `body.code`。",
            "",
            "| Key | Method | Path | Auth | Risk | Caller |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for key, ep in wms.items():
        callers = "、".join(ep.get("caller") or []) or "-"
        lines.append(
            f"| `{key}` | {ep.get('method', '')} | `{ep.get('path', '')}` | "
            f"{ep.get('auth', '')} | {ep.get('risk', '')} | {callers} |"
        )

    lines.extend(
        [
            "",
            "## 四、AI 建议类型 → 真实写入映射",
            "",
            "| 建议类型 | 写入方式 | 目标契约端点 | 幂等口径 |",
            "| --- | --- | --- | --- |",
        ]
    )
    for suggestion_type, mapping in mappings.items():
        target = mapping.get("wmsEndpoint", "-")
        extra = mapping.get("issueEndpoint")
        if extra:
            target = f"{target} + {extra}"
        lookups = mapping.get("lookupEndpoints") or []
        if lookups:
            target += "（前置查询：" + "、".join(lookups) + "）"
        lines.append(
            f"| `{suggestion_type}` | {mapping.get('businessWrite', '-')} | "
            f"`{target}` | {mapping.get('idempotency', '-')} |"
        )

    lines.extend(
        [
            "",
            "## 五、执行幂等口径与注意事项",
            "",
            "> 本节由 `scripts/generate_contract_clients.py` 直接从 `config/api-contract.json::executionIdempotency` 派生，禁止手改。",
            "",
            "### 5.1 执行幂等口径",
            "",
        ]
    )
    idemp = data.get("executionIdempotency") or {}
    lines.append(f"- `supported`: `{str(bool(idemp.get('supported'))).lower()}`")
    lines.append(f"- `scope`: {json.dumps(idemp.get('scope') or [], ensure_ascii=False)}（**仅覆盖该端点，不代表全端点统一幂等**）")
    if idemp.get("strategy"):
        lines.append(f"- 策略：{idemp['strategy']}")
    if idemp.get("aiSideGuard"):
        lines.append(f"- AI 侧护栏：{idemp['aiSideGuard']}")
    for item in idemp.get("unsupportedScopes") or []:
        lines.append(f"- 不覆盖 `{item.get('scope', '-')}`：{item.get('reason', '-')}")
    lines.extend(["", "### 5.2 注意事项", ""])
    for note in data.get("notes") or []:
        lines.append(f"- {note}")
    lines.extend(
        [
            "",
            "## 六、审批状态机（唯一真源 `app/audit/state.py`）",
            "",
            "> 本节由 `scripts/generate_contract_clients.py` 直接从 `app/audit/state.py::ALLOWED_TRANSITIONS` 派生，",
            "> 禁止手改。`FAILED` 后 `retry` 必须回到 `pending` 重新人工审批，",
            "> **禁止 `failed → retry → approved` 与自动执行**。",
            "",
            "| 当前状态 | 动作 | 目标状态 |",
            "| --- | --- | --- |",
        ]
    )
    sm = data.get("auditStateMachine") or build_audit_state_machine_contract()
    for status, actions in sm["transitions"].items():
        for action, target in actions.items():
            lines.append(f"| `{status}` | `{action}` | `{target}` |")
    lines.extend(
        [
            "",
            f"- 终态（不可再迁移）：{', '.join('`' + s + '`' for s in sm['terminalStates'])}",
            "- 显式禁止：`failed` + `retry` → `approved`（首次批准不永久有效，失败后必须重新人工审批）",
            "- CI 门禁：`python wms-ai-agent/scripts/generate_contract_clients.py --check` 断言全部合法与非法迁移",
            "",
        ]
    )
    return "\n".join(lines)


def build_outputs(data: dict[str, Any]) -> tuple[str, str]:
    """返回 (contract.generated.ts, 接口总览.md) 的应然内容，不写盘。"""
    ai = data["services"]["ai"]["endpoints"]
    wms = data["services"]["wms"]["endpoints"]

    header = [
        "// ============================================================================",
        "// 本文件由 wms-ai-agent/scripts/generate_contract_clients.py 自动生成，请勿手改。",
        "// 唯一真源：wms-ai-agent/config/api-contract.json",
        f"// 契约版本：{data.get('schemaVersion', '')} / 更新于 {data.get('updatedAt', '')}",
        "// 改接口只改 api-contract.json，然后执行 pnpm run sync-api-contract。",
        "// ============================================================================",
        "",
        "export type ApiEndpoint = { path: string; method: string; auth: string; risk: string };",
        "",
        render_endpoint_block("AI_ENDPOINTS", ai),
        "",
        render_endpoint_block("WMS_ENDPOINTS", wms),
        "",
        "/** createCrudApi 使用的 6 个标准端点分组，避免每个基础资料模块重复写路径 */",
        "export const WMS_CRUD_GROUPS = {",
    ]
    crud_bases: dict[str, dict[str, str]] = {}
    for key, ep in wms.items():
        base = ep.get("crudBase")
        operation = ep.get("operation")
        if base and operation:
            crud_bases.setdefault(base, {})[operation] = f"WMS_ENDPOINTS[{ts_value(key)}]"
    for base, ops in sorted(crud_bases.items()):
        fields = ", ".join(
            f"{op}: {ops[op]}" for op in ("page", "detail", "list", "add", "update", "delete") if op in ops
        )
        header.append("  " + ts_value(base) + ": { " + fields + " } as const,")
    header.extend(
        [
            "} as const;",
            "",
            "export const API_CONTRACT_VERSION = " + ts_value(str(data.get("schemaVersion", ""))) + ";",
            "",
            "/** 审批状态机唯一真源：wms-ai-agent/app/audit/state.py（由契约生成器同步，禁止手改） */",
            "export const AUDIT_STATE_MACHINE = " + ts_value(data.get("auditStateMachine") or build_audit_state_machine_contract()) + " as const;",
            "",
            "/** 禁止 FAILED → retry → approved：失败重试必须先回 PENDING 重新人工审批 */",
            "export function isAllowedAuditTransition(status: string, action: string): boolean {",
            "  const rows = (AUDIT_STATE_MACHINE.transitions as Record<string, Record<string, string>>)[status];",
            "  return Boolean(rows && action in rows);",
            "}",
            "",
            "/** 把 /suggestions/{suggestion_id} 这类路径模板替换为真实值 */",
            "export function bindPath(",
            "  template: string,",
            "  params: Record<string, string | number> = {}",
            "): string {",
            "  return template.replace(/\\{([A-Za-z_][A-Za-z0-9_]*)\\}/g, (_all, key: string) => {",
            "    const value = params[key];",
            "    return value === undefined || value === null ? `{${key}}` : String(value);",
            "  });",
            "}",
            "",
        ]
    )
    return "\n".join(header), generate_markdown(data)


FORBIDDEN_STATE_PHRASES = (
    'FAILED: {"retry": APPROVED',
    "failed → retry → approved",
    "failed→retry→approved",
)


NEGATION_OR_HISTORY_MARKERS = (
    "禁止", "不得", "废弃", "已修", "非当前", "取代", "不再", "历史", "已更正", "不成立",
)


def check_state_machine_doc_drift() -> list[str]:
    """活动文档与文档生成器不得再出现肯定式 FAILED → retry → approved 漂移口径。

    代码块形式 `FAILED: {"retry": APPROVED` 一律禁止；中文表述若明确带「禁止/历史/已修」
    等否定或历史标记，属于合规的禁止声明或历史核对记录。
    """
    failures: list[str] = []
    targets = [DOCGEN_BUILDER, OUTPUT, DOC_OUTPUT] + sorted((AGENT_ROOT / "docs").glob("*.md"))
    for path in targets:
        if not path.is_file():
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            for phrase in FORBIDDEN_STATE_PHRASES:
                if phrase not in line:
                    continue
                if phrase == 'FAILED: {"retry": APPROVED' or not any(
                    marker in line for marker in NEGATION_OR_HISTORY_MARKERS
                ):
                    failures.append(
                        f"状态机口径漂移：{path.relative_to(ROOT)}:{lineno} 含肯定式 {phrase!r}"
                    )
    return failures


def sync_contract_state_machine(data: dict[str, Any]) -> dict[str, Any]:
    """把 state.py 派生的 auditStateMachine 段局部写回 api-contract.json，保持其余字节不变。"""
    import re

    expected = build_audit_state_machine_contract()
    data["auditStateMachine"] = expected
    raw = CONTRACT.read_text(encoding="utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    body = json.dumps(expected, ensure_ascii=False, indent=2)
    block = newline.join("  " + line for line in body.splitlines())
    pattern = re.compile(r'^  "auditStateMachine":\s*\{[\s\S]*?^  \},?\r?\n', re.MULTILINE)
    replacement = f'  "auditStateMachine": {block},{newline}'
    updated, count = pattern.subn(lambda _m: replacement, raw)
    if count > 1:
        # 历史重复插入的顶层同键块一次性去重，仅保留唯一真源块
        first = True

        def _dedup(_m: re.Match[str]) -> str:
            nonlocal first
            if first:
                first = False
                return replacement
            return ""

        updated = pattern.sub(_dedup, raw)
    elif count == 0:
        anchor = '  "notes": ['
        if anchor not in raw:
            raise RuntimeError("api-contract.json 缺少 notes 锚点，无法写入 auditStateMachine")
        updated = raw.replace(anchor, replacement + anchor, 1)
    if updated != raw:
        CONTRACT.write_text(updated, encoding="utf-8", newline="")
    return expected


def _duplicate_json_keys(raw: str) -> list[str]:
    """解析 JSON 文本并收集任意层级重复键（生成器重复插入防回潮）。"""
    duplicates: list[str] = []

    def hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for key, _ in pairs:
            counts[key] = counts.get(key, 0) + 1
            if counts[key] == 2:
                duplicates.append(key)
        return dict(pairs)

    try:
        json.loads(raw, object_pairs_hook=hook)
    except ValueError:
        return []
    return duplicates


def check_drift(data: dict[str, Any]) -> int:
    """CI 门禁：契约 JSON 与生成产物必须逐字节一致，且状态机真源与非法迁移全量断言通过。"""
    import re

    failures: list[str] = []
    raw_contract = CONTRACT.read_text(encoding="utf-8")
    sm_blocks = len(re.findall(r'^  "auditStateMachine":', raw_contract, re.MULTILINE))
    if sm_blocks != 1:
        failures.append(
            f"api-contract.json 顶层 auditStateMachine 出现 {sm_blocks} 次（须唯一 1 次），"
            "请执行 python wms-ai-agent/scripts/generate_contract_clients.py 去重"
        )
    dupes = _duplicate_json_keys(raw_contract)
    if dupes:
        failures.append(
            f"api-contract.json 存在重复 JSON 键（任意层级均须唯一）：{dupes}，"
            "请执行 python wms-ai-agent/scripts/generate_contract_clients.py 去重"
        )
    expected_sm = build_audit_state_machine_contract()
    if data.get("auditStateMachine") != expected_sm:
        failures.append(
            "api-contract.json 的 auditStateMachine 与 app/audit/state.py 漂移；"
            "请执行 python wms-ai-agent/scripts/generate_contract_clients.py"
        )
    else:
        failures.extend(assert_illegal_transitions(expected_sm))
    failures.extend(check_state_machine_doc_drift())
    expected_ts, expected_doc = build_outputs(data)
    for label, path, expected in (
        ("前端常量", OUTPUT, expected_ts),
        ("接口总览", DOC_OUTPUT, expected_doc),
    ):
        if not path.is_file():
            failures.append(f"{label}缺失：{path}")
        elif path.read_text(encoding="utf-8") != expected:
            failures.append(
                f"{label}与 api-contract.json 漂移：{path}；"
                "请执行 pnpm run sync-api-contract（或 python wms-ai-agent/scripts/generate_contract_clients.py）"
            )
    if failures:
        for item in failures:
            print(f"[contract-drift] FAIL: {item}", file=sys.stderr)
        return 1
    print(
        "[contract-drift] PASS: api-contract.json 与前端常量、接口总览一致；"
        f"状态机唯一真源 app/audit/state.py，{expected_sm['forbiddenTransitionCount']} 项非法迁移全部阻断"
    )
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="只校验契约漂移，不写盘（CI 门禁）")
    args = ap.parse_args()
    data = json.loads(CONTRACT.read_text(encoding="utf-8"))
    if args.check:
        raise SystemExit(check_drift(data))
    sync_contract_state_machine(data)
    expected_ts, expected_doc = build_outputs(data)
    OUTPUT.write_text(expected_ts, encoding="utf-8")
    DOC_OUTPUT.write_text(expected_doc, encoding="utf-8")
    ai = data["services"]["ai"]["endpoints"]
    wms = data["services"]["wms"]["endpoints"]
    print(f"generated {OUTPUT} ({len(ai)} AI endpoints, {len(wms)} WMS endpoints)")
    print(f"generated {DOC_OUTPUT}")


if __name__ == "__main__":
    main()
