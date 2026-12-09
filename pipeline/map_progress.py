"""Map MS Project progress onto IFC elements. Usage: map_progress.py tasks.json in.ifc out.ifc mapping.csv mpp_name"""
import sys, json, re, csv, collections, datetime
import ifcopenshell, ifcopenshell.util.element as ue, ifcopenshell.api, ifcopenshell.guid

tj = json.load(open(sys.argv[1])); IFC_IN, IFC_OUT, MAP_CSV, SRC = sys.argv[2:6]
KONTROLL = sys.argv[6] if len(sys.argv) > 6 and sys.argv[6] not in ('', '-') else None
OBJEKTER = sys.argv[7] if len(sys.argv) > 7 and sys.argv[7] not in ('', '-') else None
# referanseplan for forsinket / på plan (fronten Rev.5 17.09 som JSON fra mpp_to_json.py); uten den brukes gjeldende plan
REFJ = sys.argv[8] if len(sys.argv) > 8 else None   # CSV fra mobilappen: én rad per registrert objekt (GlobalId)
STATUS_DATE = tj['status_date'][:10]
T = {t['uid']: t for t in tj['tasks']}
kids = collections.defaultdict(list)
for t in tj['tasks']:
    if t['parent'] is not None: kids[t['parent']].append(t)
def path(t):
    p=[]
    while t: p.append(t['name']); t=T.get(t['parent'])
    return ' > '.join(reversed(p[:-2]))  # drop project root rows
def ancestors(t):
    while t: yield t; t=T.get(t['parent'])

LV = ['U3','U2','U1','01','02','03','04','05','06','07','08','09','10','11','12','13','14','15']
def lvnorm(x):
    x=x.upper().strip()
    if x.startswith('U'): return x
    return '%02d'%int(x) if x.isdigit() else x

# --- index 1: pour zones (støpesoner) "J1.U1.1", "J2.U1.1 - Del 1" -> "J2.U1.1-1"
zone_idx = {}
zre = re.compile(r'^(J\d)\.(U\d|\d{2})\.(\d+)(?:\s*-\s*Del\s*(\d+))?\b')
for t in tj['tasks']:
    m = zre.match(t['name'])
    if m:
        k = f"{m[1]}.{m[2]}.{int(m[3])}" + (f"-{m[4]}" if m[4] else '')
        zone_idx.setdefault(k, t)
    m2 = re.match(r'^(J\d)\.(05)$', t['name'])
    if m2: zone_idx.setdefault(t['name'], t)
# --- index 2: floor summaries "Plasstøpt betong U1" within each building zone J1..J4
bld_of = {}
for t in tj['tasks']:
    m = re.match(r'^Sone: (J\d)', t['name'])
    if m:
        for d in [t]:
            stack=[t]
            while stack:
                x=stack.pop(); bld_of[x['uid']]=m[1]; stack+=kids[x['uid']]
floor_idx = {}
for t in tj['tasks']:
    m = re.match(r'^Plasstøpt betong (U\d|\d{2})\b', t['name'])
    if m and t['uid'] in bld_of: floor_idx.setdefault((bld_of[t['uid']], m[1]), t)
# --- index 3: shafts "Sjakt C.1", "Sjakt G2 og G4" -> children "Plan 05 til 06"
shaft_idx = {}
for t in tj['tasks']:
    m = re.match(r'^Sjakt ([A-Z][\.\d]*\d(?:\s*og\s*[A-Z]\d)?)', t['name'])
    if m:
        for code in re.split(r'\s*og\s*', m[1]): shaft_idx[code.replace('.','')] = t
def shaft_child(st, lvl):
    for c in kids[st['uid']]:
        m = re.match(r'^Plan (U\d|\d+) til', c['name'])
        if m and lvnorm(m[1]) == lvl: return c
    return None
# --- index 4: upper floors (>=06) per building: Fase 2.1 walls / Fase 2.2 påstøp
upper_idx = {}
for t in tj['tasks']:
    b = bld_of.get(t['uid'])
    if not b: continue
    m = re.match(r'^Konstruktiv påstøp plan (\d+)(?: og (\d+))?', t['name'])
    if m:
        for n in [m[1], m[2]]:
            if n: upper_idx.setdefault((b,'slab','%02d'%int(n)), t)
    m = re.match(r'^Dekke over plan (\d+)', t['name'])
    if m and T[t['parent']]['name'].startswith('Fase 2.1'):
        sib = kids[t['parent']]; i = sib.index(t)
        if i+1 < len(sib) and sib[i+1]['name'].startswith('Betongarbeider'):
            upper_idx.setdefault((b,'wall','%02d'%(int(m[1])+1)), sib[i+1])

