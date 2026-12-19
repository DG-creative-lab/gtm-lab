#!/usr/bin/env bash
# Run from a fresh checkout with Python 3.14, uv and Node 22.12+.
set -euo pipefail
unset GTM_DATABASE_URL GTM_DEMO_PASSWORD OPENAI_API_KEY OPENROUTER_API_KEY
uv sync --locked --python 3.14 --extra hosted
(cd frontend && npm ci --ignore-scripts --no-fund --no-audit)
make pilot-bundle
# Only publish a freshly extracted payload. Never serve the operator frontend.
.venv/bin/python - <<'PY'
from pathlib import Path
from tempfile import mkdtemp
import tarfile
root = Path(".local")
site = Path(mkdtemp(prefix="hosted-",dir=root))
with tarfile.open(root / "gtm-lab-pilot.tar.gz") as archive:
    archive.extractall(site,filter="data")
link = root / (site.name + ".link")
link.symlink_to(site.name, target_is_directory=True)
link.replace(root / "hosted")
PY
