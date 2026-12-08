# -*- coding: utf-8 -*-
"""夹具 CHAM-OPEN-VAC · 争用：同一未结案批两名真空员并发抢登记仅一路入库。

失败测：同一未结案批双会话开真空。
覆盖层压占用塔、真空段表、固化水线三处红，禁止单点救齐。
"""
from __future__ import annotations

import threading

import pytest


def _try_create(vacuums_svc, payload, actor, sink):
    try:
        item = vacuums_svc.create_item(payload, actor)
        sink["ok"].append(item)
    except Exception as e:  # noqa: BLE001
        sink["err"].append(str(e))


def test_two_operators_concurrent_open_batch_both_blocked(lab):
    """未结案批双会话并发：两路正式写口全拒，主表零增，影子票各双写。"""
    lab.make_open_batch("BATC-R1")
    base = len(lab.vacuums.list_items(500))

    sink = {"ok": [], "err": []}
    threads = [
        threading.Thread(
            target=_try_create,
            args=(lab.vacuums, lab.vac_payload("BATC-R1", "VAC-R1-1"), "vac-r-1", sink),
        ),
        threading.Thread(
            target=_try_create,
            args=(lab.vacuums, lab.vac_payload("BATC-R1", "VAC-R1-2"), "vac-r-2", sink),
        ),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sink["ok"] == []
    assert len(sink["err"]) == 2
    assert all("CHAM-OPEN-VAC" in m for m in sink["err"])
    assert len(lab.vacuums.list_items(500)) == base

    from services.chamber_guard import list_shadow_tickets

    tickets = list_shadow_tickets("BATC-R1")
    assert len(tickets) == 4  # 两路意图 × 双轨
    assert sorted(t["track"] for t in tickets) == ["intent", "intent", "shadow", "shadow"]


def test_two_operators_concurrent_closed_batch_only_one_wins(lab):
    """结案批并发抢登记：仅允许一路入库，另一路被唯一约束挡下，正式行恰一条。"""
    lab.make_open_batch("BATC-R2")
    lab.close_batch("BATC-R2")
    base = len(lab.vacuums.list_items(500))

    sink = {"ok": [], "err": []}
    threads = [
        threading.Thread(
            target=_try_create,
            args=(lab.vacuums, lab.vac_payload("BATC-R2", "VAC-R2-1"), "vac-r-1", sink),
        ),
        threading.Thread(
            target=_try_create,
            args=(lab.vacuums, lab.vac_payload("BATC-R2", "VAC-R2-2"), "vac-r-2", sink),
        ),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(sink["ok"]) == 1
    assert len(sink["err"]) == 1
    rows = [r for r in lab.vacuums.list_items(500) if r["batch_no"] == "BATC-R2"]
    assert len(rows) == 1
    assert len(lab.vacuums.list_items(500)) == base + 1


def test_three_reds_together_occupancy_table_pipeline(lab):
    """三红同夹具：层压占用塔、真空段表、固化水线对同一未结案批口径一致。"""
    lab.make_open_batch("BATC-R3")
    with pytest.raises(Exception):
        lab.vacuums.create_item(lab.vac_payload("BATC-R3", "VAC-R3"), "vac-r3")

    from services.chamber_guard import batch_chamber_card, cure_pipeline

    # 红一：层压占用塔仍示占用
    card = batch_chamber_card("BATC-R3")
    assert card["closed"] is False
    assert card["occupied"] is True

    # 红二：真空段表无正式行
    assert [r for r in lab.vacuums.list_items(500) if r["batch_no"] == "BATC-R3"] == []

    # 红三：固化水线不放行、不假绿
    pipe_row = next(r for r in cure_pipeline()["rows"] if r["batch_no"] == "BATC-R3")
    assert pipe_row["can_enter_cure"] is False
    assert pipe_row["formal_vacuum_count"] == 0


def test_http_double_session_open_batch(lab):
    """结案前真空并发双请求脚本（HTTP 同进程双会话）：两路 409，正式表零增。"""
    from auth import login
    from http_core import handle

    lab.make_open_batch("BATC-R4")
    base = len(lab.vacuums.list_items(500))
    token1 = login("dispatcher", "pvlamin")
    token2 = login("dispatcher", "pvlamin")
    assert token1 != token2

    results = []

    def _fire(token, vac_no):
        st, body, *_ = handle(
            "POST",
            "/api/vacuums",
            {"vac_no": vac_no, "batch_no": "BATC-R4", "mbar": 2.5, "status": "待开"},
            {},
            {"X-Pvlamin-Token": token},
        )
        results.append((st, body.decode("utf-8")))

    ts = [
        threading.Thread(target=_fire, args=(token1, "VAC-R4-1")),
        threading.Thread(target=_fire, args=(token2, "VAC-R4-2")),
    ]
    for t in ts:
        t.start()
    for t in ts:
        t.join()

    assert all(st == 409 for st, _ in results)
    assert all("CHAM-OPEN-VAC" in b for _, b in results)
    assert len(lab.vacuums.list_items(500)) == base