def pick_child(zt, cls):
    """Within a pour-zone task, choose the sub-activity matching element type."""
    ch = kids[zt['uid']]
    if not ch: return zt, ''
    if cls in ('IfcSlab',):
        pats = ['dekke over', 'dekke', 'bunnplate']
    elif cls in ('IfcFooting',):
        pats = ['fundament', 'bunnplate']
    else:
        pats = ['vegger og søyler', 'vegger', 'søyler']
    for p in pats:
        for c in ch:
            if p in c['name'].lower(): return c, '+deloppgave'
    return zt, ''

CLASSES = ('IfcWall','IfcColumn','IfcSlab','IfcFooting','IfcBeam','IfcMember')
def storey_lvl(st):
    if not st: return None
    m = re.search(r'-(U\d|\d{2})', st.Name or '')
    return m[1] if m else None

def match(e, ps, st, derived=None):
    cls = e.is_a()
    zone = (ps.get('Construction') or {}).get('SHB-A_Støpesone') or derived
    ws = (ps.get('Identity Data') or {}).get('Workset') or ''
    bld = (re.search(r'_(J\d)$', ws) or [None,None])[1]
    lvl = storey_lvl(st)
    if zone:
        z = zone.strip().replace('-', '.', 2) if re.match(r'^J\d-', zone) else zone.strip()
        m = re.match(r'^(J\d)\.(U\d|\d{2})\.(\d+)(?:-(\d))?$', z)
        if m:
            k = f"{m[1]}.{m[2]}.{int(m[3])}" + (f"-{m[4]}" if m[4] else '')
            for kk, how in [(k,'Støpesone'), (k.split('-')[0],'Støpesone (uten del)'), (k+'-1','Støpesone (antatt Del 1)')]:
                if kk in zone_idx:
                    t, sub = pick_child(zone_idx[kk], cls); return t, how+sub, zone
            if (m[1], m[2]) in floor_idx:
                t, sub = floor_idx[(m[1], m[2])], ''
                return t, 'Støpesone->etasje (sone ikke i plan)', zone
        m = re.match(r'^(J\d)\.(\d{2})$', z)
        if m and z in zone_idx: t,sub=pick_child(zone_idx[z],cls); return t,'Støpesone'+sub,zone
        m = re.match(r'^([A-I]\d)\.(U\d|\d{2})$', z)
        if m:
            sh = shaft_idx.get(m[1]); L = m[2]
            if sh:
                # Bekreftet av Simen: sjaktstøp "Plan N-1 til N" vises sammen med plan N (sone «dekke over N»)
                # Bekreftet (Simen, korrigert): sjaktstøp "Plan N til N+1" hører til plan N / dekke over N
                climbs = []
                for c in kids[sh['uid']]:
                    mm = re.match(r'^Plan (U\d|\d+) til (U\d|\d+)', c['name'])
                    if mm:
                        climbs.append((LV.index(lvnorm(mm[1])) if lvnorm(mm[1]) in LV else 99, lvnorm(mm[2]), c))
                        if lvnorm(mm[1]) == L: return c, 'Sjakt+plan ("Plan N til N+1" -> plan N)', zone
                if climbs and L in LV and LV.index(L) > max(x[0] for x in climbs if x[0] < 99):
                    for _, end, c in climbs:
                        if end == L: return c, 'Sjakt øverste plan (siste klatrestøp "til N")', zone
                # start level of climbing from milestone "Oppstart klatring ... fra plan X" (else from shaft name)
                ms = next((re.search(r'fra plan (U\d|\d+)', c['name']) for c in kids[sh['uid']] if c['name'].startswith('Oppstart klatring')), None) \
                     or re.search(r'plan (U\d|\d+) til', sh['name'])
                X = lvnorm(ms[1]) if ms else None
                if X in LV and L in LV and LV.index(L) >= LV.index(X) and climbs:
                    c = min(climbs, key=lambda x: x[0])[2]
                    return c, f'Sjakt fra klatrestart (plan {X}) -> første klatrestøp', zone
            sz = SHAFTZONE.get(e.id())
            if sz and (zone_idx.get(sz) or zone_idx.get(sz.split('-')[0])):
                t, sub = pick_child(zone_idx.get(sz) or zone_idx.get(sz.split('-')[0]), cls)
                return t, f'Sjakt støpes med etasjen (sone {sz} fra geometri)'+sub, zone
            if L in LV[:8] and bld and (bld, L) in floor_idx:
                t, sub = pick_child(floor_idx[(bld, L)], cls)
                return t, f'Sjakt støpes med etasjen ({bld} plan {L})'+sub, zone
            if L not in LV[:8] and bld and (bld,'wall',L) in upper_idx:
                return upper_idx[(bld,'wall',L)], 'Sjakt plan 06+ -> fase 2.1', zone
            if sh: return sh, 'Sjakt (plan ikke funnet)', zone
            return None, 'Sjakt ikke i plan', zone
        m = re.match(r'^(J\d)\.(\d{2})\.\d', z)
        if m and m[2] not in LV[:8]:
            key = (m[1], 'slab' if cls=='IfcSlab' else 'wall', m[2])
            if key in upper_idx: return upper_idx[key], 'Støpesone plan 06+ -> fase 2.1/2.2', zone
        return None, 'Ukjent støpesone-format', zone
    # fallback: building (workset) + storey
    if bld and lvl:
        if lvl in LV[:8]:
            fl = lvl
            if cls == 'IfcSlab':  # slab hosted on storey N = "dekke over plan N-1"
                i = LV.index(lvl); fl = LV[i-1] if i > 0 else lvl
            if (bld, fl) in floor_idx:
                t, sub = pick_child(floor_idx[(bld, fl)], cls)
                return t, f'Etasje-fallback (ingen støpesone, {bld} plan {fl})'+sub, None
        else:
            key = (bld, 'slab' if cls=='IfcSlab' else 'wall', lvl)
            if key in upper_idx: return upper_idx[key], 'Etasje plan 06+ -> fase 2.1/2.2', None
    return None, 'Ingen kobling', None

