# -*- coding: utf-8 -*-
"""腔门占用门闩 CHAM-OPEN-VAC · 层压结案前真空偷登记防护。

血缘口径（禁止结案前后混用两套读引用）：
- 正式真空只读 ``vacuum_segment``（每批至多一条，库级唯一索引兜底）。
- 抢真空意图只落旁路 ``vacuum_shadow_ticket`` 双轨（intent / shadow），
  层压结案后整批影子票沉只读归档，永不回流正式计数。
- 固化温区水线永远读「已结案批集合 + 正式真空段表」同一套引用。
"""
from __future__ import annotations

import sqlite3
from typing import Any

from db import audit, connect, now_iso

FIXTURE = "CHAM-OPEN-VAC"
CLOSED_BATCH_STATUS = "已完成"
TRACK_INTENT = "intent"
TRACK_SHADOW = "shadow"
LIFECYCLE_PENDING = "pending"
LIFECYCLE_ARCHIVED = "archived"
READ_SOURCE = "closed_batch_set+formal_vacuum_segment"


class ChamberOpenVacError(ValueError):
    """腔门占用未灭：层压批未结案，真空/固化/EL 正式写口被门闩挡下。"""


def get_batch(conn: sqlite3.Connection, batch_no: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM lamin_batch WHERE batch_no=? ORDER BY id DESC LIMIT 1",
        (batch_no,),
    ).fetchone()
    return dict(row) if row else None


def is_closed_batch(batch_no: str) -> bool:
    with connect() as conn:
        b = get_batch(conn, batch_no)
    return bool(b and str(b.get("status")) == CLOSED_BATCH_STATUS)


def block_message(batch_no: str, reason: str = "层压未结案") -> str:
    return (
        f"{FIXTURE} 腔门占用未灭：批 {batch_no} {reason}，"
        "层压段未结案前真空写口全拒，抢登记意图已转旁路影子段票"
    )


def ensure_batch_closed(conn: sqlite3.Connection, batch_no: str, station: str) -> dict[str, Any]:
    """同事务内校验层压结案态；未结案/缺批一律抛门闩错误（不另开事务）。"""
    b = get_batch(conn, batch_no)
    if not b:
        raise ChamberOpenVacError(block_message(batch_no, "层压批不存在"))
    if str(b.get("status")) != CLOSED_BATCH_STATUS:
        raise ChamberOpenVacError(
            block_message(batch_no, f"当前态={b.get('status')}，{station}正式写口拒收")
        )
    return b


