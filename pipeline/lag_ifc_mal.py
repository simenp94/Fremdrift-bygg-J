"""Lager IFC-malen som appen bruker til «Eksporter IFC» (helt i nettleseren, uten Claude).

Bruk: lag_ifc_mal.py modell.ifc ut/ifc_mal.json

Malen er modellen med fargeplasser:
- 8 overflatestiler (seks kategorier + «Ikke koblet» + «Delt dekke»).
- Hvert direkte geometri-element har én IfcStyledItem som appen peker om til riktig stil.
- Hver IfcMappedItem (typegeometri) får sin egen kopi per objekt, og hver RepresentationMap får
  én variant per stil; appen bytter MappingSource til varianten for objektets kategori.
- Alle objekter står som «Ikke koblet» i malen.
I JSON-filen ligger linjenumrene appen skal skrive om, fotavtrykk (mm, modellkoordinater) og høyder for
alle dekker (til støpeskjøt-deler), og selve malen gzip-et og base64-kodet (feltet gz).
"""
import sys, json, gzip, base64, multiprocessing
import numpy as np
import ifcopenshell, ifcopenshell.api, ifcopenshell.geom, ifcopenshell.util.element as ue, ifcopenshell.util.unit as uu
from shapely.geometry import Polygon
from shapely.ops import unary_union

IFC_IN, OUT = sys.argv[1], sys.argv[2]
def hexc(h): return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
COLORS = {'Ferdig - forsinket': hexc('#1f8a80'), 'Ferdig - på plan': hexc('#33a854'), 'Pågår - forsinket': hexc('#f2801a'),
          'Pågår - på plan': hexc('#ffcc1a'), 'Ikke startet - forsinket': hexc('#d92626'), 'Ikke startet - på plan': hexc('#b3b8bf'),
          'Ikke koblet': (0.90, 0.92, 0.98), 'Delt dekke': (0.80, 0.82, 0.85)}
f = ifcopenshell.open(IFC_IN)
msc = 1.0 / uu.calculate_unit_scale(f)
own = f.by_type('IfcOwnerHistory'); own = own[0] if own else None
body = next((c for c in f.by_type('IfcGeometricRepresentationSubContext') if c.ContextIdentifier == 'Body'), None) or f.by_type('IfcGeometricRepresentationContext')[0]

styles = {}
for name, rgb in COLORS.items():
    s = ifcopenshell.api.run('style.add_style', f, name=f'Fremdrift - {name}')
    ifcopenshell.api.run('style.add_surface_style', f, style=s, ifc_class='IfcSurfaceStyleShading',
        attributes={'SurfaceColour': {'Name': None, 'Red': rgb[0], 'Green': rgb[1], 'Blue': rgb[2]},
                    'Transparency': 0.5 if name == 'Ikke koblet' else 0.85 if name == 'Delt dekke' else 0.0})
    styles[name] = s
DEF = styles['Ikke koblet']

variants = {}   # orig map id -> {stil: variant map}
def variant(rmap, stname):
    d = variants.setdefault(rmap.id(), {})
    if stname not in d:
        rep = rmap.MappedRepresentation; items = []
        for it in rep.Items:
            ni = ue.copy(f, it); f.createIfcStyledItem(ni, [styles[stname]], None); items.append(ni)
        nrep = f.createIfcShapeRepresentation(rep.ContextOfItems, rep.RepresentationIdentifier, rep.RepresentationType, items)
        d[stname] = f.createIfcRepresentationMap(rmap.MappingOrigin, nrep)
    return d[stname]

el, seen_items = {}, set()
CLASSES = ('IfcWall', 'IfcColumn', 'IfcSlab', 'IfcFooting', 'IfcBeam', 'IfcMember')   # som map_progress.py
for e in f.by_type('IfcElement'):
    if not e.Representation or e.is_a() not in CLASSES: continue
    si_l, mi_l = [], []
    for rep in e.Representation.Representations:
        if rep.RepresentationIdentifier != 'Body': continue
        items = list(rep.Items)
        for i, it in enumerate(items):
            if it.is_a('IfcMappedItem'):
                src = it.MappingSource
                for k in COLORS: variant(src, k)
                nm = f.createIfcMappedItem(variants[src.id()]['Ikke koblet'], it.MappingTarget)   # egen kopi per objekt
                items[i] = nm; mi_l.append([nm.id(), src.id(), it.MappingTarget.id()])
            else:
                if it.id() in seen_items: continue
                seen_items.add(it.id())
                sis = [x for x in f.get_inverse(it) if x.is_a('IfcStyledItem')]
                if not sis: sis = [f.createIfcStyledItem(it, [DEF], None)]
                for s in sis: s.Styles = [DEF]; si_l.append([s.id(), it.id()])
        rep.Items = items
    if si_l or mi_l: el[e.GlobalId] = [e.id(), si_l, mi_l]

# fotavtrykk + høyde for alle dekker (mm, modellkoordinater)
slabs = {}
gs = ifcopenshell.geom.settings(); gs.set('use-world-coords', True)
SL = f.by_type('IfcSlab')
it = ifcopenshell.geom.iterator(gs, f, multiprocessing.cpu_count(), include=SL)
if it.initialize():
    while True:
        sh = it.get(); v = np.array(sh.geometry.verts).reshape(-1, 3); fa = np.array(sh.geometry.faces).reshape(-1, 3)
        tris = [Polygon(v[t][:, :2]) for t in fa]; tris = [t for t in tris if t.area > 1e-6]
        if tris:
            g = unary_union(tris).buffer(0).simplify(0.002)
            polys = [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon' and p.area > 1e-3]
            r = lambda cs: [[round(x * msc, 1), round(y * msc, 1)] for x, y in list(cs)[:-1]]
            se = f.by_id(sh.id); cn = ue.get_container(se)
            slabs[se.GlobalId] = {'st': cn.id() if cn else None, 'z0': round(float(v[:, 2].min()) * msc, 1), 'z1': round(float(v[:, 2].max()) * msc, 1),
                'p': [[r(p.exterior.coords)] + [r(h.coords) for h in p.interiors if Polygon(h).area > 0.01] for p in polys]}
        if not it.next(): break

tmp = OUT + '.ifc'; f.write(tmp)
raw = open(tmp, 'rb').read()
txt = raw.decode('latin-1')
assert txt.rstrip().endswith('END-ISO-10303-21;')
meta = {'v': 1, 'schema': f.schema, 'maxId': max(x.id() for x in f), 'ctx': body.id(), 'oh': own.id() if own else None,
        'unit_mm': msc, 'styles': {k: s.id() for k, s in styles.items()},
        'maps': {str(k): {s: m.id() for s, m in d.items()} for k, d in variants.items()}, 'el': el, 'slabs': slabs}
meta['gz'] = base64.b64encode(gzip.compress(raw, 9)).decode()
json.dump(meta, open(OUT, 'w'), separators=(',', ':'))
print('objekter', len(el), 'kart', len(variants), 'dekker', len(slabs), 'maxId', meta['maxId'], 'MB', round(len(json.dumps(meta)) / 1e6, 1))
