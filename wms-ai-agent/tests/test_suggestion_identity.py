"""业务身份算法单元测试：证明同一业务对象的多次快照必然同身份，
不同业务对象必然不同身份，且中英文异构字段、库位变化不影响判定。"""

from __future__ import annotations

import json

from app.audit.identity import identity_hash, identity_parts, suggestion_identity


def _content(rows: list[dict], **extra):
    body = {"ok": True, "tool": "test", "data": rows, "count": len(rows)}
    body.update(extra)
    return body


def test_same_object_different_snapshots_same_identity():
    """同一物料不同快照：条数、库位、字段完整度、元信息都不同，身份必须相同。"""
    old = _content(
        [
            {
                "物料": "meihao ",
                "最终上架库位": "1-1-1-2",
                "库位状态": "AVAILABLE",
                "应收数量": 10.0,
            }
        ],
        meta={"algorithm_version": "2026-12-11.7", "as_of": "2026-12-09T10:00:00"},
    )
    new = _content(
        [
            {
                "物料": "meihao ",
                "最终上架库位": "1-1-3-1",
                "库位状态": "可用",
                "应收数量": 10.0,
                "sku_id": 870300412358725,
                "inbound_detail_id": 876256749133893,
            }
        ],
        meta={"algorithm_version": "2026-12-11.8", "as_of": "2026-12-11T13:00:00"},
    )
    assert suggestion_identity("wms_recommend_putaway", old) == suggestion_identity(
        "wms_recommend_putaway", new
    )
    assert identity_hash("wms_recommend_putaway", old) == identity_hash(
        "wms_recommend_putaway", new
    )


def test_different_documents_same_material_different_identity():
    """同一物料不同单据是不同业务对象，不能合并。"""
    a = _content([{"type": "入库短收", "doc_no": "AI-RK-001", "sku_code": "M1", "delta_qty": 15}])
    b = _content([{"type": "入库短收", "doc_no": "AI-RK-002", "sku_code": "M1", "delta_qty": 5}])
    assert suggestion_identity("detect_anomalies", a) != suggestion_identity(
        "detect_anomalies", b
    )


def test_different_devices_different_identity():
    """设备维护：5 个不同设备必须是 5 个身份。"""
    devices = ["剁机", "垛机1", "堆垛机2", "AI原始设备01", "AI测试堆垛机"]
    ids = set()
    for d in devices:
        content = _content([{"device_name": d, "risk_level": "低", "days": 108}])
        ids.add(suggestion_identity("predict_maintenance", content))
    assert len(ids) == len(devices)


def test_different_materials_different_identity():
    """入库货位建议：3 个不同物料必须是 3 个身份。"""
    materials = ["AI-MOTOR-01", "sku1", "AI-BATTERY-01"]
    ids = set()
    for m in materials:
        content = _content([{"sku_code": m, "location_code": "1-1-1-2"}])
        ids.add(suggestion_identity("suggest_locations", content))
    assert len(ids) == len(materials)


def test_same_material_different_warehouse_different_identity():
    """同类型同物料不同仓库：保留多行，但同仓库跨天必须收敛。"""
    ck1_old = _content([{"sku_code": "AI-MOTOR-01", "warehouse_code": "ck1", "suggested_qty": 100}])
    ck1_new = _content([{"sku_code": "AI-MOTOR-01", "warehouse_code": "ck1", "suggested_qty": 120}])
    ck2 = _content([{"sku_code": "AI-MOTOR-01", "warehouse_code": "ck2", "suggested_qty": 200}])
    assert identity_hash("suggest_replenishment", ck1_old) == identity_hash(
        "suggest_replenishment", ck1_new
    )
    assert identity_hash("suggest_replenishment", ck1_old) != identity_hash(
        "suggest_replenishment", ck2
    )
    parts = identity_parts("suggest_replenishment", ck2)
    assert parts["identity"]["仓库"] == "ck2"


