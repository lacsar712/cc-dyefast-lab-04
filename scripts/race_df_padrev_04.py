# -*- coding: utf-8 -*-
"""race_df_padrev_04 · 双会话/双线程同刻回退同一已落布轧车。

用法（需先起服务或直接用服务层）：
  python race_df_padrev_04.py --http http://127.0.0.1:13400   # 打 HTTP 两端
  python race_df_padrev_04.py --svc                            # 直接并发调用服务层

判定：轧染中行数不得增加；轧车保持已落布；切流锁只烙一次；
      每份回退档各留一条拒因（同窗双份）。
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def run_svc(item_id: int) -> dict:
    from services import pad_svc
    from db import connect

    item = pad_svc.get_item(item_id)
    if not item or item["status"] != "已落布":
        return {"error": f"轧车 {item_id} 非已落布：{item and item['status']}"}
    before = _running_count()
    barrier = threading.Barrier(2)
    results: dict[str, list[str]] = {"ok": [], "refused": []}

    def worker(tag: str) -> None:
        barrier.wait()
        try:
            pad_svc.update_status(item_id, "轧染中", f"disp-{tag}")
            results["ok"].append(tag)
        except ValueError as exc:
            results["refused"].append(f"{tag}:{exc}")

    threads = [threading.Thread(target=worker, args=(t,)) for t in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    after = pad_svc.get_item(item_id)
    after_running = _running_count()
    ledger = _ledger(item_id)
    passed = (
        after and after["status"] == "已落布"
        and after_running == before
        and len(results["ok"]) == 0
        and len(results["refused"]) == 2
        and sum(1 for r in ledger if r["decision"] == "lock") == 1
        and sum(1 for r in ledger if r["decision"] == "refuse") >= 2
    )
    return {
        "passed": bool(passed),
        "pad_id": item_id,
        "status_after": after and after["status"],
        "running_before": before,
        "running_after": after_running,
        "ok": results["ok"],
        "refused": results["refused"],
        "ledger": ledger,
    }


def _running_count() -> int:
    from db import connect
    with connect() as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM pad_run WHERE status='轧染中'").fetchone()["c"])


def _ledger(item_id: int) -> list[dict]:
    from db import connect
    with connect() as conn:
        rows = conn.execute(
            "SELECT decision, from_status, to_status, reason FROM dye_cut_ledger WHERE pad_run_id=? ORDER BY id",
            (item_id,)).fetchall()
    return [dict(r) for r in rows]


def run_http(base: str, pad_id: int, login: str = "dispatcher", password: str = "dyefast") -> dict:
    import urllib.request
    import urllib.error
    import http.cookiejar

    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def call(method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with opener.open(req) as resp:
                return resp.status, json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode() or "{}")

    code, _ = call("POST", "/api/login", {"username": login, "password": password})
    if code != 200:
        return {"error": f"登录失败 {code}"}
    _, detail = call("GET", f"/api/pads/detail/{pad_id}")
    if detail.get("item", {}).get("status") != "已落布":
        return {"error": f"轧车非已落布：{detail}"}

    _, before_list = call("GET", "/api/pads/list")
    before = sum(1 for r in before_list.get("items", []) if r["status"] == "轧染中")
    barrier = threading.Barrier(2)
    results: dict[str, list] = {"ok": [], "refused": []}

    def worker(tag: str) -> None:
        barrier.wait()
        code, data = call("POST", f"/api/pads/{pad_id}/status", {"status": "轧染中"})
        if code == 200:
            results["ok"].append(tag)
        else:
            results["refused"].append({"tag": tag, "code": code, "detail": data.get("detail")})

    threads = [threading.Thread(target=worker, args=(t,)) for t in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    _, after_detail = call("GET", f"/api/pads/detail/{pad_id}")
    _, after_list = call("GET", f"/api/pads/list")
    after_running = sum(1 for r in after_list.get("items", []) if r["status"] == "轧染中")
    item = after_detail.get("item", {})
    passed = (item.get("status") == "已落布" and after_running == before
              and len(results["ok"]) == 0 and len(results["refused"]) == 2)
    return {"passed": passed, "pad_id": pad_id, "status_after": item.get("status"),
            "running_before": before, "running_after": after_running,
            "ok": results["ok"], "refused": results["refused"],
            "revert_gate": after_detail.get("revert_gate")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--http", default=None)
    ap.add_argument("--svc", action="store_true")
    ap.add_argument("--pad-id", type=int, default=1)
    args = ap.parse_args()
    if args.http:
        out = run_http(args.http, args.pad_id)
    elif args.svc:
        out = run_svc(args.pad_id)
    else:
        ap.error("须给 --http 或 --svc")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
