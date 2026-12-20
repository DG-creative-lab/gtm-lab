"""One private local workspace. All writes use explicit operation identities."""

import sqlite3
from contextlib import closing, contextmanager
from copy import copy
from hashlib import sha256
from pathlib import Path

from gtm_lab.workspace.settings import ProjectSeed

from .relational import (
    LIBRARY_TABLE,
    PROCEDURE_TABLE,
    Conflict,
    RetryEvidenceChanged,
    RetryReadStarted,
    WorkspaceQueries,
    encode,
)

__all__ = ["Conflict", "RetryEvidenceChanged", "RetryReadStarted", "SQLiteStore", "encode"]


class SQLiteStore(WorkspaceQueries):
    def __init__(self, path, *, seed: ProjectSeed):
        self.path = Path(path)
        self.project = self.default_project = seed.id
        self.thread = "archive"
        self._retry_interrupted = False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, request TEXT NOT NULL,
                  created TEXT DEFAULT CURRENT_TIMESTAMP, result TEXT);
                CREATE TABLE IF NOT EXISTS answer_feedback(
                  seq INTEGER PRIMARY KEY, run TEXT NOT NULL REFERENCES runs(id),
                  verdict TEXT NOT NULL, lesson TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE INDEX IF NOT EXISTS feedback_run ON answer_feedback(run, seq);
                CREATE TABLE IF NOT EXISTS captures(slot TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, name TEXT NOT NULL,
                  brief TEXT NOT NULL, template TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
                CREATE TABLE IF NOT EXISTS campaign_data(
                  project TEXT PRIMARY KEY REFERENCES projects(id), snapshot TEXT NOT NULL,
                  previous_revision TEXT);
                CREATE TABLE IF NOT EXISTS merchant_audits(
                  project TEXT NOT NULL REFERENCES projects(id), campaign TEXT NOT NULL,
                  stamp TEXT NOT NULL, snapshot TEXT NOT NULL, PRIMARY KEY(project,campaign));
                CREATE TABLE IF NOT EXISTS campaign_decisions(
                  seq INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
                  campaign TEXT NOT NULL, event TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS decisions_by_project ON campaign_decisions(project,campaign,seq);
                CREATE TABLE IF NOT EXISTS discovery_runs(
                  seq INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
                  campaign TEXT NOT NULL, stamp TEXT NOT NULL, snapshot TEXT NOT NULL,
                  created TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE INDEX IF NOT EXISTS discovery_project ON discovery_runs(project,campaign,seq);
                CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY, project TEXT NOT NULL,
                  title TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
            """)
            db.execute(LIBRARY_TABLE)
            db.execute(PROCEDURE_TABLE)
            db.execute("BEGIN IMMEDIATE")
            archive = db.execute("SELECT project FROM chats WHERE id='archive'").fetchone()
            if archive and archive[0] != seed.id:
                raise Conflict("This database belongs to a different initial project.")
            db.execute(
                "INSERT OR IGNORE INTO projects(id,name,brief,template) VALUES (?,?,'',?)",
                (seed.id, seed.name, seed.template),
            )
            db.execute(
                "INSERT OR IGNORE INTO chats(id,project,title) VALUES ('archive',?,'Earlier investigations')",
                (seed.id,),
            )
            run_columns = {r[1] for r in db.execute("PRAGMA table_info(runs)")}
            if "chat" not in run_columns:
                db.execute("ALTER TABLE runs ADD COLUMN chat TEXT NOT NULL DEFAULT 'archive'")
            if "evidence_digest" not in run_columns:
                db.execute("ALTER TABLE runs ADD COLUMN evidence_digest TEXT")
            if "selection_reads" not in run_columns:
                db.execute("ALTER TABLE runs ADD COLUMN selection_reads INTEGER")
            db.execute("CREATE INDEX IF NOT EXISTS runs_chat ON runs(chat)")

    @contextmanager
    def db(self, *, write=False, snapshot=False):
        conn = sqlite3.connect(self.path, timeout=5)
        try:
            with conn:
                if write:
                    conn.execute("BEGIN IMMEDIATE")
                elif snapshot:
                    conn.execute("BEGIN")
                yield conn
        finally:
            conn.close()

    @contextmanager
    def claim_turn(self, *, retry=False):
        """Keep a cross-process claim until the browser turn finishes."""
        path = self.path.resolve()
        locks = path.with_name(path.name + ".turn-locks")
        locks.mkdir(exist_ok=True)
        chat = sha256(self.thread.encode()).hexdigest()
        # A separate database leaves the workspace writable while the model runs.
        with closing(sqlite3.connect(locks / chat, timeout=0)) as claim:
            try:
                claim.execute("BEGIN EXCLUSIVE")
            except sqlite3.OperationalError as exc:
                if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                    raise
                raise Conflict("An answer is already in progress.") from exc
            view = copy(self)
            view._retry_interrupted = retry
            yield view
