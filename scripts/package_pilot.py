"""Build a clean offline pilot and verify it without importing the source checkout."""

import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / ".local/gtm-lab-pilot.tar.gz"
# Runtime checks read the actual drivers and scorer to authenticate local replays.
REPLAYS = [
    "evaluations/chatgpt-holdout-v1-cards.json",
    "evaluations/programme_run.json",
    "evaluations/blend_regression.py",
    "frontend/public/storefront-study.json",
    "frontend/landing.mjs",
    "frontend/storefront.mjs",
    "frontend/variant-probe.mjs",
    "frontend/diagnosis.mjs",
    "frontend/blend-regression.mjs",
    "frontend/blend-policy.mjs",
]
EXAMPLES = [
    "grind-discovery.md",
    "grind.json",
    "grind-uk-sources.json",
    "grind-intent.json",
    "grind-ucp.json",
    "grind-discoverability.json",
    "uk-merchant-pages.json",
    "uk-retrieval-panel.json",
    "chatgpt-holdout-v1.json",
    "uk-candidate-sources.json",
    "candidate-forecast-v2.json",
    "grind-initial-state.json",
    "grind-diagnosis.json",
    "grind-ten-pack.json",
    "blend-regression.json",
]


def sources():
    yield from REPLAYS
    yield from ("data/examples/" + name for name in EXAMPLES)
    yield from (
        "data/workspace.json",
        "data/pilots/grind-occasions.json",
        "scripts/setup_minilm.py",
        "pyproject.toml",
        "uv.lock",
    )
    tracked = subprocess.check_output(["git", "ls-files", "-z", "gtm_lab"], cwd=ROOT)
    # Ship only references linked from installed procedures.
    linked = set()
    for name in tracked.decode().split("\0"):
        if "/skills/" in name and name.endswith("/SKILL.md"):
            path = Path(name)
            for ref in re.findall(
                r"\]\((references/[a-z][a-z0-9-]*\.md)\)", (ROOT / path).read_text(encoding="utf-8")
            ):
                linked.add(str(path.parent / ref))
    for name in tracked.decode().split("\0"):
        if name.endswith((".py", "/manifest.yaml")) or (
            "/skills/" in name and (name.endswith(("/SKILL.md", "/analyst.md")) or name in linked)
        ):
            yield name


def build():
    OUTPUT.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT.parent) as tmp:
        root = Path(tmp)
        ui = root / "ui"
        subprocess.run(
            ["npm", "run", "build", "--", "--mode", "pilot", "--outDir", str(ui)],
            cwd=ROOT / "frontend",
            check=True,
        )
        archive = root / OUTPUT.name
        with tarfile.open(archive, "w:gz") as tar:
            for name in sources():
                path = ROOT / name
                if not path.is_file() or path.is_symlink() or path.resolve() != path:
                    raise ValueError(f"Invalid pilot input {name}")
                tar.add(path, arcname=name, recursive=False)
            for path in [ui / "index.html", ui / "dept.svg", *(ui / "assets").iterdir()]:
                if (
                    path.is_symlink()
                    or not path.is_file()
                    or path.suffix not in {".html", ".svg", ".js", ".css", ".woff2"}
                    or path.name.startswith("EvaluationHub-")
                ):
                    raise ValueError(f"Unexpected UI asset {path.name}")
                tar.add(path, arcname="frontend/dist/" + str(path.relative_to(ui)))
        unpacked = root / "unpacked"
        with tarfile.open(archive) as tar:
            tar.extractall(unpacked, filter="data")
        # Run from the extracted package. No project pytest configuration or PYTHONPATH fallback.
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-c",
                os.devnull,
                "--import-mode=importlib",
                "-q",
                str(ROOT / "tests/test_pilot.py"),
                str(ROOT / "tests/smoke_pilot.py"),
            ],
            cwd=unpacked,
            check=True,
            env={**os.environ, "PYTHONPATH": ""},
        )
        archive.replace(OUTPUT)
        print(f"Verified {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
