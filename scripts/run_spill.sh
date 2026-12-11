#!/bin/sh
# 同步顶窗口径验收：
#   1) 有 iverilog 时跑 tb_spill_fork（互斥/深浅/邻路/冷启动）
#   2) Python 周期精确参考模型与口径审计（无 HDL 工具链时的同源取证）
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"

RTL="rtl/h_beam.v rtl/v_beam.v rtl/active_window.v rtl/sync_form.v rtl/mid_event.v rtl/frame_stamp.v rtl/porch_book.v rtl/front_class.v rtl/spill_guard.v rtl/origin_pick.v rtl/latch_audit.v rtl/scan_core.v"

if command -v iverilog >/dev/null 2>&1 && command -v vvp >/dev/null 2>&1; then
    iverilog -g2012 -I rtl -o "$OUT/tb_spill_fork.vvp" $RTL tb/tb_spill_fork.v
    vvp "$OUT/tb_spill_fork.vvp" | tee "$OUT/spill_rtl.log"
    grep -q "SPILL_PASS" "$OUT/spill_rtl.log"
else
    echo "SPILL_NO_HDLLOG iverilog_unavailable_python_model_used" | tee "$OUT/spill_rtl.log"
fi

SCANORD_ROOT="$ROOT" python3 -I - <<'PY'
import os, sys
sys.path.insert(0, os.environ["SCANORD_ROOT"])
from pathlib import Path
from harness import spill_policy

result = spill_policy.audit()
spill_policy.write_log(result)
for tag, ok, detail in result["checks"]:
    print(("PASS" if ok else "FAIL"), tag, detail)
if not result["ok"]:
    raise SystemExit(1)

# 冷启动取证：不依赖任何内存态，重新从落盘文件读口径。
mode = spill_policy.current_mode()
for name in spill_policy.SPILL_SCENARIOS:
    d = spill_policy.deliver(name, mode)
    print("COLD", mode, name, "product=", d["product"], "active=", d["active_pixels"], "lamp=", d["lamp"])

# 换侧互换取证：两口径在同一份顶窗样本上必须整份相反。
for name in spill_policy.SPILL_SCENARIOS:
    c = spill_policy.deliver(name, spill_policy.CLIP)
    f = spill_policy.deliver(name, spill_policy.FORBID)
    assert (c["product"], f["product"]) == (1, 0), name
    assert c["active_pixels"] > 0 and f["active_pixels"] == 0, name
print("SPILL_PASS mode=", mode)
PY

grep -q "SPILL_PASS" "$OUT/spill.log"
echo "SPILL_SUITE_PASS" | tee -a "$OUT/spill.log"
