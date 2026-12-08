-- Fremdrift Bygg J – database for frittstående registreringsapp.
-- Kjør hele filen i Supabase: SQL Editor → New query → lim inn → Run.
-- Bytt prosjektkoden nederst før du kjører (eller senere med UPDATE-setningen).

create table if not exists public.fr_docs (
  col text not null check (col in ('reg','obj')),
  id text not null,
  data jsonb,                       -- null = slettet
  updated_at timestamptz not null default clock_timestamp(),
  primary key (col, id)
);
create index if not exists fr_docs_updated on public.fr_docs (updated_at);
create table if not exists public.fr_config (k text primary key, v text not null);

-- Ingen direkte tilgang til tabellene fra nettet: RLS på og ingen policyer.
alter table public.fr_docs enable row level security;
alter table public.fr_config enable row level security;

create or replace function public.fr_check(p_code text) returns boolean
language sql security definer set search_path = public as $$
  select exists (select 1 from fr_config where k = 'kode' and v = p_code)
$$;

create or replace function public.fr_list(p_code text, p_since timestamptz default null)
returns setof public.fr_docs language plpgsql security definer set search_path = public as $$
begin
  if not fr_check(p_code) then raise exception 'feil kode'; end if;
  return query select * from fr_docs where p_since is null or updated_at > p_since order by updated_at;
end $$;

create or replace function public.fr_save(p_code text, p_col text, p_id text, p_data jsonb)
returns void language plpgsql security definer set search_path = public as $$
begin
  if not fr_check(p_code) then raise exception 'feil kode'; end if;
  if length(p_id) > 200 or pg_column_size(p_data) > 65536 then raise exception 'for stor'; end if;
  insert into fr_docs (col, id, data, updated_at) values (p_col, p_id, p_data, clock_timestamp())
  on conflict (col, id) do update set data = excluded.data, updated_at = clock_timestamp();
end $$;

revoke all on function public.fr_check(text), public.fr_list(text, timestamptz), public.fr_save(text, text, text, jsonb) from public;
grant execute on function public.fr_check(text), public.fr_list(text, timestamptz), public.fr_save(text, text, text, jsonb) to anon, authenticated;

-- Prosjektkoden alle må skrive inn første gang. BYTT DENNE:
insert into public.fr_config (k, v) values ('kode', 'BYTT-MEG-TIL-EN-LANG-KODE')
on conflict (k) do update set v = excluded.v;

-- Bytte kode senere:   update public.fr_config set v = 'ny-kode' where k = 'kode';
-- Hente alt (for Claude/kontrolldokumentet):   select col, id, data, updated_at from public.fr_docs where data is not null;
