"""从 config/api-contract.json 生成前端可引用的 TypeScript 常量。

契约是唯一真源；前端代码只引用 contract.generated.ts 中的 path/method，
禁止再在 ai.ts / index.ts / 页面里散落新的 /api/ 路径字面量。

用法：
    python wms-ai-agent/scripts/generate_contract_clients.py
    # 或在 Web 目录：pnpm run sync-api-contract
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "wms-ai-agent" / "config" / "api-contract.json"
OUTPUT = ROOT / "Web" / "src" / "api" / "wms" / "contract.generated.ts"
DOC_OUTPUT = ROOT / "wms-ai-agent" / "docs" / "接口总览.md"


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
            "调用方均持有 Admin.NET 登录 token（`Authorization: Bearer ...`）；",
            "鉴权失败可能是 HTTP 200 + `body.code != 200`，前端必须校验 `body.code`。",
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

    lines.extend(["", "## 五、注意事项", ""])
    for note in data.get("notes") or []:
        lines.append(f"- {note}")
    lines.extend(
        [
            "- 旧的 `docs/回写接口规范.md` 已废弃，仅作为历史调查记录，不再作为接口依据。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    data = json.loads(CONTRACT.read_text(encoding="utf-8"))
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
        ]
    )
    header.extend(
        [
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
    OUTPUT.write_text("\n".join(header), encoding="utf-8")
    DOC_OUTPUT.write_text(generate_markdown(data), encoding="utf-8")
    print(f"generated {OUTPUT} ({len(ai)} AI endpoints, {len(wms)} WMS endpoints)")
    print(f"generated {DOC_OUTPUT}")


if __name__ == "__main__":
    main()
