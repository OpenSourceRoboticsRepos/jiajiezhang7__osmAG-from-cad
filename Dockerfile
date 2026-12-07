# osmAG-from-cad (IROS 2026) -- CAD floor plan (DXF) -> osmAG map, headless demo.
#
# The paper's CAD files (ShanghaiTech campus, ArchWeb) are not redistributable, so the
# default demo generates a synthetic DXF floor plan with known ground truth
# (docker/make_synthetic_dxf.py), runs the upstream run_pipeline.py end to end
# (DXF -> SVG -> PNG -> AreaGraph segmentation -> osmAG.osm -> text naming) and
# scores the produced osmAG against the ground truth (docker/evaluate_osmag.py).
#
# Build:   docker build --progress=plain -t osrr/jiajiezhang7__osmag-from-cad:demo .
# Run:     docker run --rm --cpus=3 --name osrr_osmag osrr/jiajiezhang7__osmag-from-cad:demo
#          (prints "[demo] RESULT: PASS|FAIL"; add -v $PWD/out:/out to keep the outputs)
#
# Your own (authorized) DXF:
#          docker run --rm --cpus=3 -v /path/to/plan.dxf:/in/plan.dxf -v $PWD/out:/out \
#              osrr/jiajiezhang7__osmag-from-cad:demo /osmag/docker/run_own_dxf.sh /in/plan.dxf [profile] [--with-text]

FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 QT_QPA_PLATFORM=offscreen

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake g++ qtbase5-dev libcgal-dev libboost-filesystem-dev \
        libboost-system-dev libyaml-cpp-dev libgmp-dev libmpfr-dev \
        python3 python3-pip libcairo2 \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install ezdxf==1.3.5 svgwrite==1.4.3 svgpathtools==1.6.1 cairosvg==2.7.1 pillow==10.4.0 \
        numpy==1.26.4 opencv-python-headless==4.10.0.84 pyproj==3.6.1 pyyaml==6.0.2 \
        shapely==2.0.6 matplotlib==3.9.2

COPY area_graph_segment /osmag/area_graph_segment
WORKDIR /osmag
RUN cmake -S area_graph_segment -B area_graph_segment/build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build area_graph_segment/build --target area_graph_segmentation -j3

COPY . /osmag

CMD ["/osmag/docker/run_demo.sh"]
