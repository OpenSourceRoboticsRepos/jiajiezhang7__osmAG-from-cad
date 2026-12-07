---
venue: IROS
year: 2026
repo: jiajiezhang7__osmAG-from-cad
url: https://github.com/jiajiezhang7/osmAG-from-cad
commit: df6902a
paper: Generation of Indoor Open Street Maps for Robot Navigation from CAD Files
languages: Python, C++
ros: none
upstream_docker: none
replication_files: CLAUDE.md, Dockerfile, .dockerignore, docker/run_demo.sh, docker/make_synthetic_dxf.py, docker/evaluate_osmag.py, docker/run_own_dxf.sh
base_image: ubuntu:22.04
gpu_required: "no"
data: synthetic (generated 100 x 18.5 m office-floor DXF with ground truth; paper CAD plans not redistributable)
demo: Synthetic CAD floor plan -> upstream run_pipeline.py (DXF->SVG->PNG->AreaGraph->osmAG->text naming) -> scored against ground truth
run_command: docker build -t osrr/jiajiezhang7__osmag-from-cad:demo . && docker run --rm --cpus=3 osrr/jiajiezhang7__osmag-from-cad:demo
result: partial
result_detail: "Full pipeline runs (~24 s/floor); synthetic plan seed 0: 17/17 rooms IoU>=0.7 (mean 0.99), corridor 1 area, 19/19 doors as passages, 18/18 text names correct (seed 2: 16/17 rooms); paper's 24 CAD plans not available, Table I not reproducible"
fixes: none to upstream code; run_pipeline.py needs config/input/output inside the repo (demo writes under runs/); resolution computed from DXF extent (padded extent/4000)
image_size: 1.46 GB
build_minutes: 2
work_minutes: 35
date: "2026-12-07"
---

## Summary
The repository converts CAD floor plans (DXF) into osmAG maps (OSM XML with rooms, passages and
room names) through a Python preprocessing stage and the C++ AreaGraph segmentation (CGAL Voronoi +
dynamic-alpha alpha shapes). It builds cleanly in Ubuntu 22.04 and the unified `run_pipeline.py`
runs end to end, including the optional text-naming stage. The paper's 24 CAD plans (ShanghaiTech
campus, ArchWeb) are not redistributed, so the demo uses a generated CAD-like office floor with known
ground truth. On it, the method recovers every room, the corridor, every door and every room name.
Because the paper's datasets are unavailable, Table I (room P/R/F1 75.7/91.7/82.9 %, passages
77.8/90.6/83.7 %), the alpha ablation, the multi-floor and navigation results cannot be checked:
result **partial**.

## Repository
- `run_pipeline.py`: config-driven orchestrator (YAML profiles, effective config, manifest).
- `cad2osm/script/core_process`: DXF->SVG (`dxf2svg.py`, also writes bounds.json), SVG->PNG (`svg2png.py`), DWG->DXF via ODA (not used).
- `area_graph_segment`: C++ AreaGraph, `area_graph_segmentation` executable (CGAL, Qt5, Boost, yaml-cpp).
- `cad2osm/script/text_extract_module`: DXF TEXT -> pixel -> room matching -> names in osmAG.
- `cad2osm/gui`: PyQt GUI (not used). No tests are wired up; no Dockerfile upstream; no example data.

