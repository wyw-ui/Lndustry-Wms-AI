"""统一接口契约：单一真源 + 代码引用约束。"""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.audit.config import ExecutionConfig, load_api_contract
from app.config import BASE_DIR

ROOT = BASE_DIR.parent
WEB_API = ROOT / "Web" / "src" / "api" / "wms"


def test_contract_is_machine_readable_single_source() -> None:
    contract = load_api_contract()
    assert contract["sourceOfTruth"] is True
    assert contract["schemaVersion"]
    assert contract["services"]["ai"]["endpoints"]["chat"]["path"] == "/chat"
    assert "wmsWave.addWave" in contract["services"]["wms"]["endpoints"]
    assert "wmsAiExecution.create" in contract["services"]["wms"]["endpoints"]


def test_execution_config_resolves_contract_ref() -> None:
    config = ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.yaml", "api")
    assert config.api_endpoint("suggest_replenishment") == "/api/wmsInventory/refreshTotal"
    assert config.api_endpoint("suggest_waves") == "/api/wmsWave/addWave"
    assert config.api_precheck("suggest_replenishment")["url"] == "/api/wmsInventory/page"


def test_generated_client_contains_all_contract_paths() -> None:
    generated = (WEB_API / "contract.generated.ts").read_text(encoding="utf-8")
    contract = json.loads((BASE_DIR / "config" / "api-contract.json").read_text(encoding="utf-8"))
    for service in ("ai", "wms"):
        for endpoint in contract["services"][service]["endpoints"].values():
            # 生成格式是 path: "..."，直接验证路径字符串出现即可
            assert endpoint["path"] in generated


def test_frontend_ai_layer_has_no_hardcoded_ai_paths() -> None:
    ai_ts = (WEB_API / "ai.ts").read_text(encoding="utf-8")
    assert "AI_ENDPOINTS" in ai_ts
    assert "bindPath" in ai_ts
    assert not re.search(r"aiHttp\.(get|post)\(\s*['\"`]/", ai_ts)


def test_frontend_wms_layer_references_generated_contract() -> None:
    index_ts = (WEB_API / "index.ts").read_text(encoding="utf-8")
    assert "contract.generated" in index_ts
    assert index_ts.count("WMS_ENDPOINTS[") > 100
    # 仅允许编码规则那条带 query 的模板字符串，不允许其它 /api/ 字面量
    literals = re.findall(r"request\.(?:get|post)\(\s*['\"`]([^'\"`]+)", index_ts)
    assert all("${WMS_ENDPOINTS[" in item for item in literals)


def test_interface_overview_doc_exists() -> None:
    doc = BASE_DIR / "docs" / "接口总览.md"
    assert doc.exists()
    text = doc.read_text(encoding="utf-8")
    assert "api-contract.json" in text
    assert "/api/wmsWave/addWave" in text
    assert "AI 建议类型 → 真实写入映射" in text
