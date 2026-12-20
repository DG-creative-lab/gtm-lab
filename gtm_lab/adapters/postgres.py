"""PostgreSQL for invited workspaces. No hosted dependencies are needed by local SQLite."""

from contextlib import contextmanager
from copy import copy
from uuid import UUID

from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg_pool import ConnectionPool

from gtm_lab.workspace.settings import SEED

from .relational import LIBRARY_TABLE, PROCEDURE_TABLE, Conflict, WorkspaceQueries


def pool(dsn: str) -> ConnectionPool:
    if not dsn:
        raise ValueError("Set GTM_DATABASE_URL for the hosted service.")
    params = conninfo_to_dict(dsn)
    host = params.get("host", "")
    if not params.get("dbname") or not host or "service" in params or "hostaddr" in params:
        raise ValueError("Use an explicit PostgreSQL host and database.")
    if not host.startswith("/") and host not in {"localhost", "127.0.0.1", "::1"}:
        if params.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
            raise ValueError("Remote PostgreSQL requires TLS.")
        # Neon URLs commonly specify require. Verify the endpoint identity too.
        dsn = make_conninfo(
            dsn, sslmode="verify-full", sslrootcert=params.get("sslrootcert", "system")
        )
    return ConnectionPool(
        dsn,
        open=False,
        kwargs={"connect_timeout": 10, "prepare_threshold": None},
        min_size=0,
        max_size=6,
        max_idle=60,
        timeout=15,
        check=ConnectionPool.check_connection,
    )


def schema(workspace: UUID):
    return sql.Identifier("gtm_ws_" + workspace.hex)


def select_workspace(conn, workspace):
    # SET LOCAL expires at transaction end, including rollback. No public fallback.
    conn.execute(
        sql.SQL("SET LOCAL search_path TO pg_catalog, {}, pg_temp").format(schema(workspace))
    )


# Version one. All changes, including creation of the per-workspace namespace and
# its initial campaign, commit together. Keep timestamps compatible with SQLite.
V1 = """
CREATE TABLE projects(
    id text PRIMARY KEY, name text NOT NULL, brief text NOT NULL, template text NOT NULL,
    active integer NOT NULL DEFAULT 1, rowid bigint GENERATED ALWAYS AS IDENTITY
);
CREATE TABLE chats(
    id text PRIMARY KEY, project text NOT NULL REFERENCES projects(id), title text NOT NULL,
    created text NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS'),
    rowid bigint GENERATED ALWAYS AS IDENTITY
);
CREATE TABLE runs(
    id text PRIMARY KEY, request text NOT NULL,
    created text NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS'),
    result text, chat text NOT NULL REFERENCES chats(id), evidence_digest text,
    selection_reads integer, rowid bigint GENERATED ALWAYS AS IDENTITY
);
CREATE INDEX runs_chat ON runs(chat,rowid);
CREATE TABLE answer_feedback(
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, run text NOT NULL REFERENCES runs(id),
    verdict text NOT NULL, lesson text,
    created text NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS')
);
CREATE INDEX feedback_run ON answer_feedback(run,seq);
CREATE TABLE captures(slot text PRIMARY KEY, data text NOT NULL);
CREATE TABLE campaign_data(
    project text PRIMARY KEY REFERENCES projects(id), snapshot text NOT NULL, previous_revision text
);
CREATE TABLE merchant_audits(
    project text NOT NULL REFERENCES projects(id), campaign text NOT NULL, stamp text NOT NULL,
    snapshot text NOT NULL, PRIMARY KEY(project,campaign)
);
CREATE TABLE campaign_decisions(
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project text NOT NULL REFERENCES projects(id), campaign text NOT NULL, event text NOT NULL
);
CREATE INDEX decisions_by_project ON campaign_decisions(project,campaign,seq);
CREATE TABLE discovery_runs(
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, project text NOT NULL REFERENCES projects(id),
    campaign text NOT NULL, stamp text NOT NULL, snapshot text NOT NULL,
    created text NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS')
);
CREATE INDEX discovery_project ON discovery_runs(project,campaign,seq);
CREATE FUNCTION json_extract(doc text, path text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT AS $$
    SELECT doc::json #>> string_to_array(substr(path,3),'.')
    $$;
CREATE FUNCTION instr(value text, needle text) RETURNS integer
    LANGUAGE sql IMMUTABLE STRICT AS $$ SELECT strpos(value,needle) $$;
"""


def provision(conn, workspace: UUID):
    name = schema(workspace)
    conn.execute(sql.SQL("CREATE SCHEMA {}").format(name))
    conn.execute(sql.SQL("SET LOCAL search_path TO {}, pg_temp").format(name))
    conn.execute(V1)
    conn.execute(LIBRARY_TABLE)
    conn.execute(PROCEDURE_TABLE)
    conn.execute(
        "INSERT INTO projects(id,name,brief,template) VALUES (%s,%s,'',%s)",
        (SEED.id, SEED.name, SEED.template),
    )
    conn.execute(
        "INSERT INTO chats(id,project,title) VALUES ('archive',%s,'Earlier investigations')",
        (SEED.id,),
    )
    conn.execute("SET LOCAL search_path TO pg_catalog")


class _Queries:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, statement, params=()):
        # Shared SQL uses qmark parameters. No values are interpolated into SQL.
        return self.conn.execute(statement.replace("?", "%s"), params)


class PostgresStore(WorkspaceQueries):
    def __init__(self, connections, workspace: UUID):
        self.connections = connections
        self.workspace = workspace
        self.project = self.default_project = SEED.id
        self.thread = "archive"
        self._retry_interrupted = False
        self._decision = None

    @contextmanager
    def db(self, *, write=False, snapshot=False):
        if self._decision is not None:
            yield self._decision
            return
        with self.connections.connection() as conn, conn.transaction():
            if snapshot:
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            select_workspace(conn, self.workspace)
            if write:
                # Serialise check-then-write guards before reading the current version.
                conn.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (self.workspace.hex,)
                )
            yield _Queries(conn)

    @contextmanager
    def decision_writer(self):
        # The scoped view is local to one decision request. Re-read the basis on
        # this same connection so concurrent decisions cannot exhaust the pool.
        with self.db(write=True) as tx:
            self._decision = tx
            try:
                with super().decision_writer() as append:
                    yield append
            finally:
                self._decision = None

    def review_answer(self, key, verdict, lesson, expected_seq):
        # Pause feedback writes while any app instance is using this chat's recall.
        with self.claim_turn():
            return super().review_answer(key, verdict, lesson, expected_seq)

    @contextmanager
    def claim_turn(self, *, retry=False):
        # A transaction-level claim also works behind Neon transaction pooling.
        # Use an independent connection so claim holders never starve workspace writes.
        import psycopg

        with psycopg.connect(self.connections.conninfo, connect_timeout=10) as claim:
            locked = claim.execute(
                "SELECT pg_try_advisory_xact_lock(hashtextextended(%s,1))",
                (self.workspace.hex + ":" + self.thread,),
            ).fetchone()[0]
            if not locked:
                raise Conflict("An answer is already in progress.")
            view = copy(self)
            view._retry_interrupted = retry
            yield view
