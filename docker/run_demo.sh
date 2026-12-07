#!/bin/bash
# Headless demo: synthetic CAD floor plan -> upstream run_pipeline.py (DXF -> SVG -> PNG ->
# AreaGraph -> osmAG -> text naming) -> score against ground truth.
# Outputs are copied to /out if it is mounted.
set -o pipefail
cd /osmag
W=/osmag/runs/demo; rm -rf "$W"; mkdir -p "$W"   # run_pipeline.py needs inputs/outputs inside the repo
python3 docker/make_synthetic_dxf.py "$W/synthetic_office.dxf" "$W/gt.json" --seed "${SEED:-0}" || { echo "[demo] RESULT: FAIL (generator)"; exit 1; }

# resolution (m/px) must match the DXF->PNG scale: padded extent / target_size (DXF units = metres)
RES=$(python3 - "$W/synthetic_office.dxf" <<'PY'
import sys; sys.path.insert(0, "cad2osm/script/core_process")
import ezdxf
from dxf2svg import get_modelspace_bounds
b = get_modelspace_bounds(ezdxf.readfile(sys.argv[1]).modelspace(), padding_ratio=0.03)
print(max(b[2] - b[0], b[3] - b[1]) / 4000.0)
PY
) || { echo "[demo] RESULT: FAIL (bounds)"; exit 1; }
echo "[demo] map resolution = $RES m/px"

sed -e "s#/path/to/authorized/input.dxf#$W/synthetic_office.dxf#" -e "s#output_root: runs/local-cad#output_root: $W/runs#" \
    config/repro_local_cad.example.yaml > "$W/config.yaml"

T0=$(date +%s.%N)
python3 run_pipeline.py --config "$W/config.yaml" --case example --resolution "$RES" \
    --with-text ${EXTRA_ARGS} 2>&1 | tee "$W/pipeline.log" | grep -v "^\s*$" | tail -n 40
RC=${PIPESTATUS[0]}
T1=$(date +%s.%N)
echo "[demo] pipeline exit code $RC, wall time $(python3 -c "print(round($T1-$T0,1))") s"
CASE=$W/runs/example
TEXTED=$CASE/text/example_texted.osm
python3 docker/evaluate_osmag.py "$W/gt.json" "$CASE" --texted "$TEXTED" --json "$W/eval.json" || RC=1
[ -d /out ] && cp -r "$W"/. /out/ 2>/dev/null

python3 - "$W/eval.json" "$RC" <<'PY'
import json, sys
try:
    r = json.load(open(sys.argv[1]))
except Exception:
    print("[demo] RESULT: FAIL (no evaluation)"); sys.exit(1)
ok = int(sys.argv[2]) == 0 and r["rooms_iou_ge_0.7"] >= 0.8 * r["gt_rooms"] and r["doors_found"] >= 0.8 * r["gt_doors"]
print(f"[demo] rooms segmented (IoU>=0.7): {r['rooms_iou_ge_0.7']}/{r['gt_rooms']}, mean IoU {r['mean_room_iou']}; "
      f"corridor in {r['corridor_parts']} area(s), union IoU {r['corridor_union_iou']}; "
      f"doors found as passages: {r['doors_found']}/{r['gt_doors']} (+{r['passages_internal_split']} corridor-split, {r['passages_wrong']} wrong); "
      f"text names correct: {r.get('text_correct','-')}/{r.get('text_named_areas','-')}")
print("[demo] RESULT: " + ("PASS" if ok else "FAIL"))
sys.exit(0 if ok else 1)
PY
