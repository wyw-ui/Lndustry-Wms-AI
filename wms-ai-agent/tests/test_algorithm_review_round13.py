"""第十三轮审查意见成立项回归：按真实源码逐条验证修复。"""
from datetime import datetime, timedelta
from decimal import Decimal

from app.algorithms.intelligence import (
    _in_transit_summary,
    detect_anomalies,
    forecast_demand,
    predict_stockout,
    suggest_pick_path,
    suggest_transfer,
)
from app.algorithms.slotting import suggest_locations
from app.algorithms.wave import suggest_waves
from app.domain.models import (
    CheckResult,
    InboundReceipt,
    InventoryItem,
    Location,
    Sku,
    StockMovement,
    TaskRecord,
)

BASE = datetime(2026, 12, 19, 10, 0)


def _movement(mid: int, day: datetime, qty: Decimal) -> StockMovement:
    return StockMovement(
        id=mid,
        sku_id=1,
        sku_code="SKU-1",
        movement_type="SALES_OUT",
        direction=2,
        quantity=qty,
        occurred_at=day,
    )


def test_season_period_14_uses_all_slots():
    movements = [
        _movement(
            index + 1,
            BASE - timedelta(days=27 - index),
            Decimal("5") if (index % 14) >= 7 else Decimal("1"),
        )
        for index in range(28)
    ]
    rows = forecast_demand(
        movements,
        days=7,
        params={"seasonal_period_days": 14, "min_seasonal_samples": 14},
    )
    assert rows
    missing = set(rows[0]["seasonal_missing_slots"])
    assert not {7, 8, 9, 10, 11, 12, 13}.intersection(missing)
    assert "14日季节基线" in rows[0]["method"]


def test_explicit_zero_days_are_season_samples_not_neutral():
    movements = []
    mid = 1
    for index in range(21):
        day = BASE - timedelta(days=20 - index)
        qty = Decimal("0") if day.weekday() >= 5 else Decimal("5")
        movements.append(_movement(mid, day, qty))
        mid += 1
    rows = forecast_demand(
        movements,
        days=7,
        params={"seasonal_period_days": 7, "min_seasonal_samples": 14},
    )
    assert rows
    assert not {5, 6}.intersection(set(rows[0]["seasonal_missing_slots"]))


def test_in_transit_is_counted_by_arrival_bucket():
    receipts = [
        InboundReceipt(
            id=1, order_no="R-3", sku_id=1, expect_qty=Decimal("10"),
            recv_qty=Decimal("0"), order_status=1,
            expect_time=BASE + timedelta(days=3),
        ),
        InboundReceipt(
            id=2, order_no="R-10", sku_id=1, expect_qty=Decimal("20"),
            recv_qty=Decimal("0"), order_status=1,
            expect_time=BASE + timedelta(days=10),
        ),
    ]
    params = {"in_transit_statuses": [1, 2]}
    summary = _in_transit_summary(receipts, params, as_of=BASE)
    assert [bucket["arrival_days"] for bucket in summary[1]["buckets"]] == [3, 10]

    rows = predict_stockout(
        [{"sku_id": 1, "sku_code": "SKU-1", "avg_daily_demand": "10"}],
        [InventoryItem(sku_id=1, warehouse_id=1, available_qty=Decimal("50"))],
        [],
        horizon_days=14,
        receipts=receipts,
        params=params,
        as_of=BASE,
    )
    assert rows[0]["effective_available_qty"] == "60.00"
    assert "10.00件在可售期内到货" not in rows[0]["in_transit_note"]
    assert "仅 10.00 件" in rows[0]["in_transit_note"]


def test_overdue_transit_is_not_counted_as_available():
    """P0-1 回归：逾期未到的在途单不得被 max(0,...) 清零为"今天到货"计入可用库存。"""
    receipts = [
        InboundReceipt(
            id=1, order_no="R-OVERDUE", sku_id=1, expect_qty=Decimal("100"),
            recv_qty=Decimal("0"), order_status=1,
            expect_time=BASE - timedelta(days=1),  # 已逾期 1 天仍未到
        ),
        InboundReceipt(
            id=2, order_no="R-OK", sku_id=1, expect_qty=Decimal("20"),
            recv_qty=Decimal("0"), order_status=1,
            expect_time=BASE + timedelta(days=2),
        ),
    ]
    params = {"in_transit_statuses": [1, 2]}
    summary = _in_transit_summary(receipts, params, as_of=BASE)
    # 原始负数天数被保留，不再清零成 0
    assert summary[1]["arrival_days"] == -1
    assert summary[1]["overdue_qty"] == Decimal("100")
    assert [b["arrival_days"] for b in summary[1]["buckets"]] == [-1, 2]

    rows = predict_stockout(
        [{"sku_id": 1, "sku_code": "SKU-1", "avg_daily_demand": "10"}],
        [InventoryItem(sku_id=1, warehouse_id=1, available_qty=Decimal("50"))],
        [], horizon_days=14, receipts=receipts, params=params, as_of=BASE,
    )
    # 逾期 100 件被排除，只有 2 天后到的 20 件在可售期内计入
    assert rows[0]["effective_available_qty"] == "70.00"
    assert rows[0]["in_transit_overdue_qty"] == "100.00"
    assert "已逾期未到，不计入可用库存" in rows[0]["in_transit_note"]
    assert any("逾期未到" in w for w in rows[0]["warnings"])


def test_pick_path_rejects_all_invalid_codes():
    locations = [
        Location(id=1, code="A-01", warehouse_id=1, row_no=1, col_no=1),
        Location(id=2, code="A-02", warehouse_id=1, row_no=1, col_no=2),
    ]
    result = suggest_pick_path("W-1", locations, ["INVALID-1", "INVALID-2"], [])
    assert result["ok"] is False
    assert result["stop_count"] == 0
    assert "均无可用坐标" in result["error"]


