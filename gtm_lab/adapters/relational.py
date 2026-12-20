"""Workspace queries shared by SQLite and PostgreSQL. Values always use bound parameters."""

import json
from contextlib import contextmanager
from copy import copy
from time import time
from uuid import uuid4

from gtm_lab.knowledge_base import library, procedures

LIBRARY_TABLE = """CREATE TABLE IF NOT EXISTS brand_versions(
    id TEXT NOT NULL, version INTEGER NOT NULL, snapshot TEXT, PRIMARY KEY(id,version))"""

PROCEDURE_TABLE = """CREATE TABLE IF NOT EXISTS procedure_versions(
    brand TEXT NOT NULL, sku TEXT NOT NULL, task TEXT NOT NULL, revision INTEGER NOT NULL,
    brand_version INTEGER NOT NULL, expires TEXT NOT NULL, title TEXT NOT NULL,
    digest TEXT NOT NULL, preview TEXT NOT NULL, operation TEXT NOT NULL UNIQUE,
    approved_at BIGINT NOT NULL, PRIMARY KEY(brand,sku,task,revision))"""

PAID_ROUTES = ("personal", "openai", "openrouter")


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


class Conflict(Exception):
    pass


class RetryEvidenceChanged(Conflict):
    def __init__(self):
        super().__init__(
            "Workspace evidence changed since this question was submitted. Send the draft again to run with the current evidence."
        )


class ConfirmNewPaidTurn(Conflict):
    def __init__(self):
        super().__init__(
            "The previous paid turn may have used provider requests. "
            "Confirm a new paid turn or switch to Offline."
        )


class RetryReadStarted(RetryEvidenceChanged):
    def __init__(self, mode="selection"):
        label = "selection" if mode == "selection" else "research programme"
        Conflict.__init__(
            self,
            f"This {label} was interrupted after a public page read began. Send the draft as a new run to start a fresh read budget.",
        )


