"""Operator-issued random access codes and revocable sessions for the hosted study."""

import hashlib
import re
import secrets
from uuid import uuid4

from psycopg import sql

from gtm_lab.adapters.postgres import provision, schema
from gtm_lab.adapters.relational import LIBRARY_TABLE, PROCEDURE_TABLE
from gtm_lab.pilot import TTL

VERSION = 3
BOOTSTRAP = """
CREATE SCHEMA IF NOT EXISTS gtm_access;
CREATE TABLE IF NOT EXISTS gtm_access.migrations(version integer PRIMARY KEY);
"""
V1 = """
CREATE TABLE gtm_access.reviewers(
    workspace uuid PRIMARY KEY, label text NOT NULL UNIQUE,
    code_hash bytea UNIQUE, created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE gtm_access.sessions(
    token_hash bytea PRIMARY KEY,
    workspace uuid NOT NULL REFERENCES gtm_access.reviewers ON DELETE CASCADE,
    expires timestamptz NOT NULL
);
CREATE INDEX session_owner ON gtm_access.sessions(workspace);
CREATE TABLE gtm_access.failures(attempt timestamptz NOT NULL DEFAULT now());
"""


def digest(value):
    # Both inputs are 256-bit, machine-generated secrets. No chosen passwords.
    return hashlib.sha256(value.encode()).digest()


def migrate(connections):
    with connections.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(197351,1)")
        conn.execute(BOOTSTRAP)
        version = conn.execute(
            "SELECT coalesce(max(version),0) FROM gtm_access.migrations"
        ).fetchone()[0]
        if version == 0:
            conn.execute(V1)
            conn.execute("INSERT INTO gtm_access.migrations VALUES (1)")
            version = 1
        if version > VERSION:
            raise ValueError("Unsupported hosted database version.")
        for number, table in [(2, LIBRARY_TABLE), (3, PROCEDURE_TABLE)]:
            if version >= number:
                continue
            for (workspace,) in conn.execute(
                "SELECT workspace FROM gtm_access.reviewers"
            ).fetchall():
                conn.execute(
                    sql.SQL("SET LOCAL search_path TO {}, pg_temp").format(schema(workspace))
                )
                conn.execute(table)
            conn.execute("SET LOCAL search_path TO pg_catalog")
            conn.execute("INSERT INTO gtm_access.migrations VALUES (%s)", (number,))


def manage(connections, action, label):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", label):
        raise ValueError("Use a short lowercase reviewer alias without personal details.")
    with connections.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(197351,1)")
        row = conn.execute(
            "SELECT workspace,code_hash IS NULL FROM gtm_access.reviewers WHERE label=%s FOR UPDATE",
            (label,),
        ).fetchone()
        if action == "invite":
            if row:
                raise ValueError("Alias already exists. Rotate the code to retain its workspace.")
            workspace = uuid4()
            code = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO gtm_access.reviewers(workspace,label,code_hash) VALUES (%s,%s,%s)",
                (workspace, label, digest(code)),
            )
            provision(conn, workspace)
            return code
        if not row:
            raise ValueError("Unknown reviewer.")
        workspace, revoked = row
        if action == "purge":
            if not revoked:
                raise ValueError("Revoke the reviewer before deleting their workspace.")
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema(workspace)))
            conn.execute("DELETE FROM gtm_access.reviewers WHERE workspace=%s", (workspace,))
            return
        if action not in {"rotate", "revoke"}:
            raise ValueError("Invalid reviewer action.")
        code = secrets.token_urlsafe(32) if action == "rotate" else None
        conn.execute(
            "UPDATE gtm_access.reviewers SET code_hash=%s WHERE workspace=%s",
            (digest(code) if code else None, workspace),
        )
        conn.execute("DELETE FROM gtm_access.sessions WHERE workspace=%s", (workspace,))
        return code


def enter(connections, code, previous):
    with connections.connection() as conn:
        # Release session locks before acquiring the reviewer lock used by code rotation.
        with conn.transaction():
            conn.execute("DELETE FROM gtm_access.sessions WHERE expires <= now()")
        conn.execute("SELECT pg_advisory_xact_lock(197351,2)")
        conn.execute("DELETE FROM gtm_access.failures WHERE attempt <= now()-interval '1 minute'")
        if conn.execute("SELECT count(*) FROM gtm_access.failures").fetchone()[0] >= 10:
            return 429, None
        row = conn.execute(
            "SELECT workspace FROM gtm_access.reviewers WHERE code_hash=%s FOR UPDATE",
            (digest(code),),
        ).fetchone()
        if not row:
            conn.execute("INSERT INTO gtm_access.failures DEFAULT VALUES")
            return 401, None
        token = secrets.token_urlsafe(32)
        conn.execute("DELETE FROM gtm_access.sessions WHERE token_hash=%s", (digest(previous),))
        conn.execute(
            "INSERT INTO gtm_access.sessions VALUES(%s,%s,now()+%s * interval '1 second')",
            (digest(token), row[0], TTL),
        )
        return 303, token


def resolve(connections, token):
    if not token:
        return None
    with connections.connection() as conn:
        row = conn.execute(
            """
            SELECT s.workspace FROM gtm_access.sessions s
            JOIN gtm_access.reviewers r USING(workspace)
            WHERE token_hash=%s AND expires>now() AND code_hash IS NOT NULL""",
            (digest(token),),
        ).fetchone()
        return row[0] if row else None


def leave(connections, token):
    with connections.connection() as conn:
        conn.execute("DELETE FROM gtm_access.sessions WHERE token_hash=%s", (digest(token),))
