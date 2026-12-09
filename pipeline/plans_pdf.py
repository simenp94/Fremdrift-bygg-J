"""Storey plans coloured by progress status. Usage: plans_pdf.py colored.ifc out.pdf"""
import sys, collections, re, multiprocessing
import numpy as np, ifcopenshell, ifcopenshell.geom, ifcopenshell.util.element as ue
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Patch
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely import affinity

COLORS = {'Ferdig - forsinket':'#1f8a80', 'Ferdig - på plan':'#33a854', 'Pågår - forsinket':'#f2801a', 'Pågår - på plan':'#ffcc1a',
          'Ikke startet - forsinket':'#d92626', 'Ikke startet - på plan':'#b3b8bf', 'Ikke koblet':'#e6ebfa'}
ORDER = list(COLORS)
f = ifcopenshell.open(sys.argv[1])
info = {}; delr = {}   # dekke-id -> deler (delte dekker tegnes via dekket; dekket har ingen egen geometri)
for e in f.by_type('IfcElement'):
    if e.is_a('IfcBuildingElementPart'): continue
    ps = ue.get_psets(e).get('Fremdrift_MSProject')
    if ps and ps.get('Dekke_GlobalId'):
        try: delr.setdefault(f.by_guid(ps['Dekke_GlobalId']).id(), []).append(e)
        except RuntimeError: pass
        continue
    if ps:
        st = ue.get_container(e); pv = ps.get('Plan_visualisering')
        if st and pv and not (st.Name or '').endswith('-' + pv):   # shafts shown on the plan given by their støpesone code
            st = next((s_ for s_ in f.by_type('IfcBuildingStorey') if (s_.Name or '').endswith('-' + pv)), st)
        if e.is_a('IfcSlab') and st:   # slab hosted on storey N = «dekke over» N-1 -> shown on plan N-1 (as AF sonekart)
            lst = [x for x in sorted(f.by_type('IfcBuildingStorey'), key=lambda s_: s_.Elevation or 0) if re.search(r'-(U\d|\d{2})$', x.Name or '')]
            if st in lst and lst.index(st) > 0: st = lst[lst.index(st) - 1]
        info[e.id()] = (e, ps, st)
s = ifcopenshell.geom.settings(); s.set('use-world-coords', True)
it = ifcopenshell.geom.iterator(s, f, multiprocessing.cpu_count(), include=[x[0] for x in info.values() if x[0].Representation] + [q for L in delr.values() for q in L])
foot = {}
if it.initialize():
    while True:
        sh = it.get()
        v = np.array(sh.geometry.verts).reshape(-1,3); fa = np.array(sh.geometry.faces).reshape(-1,3)
        tris = [Polygon(v[t][:, :2]) for t in fa]
        tris = [t for t in tris if t.area > 1e-6]
        if tris: foot[sh.id] = (unary_union(tris).buffer(0), v[:,2].min(), v[:,2].max())
        if not it.next(): break
for sid, L in delr.items():
    gs_ = [foot.pop(q.id()) for q in L if q.id() in foot]
    if gs_ and sid not in foot: foot[sid] = (unary_union([g for g, _, _ in gs_]).buffer(0), min(a for _, a, _ in gs_), max(b for _, _, b in gs_))
