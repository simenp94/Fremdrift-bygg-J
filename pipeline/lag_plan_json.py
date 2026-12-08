"""Lager plan.json for fremdriftsappen: ett 2D-fotavtrykk per IFC-objekt per plan (samme regler som PDF-planene).
Bruk: python lag_plan_json.py fremdrift.ifc kobling.csv plan.json"""
import sys, csv, json, re, collections, multiprocessing
import numpy as np, ifcopenshell, ifcopenshell.geom
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely import affinity
IFC, CSV, OUT = sys.argv[1:4]
rows = {r['GlobalId']: r for r in csv.DictReader(open(CSV, encoding='utf-8-sig'), delimiter=';')}
f = ifcopenshell.open(IFC)
storeys = [s.Name for s in sorted(f.by_type('IfcBuildingStorey'), key=lambda s: s.Elevation or 0) if re.search(r'-(U\d|\d{2})$', s.Name or '')]
els = [e for e in (f.by_guid(g) for g in rows) if e]
s = ifcopenshell.geom.settings(); s.set('use-world-coords', True)
it = ifcopenshell.geom.iterator(s, f, multiprocessing.cpu_count(), include=els)
foot = {}
if it.initialize():
    while True:
        sh = it.get()
        v = np.array(sh.geometry.verts).reshape(-1, 3); fa = np.array(sh.geometry.faces).reshape(-1, 3)
        tris = [Polygon(v[t][:, :2]) for t in fa]; tris = [t for t in tris if t.area > 1e-6]
        if tris: foot[sh.guid] = affinity.rotate(unary_union(tris).buffer(0), 90, origin=(0, 0))
        if not it.next(): break
print('footprints', len(foot))
cent = np.array([[g.centroid.x, g.centroid.y] for g in foot.values()]); med = np.median(cent, 0)
d = np.abs(cent - med).max(1); lim = np.percentile(d, 95) * 1.6
minx, miny, maxx, maxy = unary_union([g for g, dd in zip(foot.values(), d) if dd <= lim]).bounds
def P(geom, tol):
    geom = geom.simplify(tol, preserve_topology=True); out = []
    for p in getattr(geom, 'geoms', [geom]):
        if p.geom_type != 'Polygon' or p.is_empty or p.area < 0.005: continue
        for ring in [p.exterior, *p.interiors]:
            c = [(round(x - minx, 2), round(maxy - y, 2)) for x, y in ring.coords[:-1]]
            if len(c) >= 3: out.append('M' + 'L'.join(f'{x:g} {y:g}' for x, y in c) + 'Z')
    return ''.join(out)
KIND = {'IfcColumn': 'S', 'IfcWall': 'V', 'IfcSlab': 'D', 'IfcFooting': 'F', 'IfcBeam': 'B', 'IfcMember': 'B'}
pages = collections.defaultdict(list); uid_st = collections.defaultdict(set)
for g, geom in foot.items():
    r = rows[g]; st = r['Vises_paa_etasje'] or r['Etasje']; cls = r['Klasse']
    if cls == 'IfcSlab' and st in storeys and storeys.index(st) > 0: st = storeys[storeys.index(st) - 1]
    if st not in storeys: continue
    path = P(geom, 0.02 if cls != 'IfcSlab' else 0.05)
    if not path: continue
    c = geom.representative_point()
    pages[st].append({'id': g, 'c': KIND.get(cls, 'B'), 'n': r['Navn'] or '', 'u': r['UID'] or '', 'z': r['Overordnet'] or r['Stopesone'] or '',
                      'g': path, 'a': round(geom.area, 2), 'p': [round(c.x - minx, 1), round(maxy - c.y, 1)]})
    if r['UID']: uid_st[r['UID']].add(st)
data = {'w': round(maxx - minx, 1), 'h': round(maxy - miny, 1), 'storeys': [s for s in storeys if s in pages],
        'pages': {st: sorted(v, key=lambda x: -x['a']) for st, v in pages.items()},
        'uidStoreys': {u: sorted(v, key=storeys.index) for u, v in uid_st.items()}}
json.dump(data, open(OUT, 'w'), separators=(',', ':'))
import os; print(OUT, os.path.getsize(OUT), sum(len(v) for v in pages.values()))
