#!/usr/bin/env bash
# Run from a fresh checkout with Python 3.14, uv and Node 22.12+.
set -euo pipefail
unset GTM_DATABASE_URL GTM_DEMO_PASSWORD OPENAI_API_KEY OPENROUTER_API_KEY
uv sync --locked --python 3.14 --extra hosted
(cd frontend && npm ci --ignore-scripts --no-fund --no-audit)
make semantic-model
make pilot-bundle
# Only publish a freshly extracted payload. Never serve the operator frontend.
.venv/bin/python - <<'PY'
from pathlib import Path
from shutil import copyfile
from tempfile import mkdtemp
import tarfile
root = Path(".local")
site = Path(mkdtemp(prefix="hosted-",dir=root))
with tarfile.open(root / "gtm-lab-pilot.tar.gz") as archive:
    archive.extractall(site,filter="data")
from gtm_lab.adapters.minilm import ASSETS, ROOT, verified
model = site / ".local/minilm"
model.mkdir(parents=True)
for name, checksum in ASSETS.items():
    copyfile(ROOT / name, model / name)
    verified(model / name, checksum)
link = root / (site.name + ".link")
link.symlink_to(site.name, target_is_directory=True)
link.replace(root / "hosted")
PY