# rotate 90° CCW so the plan matches AF's sonekart (J1 left, J4 right)
foot = {k: (affinity.rotate(g, 90, origin=(0, 0)), a, b) for k, (g, a, b) in foot.items()}
print('footprints', len(foot))
cent = np.array([[g.centroid.x, g.centroid.y] for g,_,_ in foot.values()])
med = np.median(cent, axis=0); d = np.abs(cent - med).max(axis=1); lim = np.percentile(d, 95) * 1.6
good = [g for (g,_,_), dd in zip(foot.values(), d) if dd <= lim]
print('outliers dropped from extent:', len(foot) - len(good))
allx = unary_union(good); minx,miny,maxx,maxy = allx.bounds
# unit scale: model in mm -> show in m
sc = 1.0  # ifcopenshell.geom outputs metres
SD = next(iter(info.values()))[1]['Statusdato']; SRC = next(iter(info.values()))[1]['Kildefil']
storeys = sorted(f.by_type('IfcBuildingStorey'), key=lambda s: s.Elevation or 0)
from shapely.geometry import LineString
def split_cut(g, ps):
    """Deler et dekke langs støpeskjøtene. Gir ([(del-geometri, status), ...], [skjøtlinjer]) eller None."""
    from shapely.ops import split
    from shapely.geometry import Point, box
    try:
        J = []
        for t in ps['Støpeskjøter'].split('|'):
            v = list(map(float, t.split())); J.append([np.array(v[i:i + 2]) for i in range(0, len(v) - 1, 2)])
        n = int(ps.get('Antall_deler') or 0)
    except Exception:
        return None
    if not J or n < 2: return None
    x0, y0, x1, y1 = g.bounds; H = max(x1 - x0, y1 - y0) * 4 + 10; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; B = box(cx - H, cy - H, cx + H, cy + H)
    def ext(a, b):
        d = a - b; L = np.linalg.norm(d)
        return a + d / L * 3 * H if L > 1e-9 else a
    halves = []
    for P in J:
        hs = list(split(B, LineString([ext(P[0], P[1])] + P + [ext(P[-1], P[-2])])).geoms) if len(P) >= 2 else []
        halves.append(hs)
    out = []
    for k in range(1, n + 1):
        try:
            px, py = map(float, ps[f'Del{k}_punkt'].split()); pt = Point(px, py)
            js = [int(x) - 1 for x in (ps.get(f'Del{k}_skjøter') or '').split()]
        except Exception:
            continue
        geom = g
        for j in js:
            if j < len(halves) and len(halves[j]) >= 2:
                hj = min(halves[j], key=lambda r: r.distance(pt))
                geom = geom.intersection(hj)
        out.append((geom, ps.get(f'Del{k}_kategori') or ps.get('Aktivitet_status') or 'Ikke startet - på plan', js))
    lines = []
    for j, P in enumerate(J):
        if len(P) < 2: continue
        own = [pg for pg, _, js in out if j in js]   # skjøten vises bare i delene den faktisk deler
        lines.append(LineString(P).intersection(unary_union(own).buffer(0.01)) if own else LineString(P))
    return [(pg, st) for pg, st, _ in out], lines
def draw_geom(ax, g, fc, ec, lw, z, alpha=1):
    geoms = getattr(g, 'geoms', [g])
    for p in geoms:
        if p.geom_type != 'Polygon' or p.is_empty: continue
        xs, ys = p.exterior.xy
        ax.fill(np.array(xs)*sc, np.array(ys)*sc, fc=fc, ec=ec, lw=lw, zorder=z, alpha=alpha)
        for h in p.interiors:
            hx, hy = h.xy; ax.fill(np.array(hx)*sc, np.array(hy)*sc, fc='white', ec=ec, lw=lw*0.5, zorder=z+0.1)