## Steps
1. Read README/run_pipeline.py: the only documented path needs a user-supplied DXF (`config/repro_local_cad.example.yaml` has a placeholder path).
2. Wrote `Dockerfile` (ubuntu:22.04, qtbase5-dev, libcgal-dev 5.4, libyaml-cpp-dev, Boost; pinned ezdxf 1.3.5, cairosvg 2.7.1, opencv-headless 4.10, shapely 2.0.6, ...). The C++ build is a separate layer before `COPY . /osmag`. It compiled at the first attempt; there were only Boost deprecation warnings. First build took 113 s; load average was about 1-3.
3. Wrote `docker/make_synthetic_dxf.py`, which generates a 100 x 18.5 m floor with 9 + 8 rooms of 5-15 m width along a 2.5 m corridor. The walls are double lines 0.24 m thick (shapely union, written as LWPOLYLINE rings), with 1 m door gaps: 17 to the corridor and 2 between rooms. The plan also has 37 desk+chair furniture groups and room-name TEXT on the layer `I—平面—文字`, which `text_extractor.py` reads by default. The ground truth is written to JSON.
4. Wrote `docker/evaluate_osmag.py`. It converts osmAG nodes lat/lon -> pixel with the upstream `latlon_to_pixel`, then pixel -> DXF metres by inverting `dxf_to_pixel_coordinates`. It then computes one-to-one room IoU, the corridor split and union IoU, door recovery, and text-name accuracy. A passage counts as a found door only if it joins the right two ground-truth areas and lies within 1.5 m of the door.
5. First run failed with `error: '/tmp/osmag_demo/runs/example/preprocess/example.svg' is not in the subpath of '/osmag'`. `run_pipeline.py` uses `Path.relative_to(REPO_ROOT)` for every path, so the demo now writes its config, DXF and outputs under `/osmag/runs/demo`. The resolution must match the DXF scale, so the demo computes it as padded extent / 4000 with the upstream `get_modelspace_bounds`: 0.02644 m/px here.
6. Second run: PASS. I also ran seeds 1 and 2 (different door positions and furniture), checked the room-graph PNG by eye, and tested `docker/run_own_dxf.sh` with the `office` profile.

## Result
Seed 0 (default), load average ~2.5 on the host:
```
[demo] map resolution = 0.0264364 m/px
更新完成:  - 更新了 18/18 个房间的名称 (100.00%)
Pipeline complete. Manifest: /osmag/runs/demo/runs/example/run_manifest.json
[demo] pipeline exit code 0, wall time 23.5 s
 "pred_areas": 18, "gt_rooms": 17, "rooms_iou_ge_0.7": 17, "mean_room_iou": 0.99,
 "corridor_parts": 1, "corridor_union_iou": 0.966, "unassigned_areas": 0,
 "passages": 19, "gt_doors": 19, "doors_found": 19, "passages_internal_split": 0, "passages_wrong": 0,
 "text_named_areas": 18, "text_correct": 18
[demo] rooms segmented (IoU>=0.7): 17/17, mean IoU 0.99; corridor in 1 area(s), union IoU 0.966; doors found as passages: 19/19 (+0 corridor-split, 0 wrong); text names correct: 18/18
[demo] RESULT: PASS
```
- Seed 1: 17/17 rooms (mean IoU 0.988), 19/19 doors, 18/18 names, 23.5 s.
- Seed 2: 16/17 rooms with IoU >= 0.7 (mean IoU 0.957), 19/19 doors, 18/18 names, 28.2 s.

Comparison with the paper:
- On this simple layout, precision and recall for rooms and passages are 100 % (paper on real plans: rooms 75.7/91.7 %, passages 77.8/90.6 %).
- Naming accuracy is 100 % (paper: 91.2 %).
- Runtime is ~24 s per floor (paper: 35 s average on an i7).

These numbers are not comparable to the paper's: the synthetic plan has none of the layer clutter, door swings, open halls or irregular geometry of the real drawings. In the room graph, small furniture-enclosed regions remain visible inside 2 rooms. They are filtered from the osmAG output by the 10 m² minimum room area.

## How to reproduce
```
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/jiajiezhang7__osmAG-from-cad.git
cd jiajiezhang7__osmAG-from-cad
docker build --progress=plain -t osrr/jiajiezhang7__osmag-from-cad:demo .
docker run --rm --cpus=3 -v $PWD/out:/out osrr/jiajiezhang7__osmag-from-cad:demo          # -e SEED=2 for another layout
# own authorized DXF (units in metres, layers already filtered):
docker run --rm --cpus=3 -v <data>/plan.dxf:/in/plan.dxf -v $PWD/out:/out osrr/jiajiezhang7__osmag-from-cad:demo \
    /osmag/docker/run_own_dxf.sh /in/plan.dxf default --with-text
```

## Limitations / notes
- The paper's ShanghaiTech and ArchWeb CAD files are not public, so no table of the paper is reproduced. The synthetic plan only shows that the full pipeline works and gives correct output on a clean, regular layout.
- Not exercised:
  - CAD layer filtering (`dxf_filter_shanghaitech.py`, `layer_filter/`)
  - DWG conversion (needs the proprietary ODA File Converter)
  - multi-floor merging and vertical passages
  - the PyQt GUI
  - navigation and localization experiments (they need a robot and ROS)
- CPU only; no GPU path is needed.
- No upstream file was modified.