# ---- manual overrides from kontrolldokument (Excel): one row per activity, keyed on Aktivitet_UID
OVR = {}
if KONTROLL:
    if KONTROLL.lower().endswith('.csv'):   # aktivitetsfila eksportert fra appen kan brukes direkte
        with open(KONTROLL, encoding='utf-8-sig', newline='') as fh: KROWS = list(csv.DictReader(fh, delimiter=';'))
    else:
        import openpyxl
        ws = openpyxl.load_workbook(KONTROLL, data_only=True)['Kontroll']
        hdr = [c.value for c in ws[1]]
        KROWS = [dict(zip(hdr, row)) for row in ws.iter_rows(min_row=2, values_only=True)]
    for r in KROWS:
        r = {k: (v if v != '' else None) if isinstance(v, str) and k in ('Kontrollert %',) else v for k, v in r.items()}; st_ = (r.get('Kontrollert status') or '').strip() if isinstance(r.get('Kontrollert status'), str) else ''
        pc = r.get('Kontrollert %')
        if not r.get('Aktivitet_UID') or (not st_ and pc in (None, '')): continue
        uid = int(r['Aktivitet_UID']); t = T.get(uid)
        if not t: continue
        if st_ == 'Ferdig': pct = 100.0
        elif st_ == 'Ikke startet': pct = 0.0
        elif pc not in (None, ''):
            pct = float(pc)
        else: pct = t['pct'] if 0 < t['pct'] < 100 else 50.0
        if st_ == 'Pågår': pct = min(max(pct, 1.0), 99.0)
        OVR[uid] = dict(mpp=t['pct'], dato=str(r.get('Kontrolldato') or '')[:10], kom=r.get('Kommentar') or '', av=r.get('Kontrollert av') or '')
        t['pct'] = pct
    print('overstyringer fra kontrolldokument:', len(OVR))

# ---- object registrations from the mobile app (per GlobalId); object keeps its activity tags, gets own status
OBJR = {}; DELER = {}
if OBJEKTER:
    with open(OBJEKTER, encoding='utf-8-sig', newline='') as fh:
        for r in csv.DictReader(fh, delimiter=';'):
            if r.get('GlobalId') and r.get('Del'):
                DELER.setdefault(r['GlobalId'], []).append(r); continue
            if not (r.get('GlobalId') and r.get('Kontrollert status')): continue
            if r.get('Del'): DELER.setdefault(r['GlobalId'], []).append(r)   # del av dekke delt med støpeskjøter
            else: OBJR[r['GlobalId']] = r
    print('objektregistreringer:', len(OBJR))