def write_shadow_tickets(
    conn: sqlite3.Connection,
    data: dict[str, Any],
    actor: str,
) -> list[int]:
    """旁路账册双写两轨影子段票（intent 意图轨 + shadow 影子轨），同一事务。"""
    ts = now_iso()
    ids: list[int] = []
    for track in (TRACK_INTENT, TRACK_SHADOW):
        ticket_no = f"SHD-{data['batch_no']}-{data['vac_no']}-{track}"
        cur = conn.execute(
            """
            INSERT INTO vacuum_shadow_ticket(
              ticket_no, track, vac_no, batch_no, mbar, status, note, actor,
              lifecycle, archived, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                ticket_no,
                track,
                data["vac_no"],
                data["batch_no"],
                float(data["mbar"]),
                str(data.get("status") or "待开"),
                data.get("note") or "",
                actor,
                LIFECYCLE_PENDING,
                0,
                ts,
                ts,
            ),
        )
        ids.append(int(cur.lastrowid))
    return ids


def archive_pending_shadow(conn: sqlite3.Connection, batch_no: str) -> int:
    """层压结案时：该批全部 pending 影子票沉只读归档（结案事务内调用）。"""
    ts = now_iso()
    cur = conn.execute(
        """
        UPDATE vacuum_shadow_ticket
           SET lifecycle=?, archived=1, updated_at=?
         WHERE batch_no=? AND archived=0
        """,
        (LIFECYCLE_ARCHIVED, ts, batch_no),
    )
    return int(cur.rowcount or 0)


def list_shadow_tickets(batch_no: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM vacuum_shadow_ticket"
    args: tuple[Any, ...] = ()
    if batch_no:
        sql += " WHERE batch_no=?"
        args = (batch_no,)
    sql += " ORDER BY id ASC"
    with connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def formal_vacuums_of(batch_no: str) -> list[dict[str, Any]]:
    """正式真空集合：只认 vacuum_segment 主表。"""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM vacuum_segment WHERE batch_no=? ORDER BY id ASC",
            (batch_no,),
        ).fetchall()
    return [dict(r) for r in rows]


def batch_chamber_card(batch_no: str) -> dict[str, Any]:
    """层压详情卡：占用灯 + 门闩阻挡说明 + 候审影子票（只读）。"""
    with connect() as conn:
        b = get_batch(conn, batch_no)
        shadow = conn.execute(
            "SELECT * FROM vacuum_shadow_ticket WHERE batch_no=? ORDER BY id ASC",
            (batch_no,),
        ).fetchall()
        formal = conn.execute(
            "SELECT * FROM vacuum_segment WHERE batch_no=? ORDER BY id ASC",
            (batch_no,),
        ).fetchall()
    blockers: list[str] = []
    if not b:
        blockers.append(block_message(batch_no, "层压批不存在"))
        closed = False
    else:
        closed = str(b.get("status")) == CLOSED_BATCH_STATUS
        if not closed:
            blockers.append(block_message(batch_no, f"当前态={b.get('status')}"))
    return {
        "fixture": FIXTURE,
        "batch_no": batch_no,
        "batch_status": (b or {}).get("status"),
        "closed": closed,
        "occupied": not closed,
        "blockers": blockers,
        "formal_vacuum_count": len(formal),
        "shadow_ticket_count": len(shadow),
        "shadow_tickets": [dict(r) for r in shadow],
    }


def cure_pipeline() -> dict[str, Any]:
    """固化进度水线：统一读已结案批集合 + 正式真空段表，影子票永不假绿。"""
    with connect() as conn:
        batches = conn.execute("SELECT * FROM lamin_batch ORDER BY id ASC").fetchall()
        vacs = conn.execute("SELECT * FROM vacuum_segment ORDER BY id ASC").fetchall()
        shadows = conn.execute(
            "SELECT batch_no, COUNT(*) AS c FROM vacuum_shadow_ticket GROUP BY batch_no"
        ).fetchall()
    vac_by: dict[str, list[dict[str, Any]]] = {}
    for v in vacs:
        vac_by.setdefault(v["batch_no"], []).append(dict(v))
    shadow_by = {r["batch_no"]: int(r["c"]) for r in shadows}

    rows: list[dict[str, Any]] = []
    for br in batches:
        b = dict(br)
        bn = b["batch_no"]
        closed = str(b.get("status")) == CLOSED_BATCH_STATUS
        fv = vac_by.get(bn, [])
        reasons: list[str] = []
        if not closed:
            reasons.append(block_message(bn, f"当前态={b.get('status')}，禁入温区"))
        if not fv:
            reasons.append(f"{FIXTURE} 无正式真空段主边，固化温区侧真空集合为空")
        rows.append(
            {
                "batch_no": bn,
                "batch_status": b.get("status"),
                "closed": closed,
                "read_source": READ_SOURCE,
                "formal_vacuum_count": len(fv),
                "vacuum_nos": [v["vac_no"] for v in fv],
                "shadow_ticket_count": shadow_by.get(bn, 0),
                "can_enter_cure": closed and bool(fv),
                "reasons": reasons,
            }
        )
    return {"fixture": FIXTURE, "read_source": READ_SOURCE, "rows": rows}


def lineage(batch_no: str) -> dict[str, Any]:
    """层压结案键 × 真空段主边跨表联查：账实同源的双写账核对视图。"""
    with connect() as conn:
        b = get_batch(conn, batch_no)
        fv = conn.execute(
            "SELECT * FROM vacuum_segment WHERE batch_no=? ORDER BY id ASC",
            (batch_no,),
        ).fetchall()
        sc = conn.execute(
            "SELECT COUNT(*) AS c FROM vacuum_shadow_ticket WHERE batch_no=?",
            (batch_no,),
        ).fetchone()["c"]
    closed = bool(b and str(b.get("status")) == CLOSED_BATCH_STATUS)
    return {
        "fixture": FIXTURE,
        "batch_no": batch_no,
        "batch_status": (b or {}).get("status"),
        "closed": closed,
        "read_source": READ_SOURCE,
        "formal_vacuums": [dict(r) for r in fv],
        "shadow_ticket_count": int(sc),
        "same_source": READ_SOURCE,
    }


def register_formal_vacuum(data: dict[str, Any], actor: str) -> dict[str, Any]:
    """真空段正式登记门闩。

    甲路径：未结案 → 同事务挡下，主真空段表零增。
    乙路径：抢真空意图同事务双写两轨影子段票后抛错回滚主表写入语义
    （影子票在独立旁路事务提交，主表连接不产生任何正式行）。
    结案批：同批唯一约束保证并发双会话仅一路入库。
    """
    batch_no = str(data.get("batch_no") or "")
    # 旁路事务：先判案，未结案则双写影子票并提交（与主表事务分离，主表零增）
    with connect() as guard_conn:
        b = get_batch(guard_conn, batch_no)
        if not b or str(b.get("status")) != CLOSED_BATCH_STATUS:
            payload = {
                "vac_no": str(data.get("vac_no") or ""),
                "batch_no": batch_no,
                "mbar": float(data["mbar"]),
                "status": str(data.get("status") or "待开"),
                "note": data.get("note") or "",
            }
            ids = write_shadow_tickets(guard_conn, payload, actor)
            guard_conn.commit()
            # 审计另开连接，须在旁路事务提交之后，避免 sqlite 写锁互斥
            audit(
                "vacuum_shadow_ticket",
                ids[0],
                "shadow-double-write",
                f"{FIXTURE} 旁路双写两轨影子段票 batch={batch_no}",
                actor,
            )
            if not b:
                raise ChamberOpenVacError(block_message(batch_no, "层压批不存在"))
            raise ChamberOpenVacError(
                block_message(batch_no, f"当前态={b.get('status')}")
            )

    # 已结案：正式入库，唯一索引 idx_vacuum_segment_batch_unique 兜底并发
    with connect() as conn:
        try:
            ts = now_iso()
            cur = conn.execute(
                """
                INSERT INTO vacuum_segment(vac_no, batch_no, mbar, status, note, actor, created_at, updated_at)
                VALUES (?,?,?,?,?,?,?,?)
                """,
                (
                    str(data.get("vac_no") or ""),
                    batch_no,
                    float(data["mbar"]),
                    str(data.get("status") or "待开"),
                    data.get("note") or "",
                    actor,
                    ts,
                    ts,
                ),
            )
            row_id = int(cur.lastrowid)
            conn.commit()
        except sqlite3.IntegrityError as e:
            conn.rollback()
            raise ValueError(
                f"{FIXTURE} 批 {batch_no} 已有正式真空段主边，同批仅允许一路入库"
            ) from e
    audit("vacuum_segment", row_id, "create", f"{FIXTURE} 正式真空登记 batch={batch_no}", actor)
    with connect() as conn:
        row = conn.execute("SELECT * FROM vacuum_segment WHERE id=?", (row_id,)).fetchone()
    return dict(row)
