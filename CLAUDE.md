# CLAUDE.md

## What this is
osmAG-from-cad (IROS 2026, "Generation of Indoor Open Street Maps for Robot Navigation from CAD Files").
Converts architectural CAD floor plans (DXF; DWG via ODA File Converter) into **osmAG** maps: OSM XML
with room polygons (`osmAG:type=area`), door/passage ways (`osmAG:type=passage`, `osmAG:from/to`) and
optional semantic room names taken from CAD TEXT entities. No neural networks.

## Pipeline
`run_pipeline.py --config <yaml> --case <name> [--with-text]`:
DXF -> SVG + `*.bounds.json` (`cad2osm/script/core_process/dxf2svg.py`) -> occupancy PNG (`svg2png.py`)
-> `area_graph_segment/build/bin/area_graph_segmentation` (C++: CGAL Voronoi + alpha-shape room detection
with dynamic alpha from door/corridor width, polygon simplification, osmAG export)
-> optional text naming (`cad2osm/script/text_extract_module/text_extractor.py`, reads TEXT/MTEXT on layer
`I—平面—文字`). Outputs in `<output_root>/<case>/` (`effective_config.yaml`, `run_manifest.json`,
`preprocess/`, `area_graph/*_osmAG.osm`, `*_roomGraph.png`, `text/*_texted.osm`).

Gotchas:
- `run_pipeline.py` requires the config, input DXF and output root to be **inside the repo directory**
  (it calls `Path.relative_to(REPO_ROOT)`).
- `map_preprocessing.resolution` (m/px) must match the DXF scale: PNG longest side = 4000 px over the
  padded (3%) DXF extent, so resolution = padded extent [m] / 4000. The default 0.044 fits a ~170 m campus plan.
- Real CAD files need layer filtering first (door swings, hatches, furniture); see `cad2osm/script/layer_filter`.
- Paper data (ShanghaiTech campus, ArchWeb plans) is not redistributed.

## Build (native)
`apt install g++ cmake qtbase5-dev libcgal-dev libyaml-cpp-dev libboost-filesystem-dev`;
`pip install ezdxf svgwrite svgpathtools cairosvg pillow numpy opencv-python pyproj pyyaml shapely matplotlib`;
`cmake -S area_graph_segment -B area_graph_segment/build && cmake --build area_graph_segment/build --target area_graph_segmentation -j3`.

## Docker (replication)
- `Dockerfile` (Ubuntu 22.04, CGAL 5.4, Qt5, pinned pip packages); `.dockerignore`.
- `docker/make_synthetic_dxf.py`: synthetic 100 x 18.5 m office floor (17 rooms + corridor, 19 doors,
  double-line walls, furniture, room-name TEXT) + ground-truth JSON.
- `docker/evaluate_osmag.py`: maps osmAG lat/lon back to DXF metres and scores room IoU, corridor,
  door/passage recovery and text naming.
- `docker/run_demo.sh` (default CMD): generate -> run_pipeline.py --with-text -> evaluate -> `[demo] RESULT: PASS|FAIL`.
- `docker/run_own_dxf.sh <dxf> [profile] [args]`: run the pipeline on your own DXF, outputs to /out.

```
docker build --progress=plain -t osrr/jiajiezhang7__osmag-from-cad:demo .
docker run --rm --cpus=3 osrr/jiajiezhang7__osmag-from-cad:demo            # SEED=n for other layouts
docker run --rm --cpus=3 -v $PWD/plan.dxf:/in/plan.dxf -v $PWD/out:/out osrr/jiajiezhang7__osmag-from-cad:demo \
    /osmag/docker/run_own_dxf.sh /in/plan.dxf default --with-text
```
CPU only; ~25 s per floor.