with PdfPages(sys.argv[2]) as pdf:
    # summary page
    fig = plt.figure(figsize=(16.54, 11.69)); ax = fig.add_axes([0.08,0.1,0.6,0.78])
    names=[]; data=collections.defaultdict(list)
    for stv in storeys:
        els = [x for x in info.values() if x[2] == stv]
        if not els: continue
        names.append(stv.Name); c = collections.Counter(x[1]['Status'] for x in els)
        for k in ORDER: data[k].append(c.get(k,0))
    left = np.zeros(len(names))
    for k in ORDER:
        ax.barh(names, data[k], left=left, color=COLORS[k], label=k, edgecolor='white'); left += np.array(data[k])
    ax.set_xlabel('Antall objekter'); ax.legend(loc='lower right'); ax.set_title('Status per etasje (antall objekter)', loc='left', fontsize=14)
    ax.spines[['top','right']].set_visible(False)
    fig.text(0.08,0.94,'Bygg J – Plasstøpt betong: Fremdrift fra MS Project', fontsize=20, weight='bold')
    fig.text(0.08,0.915,f'Statusdato: {SD}   ·   Kilde: {SRC}   ·   Status = aktivitetens % fullført (koblet via støpesone / sjakt / etasje)', fontsize=10, color='#555')
    tot = collections.Counter(x[1]['Status'] for x in info.values())
    y=0.85
    fig.text(0.72,y,'Totalt',fontsize=13,weight='bold')
    for k in ORDER:
        y-=0.03; fig.text(0.72,y,'■',color=COLORS[k],fontsize=14); fig.text(0.74,y,f'{k}: {tot.get(k,0)}',fontsize=11)
    y-=0.05
    fig.text(0.72,y,'Statusregler',fontsize=13,weight='bold')
    for line in ['Ferdig: 100 %','Pågår: 1–99 %, planlagt slutt ≥ statusdato','Pågår - forsinket: 1–99 %, planlagt slutt passert',
                 'Forsinket oppstart: 0 %, planlagt start passert','Ikke startet: 0 %, start etter statusdato','Ikke koblet: fant ingen aktivitet']:
        y-=0.025; fig.text(0.72,y,line,fontsize=9.5)
    pdf.savefig(fig); plt.close(fig)
    for stv in storeys:
        els = [x for x in info.values() if x[2] == stv and x[0].id() in foot]
        if not els: continue
        fig = plt.figure(figsize=(16.54, 11.69))
        ax = fig.add_axes([0.03,0.06,0.64,0.84]); ax.set_aspect('equal'); ax.axis('off')
        draw_geom(ax, allx, '#f4f4f4', 'none', 0, 0)
        zone_geoms = collections.defaultdict(list); zone_info = {}
        for e, ps, _ in sorted(els, key=lambda x: {'IfcSlab':0,'IfcFooting':1}.get(x[0].is_a(), 2)):
            g = foot[e.id()][0]; cls = e.is_a()
            z = 1 if cls=='IfcSlab' else 2 if cls in ('IfcFooting','IfcBeam') else 3
            alpha = 0.55 if cls=='IfcSlab' else 1
            cut = split_cut(g, ps)
            if cut:   # dekke delt med støpeskjøter: hver del med egen status, skjøtene stiplet
                parts, lines = cut
                for pg, pst in parts: draw_geom(ax, pg, COLORS.get(pst) or COLORS.get(ps.get('Aktivitet_status'), COLORS['Ikke startet - på plan']), '#888', 0.15, z, alpha)
                for ln0 in lines:
                    seg = g.intersection(ln0)
                    for ln in getattr(seg, 'geoms', [seg]):
                        if ln.geom_type == 'LineString': ax.plot(*ln.xy, color='#0b4a8b', lw=1.2, ls='--', zorder=z + 0.5)
            else:
                draw_geom(ax, g, COLORS[ps['Status']], '#333' if cls!='IfcSlab' else '#888', 0.15 if cls=='IfcSlab' else 0.3, z, alpha)
            key = ps.get('Overordnet') or ''
            if key:
                zone_geoms[key].append(g)
                zi = zone_info.setdefault(key, collections.Counter()); zi[ps['Status']] += 1
        # zone labels (pour zones only, not shafts / whole floors)
        rows = []
        tmap = {}
        for e, ps, _ in els:
            k = ps.get('Aktivitet')
            if k: tmap.setdefault((ps.get('Overordnet'), k, ps.get('WBS')), ps)
        for key, gs in zone_geoms.items():
            if re.match(r'^J\d\.', key) or key.startswith('Sjakt'):
                u = unary_union(gs); p = u.representative_point()
                mm = re.match(r'^(J\d\.[\w\.]+(?: - Del \d)?)', key); lab = mm[1] if mm else key.split(' - plan')[0].replace('Sjakt ','')
                ax.text(p.x*sc, p.y*sc, lab, fontsize=6.5, ha='center', va='center', zorder=10,
                        bbox=dict(boxstyle='round,pad=0.15', fc='white', ec='none', alpha=0.75))
        ax.set_xlim(minx*sc-5, maxx*sc+5); ax.set_ylim(miny*sc-5, maxy*sc+5)
        fig.text(0.03,0.95,f'Bygg J – Plan {stv.Name.split("-",1)[-1]} med dekke over {stv.Name.split("-",1)[-1]}', fontsize=20, weight='bold')
        fig.text(0.03,0.925,f'Fremdriftsstatus pr. {SD}  ·  Kilde: {SRC}  ·  Vegger/søyler på planet heltrukket · dekke over planet halvtransparent · sjakt «Plan N til N+1» vises på plan N · orientert som AFs sonekart', fontsize=10, color='#555')
        handles = [Patch(fc=COLORS[k], ec='#333', label=k) for k in ORDER]
        fig.legend(handles=handles, loc='lower left', bbox_to_anchor=(0.03,0.01), ncol=6, fontsize=9, frameon=False)
        # activity table
        tx = fig.add_axes([0.69,0.05,0.30,0.85]); tx.axis('off')
        tx.text(0,1,'Aktiviteter i etasjen', fontsize=13, weight='bold', va='top')
        y = 0.965
        for (ov, k, wbs), ps in sorted(tmap.items(), key=lambda x: [int(n) for n in re.findall(r'\d+', x[0][2] or '0')]):
            if y < 0.02: tx.text(0, y, '… (flere aktiviteter, se CSV)', fontsize=7); break
            b = (re.search(r'Sone: (J\d)', ps.get('Sti','')) or [None,''])[1]
            name = (ov + ' / ' + k) if ov and ov != k else k
            if b and not name.startswith(b): name = b + ': ' + name
            name = name if len(name) < 62 else name[:60]+'…'
            tx.text(0, y, '■', color=COLORS[ps['Status']], fontsize=10, va='top')
            tx.text(0.04, y, name, fontsize=7.2, va='top')
            tx.text(0.04, y-0.014, f"{ps['Fullført_prosent']:.0f} %   plan {ps.get('Plan_start','')} → {ps.get('Plan_slutt','')}   [{ps['Status']}]" + ('  ✔ kontrollert' if ps.get('Statuskilde') == 'Kontrolldokument' else ''), fontsize=6.5, color='#555', va='top')
            y -= 0.034
        pdf.savefig(fig); plt.close(fig)
print('ok')
