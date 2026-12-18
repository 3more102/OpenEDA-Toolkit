from __future__ import annotations

from dataclasses import asdict
from math import hypot
from pathlib import Path

from .def_parser import DEFDatabase, parse_def
from .lef import LEFDatabase, parse_lef


def analyze_floorplan(def_db: DEFDatabase, lef_db: LEFDatabase | None = None) -> dict:
    if def_db.diearea is None:
        raise ValueError("DEF has no DIEAREA")
    x1,y1,x2,y2=def_db.diearea; scale=float(def_db.units_per_micron)
    die_w=(x2-x1)/scale; die_h=(y2-y1)/scale; die_area=die_w*die_h
    placed=[c for c in def_db.components.values() if c.x is not None and c.y is not None]
    macro_area=0.0; unknown=[]
    if lef_db:
        for c in def_db.components.values():
            m=lef_db.macros.get(c.macro)
            if m and m.area is not None: macro_area += m.area
            else: unknown.append(c.macro)
    util=macro_area/die_area if die_area > 0 else 0.0
    # Conservative edge-pin density: pins within 5% of any die edge.
    edge_margin=0.05*min(x2-x1,y2-y1)
    edge_pins=0
    for p in def_db.pins.values():
        if p.x is None or p.y is None: continue
        closest_x = min(max(p.x, x1), x2)
        closest_y = min(max(p.y, y1), y2)
        distance = min(hypot(p.x - ex, p.y - ey) for ex, ey in (
            (x1, closest_y), (x2, closest_y), (closest_x, y1), (closest_x, y2)
        ))
        if distance <= edge_margin:
            edge_pins += 1
    perimeter=2*(die_w+die_h)
    return {
        "schema":"openeda-floorplan-analysis-v1",
        "die":{"width_um":die_w,"height_um":die_h,"area_um2":die_area,"aspect_ratio":die_w/die_h if die_h else None},
        "instances":{"total":len(def_db.components),"placed":len(placed),"unplaced":len(def_db.components)-len(placed)},
        "macro_area_um2":macro_area if lef_db else None,
        "utilization":util if lef_db else None,
        "whitespace_fraction":1.0-util if lef_db else None,
        "pins":{"total":len(def_db.pins),"edge_pins":edge_pins,"edge_density_per_um":edge_pins/perimeter if perimeter else None},
        "nets":len(def_db.nets),
        "unknown_macros":sorted(set(unknown)) if lef_db else [],
    }


def placement_qor(def_db: DEFDatabase, lef_db: LEFDatabase | None = None) -> dict:
    scale=float(def_db.units_per_micron)
    coords={name:(c.x/scale,c.y/scale) for name,c in def_db.components.items() if c.x is not None and c.y is not None}
    pin_coords={name:(p.x/scale,p.y/scale) for name,p in def_db.pins.items() if p.x is not None and p.y is not None}
    hpwl=0.0; measured_nets=0
    for net in def_db.nets.values():
        pts=[]
        for inst,pin in net.connections:
            if inst == "PIN" and pin in pin_coords: pts.append(pin_coords[pin])
            elif inst in coords: pts.append(coords[inst])
        if len(pts)>=2:
            xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
            hpwl += max(xs)-min(xs)+max(ys)-min(ys); measured_nets += 1
    overlap_pairs=[]
    if lef_db:
        boxes=[]
        for name,c in def_db.components.items():
            if c.x is None or c.y is None: continue
            m=lef_db.macros.get(c.macro)
            if not m or m.width is None or m.height is None: continue
            xx,yy=c.x/scale,c.y/scale; boxes.append((name,xx,yy,xx+m.width,yy+m.height))
        for i,a in enumerate(boxes):
            for b in boxes[i+1:]:
                if max(a[1],b[1]) < min(a[3],b[3]) and max(a[2],b[2]) < min(a[4],b[4]): overlap_pairs.append((a[0],b[0]))
    return {"schema":"openeda-placement-qor-v1","hpwl_um":hpwl,"nets_with_hpwl":measured_nets,"placed_instances":len(coords),"overlap_pairs":overlap_pairs,"overlap_count":len(overlap_pairs)}


def estimate_congestion(def_db: DEFDatabase, *, grid_x: int = 10, grid_y: int = 10) -> dict:
    if def_db.diearea is None: raise ValueError("DEF has no DIEAREA")
    if grid_x <= 0 or grid_y <= 0: raise ValueError("grid dimensions must be positive")
    x1,y1,x2,y2=def_db.diearea; sx=(x2-x1)/grid_x; sy=(y2-y1)/grid_y
    demand=[[0.0 for _ in range(grid_x)] for _ in range(grid_y)]
    coords={name:(c.x,c.y) for name,c in def_db.components.items() if c.x is not None and c.y is not None}
    pcoords={name:(p.x,p.y) for name,p in def_db.pins.items() if p.x is not None and p.y is not None}
    routed=0
    for net in def_db.nets.values():
        pts=[]
        for inst,pin in net.connections:
            if inst=="PIN" and pin in pcoords: pts.append(pcoords[pin])
            elif inst in coords: pts.append(coords[inst])
        if len(pts)<2: continue
        minx,maxx=min(p[0] for p in pts),max(p[0] for p in pts); miny,maxy=min(p[1] for p in pts),max(p[1] for p in pts)
        gx0=max(0,min(grid_x-1,int((minx-x1)/sx))); gx1=max(0,min(grid_x-1,int((maxx-x1)/sx)))
        gy0=max(0,min(grid_y-1,int((miny-y1)/sy))); gy1=max(0,min(grid_y-1,int((maxy-y1)/sy)))
        span=max(1,(gx1-gx0+1)+(gy1-gy0+1)-1)
        for gy in range(gy0,gy1+1):
            for gx in range(gx0,gx1+1): demand[gy][gx]+=1.0/span
        routed += 1
    flat=[v for row in demand for v in row]; maxd=max(flat) if flat else 0.0; avg=sum(flat)/len(flat) if flat else 0.0
    critical=[{"x":x,"y":y,"demand":demand[y][x]} for y in range(grid_y) for x in range(grid_x) if demand[y][x] >= max(avg*2.0, maxd*0.75) and demand[y][x]>0]
    return {"schema":"openeda-congestion-estimate-v1","model":"bbox-demand analytical estimate; not global routing","grid":{"x":grid_x,"y":grid_y},"nets_analyzed":routed,"average_demand":avg,"max_demand":maxd,"critical_tiles":critical,"demand":demand}


def analyze_physical(def_file: str | Path, lef_file: str | Path | None = None, *, grid_x: int = 10, grid_y: int = 10) -> dict:
    d=parse_def(def_file); l=parse_lef(lef_file) if lef_file else None
    return {"schema":"openeda-physical-analysis-v1","def":d.summary(),"lef":l.summary() if l else None,"floorplan":analyze_floorplan(d,l),"placement":placement_qor(d,l),"congestion":estimate_congestion(d,grid_x=grid_x,grid_y=grid_y)}
