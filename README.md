# Fremdrift Bygg J – registreringsapp

Mobilapp for å registrere faktisk fremdrift på plasstøpte betongarbeider (søyler, vegger og dekker) i plantegning, 3D eller liste.
Data lagres i Supabase. Alle med lenken og prosjektkoden kan registrere.

- `site/`: nettsiden som publiseres (Netlify). `site/config.js` har Supabase-adressen og den offentlige nøkkelen.
- `supabase/oppsett.sql`: databasen (kjøres én gang i Supabase SQL Editor).
- `pipeline/`: skript for MPP → IFC-tagging, PDF-planer, kontrolldokument og nye plan/3D-filer til appen (se pipeline/README.md).

## Publisering
Netlify-siden 2212-raabygg-j er koblet til dette repoet. Hver push til `main` publiseres automatisk. Ingen byggekommando eller miljøvariabler trengs.

## Lokal test
Åpne `site/` med en enkel webserver, f.eks. `python3 -m http.server -d site`.
