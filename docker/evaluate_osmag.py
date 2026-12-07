#!/usr/bin/env python3
"""Score an osmAG produced by run_pipeline.py against the synthetic ground truth.

Usage: evaluate_osmag.py <gt.json> <case_output_dir> [--texted <texted.osm>] [--json out.json]

Areas: each osmAG room polygon is converted lat/lon -> PNG pixel (upstream
latlon_to_pixel) -> DXF metres (inverse of upstream dxf_to_pixel_coordinates),
and is assigned to the ground-truth area it overlaps most.
  * room recall: GT rooms whose best one-to-one predicted polygon has IoU >= 0.7
  * corridor: number of osmAG areas it was split into and their union IoU
Passages: an osmAG passage is "correct" when its two areas map to two different
GT areas joined by a GT door and the passage lies within 1.5 m of that door.
"""
import argparse
import glob
import json
import os
import sys
import xml.etree.ElementTree as ET

import yaml
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "cad2osm", "script", "text_extract_module"))
from extract_room_polygons import latlon_to_pixel  # noqa: E402


def load_osm(path, cfg, bounds):
    rn, res = cfg["root_node"], cfg["map_preprocessing"]["resolution"]
    minx, miny = bounds["min_x_padded"], bounds["min_y_padded"]
    w, hgt = bounds["max_x_padded"] - minx, bounds["max_y_padded"] - miny
    scale = bounds["svg_width_px"] / w if w > hgt else bounds["svg_height_px"] / hgt

    def to_m(lat, lon):
        px, py = latlon_to_pixel(lat, lon, rn["latitude"], rn["longitude"], rn["pixel_x"], rn["pixel_y"], res)
        return minx + px / scale, miny + (bounds["svg_height_px"] - py) / scale

    root = ET.parse(path).getroot()
    nodes = {n.get("id"): to_m(float(n.get("lat")), float(n.get("lon"))) for n in root.iter("node")}
    areas, passages = [], []
    for way in root.iter("way"):
        tags = {t.get("k"): t.get("v") for t in way.findall("tag")}
        pts = [nodes[nd.get("ref")] for nd in way.findall("nd") if nd.get("ref") in nodes]
        if tags.get("osmAG:type") == "area" and tags.get("osmAG:areaType") != "structure" and len(pts) >= 3:
            poly = Polygon(pts).buffer(0)
            areas.append({"id": way.get("id"), "name": tags.get("name"), "poly": poly})
        elif tags.get("osmAG:type") == "passage":
            passages.append({"from": tags.get("osmAG:from"), "to": tags.get("osmAG:to"), "pts": pts})
    return areas, passages


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gt")
    ap.add_argument("case_dir")
    ap.add_argument("--texted")
    ap.add_argument("--json")
    a = ap.parse_args()

    gt = json.load(open(a.gt))
    cfg = yaml.safe_load(open(os.path.join(a.case_dir, "effective_config.yaml")))
    bounds = json.load(open(glob.glob(os.path.join(a.case_dir, "preprocess", "*.bounds.json"))[0]))
    osm_path = sorted(glob.glob(os.path.join(a.case_dir, "area_graph", "*_osmAG.osm")))[-1]
    pred, passages = load_osm(osm_path, cfg, bounds)
    gareas = [Polygon(g["polygon"]) for g in gt["areas"]]

    # assign each predicted area to the GT area it overlaps most
    for p in pred:
        ov = [p["poly"].intersection(g).area for g in gareas]
        k = max(range(len(gareas)), key=lambda i: ov[i])
        p["gt"] = k if ov[k] > 0.5 * p["poly"].area else None

    # one-to-one IoU for rooms
    ious = []
    used = set()
    room_idx = [i for i, g in enumerate(gt["areas"]) if g["kind"] == "room"]
    per_room = {}
    for i in room_idx:
        best, bj = 0.0, None
        for j, p in enumerate(pred):
            if j in used:
                continue
            inter = p["poly"].intersection(gareas[i]).area
            if inter == 0:
                continue
            iou = inter / p["poly"].union(gareas[i]).area
            if iou > best:
                best, bj = iou, j
        if bj is not None and best >= 0.7:
            used.add(bj)
        per_room[gt["areas"][i]["name"]] = round(best, 3)
        ious.append(best)
    rooms_ok = sum(1 for v in ious if v >= 0.7)

    corr_parts = [p for p in pred if p["gt"] == 0]
    corr_union = unary_union([p["poly"] for p in corr_parts]) if corr_parts else Polygon()
    corr_iou = corr_union.intersection(gareas[0]).area / corr_union.union(gareas[0]).area if corr_parts else 0.0
    unassigned = [p for p in pred if p["gt"] is None]

    # passages
    name2gt = {p["name"]: p["gt"] for p in pred}
    gt_doors = {(min(d["a"], d["b"]), max(d["a"], d["b"])): d["center"] for d in gt["doors"]}
    found, internal, wrong = set(), 0, 0
    for ps in passages:
        ga, gb = name2gt.get(ps["from"]), name2gt.get(ps["to"])
        if ga is None or gb is None:
            wrong += 1
            continue
        if ga == gb:
            internal += 1          # split inside one GT area (e.g. corridor segments)
            continue
        key = (min(ga, gb), max(ga, gb))
        c = gt_doors.get(key)
        mid = Point(sum(x for x, _ in ps["pts"]) / len(ps["pts"]), sum(y for _, y in ps["pts"]) / len(ps["pts"]))
        if c is not None and mid.distance(Point(c)) <= 1.5:
            found.add(key)
        else:
            wrong += 1

    res = {
        "osm": osm_path,
        "pred_areas": len(pred), "gt_rooms": len(room_idx),
        "rooms_iou_ge_0.7": rooms_ok, "mean_room_iou": round(sum(ious) / len(ious), 3),
        "corridor_parts": len(corr_parts), "corridor_union_iou": round(corr_iou, 3),
        "unassigned_areas": len(unassigned),
        "passages": len(passages), "gt_doors": len(gt_doors), "doors_found": len(found),
        "passages_internal_split": internal, "passages_wrong": wrong,
        "per_room_iou": per_room,
    }

    if a.texted and os.path.isfile(a.texted):
        tareas, _ = load_osm(a.texted, cfg, bounds)
        by_id = {p["id"]: p for p in pred}
        named = correct = 0
        for t in tareas:
            p = by_id.get(t["id"])
            if p is None or p["gt"] is None or not t["name"] or t["name"].startswith("room_"):
                continue
            named += 1
            correct += int(t["name"].strip() == gt["areas"][p["gt"]]["name"])
        res.update({"text_named_areas": named, "text_correct": correct})

    print(json.dumps(res, indent=1))
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