class WorkspaceQueries:
    def db(self, *, write=False, snapshot=False):
        """Provide a transaction, serialising protected changes before their first read."""
        raise NotImplementedError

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
        with self.db(write=True) as db:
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
        with self.db(write=True) as db:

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
        with self.db(write=True) as db:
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
                    snapshot=excluded.snapshot WHERE CAST(? AS TEXT) IS NULL OR merchant_audits.stamp=?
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
            row = db.execute(
                "SELECT id,name,brief,template,active FROM projects WHERE id=?", (self.project,)
            ).fetchone()
            return dict(zip(("id", "name", "brief", "template", "active"), row, strict=True))

    def snapshot(self, initial=None, previous=None):
        with self.db(write=initial is not None) as db:
            if initial is not None:
                db.execute(
                    "INSERT INTO campaign_data VALUES(?,?,?) ON CONFLICT(project) DO NOTHING",
                    (self.project, initial, previous),
                )
            return db.execute(
                "SELECT snapshot,previous_revision FROM campaign_data WHERE project=?",
                (self.project,),
            ).fetchone()

    def brands(self):
        # Each store is bound to one local database or authenticated reviewer schema.
        with self.db() as db:
            return self._brands(db)

    def _brands(self, db):
        rows = db.execute("""SELECT v.id,v.version,v.snapshot FROM brand_versions v
            JOIN (SELECT id,MAX(version) AS version FROM brand_versions GROUP BY id) latest
            ON v.id=latest.id AND v.version=latest.version
            WHERE v.snapshot IS NOT NULL ORDER BY v.id""").fetchall()
        return [
            {"id": key, "version": version, "data": library.Brand.model_validate_json(raw)}
            for key, version, raw in rows
        ]

    def _brand(self, db, key, version):
        row = db.execute(
            "SELECT version,snapshot FROM brand_versions WHERE id=? ORDER BY version DESC LIMIT 1",
            (key,),
        ).fetchone()
        if not row or row[0] != version or not row[1]:
            raise Conflict(
                "The brand version is unavailable. Refresh the library and review the selection."
            )
        return library.Brand.model_validate_json(row[1])

    def select_product(self, ref: library.Selection):
        with self.db() as db:
            return library.select(ref, self._brand(db, ref.id, ref.version))

    def change_brand(self, change: library.Change):
        with self.db(write=True) as db:
            key = change.id or str(uuid4())
            if change.id:
                self._brand(db, key, change.expected)
            if change.data:

                def identity(data):
                    return library.normal(data.brand), library.normal(data.market)

                if any(
                    r["id"] != key and identity(r["data"]) == identity(change.data)
                    for r in self._brands(db)
                ):
                    raise Conflict("This brand and market already exist. Edit the saved profile.")
            version = (change.expected or 0) + 1
            db.execute(
                "INSERT INTO brand_versions(id,version,snapshot) VALUES(?,?,?)",
                (key, version, change.data.model_dump_json() if change.data else None),
            )
            return {"id": key, "version": version}

    def _procedure_index(self, db, pin):
        try:
            brand = self._brand(db, pin.id, pin.version)
        except Conflict:
            return None
        selection = library.Selection(id=pin.id, version=pin.version, sku=pin.sku)
        if library.select(selection, brand) != pin:
            return None
        rows = db.execute(
            """SELECT p.task,p.sku,p.revision,p.title,p.digest,
                      json_extract(p.preview,'$.edit.draft.trigger'),
                      json_extract(p.preview,'$.edit.draft.exception')
               FROM procedure_versions p
               WHERE p.brand=? AND (p.sku='' OR p.sku=?) AND p.brand_version=?
               AND p.title<>'' AND (p.expires='' OR p.expires>=?)
               AND p.revision=(SELECT MAX(q.revision) FROM procedure_versions q
                 WHERE q.brand=p.brand AND q.sku=p.sku AND q.task=p.task)
               ORDER BY p.task,p.sku""",
            (pin.id, pin.sku, pin.version, procedures.today().isoformat()),
        ).fetchall()
        return [
            {
                "task": task,
                "sku": sku or None,
                "revision": rev,
                "title": title,
                "digest": stamp,
                "trigger": trigger,
                "exception": exception,
            }
            for task, sku, rev, title, stamp, trigger, exception in rows
        ]

    def procedure_index(self, pin):
        with self.db(snapshot=True) as db:
            return self._procedure_index(db, pin)

    def procedure_body(self, pin, record):
        with self.db(snapshot=True) as db:
            if record not in (self._procedure_index(db, pin) or []):
                raise procedures.Changed
            raw = db.execute(
                "SELECT preview FROM procedure_versions WHERE brand=? AND sku=? AND task=? AND revision=?",
                (pin.id, record["sku"] or "", record["task"], record["revision"]),
            ).fetchone()[0]
            value = procedures.Preview.model_validate_json(raw)
            if procedures.digest(value) != record["digest"] or not value.edit.draft:
                raise procedures.Changed
            return value.edit.draft

    def procedure_history(self, brand, version):
        with self.db(snapshot=True) as db:
            self._brand(db, brand, version)
            return [
                {"revision": rev, "approved_at": at, "edit": json.loads(raw)["edit"]}
                for rev, at, raw in db.execute(
                    "SELECT revision,approved_at,preview FROM procedure_versions WHERE brand=? ORDER BY task,sku,revision DESC",
                    (brand,),
                ).fetchall()
            ]

    def _review_procedure(self, db, edit):
        brand = self._brand(db, edit.brand, edit.version)
        if edit.sku and not any(p.sku == edit.sku for p in brand.products):
            raise Conflict("Choose a current product.")
        row = db.execute(
            """SELECT revision,title FROM procedure_versions WHERE brand=? AND sku=? AND task=?
               ORDER BY revision DESC LIMIT 1""",
            (edit.brand, edit.sku or "", edit.task),
        ).fetchone()
        if (row[0] if row else 0) != edit.expected or (not edit.draft and not row[1]):
            raise Conflict("This procedure changed. Reload before reviewing.")
        if edit.expires and edit.expires < procedures.today():
            raise Conflict("Choose a current or future expiry date.")
        if edit.source:
            saved = db.execute("SELECT result FROM runs WHERE id=?", (edit.source,)).fetchone()
            result = json.loads(saved[0]) if saved and saved[0] else {}
            proposal = result.get("proposal", {})
            if (
                result.get("status") != "complete"
                or proposal.get("brand") != edit.brand
                or proposal.get("version") != edit.version
                or (edit.sku is not None and edit.sku != proposal.get("sku"))
            ):
                raise Conflict("Choose a proposal from this brand version.")
        return brand

    def preview_procedure(self, edit):
        with self.db(snapshot=True) as db:
            brand = self._review_procedure(db, edit)
            preview = procedures.Preview(
                edit=edit,
                operation=uuid4(),
                issued=int(time()),
                subject=brand.brand,
                market=brand.market,
            )
            return {"preview": preview, "digest": procedures.digest(preview)}

    def approve_procedure(self, change):
        preview = change.preview
        edit = preview.edit
        if not change.approved or change.digest != procedures.digest(preview):
            raise Conflict("Review and approve this exact version.")
        with self.db(write=True) as db:
            prior = db.execute(
                "SELECT digest FROM procedure_versions WHERE operation=?", (str(preview.operation),)
            ).fetchone()
            if prior and prior[0] != change.digest:
                raise Conflict("This approval already belongs to another version.")
            if not prior:
                brand = self._review_procedure(db, edit)
                if not 0 <= time() - preview.issued <= 900 or (brand.brand, brand.market) != (
                    preview.subject,
                    preview.market,
                ):
                    raise Conflict("Preview expired. Review this change again.")
                db.execute(
                    """INSERT INTO procedure_versions
                       (brand,sku,task,revision,brand_version,expires,title,digest,preview,operation,approved_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        edit.brand,
                        edit.sku or "",
                        edit.task,
                        edit.expected + 1,
                        edit.version,
                        edit.expires.isoformat() if edit.expires else "",
                        edit.draft.title if edit.draft else "",
                        change.digest,
                        preview.model_dump_json(),
                        str(preview.operation),
                        int(time()),
                    ),
                )
        return {"revision": edit.expected + 1, "revoked": edit.draft is None}

    def create_project(self, spec, snapshot, previous=None, *, selected=None):
        uid = str(uuid4())
        with self.db(write=True) as db:
            if selected:
                # Check the exact version under the same write lock as the project insert.
                self._brand(db, selected.id, selected.version)
            db.execute(
                "INSERT INTO projects(id,name,brief,template) VALUES (?,?,?,?)",
                (uid, spec.name, spec.brief, spec.template),
            )
            db.execute("INSERT INTO campaign_data VALUES(?,?,?)", (uid, snapshot, previous))
        return uid

    def toggle(self, enabled):
        with self.db(write=True) as db:
            db.execute("UPDATE projects SET active=? WHERE id=?", (int(enabled), self.project))

    def cli_chat(self):
        uid = "cli-" + self.project
        with self.db(write=True) as db:
            db.execute(
                "INSERT INTO chats(id,project,title) VALUES (?,?,?) ON CONFLICT(id) DO NOTHING",
                (uid, self.project, "CLI investigations"),
            )
        return uid

    def create_chat(self, title):
        uid = str(uuid4())
        with self.db(write=True) as db:
            db.execute(
                "INSERT INTO chats(id,project,title) VALUES (?,?,?)", (uid, self.project, title)
            )
        return uid

    def chats(self):
        with self.db() as db:
            return [
                {"id": i, "title": title, "updated": stamp, "version": version, "route": route}
                for i, title, stamp, version, route in db.execute(
                    """SELECT c.id,c.title,COALESCE(MAX(r.created),c.created),
                (SELECT json_extract(last.request,'$.version') FROM runs last
                 WHERE last.chat=c.id ORDER BY last.rowid DESC LIMIT 1),
                (SELECT json_extract(last.request,'$.route') FROM runs last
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

    def start(self, key, request, *, evidence_digest=None, confirm_new_paid=False):
        resume = request.get("scope", {}).get("parent") if request.get("mode") == "resume" else None
        paid = request.get("route") in PAID_ROUTES
        encoded = encode(request)
        with self.db(write=True) as db:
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
                if paid:
                    raise ConfirmNewPaidTurn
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
            if paid and not confirm_new_paid:
                last_paid = db.execute(
                    "SELECT result FROM runs WHERE chat=? AND json_extract(request,'$.route') "
                    "IN (?,?,?) ORDER BY rowid DESC LIMIT 1",
                    (self.thread, *PAID_ROUTES),
                ).fetchone()
                if last_paid and last_paid[0] is None:
                    raise ConfirmNewPaidTurn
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
        with self.db(write=True) as db:
            updated = db.execute(
                "UPDATE runs SET selection_reads=selection_reads+1 "
                "WHERE id=? AND chat=? AND result IS NULL AND selection_reads < ?",
                (key, self.thread, limit),
            ).rowcount
            if updated != 1:
                raise Conflict("No public reads remain for this selection.")

    def finish(self, key, result):
        with self.db(write=True) as db:
            if (
                db.execute(
                    "UPDATE runs SET result=? WHERE id=? AND chat=? AND result IS NULL",
                    (encode(result), key, self.thread),
                ).rowcount
                != 1
            ):
                raise Conflict("Unknown or already finished operation")

    def review_answer(self, key, verdict, lesson, expected_seq):
        with self.db(write=True) as db:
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
                "INSERT INTO answer_feedback(run,verdict,lesson) VALUES(?,?,?) RETURNING seq",
                (key, verdict, lesson),
            ).fetchone()[0]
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
        with self.db(snapshot=True) as db:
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
        with self.db(write=True) as db:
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
        with self.db(snapshot=True) as db:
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
                ORDER BY r.rowid DESC"""
                + (" LIMIT ?" if limit >= 0 else ""),
                (before, self.thread, limit) if limit >= 0 else (before, self.thread),
            ).fetchall()
        history = []
        for key, request, result, created, seq, verdict, lesson in rows:
            saved = json.loads(request)
            question = saved["question"]
            run = {
                "id": key,
                "question": question,
                "result": json.loads(result) if result else None,
                "created": created,
            }
            mode = saved.get("mode", "chat")
            if (
                result is None
                and question.get("procedure_digest")
                and mode in ("chat", "autonomous")
            ):
                run["pending_turn"] = {"mode": mode, "route": saved.get("route", "offline")}
            if seq:
                run["feedback"] = {"seq": seq, "verdict": verdict, "lesson": lesson}
            history.append(run)
        return history

    def experiments(self, revision):
        # A separate key namespace keeps trials out of all capture/coverage queries.
        prefix = "@experiments:" + self.project + "/"
        with self.db() as db:
            rows = db.execute(
                "SELECT data FROM captures WHERE substr(slot,1,instr(slot,'/'))=?",
                (prefix,),
            ).fetchall()
        return [value for (raw,) in rows if (value := json.loads(raw))["revision"] == revision]

    def save_experiment(self, key, row, expected=None):
        # Transactional compare-and-set reserves the paid call before any network I/O.
        slot = "@experiments:" + self.project + "/" + key
        with self.db(write=True) as db:
            old = db.execute("SELECT data FROM captures WHERE slot=?", (slot,)).fetchone()
            if (old[0] if old else None) != (encode(expected) if expected else None):
                raise Conflict("Experiment changed. Refresh the project before continuing.")
            if old:
                db.execute("UPDATE captures SET data=? WHERE slot=?", (encode(row), slot))
            else:
                db.execute("INSERT INTO captures(slot,data) VALUES (?,?)", (slot, encode(row)))

    def add(self, row, *, catalogue_guard=None):
        with self.db(write=True) as db:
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
                    "SELECT data FROM captures WHERE (CASE WHEN instr(slot,'/') > 0 THEN substr(slot,1,instr(slot,'/')) ELSE '' END)=? ORDER BY slot",
                    (prefix,),
                )
            ]
