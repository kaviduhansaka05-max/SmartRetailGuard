CREATE TABLE IF NOT EXISTS srg_store (id integer primary key, store text not null, email text not null, password_hash text not null, token_hash text not null, notify integer not null default 1);
CREATE TABLE IF NOT EXISTS srg_cameras (id text primary key, name text not null, zone text not null);
CREATE TABLE IF NOT EXISTS srg_events (id text primary key, kind text not null, title text not null, details text not null, source text not null, risk text not null, created double precision not null, status text not null, notes text not null);
-- Supabase only. Run as project owner. Flask connects as owner over PostgreSQL.
ALTER TABLE srg_store ENABLE ROW LEVEL SECURITY;
ALTER TABLE srg_cameras ENABLE ROW LEVEL SECURITY;
ALTER TABLE srg_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON srg_store,srg_events,srg_cameras FROM anon, authenticated;
