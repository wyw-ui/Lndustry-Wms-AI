""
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
    assert config.api_endpoint("suggest_replenishment") == "/api/wmsAiExecution/order"
    assert "refreshTotal" not in config.api_endpoint("suggest_replenishment")
    assert config.api_endpoint("suggest_waves") == "/api/wmsWave/addWave"
    assert config.api_precheck("suggest_replenishment")["url"] == "/api/wmsInventory/page"


def test_generated_client_contains_all_contract_paths() -> None:
    generated = (WEB_API / "contract.generated.ts").read_text(encoding="utf-8")
    contract = json.loads((BASE_DIR / "config" / "api-contract.json").read_text(encoding="utf-8"))
    for service in ("ai", "wms"):
        for endpoint in contract["services"][service]["endpoints"].values():
            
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
    
    literals = re.findall(r"request\.(?:get|post)\(\s*['\"`]([^'\"`]+)", index_ts)
    assert all("${WMS_ENDPOINTS[" in item for item in literals)


def test_interface_overview_doc_exists() -> None:
    doc = BASE_DIR / "docs" / "接口总览.md"
    assert doc.exists()
    text = doc.read_text(encoding="utf-8")
    assert "api-contract.json" in text
    assert "/api/wmsWave/addWave" in text
    assert "AI 建议类型 → 真实写入映射" in text


def test_execution_idempotency_is_landed_for_work_order_scope() -> None:
    """契约 1.0.6：执行工单写入已落地 header + 按建议读回，非幂等端点明确排除。"""
    contract = load_api_contract()
    item = contract.get("executionIdempotency")
    assert item is not None
    assert item["supported"] is True
    assert "wmsAiExecution.create" in item["scope"]
    assert "Idempotency-Key" in item["strategy"]
    assert item["acceptanceCriteria"]
    assert len(item["requiredWhenSupported"]) >= 2
    assert "wmsAiExecution.bySuggestion" in contract["services"]["wms"]["endpoints"]
    assert any(
        x["scope"] == "wmsInventory.refreshTotal" for x in item["unsupportedScopes"]
    )


def test_execution_config_exposes_idempotency_lookup_only_for_work_order() -> None:
    config = ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.yaml", "api")
    create = config.api_idempotency_config("forecast_demand")
    assert create["enabled"] is True
    assert create["lookup"]["path"] == "/api/wmsAiExecution/bySuggestion"
    # suggest_replenishment 已改走 wmsAiExecution.create，具备统一幂等；
    # refreshTotal 被代码黑名单禁止，不得出现在任何执行映射中。
    replenishment = config.api_idempotency_config("suggest_replenishment")
    assert replenishment["enabled"] is True
    assert "refreshTotal" not in str(replenishment)
    assert "wmsInventory.refreshTotal" not in str(config.api_endpoint("suggest_replenishment"))
