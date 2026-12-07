#!/usr/bin/env python3
"""Generate a synthetic office-floor DXF with known ground truth.

The paper's CAD files are not redistributable, so this builds a CAD-like floor
plan (double-line walls, door openings, furniture, room-name TEXT entities on the
layer the upstream text module reads) and writes the ground truth (room
polygons, names, doors) to JSON for docker/evaluate_osmag.py.

Usage: make_synthetic_dxf.py <out.dxf> <out_gt.json> [--seed N]
"""
import argparse
import json
import random

import ezdxf
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

WALL = 0.24          # wall thickness (m)
DOOR = 1.0           # door opening width (m)
TEXT_LAYER = "I—平面—文字"   # default layer of cad2osm text_extractor.py


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dxf")
    ap.add_argument("gt")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    rnd = random.Random(args.seed)

    L, D, C = 100.0, 8.0, 2.5        # building length, room depth, corridor width
    H = 2 * D + C
    bottom = [8, 12, 10, 10, 15, 10, 10, 15, 10]
    top = [12, 12, 12, 14, 10, 10, 15, 15]
    assert sum(bottom) == L and sum(top) == L

    walls = []      # wall centre-lines
    gaps = []       # door openings (polygons subtracted from the walls)
    rooms = []      # ground-truth areas (clear interior, wall faces)
    doors = []      # (area_a, area_b, (x, y))
    h = WALL / 2

    # outer walls and corridor walls
    walls += [LineString([(0, 0), (L, 0), (L, H), (0, H), (0, 0)]),
              LineString([(0, D), (L, D)]), LineString([(0, D + C), (L, D + C)])]
    rooms.append({"name": "CORRIDOR", "kind": "corridor",
                  "poly": box(h, D + h, L - h, D + C - h)})

    def add_row(widths, y0, y1, corridor_y, prefix):
        x = 0.0
        ids = []
        for i, w in enumerate(widths):
            name = f"{prefix}{i + 1:02d}"
            rooms.append({"name": name, "kind": "room", "poly": box(x + h, y0 + h, x + w - h, y1 - h)})
            ids.append(len(rooms) - 1)
            dx = x + rnd.uniform(1.0, w - 1.0 - DOOR)            # door to the corridor
            gaps.append(box(dx, corridor_y - WALL, dx + DOOR, corridor_y + WALL))
            doors.append((0, len(rooms) - 1, (dx + DOOR / 2, corridor_y)))
            x += w
            if x < L:
                walls.append(LineString([(x, y0), (x, y1)]))
        return ids

    bot_ids = add_row(bottom, 0.0, D, D, "B")
    top_ids = add_row(top, D + C, H, D + C, "T")

    # two room-to-room connecting doors (bottom B03-B04, top T05-T06)
    for ids, widths, y0 in ((bot_ids, bottom, 0.0), (top_ids, top, D + C)):
        k = 2 if ids is bot_ids else 4
        xw = sum(widths[:k + 1])
        yd = y0 + 2.0
        gaps.append(box(xw - WALL, yd, xw + WALL, yd + DOOR))
        doors.append((ids[k], ids[k + 1], (xw, yd + DOOR / 2)))

    solid = unary_union([w.buffer(h, cap_style=2, join_style=2) for w in walls])
    solid = solid.difference(unary_union(gaps))

    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.M
    for layer in ("WALL", "FURNITURE", TEXT_LAYER):
        doc.layers.add(layer)
    msp = doc.modelspace()
    geoms = getattr(solid, "geoms", [solid])
    for g in geoms:
        for ring in [g.exterior, *g.interiors]:
            msp.add_lwpolyline(list(ring.coords)[:-1], close=True, dxfattribs={"layer": "WALL"})

    # furniture: desks (rectangles) and chairs (circles) inside the rooms,
    # which the AreaGraph furniture/alpha-shape removal has to ignore
    nfurn = 0
    for r in rooms:
        if r["kind"] != "room":
            continue
        minx, miny, maxx, maxy = r["poly"].bounds
        for _ in range(rnd.randint(1, 3)):
            cx = rnd.uniform(minx + 1.5, maxx - 1.5)
            cy = rnd.uniform(miny + 2.0, maxy - 2.0)
            msp.add_lwpolyline([(cx - .8, cy - .4), (cx + .8, cy - .4), (cx + .8, cy + .4), (cx - .8, cy + .4)],
                               close=True, dxfattribs={"layer": "FURNITURE"})
            msp.add_circle((cx, cy - 0.8), 0.25, dxfattribs={"layer": "FURNITURE"})
            nfurn += 1
        c = r["poly"].centroid
        msp.add_text(r["name"], dxfattribs={"layer": TEXT_LAYER, "height": 0.5}).set_placement((c.x, c.y + 1.0))
    c = rooms[0]["poly"].centroid
    msp.add_text("CORRIDOR", dxfattribs={"layer": TEXT_LAYER, "height": 0.5}).set_placement((c.x, c.y))
    doc.saveas(args.dxf)

    gt = {
        "units": "m", "wall": WALL, "door_width": DOOR, "furniture_items": nfurn,
        "areas": [{"name": r["name"], "kind": r["kind"], "polygon": list(r["poly"].exterior.coords)} for r in rooms],
        "doors": [{"a": a, "b": b, "center": list(p)} for a, b, p in doors],
    }
    with open(args.gt, "w") as f:
        json.dump(gt, f, indent=1)
    print(f"[gen] {args.dxf}: {len(rooms) - 1} rooms + 1 corridor, {len(doors)} doors, {nfurn} furniture groups")


if __name__ == "__main__":
    main()
