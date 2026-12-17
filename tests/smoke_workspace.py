"""Exercise the built application through its public HTTP routes with temporary data."""

import json
import re
from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from gtm_lab.adapters.models import offline
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness import Harness
from gtm_lab.server import create_app
from gtm_lab.workspace.settings import SEED


def test_built_workspace_records_and_reads_an_offline_review(tmp_path):
    store = SQLiteStore(tmp_path / "smoke.sqlite", seed=SEED)
    harness = Harness(default_plugin(), store, offline)

    with TestClient(
        create_app(harness), base_url="http://localhost", headers={"origin": "http://localhost"}
    ) as client:
        index = client.get("/")
        assert index.status_code == 200, "Build the frontend with make build before make smoke."
        script = re.search(r'<script\b[^>]*\bsrc="(/assets/[^"]+\.js)"', index.text)
        assert script, "The served HTML should reference a compiled JavaScript entry point."
        bundle = client.get(script[1])
        assert bundle.status_code == 200 and "javascript" in bundle.headers["content-type"]

        created = client.post(
            "/api/projects", json={"name": "CI smoke project", "template": "grind"}
        )
        assert created.status_code == 200, created.text
        project = created.json()["id"]
        workspace = client.get("/api/workspace", params={"project": project}).json()
        assert not workspace["personal"]
        task, prompt = next(
            (key, task["prompt"])
            for key, task in workspace["tasks"].items()
            if task["track"] == "Planned" and task["fit"] == "Fits"
        )
        url = next(
            offer["url"]
            for offer in workspace["discovery"]["identity"]["items"]
            if offer["label"] == "Waitrose"
        )
        quote = "Grind House Decaf 10 pods at Waitrose. Buy once."
        base = f"/api/projects/{project}"
        capture = client.post(
            base + "/responses/review",
            json={
                "task": task,
                "prompt": prompt,
                "text": quote,
                "lines": [
                    {
                        "quote": quote,
                        "link": url,
                        "role": "Recommended",
                        "rank": 1,
                        "purchase_terms": "One-off",
                    }
                ],
                "sources": [url],
                "confirmed": True,
                "observed_at": datetime.now(UTC).isoformat(),
                "setup": "Synthetic offline CI fixture",
                "revision": workspace["discovery"]["revision"],
                "review": {
                    "label": "verified",
                    "note": "Check the integrated review path.",
                    "source": url,
                },
            },
        )
        assert capture.status_code == 200 and capture.json()["inserted"], capture.text

        saved = client.get("/api/workspace", params={"project": project}).json()
        assert saved["coverage"]["reviewed"] == 1
        assert saved["entries"][0]["matches"][0]["result"]["state"] == "Listing match"
        assert saved["discovery"]["feedback"]["links"][0]["uses"][0]["slot"] == task
        assert client.get("/api/workspace").json()["entries"] == []

        chat = client.post(base + "/chats", json={"title": "Smoke review"})
        assert chat.status_code == 200, chat.text
        reply = client.post(
            f"{base}/chats/{chat.json()['id']}/{uuid4()}",
            json={
                "text": "Inspect reviewed AI responses and show response matches.",
                "route": "offline",
            },
        )
        assert reply.status_code == 200, reply.text
        result = json.loads(reply.text.splitlines()[-1])["result"]
        assert result["status"] == "complete"
        assert any(
            "Waitrose" in match and "Listing match" in match
            for match in result["report"]["matches"]
        )
