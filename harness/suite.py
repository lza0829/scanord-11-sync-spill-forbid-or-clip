# -*- coding: utf-8 -*-
"""合取闸与各观测页数据：波形 ∧ 中途 ∧ 肩宽 ∧ 综合 ∧ 双册 ∧ 并跑 ∧ 坐标。"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import List

from harness import batch_profiles, dual_slot, spill_policy, synth_parse, timing_table, wave_parse

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"


def _run(script: str) -> tuple[bool, str]:
    path = ROOT / "scripts" / script
    RUNS.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["sh", str(path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=240,
    )
    text = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    return proc.returncode == 0, text


def catalog_view() -> dict:
    rtl = sorted((ROOT / "rtl").glob("*.v"))
    hdr = sorted((ROOT / "rtl").glob("*.vh"))
    tb = sorted((ROOT / "tb").glob("*.v"))
    fix = timing_table.catalog_rows()
    return {
        "title": "时序总册",
        "summary": f"{len(rtl)} 个模块 · {len(tb)} 套激励 · {len(fix)} 份夹具",
        "lines": [f"{p.name}（器件）" for p in rtl]
        + [f"{p.name}（激励）" for p in tb]
        + [f"{r[0]}（夹具）" for r in fix[:8]],
        "table": {
            "headers": ["夹具", "说明", "行总", "场总", "有效拍"],
            "rows": fix,
        },
        "ok": len(rtl) >= 10 and len(tb) >= 5 and len(fix) >= 18,
    }


def run_simulation() -> dict:
    ok, log = _run("run_sim.sh")
    lines = [ln for ln in log.splitlines() if ln.strip()][-16:]
    return {
        "title": "行距刻度",
        "summary": "主激励与坐标激励均通过" if ok else "行距/坐标激励未通过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["主激励", "通过" if "TB_PASS" in log else "失败"],
                ["坐标激励", "通过" if "XY_PASS" in log else "失败"],
                ["标记", wave_parse.sim_banner()],
            ],
        },
        "ok": ok,
    }


def vline_view() -> dict:
    rows = timing_table.truth_rows_vline()
    mid_ok = "MID_PASS" in (RUNS / "mid.log").read_text(encoding="utf-8", errors="replace") if (RUNS / "mid.log").exists() else False
    return {
        "title": "场距刻度",
        "summary": "场向参数与中途清场激励对照",
        "lines": [
            "场同步、场肩与有效纵窗决定帧高。",
            f"中途清场激励：{wave_parse.mid_banner()}",
        ],
        "table": {"headers": ["项", "拍数"], "rows": rows},
        "ok": bool(rows) and mid_ok,
    }


def sync_view() -> dict:
    mode = spill_policy.current_mode()
    audit_result = spill_policy.audit()
    rows = spill_policy.spill_table_rows(mode)
    return {
        "title": "同步脉宽",
        "summary": (
            f"顶窗口径：{spill_policy.MODE_LABEL[mode]}；"
            + ("占用说明与成品/有效拍已对齐" if audit_result["ok"] else "占用说明未对齐")
        ),
        "lines": [
            f"主激励标记：{wave_parse.sim_banner()}",
            f"当前顶窗口径：{spill_policy.MODE_LABEL[mode]}（{mode}）",
            "合法同步脉宽未顶进有效窗时，两种口径均绿灯放行。",
            "整份拒收：顶窗帧无成品、有效拍对外作废、通关总页判灭。",
            "侵占段踢出：仍交付成品，被同步侵占的段落不算有效，有效拍短于对照。",
        ],
        "table": {
            "headers": ["夹具", "同步宽", "判定", "同步占用", "成品", "有效拍", "交付灯"],
            "rows": rows,
        },
        "ok": audit_result["ok"],
    }


def run_porch() -> dict:
    ok, log = _run("run_porch.sh")
    lines = [ln for ln in log.splitlines() if ln.strip()][-12:]
    return {
        "title": "消隐肩宽",
        "summary": "肩宽册可装载并读回" if ok else "肩宽装载未通过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["装载激励", "通过" if ok else "失败"],
                ["标记", wave_parse.porch_banner()],
            ],
        },
        "ok": ok,
    }


def window_view() -> dict:
    rows = timing_table.truth_rows_hline()
    xy = wave_parse.xy_banner()
    mode = spill_policy.current_mode()
    spill_rows = [
        [r[0], r[1], r[2], r[4], r[5], r[6]]
        for r in spill_policy.spill_table_rows(mode)
    ]
    return {
        "title": "有效窗格",
        "summary": (
            f"有效窗由行肩与场肩夹出；顶窗口径={spill_policy.MODE_LABEL[mode]}"
        ),
        "lines": [
            f"坐标激励：{xy}",
            "窗外坐标必须归零，窗内横纵从零起算。",
            "顶窗帧在拒收口径下整窗作废，在踢出口径下仅侵占段落窗。",
        ],
        "table": {
            "headers": ["夹具", "判定", "同步占用", "成品", "有效拍", "交付灯"],
            "rows": spill_rows,
        },
        "ok": xy == "XY_PASS" and spill_policy.audit()["ok"],
    }


def coords_view() -> dict:
    rows = wave_parse.scenario_rows()
    mode = spill_policy.current_mode()
    # 坐标校尺的有效集合跟随同一套顶窗口径。
    idx = len(rows)
    for name in spill_policy.CONTROL_SCENARIOS + spill_policy.SPILL_SCENARIOS:
        idx += 1
        d = spill_policy.deliver(name, mode)
        rows.append([
            f"{idx:02d}",
            f"{name}（{spill_policy.MODE_LABEL[mode]}）",
            "过" if d["active_pixels"] > 0 or not d["spilled"] else "灭",
        ])
    base_ok = all(r[2] == "过" for r in rows[:4])
    spill_ok = spill_policy.audit()["ok"]
    ok = base_ok and spill_ok
    return {
        "title": "坐标校尺",
        "summary": "多套激励对拍，有效集合跟随顶窗口径" if ok else "仍有激励未过或口径未对齐",
        "lines": [
            "校尺覆盖主激励、坐标、中途清场、肩宽装载与顶窗样本。",
            f"最近坐标标记：{wave_parse.xy_banner()}",
            f"顶窗口径：{spill_policy.MODE_LABEL[mode]}；拒收口径下顶窗样本判灭。",
        ],
        "table": {"headers": ["序号", "用例", "状态"], "rows": rows},
        "ok": ok,
    }


def run_mid() -> dict:
    ok, log = _run("run_mid.sh")
    lines = [ln for ln in log.splitlines() if ln.strip()][-10:]
    return {
        "title": "中途清场",
        "summary": "帧内清场脉冲可触发" if ok else "中途清场未通过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [["清场激励", "通过" if ok else "失败"]],
        },
        "ok": ok,
    }


def run_synth() -> dict:
    ok, log = _run("run_synth.sh")
    status = synth_parse.synth_status()
    latch_hit = synth_parse.latch_hit(log) if log else status["latch_hit"]
    ok = ok and (not latch_hit) and ("SYNTH_PASS" in log)
    lines = [ln for ln in log.splitlines() if ln.strip()][-12:] or status["lines"]
    return {
        "title": "综合净室",
        "summary": "未发现锁存器痕迹" if ok else "综合净室未通过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["综合脚本", "通过" if ok else "失败"],
                ["锁存器痕迹", "有" if latch_hit else "无"],
            ],
        },
        "ok": ok,
    }


def guide_view() -> dict:
    return {
        "title": "使用须知",
        "summary": "通关总页与行场、综合、邻签须同时可核对",
        "lines": [
            "本仓是扫描线时序发生器，不是同步队列，也不是温度格网。",
            "页面只展示摘要、条目和表格，不展示原始结构包。",
            "合取要求：波形、中途、肩宽、坐标、综合、顶窗、双册、邻签禁串、并跑同时过。",
            "不要做成游戏渲染器或 Canvas 画布。",
        ],
        "table": {
            "headers": ["只做一半", "后果"],
            "rows": [
                ["只仿真", "可能漏掉锁存器"],
                ["只综合", "可能漏掉坐标对拍"],
                ["不看双册/邻签", "听甲听乙与禁串无法核"],
            ],
        },
        "ok": True,
    }


def run_neighbor() -> dict:
    ok, log = _run("run_neighbor.sh")
    hooks_ok, hooks_log = _run("run_hooks.sh")
    lines = [ln for ln in (log + "\n" + hooks_log).splitlines() if ln.strip()][-16:]
    return {
        "title": "邻签禁串",
        "summary": "双线程邻签与双核激励均过" if (ok and hooks_ok) else "邻签或双核激励未过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["双线程邻签", "通过" if ok else "失败"],
                ["双核激励", "通过" if hooks_ok else "失败"],
            ],
        },
        "ok": ok and hooks_ok,
    }


def spill_view() -> dict:
    mode = spill_policy.current_mode()
    audit_result = spill_policy.audit()
    spill_policy.write_log(audit_result)
    check_rows = [[tag, "过" if ok else "否", detail] for tag, ok, detail in audit_result["checks"]]
    # 冷启动后的交付状态灯：直接由落盘口径驱动。
    lamp_rows = []
    for name in spill_policy.SPILL_SCENARIOS:
        d = spill_policy.deliver(name, mode)
        lamp_rows.append([
            name,
            spill_policy.MODE_LABEL[mode],
            "有成品" if d["product"] else "无成品",
            str(d["active_pixels"]),
            d["lamp"],
        ])
    return {
        "title": "同步顶窗口径",
        "summary": (
            f"当前口径：{spill_policy.MODE_LABEL[mode]}；"
            + ("全部验收对齐" if audit_result["ok"] else "存在未对齐项")
        ),
        "lines": [
            f"持久口径文件 data/runs/spill_mode.txt = {mode}（冷启动后仍生效）。",
            "同一份顶窗样本上两口径互斥：clip 有成品且短窗，forbid 无成品且作废。",
            "深/浅顶窗两组样本处理口径前后贯通；无顶窗对照恒绿灯。",
            "调换口径后，成品有无与有效拍长短整份互换。",
        ],
        "table": {
            "headers": ["验收项", "结果", "证据"],
            "rows": check_rows,
        },
        "report": "\n".join(
            f"{name}：{spill_policy.MODE_LABEL[mode]} → 成品{'有' if spill_policy.deliver(name, mode)['product'] else '无'}，"
            f"有效拍 {spill_policy.deliver(name, mode)['active_pixels']}"
            for name in spill_policy.SPILL_SCENARIOS
        ),
        "ok": audit_result["ok"],
    }


def switch_spill_mode(mode: str) -> dict:
    spill_policy.set_mode(mode)
    return spill_view()


def run_suite() -> dict:
    sim = run_simulation()
    mid = run_mid()
    porch = run_porch()
    syn = run_synth()
    dual = dual_slot.dual_view()
    neighbor = run_neighbor()
    batch = batch_profiles.batch_view()
    coords = coords_view()
    spill = spill_view()
    mode = spill_policy.current_mode()
    # 通关交付灯跟同一套顶窗口径：forbid 下只要存在被顶窗的样本，
    # 总页必须判灭（现场不得产出成品节拍）；clip 下短窗仍可交付。
    forbid_red = mode == spill_policy.FORBID and any(
        spill_policy.geometry(n).spilled for n in spill_policy.SPILL_SCENARIOS
    )
    parts: List[str] = [
        f"行距/坐标：{'过' if sim['ok'] else '否'}",
        f"中途清场：{'过' if mid['ok'] else '否'}",
        f"消隐肩宽：{'过' if porch['ok'] else '否'}",
        f"综合净室：{'过' if syn['ok'] else '否'}",
        f"双册对读：{'过' if dual['ok'] else '否'}",
        f"邻签禁串：{'过' if neighbor['ok'] else '否'}",
        f"并跑时序：{'过' if batch['ok'] else '否'}",
        f"坐标校尺：{'过' if coords['ok'] else '否'}",
        f"同步顶窗（{spill_policy.MODE_LABEL[mode]}）：{'过' if spill['ok'] and not forbid_red else '否'}",
    ]
    ok = all(
        [
            sim["ok"],
            mid["ok"],
            porch["ok"],
            syn["ok"],
            dual["ok"],
            neighbor["ok"],
            batch["ok"],
            coords["ok"],
            spill["ok"],
            not forbid_red,
        ]
    )
    report = "通关总页\n" + "\n".join(parts) + ("\n总评：通过" if ok else "\n总评：未通过")
    (RUNS / "conj.txt").write_text("CONJ_PASS\n" if ok else "CONJ_FAIL\n", encoding="utf-8")
    return {
        "title": "通关总页",
        "summary": "全部通过" if ok else "未全部通过",
        "lines": parts,
        "report": report,
        "table": {
            "headers": ["门禁", "结果"],
            "rows": [[a.split("：")[0], a.split("：")[1]] for a in parts],
        },
        "ok": ok,
    }
