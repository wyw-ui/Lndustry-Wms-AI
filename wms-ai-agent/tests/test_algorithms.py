""
from datetime import datetime, timedelta
from decimal import Decimal

from app.algorithms.reslot import suggest_reslot
from app.algorithms.slotting import suggest_locations
from app.algorithms.wave import suggest_waves
from app.domain.models import (
    Location,
    LocationOccupancy,
    OutboundOrder,
    OutboundOrderLine,
    Sku,
    StockMovement,
)


def _order(number: str, sku_ids: list[int], category: int = 7, priority: int = 2) -> OutboundOrder:
    return OutboundOrder(
        id=int(number),
        order_no=number,
        warehouse_code="ck1",
        priority=priority,
        lines=[
            OutboundOrderLine(
                sku_id=sku_id,
                sku_code=f"sku{sku_id}",
                category_id=category,
                quantity=Decimal("5"),
            )
            for sku_id in sku_ids
        ],
    )


def test_wave_clusters_by_sku_and_category():
    orders = [_order("1", [1, 2]), _order("2", [1, 3]), _order("3", [9], category=8)]
    waves = suggest_waves(orders, max_orders_per_wave=3)
    assert len(waves) == 1
    assert waves[0].requires_confirmation is True
    assert "SKU_JACCARD" in waves[0].clustering_basis
    assert "CATEGORY_MERGE" in waves[0].clustering_basis
    assert waves[0].sku_count == 4
    assert waves[0].total_quantity == Decimal("25")


def test_wave_degrades_without_locations():
    waves = suggest_waves([_order("1", [1])], location_coords={})
    assert waves[0].location_status == "location_unavailable"
    assert any("location_unavailable" in warning for warning in waves[0].warnings)
    assert "LOCATION_NEAREST" not in waves[0].clustering_basis


def test_wave_uses_coordinates_when_available():
    orders = [_order("1", [1]), _order("2", [1])]
    for order in orders:
        for line in order.lines:
            line.location_code = "L1" if order.order_no == "1" else "L2"
    waves = suggest_waves(orders, location_coords={"L1": (1.0, 1.0), "L2": (2.0, 2.0)})
    assert waves[0].location_status == "available"
    assert "LOCATION_NEAREST" in waves[0].clustering_basis


def _sku(dims: bool = True) -> Sku:
    return Sku(
        id=1,
        code="sku1",
        name="电机",
        category_id=7,
        weight=Decimal("2"),
        length=Decimal("1") if dims else None,
        width=Decimal("1") if dims else None,
        height=Decimal("1") if dims else None,
        shelf_life_days=180,
    )


def test_slotting_prefers_nearest_and_fits_capacity():
    locations = [
        Location(id=1, code="FAR", warehouse_id=1, row_no=9, col_no=9, max_weight=100, max_volume=100, status="AVAILABLE"),
        Location(id=2, code="NEAR", warehouse_id=1, row_no=1, col_no=1, max_weight=100, max_volume=100, status="AVAILABLE"),
    ]
    result = suggest_locations(_sku(), locations, [], quantity=2, anchor=(0.0, 0.0))
    assert result[0].location_code == "NEAR"
    assert "WEIGHT_FIT" in result[0].matched_strategies
    assert "VOLUME_FIT" in result[0].matched_strategies
    assert any("FEFO 不可用" in risk for risk in result[0].risks)


def test_slotting_flags_overweight_missing_dims_and_fefo():
    location = Location(
        id=1, code=" SMALL", warehouse_id=1, row_no=1, col_no=1,
        max_weight=Decimal("1"), max_volume=Decimal("1"), status="BLOCKED",
    )
    result = suggest_locations(
        _sku(dims=False), [location], [LocationOccupancy(location_id=1, sku_id=1)],
        quantity=10, has_batch=True,
        params={"hard_reject_overload": False},
    )
    assert any("超重" in risk for risk in result[0].risks)
    assert any("尺寸缺失" in risk for risk in result[0].risks)
    assert any("未按效期排序" in risk for risk in result[0].risks)
    assert "FEFO" not in result[0].matched_strategies


def _movements(days: int = 60, count: int = 40) -> list[StockMovement]:
    base = datetime(2026, 12, 1)
    result = []
    for index in range(count):
        sku_id = 1 if index % 2 == 0 else 2
        result.append(
            StockMovement(
                id=index,
                sku_id=sku_id,
                sku_code=f"sku{sku_id}",
                quantity=Decimal("-5"),
                movement_type="SALES_OUT",
                direction=2,
                biz_no=f"B{index // 2}",
                location_code="L1" if sku_id == 1 else "L2",
                occurred_at=base - timedelta(days=index % days),
            )
        )
    return result


def test_reslot_returns_suggestions_with_confidence():
    locations = [
        Location(id=1, code="L1", warehouse_id=1, row_no=1, col_no=1, status="AVAILABLE"),
        Location(id=2, code="L2", warehouse_id=1, row_no=2, col_no=2, status="AVAILABLE"),
        Location(id=3, code="L3", warehouse_id=1, row_no=3, col_no=3, status="AVAILABLE"),
    ]
    skus = [
        Sku(id=1, code="sku1", name="电机", weight=Decimal("2")),
        Sku(id=2, code="sku2", name="轴承", weight=Decimal("2")),
    ]
    result = suggest_reslot(_movements(), skus, locations, top_n=2, anchor_note="测试锚点")
    assert result.data_quality.confidence == "high"
    assert result.anchor_assumption == "测试锚点"
    assert len(result.suggestions) >= 1
    assert "缩短" in result.suggestions[0].expected_gain


def test_reslot_degrades_without_samples():
    result = suggest_reslot([], [], [], top_n=3)
    assert result.suggestions == []
    assert result.data_quality.confidence == "low"
    assert result.data_quality.warnings
    assert result.data_quality.data_completeness == "low"
    assert result.data_quality.input_quality_confidence == 0.0
    assert result.data_quality.recommendation_confidence == 0.0


def test_reslot_data_quality_splits_completeness_and_recommendation_confidence():
    """数据完整度与输入数据质量置信度分离：后者随样本量单调变化，旧字段保留兼容。"""
    from app.algorithms.reslot import input_quality_confidence, recommendation_confidence

    assert recommendation_confidence is input_quality_confidence

    small = recommendation_confidence(10, 5)
    mid = recommendation_confidence(30, 20)
    full = recommendation_confidence(56, 100)
    assert 0.0 < small < mid < full <= 1.0
    assert recommendation_confidence(56, 100, missing_weight_count=20) < full
    assert recommendation_confidence(56, 100, has_available_locations=False) == 0.0

    locations = [
        Location(id=1, code="L1", warehouse_id=1, row_no=1, col_no=1, status="AVAILABLE"),
        Location(id=2, code="L2", warehouse_id=1, row_no=2, col_no=2, status="AVAILABLE"),
    ]
    skus = [Sku(id=1, code="sku1", name="电机", weight=Decimal("2"))]
    result = suggest_reslot(_movements(), skus, locations, top_n=2, anchor_note="测试锚点")
    dq = result.data_quality
    assert dq.confidence == dq.data_completeness == "high"  # deprecated 字段兼容
    assert 0.0 < dq.input_quality_confidence <= 1.0
    assert dq.recommendation_confidence == dq.input_quality_confidence  # deprecated 别名
    # API schema description 必须写明不是推荐正确率，防止第三方误读为概率。
    assert "不是推荐正确率" in type(dq).model_fields["input_quality_confidence"].description
    assert "已弃用" in type(dq).model_fields["recommendation_confidence"].description