REFT = {t['uid']: t for t in json.load(open(REFJ))['tasks']} if REFJ else {}
def status_of(t, done=None):
    """Seks kategorier som i appen: Ferdig/Pågår/Ikke startet × forsinket/på plan, målt mot referanseplanen."""
    p = t['pct']; sd = STATUS_DATE; ref = REFT.get(t.get('uid')) or t
    d10 = lambda v: (v or '')[:10]; rs, rf = d10(ref.get('start')), d10(ref.get('finish'))
    if done is None and t.get('uid') in OVR and p >= 100: done = OVR[t['uid']].get('dato')
    if p >= 100:
        d = d10(done) or d10(t.get('afinish')) or d10(t.get('finish'))
        return 'Ferdig - forsinket' if rf and d and d > rf else 'Ferdig - på plan'
    if p > 0:
        return 'Pågår - forsinket' if rf and max(d10(t.get('finish')), sd) > rf else 'Pågår - på plan'
    return 'Ikke startet - forsinket' if rs and max(d10(t.get('start')), sd) > rs else 'Ikke startet - på plan'
KAT = lambda st: {'Ferdig': 100.0, 'Pågår': 50.0}.get(st, 0.0)

def hexc(h): return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
COLORS = {'Ferdig - forsinket': hexc('#1f8a80'), 'Ferdig - på plan': hexc('#33a854'), 'Pågår - forsinket': hexc('#f2801a'),
          'Pågår - på plan': hexc('#ffcc1a'), 'Ikke startet - forsinket': hexc('#d92626'), 'Ikke startet - på plan': hexc('#b3b8bf'),
          'Ikke koblet': (0.90, 0.92, 0.98), 'Delt dekke': (0.80, 0.82, 0.85)}

f = ifcopenshell.open(IFC_IN)
own = f.by_type('IfcOwnerHistory'); own = own[0] if own else None

# ---- derive pour-zone polygons from objects that HAVE støpesone, assign to objects without (per AF sonekart logic)
import multiprocessing, numpy as np, ifcopenshell.geom
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely import STRtree
cand = [e for e in f.by_type('IfcElement') if e.is_a() in CLASSES]
gs = ifcopenshell.geom.settings(); gs.set('use-world-coords', True)
git = ifcopenshell.geom.iterator(gs, f, multiprocessing.cpu_count(), include=cand)
FP = {}
if git.initialize():
    while True:
        sh = git.get(); v = np.array(sh.geometry.verts).reshape(-1,3); fa = np.array(sh.geometry.faces).reshape(-1,3)
        tr = [Polygon(v[t][:, :2]) for t in fa]; tr = [t for t in tr if t.area > 1e-6]
        if tr: FP[sh.id] = unary_union(tr).buffer(0)
        if not git.next(): break
def elem_level(e, st):
    l = storey_lvl(st)
    if l and e.is_a() == 'IfcSlab' and l in LV:
        i = LV.index(l); l = LV[i-1] if i > 0 else l
    return l
ZPOLY = collections.defaultdict(lambda: {'slab': [], 'other': []})
for e in cand:
    ps0 = ue.get_psets(e); z = (ps0.get('Construction') or {}).get('SHB-A_Støpesone')
    if not z or e.id() not in FP: continue
    zz = z.strip().replace('-', '.', 2) if re.match(r'^J\d-', z) else z.strip()
    m = re.match(r'^(J\d)\.(U\d|\d{2})\.(\d+)(?:-(\d))?$', zz)
    if not m or m[2] not in LV[2:8]: continue
    code = f"{m[1]}.{m[2]}.{int(m[3])}" + (f"-{m[4]}" if m[4] else '')
    if code not in zone_idx and code.split('-')[0] not in zone_idx: continue
    ZPOLY[(m[2], code)]['slab' if e.is_a()=='IfcSlab' else 'other'].append(FP[e.id()])
ZONES = collections.defaultdict(list)   # level -> [(code, polygon)]
for (lvl, code), d in ZPOLY.items():
    poly = unary_union(d['slab']) if d['slab'] else unary_union(d['other']).convex_hull
    ZONES[lvl].append((code, poly))
DERIVED = {}; BUNNPLATE = {}; SHAFTZONE = {}
def best_zone(g, lvl):
    best = None
    for code, poly in ZONES.get(lvl, []):
        a = g.intersection(poly).area if g.intersects(poly) else 0
        score = (-a, 0 if a > 0 else g.distance(poly))
        if best is None or score < best[0]: best = (score, code)
    if best and (best[0][0] < 0 or best[0][1] <= 1.5): return best[1]
