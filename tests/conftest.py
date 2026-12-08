# -*- coding: utf-8 -*-
"""夹具 CHAM-OPEN-VAC · 公共环境。

每个测试拿到独立 sqlite 目录；backend 加入 sys.path；启动后清理登录会话。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


@pytest.fixture()
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("PVLAMIN_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("LAB_FRONTEND", str(FRONTEND))
    # 每个用例独立模块态（auth 会话等）
    for name in list(sys.modules):
        if name == "db" or name.startswith("services") or name in {"auth", "seed", "http_core", "session_util"}:
            sys.modules.pop(name, None)
    from db import connect as _connect  # noqa: E402
    from auth import ensure_users  # noqa: E402
    from seed import seed_data  # noqa: E402

    ensure_users()
    seed_data()

    from services import batches_svc, vacuums_svc, cures_svc, els_svc  # noqa: E402

    class _Lab:
        connect = staticmethod(_connect)
        batches = batches_svc
        vacuums = vacuums_svc
        cures = cures_svc
        els = els_svc

        def make_open_batch(self, batch_no: str = "BATC-OPEN-1"):
            return batches_svc.create_item(
                {"batch_no": batch_no, "layout_no": "LAYO-X", "stack_pcs": 24, "status": "试压"},
                "dispatcher",
            )

        def close_batch(self, batch_no: str):
            rows = batches_svc.list_items(500)
            bid = next(r["id"] for r in rows if r["batch_no"] == batch_no)
            return batches_svc.update_status(bid, "已完成", "dispatcher")

        def vac_payload(self, batch_no: str, vac_no: str = "VAC-OPEN-1"):
            return {"vac_no": vac_no, "batch_no": batch_no, "mbar": 2.5, "status": "待开"}

    return _Lab()


@pytest.fixture()
def write_token(lab):
    """dispatcher 写权限会话 token（每次重新登录，模拟双会话时调两次）。"""
    from auth import login

    return login("dispatcher", "pvlamin")
