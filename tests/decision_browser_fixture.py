"""Generate offline API snapshots for the decision browser regression."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient

from evaluations.objectives_trial import fixture as objective_fixture
from gtm_lab.adapters.models import offline
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.bootstrap import default_plugin, load_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.planner import planning_request
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import intent, programme, resumption
from gtm_lab.server import create_app
from gtm_lab.workspace.settings import SEED


def main():
    fixture = json.loads(intent.REFERENCE.read_text())
    for row in fixture["trials"]:
        row["original_affirmed"] = row["compost_affirmed"] = True
    intent.scan = lambda: fixture
    with TemporaryDirectory() as directory:
        store = SQLiteStore(Path(directory) / "workspace.db", seed=SEED)
        with TestClient(
            create_app(Harness(default_plugin(), store, offline)),
            base_url="http://localhost",
            headers={"origin": "http://localhost"},
        ) as client:
            before = client.get("/api/workspace").json()
            saved = client.post(
                "/api/projects/grind/merchant",
                json={"action": "intent", "revision": before["merchant"]["revision"]},
            )
            assert saved.status_code == 200
            draft = client.get("/api/workspace").json()
            approved = client.post(
                "/api/projects/grind/decision",
                json={
                    "action": "approve",
                    "revision": draft["decision"]["revision"],
                    "option": "url+priority",
                    "reviewer": "Fixture reviewer",
                    "owner": "Fixture owner",
                    "reason": "Offline browser test",
                    "scope": "staging",
                },
            )
            assert approved.status_code == 200
            approved_workspace = client.get("/api/workspace").json()
            started = client.post(
                "/api/projects/grind/decision",
                json={
                    "action": "start",
                    "revision": approved_workspace["decision"]["revision"],
                    "reference": "Offline staging build",
                },
            )
            assert started.status_code == 200
            merchant = client.get("/api/workspace").json()["merchant"]
            observed = client.post(
                "/api/projects/grind/merchant",
                json={
                    "action": "observe",
                    "revision": merchant["revision"],
                    "selection": {"grind": "House", "variant": "House Decaf"},
                },
            )
            assert observed.status_code == 200
            stale = client.get("/api/workspace").json()
            stopped = client.post(
                "/api/projects/grind/decision",
                json={
                    "action": "stop",
                    "revision": stale["decision"]["revision"],
                    "reason": "Offline stop",
                },
            )
            assert stopped.status_code == 200

            def objectives_workspace(kind):
                fernwick, rows = objective_fixture()
                created = client.post(
                    "/api/projects",
                    json={
                        "name": f"Fernwick {kind}",
                        "campaign": fernwick.study.data.model_dump(mode="json"),
                    },
                )
                project = created.json()["id"]
                if kind in ("safety", "uncertain"):
                    row = dict(rows[1] if kind == "safety" else rows[0])
                    if kind == "uncertain":
                        row["review"] = {**row["review"], "label": "unknown"}
                    capture = {
                        key: row[key]
                        for key in ("slot", "prompt", "text", "observed_at", "setup", "review")
                    }
                    assert (
                        client.post(
                            "/api/review", params={"project": project}, json=capture
                        ).status_code
                        == 200
                    )
                chat = client.post(
                    f"/api/projects/{project}/chats", json={"title": "Research"}
                ).json()["id"]
                study = client.get(
                    "/api/workspace", params={"project": project, "thread": chat}
                ).json()
                agenda_id = str(uuid4())
                response = client.post(
                    f"/api/projects/{project}/chats/{chat}/{agenda_id}",
                    json={"mode": "objectives", "text": study["objectives"]["question"]},
                )
                assert response.status_code == 200
                if kind.startswith("programme"):
                    result = client.post(
                        f"/api/projects/{project}/chats/{chat}/{uuid4()}",
                        json={
                            "mode": "programme",
                            "agenda_id": agenda_id,
                            "page_limit": 0,
                            "text": study["objectives"]["programme"],
                        },
                    )
                    assert (
                        result.status_code == 200
                        and json.loads(result.text.splitlines()[-1])["result"]["status"]
                        == "complete"
                    )
                    if kind in ("programme-revised", "programme-restored"):
                        reviewed = client.post(
                            f"/api/projects/{project}/chats/{chat}/reviews/{agenda_id}",
                            json={"verdict": "revise", "lesson": None, "expected_seq": 0},
                        )
                        assert reviewed.status_code == 200
                        if kind == "programme-restored":
                            restored = client.post(
                                f"/api/projects/{project}/chats/{chat}/reviews/{agenda_id}",
                                json={
                                    "verdict": "clear",
                                    "lesson": None,
                                    "expected_seq": reviewed.json()["seq"],
                                },
                            )
                            assert restored.status_code == 200
                    if kind == "programme-stale":
                        board = client.get("/api/workspace", params={"project": project}).json()[
                            "discovery"
                        ]
                        changed = client.post(
                            f"/api/projects/{project}/discovery",
                            json={
                                "action": "add",
                                "revision": board["revision"],
                                "urls": ["https://example.org/new-evidence"],
                            },
                        )
                        assert changed.status_code == 200
                return client.get(
                    "/api/workspace", params={"project": project, "thread": chat}
                ).json()

            created = client.post(
                "/api/projects", json={"name": "Resume fixture", "template": "grind"}
            )
            project = created.json()["id"]
            chat = client.post(
                f"/api/projects/{project}/chats", json={"title": "Resume research"}
            ).json()["id"]
            snapshot = client.get(
                "/api/workspace", params={"project": project, "thread": chat}
            ).json()
            agenda_id = str(uuid4())
            assert (
                client.post(
                    f"/api/projects/{project}/chats/{chat}/{agenda_id}",
                    json={"mode": "objectives", "text": snapshot["objectives"]["question"]},
                ).status_code
                == 200
            )
            response = client.post(
                f"/api/projects/{project}/chats/{chat}/{uuid4()}",
                json={
                    "mode": "programme",
                    "agenda_id": agenda_id,
                    "page_limit": 0,
                    "text": snapshot["objectives"]["programme"],
                },
            )
            assert json.loads(response.text.splitlines()[-1])["result"]["status"] == "complete"
            capture = {
                "slot": "UK-01",
                "prompt": snapshot["plan"]["UK-01"]["prompt"],
                "text": "Sample",
                "setup": "offline",
                "observed_at": "2026-01-10T00:00:00Z",
                "review": {"label": "unknown", "note": "fixture"},
            }
            assert (
                client.post("/api/review", params={"project": project}, json=capture).status_code
                == 200
            )
            resume_workspace = client.get(
                "/api/workspace", params={"project": project, "thread": chat}
            ).json()
            assert resume_workspace["continuation"]["ready"]
            checkpoint = resume_workspace["continuation"]
            view = store.scoped(project, chat)
            question = Question(text=checkpoint["question"], case="B", view="analyst")
            mission = resumption.Resume(
                load_plugin(view), question, view.captures(), view.research_head()
            )
            request = planning_request(
                mission.plugin,
                question,
                None,
                route="offline",
                mode="resume",
                installed=programme.SKILLS,
            )
            request["scope"] = mission.run_scope
            interrupted = str(uuid4())
            view.start(interrupted, request, evidence_digest=mission.snapshot)
            pending_workspace = client.get(
                "/api/workspace", params={"project": project, "thread": chat}
            ).json()
            assert pending_workspace["continuation"]["recovery"]["operation"] == interrupted
            assert (
                client.post(
                    f"/api/projects/{project}/chats/{chat}/resume/{interrupted}/abandon", json={}
                ).status_code
                == 200
            )
            resumed = client.post(
                f"/api/projects/{project}/chats/{chat}/{uuid4()}",
                json={
                    "mode": "resume",
                    "agenda_id": checkpoint["id"],
                    "evidence_snapshot": checkpoint["snapshot"],
                    "text": checkpoint["question"],
                    "case": "B",
                },
            )
            assert json.loads(resumed.text.splitlines()[-1])["result"]["status"] == "complete"
            changed = client.post(
                f"/api/projects/{project}/chats/{chat}/reviews/{agenda_id}",
                json={"verdict": "revise", "expected_seq": 0},
            )
            assert changed.status_code == 200
            resumed_stale = client.get(
                "/api/workspace", params={"project": project, "thread": chat}
            ).json()

            fernwick_workspaces = {
                kind: objectives_workspace(kind)
                for kind in (
                    "baseline",
                    "safety",
                    "uncertain",
                    "programme-fresh",
                    "programme-stale",
                    "programme-revised",
                    "programme-restored",
                )
            }
            print(
                json.dumps(
                    {
                        **{
                            f"fernwick-{kind}": workspace
                            for kind, workspace in fernwick_workspaces.items()
                        },
                        "resume": resume_workspace,
                        "resume-pending": pending_workspace,
                        "resume-stale": resumed_stale,
                        "draft": draft,
                        "approved": approved_workspace,
                        "stale": stale,
                        "stopped": client.get("/api/workspace").json(),
                    }
                )
            )


if __name__ == "__main__":
    main()
