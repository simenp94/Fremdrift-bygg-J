# Fremdrift fra MS Project til IFC – skript

Krav: Python 3, Java. `pip install mpxj JPype1 ifcopenshell shapely matplotlib openpyxl numpy`

1. `python mpp_to_json.py plan.mpp tasks.json` – leser .mpp med MPXJ
2. `python map_progress.py tasks.json modell.ifc ut.ifc kobling.csv "kildenavn" [kontroll.xlsx]`
   – kobler, tagger (Pset `Fremdrift_MSProject`) og fargelegger. Med kontroll.xlsx overstyrer utfylte rader MPP-status.
   `python map_progress.py tasks.json modell.ifc ut.ifc kobling.csv "kildenavn" kontroll.xlsx objekter.csv`
   – objekter.csv fra mobilappen: registrerte objekter får egen status/farge (Statuskilde = Objektregistrering),
     men beholder aktivitet, kontrollområde (Overordnet) og WBS fra MPP. Aktivitetens egen status ligger i Aktivitet_status.
3. `python plans_pdf.py ut.ifc planer.pdf` – PDF med statusoversikt og én plan per etasje
4. `python make_kontroll.py kobling.csv tasks.json nytt_kontroll.xlsx [forrige_kontroll.xlsx]`
   – lager kontrolldokument; utfylte verdier fra forrige dokument tas med (nøkkel: Aktivitet_UID)

Kobling: IFC-parameter `SHB-A_Støpesone` (J1.U1.1 = J1, dekke over U1, kontrollområde 1) mot aktivitetsnavn i planen.
Objekter uten støpesone: plassert i kontrollområde ut fra geometri (U1–05), ellers workset (J1/J2) + etasje.
Sjakter: aktivitet «Plan N til N+1» vises med plan N (dekke over N). Plan 06+: fase 2.1/2.2. Se kolonnen Koblingsmetode i CSV.

Mobilapp (app/): `lag_plan_json.py fremdrift.ifc kobling.csv plan.json` lager plantegningene appen bruker.
`importer_registreringer.py aktiviteter.csv kontroll.xlsx` fører appens aktivitetsregistreringer (inkl. summerte objektregistreringer) inn i kontrolldokumentet.
`lag_mesh.py fremdrift.ifc kobling.csv utmappe` lager 3D-geometrien (mesh.json lages ved å legge mesh.bin base64-kodet inn i feltet b64).

IFC-eksport i appen: `lag_ifc_mal.py modell.ifc site/ifc_mal.json` lager malen appen fyller inn (farger, Fremdrift_MSProject, delte dekker som IfcBuildingElementPart). Kjøres på nytt ved ny modell. CSV-eksporten er fjernet fra appen (2026-12-09).
