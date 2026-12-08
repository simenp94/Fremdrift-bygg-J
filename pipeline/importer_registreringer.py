"""Fører registreringer fra mobilappen inn i kontrolldokumentet.

Bruk: python importer_registreringer.py Bygg_J_registreringer_YYYY-MM-DD.csv Bygg_J_kontrolldokument_fremdrift.xlsx [ut.xlsx]

Matcher på Aktivitet_UID og skriver de gule kolonnene (Kontrollert status, Kontrollert %,
Kontrolldato, Kontrollert av, Kommentar). Rader uten registrering i CSV-en røres ikke.
Uten ut.xlsx lagres en kopi med _oppdatert i navnet.
"""
import csv, sys, openpyxl, datetime

src, xlsx = sys.argv[1], sys.argv[2]
out = sys.argv[3] if len(sys.argv) > 3 else xlsx.replace('.xlsx', '_oppdatert.xlsx')
FIELDS = ['Kontrollert status', 'Kontrollert %', 'Kontrolldato', 'Kontrollert av', 'Kommentar']

with open(src, encoding='utf-8-sig', newline='') as f:
    regs = {r['Aktivitet_UID']: r for r in csv.DictReader(f, delimiter=';') if r.get('Kontrollert status')}

wb = openpyxl.load_workbook(xlsx)
ws = wb['Kontroll']
hdr = {c.value: c.column for c in ws[1]}
n = 0
for row in ws.iter_rows(min_row=2):
    uid = row[hdr['Aktivitet_UID'] - 1].value
    r = regs.get(str(uid))
    if not r:
        continue
    for k in FIELDS:
        v = r.get(k, '')
        if k == 'Kontrollert %' and v != '':
            v = float(v)
        elif k == 'Kontrolldato' and v:
            v = datetime.date.fromisoformat(v)
        ws.cell(row=row[0].row, column=hdr[k], value=v if v != '' else None)
    n += 1
wb.save(out)
print(f'{n} rader oppdatert -> {out}')
