"""Run only against the extracted visitor build."""

import re
import secrets
from pathlib import Path

from fastapi.testclient import TestClient

from gtm_lab import pilot
from gtm_lab.plugins.ai_visibility.experiments import blend_repair, storefront


def test_packaged_visitor_can_open_the_app_and_replay_verified_evidence():
    assert Path(pilot.__file__).resolve().parents[1] == Path.cwd()
    assert not Path("frontend/dist/terra-feedback.json").exists()
    origin = "https://visitor.example"
    secret = secrets.token_urlsafe()
    with TestClient(
        pilot.pilot_app(origin, secret), base_url=origin, headers={"origin": origin}
    ) as c:
        assert c.get("/").url.path == "/login"
        page = c.post("/login", data={"password": secret})
        assert page.status_code == 200
        app = re.search(r'src="(/assets/[^"]+\.js)"', page.text)
        assert app and c.get(app[1]).status_code == 200
        assert c.get("/api/projects/grind/lead").json()["example"]
        assert c.get("/api/planning/example").json()["text"]
        assert c.get("/api/workspace").json()["pilot"]
    storefront.verified_replay()
    assert blend_repair.verified()[2] == "render+startup"