def test_cn_en_field_completeness_normalised():
    """中文字段与英文字段完整度不同，只要主体相同就同身份。"""
    cn_only = _content([{"物料": "meihao"}])
    en_only = _content([{"sku_name": "meihao"}])
    both = _content([{"物料": "meihao", "sku_code": "870300412358725"}])
    assert suggestion_identity("wms_recommend_putaway", cn_only) == suggestion_identity(
        "wms_recommend_putaway", en_only
    )
    assert suggestion_identity("wms_recommend_putaway", cn_only) == suggestion_identity(
        "wms_recommend_putaway", both
    )


def test_location_never_part_of_identity():
    """库位是算法输出，绝不能进入身份。"""
    a = _content([{"物料": "M1", "最终上架库位": "1-1-1-1"}])
    b = _content([{"物料": "M1", "最终上架库位": "9-9-9-9"}])
    parts_a = identity_parts("wms_recommend_putaway", a)
    assert "最终上架库位" not in json.dumps(parts_a, ensure_ascii=False)
    assert suggestion_identity("wms_recommend_putaway", a) == suggestion_identity(
        "wms_recommend_putaway", b
    )


def test_no_subject_falls_back_to_full_content():
    """没有业务主体时退回完整内容指纹，不同内容不能误合并。"""
    a = _content([{"foo": 1, "bar": "x"}])
    b = _content([{"foo": 2, "bar": "y"}])
    assert suggestion_identity("unknown_tool", a) != suggestion_identity(
        "unknown_tool", b
    )


def test_suggestion_type_part_of_identity():
    """不同建议类型即使主体相同也不能合并。"""
    content = _content([{"sku_code": "M1"}])
    assert suggestion_identity("suggest_locations", content) != suggestion_identity(
        "wms_recommend_putaway", content
    )


def test_nested_wrapper_structure_converges():
    """货位优化等工具的 content 是嵌套结构：data 里再包一层 suggestions。
    身份必须取自内层真实业务记录，而不是外层信封，否则同一分析跨天无法合并。"""
    old = {
        "ok": True, "tool": "suggest_reslot", "count": 3,
        "data": {
            "ok": True,
            "data": [
                {"sku_code": "AI-MOTOR-01", "current_location": "AI-LOC-01",
                 "suggested_location": "AI-LOC-03", "expected_gain": 100},
                {"sku_code": "AI-BATTERY-01", "current_location": "AI-LOC-02",
                 "suggested_location": "1-1-2-1", "expected_gain": 20},
            ],
            "data_quality": {}, "anchor_assumption": "v1",
        },
        "meta": {"algorithm_version": "2026-12-11.7"},
    }
    new = {
        "ok": True, "tool": "suggest_reslot", "count": 3,
        "data": {
            "ok": True,
            "data": [
                {"sku_code": "AI-MOTOR-01", "current_location": "AI-LOC-01",
                 "suggested_location": "1-1-1-2", "expected_gain": 130},
                {"sku_code": "AI-BATTERY-01", "current_location": "AI-LOC-02",
                 "suggested_location": "AI-LOC-04", "expected_gain": 25},
            ],
            "data_quality": {}, "anchor_assumption": "v2",
        },
        "meta": {"algorithm_version": "2026-12-11.8"},
    }
    parts = identity_parts("suggest_reslot", old)
    assert parts["identity"] == {"物料": "AI-MOTOR-01"}
    assert suggestion_identity("suggest_reslot", old) == suggestion_identity(
        "suggest_reslot", new
    )


def test_large_scale_no_collision_across_objects():
    """压测：1000 个不同物料 × 3 次快照，必须收敛为 1000 个身份，且无串味。"""
    identities: dict[str, set[str]] = {}
    for i in range(1000):
        sku = f"SKU-{i:05d}"
        for rev in range(3):
            content = _content(
                [
                    {
                        "sku_code": sku,
                        "location_code": f"{rev}-{rev}-{rev}-{rev}",
                        "score": 0.9 + rev,
                        "algorithm_version": f"v{rev}",
                    }
                ]
            )
            identities.setdefault(sku, set()).add(
                suggestion_identity("suggest_locations", content)
            )
    assert len(identities) == 1000
    assert all(len(v) == 1 for v in identities.values())
    all_ids = [next(iter(v)) for v in identities.values()]
    assert len(set(all_ids)) == 1000
