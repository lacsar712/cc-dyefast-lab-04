# -*- coding: utf-8 -*-
"""DF-F04 rev C · 争用：同一轧车两端同时回退，须一端成、一端拒，不得双份轧染中。

失败现象（改前应为红）：
  两个并发请求都写成功 → 叠出双份轧染中；或两端都拒（无一成）。
"""
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import threading

import pytest

from seed import seed_data
from db import connect, ensure_db
from services import pad_svc


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DYEFAST_DATA", str(tmp_path))
    ensure_db()
    seed_data()
    return tmp_path


def _race(item_id: int, status: str, rounds: int = 12) -> dict:
    barrier = threading.Barrier(2)
    results: dict[str, list[str]] = {"ok": [], "refused": []}

    def worker(tag: str) -> None:
        barrier.wait()
        try:
            pad_svc.update_status(item_id, status, f"disp-{tag}")
            results["ok"].append(tag)
        except ValueError as exc:
            results["refused"].append(f"{tag}:{exc}")

    a = threading.Thread(target=worker, args=("a",))
    b = threading.Thread(target=worker, args=("b",))
    a.start(); b.start(); a.join(); b.join()
    return results


def test_same_pad_concurrent_revert_both_refused(env):
    item = pad_svc.get_item(1)  # 已落布
    assert item["status"] == "已落布"
    res = _race(item["id"], "轧染中")
    assert len(res["ok"]) == 0, f"已落布两端回退都不得成功：{res}"
    assert len(res["refused"]) == 2
    after = pad_svc.get_item(item["id"])
    assert after["status"] == "已落布"
    with connect() as conn:
        running = int(conn.execute(
            "SELECT COUNT(*) AS c FROM pad_run WHERE status='轧染中'").fetchone()["c"])
        locks = int(conn.execute(
            "SELECT COUNT(*) AS c FROM dye_cut_ledger WHERE pad_run_id=? AND decision='lock'",
            (item["id"],)).fetchone()["c"])
        refuses = int(conn.execute(
            "SELECT COUNT(*) AS c FROM dye_cut_ledger WHERE pad_run_id=? AND decision='refuse'",
            (item["id"],)).fetchone()["c"])
    assert running == 1          # 只有 PAD-03 一条轧染中，没有叠出双份
    assert locks == 1            # 切流锁只烙一次
    assert refuses == 2          # 同窗两份回退档各留一条拒因


def test_concurrent_replay_writes_one_refusal_per_attempt(env):
    """同一车多回合抢：每回合两端都拒，每份回退档各写一条拒因，锁不重复。"""
    item = pad_svc.get_item(1)
    rounds = 4
    for _ in range(rounds):
        res = _race(item["id"], "轧染中")
        assert len(res["ok"]) == 0
        assert len(res["refused"]) == 2
    with connect() as conn:
        rows = conn.execute(
            "SELECT decision, COUNT(*) AS c FROM dye_cut_ledger WHERE pad_run_id=? GROUP BY decision",
            (item["id"],)).fetchall()
    by = {r["decision"]: int(r["c"]) for r in rows}
    assert by.get("lock") == 1
    assert by.get("refuse") == rounds * 2