for e in cand:
    zc = (ue.get_psets(e).get('Construction') or {}).get('SHB-A_Støpesone') or ''
    m = re.match(r'^([A-I]\d)\.(U\d|\d{2})$', zc.strip())
    if m and e.id() in FP:
        bz = best_zone(FP[e.id()], m[2])
        if bz: SHAFTZONE[e.id()] = bz
for e in cand:
    ps0 = ue.get_psets(e)
    if (ps0.get('Construction') or {}).get('SHB-A_Støpesone') or e.id() not in FP: continue
    if (ps0.get('Identity Data') or {}).get('Workset','').endswith('Stål'): continue
    # Bunnplate: slab on storey L lying inside a zone of level L whose task has a "Bunnplate" sub-activity
    if e.is_a() == 'IfcSlab':
        sl = storey_lvl(ue.get_container(e)); g = FP[e.id()]; hit = None
        for code, poly in ZONES.get(sl, []):
            zt = zone_idx.get(code) or zone_idx.get(code.split('-')[0])
            if zt and any('bunnplate' in c['name'].lower() for c in kids[zt['uid']]) and g.intersects(poly) \
               and g.intersection(poly).area > 0.3 * g.area:
                hit = code
        if hit: BUNNPLATE[e.id()] = hit; continue
    lvl = elem_level(e, ue.get_container(e))
    if lvl not in ZONES: continue
    g = FP[e.id()]; best = None
    for code, poly in ZONES[lvl]:
        a = g.intersection(poly).area if g.intersects(poly) else 0
        dist = 0 if a > 0 else g.distance(poly)
        score = (-a, dist)
        if best is None or score < best[0]: best = (score, code)
    if best and (best[0][0] < 0 or best[0][1] <= 1.5):
        DERIVED[e.id()] = best[1]
