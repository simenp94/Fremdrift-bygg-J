"""Lager kontrolldokument (Excel) per aktivitet. Usage: make_kontroll.py kobling.csv tasks.json ut.xlsx [forrige_kontroll.xlsx]"""
import sys, csv, json, re, collections, openpyxl
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import CellIsRule, FormulaRule
rows = list(csv.DictReader(open(sys.argv[1], encoding='utf-8-sig'), delimiter=';'))
tj = json.load(open(sys.argv[2])); T = {t['uid']: t for t in tj['tasks']}; SD = tj['status_date'][:10]
prev = {}
if len(sys.argv) > 4:
    ws0 = openpyxl.load_workbook(sys.argv[4])['Kontroll']; h = [c.value for c in ws0[1]]
    for r in ws0.iter_rows(min_row=2, values_only=True):
        d = dict(zip(h, r))
        if d.get('Aktivitet_UID'): prev[int(d['Aktivitet_UID'])] = d
agg = collections.OrderedDict()
for r in rows:
    if not r['UID']: continue
    a = agg.setdefault(int(r['UID']), dict(n=0, et=set(), ov=r['Overordnet'], status=r['Status']))
    a['n'] += 1; a['et'].add(r.get('Vises_paa_etasje') or r['Etasje'])
def bld(t):
    while t:
        m = re.match(r'^Sone: (J\d)', t['name'])
        if m: return m[1]
        t = T.get(t['parent'])
    return ''
def wkey(u): return [int(x) for x in re.findall(r'\d+', T[u]['wbs'] or '0')]
wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Kontroll'
H = ['Bygg', 'Type', 'Vises på etasje', 'Område / støpesone', 'Aktivitet', 'WBS', 'Aktivitet_UID', 'Antall objekter',
     'Plan start', 'Plan slutt', 'MPP %', 'MPP status',
     'Kontrollert status', 'Kontrollert %', 'Kontrolldato', 'Kontrollert av', 'Kommentar']
ws.append(H)
for u in sorted(agg, key=wkey):
    t = T[u]; a = agg[u]; p = prev.get(u, {})
    typ = 'Sjakt' if (a['ov'] or '').startswith('Sjakt') else 'Støpesone' if re.match(r'^J\d\.', a['ov'] or '') else 'Etasje/fase'
    ws.append([bld(t), typ, ', '.join(sorted(a['et'])), a['ov'], t['name'], t['wbs'], u, a['n'],
               (t['start'] or '')[:10], (t['finish'] or '')[:10], t['pct'], a['status'],
               p.get('Kontrollert status'), p.get('Kontrollert %'), p.get('Kontrolldato'), p.get('Kontrollert av'), p.get('Kommentar')])
n = ws.max_row
hdrfill = PatternFill('solid', fgColor='1F3A5F'); infill = PatternFill('solid', fgColor='FFF7D6')
thin = Side(style='thin', color='D0D0D0')
for i, c in enumerate(ws[1], 1):
    c.font = Font(bold=True, color='FFFFFF'); c.fill = hdrfill if i < 13 else PatternFill('solid', fgColor='B7791F')
    c.alignment = Alignment(wrap_text=True, vertical='center')
for row in ws.iter_rows(min_row=2, max_row=n):
    for c in row:
        c.border = Border(bottom=thin)
        if c.column >= 13: c.fill = infill
widths = [6, 10, 16, 34, 44, 14, 11, 9, 11, 11, 7, 18, 18, 11, 12, 14, 40]
for i, w in enumerate(widths, 1): ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
ws.row_dimensions[1].height = 32; ws.freeze_panes = 'F2'; ws.auto_filter.ref = f'A1:Q{n}'
dv = DataValidation(type='list', formula1='"Ikke startet,Pågår,Ferdig"', allow_blank=True); ws.add_data_validation(dv); dv.add(f'M2:M{n}')
dvp = DataValidation(type='decimal', operator='between', formula1='0', formula2='100', allow_blank=True); ws.add_data_validation(dvp); dvp.add(f'N2:N{n}')
dvd = DataValidation(type='date', operator='greaterThan', formula1='40000', allow_blank=True); ws.add_data_validation(dvd); dvd.add(f'O2:O{n}')
for col in 'O': 
    for r in range(2, n+1): ws[f'{col}{r}'].number_format = 'yyyy-mm-dd'
C = {'Ferdig':'C6EFCE', 'Pågår':'FFEB9C', 'Pågår - forsinket':'F8CBAD', 'Forsinket oppstart':'FFC7CE', 'Ikke startet':'E7E6E6'}
for k, col in C.items():
    for rng in (f'L2:L{n}', f'M2:M{n}'):
        ws.conditional_formatting.add(rng, CellIsRule(operator='equal', formula=[f'"{k}"'], fill=PatternFill('solid', fgColor=col)))
# avvik-markering: kontrollert status ulik MPP
ws.conditional_formatting.add(f'E2:E{n}', FormulaRule(formula=[f'AND($M2<>"",LEFT($L2,LEN($M2))<>$M2)'], font=Font(bold=True, color='C00000')))
i = wb.create_sheet('Slik brukes den')
for line in [
    ['Kontrolldokument – faktisk fremdrift plasstøpt betong, Bygg J'],
    [f'Laget fra MS Project-plan med statusdato {SD}. Én rad per aktivitet som er koblet til objekter i IFC-modellen.'],
    [],
    ['1. Fyll inn de gule kolonnene (M–Q) der faktisk fremdrift avviker fra planen eller er kontrollert på byggeplass.'],
    ['2. «Kontrollert status»: Ikke startet / Pågår / Ferdig. «Kontrollert %» er valgfritt (0–100) og brukes ved Pågår.'],
    ['3. Tomme gule felt = MS Project-status brukes uendret.'],
    ['4. Ferdig ⇒ 100 %, Ikke startet ⇒ 0 %. Pågår uten % ⇒ MPP-% beholdes (eller 50 % hvis MPP sier 0 eller 100).'],
    ['5. Kjør skriptet på nytt med dette dokumentet. Kontrollert status overstyrer MPP i IFC-tagging, farger og PDF.'],
    ['   I IFC får objektene Statuskilde = «Kontrolldokument» og MPP_prosent, Kontroll_dato, Kontroll_kommentar.'],
    ['6. Ved ny MPP-versjon: lag nytt kontrolldokument med forrige som input – utfylte verdier tas med videre (per Aktivitet_UID).'],
    [],
    ['Sjakter har egne rader (Type = Sjakt). Aktiviteten «Plan N til N+1» hører til plan N / dekke over N.'],
    ['Filtrer på «Type» eller «Vises på etasje» for å kontrollere én etasje eller bare sjakter.'],
    ['Aktivitetsnavn i rødt fet skrift = kontrollert status avviker fra MPP-status.'],
]: i.append(line)
i['A1'].font = Font(bold=True, size=14); i.column_dimensions['A'].width = 120
wb.save(sys.argv[3]); print('rader', n-1)
