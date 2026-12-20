"""Local workspace, offline pilot or authenticated hosted reviewer."""

import asyncio
import json
import re
from contextlib import suppress
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field, StrictBool
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from gtm_lab.adapters import web_experiment
from gtm_lab.adapters.google_answers import sample
from gtm_lab.adapters.models import MODEL_ID, MODEL_LABEL, ROUTER_ID, live
from gtm_lab.adapters.openrouter import CALLBACK, Connections, callback
from gtm_lab.adapters.relational import ConfirmNewPaidTurn
from gtm_lab.adapters.sqlite import Conflict, RetryEvidenceChanged
from gtm_lab.bootstrap import load_plugin
from gtm_lab.contracts import Value
from gtm_lab.harness import Harness
from gtm_lab.harness.planner import Rejected, execute, planning_request
from gtm_lab.harness.ports import Question
from gtm_lab.knowledge_base import library, procedures
from gtm_lab.plugins.ai_visibility import (
    collection,
    decisions,
    feedback,
    generation,
    intent,
    investigation,
    lead,
    merchant,
    objectives,
    programme,
    replication,
    resumption,
)
from gtm_lab.plugins.ai_visibility.autonomous import CampaignMission
from gtm_lab.plugins.ai_visibility.discovery import Action, supported, update
from gtm_lab.plugins.ai_visibility.domain.observation import Capture
from gtm_lab.plugins.ai_visibility.experiments import content, storefront, variant_probe
from gtm_lab.plugins.ai_visibility.identity import Pair, listings, selected_pair
from gtm_lab.plugins.ai_visibility.pilots import research, source_selection
from gtm_lab.plugins.ai_visibility.planning import (
    PLATFORMS,
    Approval,
    Clarification,
    Proposal,
    clarify,
)
from gtm_lab.workspace.projects import (
    NewChat,
    NewProject,
    Toggle,
    create_project,
    project_context,
)
from gtm_lab.workspace.settings import DATA


class AnswerReview(Value):
    verdict: Literal["ready", "revise", "clear"]
    lesson: str | None = None
    expected_seq: int


class Turn(Question):
    mode: Literal[
        "chat",
        "guided",
        "platform",
        "autonomous",
        "research",
        "selection",
        "objectives",
        "programme",
        "resume",
    ] = "chat"
    platform: str | None = Field(default=None, max_length=80)
    scenario: Literal["unknown", "shared", "decaf"] | None = None
    agenda_id: UUID | None = None
    evidence_snapshot: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    page_limit: int | None = Field(default=None, strict=True, ge=0, le=4)
    route: Literal["offline", "personal", "openai", "openrouter"] = "offline"
    retry: bool = False
    confirm_new_paid: StrictBool = False


def personal_key():
    path = Path(__file__).resolve().parents[1] / ".env.local"
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        return None
    match = re.search(
        r"^OPENAI_API_KEY=(sk-[a-zA-Z0-9_-]{30,512})$", path.read_text(), re.MULTILINE
    )
    return match[1] if match else None


class PilotFiles(StaticFiles):
    """Serve the UI only. Standalone evaluation exports stay with the operator."""

    async def get_response(self, path, scope):
        if path not in {".", "index.html", "dept.svg"} and not re.fullmatch(
            r"assets/[\w.-]+\.(?:js|css|woff2?)", path
        ):
            raise HTTPException(404)
        return await super().get_response(path, scope)


