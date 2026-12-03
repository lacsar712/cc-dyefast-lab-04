# -*- coding: utf-8 -*-
"""DF-F04 rev A · pad_svc 回退写口：已落布不得回退轧染中。

失败现象（改前应为红）：
  调度点回退后 pad_run 正式列被写成 轧染中，且 轧染中 行数上涨，
  拒因不落账册、详情条无拒因。
"""
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import pytest

from seed import seed_data
from db import connect, ensure_db, count_table
from services import pad_svc


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DYEFAST_DATA", str(tmp_path))
    ensure_db()
    seed_data()
    return tmp_path


def _count_running() -> int:
    with connect() as conn:
        return int(conn.execute(
            "SELECT COUNT(*) AS c FROM pad_run WHERE status='轧染中'").fetchone()["c"])


def _ledger(pad_run_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM dye_cut_ledger WHERE pad_run_id=? ORDER BY id", (pad_run_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def test_fallen_pad_cannot_revert_to_running(env):
    item = pad_svc.get_item(1)  # PAD-01 · LOT-靛蓝07 · 已落布
    assert item["status"] == "已落布"
    before_running = _count_running()
    with pytest.raises(ValueError) as ei:
        pad_svc.update_status(item["id"], "轧染中", "dispatcher")
    assert "已落布" in str(ei.value) and "回退" in str(ei.value)

    after = pad_svc.get_item(item["id"])
    assert after["status"] == "已落布"          # 正式列不得上涨为轧染中
    assert _count_running() == before_running   # 轧染中行数不增


def test_refusal_is_burned_into_cut_ledger_and_detail_strip(env):
    item = pad_svc.get_item(1)
    with pytest.raises(ValueError):
        pad_svc.update_status(item["id"], "轧染中", "dispatcher")

    rows = _ledger(item["id"])
    decisions = [r["decision"] for r in rows]
    assert decisions.count("lock") == 1
    assert decisions.count("refuse") >= 1
    ref = next(r for r in rows if r["decision"] == "refuse")
    assert ref["from_status"] == "已落布" and ref["to_status"] == "轧染中"

    detail = pad_svc.get_item(item["id"])
    assert detail["locked"] is True
    assert "已落布" in (detail["refusal_reason"] or "")


def test_pad_list_reads_refusal_and_revertible(env):
    item = pad_svc.get_item(1)
    with pytest.raises(ValueError):
        pad_svc.update_status(item["id"], "轧染中", "dispatcher")

    rows = {r["id"]: r for r in pad_svc.list_items()}
    assert rows[item["id"]]["revertible"] is False
    assert "已落布" in (rows[item["id"]]["refusal_reason"] or "")
    # 未落布的车仍可正常回退，不被本链误伤
    other = pad_svc.get_item(3)  # PAD-03 · 轧染中
    assert other["revertible"] is True
