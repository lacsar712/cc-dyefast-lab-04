# -*- coding: utf-8 -*-
"""DF-F04 rev B · dye_gate 联读：轧染齐套灯不得把已落布涂成可回退。

失败现象（改前应为红）：
  落布旗与轧染列表对不上；齐套灯把 已落布 判成可回退；
  snapshot 把 已落布/轧染中 并成一行。
"""
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import pytest

from seed import seed_data
from db import ensure_db, now_iso
from db import connect
from services import dye_gate


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DYEFAST_DATA", str(tmp_path))
    ensure_db()
    seed_data()
    return tmp_path


def test_fallen_pad_lamp_marks_not_revertible(env):
    gate = dye_gate.pad_revert_gate("LOT-靛蓝07")
    assert gate["ok"] is False
    assert gate["revertible"] is False
    assert "已落布" in gate["reason"]

    snap = dye_gate.snapshot("LOT-靛蓝07")
    assert snap["flags"]["pad_ok"] is True      # 落布旗仍为已落布
    assert snap["flags"]["pad_revertible"] is False

    running_gate = dye_gate.pad_revert_gate("LOT-靛青19")  # PAD-03 轧染中
    assert running_gate["ok"] is True


def test_stage_matrix_lamp_not_green_for_fallen(env):
    for row in dye_gate.stage_matrix("LOT-靛蓝07"):
        if row["stage"] == "轧染开车":
            assert row["status"] == "已落布"
            assert row["revertible"] is False
            break
    else:
        pytest.fail("stage_matrix 缺轧染开车行")


def test_pad_reads_split_fallen_and_running(env):
    """同批若出现一条影子轧染中，落布读与开车读必须拆开、不得并成一行。"""
    ts = now_iso()
    with connect() as conn:
        conn.execute(
            "INSERT INTO pad_run(run_no, lot_no, recipe_no, speed_mpm, status, note, actor, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            ("PAD-SHADOW-07", "LOT-靛蓝07", "RC-靛蓝-A", 26.0, "轧染中", "shadow", "shadow", ts, ts),
        )
        conn.commit()

    snap = dye_gate.snapshot("LOT-靛蓝07")
    fallen = snap["pad_fallen"]
    running = snap["pad_running"]
    assert fallen and fallen["run_no"] == "PAD-01" and fallen["status"] == "已落布"
    assert running and running["run_no"] == "PAD-SHADOW-07" and running["status"] == "轧染中"
    assert fallen["id"] != running["id"]          # 两条引用拆开，不并成一行
    assert snap["flags"]["pad_ok"] is True        # 落布旗只认已落布行，不被影子行冲掉
    assert dye_gate.pad_revert_gate("LOT-靛蓝07")["ok"] is False