print('bunnplate:', BUNNPLATE); print('zone polygons:', {k: len(v) for k, v in ZONES.items()}, 'derived:', len(DERIVED))
rows = []; elem_status = {}
for e in f.by_type('IfcElement'):
    if not e.is_a() in CLASSES: continue
    ps = ue.get_psets(e); st = ue.get_container(e)
    if e.id() in BUNNPLATE:
        c0 = BUNNPLATE[e.id()]; zt0 = zone_idx.get(c0) or zone_idx.get(c0.split('-')[0])
        t = next(c for c in kids[zt0['uid']] if 'bunnplate' in c['name'].lower())
        how, zone = 'Bunnplate i støpesone (avledet fra geometri)', c0 + ' (avledet)'
    else:
        t, how, zone = match(e, ps, st, DERIVED.get(e.id()))
    if e.id() in DERIVED and t:
        how = 'Støpesone avledet fra geometri (' + how + ')'; zone = DERIVED[e.id()] + ' (avledet)'
    stt = status_of(t) if t else 'Ikke koblet'
    old = (ps.get('SHB-Fremdrift') or {}).get('SHB_Utført_Påbegynt_Ikke-startet')
    zt = None
    if t:
        zt = next((a for a in ancestors(t) if zre.match(a['name']) or a['name'].startswith('Sjakt') or a['name'].startswith('Plasstøpt')), t)
    vals = {'Status': stt, 'Fullført_prosent': float(t['pct']) if t else 0.0,
            'Koblingsmetode': how, 'Støpesone_IFC': zone or '', 'Statusdato': STATUS_DATE, 'Kildefil': SRC}
    if t:
        vals.update({'Aktivitet_UID': int(t['uid']), 'Aktivitet_ID': int(t['id']), 'WBS': t['wbs'] or '',
            'Aktivitet': t['name'], 'Overordnet': zt['name'] if zt else '', 'Sti': path(t),
            'Plan_start': (t['start'] or '')[:10], 'Plan_slutt': (t['finish'] or '')[:10],
            'Faktisk_start': (t['astart'] or '')[:10], 'Faktisk_slutt': (t['afinish'] or '')[:10],
            'Ansvarlig': t['resp'] or '',
            'Statuskilde': 'Kontrolldokument' if t['uid'] in OVR else 'MS Project'})
        if t['uid'] in OVR:
            o = OVR[t['uid']]
            vals.update({'MPP_prosent': float(o['mpp']), 'Kontroll_dato': o['dato'], 'Kontroll_kommentar': str(o['kom']), 'Kontrollert_av': str(o['av'])})
    _mz = re.match(r'^[A-I]\d\.(U\d|\d{2})$', (zone or '').strip())
    vals['Plan_visualisering'] = _mz[1] if _mz else (storey_lvl(st) or '')
    o = OBJR.get(e.GlobalId)
    if o:
        sto = o['Kontrollert status']; p = 100.0 if sto == 'Ferdig' else 0.0 if sto == 'Ikke startet' else float(o.get('Kontrollert %') or 50)
        if sto == 'Pågår': p = min(max(p, 1.0), 99.0)
        stt_o = status_of({**t, 'pct': p}, done=o.get('Kontrolldato') if p >= 100 else None) if t else ('Ferdig - på plan' if p >= 100 else 'Pågår - på plan' if p > 0 else 'Ikke startet - på plan')
        vals.update({'Aktivitet_status': stt, 'Aktivitet_prosent': float(t['pct']) if t else 0.0, 'Status': stt_o, 'Fullført_prosent': p,
                     'Statuskilde': 'Objektregistrering', 'Objekt_kontroll_dato': o.get('Kontrolldato') or '',
                     'Objekt_kontrollert_av': o.get('Kontrollert av') or '', 'Objekt_kommentar': o.get('Kommentar') or ''})
        if o.get('Støpeskjøter'):   # dekke delt med støpeskjøter (knekte linjer, plan-koordinater som PDF-planene); én egenskapsgruppe per del
            dl = sorted(DELER.get(e.GlobalId, []), key=lambda r: int(r['Del']))
            vals.update({'Støpeskjøter': o['Støpeskjøter'], 'Antall_deler': len(dl)})
            for r in dl:
                n = r['Del']
                dst = r.get('Kontrollert status') or ''
                dp = float(r.get('Kontrollert %') or KAT(dst)) if dst else None
                vals[f'Del{n}_kategori'] = (status_of({**t, 'pct': dp}, done=r.get('Kontrolldato') if dp >= 100 else None) if t else dst) if dst else stt
                vals.update({f'Del{n}_status': dst or 'Følger aktivitet', f'Del{n}_prosent': dp if dst else (float(t['pct']) if t else 0.0),
                             f'Del{n}_andel': float(r.get('Del andel %') or 0), f'Del{n}_punkt': r.get('Del punkt') or '',
                             f'Del{n}_skjøter': r.get('Del skjøter') or '', f'Del{n}_kontrolldato': r.get('Kontrolldato') or ''})
        stt = stt_o
    pset = ifcopenshell.api.run('pset.add_pset', f, product=e, name='Fremdrift_MSProject')
    ifcopenshell.api.run('pset.edit_pset', f, pset=pset, properties=vals)
    elem_status[e.id()] = stt
    vis = st.Name if st else ''
    mz = re.match(r'^[A-I]\d\.(U\d|\d{2})$', (zone or '').strip())
    if mz:
        vis = next((s_.Name for s_ in f.by_type('IfcBuildingStorey') if re.search(r'-' + mz[1] + r'$', s_.Name or '')), vis)
    vals_vis = vis
    rows.append(dict(GlobalId=e.GlobalId, Klasse=e.is_a(), Navn=e.Name, Etasje=st.Name if st else '', Vises_paa_etasje=vis, Workset=(ps.get('Identity Data') or {}).get('Workset'),
        Stopesone=zone or '', Status=stt, Prosent=t['pct'] if t else '', Aktivitet=t['name'] if t else '', WBS=t['wbs'] if t else '',
        Overordnet=zt['name'] if zt else '', Koblingsmetode=how, UID=t['uid'] if t else '',
        Statuskilde=('Objektregistrering' if o else 'Kontrolldokument' if t and t['uid'] in OVR else 'MS Project') if t or o else '', SHB_status_i_modell=old or ''))

# ---- colouring
ctx = None
styles = {}
for name, rgb in COLORS.items():
    s = ifcopenshell.api.run('style.add_style', f, name=f'Fremdrift - {name}')
    ifcopenshell.api.run('style.add_surface_style', f, style=s, ifc_class='IfcSurfaceStyleShading',
        attributes={'SurfaceColour': {'Name': None, 'Red': rgb[0], 'Green': rgb[1], 'Blue': rgb[2]},
                    'Transparency': 0.5 if name == 'Ikke koblet' else 0.85 if name == 'Delt dekke' else 0.0})
    styles[name] = s
