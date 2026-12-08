"""Oppdaterer fremdriftsappen med nye MPP-fronter.

Bruk: python oppdater_app_fra_mpp.py index.html front1.json [front2.json ...]
  frontN.json = utdata fra mpp_to_json.py (én per MPP-versjon/statusdato).
Nyeste statusdato blir appens gjeldende MPP-status (plandatoer, %, status).
Alle frontene legges inn som historikk (velg statusdato i appen).
Aktiviteter som er nye i MPP og ikke finnes i appen, listes opp (krever ny kobling mot IFC).
"""
import sys, json, re
html_path, fronts = sys.argv[1], sys.argv[2:]
s = open(html_path, encoding='utf-8').read()
m = re.search(r'(<script type="application/json" id="data">)(.*?)(</script>)', s, re.S)
data = json.loads(m.group(2))
uids = {int(r[5]) for r in data}
def status_of(t, sd):
    p = t['pct']
    if p >= 100: return 'Ferdig'
    if p > 0: return 'Pågår - forsinket' if (t['finish'] or '9')[:10] < sd else 'Pågår'
    return 'Forsinket oppstart' if (t['start'] or '9')[:10] <= sd else 'Ikke startet'
F = {}
for fp in fronts:
    j = json.load(open(fp, encoding='utf-8')); sd = (j['status_date'] or '')[:10]
    T = {t['uid']: t for t in j['tasks']}
    F[sd] = {'T': T}
dates = sorted(F)
latest = dates[-1]; T = F[latest]['T']
missing = []
for r in data:
    t = T.get(int(r[5]))
    if not t: missing.append(r[5]); continue
    r[6], r[7], r[8], r[9] = (t['start'] or '')[:10], (t['finish'] or '')[:10], round(t['pct'], 1), status_of(t, latest)
hist = {'dates': dates, 'latest': latest, 'f': {}}
for sd in dates:
    T2 = F[sd]['T']
    hist['f'][sd] = {str(u): [round(T2[u]['pct'], 1), status_of(T2[u], sd)] for u in uids if u in T2}
s = s[:m.start(2)] + json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c') + s[m.end(2):]
blob = json.dumps(hist, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
if 'id="fronts"' in s:
    s = re.sub(r'(<script type="application/json" id="fronts">)(.*?)(</script>)', lambda mm: mm.group(1) + blob + mm.group(3), s, flags=re.S)
else:
    s = s.replace('<script type="application/json" id="data">', '<script type="application/json" id="fronts">' + blob + '</script>\n<script type="application/json" id="data">', 1)
s = re.sub(r'statusdato \d{4}-\d{2}-\d{2}', 'statusdato ' + latest, s)
open(html_path, 'w', encoding='utf-8').write(s)
# new activities in latest MPP under plasstøp not in the app
print('fronter:', dates, '· gjeldende:', latest)
if missing: print('Aktiviteter i appen som mangler i nyeste MPP:', missing)
