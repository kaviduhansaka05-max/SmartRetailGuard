"""Per-store active sharing selection, separate from historical camera registry."""
import json
def text(sql):
    from sqlalchemy import text as sa_text
    return sa_text(sql)

LIMIT=5
def upgrade(c):
    c.execute(text('CREATE TABLE IF NOT EXISTS srg_live_selection (store_id integer PRIMARY KEY REFERENCES srg_store(id), cameras text NOT NULL)'))

def get(c,sid):
    raw=c.execute(text('SELECT cameras FROM srg_live_selection WHERE store_id=:s'),{'s':sid}).scalar()
    if raw is None:return None
    v=json.loads(raw)
    return set(v['ids'] if isinstance(v,dict) else v)

def edge(c,sid):
    raw=c.execute(text('SELECT cameras FROM srg_live_selection WHERE store_id=:s'),{'s':sid}).scalar()
    v=json.loads(raw) if raw is not None else None
    return isinstance(v,dict) and v.get('edge') is True

def lock(c,sid):
    # A write locks SQLite; PostgreSQL locks only this tenant's row.
    c.execute(text('UPDATE srg_store SET id=id WHERE id=:s'),{'s':sid})

def set_ids(c,sid,ids,edge_mode=True):
    if len(ids)>LIMIT:raise ValueError('Maximum five active cameras')
    c.execute(text('INSERT INTO srg_live_selection(store_id,cameras) VALUES(:s,:v) ON CONFLICT(store_id) DO UPDATE SET cameras=:v'),{'s':sid,'v':json.dumps(dict(ids=sorted(ids),edge=edge_mode))})
