# -*- coding: utf-8 -*-
"""真双线程邻签：并行探测槽甲/槽乙，禁串写到同一份 runs 元数据。"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from harness import spill_policy, timing_table

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
SLOT_A = "slot_a_baseline"
SLOT_B = "slot_b_neighbor"


def _probe_slot(name: str, tag: str) -> dict:
    """Isolate one slot book into its own run dir; no shared mutable globals."""
    book = timing_table.read_book(name)
    geo = spill_policy.geometry(name, book)
    h_active = int(book.get("h_active", spill_policy.H_ACTIVE))
    v_active = int(book.get("v_active", spill_policy.V_ACTIVE))
    out = RUNS / f"slot_{tag}"
    out.mkdir(parents=True, exist_ok=True)
    meta = out / "probe.txt"
    # Private sync-occupancy ledger for this side; the two sides must never
    # serialize into the same occupancy string.
    occ_string = (
        f"h={geo.h_eff},v={geo.v_eff},win={h_active}x{v_active},"
        f"cols={geo.h_cols},rows={geo.v_rows},occ={geo.overlap_pixels},"
        f"nom={h_active * v_active}"
    )
    lines = [
        f"slot={name}",
        f"title={book.get('title', name)}",
        f"h_total={book.get('h_total', '')}",
        f"v_total={book.get('v_total', '')}",
        f"active_pixels={book.get('active_pixels', '')}",
        f"sync_occ={occ_string}",
        f"thread={threading.current_thread().name}",
    ]
    meta.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # also keep a private copy of the book so neighbor cannot overwrite
    (out / "timing_book.copy").write_text(
        (ROOT / "data" / "fixtures" / name / "timing_book.txt").read_text(encoding="utf-8")
        if (ROOT / "data" / "fixtures" / name / "timing_book.txt").exists()
        else "",
        encoding="utf-8",
    )
    return {
        "name": name,
        "tag": tag,
        "book": book,
        "meta": meta,
        "ok": bool(book.get("h_total")) and bool(book.get("active_pixels")),
    }


def run_dual() -> bool:
    """
    Launch two probes on real OS threads. Pass only if:
    - both slots ready
    - active pixels disagree (so dual-listen fork has opposite ledgers)
    - each slot's private meta still matches its own book (no cross-write)
    """
    RUNS.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="scanord-slot") as pool:
        futs = {
            pool.submit(_probe_slot, SLOT_A, "a"): "a",
            pool.submit(_probe_slot, SLOT_B, "b"): "b",
        }
        for fut in as_completed(futs):
            tag = futs[fut]
            results[tag] = fut.result()

    a = results.get("a", {})
    b = results.get("b", {})
    if not a.get("ok") or not b.get("ok"):
        (RUNS / "dual_meta.txt").write_text("DUAL_FAIL not_ready\n", encoding="utf-8")
        return False

    ap = a["book"].get("active_pixels")
    bp = b["book"].get("active_pixels")
    disagree = ap != bp and bool(ap) and bool(bp)

    # anti-cross: private metas must still quote their own active pixels
    a_meta = (RUNS / "slot_a" / "probe.txt").read_text(encoding="utf-8")
    b_meta = (RUNS / "slot_b" / "probe.txt").read_text(encoding="utf-8")
    isolated = (f"active_pixels={ap}" in a_meta) and (f"active_pixels={bp}" in b_meta)
    isolated = isolated and (f"active_pixels={bp}" not in a_meta) and (f"active_pixels={ap}" not in b_meta)

    # sync-occupancy strings on the two sides must not be the same record,
    # and each side's private meta must hold its own occupancy only.
    a_occ = [ln for ln in a_meta.splitlines() if ln.startswith("sync_occ=")]
    b_occ = [ln for ln in b_meta.splitlines() if ln.startswith("sync_occ=")]
    occ_distinct = bool(a_occ and b_occ and a_occ[0] != b_occ[0])
    occ_private = occ_distinct and (a_occ[0] not in b_meta) and (b_occ[0] not in a_meta)

    ok = disagree and isolated and occ_distinct and occ_private
    (RUNS / "dual_meta.txt").write_text(
        f"alpha_active={ap}\nbeta_active={bp}\ndisagree={int(disagree)}\nisolated={int(isolated)}\n"
        f"occ_distinct={int(occ_distinct)}\nocc_private={int(occ_private)}\n"
        f"alpha_{a_occ[0] if a_occ else 'sync_occ=missing'}\n"
        f"beta_{b_occ[0] if b_occ else 'sync_occ=missing'}\n"
        f"threads=2\n",
        encoding="utf-8",
    )
    (RUNS / "dual.log").write_text("DUAL_PASS\n" if ok else "DUAL_FAIL\n", encoding="utf-8")
    return ok


def dual_view() -> dict:
    ok = run_dual()
    a = timing_table.read_book(SLOT_A)
    b = timing_table.read_book(SLOT_B)
    occ = spill_policy.sync_occupancy_rows()
    return {
        "title": "双册对读",
        "summary": "双线程邻签已对读且未串写" if ok else "双线程邻签未齐或已串写",
        "lines": [
            f"槽甲有效拍 {a.get('active_pixels', '—')} · 线程探测",
            f"槽乙有效拍 {b.get('active_pixels', '—')} · 线程探测",
            "两槽有效拍必须不同；各自 probe 不得出现对方拍数。",
            f"左侧同步占用：{occ[0]['occ_string']}",
            f"右侧同步占用：{occ[1]['occ_string']}",
            "左右两侧同步占用记录绝不能写成同一串。",
            "选定听甲或听乙后，坐标校尺与通关总页必须跟同一册。",
        ],
        "table": {
            "headers": ["册", "行总", "场总", "有效拍", "同步占用", "隔离"],
            "rows": [
                [
                    "甲",
                    a.get("h_total", "—"),
                    a.get("v_total", "—"),
                    a.get("active_pixels", "—"),
                    occ[0]["occ_string"],
                    "私有 runs/slot_a",
                ],
                [
                    "乙",
                    b.get("h_total", "—"),
                    b.get("v_total", "—"),
                    b.get("active_pixels", "—"),
                    occ[1]["occ_string"],
                    "私有 runs/slot_b",
                ],
            ],
        },
        "ok": ok,
    }
