"""One private local workspace. All writes use explicit operation identities."""

import json
import sqlite3
from contextlib import closing, contextmanager
from copy import copy
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from gtm_lab.workspace.settings import ProjectSeed


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


class Conflict(Exception):
    pass


class RetryEvidenceChanged(Conflict):
    def __init__(self):
        super().__init__(
            "Workspace evidence changed since this question was submitted. Send the draft again to run with the current evidence."
        )


class RetryReadStarted(RetryEvidenceChanged):
    def __init__(self, mode="selection"):
        label = "selection" if mode == "selection" else "research programme"
        Conflict.__init__(
            self,
            f"This {label} was interrupted after a public page read began. Send the draft as a new run to start a fresh read budget.",
        )


class SQLiteStore:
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

    def scoped(self, project, thread=None):
        with self.db() as db:
            if not db.execute("SELECT 1 FROM projects WHERE id=?", (project,)).fetchone():
                raise LookupError
            if (
                thread
                and not db.execute(
                    "SELECT 1 FROM chats WHERE project=? AND id=?", (project, thread)
                ).fetchone()
            ):
                raise LookupError
        view = copy(self)
        view.project, view.thread = project, thread
        return view

    def discovery_snapshot(self, campaign):
        with self.db() as db:
            row = db.execute(
                "SELECT snapshot FROM discovery_runs WHERE project=? AND campaign=? ORDER BY seq DESC LIMIT 1",
                (self.project, campaign),
            ).fetchone()
            return row[0] if row else None

    def discovery_stamp(self, db, campaign):
        row = db.execute(
            "SELECT stamp FROM discovery_runs WHERE project=? AND campaign=? ORDER BY seq DESC LIMIT 1",
            (self.project, campaign),
        ).fetchone()
        return row[0] if row else None

    def save_discovery(self, campaign, previous, stamp, snapshot):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if self.discovery_stamp(db, campaign) != previous:
                raise Conflict("Source evidence changed. Reload before saving.")
            db.execute(
                "INSERT INTO discovery_runs(project,campaign,stamp,snapshot) VALUES (?,?,?,?)",
                (self.project, campaign, stamp, snapshot),
            )

    def decision_history(self, campaign):
        with self.db() as db:
            return [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT event FROM campaign_decisions WHERE project=? AND campaign=? ORDER BY seq",
                    (self.project, campaign),
                )
            ]

    @contextmanager
    def decision_writer(self):
        """Lock evidence and decision writes before rereading the review basis."""
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")

            def append(campaign, event):
                db.execute(
                    "INSERT INTO campaign_decisions(project,campaign,event) VALUES(?,?,?)",
                    (self.project, campaign, encode(event)),
                )

            yield append

    def merchant_snapshot(self, campaign):
        with self.db() as db:
            row = db.execute(
                "SELECT snapshot FROM merchant_audits WHERE project=? AND campaign=?",
                (self.project, campaign),
            ).fetchone()
            return json.loads(row[0]) if row else None

    def save_merchant(self, campaign, previous, stamp, state, *, merge=None, catalogue_guard=None):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            active = db.execute(
                "SELECT active FROM projects WHERE id=?", (self.project,)
            ).fetchone()[0]
            # Merge callbacks only complete checks authorised before collection started.
            # Preserve that evidence even if the plugin was disabled in the meantime.
            if not active and merge is None:
                raise Conflict("Activate AI Visibility first.")
            if (
                catalogue_guard is not None
                and (campaign, self.discovery_stamp(db, campaign)) != catalogue_guard
            ):
                raise Conflict("Catalogue changed. Reload before starting an experiment.")
            if merge:
                current = db.execute(
                    "SELECT snapshot FROM merchant_audits WHERE project=? AND campaign=?",
                    (self.project, campaign),
                ).fetchone()
                if current:
                    state, stamp = merge(json.loads(current[0]), state)
                    previous = None  # The selected current row is protected by this transaction.
            changed = db.execute(
                """
                INSERT INTO merchant_audits VALUES(?,?,?,?)
                ON CONFLICT(project,campaign) DO UPDATE SET stamp=excluded.stamp,
                    snapshot=excluded.snapshot WHERE ? IS NULL OR merchant_audits.stamp=?
                """,
                (self.project, campaign, stamp, encode(state), previous, previous),
            ).rowcount
            if not changed:
                raise Conflict("Merchant evidence changed. Reload before saving.")
            return state

    def projects(self):
        with self.db() as db:
            return [
                {"id": p, "name": name, "brief": brief, "template": t, "active": bool(active)}
                for p, name, brief, t, active in db.execute(
                    "SELECT id,name,brief,template,active FROM projects ORDER BY rowid"
                )
            ]

    def project_record(self):
        with self.db() as db:
            db.row_factory = sqlite3.Row
            return dict(
                db.execute(
                    "SELECT id,name,brief,template,active FROM projects WHERE id=?", (self.project,)
                ).fetchone()
            )

    def snapshot(self, initial=None, previous=None):
        with self.db() as db:
            if initial is not None:
                db.execute(
                    "INSERT OR IGNORE INTO campaign_data VALUES(?,?,?)",
                    (self.project, initial, previous),
                )
            return db.execute(
                "SELECT snapshot,previous_revision FROM campaign_data WHERE project=?",
                (self.project,),
            ).fetchone()

    def create_project(self, spec, snapshot, previous=None):
        uid = str(uuid4())
        with self.db() as db:
            db.execute(
                "INSERT INTO projects(id,name,brief,template) VALUES (?,?,?,?)",
                (uid, spec.name, spec.brief, spec.template),
            )
            db.execute("INSERT INTO campaign_data VALUES(?,?,?)", (uid, snapshot, previous))
        return uid

    def toggle(self, enabled):
        with self.db() as db:
            db.execute("UPDATE projects SET active=? WHERE id=?", (int(enabled), self.project))

    def cli_chat(self):
        uid = "cli-" + self.project
        with self.db() as db:
            db.execute(
                "INSERT OR IGNORE INTO chats(id,project,title) VALUES (?,?,?)",
                (uid, self.project, "CLI investigations"),
            )
        return uid

    def create_chat(self, title):
        uid = str(uuid4())
        with self.db() as db:
            db.execute(
                "INSERT INTO chats(id,project,title) VALUES (?,?,?)", (uid, self.project, title)
            )
        return uid

    def chats(self):
        with self.db() as db:
            return [
                {"id": i, "title": title, "updated": stamp, "version": version}
                for i, title, stamp, version in db.execute(
                    """SELECT c.id,c.title,COALESCE(MAX(r.created),c.created),
                (SELECT json_extract(last.request,'$.version') FROM runs last
                 WHERE last.chat=c.id ORDER BY last.rowid DESC LIMIT 1)
                FROM chats c LEFT JOIN runs r ON r.chat=c.id
                WHERE c.project=? GROUP BY c.id
                HAVING c.id!='archive' OR COUNT(r.id)>0
                ORDER BY 3 DESC,c.rowid DESC""",
                    (self.project,),
                )
            ]

    def slot_key(self, key):
        return key if self.project == self.default_project else self.project + "/" + key

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.path, timeout=5)
        try:
            with conn:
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

    def _check_operation(self, stored_request, request, chat, *, retry):
        if chat != self.thread or (
            stored_request != encode(request)
            and (
                not retry
                or {**json.loads(stored_request), "version": request.get("version")} != request
            )
        ):
            raise Conflict("Operation already used with different input")

    def completed(self, key, request, *, retry=False):
        """Recover an existing result without creating or resuming an operation."""
        with self.db() as db:
            row = db.execute("SELECT request,result,chat FROM runs WHERE id=?", (key,)).fetchone()
        if not row:
            return None
        stored_request, result, chat = row
        self._check_operation(stored_request, request, chat, retry=retry)
        if result is not None:
            saved = json.loads(result)
            if saved.get("status") == "abandoned":
                raise Conflict("This interrupted continuation was discarded.")
            return saved
        return None

    def start(self, key, request, *, evidence_digest=None):
        resume = request.get("scope", {}).get("parent") if request.get("mode") == "resume" else None
        encoded = encode(request)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if (
                not self.thread
                or not db.execute(
                    "SELECT 1 FROM projects p JOIN chats c ON c.project=p.id WHERE p.id=? AND c.id=? AND p.active=1",
                    (self.project, self.thread),
                ).fetchone()
            ):
                raise Conflict("Activate AI Visibility in this project first.")
            row = db.execute(
                "SELECT request,result,chat,evidence_digest,selection_reads FROM runs WHERE id=?",
                (key,),
            ).fetchone()
            if row:
                stored_request, result, chat, stored_digest, selection_reads = row
                changed_version = stored_request != encoded
                self._check_operation(stored_request, request, chat, retry=self._retry_interrupted)
                if result is not None:
                    saved = json.loads(result)
                    if saved.get("status") == "abandoned":
                        raise Conflict("This interrupted continuation was discarded.")
                    return saved
                if not self._retry_interrupted:
                    raise Conflict("Pending or interrupted request. Inspect before repeating.")
                if changed_version or stored_digest != evidence_digest:
                    raise RetryEvidenceChanged
                if request.get("mode") in ("selection", "programme") and selection_reads != 0:
                    raise RetryReadStarted(request["mode"])
                if resume:
                    head = self._research_head(db, replay=key)
                    if not head or head["id"] != resume or head["blocked"]:
                        raise Conflict("Research changed. Reload the saved report.")
                return None
            if resume:
                head = self._research_head(db)
                if not head or head["id"] != resume or head["blocked"]:
                    raise Conflict("Research changed. Reload the saved report.")
            db.execute(
                "INSERT INTO runs(id,request,chat,evidence_digest,selection_reads) VALUES(?,?,?,?,?)",
                (
                    key,
                    encoded,
                    self.thread,
                    evidence_digest,
                    0 if request.get("mode") in ("selection", "programme") else None,
                ),
            )

    def reserve_selection_read(self, key, limit):
        """Persist the budget charge before scheduling the public read."""
        with self.db() as db:
            updated = db.execute(
                "UPDATE runs SET selection_reads=selection_reads+1 "
                "WHERE id=? AND chat=? AND result IS NULL AND selection_reads < ?",
                (key, self.thread, limit),
            ).rowcount
            if updated != 1:
                raise Conflict("No public reads remain for this selection.")

    def finish(self, key, result):
        with self.db() as db:
            if (
                db.execute(
                    "UPDATE runs SET result=? WHERE id=? AND chat=? AND result IS NULL",
                    (encode(result), key, self.thread),
                ).rowcount
                != 1
            ):
                raise Conflict("Unknown or already finished operation")

    def review_answer(self, key, verdict, lesson, expected_seq):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT r.result FROM runs r JOIN chats c ON c.id=r.chat
                    WHERE r.id=? AND r.chat=? AND c.project=?""",
                (key, self.thread, self.project),
            ).fetchone()
            result = json.loads(row[0]) if row and row[0] else {}
            evaluation = result.get("evaluation", {})
            if (
                not evaluation
                or result.get("status") != "complete"
                or verdict not in ("ready", "revise", "clear")
                or (
                    lesson is not None
                    and (verdict == "clear" or lesson not in evaluation["output"]["lessons"])
                )
            ):
                raise Conflict("This run or lesson cannot be reviewed.")
            current = db.execute(
                "SELECT COALESCE(MAX(seq),0) FROM answer_feedback WHERE run=?", (key,)
            ).fetchone()[0]
            if current != expected_seq:
                raise Conflict("Review changed. Refresh before saving.")
            seq = db.execute(
                "INSERT INTO answer_feedback(run,verdict,lesson) VALUES(?,?,?)",
                (key, verdict, lesson),
            ).lastrowid
            return {"seq": seq, "verdict": verdict, "lesson": lesson}

    def recent_checks(self, db):
        rows = db.execute(
            """SELECT r.chat, c.title, r.created, json_extract(r.result,'$.status'),
              json_extract(r.result,'$.evaluation.output.state'),
              (SELECT verdict FROM answer_feedback f WHERE f.run=r.id ORDER BY seq DESC LIMIT 1),r.id
              FROM runs r JOIN chats c ON c.id=r.chat
              WHERE c.project=? AND json_extract(r.result,'$.evaluation') IS NOT NULL
              ORDER BY r.rowid DESC LIMIT 12""",
            (self.project,),
        ).fetchall()
        return [
            {
                "chat": chat,
                "title": title,
                "created": stamp,
                "status": status,
                "state": state,
                "verdict": verdict,
                "id": key,
            }
            for chat, title, stamp, status, state, verdict, key in rows
        ]

    def overview_checks(self):
        with self.db() as db:
            db.execute("BEGIN")
            recent = self.recent_checks(db)
            rows = db.execute(
                """SELECT json_extract(result,'$.evaluation.workflow'),
                   json_extract(result,'$.evaluation.output.state'),
                   (SELECT verdict FROM answer_feedback f WHERE f.run=r.id ORDER BY seq DESC LIMIT 1)
                   FROM runs r JOIN chats c ON c.id=r.chat WHERE c.project=?""",
                (self.project,),
            ).fetchall()
        checked = [(json.loads(flow), state, verdict) for flow, state, verdict in rows if flow]
        return {
            "recent": recent,
            "total": len(rows),
            "checked": len(checked),
            "workflow": sum(all(flow.values()) for flow, _, _ in checked),
            "flags": sum(state in ("review", "unavailable") for _, state, _ in checked),
            "ready": sum(v == "ready" for _, _, v in checked),
            "revise": sum(v == "revise" for _, _, v in checked),
        }

    def recent_research(self):
        with self.db() as db:
            row = db.execute(
                """SELECT r.chat FROM runs r JOIN chats c ON c.id=r.chat
              WHERE c.project=? AND json_extract(r.request,'$.mode') IN ('programme','resume')
              AND COALESCE(json_extract(r.result,'$.status'),'') != 'abandoned'
              ORDER BY r.rowid DESC LIMIT 1""",
                (self.project,),
            ).fetchone()
        return row[0] if row else None

    def _research_head(self, db, replay=None):
        """Only the latest chain in this chat can advance. Check every ancestor's review."""
        row = db.execute(
            """SELECT r.id,r.created,r.result,r.request FROM runs r
            JOIN chats c ON c.id=r.chat WHERE c.project=? AND r.chat=?
            AND json_extract(r.request,'$.mode') IN ('programme','resume')
            AND COALESCE(json_extract(r.result,'$.status'),'') != 'abandoned'
            ORDER BY r.rowid DESC LIMIT 1""",
            (self.project, self.thread),
        ).fetchone()
        if not row:
            return None
        if row[0] == replay and json.loads(row[3])["mode"] == "resume":
            row = db.execute(
                "SELECT id,created,result,request FROM runs WHERE id=? AND chat=?",
                (json.loads(row[3])["scope"]["parent"], self.thread),
            ).fetchone()
            if not row:
                return None
        key, created, raw, stored_request = row
        # Every link ends at a completed agenda in this chat. An ancestor can be
        # marked for revision even after its observations have been carried forward.
        blocked = db.execute(
            """
            WITH RECURSIVE chain(id,mode,parent,finished) AS (
              SELECT id,json_extract(request,'$.mode'),json_extract(request,'$.scope.parent'),result IS NOT NULL
              FROM runs WHERE id=? AND chat=?
              UNION
              SELECT r.id,json_extract(r.request,'$.mode'),json_extract(r.request,'$.scope.parent'),r.result IS NOT NULL
              FROM runs r JOIN chain ON r.id=chain.parent WHERE r.chat=?
            )
            SELECT NOT EXISTS (SELECT 1 FROM chain WHERE mode='objectives')
              OR EXISTS (SELECT 1 FROM chain WHERE NOT finished OR
                (SELECT verdict FROM answer_feedback WHERE run=chain.id ORDER BY seq DESC LIMIT 1)='revise')
        """,
            (key, self.thread, self.thread),
        ).fetchone()[0]
        result = {
            "id": key,
            "created": created,
            "result": json.loads(raw) if raw else None,
            "blocked": bool(blocked),
        }
        request = json.loads(stored_request)
        if raw is None and request.get("mode") == "resume":
            scope = request.get("scope", {})
            result["discardable"] = scope.get("pages") == 0
            if (
                result["discardable"]
                and scope.get("parent")
                and scope.get("snapshot")
                and isinstance(request.get("question"), dict)
                and request.get("route") in {"offline", "personal", "openai", "openrouter"}
            ):
                result["recovery"] = {
                    "operation": key,
                    "parent": scope["parent"],
                    "snapshot": scope["snapshot"],
                    "question": request["question"],
                    "route": request["route"],
                }
        return result

    def abandon_resume(self, key):
        """Record a deliberate discard of the latest unfinished local-only continuation."""
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            head = self._research_head(db)
            if (
                not head
                or head["id"] != key
                or head["result"] is not None
                or not head.get("discardable")
            ):
                raise Conflict("This interrupted continuation is no longer available to discard.")
            result = {
                "status": "abandoned",
                "origin": "interrupted",
                "events": [],
                "message": "Interrupted continuation discarded. No public pages were requested.",
            }
            if (
                db.execute(
                    "UPDATE runs SET result=? WHERE id=? AND chat=? AND result IS NULL",
                    (encode(result), key, self.thread),
                ).rowcount
                != 1
            ):
                raise Conflict("This interrupted continuation is no longer available to discard.")

    def research_head(self, replay=None):
        with self.db() as db:
            db.execute("BEGIN")
            return self._research_head(db, replay)

    def follow_up_result(self, key):
        """Fetch the single parent turn within this chat, unless marked for revision."""
        with self.db() as db:
            row = db.execute(
                """SELECT r.result, (SELECT verdict FROM answer_feedback
                      WHERE run=r.id ORDER BY seq DESC LIMIT 1)
                   FROM runs r JOIN chats c ON c.id=r.chat
                   WHERE r.id=? AND r.chat=? AND c.project=?""",
                (key, self.thread, self.project),
            ).fetchone()
        return json.loads(row[0]) if row and row[0] and row[1] != "revise" else None

    def history(self, limit=30, *, before=None):
        with self.db() as db:
            rows = db.execute(
                """SELECT r.id,r.request,r.result,r.created,f.seq,f.verdict,f.lesson FROM runs r
                LEFT JOIN answer_feedback f ON f.seq=(SELECT MAX(seq) FROM answer_feedback WHERE run=r.id)
                LEFT JOIN runs boundary ON boundary.id=? AND boundary.chat=r.chat
                WHERE r.chat=? AND (boundary.id IS NULL OR r.rowid < boundary.rowid)
                ORDER BY r.rowid DESC LIMIT ?""",
                (before, self.thread, limit),
            ).fetchall()
        return [
            {
                "id": i,
                "question": json.loads(q)["question"],
                "result": json.loads(r) if r else None,
                "created": t,
                **({"feedback": {"seq": seq, "verdict": verdict, "lesson": lesson}} if seq else {}),
            }
            for i, q, r, t, seq, verdict, lesson in rows
        ]

    def add(self, row, *, catalogue_guard=None):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if catalogue_guard is not None:
                campaign, expected = catalogue_guard
                if self.discovery_stamp(db, campaign) != expected:
                    raise Conflict("The catalogue changed. Reload and check the matches.")
            old = db.execute(
                "SELECT data FROM captures WHERE slot=?", (self.slot_key(row["slot"]),)
            ).fetchone()
            if old:
                if old[0] != encode(row):
                    raise Conflict("Reviewed slot already occupied")
                return False
            db.execute(
                "INSERT INTO captures VALUES (?,?)", (self.slot_key(row["slot"]), encode(row))
            )
            return True

    def captures(self):
        with self.db() as db:
            prefix = self.slot_key("")
            return [
                json.loads(x[0])
                for x in db.execute(
                    "SELECT data FROM captures WHERE (CASE WHEN instr(slot,'/') THEN substr(slot,1,instr(slot,'/')) ELSE '' END)=? ORDER BY slot",
                    (prefix,),
                )
            ]
