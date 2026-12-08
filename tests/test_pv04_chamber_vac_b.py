# -*- coding: utf-8 -*-
"""夹具 CHAM-OPEN-VAC · 乙路径：抢真空意图旁路账册双写两轨影子段票。

失败测乙：固化进度条误认未结案真空可进温区假绿。
要求：
- 未结案抢真空 → 主真空段表不改；旁路影子段票双写（意图轨/影子轨）两轨。
- 层压结案后固化改读已结案批集合；影子段沉只读归档。
- 禁止结案前后混用两套读引用。
"""
from __future__ import annotations

import pytest


def test_blocked_intent_writes_two_track_shadow_tickets(lab):
    """抢真空意图落旁路账册双写两轨，主真空段表不改。"""
    lab.make_open_batch("BATC-B1")
    main_before = len(lab.vacuums.list_items(500))

    with pytest.raises(Exception):
        lab.vacuums.create_item(lab.vac_payload("BATC-B1", "VAC-B1"), "vac-op-b1")

    # 主表零增
    assert len(lab.vacuums.list_items(500)) == main_before

    from services.chamber_guard import list_shadow_tickets

    tickets = list_shadow_tickets("BATC-B1")
    tracks = sorted(t["track"] for t in tickets)
    assert tracks == ["intent", "shadow"]
    for t in tickets:
        assert t["batch_no"] == "BATC-B1"
        assert t["vac_no"] == "VAC-B1"
        assert t["lifecycle"] == "pending"
        assert t["archived"] == 0


def test_shadow_tickets_never_counted_as_formal_vacuum(lab):
    """占用指示灯区、真空候审分镜、固化水线不得把影子票算作真空正式计数。"""
    lab.make_open_batch("BATC-B2")
    for i in range(2):
        with pytest.raises(Exception):
            lab.vacuums.create_item(
                lab.vac_payload("BATC-B2", f"VAC-B2-{i}"), f"vac-op-b2-{i}"
            )

    summary = lab.vacuums.summarize()
    assert summary["shadow_total"] >= 4  # 两次意图 × 双轨
    assert summary["total"] == summary["formal_total"]

    from services.chamber_guard import cure_pipeline

    row = next(r for r in cure_pipeline()["rows"] if r["batch_no"] == "BATC-B2")
    assert row["formal_vacuum_count"] == 0
    assert row["shadow_ticket_count"] == 4
    assert row["can_enter_cure"] is False


def test_cure_reads_closed_batch_set_only(lab):
    """固化改读已结案批集合：未结案批不可进温区，结案批凭正式真空可进。"""
    lab.make_open_batch("BATC-B3")
    with pytest.raises(Exception):
        lab.vacuums.create_item(lab.vac_payload("BATC-B3", "VAC-B3"), "vac-op-b3")

    # 未结案直接点固化 → 拒（假绿修复点）
    with pytest.raises(Exception) as ei:
        lab.cures.create_item(
            {"zone_no": "ZONE-B3", "batch_no": "BATC-B3", "hold_c": 145, "status": "升温中"},
            "cure-op-b3",
        )
    assert "CHAM-OPEN-VAC" in str(ei.value)

    # 结案 + 正式真空后才放行
    lab.close_batch("BATC-B3")
    lab.vacuums.create_item(lab.vac_payload("BATC-B3", "VAC-B3"), "vac-op-b3")
    zone = lab.cures.create_item(
        {"zone_no": "ZONE-B3", "batch_no": "BATC-B3", "hold_c": 145, "status": "升温中"},
        "cure-op-b3",
    )
    assert zone["batch_no"] == "BATC-B3"


def test_shadow_sinks_to_readonly_archive_after_close(lab):
    """层压结案后影子段沉只读归档；归档票不回流正式计数。"""
    lab.make_open_batch("BATC-B4")
    with pytest.raises(Exception):
        lab.vacuums.create_item(lab.vac_payload("BATC-B4", "VAC-B4"), "vac-op-b4")

    lab.close_batch("BATC-B4")

    from services.chamber_guard import list_shadow_tickets

    tickets = list_shadow_tickets("BATC-B4")
    assert len(tickets) == 2
    assert all(t["lifecycle"] == "archived" and t["archived"] == 1 for t in tickets)

    # 归档影子票不被正式计数引用
    summary = lab.vacuums.summarize()
    assert summary["formal_total"] == summary["total"]
    assert all(r["batch_no"] != "BATC-B4" for r in lab.vacuums.list_items(500))


def test_no_mixed_read_reference_before_and_after_close(lab):
    """禁止结案前后混用两套读引用：固化水线始终只认正式真空表 + 已结案集合。"""
    lab.make_open_batch("BATC-B5")
    with pytest.raises(Exception):
        lab.vacuums.create_item(lab.vac_payload("BATC-B5", "VAC-B5"), "vac-op-b5")

    from services.chamber_guard import cure_pipeline

    before = next(r for r in cure_pipeline()["rows"] if r["batch_no"] == "BATC-B5")
    assert before["read_source"] == "closed_batch_set+formal_vacuum_segment"
    assert before["can_enter_cure"] is False

    lab.close_batch("BATC-B5")
    lab.vacuums.create_item(lab.vac_payload("BATC-B5", "VAC-B5"), "vac-op-b5")
    after = next(r for r in cure_pipeline()["rows"] if r["batch_no"] == "BATC-B5")
    assert after["read_source"] == "closed_batch_set+formal_vacuum_segment"
    assert after["can_enter_cure"] is True
