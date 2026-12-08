# -*- coding: utf-8 -*-
"""夹具 CHAM-OPEN-VAC · 甲路径：未结案层压 → 真空段正式写口全拒（同事务零增）。

失败测甲：真空段正式行已落、层压仍示占用。
红期表现：create_item 不查层压结案态，正式行直接入库。
"""
from __future__ import annotations

import pytest


def test_open_batch_vacuum_formal_write_rejected(lab):
    """未结案批点真空：真空台正式分区零增，抛门闩错误并带 CHAM-OPEN-VAC 说明。"""
    batch = lab.make_open_batch("BATC-A1")
    before = len(lab.vacuums.list_items(500))

    with pytest.raises(Exception) as ei:
        lab.vacuums.create_item(lab.vac_payload("BATC-A1", "VAC-A1"), "vac-op-01")

    msg = str(ei.value)
    assert "CHAM-OPEN-VAC" in msg
    # 真空台 分区零增：正式表行数不变
    after = lab.vacuums.list_items(500)
    assert len(after) == before
    assert all(r["batch_no"] != "BATC-A1" for r in after)
    # 层压批仍示占用（结案标记持续，未被写口串改）
    b = next(r for r in lab.batches.list_items(500) if r["batch_no"] == "BATC-A1")
    assert b["status"] == batch["status"] != "已完成"


def test_block_message_lands_on_batch_detail_card(lab):
    """阻挡说明落在层压详情卡（按 batch_no 可查的门闩视图）。"""
    lab.make_open_batch("BATC-A2")
    with pytest.raises(Exception):
        lab.vacuums.create_item(lab.vac_payload("BATC-A2", "VAC-A2"), "vac-op-02")

    from services.chamber_guard import batch_chamber_card

    card = batch_chamber_card("BATC-A2")
    assert card["batch_no"] == "BATC-A2"
    assert card["closed"] is False
    joined = "|".join(card.get("blockers") or [])
    assert "CHAM-OPEN-VAC" in joined


def test_cure_zone_side_vacuum_set_empty_for_open_batch(lab):
    """固化温区席：未结案批的侧真空集合为空（无正式真空可挂靠）。"""
    lab.make_open_batch("BATC-A3")
    with pytest.raises(Exception):
        lab.vacuums.create_item(lab.vac_payload("BATC-A3", "VAC-A3"), "vac-op-03")

    from services.chamber_guard import cure_pipeline

    pipe = cure_pipeline()
    row = next(r for r in pipe["rows"] if r["batch_no"] == "BATC-A3")
    assert row["formal_vacuum_count"] == 0
    assert row["vacuum_nos"] == []
    assert row["can_enter_cure"] is False
    assert any("CHAM-OPEN-VAC" in x for x in row["reasons"])


def test_el_station_cannot_attach_open_batch(lab):
    """EL 工位不得挂靠未结案批。"""
    lab.make_open_batch("BATC-A4")
    with pytest.raises(Exception) as ei:
        lab.els.create_item(
            {"el_no": "EL-A4", "batch_no": "BATC-A4", "dark_pct": 1.2, "status": "待测"},
            "el-op-01",
        )
    assert "CHAM-OPEN-VAC" in str(ei.value)
    assert all(r["batch_no"] != "BATC-A4" for r in lab.els.list_items(500))


def test_closed_batch_vacuum_quota_unchanged_until_real_write(lab):
    """班长勾选（结案）本身不涨真空额度；结案后正式写口才放行且只增一条。"""
    lab.make_open_batch("BATC-A5")
    quota_before = lab.vacuums.summarize()["total"]
    lab.close_batch("BATC-A5")
    assert lab.vacuums.summarize()["total"] == quota_before

    item = lab.vacuums.create_item(lab.vac_payload("BATC-A5", "VAC-A5"), "vac-op-05")
    assert item["batch_no"] == "BATC-A5"
    assert lab.vacuums.summarize()["total"] == quota_before + 1


def test_cross_table_lineage_same_source_after_close(lab):
    """层压结案键与真空段主边跨表联查：账实同源，同事务内主边与血缘一致。"""
    lab.make_open_batch("BATC-A6")
    lab.close_batch("BATC-A6")
    lab.vacuums.create_item(lab.vac_payload("BATC-A6", "VAC-A6"), "vac-op-06")

    from services.chamber_guard import lineage

    link = lineage("BATC-A6")
    assert link["batch_no"] == "BATC-A6"
    assert link["batch_status"] == "已完成"
    assert link["closed"] is True
    assert [v["vac_no"] for v in link["formal_vacuums"]] == ["VAC-A6"]
    assert link["shadow_ticket_count"] == 0
