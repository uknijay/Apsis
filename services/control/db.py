import os
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

DSN = os.environ.get(
    "DATABASE_URL", make_conninfo(dbname="postgres", user="apsis",
        host=str(Path.home() / ".local/share/apsis/pg"), port=55439)
)


def connect():
    return psycopg.connect(DSN, row_factory=dict_row)


def migrate():
    with connect() as c:
        c.execute("SELECT pg_advisory_xact_lock(772831042)")
        c.execute(
            "CREATE TABLE IF NOT EXISTS snapshots(id text primary key, generation bigint not null, committed_at timestamptz default now())"
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS workstation(id text primary key, state text not null default 'stopped', generation bigint not null default 0, snapshot text, saved_at timestamptz, error text, operation uuid)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS operations(id uuid primary key, idem uuid unique not null, kind text not null, status text not null default 'queued', stage text not null default 'queued', error text, generation bigint not null, created_at timestamptz not null default now())"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS sessions(token_hash text primary key, expires timestamptz not null, revoked boolean not null default false)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS desktop_tickets(token_hash text primary key, expires timestamptz not null, used boolean not null default false, generation bigint not null, session_hash text not null references sessions(token_hash))"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS oauth_attempts(state_hash text primary key, binding_hash text not null, nonce text not null, verifier text not null, expires timestamptz not null)"""
        )
        c.execute("ALTER TABLE workstation ADD COLUMN IF NOT EXISTS name text NOT NULL DEFAULT 'My computer'")
        c.execute("ALTER TABLE workstation ADD COLUMN IF NOT EXISTS provider text NOT NULL DEFAULT 'colab'")
        c.execute("ALTER TABLE workstation ADD COLUMN IF NOT EXISTS accelerator text DEFAULT 'CPU'")
        c.execute("ALTER TABLE workstation ADD COLUMN IF NOT EXISTS archived_at timestamptz")
        c.execute("ALTER TABLE operations ADD COLUMN IF NOT EXISTS computer_id text NOT NULL DEFAULT 'local'")
        c.execute("CREATE SEQUENCE IF NOT EXISTS runtime_generation")
        # A restored or newly created catalog may coexist with older companion
        # files. Do not allocate their low generation IDs to unrelated desktops.
        c.execute("""SELECT setval('runtime_generation',
                   floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint)
                   FROM runtime_generation WHERE last_value < 1000000000000""")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS workstation_runtime_generation ON workstation(generation) WHERE generation > 0")
        c.execute("INSERT INTO workstation(id,name,provider,accelerator) VALUES ('local','My computer','colab','CPU') ON CONFLICT DO NOTHING")
        c.execute("ALTER TABLE workstation ADD COLUMN IF NOT EXISTS terminal_access boolean NOT NULL DEFAULT false")
        c.execute("ALTER TABLE workstation ADD COLUMN IF NOT EXISTS temporary boolean NOT NULL DEFAULT false")
        c.execute("ALTER TABLE snapshots ADD COLUMN IF NOT EXISTS computer_id text")
        c.execute("ALTER TABLE snapshots ADD COLUMN IF NOT EXISTS removal text")
        c.execute("""UPDATE snapshots s SET computer_id=o.owner FROM
            (SELECT generation, min(computer_id) AS owner FROM operations
             GROUP BY generation HAVING count(distinct computer_id)=1) o
            WHERE s.generation=o.generation AND s.computer_id IS NULL""")
        c.execute("CREATE INDEX IF NOT EXISTS snapshot_history ON snapshots(computer_id, committed_at DESC)")