def test_transfer_task_note_states_global_scope():
    inventory = [
        InventoryItem(sku_id=1, sku_code="SKU-1", warehouse_id=1,
                      warehouse_code="W1", available_qty=Decimal("100")),
        InventoryItem(sku_id=1, sku_code="SKU-1", warehouse_id=2,
                      warehouse_code="W2", available_qty=Decimal("1")),
    ]
    tasks = [TaskRecord(id=1, task_no="T-999", status=1, target_warehouse_id=2)]
    rows = suggest_transfer(
        inventory, tasks, [], sku_code="SKU-1",
        forecasts=[{"sku_id": 1, "avg_daily_demand": "1"}],
        params={"lead_time_days": 3},
    )
    assert rows
    assert "全局在途任务前3条" in rows[0]["in_transit_basis"]
    assert "与当前物料无关" in rows[0]["in_transit_basis"]


def test_slotting_does_not_claim_fefo_ordering_and_uses_full_distance():
    sku = Sku(id=1, code="SKU-1", name="测试", weight=Decimal("1"), shelf_life_days=30)
    locations = [
        Location(id=1, code="NEAR", warehouse_id=1, row_no=1, col_no=1,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
        Location(id=2, code="FAR", warehouse_id=1, row_no=1, col_no=200,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
    ]
    rows = suggest_locations(sku, locations, [], has_batch=True)
    assert all("FEFO" not in row.matched_strategies for row in rows)
    assert all(any("未按效期排序" in risk for risk in row.risks) for row in rows)
    assert rows[0].score > rows[1].score


def test_fefo_unexecuted_penalizes_score():
    """P1-4 回归：FEFO 有需求但未接到期日时，风险必须真实反映到 score。"""
    sku = Sku(id=1, code="SKU-1", name="测试", weight=Decimal("1"), shelf_life_days=30)
    locations = [
        Location(id=1, code="NEAR", warehouse_id=1, row_no=1, col_no=1,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
        Location(id=2, code="FAR", warehouse_id=1, row_no=1, col_no=200,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
    ]
    with_fefo = suggest_locations(sku, locations, [], has_batch=True)
    without_fefo = suggest_locations(sku, locations, [], has_batch=False)
    # 同为 NEAR 库位，FEFO 有需求但未执行时得分应更低（扣分生效）
    near_with = next(row for row in with_fefo if row.location_code == "NEAR")
    near_without = next(row for row in without_fefo if row.location_code == "NEAR")
    assert near_with.score < near_without.score
    assert all(not any("FEFO" in r for r in row.matched_strategies) for row in with_fefo)


def test_missing_coordinates_rank_last_even_in_large_warehouse():
    """第18轮：无坐标库位必须用无穷距离排末位，999 硬编码在大仓库会反超远库位。"""
    sku = Sku(id=1, code="SKU-1", name="测试", weight=Decimal("1"))
    locations = [
        Location(id=1, code="FAR-BUT-VALID", warehouse_id=1, row_no=1500, col_no=500,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
        Location(id=2, code="NO-COORD", warehouse_id=1, row_no=None, col_no=None,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
    ]
    rows = suggest_locations(sku, locations, [], top_n=2)
    assert rows[0].location_code == "FAR-BUT-VALID"
    assert rows[1].location_code == "NO-COORD"
    assert any("无穷距离排末位" in risk for risk in rows[1].risks)


def test_fefo_fallback_prefers_lower_layer_when_no_dates():
    """第18轮：FEFO 未接入到期日时，低层优先启发式必须真正改变库位相对排序。"""
    sku = Sku(id=1, code="SKU-1", name="测试", weight=Decimal("1"), shelf_life_days=30)
    # 两个库位距锚点完全相同，仅层号不同；FEFO 有需求时低层应胜出。
    locations = [
        Location(id=1, code="HIGH", warehouse_id=1, row_no=1, col_no=1, layer_no=5,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
        Location(id=2, code="LOW", warehouse_id=1, row_no=1, col_no=1, layer_no=1,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
    ]
    # 第 58 轮 P0-C：多层未标定默认 fail_closed；单元测试显式回退 warn 仅作算法排序验证。
    diag_params = {"asrs_uncalibrated_policy": "warn"}
    with_fefo = suggest_locations(sku, locations, [], has_batch=True, params=diag_params)
    assert with_fefo[0].location_code == "LOW"
    assert "LOWER_LAYER_PRIORITY" in with_fefo[0].matched_strategies
    # 无 FEFO 需求时不得出现低层优先标记，也不得宣称已执行 FEFO。
    plain = suggest_locations(sku, locations, [], has_batch=False, params=diag_params)
    assert all("LOWER_LAYER_PRIORITY" not in row.matched_strategies for row in plain)
    assert all("FEFO" not in row.matched_strategies for row in with_fefo)


def test_reslot_missing_weight_penalizes_low_capacity_locations():
    """P1-3 回归：缺重量物料不得与轻量物料同分推荐到承重余量小的库位。"""
    from app.algorithms.reslot import suggest_reslot
    movements = [
        StockMovement(
            id=i + 1, sku_id=1, sku_code="SKU-1", movement_type="SALES_OUT",
            direction=2, quantity=Decimal("1"), location_code="A-01",
            occurred_at=BASE - timedelta(days=40 - i * 2),
        )
        for i in range(21)
    ]
    skus = [Sku(id=1, code="SKU-1", name="测试", weight=None)]
    # ANCHOR=(0,0)：LOW 承重小但更近，HIGH 承重大但更远。
    locations = [
        Location(id=1, code="LOW", warehouse_id=1, row_no=1, col_no=1,
                 max_weight=Decimal("1"), status="AVAILABLE"),
        Location(id=2, code="HIGH", warehouse_id=1, row_no=1, col_no=20,
                 max_weight=Decimal("500"), status="AVAILABLE"),
    ]
    result = suggest_reslot(
        movements, skus, locations, top_n=1,
        params={"missing_weight_penalty": 100.0, "heavy_weight_kg": 20},
    )
    # 缺重量时按承重余量差异化降权，应避开承重仅 1kg 的近库位
    assert result.suggestions and result.suggestions[0].suggested_location == "HIGH"
    assert any("缺重量" in w for w in result.data_quality.warnings)


def test_seed_runs_minimum_local_search_rounds():
    """P1-5 回归：SEED 默认也必须执行最小局部搜索，不得退化为无 LS 的贪心。"""
    from app.domain.models import OutboundOrder, OutboundOrderLine
    orders = [
        OutboundOrder(
            id=i + 1, order_no=f"S-{i}", warehouse_code="W1", priority=1,
            lines=[OutboundOrderLine(
                sku_id=1, sku_code="SKU-1", quantity=Decimal("2"),
                location_code=f"A-{i + 1:02d}", volume_cm3=Decimal("1"), weight_kg=Decimal("1"),
            )],
        )
        for i in range(6)
    ]
    suggestions = suggest_waves(
        orders,
        {f"A-{i + 1:02d}": (float(i), 0.0) for i in range(6)},
        strategy="SEED",
        local_search_iterations=0,  # 调用方未显式开启
    )
    assert suggestions
    rounds = [
        int(b.split("=")[1])
        for s in suggestions for b in s.clustering_basis if b.startswith("SHIFT_LS_ROUNDS=")
    ]
    assert rounds and all(r >= 10 for r in rounds)


def test_seed_local_search_reports_actual_swaps_not_just_rounds():
    """第18轮：LS 必须实际换座（平局也换），且交换次数在 basis 可观测。"""
    from app.domain.models import OutboundOrder, OutboundOrderLine
    # 四单同 SKU/同类目/同优先级 → 相似度全为 1.0，贪心选完后 remaining 全是平局候选。
    orders = [
        OutboundOrder(
            id=i + 1, order_no=f"LS-{i}", warehouse_code="W1", priority=1,
            lines=[OutboundOrderLine(
                sku_id=1, sku_code="SKU-1", quantity=Decimal(str(10 - i)),
                location_code=f"A-{i + 1:02d}", volume_cm3=Decimal("1"), weight_kg=Decimal("1"),
            )],
        )
        for i in range(4)
    ]
    coords = {f"A-{i + 1:02d}": (float(i), 0.0) for i in range(4)}
    suggestions = suggest_waves(
        orders, coords, strategy="SEED", max_orders_per_wave=2,
        capacity={"seed_min_local_search": 10, "seed_ls_gain_tolerance": 0.0},
    )
    swaps = [
        int(b.split("=")[1])
        for s in suggestions for b in s.clustering_basis if b.startswith("SHIFT_LS_SWAPS=")
    ]
    assert swaps and sum(swaps) > 0, "平局候选未被换入，LS 仍是空转"


def test_pick_path_warns_on_partially_invalid_codes():
    """P2-6 回归：部分拣货库位无效时必须显式预警，不得静默丢弃。"""
    locations = [
        Location(id=1, code="A-01", warehouse_id=1, row_no=1, col_no=1),
        Location(id=2, code="A-02", warehouse_id=1, row_no=1, col_no=2),
    ]
    result = suggest_pick_path("W-1", locations, ["A-01", "INVALID-1", "A-02"], [])
    assert result["dropped_locations"] == ["INVALID-1"]
    assert any("剔除" in w for w in result["warnings"])
    assert set(result["ordered_locations"]) == {"A-01", "A-02"}


def test_simulation_flags_breakdown_not_injected():
    """P2-8 回归：单设备停机请求未注入时必须有结构化标记，不能只留文字 warning。"""
    from app.domain.models import Device, OutboundOrder, OutboundOrderLine
    from app.simulation.engine import run_simulation
    order = OutboundOrder(
        id=1, order_no="1", warehouse_code="ck1", priority=2,
        lines=[OutboundOrderLine(
            sku_id=1, sku_code="sku1", quantity=Decimal("2"), location_code="L1",
            volume_cm3=Decimal("1000"), weight_kg=Decimal("2"),
        )],
    )
    locations = [Location(id=1, code="L1", warehouse_id=1, row_no=1, col_no=1)]
    devices = [Device(id=1, code="STACKER-1", name="堆垛机1", device_type=1, status=1)]
    result = run_simulation(
        orders=[order], locations=locations, devices=devices,
        breakdown_duration_minutes=30, breakdown_device="STACKER-1",
    )
    assert result["scenario"]["breakdown_requested"] is True
    assert result["scenario"]["breakdown_injected"] is False
    assert result["scenario"]["breakdown_skipped_reason"]
    assert any("不是停机后的结果" in w for w in result["warnings"])


def test_overdue_note_uses_human_wording_without_negative_days():
    """第18轮：逾期文案必须说人话，不得把负数字数直接显示给用户。"""
    receipts = [
        InboundReceipt(
            id=1, order_no="R-LATE5", sku_id=1, expect_qty=Decimal("30"),
            recv_qty=Decimal("0"), order_status=1,
            expect_time=BASE - timedelta(days=5),
        ),
        InboundReceipt(
            id=2, order_no="R-TODAY", sku_id=1, expect_qty=Decimal("10"),
            recv_qty=Decimal("0"), order_status=1,
            expect_time=BASE,
        ),
    ]
    params = {"in_transit_statuses": [1, 2], "default_arrival_days": 3}
    # 场景 A：部分逾期 + 部分今天到 → 走"仅 N 件可售期内到货"分支
    rows = predict_stockout(
        [{"sku_id": 1, "sku_code": "SKU-1", "avg_daily_demand": "5"}],
        [InventoryItem(sku_id=1, warehouse_id=1, available_qty=Decimal("10"))],
        [], horizon_days=14, receipts=receipts, params=params, as_of=BASE,
    )
    note = rows[0]["in_transit_note"]
    assert "已逾期" in note and "-5" not in note
    assert "其中 30.00 件已逾期未到" in note
    assert rows[0]["in_transit_overdue_qty"] == "30.00"
    # 场景 B：全部逾期 → 走"可售期内无到货"分支，arrival_text 也不能是负数
    rows_late = predict_stockout(
        [{"sku_id": 1, "sku_code": "SKU-1", "avg_daily_demand": "5"}],
        [InventoryItem(sku_id=1, warehouse_id=1, available_qty=Decimal("10"))],
        [], horizon_days=14, receipts=receipts[:1], params=params, as_of=BASE,
    )
    late_note = rows_late[0]["in_transit_note"]
    assert "已逾期5天未到" in late_note and "-5" not in late_note


def test_estimate_note_counts_only_in_window_estimates():
    """第18轮：transit_note 的估算单数只统计窗口内到货桶，全局单数留在 warnings。"""
    receipts = [
        InboundReceipt(
            id=i, order_no=f"R-EST-{i}", sku_id=1, expect_qty=Decimal("5"),
            recv_qty=Decimal("0"), order_status=1, expect_time=None,
        )
        for i in range(1, 4)
    ] + [
        InboundReceipt(
            id=4, order_no="R-REAL", sku_id=1, expect_qty=Decimal("2"),
            recv_qty=Decimal("0"), order_status=1,
            expect_time=BASE + timedelta(days=1),
        )
    ]
    params = {"in_transit_statuses": [1, 2], "default_arrival_days": 3}
    # 现货 5 件 / 日耗 5 → 可售期 1 天：3 笔默认 3 天估算全在窗口外，仅 REAL 命中
    rows = predict_stockout(
        [{"sku_id": 1, "sku_code": "SKU-1", "avg_daily_demand": "5"}],
        [InventoryItem(sku_id=1, warehouse_id=1, available_qty=Decimal("5"))],
        [], horizon_days=14, receipts=receipts, params=params, as_of=BASE,
    )
    note = rows[0]["in_transit_note"]
    assert "其中 3 单" not in note
    assert any("3 单在途无预约到货日" in w for w in rows[0]["warnings"])


def test_anomalies_are_not_silently_capped_in_algorithm_layer():
    checks = [
        CheckResult(
            id=index + 1, order_no=f"C-{index}", sku_id=1, sku_code="SKU-1",
            book_qty=Decimal("10"), real_qty=Decimal("9"), item_count=1, input_count=1,
        )
        for index in range(60)
    ]
    rows = detect_anomalies([], checks, [])
    assert len(rows) == 60


def test_skipped_out_has_no_intermediate_duplicates():
    orders = []
    for index in range(6):
        from app.domain.models import OutboundOrder, OutboundOrderLine
        orders.append(OutboundOrder(
            id=index + 1,
            order_no=f"O-{index}",
            warehouse_code="W1",
            priority=1,
            lines=[OutboundOrderLine(
                sku_id=1, sku_code="SKU-1", quantity=Decimal("60"),
                location_code="A-01", volume_cm3=Decimal("1"), weight_kg=Decimal("1"),
            )],
        ))
    skipped: list[dict[str, object]] = []
    suggest_waves(orders, {"A-01": (1.0, 1.0)}, skipped_out=skipped)
    keys = [(row["order_no"], row["reason"]) for row in skipped]
    assert len(keys) == len(set(keys))


def test_skipped_out_excludes_orders_that_end_up_in_a_wave():
    """P0-2 回归：中间因当前簇容量被记 skip、但最终被分波的订单，不得留在 skipped_out。"""
    from app.domain.models import OutboundOrder, OutboundOrderLine
    orders = []
    for index in range(6):
        orders.append(OutboundOrder(
            id=index + 1,
            order_no=f"P-{index}",
            warehouse_code="W1",
            priority=1,
            lines=[OutboundOrderLine(
                sku_id=1, sku_code="SKU-1", quantity=Decimal("3"),
                location_code=f"A-{index + 1:02d}", volume_cm3=Decimal("1"), weight_kg=Decimal("1"),
            )],
        ))
    # max_orders=2 时贪心会反复出现"当前簇已满而记 skip，之后又作为新簇 seed 分波"
    skipped: list[dict[str, object]] = []
    suggestions = suggest_waves(
        orders,
        {f"A-{i + 1:02d}": (float(i), 0.0) for i in range(6)},
        max_orders_per_wave=2,
        skipped_out=skipped,
    )
    placed = {no for s in suggestions for no in s.order_numbers}
    assert placed == {f"P-{i}" for i in range(6)}
    assert all(row["order_no"] not in placed for row in skipped)
    assert skipped == []


def test_seed_seed_order_prefers_priority_over_quantity_and_location():
    """第19轮：SEED seed 键须业务优先级优先，有库位/有量为 tiebreaker（与 AUTO 同口径）。

    构造：一单件数大+有库位+低优先级，一单件数小+无库位+高优先级。
    旧键会把大单/有库位单当 seed；新键必须让高优先级单当首波 seed。
    """
    from app.domain.models import OutboundOrder, OutboundOrderLine
    low_prio_big = OutboundOrder(
        id=1, order_no="LOW-BIG", warehouse_code="W1", priority=3,
        lines=[OutboundOrderLine(
            sku_id=1, sku_code="SKU-1", quantity=Decimal("30"),
            location_code="A-01", volume_cm3=Decimal("1"), weight_kg=Decimal("1"),
        )],
    )
    high_prio_small = OutboundOrder(
        id=2, order_no="HIGH-SMALL", warehouse_code="W1", priority=1,
        lines=[OutboundOrderLine(
            sku_id=2, sku_code="SKU-2", quantity=Decimal("1"),
            volume_cm3=Decimal("1"), weight_kg=Decimal("1"),  # 缺库位
        )],
    )
    suggestions = suggest_waves(
        [low_prio_big, high_prio_small],
        {"A-01": (0.0, 0.0)},
        strategy="SEED", max_orders_per_wave=1,
        capacity={"seed_min_local_search": 0},
    )
    first_wave = suggestions[0].order_numbers if suggestions else []
    assert first_wave == ["HIGH-SMALL"], f"高优先级单未作首波 seed，实际 {first_wave}"


def test_seed_ls_zero_swaps_reports_reason():
    """第19轮：LS 换座 0 次时，basis 必须给出 SHIFT_LS_DIAG 原因分解，不得静默。"""
    from app.domain.models import OutboundOrder, OutboundOrderLine
    orders = [
        OutboundOrder(
            id=i + 1, order_no=f"D-{i}", warehouse_code="W1", priority=1,
            lines=[OutboundOrderLine(
                sku_id=1, sku_code="SKU-1", quantity=Decimal("1"),
                location_code=f"A-{i + 1:02d}", volume_cm3=Decimal("1"), weight_kg=Decimal("1"),
            )],
        )
        for i in range(2)
    ]
    suggestions = suggest_waves(
        orders,
        {f"A-{i + 1:02d}": (float(i), 0.0) for i in range(2)},
        strategy="SEED", max_orders_per_wave=5,
        capacity={"seed_min_local_search": 10},
    )
    diag = [b for s in suggestions for b in s.clustering_basis if b.startswith("SHIFT_LS_DIAG=")]
    assert diag, "LS 零换座时缺少 SHIFT_LS_DIAG 原因分解"
    assert any("empty" in d or "sim" in d or "cap" in d or "single" in d for d in diag)


def test_wave_objective_graded_uncovered_penalty():
    """第19轮：漏紧急单罚 8 > 紧急单未靠前罚 3，杜绝靠漏单消除惩罚。"""
    from app.analytics.objective import wave_objective
    from app.domain.models import OutboundOrder
    orders = [
        OutboundOrder(id=1, order_no="U-1", priority=1, plan_time=BASE),
        OutboundOrder(id=2, order_no="U-2", priority=2, plan_time=BASE + timedelta(days=5)),
    ]
    # 场景：漏掉紧急单 U-1（id=1），只覆盖 U-2 → uncovered=1, uncovered_urgent=1
    payload = [{"orders": [{"id": 2, "order_no": "U-2"}], "stop_count": 1}]
    obj = wave_objective(payload, orders)
    assert obj["comparable"] is True
    assert obj["uncovered"] == 1
    assert obj["uncovered_urgent"] == 1
    # 2 单 → max_urgent=1 → 基线 5（下限）；漏紧急单 = 基线5 + 额外3 = 8，必须更重
    assert obj["weights"]["uncovered_weight_mode"] == "total_urgent"
    assert obj["weights"]["max_urgent_count"] == 1
    assert obj["weights"]["uncovered"] == 5.0
    assert obj["score"] >= 8.0, f"漏紧急单惩罚不足：score={obj['score']}"


def test_wave_objective_fail_closed_on_missing_id():
    """第19轮：wave_payload 缺 id 时收益函数必须 score=None + comparable=False，不得静默给 0 分。"""
    from app.analytics.objective import wave_objective, compare_objectives
    from app.domain.models import OutboundOrder
    orders = [OutboundOrder(id=1, order_no="X-1", priority=1)]
    payload = [{"orders": [{"order_no": "X-1"}], "stop_count": 1}]  # 缺 id
    obj = wave_objective(payload, orders)
    assert obj["score"] is None
    assert obj["comparable"] is False
    assert obj["data_completeness"]["rows_missing_id"] == 1
    verdict = compare_objectives({"score": 1.0}, obj)
    assert verdict["comparable"] is False


# ---------------- 第20轮审查：诊断分类 / 漏单层级 / SEED 等价 / 降级提示 ----------------

def _wave_order(suffix: str, index: int, *, sku_id: int = 1, qty: str = "1", priority: int = 1):
    from app.domain.models import OutboundOrder, OutboundOrderLine
    return OutboundOrder(
        id=index + 1,
        order_no=f"R20-{suffix}-{index}",
        warehouse_code="W1",
        priority=priority,
        lines=[OutboundOrderLine(
            sku_id=sku_id, sku_code=f"SKU-{sku_id}", quantity=Decimal(qty),
            location_code=f"R20-{index + 1:02d}", volume_cm3=Decimal("1"), weight_kg=Decimal("1"),
        )],
    )


def _basis_values(suggestions, prefix: str) -> list[str]:
    return [
        basis.split("=", 1)[1]
        for suggestion in suggestions
        for basis in suggestion.clustering_basis
        if basis.startswith(prefix)
    ]


def test_ls_diag_single_cluster_is_not_reported_as_empty():
    """单订单簇即使 remaining 已空，也应归为 skip_single（簇太小）而非 skip_empty。"""
    orders = [_wave_order("S", i) for i in range(3)]
    coords = {f"R20-{i + 1:02d}": (float(i), 0.0) for i in range(3)}
    suggestions = suggest_waves(
        orders, coords, strategy="SEED", max_orders_per_wave=2,
        capacity={"seed_min_local_search": 10},
    )
    diag = _basis_values(suggestions, "SHIFT_LS_DIAG=")
    assert diag, "缺少 SHIFT_LS_DIAG"
    assert any("single1" in row and "empty0" in row for row in diag), (
        f"单订单簇被误归类：{diag}"
    )


def test_seed_equals_auto_when_priority_ties_and_no_swap():
    """SEED 的 seed 键与 AUTO 一致：同优先级且无换座时，分波签名必须逐波相同。"""
    orders = [_wave_order("E", i, qty="1" if i < 5 else "30", priority=2) for i in range(6)]
    orders[-1].lines[0].sku_id = 2
    orders[-1].lines[0].sku_code = "SKU-2"
    coords = {f"R20-{i + 1:02d}": (float(i), 0.0) for i in range(6)}
    auto = suggest_waves(orders, coords, strategy="AUTO")
    seed = suggest_waves(orders, coords, strategy="SEED", capacity={"seed_min_local_search": 10})
    assert [tuple(s.order_numbers) for s in seed] == [tuple(s.order_numbers) for s in auto]
    assert all(int(v) == 0 for v in _basis_values(seed, "SHIFT_LS_SWAPS="))


def test_ls_rejects_negative_gain_by_default():
    """best_gain=-inf 只用于选候选；默认 tolerance 下负增益不得换座（LS 不后退）。"""
    orders = [_wave_order("N", i, sku_id=1 if i < 3 else 2) for i in range(4)]
    coords = {f"R20-{i + 1:02d}": (float(i), 0.0) for i in range(4)}
    default = suggest_waves(
        orders, coords, strategy="SEED", max_orders_per_wave=3,
        capacity={"seed_min_local_search": 10},
    )
    permissive = suggest_waves(
        orders, coords, strategy="SEED", max_orders_per_wave=3,
        capacity={"seed_min_local_search": 10, "seed_ls_gain_tolerance": -2.0},
    )
    assert sum(int(v) for v in _basis_values(default, "SHIFT_LS_SWAPS=")) == 0
    assert sum(int(v) for v in _basis_values(permissive, "SHIFT_LS_SWAPS=")) > 0


def test_uncovered_single_order_costs_more_than_whole_wave_not_front():
    """漏 1 单必须贵于整波订单全部未靠前，杜绝"用漏单消除 deadline_risk"。"""
    from app.analytics.objective import wave_objective
    from app.domain.models import OutboundOrder
    orders = [
        OutboundOrder(id=i + 1, order_no=f"R20-O-{i}", priority=1,
                      plan_time=BASE + timedelta(days=i))
        for i in range(6)
    ]
    # 两方案波数/stop_count 完全相同，只差订单归属，消除 merge/walk 维度干扰，
    # 让 score 差只反映「漏单 vs 紧急单未靠前」的层级关系。
    # A：不漏单，2 个紧急单(1,2)排在第 2 波（未靠前）
    a = wave_objective([
        {"orders": [{"id": i} for i in (3, 4, 5)], "stop_count": 3},
        {"orders": [{"id": i} for i in (1, 2, 6)], "stop_count": 3},
    ], orders, max_orders_per_wave=5)
    # B：漏 1 个普通单(6)，全部紧急单靠前
    b = wave_objective([
        {"orders": [{"id": i} for i in (1, 2, 3)], "stop_count": 3},
        {"orders": [{"id": i} for i in (4, 5)], "stop_count": 3},
    ], orders, max_orders_per_wave=5)
    assert a["deadline_risk"] == 2 and a["uncovered"] == 0
    assert b["deadline_risk"] == 0 and b["uncovered"] == 1
    assert a["merge_penalty"] == b["merge_penalty"] == 2
    assert a["total_walk_grid"] == b["total_walk_grid"] == 6
    # 6 单 → max_urgent=2 → 基线 7，严格大于「本批所有紧急单未靠前」(3×2=6)
    assert b["weights"]["uncovered"] == 7.0
    assert b["weights"]["uncovered"] > b["weights"]["deadline_risk"] * b["weights"]["max_urgent_count"]
    assert b["score"] > a["score"], f"算法仍倾向漏单：A={a['score']}, B={b['score']}"


def test_slotting_all_missing_coords_declares_code_fallback():
    """所有候选坐标缺失时必须显式说明按库位编码降级排序，不得伪装成就近排序。"""
    sku = Sku(id=1, code="SKU-1", name="测试", weight=Decimal("1"))
    locations = [
        Location(id=2, code="B-01", warehouse_id=1, row_no=None, col_no=None,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
        Location(id=1, code="A-01", warehouse_id=1, row_no=None, col_no=None,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
    ]
    rows = suggest_locations(sku, locations, [], top_n=2)
    assert [row.location_code for row in rows] == ["A-01", "B-01"]
    assert all("LOCATION_CODE_FALLBACK" in row.matched_strategies for row in rows)
    assert all(any("按库位编码降级排序" in risk for risk in row.risks) for row in rows)


# ---------------- 第21轮审查：严格层级 / 废弃策略 / 漏单豁免 / 部分坐标缺失 ----------------

def test_uncovered_weight_modes_default_and_max_wave():
    """默认 total_urgent 按本批紧急单数（6 单无 plan_time → 下限5）；max_wave 仍为 16。"""
    from app.analytics.objective import wave_objective
    from app.domain.models import OutboundOrder
    orders = [OutboundOrder(id=i + 1, order_no=f"W{i}", priority=1) for i in range(6)]
    payload = [{"orders": [{"id": i + 1} for i in range(6)], "stop_count": 1}]

    default_obj = wave_objective(payload, orders, max_orders_per_wave=5)
    assert default_obj["weights"]["uncovered_weight_mode"] == "total_urgent"
    assert default_obj["weights"]["max_urgent_count"] == 1
    assert default_obj["weights"]["uncovered"] == 5.0

    legacy_obj = wave_objective(
        payload, orders, max_orders_per_wave=5,
        params={"uncovered_weight_mode": "max_wave"},
    )
    assert legacy_obj["weights"]["uncovered_weight_mode"] == "max_wave"
    assert legacy_obj["weights"]["uncovered"] == 16.0
    assert legacy_obj["weights"]["uncovered"] > 3 * legacy_obj["weights"]["max_orders_per_wave"]


def test_seed_strategy_returns_deprecation_warning():
    """SEED 后端保留兼容，但必须显式告警并引导改用 AUTO。"""
    orders = [_wave_order("D", i) for i in range(2)]
    suggestions = suggest_waves(
        orders, {f"R20-{i + 1:02d}": (float(i), 0.0) for i in range(2)},
        strategy="SEED",
    )
    warnings = [w for s in suggestions for w in s.warnings]
    assert any("SEED 策略已废弃" in w and "改用 AUTO" in w for w in warnings)


def test_self_over_capacity_order_is_exempt_from_uncovered_penalty():
    """自身超容量需拆单是数据约束，不得作为算法漏单扣分。"""
    from app.algorithms.wave import self_over_capacity_order_ids
    from app.analytics.objective import wave_objective
    from app.domain.models import OutboundOrder, OutboundOrderLine

    def order(oid: int, qty: str):
        return OutboundOrder(
            id=oid, order_no=f"CAP-{oid}", priority=1,
            lines=[OutboundOrderLine(
                sku_id=1, sku_code="SKU-1", quantity=Decimal(qty),
                location_code="A-01", volume_cm3=Decimal("1"), weight_kg=Decimal("1"),
            )],
        )

    orders = [order(1, "60"), order(2, "1"), order(3, "1")]
    exempt = self_over_capacity_order_ids(orders, {"max_quantity": "50"})
    assert exempt == {1}
    payload = [{"orders": [{"id": 2}, {"id": 3}], "stop_count": 1}]
    without = wave_objective(payload, orders, max_orders_per_wave=5)
    with_exempt = wave_objective(
        payload, orders, max_orders_per_wave=5, exempt_order_ids=exempt
    )
    assert without["uncovered"] == 1
    assert with_exempt["uncovered"] == 0
    assert with_exempt["exempt_count"] == 1
    assert with_exempt["evaluated_order_count"] == 2


def test_eligible_but_unplaced_order_is_still_uncovered():
    """豁免只针对自身超容量单；容量竞争后仍未进波次的 eligible 单仍是真漏单。"""
    from app.analytics.objective import wave_objective
    from app.domain.models import OutboundOrder
    orders = [OutboundOrder(id=10 + i, order_no=f"EL-{i}", priority=1) for i in range(3)]
    obj = wave_objective(
        [{"orders": [{"id": 10}], "stop_count": 1}], orders, max_orders_per_wave=5
    )
    assert obj["uncovered"] == 2
    assert obj["exempt_count"] == 0


def test_partial_missing_coords_declare_fallback_in_returned_rows():
    """TOP N 混入缺坐标库位时必须提示，不能只在全部缺失时提示。"""
    sku = Sku(id=1, code="SKU-1", name="测试", weight=Decimal("1"))
    locations = [
        Location(id=1, code="A-01", warehouse_id=1, row_no=1, col_no=1,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
        Location(id=2, code="B-01", warehouse_id=1, row_no=1, col_no=2,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
        Location(id=3, code="C-01", warehouse_id=1, row_no=None, col_no=None,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
        Location(id=4, code="D-01", warehouse_id=1, row_no=None, col_no=None,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
    ]
    rows = suggest_locations(sku, locations, [], top_n=4)
    marked = [row for row in rows if "LOCATION_CODE_FALLBACK" in row.matched_strategies]
    assert {row.location_code for row in marked} == {"C-01", "D-01"}
    assert all(any("其中 2 个库位坐标缺失" in risk for risk in row.risks) for row in rows)


# ---------------- 第22轮审查：跨波累计边界披露 / id 缺失可发现性 ----------------

def _boundary_orders(count: int):
    from datetime import timedelta
    from app.domain.models import OutboundOrder
    return [
        OutboundOrder(id=i + 1, order_no=f"BW-{count}-{i}", priority=1,
                      plan_time=BASE + timedelta(minutes=i))
        for i in range(count)
    ]


def test_cross_wave_boundary_exists_in_max_wave_mode():
    """回退模式 max_wave 下，18 单 6 紧急单全未靠前仍可反超漏单（边界被锁定）。"""
    from app.analytics.objective import wave_objective

    assert "uncovered_weight_mode" in wave_objective.__doc__
    assert "max_wave" in wave_objective.__doc__
    assert "紧急单 ≥6" in wave_objective.__doc__
    assert "总单量 ≥18" in wave_objective.__doc__

    mode = {"uncovered_weight_mode": "max_wave"}
    orders = _boundary_orders(18)
    # A：漏 1 个普通单(id=18)，6 个紧急单全在第一波
    a = wave_objective([
        {"orders": [{"id": i} for i in range(1, 7)], "stop_count": 18},
        {"orders": [{"id": i} for i in range(7, 18)], "stop_count": 0},
    ], orders, max_orders_per_wave=5, params=mode)
    # B：不漏单，6 个紧急单全部排在后续波
    b = wave_objective([
        {"orders": [{"id": i} for i in range(7, 19)], "stop_count": 18},
        {"orders": [{"id": i} for i in range(1, 7)], "stop_count": 0},
    ], orders, max_orders_per_wave=5, params=mode)
    assert a["uncovered"] == 1 and a["deadline_risk"] == 0
    assert b["uncovered"] == 0 and b["deadline_risk"] == 6
    assert a["weights"]["uncovered_weight_mode"] == "max_wave"
    assert a["weights"]["uncovered"] == 16.0
    assert b["score"] > a["score"], "max_wave 跨波反超边界未复现"
    assert "边界" in a["unit_note"] and "可反超" in a["unit_note"]
    assert "ceil(16/3)=6" in a["unit_note"] and "总单量 ≥18" in a["unit_note"]

    # 17 单 → 17//3=5 个紧急单 → 5×3=15 <16，不触发（总单量必须 ≥18）
    late17 = wave_objective([
        {"orders": [{"id": i} for i in range(6, 18)], "stop_count": 17},
        {"orders": [{"id": i} for i in range(1, 6)], "stop_count": 0},
    ], _boundary_orders(17), max_orders_per_wave=5, params=mode)
    assert late17["deadline_risk"] == 5
    assert late17["deadline_risk"] * 3 < late17["weights"]["uncovered"]


def test_uncovered_always_most_expensive_in_total_urgent_mode():
    """选①精确：18 单 6 紧急单全未靠前也压不过漏 1 单——漏单永远最贵。"""
    from app.analytics.objective import wave_objective

    orders = _boundary_orders(18)
    late = wave_objective([
        {"orders": [{"id": i} for i in range(7, 19)], "stop_count": 18},
        {"orders": [{"id": i} for i in range(1, 7)], "stop_count": 0},
    ], orders, max_orders_per_wave=5)
    missing = wave_objective([
        {"orders": [{"id": i} for i in range(1, 7)], "stop_count": 18},
        {"orders": [{"id": i} for i in range(7, 18)], "stop_count": 0},
    ], orders, max_orders_per_wave=5)
    assert late["weights"]["uncovered_weight_mode"] == "total_urgent"
    assert late["weights"]["max_urgent_count"] == 6
    assert late["weights"]["uncovered"] == 19.0
    assert late["deadline_risk"] == 6 and missing["uncovered"] == 1
    # 全局未靠前 3×6=18 < 漏单基价 19：漏单方案 score 必须更差
    assert missing["score"] > late["score"], "total_urgent 下漏单不再是永远最贵"
    assert "漏单永远最贵" in late["unit_note"]


def test_objective_default_mode_is_total_urgent():
    """不传 params 时默认 total_urgent；未知 mode 也安全回落到该默认值。"""
    from app.analytics.objective import wave_objective
    from app.domain.models import OutboundOrder

    orders = [OutboundOrder(id=1, order_no="DM-1", priority=1)]
    payload = [{"orders": [{"id": 1}], "stop_count": 1}]
    default_obj = wave_objective(payload, orders)
    assert default_obj["weights"]["uncovered_weight_mode"] == "total_urgent"
    unknown_obj = wave_objective(payload, orders, params={"uncovered_weight_mode": "BOGUS"})
    assert unknown_obj["weights"]["uncovered_weight_mode"] == "total_urgent"
    assert unknown_obj["score"] == default_obj["score"]


def test_self_over_capacity_logs_missing_id(caplog):
    """P3：id=None 订单无法进入豁免集，必须打 warning 让数据问题可被发现。"""
    import logging
    from app.algorithms.wave import self_over_capacity_order_ids
    from app.domain.models import OutboundOrder

    valid = OutboundOrder(id=1, order_no="OK")
    broken = OutboundOrder.model_construct(id=None, order_no="BROKEN")
    with caplog.at_level(logging.WARNING, logger="app.algorithms.wave"):
        exempt = self_over_capacity_order_ids([valid, broken], {"max_quantity": "50"})
    assert exempt == set()
    assert any("1/2 张订单 id 缺失" in rec.message for rec in caplog.records)
    assert any("无法加入超容量豁免集" in rec.message for rec in caplog.records)


# ---------------- 第24轮审查：max_urgent 来源可追溯 / 下限语义披露 ----------------

def test_weights_trace_plan_time_source_computed_vs_floor():
    """同为 max_urgent=1，须区分「3 单 plan_time 实际算出」与「0 单下限兜底」。"""
    from datetime import timedelta
    from app.analytics.objective import wave_objective
    from app.domain.models import OutboundOrder

    def orders_with_plan_time(n):
        return [
            OutboundOrder(id=i + 1, order_no=f"PT-{n}-{i}", priority=1,
                          plan_time=BASE + timedelta(minutes=i))
            for i in range(n)
        ]

    def orders_no_plan_time(n):
        return [OutboundOrder(id=i + 1, order_no=f"NP-{n}-{i}", priority=1) for i in range(n)]

    def weights_of(orders):
        payload = [{"orders": [{"id": o.id} for o in orders], "stop_count": 1}]
        return wave_objective(payload, orders)["weights"]

    # 0 单 plan_time → 0//3=0 → floor 兜底到 1，权重落下限 5
    w0 = weights_of(orders_no_plan_time(6))
    assert w0["plan_time_order_count"] == 0
    assert w0["urgent_source"] == "floor"
    assert w0["max_urgent_count"] == 1 and w0["uncovered"] == 5.0
    assert w0["weight_floor_applied"] is True

    # 2 单 plan_time → 2//3=0 → 仍 floor
    w2 = weights_of(orders_with_plan_time(2))
    assert w2["plan_time_order_count"] == 2 and w2["urgent_source"] == "floor"

    # 3 单 plan_time → 3//3=1 → computed（同样 max_urgent=1，但来源不同）
    w3 = weights_of(orders_with_plan_time(3))
    assert w3["plan_time_order_count"] == 3 and w3["urgent_source"] == "computed"
    assert w3["max_urgent_count"] == 1 and w3["uncovered"] == 5.0

    # 6 单 plan_time → 6//3=2 → computed，权重 7，下限不触发
    w6 = weights_of(orders_with_plan_time(6))
    assert w6["plan_time_order_count"] == 6 and w6["urgent_source"] == "computed"
    assert w6["max_urgent_count"] == 2 and w6["uncovered"] == 7.0
    assert w6["weight_floor_applied"] is False


def test_objective_discloses_weight_floor_semantics():
    """docstring/unit_note 说明下限 5 与 deadline 无关，且 max_wave 从不触发下限。"""
    from app.analytics.objective import wave_objective
    from app.domain.models import OutboundOrder

    doc = wave_objective.__doc__
    assert "下限 5 语义" in doc and "与 deadline 无关" in doc
    assert "plan_time_order_count" in doc and "urgent_source" in doc
    assert "下限 5 从不触发" in doc

    small = wave_objective(
        [{"orders": [{"id": 1}], "stop_count": 1}],
        [OutboundOrder(id=1, order_no="F-1", priority=1)],
    )
    assert "plan_time 订单 0 单" in small["unit_note"]
    assert "来源 floor" in small["unit_note"]
    assert "小批次权重落在下限 5" in small["unit_note"]
    assert "与 deadline 无关" in small["unit_note"]

    large = wave_objective(
        [{"orders": [{"id": i} for i in range(1, 19)], "stop_count": 18}],
        _boundary_orders(18),
    )
    assert "来源 computed" in large["unit_note"]
    assert "小批次权重落在下限 5" not in large["unit_note"]