def restyle_item(item, style):
    sis = [x for x in f.get_inverse(item) if x.is_a('IfcStyledItem')]
    if sis:
        for si in sis: si.Styles = [style]
    else:
        f.createIfcStyledItem(item, [style], None)
mapcache = {}
def styled_map(rmap, stname):
    key = (rmap.id(), stname)
    if key in mapcache: return mapcache[key]
    rep = rmap.MappedRepresentation
    new_items = []
    for it in rep.Items:
        ni = ifcopenshell.util.element.copy(f, it)   # shallow copy of top geometric item
        f.createIfcStyledItem(ni, [styles[stname]], None)
        new_items.append(ni)
    nrep = f.createIfcShapeRepresentation(rep.ContextOfItems, rep.RepresentationIdentifier, rep.RepresentationType, new_items)
    nm = f.createIfcRepresentationMap(rmap.MappingOrigin, nrep)
    mapcache[key] = nm; return nm
for e in f.by_type('IfcElement'):
    stt = elem_status.get(e.id())
    if not stt or not e.Representation: continue
    for rep in e.Representation.Representations:
        if rep.RepresentationIdentifier != 'Body': continue
        items = list(rep.Items); changed = False
        for i, it in enumerate(items):
            if it.is_a('IfcMappedItem'):
                items[i] = f.createIfcMappedItem(styled_map(it.MappingSource, stt), it.MappingTarget); changed = True
            else:
                restyle_item(it, styles[stt])
        if changed: rep.Items = items
