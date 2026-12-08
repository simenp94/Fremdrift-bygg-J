"""3D-geometri per objekt til mobilappen: mesh.bin (Float32 verts i meter, Uint32 index) + mesh.json (objektliste).
Bruk: python lag_mesh.py fremdrift.ifc kobling.csv utmappe"""
import sys, csv, json, multiprocessing, os
import numpy as np, ifcopenshell, ifcopenshell.geom
IFC, CSV, OUT = sys.argv[1:4]
rows = {r['GlobalId']: r for r in csv.DictReader(open(CSV, encoding='utf-8-sig'), delimiter=';')}
f = ifcopenshell.open(IFC)
els = [e for e in (f.by_guid(g) for g in rows) if e]
s = ifcopenshell.geom.settings(); s.set('use-world-coords', True)
it = ifcopenshell.geom.iterator(s, f, multiprocessing.cpu_count(), include=els)
objs = []; V = []; I = []; nv = 0
if it.initialize():
    while True:
        sh = it.get()
        v = np.array(sh.geometry.verts, dtype=np.float64).reshape(-1, 3); fa = np.array(sh.geometry.faces, dtype=np.int64).reshape(-1, 3)
        # merge duplicate verts at mm precision
        q = np.round(v, 3); uq, inv = np.unique(q, axis=0, return_inverse=True); fa = inv.reshape(-1)[fa]
        fa = fa[(fa[:, 0] != fa[:, 1]) & (fa[:, 1] != fa[:, 2]) & (fa[:, 0] != fa[:, 2])]
        objs.append({'id': sh.guid, 'v0': nv, 'nv': len(uq), 'i0': len(I) and sum(len(x) for x in I) or 0, 'ni': fa.size})
        V.append(uq); I.append((fa + nv).reshape(-1)); nv += len(uq)
        if not it.next(): break
V = np.concatenate(V); I = np.concatenate(I).astype(np.uint32)
# rotate 90° CCW in plan like the PDF/sonekart, centre
x, y, z = V[:, 0], V[:, 1], V[:, 2]
V = np.stack([-y, x, z], 1)
c = np.median(V, 0); V = (V - c).astype(np.float32)
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, 'mesh.bin'), 'wb') as fh: fh.write(V.tobytes()); fh.write(I.tobytes())
json.dump({'nv': int(len(V)), 'ni': int(len(I)), 'objs': objs}, open(os.path.join(OUT, 'mesh.json'), 'w'), separators=(',', ':'))
print(len(objs), len(V), len(I) // 3, os.path.getsize(os.path.join(OUT, 'mesh.bin')))