def create_app(harness, *, personal=False, pilot_origin=None, hosted=False, router=None):
    if hosted and not pilot_origin:
        raise ValueError("Hosted workspaces require the visitor policy.")
    if pilot_origin and personal:
        raise ValueError("No personal credentials in a visitor workspace.")

    async def pilot_policy(request: Request):
        if request.method == "GET":
            if request.scope["endpoint"] not in {
                workspace,
                lead_review,
                example,
                brands,
                procedure_history,
            }:
                raise HTTPException(404)
            return
        if hosted and request.scope["endpoint"] in {connection, evidence, record}:
            return
        if request.scope["endpoint"] not in {
            chat_new,
            chat,
            review_answer,
            change_brand,
            preview_procedure,
            approve_procedure,
            questions,
            preview,
            approve,
            project_new,
            toggle,
            decide,
            replicate,
            review_content,
            occasion_study,
            compare_products,
        }:
            raise HTTPException(403, "This action is unavailable in the demo.")

    app = FastAPI(
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        dependencies=[Depends(pilot_policy)] if pilot_origin else [],
    )
    hosts = [urlsplit(pilot_origin).hostname] if pilot_origin else ["localhost", "127.0.0.1"]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    store = harness.store
    knowledge: library.Repository = store
    owner = personal_key() if personal else None
    tasks = set()
    running = set()
    router = router or Connections()
    if not pilot_origin:
        app.get(CALLBACK)(callback)

    def session(request):
        return request.scope["gtm_page"] if hosted else "local"

    @app.post("/api/openrouter/{action}")
    async def connection(action: str, request: Request):
        identity = session(request)
        if action == "start":
            return router.begin(identity, pilot_origin or str(request.base_url).rstrip("/"))
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(400, "Invalid connection request.") from None
        if not isinstance(payload, dict) or not all(isinstance(v, str) for v in payload.values()):
            raise HTTPException(400, "Invalid connection request.")
        if action == "complete" and set(payload) == {"ticket", "state", "code"}:
            return await router.complete(identity, **payload)
        if action == "disconnect" and set(payload) == {"handle"}:
            router.forget(identity, payload["handle"])
            return {"disconnected": True}
        raise HTTPException(400, "Invalid connection request.")

    @app.middleware("http")
    async def local(request: Request, call_next):
        if request.method != "GET" and (
            request.headers.get("origin") != (pilot_origin or str(request.base_url).rstrip("/"))
            or request.headers.get("content-type") != "application/json"
        ):
            return JSONResponse({"detail": "Local JSON requests only"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
        )
        return response

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    def scope(project, thread=None):
        try:
            return store.scoped(project, thread)
        except LookupError:
            raise HTTPException(404, "Unknown project or chat") from None

    def setup(view):
        try:
            return view.project_record(), load_plugin(view)
        except (KeyError, ValueError, OSError):
            raise HTTPException(409, "The saved campaign data is unavailable or invalid.") from None

    @app.get("/api/storefront-study")
    def storefront_study():
        try:
            return storefront.verified_replay()
        except (OSError, KeyError, ValueError):
            raise HTTPException(503, "Storefront verification is stale or unavailable.") from None

    @app.get("/api/workspace")
    def workspace(project: str = store.default_project, thread: str | None = None):
        view = scope(project, thread)
        spec, plugin = setup(view)
        entries = view.captures()
        return {
            **project_context(store, view, spec, thread),
            **plugin.overview(entries),
            "recorded": lead.recorded_counts(plugin.study)
            if spec["active"] and project == store.default_project and spec["template"] == "grind"
            else None,
            "platforms": list(PLATFORMS),
            "recent_research": view.recent_research() if spec["active"] else None,
            "continuation": resumption.inspect_head(plugin, entries, view.research_head())
            if thread and spec["active"]
            else None,
            "objectives": {
                "question": objectives.QUESTION,
                "programme": programme.QUESTION,
                "snapshot": objectives.snapshot(plugin.study, entries),
            },
            "research": research.QUESTION
            if not pilot_origin and spec["active"] and research.eligible(plugin.study)
            else None,
            "checks": view.overview_checks(),
            "personal": bool(owner),
            "pilot": bool(pilot_origin),
            "hosted": hosted,
            "model": {"name": MODEL_LABEL, "openai": MODEL_ID, "openrouter": ROUTER_ID},
        }

    @app.get("/api/projects/{project}/lead")
    def lead_review(project: str, case: str = ""):
        view = scope(project)
        spec, plugin = setup(view)
        if not spec["active"]:
            raise Conflict("Activate AI Visibility in this project first.")
        try:
            selected = plugin.study.case_for(case)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return lead.overview(
            plugin.study,
            view.captures(),
            selected,
            include_example=project == store.default_project and spec["template"] == "grind",
        )

    methods: procedures.Repository = store

    @app.get("/api/knowledge/procedures/{brand}/{version}")
    def procedure_history(brand: str, version: int):
        return methods.procedure_history(brand, version)

    @app.post("/api/knowledge/procedures/preview")
    def preview_procedure(edit: procedures.Edit):
        return methods.preview_procedure(edit)

    @app.post("/api/knowledge/procedures/approve")
    def approve_procedure(change: procedures.Approval):
        return methods.approve_procedure(change)

    @app.get("/api/knowledge")
    def brands():
        return knowledge.brands()

    @app.post("/api/knowledge")
    def change_brand(change: library.Change):
        return knowledge.change_brand(change)

    def selected(intake):
        if not intake.selection:
            return None
        try:
            return knowledge.select_product(intake.selection)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/planning/example")
    def example():
        return {"text": (DATA / "examples" / "grind-discovery.md").read_text(encoding="utf-8")}

    @app.post("/api/planning/clarify")
    def questions(intake: Clarification):
        try:
            return clarify(intake, selected(intake), scope=intake.scope)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post("/api/planning/preview")
    def preview(proposal: Proposal):
        try:
            return proposal.preview(selected(proposal.intake))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post("/api/planning/approve")
    def approve(proposal: Approval):
        pin = selected(proposal.intake)
        try:
            if proposal.revision != proposal.preview(pin)["revision"]:
                raise Conflict("The plan changed. Review the updated proposal before saving.")
            spec = NewProject(name=proposal.name, campaign=proposal.campaign(pin))
            return {"id": create_project(store, spec, selected=pin)}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post("/api/projects")
    def project_new(spec: NewProject):
        if spec.campaign and spec.campaign.replication:
            raise HTTPException(
                422, "Start a replication from the source project's AI platforms page."
            )
        try:
            pin = spec.campaign.library if spec.campaign else None
            if pin:
                library.verify_import(knowledge, pin, spec.campaign.brief)
            return {"id": create_project(store, spec, selected=pin)}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/projects/{project}/replication")
    def replicate(project: str, action: replication.Request):
        spec, plugin = setup(scope(project))
        if not spec["active"]:
            raise Conflict("Activate AI Visibility first.")
        try:
            campaign = replication.prepare(plugin.study, action)
            name = spec["name"][:52] + f" · {action.rounds} paired rounds"
            return {"id": create_project(store, NewProject(name=name, campaign=campaign))}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/projects/{project}/content-review")
    def review_content(project: str, action: content.Review):
        view = scope(project)
        spec, plugin = setup(view)
        study = plugin.study
        if not spec["active"]:
            raise Conflict("Activate AI Visibility first.")
        try:
            updated, result = content.record(study, view.captures(), action)
        except ValueError as exc:
            raise Conflict(str(exc)) from None
        view.save_merchant(
            study.revision,
            merchant.revision(study.merchant),
            merchant.revision(updated),
            updated,
            catalogue_guard=(study.revision, study.stored_stamp),
        )
        return {"result": result}

    @app.post("/api/projects/{project}/occasion-study")
    def occasion_study(project: str, action: content.Approval):
        view = scope(project)
        spec, plugin = setup(view)
        if not spec["active"]:
            raise Conflict("Activate AI Visibility first.")
        try:
            campaign = content.prepare(plugin.study, view.captures(), action)
            name = spec["name"][:49] + " · After dinner vs neutral"
            return {"id": create_project(store, NewProject(name=name, campaign=campaign))}
        except ValueError as exc:
            raise Conflict(str(exc)) from None

    @app.post("/api/projects/{project}/decision")
    def decide(project: str, action: decisions.Action):
        view = scope(project)
        # Initialise a legacy project snapshot before taking the write lock.
        if view.snapshot() is None:
            setup(view)
        with view.decision_writer() as append:
            spec, plugin = setup(view)
            study = plugin.study
            if not spec["active"] or not study.merchant:
                raise Conflict("Select an active UK Grind decaf campaign.")
            entries = view.captures()
            plan = decisions.overview(study, entries)
            try:
                event = decisions.record(plan, action)
            except ValueError as exc:
                raise Conflict(str(exc)) from None
            append(study.revision, event)
            study.decisions.append(event)
            return decisions.overview(study, entries)

    @app.post("/api/projects/{project}/variant-probe/observation")
    def add_observation(project: str, action: variant_probe.ProfileCheck):
        view = scope(project)
        spec, plugin = setup(view)
        study = plugin.study
        if not spec["active"] or not study.data.replication:
            raise Conflict("Select an active replication project.")
        plan = variant_probe.report(study, view.captures()).get("probe")
        try:
            record = variant_probe.record_profile(plan, action)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        updated = {**study.merchant, "profile_check": record}
        view.save_merchant(
            study.revision,
            merchant.revision(study.merchant),
            merchant.revision(updated),
            updated,
            catalogue_guard=(study.revision, study.stored_stamp),
        )
        return record

    @app.post("/api/projects/{project}/variant-probe")
    def validate_landing(project: str, action: variant_probe.Approval):
        view = scope(project)
        spec, plugin = setup(view)
        study = plugin.study
        if not action.approved or not spec["active"] or not study.data.replication:
            raise Conflict("Approve the current plan in an active replication study.")
        plan = variant_probe.report(study, view.captures()).get("probe")
        if not plan or plan["basis"] != action.basis or plan["state"] != "ready":
            raise Conflict(
                "The experiment is unavailable, already attempted or changed. Reload this study."
            )
        # Reserve before any traffic. A replay cannot silently spend the same budget again.
        pending = {
            **study.merchant,
            "variant_probe": variant_probe.reservation(plan["basis"]),
        }
        view.save_merchant(
            study.revision,
            merchant.revision(study.merchant),
            merchant.revision(pending),
            pending,
            catalogue_guard=(study.revision, study.stored_stamp),
        )
        result = variant_probe.execute(plan)
        complete = {**pending, "variant_probe": result}

        def merge_probe(current, completed):
            if current.get("variant_probe") != pending["variant_probe"]:
                raise Conflict("The reserved check changed. Review its status before proceeding.")
            merged = {**current, "variant_probe": completed["variant_probe"]}
            return merged, merchant.revision(merged)

        view.save_merchant(
            study.revision,
            merchant.revision(pending),
            merchant.revision(complete),
            complete,
            merge=merge_probe,
        )
        return result

    @app.post("/api/projects/{project}/merchant")
    def audit(project: str, action: merchant.Action):
        view = scope(project)
        spec, plugin = setup(view)
        study = plugin.study
        if not spec["active"] or not study.merchant:
            raise Conflict("Select an active UK Grind decaf pod campaign.")
        if (variant_probe.saved_result(study.merchant) or {}).get("state") == "running":
            raise Conflict("A storefront check is reserved.")
        if action.revision != merchant.revision(study.merchant):
            raise Conflict("Merchant evidence changed. Reload before saving.")
        try:
            state = merchant.update(study.merchant, action)
        except intent.ReviewPromptChanged as exc:
            raise Conflict(str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

        def merge_landing(current, completed):
            merged = {**current, "landing_result": completed["landing_result"]}
            return merged, merchant.revision(merged)

        state = view.save_merchant(
            study.revision,
            action.revision,
            merchant.revision(state),
            state,
            merge=merge_landing if action.action == "landing" else None,
        )
        study.merchant = state
        return merchant.readiness(study)

    @app.post("/api/projects/{project}/discovery/compare")
    def compare_products(project: str, selection: Pair):
        spec, plugin = setup(scope(project))
        study = plugin.study
        if not spec["active"] or not supported(study.data.brief):
            raise Conflict("Select an active UK Grind decaf pod campaign.")
        if selection.revision != study.board.stamp:
            raise Conflict("The evidence changed. Reload before comparing.")
        try:
            return selected_pair(listings(study.board), selection)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/projects/{project}/discovery")
    def discover(project: str, action: Action, request: Request):
        view = scope(project)
        spec, plugin = setup(view)
        if not spec["active"]:
            raise Conflict("Activate AI Visibility first.")
        study = plugin.study
        if action.revision != study.board.stamp:
            raise Conflict("Source evidence changed. Reload before saving.")
        try:
            entries = view.captures()
            if action.action in ("check_response", "confirm_offer"):
                board = feedback.from_response(study, entries, action)
            else:
                board = update(
                    study.board,
                    action,
                    study.data.brief,
                    key=request.headers.get("x-serpapi-key", ""),
                )
        except ValueError as exc:
            raise HTTPException(
                422,
                "Check the source details and the 50-page project limit."
                if hasattr(exc, "errors")
                else str(exc),
            ) from exc
        view.save_discovery(
            study.revision, study.stored_stamp, board.stamp, board.model_dump_json()
        )
        return feedback.workspace_board(study, entries, board)

    @app.post("/api/projects/{project}/chats")
    def chat_new(project: str, spec: NewChat):
        return {"id": scope(project).create_chat(spec.title)}

    @app.post("/api/projects/{project}/visibility")
    def toggle(project: str, spec: Toggle):
        scope(project).toggle(spec.active)
        return {"active": spec.active}

    @app.post("/api/ask/{operation}")
    async def ask(operation: UUID, question: Question):
        if question.evidence:
            raise HTTPException(422, "Open a project chat to discuss an approved question.")
        _, plugin = setup(store)
        try:
            case = plugin.study.case_for(question.case)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return await Harness(plugin, store, harness.offline_model).ask(
            str(operation), question.model_copy(update={"case": case})
        )

    def chat_context(project, thread):
        view = scope(project, thread)
        spec, plugin = setup(view)
        return view, spec, plugin

    @app.post("/api/projects/{project}/chats/{thread}/{operation}")
    async def chat(project: str, thread: str, operation: UUID, turn: Turn, request: Request):
        if pilot_origin and (
            (turn.route != "offline" and (not hosted or turn.route == "personal"))
            or turn.mode not in {"chat", "guided", "platform", "objectives"}
        ):
            raise HTTPException(403, "This research mode or model connection is unavailable.")
        if hosted:
            view, spec, plugin = await run_in_threadpool(chat_context, project, thread)
        else:
            view, spec, plugin = chat_context(project, thread)
        if not spec["active"]:
            raise Conflict("Activate AI Visibility in this project first.")
        if turn.mode == "research" and not research.eligible(plugin.study):
            raise HTTPException(422, "This study requires a UK Grind decaf ten-pack brief.")
        if thread in running:
            raise Conflict("An answer is already in progress.")
        try:
            case = plugin.study.case_for(turn.case)
            if turn.evidence:
                if turn.mode != "chat" or (pilot_origin and not hosted):
                    raise ValueError("Open a project chat to discuss an approved question.")
                task = generation.approved_question(
                    plugin.study, turn.evidence.slot, turn.evidence.revision
                )
                if turn.case and case != task["case"]:
                    raise ValueError("Choose the shopper for this approved question.")
                case = task["case"]
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        provider = "openai" if turn.route == "personal" else turn.route
        key = None
        auth = request.headers.getlist("authorization")
        handles = request.headers.getlist("x-gtm-connection")
        if (
            len(auth) + len(handles) > 1
            or (handles and turn.route != "openrouter")
            or (
                auth
                and (
                    turn.route not in {"openai", "openrouter"}
                    or (hosted and turn.route != "openai")
                )
            )
        ):
            raise HTTPException(403, "Use one credential for the selected provider.")
        if turn.route == "personal":
            if not owner:
                raise HTTPException(403, "Local model access is disabled.")
            key = owner
        elif handles:
            key = router.key(session(request), handles[0])
        elif turn.route != "offline":
            raw = request.headers.get("authorization", "")
            if not re.fullmatch(r"Bearer sk-[A-Za-z0-9_-]{20,512}", raw) or (
                raw.startswith("Bearer sk-or-") != (turn.route == "openrouter")
            ):
                raise HTTPException(400 if hosted else 401, "Connect a key for this provider.")
            key = raw[7:]
        model = live(provider, key=key) if key is not None and not hosted else None
        question = Question(
            text=turn.text,
            case=case,
            view=turn.view,
            evidence=turn.evidence,
            procedure_digest=turn.procedure_digest,
        )
        replay = None
        if turn.mode == "selection" and not source_selection.reference(plugin.study):
            selection_request = planning_request(
                plugin,
                question,
                model,
                route=turn.route,
                mode="selection",
                installed=source_selection.SKILLS,
            )
            replay = view.completed(str(operation), selection_request, retry=turn.retry)
            if replay is None:
                raise HTTPException(
                    422, "Review a unique UK Grind House Decaf ten-pack barcode first."
                )
        if turn.mode != "resume" and turn.evidence_snapshot is not None:
            raise HTTPException(422, "A checkpoint is only valid when resuming research.")
        if turn.mode == "resume":
            if not turn.agenda_id or not turn.evidence_snapshot or turn.page_limit is not None:
                raise HTTPException(
                    422, "Choose a saved checkpoint. Continuations use local evidence only."
                )
            resume_request = planning_request(
                plugin, question, model, route=turn.route, mode="resume", installed=programme.SKILLS
            )
            resume_request["scope"] = {
                "parent": str(turn.agenda_id),
                "pages": 0,
                "snapshot": turn.evidence_snapshot,
            }
            replay = view.completed(str(operation), resume_request, retry=turn.retry)
            if replay is None:
                head = view.research_head(replay=str(operation))
                if not head or head["id"] != str(turn.agenda_id):
                    raise Conflict("Choose the latest research report in this chat.")
                try:
                    candidate = resumption.Resume(plugin, question, view.captures(), head)
                except ValueError as exc:
                    raise Conflict("Refresh the saved investigation.") from exc
                if not candidate.ready or turn.evidence_snapshot != candidate.snapshot:
                    raise Conflict("No pending checks or evidence changed. Reload the report.")
        elif turn.mode == "programme":
            if turn.agenda_id is None or turn.page_limit is None:
                raise HTTPException(422, "Choose a saved agenda and a public page limit.")
            programme_request = planning_request(
                plugin,
                question,
                model,
                route=turn.route,
                mode="programme",
                installed=programme.SKILLS,
            )
            programme_request["scope"] = {"parent": str(turn.agenda_id), "pages": turn.page_limit}
            replay = view.completed(str(operation), programme_request, retry=turn.retry)
            if replay is None:
                parent = view.follow_up_result(str(turn.agenda_id))
                if not parent:
                    raise Conflict("Choose a current research agenda in this chat.")
                try:
                    programme.Programme(plugin, question, view.captures(), parent, turn.page_limit)
                except ValueError as exc:
                    raise Conflict(
                        "Refresh the research priorities and check the requested budget."
                    ) from exc
        elif turn.agenda_id is not None or turn.page_limit is not None:
            raise HTTPException(422, "A research budget requires a combined investigation.")
        if (turn.platform is not None) != (turn.mode == "platform"):
            raise HTTPException(422, "Choose one platform for a platform review.")
        if turn.scenario is not None and turn.mode != "guided":
            raise HTTPException(422, "Feed scenarios belong to the guided case.")
        if turn.mode == "platform":
            try:
                plugin = lead.PlatformGuide(plugin, turn.platform)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        if turn.mode == "guided":
            if (
                project != store.default_project
                or spec["template"] != "grind"
                or not research.eligible(plugin.study)
            ):
                raise Conflict("The recorded case belongs to the original demo project.")
            if case != plugin.study.data.default_case:
                raise Conflict("The guided case covers the Original shopper only.")
            try:
                plugin = lead.Guide(plugin, turn.scenario or "unknown")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise Conflict("The recorded case is unavailable.") from exc
        updates = asyncio.Queue()

        sse = "text/event-stream" in request.headers.get("accept", "")

        async def run_turn(emit):
            turn_model = model
            try:
                with view.claim_turn(retry=turn.retry) as claimed:
                    if hosted and key is not None:
                        turn_model = live(provider, key=key)
                    if replay is not None:
                        answer = replay
                    elif turn.mode not in ("chat", "guided", "platform"):
                        if turn.mode == "resume":
                            current_spec, current_plugin = setup(claimed)
                            if not current_spec["active"]:
                                raise Conflict("Activate AI Visibility in this project first.")
                            head = claimed.research_head(replay=str(operation))
                            if not head or head["id"] != str(turn.agenda_id):
                                raise Conflict("Choose the latest research report in this chat.")
                            try:
                                mission = resumption.Resume(
                                    current_plugin, question, claimed.captures(), head
                                )
                            except ValueError as exc:
                                raise Conflict("Refresh the saved investigation.") from exc
                            if not mission.ready or turn.evidence_snapshot != mission.snapshot:
                                raise Conflict(
                                    "No pending checks or evidence changed. Reload the report."
                                )
                        elif turn.mode == "programme":
                            parent = claimed.follow_up_result(str(turn.agenda_id))
                            if not parent:
                                raise Conflict("Choose a current research agenda in this chat.")
                            current_spec, current_plugin = setup(claimed)
                            if not current_spec["active"]:
                                raise Conflict("Activate AI Visibility in this project first.")
                            try:
                                mission = programme.Programme(
                                    current_plugin,
                                    question,
                                    claimed.captures(),
                                    parent,
                                    turn.page_limit,
                                )
                            except ValueError as exc:
                                raise Conflict(
                                    "Refresh the research priorities before continuing."
                                ) from exc

                            def guard_public_read():
                                latest_spec, latest_plugin = setup(claimed)
                                latest_parent = claimed.follow_up_result(str(turn.agenda_id))
                                if (
                                    not latest_spec["active"]
                                    or latest_parent != parent
                                    or objectives.snapshot(latest_plugin.study, claimed.captures())
                                    != mission.snapshot
                                ):
                                    raise Rejected(
                                        "Project evidence or the saved agenda changed. Refresh research priorities before further public reads."
                                    )

                            mission.guard_public_read = guard_public_read
                        elif turn.mode == "objectives":
                            mission = objectives.ObjectiveMission(
                                plugin, question, claimed.captures()
                            )
                        elif turn.mode == "selection":
                            mission = source_selection.SourceSelection(plugin, question)
                        elif turn.mode == "research":
                            mission = research.DestinationResearch(plugin, question)
                        else:
                            mission = CampaignMission(plugin, question, claimed.captures())
                        answer = await execute(
                            mission,
                            claimed,
                            str(operation),
                            turn_model,
                            emit=emit,
                            route=turn.route,
                            confirm_new_paid=turn.confirm_new_paid,
                        )
                    else:
                        engine = Harness(plugin, claimed, harness.offline_model)
                        answer = await engine.ask(
                            str(operation),
                            question,
                            turn_model,
                            stream_text=sse,
                            emit=emit,
                            route=turn.route,
                            confirm_new_paid=turn.confirm_new_paid,
                        )
                emit({"result": answer})
            except RetryEvidenceChanged as exc:
                emit({"error": str(exc), "code": "retry_evidence_changed"})
            except ConfirmNewPaidTurn as exc:
                emit({"error": str(exc), "code": "confirm_new_paid"})
            except Conflict as exc:
                emit({"error": str(exc)})
            except Exception:  # noqa: BLE001 - keep provider diagnostics private
                emit({"error": "Unable to confirm completion. Check this chat before resending."})
            finally:
                # The hosted worker owns both the turn and the SDK client's I/O.
                client = getattr(turn_model, "client", None)
                if client is not None:
                    with suppress(Exception):  # A cleanup failure does not change the saved result.
                        await client.close()

        async def run():
            try:
                if hosted:
                    # Run the bounded turn and its synchronous storage on a worker.
                    # Only the ASGI loop writes to the stream queue.
                    loop = asyncio.get_running_loop()

                    def hosted_turn():
                        def emit(event):
                            loop.call_soon_threadsafe(updates.put_nowait, event)

                        asyncio.run(run_turn(emit))

                    await asyncio.to_thread(hosted_turn)
                else:
                    await run_turn(updates.put_nowait)
            finally:
                running.discard(thread)
                updates.put_nowait(None)

        async def stream():
            while (event := await updates.get()) is not None:
                line = json.dumps(event)
                yield f"data: {line}\n\n" if sse else line + "\n"

        running.add(thread)
        task = asyncio.create_task(run())
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return StreamingResponse(
            stream(),
            media_type="text/event-stream" if sse else "application/x-ndjson",
            headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
        )

    @app.post("/api/projects/{project}/chats/{thread}/resume/{operation}/abandon")
    def abandon_resume(project: str, thread: str, operation: UUID):
        view = scope(project, thread)
        if thread in running:
            raise Conflict("Wait for the active turn before discarding it.")
        with view.claim_turn() as claimed:
            claimed.abandon_resume(str(operation))
        return {"abandoned": True}

    @app.post("/api/projects/{project}/chats/{thread}/reviews/{operation}")
    async def review_answer(project: str, thread: str, operation: UUID, review: AnswerReview):
        view = await run_in_threadpool(scope, project, thread) if hosted else scope(project, thread)
        if thread in running:
            raise Conflict("Wait for the active turn before changing recall.")
        args = (str(operation), review.verdict, review.lesson, review.expected_seq)
        if not hosted:
            return view.review_answer(*args)
        # Keep the same-chat guard held while the hosted write is in flight.
        running.add(thread)
        try:
            return await run_in_threadpool(view.review_answer, *args)
        finally:
            running.discard(thread)

    @app.post("/api/projects/{project}/responses/{action}")
    def response_collection(
        project: str,
        action: Literal["analyse", "review", "google", "missing"],
        request: Request,
        body: dict,
    ):
        view = scope(project)
        spec, plugin = setup(view)
        study = plugin.study
        if not spec["active"]:
            raise Conflict("Activate AI Visibility first.")
        if not collection.supported(study.data.brief):
            raise Conflict("Use the planned answer review for this campaign.")
        contract = {
            "analyse": collection.Preview,
            "review": collection.Submission,
            "google": collection.GoogleRequest,
            "missing": collection.Miss,
        }
        try:
            data = contract[action].model_validate(body)
            task = collection.tasks(study).get(data.task)
            if not task or task["prompt"] != data.prompt:
                raise ValueError("Select the exact question from this project.")
            if action == "analyse":
                return {"matches": collection.analyse(study, data), "revision": study.board.stamp}
            if action == "google":
                if bool(data.raw) == data.live:
                    raise ValueError("Choose a file or explicitly start a live search.")
                row = sample(
                    study,
                    data.task,
                    task,
                    data.raw,
                    request.headers.get("x-serpapi-key", "") if data.live else "",
                )
            elif action == "missing":
                row = collection.missed(study, data.task, task, data)
            else:
                row = collection.record(study, data)
                inserted = view.add(row, catalogue_guard=(study.revision, study.stored_stamp))
                return {"inserted": inserted, "entry": row}
            return {"inserted": view.add(row), "entry": row}
        except ValueError as exc:
            message = exc.errors()[0]["msg"] if hasattr(exc, "errors") else str(exc)
            raise HTTPException(422, message) from exc

    @app.post("/api/projects/{project}/evidence")
    async def evidence(
        project: str,
        action: generation.Search
        | generation.Simulation
        | generation.Decision
        | investigation.Investigate,
        request: Request,
    ):
        view = await run_in_threadpool(scope, project)
        spec, plugin = await run_in_threadpool(setup, view)
        study = plugin.study
        if not spec["active"]:
            raise Conflict("Activate AI Visibility first.")
        try:
            task = generation.question(study, action)
            key = generation.identity(task, action)
            prior = next((r for r in study.experiments if generation.trial_key(r) == key), None)
            if isinstance(action, generation.Simulation):
                if prior:
                    return prior
                result = {**generation.simulate(study, action, task), "key": key}
                try:
                    await run_in_threadpool(view.save_experiment, key, result)
                except Conflict:
                    rows = await run_in_threadpool(view.experiments, study.revision)
                    saved = next((r for r in rows if generation.trial_key(r) == key), None)
                    if saved is None:
                        raise
                    return saved
                return result
            elif isinstance(action, generation.Decision):
                if not prior or prior["status"] != "review" or action.run != prior["id"]:
                    raise Conflict("Refresh the experiment before reviewing.")
                result = {
                    **prior,
                    "status": "accepted" if action.action == "accept" else "rejected",
                }
            else:
                handles = request.headers.getlist("x-gtm-connection")
                if len(handles) != 1 or request.headers.getlist("authorization"):
                    raise HTTPException(403, "Connect OpenRouter for web search.")
                credential = router.key(session(request), handles[0])
                if isinstance(action, investigation.Investigate):
                    pending = investigation.reserve(study, action, prior, model=ROUTER_ID)
                    reserved = {**prior, "investigation": pending}
                    await run_in_threadpool(view.save_experiment, key, reserved, prior)
                    report = await investigation.investigate(
                        web_experiment.research_ports(credential), study.data.brief, prior, pending
                    )
                    result = {**prior, "investigation": report}
                    await run_in_threadpool(view.save_experiment, key, result, reserved)
                    return result
                reserved = {**generation.pending(study, action, task, prior), "key": key}
                await run_in_threadpool(view.save_experiment, key, reserved, prior)
                prior = reserved
                try:
                    response = await web_experiment.search(credential, action.prompt)
                    if generation.sensitive(response["text"]) or any(
                        generation.sensitive(u) for u in response["sources"]
                    ):
                        raise web_experiment.SearchFailure(
                            "Sensitive result withheld. Review the question."
                        )
                    result = {
                        **reserved,
                        **response,
                        "status": "review",
                        "mention": generation.mentions(
                            study.data.brief["brand"], generation.answer_text(response["text"])
                        ),
                    }
                except web_experiment.SearchFailure as exc:
                    result = {**reserved, "status": "failed", "message": str(exc)}
            await run_in_threadpool(view.save_experiment, key, result, prior)
            return result
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/review")
    def record(capture: Capture, project: str = store.default_project):
        view = scope(project)
        spec, plugin = setup(view)
        study = plugin.study
        if hosted and (
            study.plan.get(capture.slot, {}).get("surface") not in generation.QUEUE
            or generation.sensitive(capture.model_dump_json())
        ):
            raise HTTPException(422, "Use a redacted consumer answer for an approved platform.")
        if study.data.replication:
            raise Conflict("Use the planned review with recorded session conditions.")
        if not study.plan or not spec["active"]:
            raise Conflict("This project has no active capture plan.")
        try:
            return {"inserted": view.add(study.review(capture))}
        except ValueError as exc:
            raise HTTPException(422, detail=str(exc)) from exc

    dist = Path(__file__).parents[1] / "frontend" / "dist"
    if dist.is_dir():
        files = PilotFiles if pilot_origin else StaticFiles
        app.mount("/", files(directory=dist, html=True))
    return app
