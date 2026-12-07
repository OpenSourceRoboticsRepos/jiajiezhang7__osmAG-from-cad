#!/bin/bash
# Run the upstream pipeline on your own DXF (DXF units must be metres, or pass RES=<m/px>).
# Usage: run_own_dxf.sh <file.dxf> [profile] [extra run_pipeline.py args...]
set -e
DXF=$1; PROFILE=${2:-default}; shift; shift || true
cd /osmag; O=${OUT:-/out}; mkdir -p "$O" runs/own
# run_pipeline.py requires input and output paths inside the repository
cp "$DXF" runs/own/input.dxf; DXF=/osmag/runs/own/input.dxf
if [ -z "$RES" ]; then
RES=$(python3 - "$DXF" <<'PY'
import sys; sys.path.insert(0, "cad2osm/script/core_process")
import ezdxf
from dxf2svg import get_modelspace_bounds
b = get_modelspace_bounds(ezdxf.readfile(sys.argv[1]).modelspace(), padding_ratio=0.03)
print(max(b[2] - b[0], b[3] - b[1]) / 4000.0)
PY
)
fi
sed -e "s#/path/to/authorized/input.dxf#$DXF#" -e "s#output_root: runs/local-cad#output_root: runs/own#" \
    -e "s#profile: default#profile: $PROFILE#" config/repro_local_cad.example.yaml > runs/own/own.yaml
python3 run_pipeline.py --config runs/own/own.yaml --case example --resolution "$RES" "$@"
cp -r runs/own/. "$O"/
