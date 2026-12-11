# -*- coding: utf-8 -*-
"""同步顶窗口径：整份拒收（forbid）与侵占段踢出有效（clip）的统一参考模型。

同一份顶窗样本在两种口径下的成品/有效拍表现必须互斥相反；无顶窗对照样本
恒为绿灯；状态落盘到 data/runs，冷启动后交付灯仍紧贴同一口径。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from harness import timing_table

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
STATE = RUNS / "spill_mode.txt"
LOG = RUNS / "spill.log"

# 口径代号（对外只暴露中文标签与这两个稳定代号）
CLIP = "clip"        # 侵占段踢出有效
FORBID = "forbid"    # 整份拒收
MODE_LABEL = {CLIP: "侵占段踢出有效", FORBID: "整份拒收"}

# 夹具里的固定几何（与 rtl/timing_params.vh 对齐）
H_SYNC_DEF = 4
V_SYNC_DEF = 2
H_BACK = 3
V_BACK = 2
H_ACTIVE = 16
V_ACTIVE = 8
H0 = H_SYNC_DEF + H_BACK          # 原始有效窗行起点 7
V0 = V_SYNC_DEF + V_BACK          # 原始有效窗场起点 4
NOMINAL = H_ACTIVE * V_ACTIVE     # 未顶窗有效拍 128

# 顶窗夹具族（轻微 / 深）与无顶窗对照
SPILL_SCENARIOS = ["spill_shallow", "spill_deep"]
CONTROL_SCENARIOS = ["compact_base", "long_hsync", "long_vsync"]


@dataclass(frozen=True)
class SpillGeometry:
    name: str
    h_eff: int
    v_eff: int
    h_cols: int          # 被行同步侵占的有效列数
    v_rows: int          # 被场同步侵占的有效行数
    overlap_pixels: int  # 每帧被同步占用的有效拍
    spilled: bool


def geometry(name: str, book: dict[str, str] | None = None) -> SpillGeometry:
    """由时序册算出同步对有效窗的侵占几何。"""
    if book is None:
        book = timing_table.read_book(name)
    h_eff = int(book.get("h_sync", str(H_SYNC_DEF)))
    v_eff = int(book.get("v_sync", str(V_SYNC_DEF)))
    h_cols = max(0, h_eff - H0)
    v_rows = max(0, v_eff - V0)
    # 行侵占按整列（所有有效行）计；场侵占按整行（所有有效列）计；
    # 交集区域不重复扣减。
    overlap = h_cols * V_ACTIVE + v_rows * H_ACTIVE - h_cols * v_rows
    spilled = (h_cols > 0) or (v_rows > 0)
    return SpillGeometry(name, h_eff, v_eff, h_cols, v_rows, overlap, spilled)


def deliver(name: str, mode: str, book: dict[str, str] | None = None) -> dict:
    """按所选口径给出一份样本的成品交付结果。"""
    geo = geometry(name, book)
    if not geo.spilled:
        # 合法同步脉宽未顶进有效窗：两种口径都正常通过，底线不变。
        return {
            "name": name,
            "mode": mode,
            "spilled": False,
            "product": 1,
            "active_pixels": NOMINAL,
            "lamp": "绿",
            "overlap_pixels": 0,
            "h_cols": 0,
            "v_rows": 0,
        }
    if mode == FORBID:
        # 整份拒收：现场不得产出任何成品节拍，有效拍对外作废。
        return {
            "name": name,
            "mode": mode,
            "spilled": True,
            "product": 0,
            "active_pixels": 0,
            "lamp": "灭",
            "overlap_pixels": geo.overlap_pixels,
            "h_cols": geo.h_cols,
            "v_rows": geo.v_rows,
        }
    # 侵占段踢出有效：仍交付成品，但有效拍短于对照样本。
    active = NOMINAL - geo.overlap_pixels
    return {
        "name": name,
        "mode": mode,
        "spilled": True,
        "product": 1,
        "active_pixels": active,
        "lamp": "绿(短窗)",
        "overlap_pixels": geo.overlap_pixels,
        "h_cols": geo.h_cols,
        "v_rows": geo.v_rows,
    }


# ---------------------------------------------------------------- 冷启动状态

def current_mode() -> str:
    """冷启动默认 clip；状态文件是唯一持久口径来源。"""
    if STATE.exists():
        raw = STATE.read_text(encoding="utf-8").strip()
        if raw in (CLIP, FORBID):
            return raw
    return CLIP


def set_mode(mode: str) -> str:
    if mode not in (CLIP, FORBID):
        raise ValueError(f"unknown spill mode: {mode}")
    RUNS.mkdir(parents=True, exist_ok=True)
    STATE.write_text(mode + "\n", encoding="utf-8")
    return mode


# ---------------------------------------------------------------- 周期级参考

def simulate_frame(h_eff: int, v_eff: int, mode: str) -> dict:
    """周期精确地走一帧（H_TOTAL*V_TOTAL 拍），复刻 scan_core 的组合判定。

    用于与 iverilog 激励对拍：有效拍、同步低电平拍、顶窗拍完全同源计算。
    """
    h_total = H_SYNC_DEF + H_BACK + H_ACTIVE + 2   # 25，与 timing_params.vh 对齐
    v_total = V_SYNC_DEF + V_BACK + V_ACTIVE + 1   # 13
    de_count = 0
    overlap_count = 0
    hsync_low = 0
    vsync_low = 0
    killed = False
    for v in range(v_total):
        for h in range(h_total):
            h_active = H0 <= h < H0 + H_ACTIVE
            v_active = V0 <= v < V0 + V_ACTIVE
            de_raw = h_active and v_active
            h_ov = h_active and h < h_eff
            v_ov = v_active and v < v_eff
            overlap = de_raw and (h_ov or v_ov)
            if h < h_eff:
                hsync_low += 1
            if v < v_eff:
                vsync_low += 1
            if overlap:
                overlap_count += 1
            if mode == FORBID and overlap:
                killed = True
            delivered = de_raw and not overlap and not (mode == FORBID and killed)
            if delivered:
                de_count += 1
    return {
        "active_pixels": de_count,
        "overlap_pixels": overlap_count,
        "hsync_low": hsync_low,
        "vsync_low": vsync_low,
        "frame_kill": 1 if killed else 0,
    }


# ---------------------------------------------------------------- 全套自检

def audit() -> dict:
    """对外两处验收目标共用的一致性审计。"""
    checks: list[tuple[str, bool, str]] = []

    def record(tag: str, ok: bool, detail: str = "") -> None:
        checks.append((tag, ok, detail))

    mode = current_mode()

    # 1) 同一份顶窗样本：两口径互斥相反；深/浅两组样本前后贯通。
    for name in SPILL_SCENARIOS:
        c = deliver(name, CLIP)
        f = deliver(name, FORBID)
        geo = geometry(name)
        mutex = (c["product"] == 1 and c["active_pixels"] < NOMINAL
                 and f["product"] == 0 and f["active_pixels"] == 0)
        record(f"{name}/互斥", mutex,
               f"clip={c['active_pixels']} forbid={f['active_pixels']}")
        record(f"{name}/短窗", c["active_pixels"] == NOMINAL - geo.overlap_pixels)
        record(f"{name}/作废", f["lamp"] == "灭" and f["active_pixels"] == 0)

    # 2) 深顶窗被踢掉的拍数必须多于轻微顶窗。
    shallow = geometry("spill_shallow")
    deep = geometry("spill_deep")
    record("深浅贯通", deep.overlap_pixels > shallow.overlap_pixels > 0,
           f"shallow={shallow.overlap_pixels} deep={deep.overlap_pixels}")

    # 3) 无顶窗对照样本：两种口径都是 128 拍绿灯。
    for name in CONTROL_SCENARIOS:
        geo = geometry(name)
        c = deliver(name, CLIP)
        f = deliver(name, FORBID)
        green = (not geo.spilled and c["active_pixels"] == NOMINAL
                 and f["active_pixels"] == NOMINAL and c["lamp"] == "绿")
        record(f"{name}/绿灯", green)

    # 4) 调换到另一侧：成品有无与有效拍长短必须整份互换。
    swapped = all(
        deliver(n, CLIP)["active_pixels"] != 0 and deliver(n, FORBID)["active_pixels"] == 0
        for n in SPILL_SCENARIOS
    )
    record("换侧互换", swapped)

    # 5) 邻签禁串：左右两侧同步占用记录不得写成同一串。
    occ = sync_occupancy_rows()
    distinct = occ[0]["occ_string"] != occ[1]["occ_string"]
    record("邻签禁串", distinct,
           f"{occ[0]['slot']}={occ[0]['occ_string']} | {occ[1]['slot']}={occ[1]['occ_string']}")

    # 6) 周期模型与册级模型必须同源对上。
    for name in SPILL_SCENARIOS:
        geo = geometry(name)
        sim_clip = simulate_frame(geo.h_eff, geo.v_eff, CLIP)
        sim_forbid = simulate_frame(geo.h_eff, geo.v_eff, FORBID)
        book_clip = deliver(name, CLIP)["active_pixels"]
        record(f"{name}/模型对拍",
               sim_clip["active_pixels"] == book_clip
               and sim_forbid["active_pixels"] == 0
               and sim_clip["overlap_pixels"] == geo.overlap_pixels)

    ok = all(item[1] for item in checks)
    return {"ok": ok, "mode": mode, "checks": checks}


def sync_occupancy_rows() -> list[dict]:
    """左右邻路各自的同步占用记录（私有串，互不串写）。

    占用记录绑定本路自己的同步宽与有效窗几何：两路即使同步宽相同，
    窗格不同也绝不能序列化成同一串。
    """
    rows = []
    for slot, tag in (("slot_a_baseline", "左"), ("slot_b_neighbor", "右")):
        book = timing_table.read_book(slot)
        geo = geometry(slot, book)
        h_active = int(book.get("h_active", H_ACTIVE))
        v_active = int(book.get("v_active", V_ACTIVE))
        nominal = h_active * v_active
        rows.append({
            "slot": tag,
            "fixture": slot,
            "h_sync": geo.h_eff,
            "v_sync": geo.v_eff,
            "h_total": int(book.get("h_total", 0)),
            "active_pixels": int(book.get("active_pixels", 0)),
            "occ_string": (
                f"h={geo.h_eff},v={geo.v_eff},"
                f"win={h_active}x{v_active},"
                f"cols={geo.h_cols},rows={geo.v_rows},"
                f"occ={geo.overlap_pixels},nom={nominal}"
            ),
        })
    return rows


def spill_table_rows(mode: str | None = None) -> list[list[str]]:
    """同步脉宽页 / 有效窗格页共用的口径对照表。"""
    mode = mode or current_mode()
    rows: list[list[str]] = []
    for name in CONTROL_SCENARIOS + SPILL_SCENARIOS:
        geo = geometry(name)
        d = deliver(name, mode)
        rows.append([
            name,
            f"h{geo.h_eff}/v{geo.v_eff}",
            "顶窗" if geo.spilled else "合法",
            f"侵占{geo.overlap_pixels}拍",
            "有成品" if d["product"] else "无成品",
            str(d["active_pixels"]),
            d["lamp"],
        ])
    return rows


def write_log(audit_result: dict | None = None) -> None:
    audit_result = audit_result or audit()
    RUNS.mkdir(parents=True, exist_ok=True)
    lines = [f"mode={audit_result['mode']}({MODE_LABEL[audit_result['mode']]})"]
    for tag, ok, detail in audit_result["checks"]:
        lines.append(f"{'PASS' if ok else 'FAIL'} {tag} {detail}".rstrip())
    lines.append("SPILL_PASS" if audit_result["ok"] else "SPILL_FAIL")
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