# ---- dekker delt med støpeskjøter: hver del blir et eget IfcBuildingElementPart (samlet under dekket) med egen farge og status
SPLIT = {e.id(): e for e in f.by_type('IfcSlab') if e.GlobalId in DELER and (OBJR.get(e.GlobalId) or {}).get('Støpeskjøter')}
if SPLIT:
    from shapely.ops import split as shp_split
    from shapely.geometry import Point, box, LineString, MultiPolygon
    from shapely import affinity
    from shapely.ops import unary_union
    import ifcopenshell.util.element as ue2, ifcopenshell.util.unit as uu
    msc = 1.0 / uu.calculate_unit_scale(f)   # meter -> modellenhet (mm)
    body = next((c for c in f.by_type('IfcGeometricRepresentationSubContext') if c.ContextIdentifier == 'Body'), None) or f.by_type('IfcGeometricRepresentationContext')[0]
    gs = ifcopenshell.geom.settings(); gs.set('use-world-coords', True)
    git = ifcopenshell.geom.iterator(gs, f, multiprocessing.cpu_count(), include=list(SPLIT.values())); GEO = {}
    if git.initialize():
        while True:
            sh = git.get(); v = np.array(sh.geometry.verts).reshape(-1, 3); fa = np.array(sh.geometry.faces).reshape(-1, 3)
            tris = [Polygon(v[t_][:, :2]) for t_ in fa]; tris = [t_ for t_ in tris if t_.area > 1e-6]
            if tris: GEO[sh.id] = (unary_union(tris).buffer(0), v[:, 2].min(), v[:, 2].max())
            if not git.next(): break
    def prof(poly):
        poly = poly.buffer(0).simplify(0.002)   # fjern degenererte hull/splinter fra trekant-unionen
        if poly.geom_type != 'Polygon': poly = max(poly.geoms, key=lambda q: q.area)
        poly = Polygon(poly.exterior.coords, [h.coords for h in poly.interiors if Polygon(h).area > 0.01])
        ring = lambda cs: f.createIfcPolyline([f.createIfcCartesianPoint((float(x * msc), float(y * msc))) for x, y in list(cs)])
        if poly.interiors:
            return f.createIfcArbitraryProfileDefWithVoids('AREA', None, ring(poly.exterior.coords), [ring(h.coords) for h in poly.interiors])
        return f.createIfcArbitraryClosedProfileDef('AREA', None, ring(poly.exterior.coords))
    nparts = 0
    for eid, e in SPLIT.items():
        if eid not in GEO: continue
        gw, z0, z1 = GEO[eid]; g = affinity.rotate(gw, 90, origin=(0, 0))   # samme roterte plan-ramme som appen/CSV
        o = OBJR[e.GlobalId]; dl = sorted(DELER[e.GlobalId], key=lambda r: int(r['Del']))
        J = [[np.array(list(map(float, t_.split()))[i:i + 2]) for i in range(0, len(t_.split()) - 1, 2)] for t_ in o['Støpeskjøter'].split('|')]
        x0, y0, x1, y1 = g.bounds; H = max(x1 - x0, y1 - y0) * 4 + 10; B = box((x0 + x1) / 2 - H, (y0 + y1) / 2 - H, (x0 + x1) / 2 + H, (y0 + y1) / 2 + H)
        def ext(a, b):
            d = a - b; L = np.linalg.norm(d); return a + d / L * 3 * H if L > 1e-9 else a
        halves = [list(shp_split(B, LineString([ext(P[0], P[1])] + P + [ext(P[-1], P[-2])])).geoms) if len(P) >= 2 else [] for P in J]
        pv = ue2.get_psets(e).get('Fremdrift_MSProject', {})
        for r in dl:
            n = int(r['Del']); pt = Point(*map(float, r['Del punkt'].split())); geom = g
            for j in [int(x) - 1 for x in (r.get('Del skjøter') or '').split()]:
                if j < len(halves) and len(halves[j]) >= 2: geom = geom.intersection(min(halves[j], key=lambda q: q.distance(pt)))
            geom = affinity.rotate(geom, -90, origin=(0, 0))   # tilbake til modellens koordinater
            polys = [q for q in getattr(geom, 'geoms', [geom]) if q.geom_type == 'Polygon' and q.area > 1e-4]
            if not polys: continue
            kat = pv.get(f'Del{n}_kategori') or 'Ikke startet - på plan'
            solids = [f.createIfcExtrudedAreaSolid(prof(q), f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, float((z0 - 0.005) * msc))), None, None),
                                                   f.createIfcDirection((0.0, 0.0, 1.0)), float((z1 - z0 + 0.01) * msc)) for q in polys]
            for so in solids: f.createIfcStyledItem(so, [styles.get(kat, styles['Ikke startet - på plan'])], None)
            shp = f.createIfcProductDefinitionShape(None, None, [f.createIfcShapeRepresentation(body, 'Body', 'SweptSolid', solids)])
            pl = f.createIfcLocalPlacement(None, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None))
            part = f.createIfcBuildingElementPart(ifcopenshell.guid.new(), own, f'{e.Name} del {n}', 'Del av dekke, delt med støpeskjøt i fremdriftsappen', None, pl, shp, None, None)
            ifcopenshell.api.run('aggregate.assign_object', f, products=[part], relating_object=e)
            ps2 = ifcopenshell.api.run('pset.add_pset', f, product=part, name='Fremdrift_MSProject')
            keep = {k: v for k, v in pv.items() if k in ('Aktivitet_UID', 'Aktivitet', 'Overordnet', 'Plan_start', 'Plan_slutt', 'Støpesone_IFC', 'Statusdato', 'Kildefil', 'Plan_visualisering')}
            ifcopenshell.api.run('pset.edit_pset', f, pset=ps2, properties={**keep, 'Status': kat, 'Del': n, 'Dekke_GlobalId': e.GlobalId,
                'Fullført_prosent': float(pv.get(f'Del{n}_prosent') or 0), 'Andel_av_dekket_prosent': float(pv.get(f'Del{n}_andel') or 0),
                'Kontrolldato': r.get('Kontrolldato') or '', 'Kontrollert_av': r.get('Kontrollert av') or '', 'Statuskilde': 'Objektregistrering (del)'})
            nparts += 1
        # selve dekket vises gjennomsiktig så delenes farger synes
        for rp in (e.Representation.Representations if e.Representation else []):
            if rp.RepresentationIdentifier != 'Body': continue
            items = list(rp.Items)
            for i, it in enumerate(items):
                if it.is_a('IfcMappedItem'): items[i] = f.createIfcMappedItem(styled_map(it.MappingSource, 'Delt dekke'), it.MappingTarget)
                else: restyle_item(it, styles['Delt dekke'])
            rp.Items = items
    print('delte dekker:', len(SPLIT), 'deler:', nparts)
f.write(IFC_OUT)

with open(MAP_CSV, 'w', newline='', encoding='utf-8-sig') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), delimiter=';'); w.writeheader(); w.writerows(rows)
c = collections.Counter(r['Status'] for r in rows); print(c)
print(collections.Counter(r['Koblingsmetode'] for r in rows))
agree = collections.Counter((r['SHB_status_i_modell'], r['Status']) for r in rows if r['SHB_status_i_modell'] and r['Status']!='Ikke koblet')
print(agree)
