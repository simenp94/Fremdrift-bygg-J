"""Lager site/index.html (Netlify/Supabase-versjonen) fra Claude-versjonen av appen.
Bruk: python lag_frittstaende.py claude_index.html site/index.html"""
import sys
src, dst = sys.argv[1:3]
s = open(src, encoding='utf-8').read()
i = s.index('<script type="application/json" id="')
css = '''<style>#kodeDlg{position:fixed;inset:0;z-index:50;display:none;align-items:center;justify-content:center;background:rgba(11,74,139,.55);padding:16px}
#kodeDlg .kd{background:var(--card);border-radius:14px;padding:18px;width:100%;max-width:380px}#kodeDlg h3{font:700 24px "Barlow Condensed",sans-serif;margin:0 0 6px}#kodeDlg p{color:var(--mut);margin:0 0 12px}</style>
<script src="config.js"></script><script src="shim.js"></script>
'''
s = s[:i] + css + s[i:]
for a, b in [("Registreringene lagres og kan eksporteres som CSV til kontrolldokumentet.", "Registreringene lagres i en felles database og kan eksporteres som CSV til kontrolldokumentet."),
             ("Kun lagret på telefonen", "Ikke koblet til databasen – lagres på telefonen"),
             ("be Claude i prosjektet oppdatere kontrolldokumentet direkte", "send CSV-filene til Claude i prosjektet"),
             ("Du trenger ikke eksportere: si «oppdater kontrolldokumentet» til Claude i prosjektet, så hentes registreringene direkte.",
              "Last ned begge filene og legg dem i prosjektet hos Claude for å oppdatere kontrolldokumentet og IFC-modellen.")]:
    s = s.replace(a, b)
open(dst, 'w', encoding='utf-8').write(s)
print('skrev', dst)
