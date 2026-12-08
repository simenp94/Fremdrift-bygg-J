# Fremdrift Bygg J – registreringsapp

Mobilapp for å registrere faktisk fremdrift på plasstøpte betongarbeider (søyler, vegger og dekker) i plantegning, 3D eller liste.
Data lagres i Supabase. Alle med lenken og prosjektkoden kan registrere.

- `site/`: nettsiden som publiseres (Netlify). `config.js` lages ved publisering og ligger ikke i repoet.
- `supabase/oppsett.sql`: databasen (kjøres én gang i Supabase SQL Editor).
- `scripts/lag_config.js`: lager `site/config.js` fra miljøvariablene i Netlify.
- `pipeline/`: skript for MPP → IFC-tagging, PDF-planer, kontrolldokument og nye plan/3D-filer til appen (se pipeline/README.md).

## Publisering
Netlify er koblet til dette repoet. Hver push til `main` publiseres automatisk.
I Netlify må disse miljøvariablene være satt: `SUPABASE_URL`, `SUPABASE_ANON_KEY`.

## Lokal test
Lag `site/config.js` for hånd (se `scripts/lag_config.js` for formatet) og åpne `site/` med en enkel webserver.
