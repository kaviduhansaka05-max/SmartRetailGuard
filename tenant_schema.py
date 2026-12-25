"""Upgrade the original single-shop tables without losing shop 1's data."""
from sqlalchemy import inspect, text

TABLES = {
    'srg_cameras': ('id,name,zone', 'id text NOT NULL, name text NOT NULL, zone text NOT NULL'),
    'srg_events': ('id,kind,title,details,source,risk,created,status,notes', 'id text NOT NULL, kind text NOT NULL, title text NOT NULL, details text NOT NULL, source text NOT NULL, risk text NOT NULL, created double precision NOT NULL, status text NOT NULL, notes text NOT NULL'),
}

def upgrade(c, pg):
    # Serialize concurrent PostgreSQL startup migrations. Transactional DDL.
    def sql(s): return c.execute(text(s))
    if pg: sql('SELECT pg_advisory_xact_lock(736027410)')
    if 'email_verified' not in {x['name'] for x in inspect(c).get_columns('srg_store')}:
        sql('ALTER TABLE srg_store ADD COLUMN email_verified integer NOT NULL DEFAULT 0')
        sql('UPDATE srg_store SET email_verified=1 WHERE id=1')
    for table, (columns, definition) in TABLES.items():
        info = inspect(c)
        pk = info.get_pk_constraint(table)
        if pk['constrained_columns'] == ['store_id', 'id']:
            continue
        if pk['constrained_columns'] != ['id']:
            raise RuntimeError('Unexpected primary key on '+table+'; migration not applied')
        if pg:
            sql(f'ALTER TABLE {table} ADD COLUMN IF NOT EXISTS store_id integer NOT NULL DEFAULT 1')
            # Original constraint name is obtained from DB, then safely quoted.
            name = c.dialect.identifier_preparer.quote(pk['name'])
            sql(f'ALTER TABLE {table} DROP CONSTRAINT {name}')
            sql(f'ALTER TABLE {table} ADD PRIMARY KEY (store_id,id)')
            sql(f'ALTER TABLE {table} ADD FOREIGN KEY (store_id) REFERENCES srg_store(id)')
        else:
            # SQLite cannot alter primary keys; preserve records by copying.
            sql(f'ALTER TABLE {table} RENAME TO {table}_single_shop')
            sql(f'CREATE TABLE {table} (store_id integer NOT NULL DEFAULT 1 REFERENCES srg_store(id), {definition}, PRIMARY KEY(store_id,id))')
            sql(f'INSERT INTO {table}(store_id,{columns}) SELECT 1,{columns} FROM {table}_single_shop')
            sql(f'DROP TABLE {table}_single_shop')
    sql('CREATE UNIQUE INDEX IF NOT EXISTS srg_store_email_unique ON srg_store(lower(email))')
    sql("CREATE UNIQUE INDEX IF NOT EXISTS srg_store_token_unique ON srg_store(token_hash) WHERE token_hash <> ''")
